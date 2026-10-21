# -*- coding: utf-8 -*-
"""Entrega dos arquivos enviados (o `MEDIA_ROOT`), com autenticação.

POR QUE ISTO EXISTE
-------------------
O `MEDIA_ROOT` guarda comprovante de despesa, extrato bancário e **lista de presença** — com nome
de pessoa atingida. E o nome do arquivo é montado com data + tipo de evento + id sequencial
(`camf/models.py`), ou seja, é **adivinhável por varredura**:

    /arquivos/atis/eventos/2026/5/2026-05-10 - encontro regional - 42 - lista.jpg

Até 03/09/2026 o procedimento de deploy mandava o nginx servir essa pasta com um `alias` simples.
Nessa configuração o Django nem entra na requisição: sem login, sem verificação de instituição.
Qualquer pessoa com a URL — ou paciência para enumerar — baixaria tudo.

COMO FUNCIONA AGORA
-------------------
1. O pedido chega em `/arquivos/<caminho>` e cai nesta view (o nginx repassa ao Django).
2. A view procura **qual registro do banco referencia exatamente aquele caminho**. Se nenhum
   referenciar, é 404 — isso fecha de uma vez travessia de diretório (`../`) e arquivo órfão
   largado na pasta, sem precisar validar o caminho na unha.
3. Com o registro em mãos, confere se o usuário logado pode vê-lo.
4. Só então devolve `X-Accel-Redirect` apontando para um prefixo **interno** do nginx, que serve
   o arquivo. O Django decide; o nginx entrega, com a velocidade dele.

Em desenvolvimento (`DEBUG`) não há nginx, então o arquivo é servido pelo próprio Django.

QUEM PODE VER O QUÊ
-------------------
`DONOS` mapeia cada campo de arquivo para uma função que devolve o **id da instituição dona** do
registro — ou `None` quando aquilo é domínio da CAMF e nenhuma ATI deve ver.

Desde 15/09/2026, com a saída de `conta_bancaria_documento`, **todo** arquivo do sistema é de
domínio da CAMF: as três entradas restantes são tabelas de evento, e nenhuma ATI vê arquivo de
evento. Ou seja, hoje `instituicao_dona` é sempre `None` e só a CAMF baixa.

O mecanismo de dono por instituição FICA assim mesmo, e de propósito: no dia em que um campo de
arquivo pertencer a uma ATI (comprovante de despesa é o candidato óbvio), basta acrescentar a
linha no mapa — o controle já está no lugar certo. O padrão é negar, não liberar.
"""

import posixpath
import urllib.parse

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404, HttpResponse
from django.views.decorators.clickjacking import xframe_options_sameorigin

# Prefixo que o nginx expõe como `internal` — NÃO é o mesmo por onde o pedido chega.
# Se fosse o mesmo (`/arquivos/`), o nginx recusaria a requisição original com 404 antes de ela
# chegar ao Django, e nada funcionaria.
PREFIXO_INTERNO = '/_arquivos_internos/'


def _registro_dono(caminho):
    """O registro que referencia este caminho, e o id da instituição dona (ou None = só CAMF).

    Devolve `(objeto, instituicao_id)` ou `None` se nada no banco apontar para o arquivo.
    """
    from camf.models import (evento, evento_documento, funcionario_evento_documento,
                             registro_entrega_evidencia)

    def _inst_da_evidencia(ev):
        """A instituição dona de uma evidência de relatório mensal: a ATI vigente na região do
        registro (R3→NACAB, R4/R5→Guaicuy, etc.). É a mesma trava de região do resto do portal —
        a ATI baixa a evidência dela; a CAMF baixa todas."""
        from ati_camf.models import instituicao_regiao
        vinc = (instituicao_regiao.objects
                .filter(regiao_id=ev.registro_entrega.regiao_id, dt_fim__isnull=True)
                .first())
        return vinc.instituicao_id if vinc else None

    # (model, campos de arquivo, função que devolve a instituição dona — None = domínio da CAMF)
    #
    # A lista tem que cobrir TODOS os FileField e ImageField dos 4 apps. Se alguém acrescentar um
    # campo de arquivo e esquecer de registrar aqui, o arquivo fica inacessível — nunca acessível
    # sem checagem. O padrão é negar. `manage.py verificar_mapa_arquivos` confere isso.
    donos = [
        (evento, ('arquivo_comprovante', 'arquivo_lista'), None),
        (evento_documento, ('arquivo_comprovante',), None),
        (funcionario_evento_documento, ('arquivo_comprovante',), None),
        # Primeiro arquivo pertencente a uma ATI (não à CAMF): a evidência do relatório mensal.
        (registro_entrega_evidencia, ('arquivo',), _inst_da_evidencia),
    ]
    for model, campos, resolver in donos:
        for campo in campos:
            obj = model.objects.filter(**{campo: caminho}).first()
            if obj is not None:
                return obj, (resolver(obj) if resolver else None)
    return None


@xframe_options_sameorigin
@login_required(login_url='portal:login')
def servir_arquivo(request, caminho):
    """Entrega um arquivo do MEDIA_ROOT, se o usuário logado puder vê-lo.

    `SAMEORIGIN` só aqui (US-4.2, 20/10/2026): o sistema todo é `X_FRAME_OPTIONS = 'DENY'`, e a
    prévia de PDF é um `<iframe>` apontando para esta view — com DENY o navegador recusava e
    mostrava erro no lugar do PDF (imagem é `<img>`, que não passa por essa trava; por isso só
    ela funcionava). Liberar para a própria origem não abre nada para fora: outro site continua
    sem poder embutir o arquivo."""
    from portal.views import instituicoes_do_usuario

    # `posixpath.normpath` colapsa `..`; se o caminho mudar, veio torto e não se discute.
    # É defesa em profundidade — a busca no banco abaixo já recusaria —, mas custa uma linha.
    if caminho != posixpath.normpath(caminho).lstrip('/'):
        raise Http404

    achado = _registro_dono(caminho)
    if achado is None:
        # Nenhum registro aponta para este arquivo. Pode ser sobra na pasta, tentativa de
        # adivinhação ou travessia — em todos os casos, 404.
        raise Http404
    _obj, instituicao_dona = achado

    insts = instituicoes_do_usuario(request.user)
    e_da_camf = request.user.is_superuser or request.user.groups.filter(name='CAMF').exists()

    if instituicao_dona is None:
        # Domínio da CAMF: nenhuma ATI vê.
        if not e_da_camf:
            raise Http404
    elif not e_da_camf and not insts.filter(id=instituicao_dona).exists():
        # Arquivo de ATI, e o usuário não é daquela instituição.
        raise Http404

    if settings.DEBUG:
        # Sem nginx em desenvolvimento — o próprio Django serve.
        import os
        completo = os.path.join(settings.MEDIA_ROOT, caminho)
        if not os.path.isfile(completo):
            raise Http404
        return FileResponse(open(completo, 'rb'))

    resposta = HttpResponse(status=200)
    # O nome pode ter espaço e acento (ver `evento_lista_path`), então vai codificado.
    resposta['X-Accel-Redirect'] = PREFIXO_INTERNO + urllib.parse.quote(caminho)
    # Deixa o nginx decidir o tipo pelo arquivo, em vez de o Django adivinhar.
    del resposta['Content-Type']
    return resposta
