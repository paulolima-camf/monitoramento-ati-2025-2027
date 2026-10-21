# -*- coding: utf-8 -*-
"""Backup das evidências do relatório mensal para o Drive (US-6.1, 20/10/2026 — ver demandas.md).

Decisão do Paulo em 20/10: a evidência continua no sistema (revogada a ideia de link do Drive de
07/10), e ele mesmo leva uma cópia para o Drive do time, sem SSH e sem script. Esta tela gera um
ZIP já dividido em pastas, pronto para arrastar para o Drive:

    NACAB/2026-09/Meta 7 (R3)/Critério - Dados de Participação/lista.pdf

DUAS ESCOLHAS QUE NÃO SÃO ÓBVIAS
--------------------------------
1. **Sem arquivo temporário.** O ZIP é montado enquanto é baixado (`StreamingHttpResponse`). Na
   VM o serviço roda com `ProtectSystem=strict` — disco somente leitura fora de `arquivos/` e
   `static/` — e um ciclo inteiro passa de gigabyte (medição de 07/10 no demandas.md).
2. **Um mês por vez, e sem compressão.** O gunicorn mata o worker que passa de 120 s numa
   requisição; um mês cabe com folga, um ciclo não. PDF e imagem já vêm comprimidos — comprimir de
   novo só gastaria CPU da VM sem diminuir o arquivo.

Só superusuário (a TI). O ZIP leva evidência de todas as ATIs, inclusive lista de presença com
nome de pessoa atingida.
"""
import logging
import os
import re
import zipfile

from django.contrib.auth.decorators import login_required
from django.http import Http404, StreamingHttpResponse
from django.shortcuts import render

from ati_camf.models import instituicao
from camf.models import registro_entrega_evidencia

from .revisao import _instituicao_do_registro

logger = logging.getLogger(__name__)

_PEDACO = 1024 * 1024
_PROIBIDO = re.compile(r'[\\/:*?"<>|\x00-\x1f]+')
_PASTA_DO_TIPO = {
    'produto_principal': 'Produto principal',
    'relatorio': 'Outros documentos',
    'outro': 'Outros documentos',
    'declaracao_sem_demanda': 'Declaração de sem demanda',
}


def _limpo(nome):
    """Nome seguro como pasta/arquivo no Windows e no Drive (sem barra, dois-pontos etc.)."""
    return _PROIBIDO.sub('_', str(nome)).strip(' .') or '_'


class _Saida:
    """Destino do `zipfile` que só acumula bytes. Tem `tell` mas não `seek`: o `zipfile` percebe
    que não pode voltar no arquivo e grava cada entrada em fluxo (com descritor de dados) — é o
    que permite mandar o ZIP para o navegador enquanto ele ainda está sendo montado."""

    def __init__(self):
        self._partes, self._pos = [], 0

    def write(self, dados):
        self._partes.append(bytes(dados))
        self._pos += len(dados)
        return len(dados)

    def tell(self):
        return self._pos

    def flush(self):
        pass

    def retirar(self):
        dados = b''.join(self._partes)
        self._partes = []
        return dados


def _evidencias(periodo, ati_id=None):
    qs = (registro_entrega_evidencia.objects
          .filter(registro_entrega__periodo_avaliatorio=periodo)
          .select_related('registro_entrega__meta_padrao_monitoramento', 'registro_entrega__regiao',
                          'criterio_qualidade_meta')
          .order_by('registro_entrega__regiao__codigo', 'registro_entrega__meta_padrao_monitoramento__codigo', 'id'))
    cache_ati = {}
    for ev in qs:
        reg = ev.registro_entrega
        if reg.regiao_id not in cache_ati:
            cache_ati[reg.regiao_id] = _instituicao_do_registro(reg)
        inst = cache_ati[reg.regiao_id]
        if ati_id and (inst is None or inst.id != ati_id):
            continue
        yield ev, inst


def caminho_no_zip(ev, inst):
    reg = ev.registro_entrega
    if ev.tipo == 'criterio' and ev.criterio_qualidade_meta_id:
        slot = f'Critério - {ev.criterio_qualidade_meta.nome}'
    else:
        slot = _PASTA_DO_TIPO.get(ev.tipo, 'Outros documentos')
    partes = [inst.nome if inst else 'Sem ATI', reg.periodo_avaliatorio,
              f'Meta {reg.meta_padrao_monitoramento.codigo} ({reg.regiao.codigo})', slot,
              ev.nome_exibicao]   # nome que a ATI deu (21/10/2026); nas antigas, o do disco
    return '/'.join(_limpo(p) for p in partes)


def _sem_colisao(nome, usados):
    """Dois arquivos com o mesmo nome original na mesma pasta (comum: "lista.pdf" em dois
    envios) — o segundo vira "lista (2).pdf" em vez de sumir do ZIP."""
    if nome not in usados:
        return nome
    base, ponto, ext = nome.rpartition('.')
    if not ponto:
        base, ext = nome, ''
    n = 2
    while True:
        candidato = f'{base} ({n}).{ext}' if ext else f'{base} ({n})'
        if candidato not in usados:
            return candidato
        n += 1


def gerar_zip(itens):
    """Gerador de bytes do ZIP. `itens` = [(evidencia, instituicao)]. Arquivo que sumiu do disco
    não derruba o download: vai para `_ARQUIVOS_NAO_ENCONTRADOS.txt` dentro do próprio ZIP."""
    saida = _Saida()
    arquivos_vistos, nomes_usados, faltando = set(), set(), []
    with zipfile.ZipFile(saida, 'w', compression=zipfile.ZIP_STORED, allowZip64=True) as zf:
        for ev, inst in itens:
            nome = caminho_no_zip(ev, inst)
            # O MESMO arquivo do disco no mesmo lugar ("o produto já atende o critério") entra uma
            # vez só; arquivos DIFERENTES com o mesmo nome original ganham sufixo.
            if (nome, ev.arquivo.name) in arquivos_vistos:
                continue
            arquivos_vistos.add((nome, ev.arquivo.name))
            nome = _sem_colisao(nome, nomes_usados)
            nomes_usados.add(nome)
            try:
                origem = ev.arquivo.open('rb')
            except (FileNotFoundError, OSError):
                faltando.append(f'{nome}  (no servidor: {ev.arquivo.name})')
                continue
            with origem, zf.open(nome, 'w', force_zip64=True) as destino:
                for pedaco in iter(lambda: origem.read(_PEDACO), b''):
                    destino.write(pedaco)
                    yield saida.retirar()
        if faltando:
            zf.writestr('_ARQUIVOS_NAO_ENCONTRADOS.txt',
                        'Registrados no sistema, mas o arquivo não estava no disco:\n\n'
                        + '\n'.join(faltando) + '\n')
    yield saida.retirar()


@login_required(login_url='portal:login')
def backup_evidencias_view(request):
    if not request.user.is_superuser:
        raise Http404
    periodos = list(registro_entrega_evidencia.objects
                    .values_list('registro_entrega__periodo_avaliatorio', flat=True)
                    .distinct().order_by('-registro_entrega__periodo_avaliatorio'))
    atis = instituicao.objects.order_by('nome')
    periodo = request.GET.get('mes') or ''
    ati_id = int(request.GET['ati']) if (request.GET.get('ati') or '').isdigit() else None

    if request.GET.get('baixar') and periodo in periodos:
        ati = atis.filter(id=ati_id).first() if ati_id else None
        nome = f"evidencias_{periodo}{'_' + _limpo(ati.nome) if ati else ''}.zip"
        logger.info('Backup de evidências baixado por %s: mês %s, ATI %s',
                    request.user.username, periodo, ati.nome if ati else 'todas')
        resposta = StreamingHttpResponse(gerar_zip(_evidencias(periodo, ati_id)),
                                         content_type='application/zip')
        resposta['Content-Disposition'] = f'attachment; filename="{nome}"'
        resposta['X-Accel-Buffering'] = 'no'   # nginx repassa em fluxo, sem acumular o ZIP inteiro
        return resposta

    resumo = None
    if periodo in periodos:
        itens = list(_evidencias(periodo, ati_id))
        tamanho = 0
        for ev, _inst in itens:
            try:
                tamanho += ev.arquivo.size
            except (FileNotFoundError, OSError):
                pass
        resumo = {'arquivos': len(itens), 'mb': round(tamanho / (1024 * 1024), 1)}
    return render(request, 'portal/backup_evidencias.html', {
        'pagina_ativa': 'revisao', 'periodos': periodos, 'atis': atis,
        'periodo_sel': periodo, 'ati_sel': ati_id, 'resumo': resumo})
