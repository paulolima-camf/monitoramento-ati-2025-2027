# -*- coding: utf-8 -*-
"""Relatório mensal do finalístico — telas da ATI (Frente B, 30/09/2026).

Uma linha de `registro_entrega` por (meta padrão × região × período). Os campos abrem conforme
STATUS DA META × SITUAÇÃO EM RELAÇÃO AO PRAZO (regra da Irla — `camf/monitoramento_regras.py`); a
tela guarda tudo e o JavaScript mostra/esconde. Região travada pela conta. Evidências vão para o
banco, segmentadas por critério, e são baixadas pela CAMF pelo mesmo controle de `portal/arquivos.py`.

O registro é criado primeiro (com os campos de texto e os vínculos); as evidências (arquivos) são
anexadas na tela de edição, quando o registro já tem id — é lá que faz sentido subir arquivo por
critério e ver a prévia de nota.
"""
import os
import re
import uuid
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import FieldDoesNotExist
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from ati_camf.blocos import BLOCOS
from ati_camf.models import TIPO_PLANO_CHOICES, instituicao_regiao, plano, regiao
from ati_orc.models import atividade
from ati_acomp.models import espaco_participativo, espaco_participativo_atividade
from camf import catalogo_atividades as cat_ativ
from camf import catalogo_datas as cat
from camf import monitoramento_regras as regras
from camf.models import (EXTENSOES_EVIDENCIA, FORMATOS_EVIDENCIA_TEXTO, TIPO_EVIDENCIA_CHOICES,
                         criterio_qualidade_meta, meta_padrao_monitoramento,
                         meta_padrao_monitoramento_criterio, meta_prazo, meta_regra_quantidade,
                         registro_entrega, registro_entrega_atividade, registro_entrega_comentario_item,
                         registro_entrega_edicao, registro_entrega_espaco, registro_entrega_evidencia,
                         registro_entrega_historico)

from .views import e_gestor, escopo_do_usuario, instituicoes_do_usuario, msg_so_gestor
from . import edicao_campo

# Campos de texto do relatório (nome do input = nome do campo no model).
CAMPOS_TEXTO = ['justificativa', 'metodologia', 'desafios', 'estrategias', 'proximos_passos',
                'acomp_camf_descricao', 'comentario_entrega_ati']

# Trilha de auditoria por campo (item 3, 27/10/2026): campos do lado ATI que entram em
# `registro_entrega_edicao` quando mudam no salvamento normal — mesma lista que já é tratada como
# "preenchimento da ATI" em `_limpar_conteudo_preenchido`/`_CAMPOS_ESPELHO`, menos o que é derivado
# (notas, vínculos) ou nunca editado direto pela ATI.
CAMPOS_AUDITADOS_ATI = CAMPOS_TEXTO + ['situacao_execucao', 'situacao_prazo', 'dt_entrega',
                                       'qtd_metas_aplicadas', 'necessita_acomp_camf',
                                       'sem_demanda_no_mes']


def _serializar_valor_edicao(valor):
    """Representação em texto pra `registro_entrega_edicao.valor_anterior`/`valor_novo` — serve
    qualquer tipo de campo (texto, data, decimal, booleano) sem coluna tipada por tipo."""
    if valor is None or valor == '':
        return None
    return str(valor)


MINUTOS_AGRUPA_EDICAO = 30   # rodadas seguidas da mesma pessoa no mesmo campo viram uma linha só


def _registrar_edicoes(registro, valores_antigos, usuario, origem, campos=None):
    """Compara `valores_antigos` (snapshot de antes de aplicar o POST) com o valor ATUAL do
    `registro` (já salvo) e grava uma linha em `registro_entrega_edicao` por campo que mudou —
    trilha "quem preencheu o quê" (item 3, 27/10/2026). Chamar DEPOIS de `registro.save()`.

    Achados do teste do João (29/10/2026):
    - relê os campos do banco antes de comparar: `_aplicar_campos` deixa data/quantidade como
      TEXTO no objeto ("2026-09-10" ≠ date(2026, 9, 10)), e cada "Salvar" gerava uma linha nova
      de data de entrega mesmo sem mudança nenhuma;
    - o salvamento automático (a cada 2 s de digitação) também passa por aqui — senão ele gravava
      o texto antes do "Salvar" e a edição nunca aparecia. Pra não virar uma linha por pausa na
      digitação, a mesma pessoa mexendo no mesmo campo dentro de `MINUTOS_AGRUPA_EDICAO` atualiza
      a linha anterior em vez de abrir outra (e some com ela se voltou ao valor original)."""
    campos = campos or list(valores_antigos.keys())
    registro.refresh_from_db(fields=campos)
    _gravar_mudancas(registro, {
        campo: (_serializar_valor_edicao(valores_antigos.get(campo)),
                _serializar_valor_edicao(getattr(registro, campo)))
        for campo in campos}, usuario, origem)


def _registrar_edicoes_avulsas(registro, antes, depois, usuario, origem):
    """Mesma trilha para o que não é coluna de `registro_entrega` (pedido do João, 29/10/2026:
    critérios recusados e comentários por item da CAMF não tinham histórico). `antes`/`depois` =
    `{campo: texto ou None}`; campo ausente de um lado conta como None. Nomes de campo:
    'criterio:<id>' ('Recusado' ou None) e 'comentario_item:<tipo>' /
    'comentario_item:criterio:<id>' — rótulos em `_exibir_edicao`."""
    _gravar_mudancas(registro, {campo: (antes.get(campo), depois.get(campo))
                                for campo in set(antes) | set(depois)}, usuario, origem)


_ROTULOS_VINCULOS = {
    'outras_atividades': 'Outras atividades',
    'espacos_participativos': 'Espaços participativos',
    'processo_decisorio': 'Processo decisório',
}


def _estado_vinculos(registro):
    """Texto de Outras atividades, espaços participativos e processo decisório pra trilha (João,
    05/11/2026: esses três ficavam fora de "Edições de campo"). Não são colunas comuns de
    `registro_entrega` — vínculos M:N e o `n_entrega` lido pelo rótulo —, por isso entram via
    `_registrar_edicoes_avulsas`, com o valor já pronto pra exibir."""
    secundarias = (registro_entrega_atividade.objects
                   .filter(registro_entrega=registro, principal=False)
                   .select_related('atividade').order_by('atividade__codigo', 'atividade_id'))
    espacos = (registro_entrega_espaco.objects.filter(registro_entrega=registro)
               .select_related('espaco_participativo__categoria_espaco_participativo')
               .order_by('espaco_participativo__dt_inicio', 'espaco_participativo_id'))
    rotulo = None
    if registro.n_entrega is not None:
        rotulo = (meta_prazo.objects
                  .filter(meta_padrao_monitoramento=registro.meta_padrao_monitoramento,
                          n_entrega=registro.n_entrega, rotulo__isnull=False)
                  .values_list('rotulo', flat=True).first())

    def ativ(v):
        a = v.atividade
        return f'{a.codigo} — {a.descricao}' if a.codigo else a.descricao

    def esp(v):
        e = v.espaco_participativo
        prefixo = f'{e.id_externo} · ' if e.id_externo else ''
        return f'{prefixo}{e.categoria_exibicao} ({e.dt_inicio:%d/%m/%Y})'

    return {
        'outras_atividades': '; '.join(ativ(v) for v in secundarias) or None,
        'espacos_participativos': '; '.join(esp(v) for v in espacos) or None,
        'processo_decisorio': rotulo,
    }


def _gravar_mudancas(registro, mudancas, usuario, origem):
    """`mudancas` = `{campo: (antigo, novo)}` já serializados. Grava uma linha por campo que
    mudou, agrupando com a linha anterior da mesma pessoa (ver `_registrar_edicoes`)."""
    limite = timezone.now() - timedelta(minutes=MINUTOS_AGRUPA_EDICAO)
    novas = []
    for campo, (antigo, novo) in mudancas.items():
        if antigo == novo:
            continue
        ultima = (registro_entrega_edicao.objects
                  .filter(registro_entrega=registro, campo=campo).order_by('-dt_edicao', '-id').first())
        if (ultima and ultima.usuario_id == usuario.id and ultima.origem == origem
                and ultima.dt_edicao >= limite and ultima.valor_novo == antigo):
            if ultima.valor_anterior == novo:
                ultima.delete()
            else:
                registro_entrega_edicao.objects.filter(pk=ultima.pk).update(
                    valor_novo=novo, dt_edicao=timezone.now())
            continue
        novas.append(registro_entrega_edicao(
            registro_entrega=registro, usuario=usuario, campo=campo, origem=origem,
            valor_anterior=antigo, valor_novo=novo))
    if novas:
        registro_entrega_edicao.objects.bulk_create(novas)


def _descrever_evidencia(ev):
    if ev.tipo == 'produto_principal':
        slot = 'Produto principal'
    elif ev.tipo == 'criterio' and ev.criterio_qualidade_meta_id:
        slot = f'Critério "{ev.criterio_qualidade_meta.nome}"'
    else:
        slot = ev.get_tipo_display()
    return f'{slot}: {ev.nome_exibicao}'[:2000]


def _registrar_evidencia(registro, ev, usuario, origem, removida=False):
    """Quem anexou/removeu qual arquivo, em qual slot (achado do João, 29/10/2026) — sem schema
    novo: vai pra mesma `registro_entrega_edicao`, com `campo='evidencia:<id>'`."""
    descricao = _descrever_evidencia(ev)
    registro_entrega_edicao.objects.create(
        registro_entrega=registro, usuario=usuario, campo=f'evidencia:{ev.id}', origem=origem,
        valor_anterior=descricao if removida else None, valor_novo=None if removida else descricao)


def _anexado_por(registro):
    """`{evidencia_id: 'Fulano em dd/mm HH:MM'}` — a partir dos registros de anexo acima."""
    mapa = {}
    for e in (registro_entrega_edicao.objects
              .filter(registro_entrega=registro, campo__startswith='evidencia:', valor_novo__isnull=False)
              .select_related('usuario').order_by('dt_edicao')):
        ev_id = e.campo.split(':', 1)[1]
        if ev_id.isdigit():
            mapa[int(ev_id)] = f'{_nome_usuario_edicao(e.usuario)} em {e.dt_edicao:%d/%m %H:%M}'
    return mapa


def _nome_usuario_edicao(usuario):
    return usuario.get_full_name() or usuario.username


def _legendas_edicao(registro, campos):
    """`{'campo': 'Preenchido por Fulano em dd/mm HH:MM'}` — última edição de cada campo em
    `campos`, pra legenda abaixo do campo na tela (item 3). Os campos auditados de cada lado
    (`CAMPOS_AUDITADOS_ATI` aqui, o equivalente no `revisao.py`) não se repetem entre ATI e CAMF,
    então não precisa filtrar por `origem` aqui — só a seção de histórico completo precisa."""
    qs = (registro_entrega_edicao.objects.filter(registro_entrega=registro, campo__in=campos)
          .select_related('usuario').order_by('campo', '-dt_edicao'))
    legendas, vistos = {}, set()
    for e in qs:
        if e.campo in vistos:
            continue
        vistos.add(e.campo)
        legendas[e.campo] = f'Preenchido por {_nome_usuario_edicao(e.usuario)} em {e.dt_edicao:%d/%m %H:%M}'
    return legendas


MINUTOS_EXPIRA_PREENCHIMENTO = 10   # item 3b (27/10/2026) — rede de segurança pra aba fechada/crash


def _quem_esta_editando(registro, excluir_usuario_id=None):
    """`{'usuario': ..., 'desde': ...}` se outra pessoa (não `excluir_usuario_id`) tem a ficha
    marcada como "em preenchimento" AGORA (heartbeat dentro de `MINUTOS_EXPIRA_PREENCHIMENTO` min)
    — senão `None`. Item 3b, indicador de presença, sem schema de lock de verdade: só avisa."""
    if not registro.editando_por_id or not registro.editando_desde:
        return None
    if registro.editando_por_id == excluir_usuario_id:
        return None
    if timezone.now() - registro.editando_desde > timedelta(minutes=MINUTOS_EXPIRA_PREENCHIMENTO):
        return None
    return {'usuario': registro.editando_por, 'desde': registro.editando_desde}


def _marcar_em_preenchimento(registro, usuario):
    """Marca/renova o heartbeat — chamado ao abrir a ficha (GET) e a cada heartbeat JS."""
    registro.editando_por = usuario
    registro.editando_desde = timezone.now()
    registro.save(update_fields=['editando_por', 'editando_desde'])


def _historico_edicoes(registro, ocultar_camf=False):
    """Linha do tempo completa de `registro_entrega_edicao` pra seção recolhível no fim da ficha
    (item 3). `ocultar_camf=True` (lado ATI, enquanto a revisão daquele ciclo for rascunho — mesma
    régua de `_oculta_status_da_ati`) tira as edições `origem='camf'` da lista: sem isso, a ATI
    veria em tempo real o que a CAMF está mexendo antes da devolução oficial. O lado CAMF nunca usa
    esse filtro — já vê a ficha da ATI inteira assim que enviada, sem ocultação."""
    qs = registro_entrega_edicao.objects.filter(registro_entrega=registro).select_related('usuario')
    if ocultar_camf:
        qs = qs.exclude(origem='camf')
    edicoes = list(qs.order_by('-dt_edicao', '-id'))
    for e in edicoes:
        e.campo_exibido, e.valor_anterior_exibido, e.valor_novo_exibido = _exibir_edicao(e)
        e.quem_exibido = _nome_usuario_edicao(e.usuario)
    return edicoes


_ROTULOS_COMENTARIO_ITEM = {'produto_principal': 'produto principal', 'prazo': 'prazo',
                            'quantidade': 'quantidade'}


def _nome_criterio_edicao(campo):
    """'criterio:<id>' -> '"Dados de Participação"' (ou o próprio campo, se o critério sumiu)."""
    cid = campo.split(':', 1)[1]
    nome = (criterio_qualidade_meta.objects.filter(pk=cid).values_list('nome', flat=True).first()
            if cid.isdigit() else None)
    return f'"{nome}"' if nome else campo


def _avisos_sem_data(grupo):
    """`{meta_id: {'par': '17', 'processos': [1, 2, 3]}}` para as metas 100% sem data do grupo —
    alimenta o aviso da ficha ao marcar "Concluída" (pedido do João, 29/10/2026): sem data, a meta
    entra na nota do trimestre do mês do relatório; e, no par 7 ↔ 17 (padrão) / 7 ↔ 14 (R1/R2),
    nos processos 1 a 3, a outra meta do par passa a ser cobrada no mesmo trimestre
    (`portal.revisao._pares_complementares_pendentes`). `par` vazio = meta sem par."""
    com_data = set(meta_prazo.objects
                   .filter(meta_padrao_monitoramento__grupo_plano_trabalho=grupo, data_prevista__isnull=False)
                   .values_list('meta_padrao_monitoramento_id', flat=True))
    metas = (meta_padrao_monitoramento.objects
             .filter(grupo_plano_trabalho=grupo, espelha_meta__isnull=True)
             .exclude(id__in=com_data).select_related('sugere_processo_de'))
    avisos = {}
    for meta in metas:
        avisos[meta.id] = {'par': '', 'processos': []}
    for comp in metas:
        if comp.sugere_processo_de_id is None:
            continue
        processos = sorted(meta_prazo.objects.filter(meta_padrao_monitoramento=comp, rotulo__isnull=False)
                           .values_list('n_entrega', flat=True))
        avisos[comp.id] = {'par': comp.sugere_processo_de.codigo, 'processos': processos}
        if comp.sugere_processo_de_id in avisos:
            avisos[comp.sugere_processo_de_id] = {'par': comp.codigo, 'processos': processos}
    return avisos


def _comentarios_anteriores(registro):
    """Comentários da ATI sobre a entrega arquivados em devolutivas anteriores (03/11/2026): a
    devolução limpa o campo e grava o texto na trilha como edição `origem='camf'` (ver
    `portal.revisao.revisao_devolver_view`). Do mais antigo pro mais recente."""
    return list(registro_entrega_edicao.objects
                .filter(registro_entrega=registro, campo='comentario_entrega_ati', origem='camf',
                        valor_novo__isnull=True)
                .exclude(valor_anterior__isnull=True).exclude(valor_anterior='')
                .order_by('dt_edicao', 'id'))


def _exibir_edicao(edicao):
    """(rótulo do campo, valor anterior, valor novo) como a tela mostra — a tabela guarda o nome
    da coluna e o valor cru (`situacao_execucao`, `concluida`, `True`, `2026-09-10`). Anexos
    (`campo='evidencia:<id>'`, ver `_registrar_evidencia`) já guardam o texto pronto."""
    if edicao.campo == 'comentario_entrega_ati' and edicao.origem == 'camf':
        return 'Comentário sobre a entrega (arquivado na devolutiva)', edicao.valor_anterior, None
    if edicao.campo.startswith('evidencia:'):
        return 'Evidência', edicao.valor_anterior, edicao.valor_novo
    if edicao.campo in _ROTULOS_VINCULOS:
        return _ROTULOS_VINCULOS[edicao.campo], edicao.valor_anterior, edicao.valor_novo
    if edicao.campo.startswith('criterio:'):
        def situacao(valor):
            return valor or 'Aceito'
        return (f'Critério {_nome_criterio_edicao(edicao.campo)}', situacao(edicao.valor_anterior),
                situacao(edicao.valor_novo))
    if edicao.campo.startswith('comentario_item:'):
        item = edicao.campo.split(':', 1)[1]
        rotulo = (f'critério {_nome_criterio_edicao(item)}' if item.startswith('criterio:')
                  else _ROTULOS_COMENTARIO_ITEM.get(item, item))
        return f'Comentário — {rotulo}', edicao.valor_anterior, edicao.valor_novo
    try:
        f = registro_entrega._meta.get_field(edicao.campo)
    except FieldDoesNotExist:
        return edicao.campo, edicao.valor_anterior, edicao.valor_novo
    opcoes = {str(k): v for k, v in f.flatchoices}

    def valor(bruto):
        if bruto is None:
            return None
        if opcoes:
            return opcoes.get(bruto, bruto)
        if f.get_internal_type() == 'BooleanField':
            return 'Sim' if bruto == 'True' else 'Não'
        if f.get_internal_type() == 'DateField' and len(bruto) == 10:
            return f'{bruto[8:10]}/{bruto[5:7]}/{bruto[:4]}'
        return bruto

    return f.verbose_name, valor(edicao.valor_anterior), valor(edicao.valor_novo)

# Estados de rascunho a partir dos quais dá pra clicar "Enviar" no panorama (Fase 1c, item I,
# 15/10/2026): enviar incompleto passou a ser permitido, com alerta — deixou de exigir
# 'rascunho_completo' sozinho.
RASCUNHO_ENVIAVEL = ('rascunho_completo', 'rascunho_incompleto')


_RE_NUM_CODIGO = re.compile(r'(\D*)(\d+)')


def _chave_codigo(codigo):
    """Ordena '1','2'...'10'...'18' numericamente, não como texto (achado do João, 13/10/2026:
    "10" vinha antes de "2"). Também serve pra 'PI-1'...'PI-6' (prefixo + número)."""
    m = _RE_NUM_CODIGO.match(codigo or '')
    return (m.group(1), int(m.group(2))) if m else (codigo or '', 0)


# Texto real do Dicionário de Metas (colunas "Datas", confirmado com o João em 13/10/2026) pras
# metas sem data com tratamento próprio — nenhuma delas é "sob demanda" de verdade (isso é só a
# 8/11, padrão, e a 8, r1r2): são prazos relativos a um evento (o "ciclo do espaço decisório"), só
# não calculáveis hoje porque o sistema não registra a data desse evento ainda. Chave por
# (grupo, código) — códigos iguais podem significar coisas diferentes entre os grupos (ver
# camf/models.py, docstring de meta_padrao_monitoramento).
_OBSERVACAO_META_ESPECIAL = {
    ('padrao', '7'): '10 dias após o ciclo do espaço decisório',
    # 16/13 (r1r2): confirmado com a Irla em 14/10/2026 — fica no último mês do trimestre de
    # referência (já era assim, sem mudança; a 0016 tinha mudado a 17/14 por engano — revertido).
    ('padrao', '16'): '1 dia após a EG (só no último mês do trimestre)',
    ('padrao', '17'): '10 dias antes da EG',
    ('r1r2', '7'): '10 dias após o ciclo do espaço decisório',
    ('r1r2', '13'): '1 dia após a EG (só no último mês do trimestre)',
    ('r1r2', '14'): '10 dias antes do ciclo do espaço decisório',
    ('padrao', 'PI-3'): 'Mensal',
    ('r1r2', 'PI-3'): 'Mensal',
}


def _inst_unica(insts):
    return insts.first() if insts.count() == 1 else None


def _sigla(inst):
    """A sigla do bloco a partir do nome da instituição (ADAI/NACAB/GUAICUY/IBGP)."""
    nome = inst.nome.strip().upper()
    return next((k for k in BLOCOS if k in nome), nome)


def _regioes_da_conta(inst):
    return regiao.objects.filter(instituicao_regiao__instituicao=inst).distinct().order_by('codigo')


def _contexto(request, insts, extra=None):
    ctx = {'instituicao_atual': escopo_do_usuario(request.user, insts), 'pagina_ativa': 'relatorio'}
    ctx.update(extra or {})
    return ctx


def _espacos_do_mes_ref(inst, periodo_avaliatorio):
    """Lista de espaços participativos SELECIONÁVEIS no relatório mensal: TODOS os da ATI, de
    qualquer mês. Entre 19/10 e 24/11/2026 mostrava só os do mês de referência; as ATIs pediram
    o contrário (24/11/2026) — o relatório de agosto às vezes precisa de um espaço de setembro.
    `periodo_avaliatorio` segue no parâmetro só para não mexer nas chamadas."""
    qs = espaco_participativo.objects.filter(atividade__plano__instituicao=inst)
    return list(qs.select_related('atividade', 'categoria_espaco_participativo'))


def _ordenar_espacos(espacos):
    """Ordena pelo `id_externo` (o número que a ATI conhece), numérico quando der; sem id por último."""
    def chave(e):
        ext = (e.id_externo or '').strip()
        if not ext:
            return (2, 0, '', e.id)
        return (0, int(ext), '', e.id) if ext.isdigit() else (1, 0, ext.lower(), e.id)
    return sorted(espacos, key=chave)


MOTIVO_SUGESTAO = {
    'atividade': 'mesma atividade principal da ficha',
    'meta': 'atividade principal do espaço é desta meta',
    'secundaria': 'uma atividade secundária do espaço é desta meta',
}


def _espacos_sugeridos(espacos, principal):
    """{espaco_id: motivo} dos espaços que casam com a ficha por dado estruturado (19/11/2026):
    atividade principal igual, atividade principal da mesma meta, ou atividade SECUNDÁRIA da mesma
    meta. Nunca por texto/município. É só sugestão — quem grava é o checkbox."""
    meta_id = getattr(principal, 'meta_id', None)
    if not meta_id or not espacos:
        return {}
    metas_sec = {}
    for eid, mid in (espaco_participativo_atividade.objects
                     .filter(espaco_participativo_id__in=[e.id for e in espacos])
                     .values_list('espaco_participativo_id', 'atividade__meta_id')):
        metas_sec.setdefault(eid, set()).add(mid)
    sugeridos = {}
    for e in espacos:
        if e.atividade_id == principal.id:
            sugeridos[e.id] = 'atividade'
        elif e.atividade_id and e.atividade.meta_id == meta_id:
            sugeridos[e.id] = 'meta'
        elif meta_id in metas_sec.get(e.id, ()):
            sugeridos[e.id] = 'secundaria'
    return sugeridos


def _registros_da_conta(insts):
    regioes = regiao.objects.filter(instituicao_regiao__instituicao__in=insts)
    return (registro_entrega.objects.filter(regiao__in=regioes)
            .select_related('meta_padrao_monitoramento', 'regiao'))


def _registro_carryover(registros, periodo=None):
    """Fase 4, redesenhado 22/10/2026 e CORRIGIDO 23/10/2026 (achado real do João testando o
    IBGP: enviou a ficha de agosto como "Em Andamento" e, em setembro, o painel mostrou a MESMA
    ficha como "atrasada" em vez de abrir uma Ficha B separada). Causa: a 1ª versão distinguia
    "nativo" de "resolução tardia" comparando o mês de `dt_criacao` contra o mês do próprio
    `periodo_avaliatorio` — mas o fluxo normal é justamente preencher no mês SEGUINTE (agosto é
    preenchido em setembro, ou mais tarde ainda), então o único registro existente (o nativo de
    verdade) sempre tinha `dt_criacao` num mês posterior ao do período, e a função o confundia com
    "resolução tardia" mesmo sem existir nenhuma segunda ficha.

    Critério novo, sem depender de calendário: nativo é simplesmente o PRIMEIRO registro criado
    pra aquele (meta, região, período) — qualquer outro só existe por causa do fluxo explícito de
    carry-over (link "Atrasada desde" → "Registrar", `atrasada=1`), nunca por acidente, então
    ordenar por `dt_criacao` continua seguro. Devolve o mais recente dos registros POSTERIORES ao
    primeiro, ou `None` quando só existe (no máximo) o nativo. `periodo` não é mais usado — mantido
    como parâmetro só pra não quebrar quem ainda passa (nenhum cálculo depende dele)."""
    ordenados = sorted(registros, key=lambda r: r.dt_criacao)
    return ordenados[-1] if len(ordenados) > 1 else None


def _eh_registro_nativo(registro):
    """23/10/2026 — mesmo critério de `_registro_carryover` (ver lá o porquê da correção):
    `registro` é o nativo quando é o PRIMEIRO (mais antigo `dt_criacao`) entre todos os registros
    do mesmo (meta, região, período avaliatório) — nunca pela comparação de mês calendário, que
    confundia o preenchimento normal (sempre no mês seguinte ao período) com uma resolução
    tardia."""
    irmaos = registro_entrega.objects.filter(
        meta_padrao_monitoramento=registro.meta_padrao_monitoramento, regiao=registro.regiao,
        periodo_avaliatorio=registro.periodo_avaliatorio)
    mais_antigo = min(irmaos, key=lambda r: r.dt_criacao, default=None)
    return mais_antigo is not None and mais_antigo.pk == registro.pk


def _nota_trimestre_ati(regioes_mostrar, trimestre_label, grupo, meses_trimestre):
    """Fase 6, item H (19/10/2026) — "Ver nota do trimestre" do lado da própria ATI: reaproveita o
    MESMO motor que o Consolidado da CAMF usa (`portal.revisao._notas_do_trimestre`, inclui a
    linha sintética "Não Entregue" e a trava definitiva de entrega tardia, item E), só agregando
    por TODAS as regiões da instituição (ex. Guaicuy R4+R5) em vez de uma região escolhida
    livremente pela CAMF. Sem ações de devolver/desconsiderar — essa visão é só leitura."""
    from portal.revisao import _notas_do_trimestre, _oculta_status_da_ati, _entregas_atrasadas_fora_do_trimestre
    combinados = {'anexo_i1': [], 'participacao_informada': []}
    atrasadas_combinadas = {'anexo_i1': [], 'participacao_informada': []}
    for reg_obj in regioes_mostrar:
        blocos, _resultados, _resultados_sem = _notas_do_trimestre(
            reg_obj, trimestre_label, grupo, meses_trimestre)
        atrasadas = _entregas_atrasadas_fora_do_trimestre(reg_obj, grupo, meses_trimestre)
        for chave in combinados:
            combinados[chave].extend(blocos.get(chave, []))
            atrasadas_combinadas[chave].extend(atrasadas.get(chave, []))

    # Achado 19/10/2026: "Incompleto"/"Rejeitado" ainda são só um rascunho de veredito enquanto a
    # CAMF não devolver de fato (mesma régua do panorama principal, `estado_de`/
    # `_relatorio_estado_pill.html`) — a própria ATI não pode ver esse rascunho aqui antes da
    # devolução. Marca a linha pra o template mostrar "Pendente" no lugar.
    for linha in combinados['anexo_i1'] + combinados['participacao_informada']:
        if linha['tipo'] == 'registro':
            reg = linha['reg']
            oculto = _oculta_status_da_ati(reg)
            linha['oculta_status'] = oculto
            # "Rejeitado" zera nota_item de verdade e na hora (ver portal.revisao, item C) — mas
            # enquanto não devolvida, isso ainda é só rascunho interno (achado 19/10/2026): usa o
            # snapshot de ANTES da rejeição (nota_item_pre_rejeicao e companhia) tanto na linha
            # quanto na soma do trimestre abaixo, não o 0 oficial — senão a nota do trimestre
            # inteiro já cairia antes da CAMF decidir de fato devolver.
            if oculto and reg.status == 'rejeitado' and not linha['desconsiderada']:
                linha['nota_contribuicao'] = reg.nota_item_pre_rejeicao
                linha['nota_contribuicao_sem_pesquisa'] = reg.nota_item_sem_pesquisa_pre_rejeicao
            linha['nota_oculta_tambem'] = oculto and reg.status == 'rejeitado' and reg.nota_item_pre_rejeicao is None
            # Janela de complementação aberta (Fase 5, item E, confirmado 17/10/2026 — "precisa
            # aparecer marcada... pra ATI enxergar de relance, sem precisar abrir a meta, que
            # aquele item do trimestre ainda está pendente de resposta dela"). Só existe depois de
            # devolvida (`complementacao_prazo` só é gravado na devolução), então não conflita com
            # o mascaramento de status acima — nesse ponto `oculta_status` já é False.
            linha['complementacao_prazo'] = reg.complementacao_prazo
            if reg.complementacao_prazo:
                linha['complementacao_dias_restantes'] = (reg.complementacao_prazo - timezone.now().date()).days

    def _media_ponderada(linhas, campo):
        validas = [l for l in linhas if l[campo] is not None]
        soma_peso = sum(l['peso'] for l in validas)
        soma_ponderada = sum(l['peso'] * l[campo] for l in validas)
        return soma_ponderada / soma_peso if soma_peso else None

    # Item 11 (27/10/2026): "Nota Final com Pesquisa de Satisfação" combinando mais de uma região
    # (ex. Guaicuy R4+R5) — a nota da pesquisa é manual POR REGIÃO (mesma chave do Consolidado),
    # então a contribuição (peso 0,15) só é exata se TODAS as regiões envolvidas já tiverem a nota
    # cadastrada; sem isso, fica "—" (pendente) em vez de um número que ignoraria região faltante.
    def _resultado_com_pesquisa(linhas, chave):
        from decimal import Decimal
        from portal.revisao import _nota_pesquisa_do_trimestre
        validas = [l for l in linhas if l['nota_contribuicao'] is not None]
        if not validas:
            return None
        def _regiao_da_linha(l):
            return l['reg'].regiao_id if l['tipo'] == 'registro' else l['regiao'].id
        pesquisa_por_regiao = {r.id: _nota_pesquisa_do_trimestre(r, trimestre_label).get(chave)
                               for r in regioes_mostrar}
        if any(pesquisa_por_regiao.get(_regiao_da_linha(l)) is None for l in validas):
            return None
        soma_peso = sum(l['peso'] for l in validas)
        soma_base = sum(l['peso'] * l['nota_contribuicao'] for l in validas)
        soma_pesquisa = sum(l['peso'] * pesquisa_por_regiao[_regiao_da_linha(l)] for l in validas)
        return soma_base / soma_peso + Decimal('0.15') * (soma_pesquisa / soma_peso)

    from datetime import date as _date

    def _ordem(l):
        if l['tipo'] == 'registro':
            return (_chave_codigo(l['reg'].meta_padrao_monitoramento.codigo), l['reg'].dt_prevista or _date.min)
        return (_chave_codigo(l['meta'].codigo), l['data_prevista'] or _date.min)

    resultados, resultados_sem, resultados_com_pesquisa = {}, {}, {}
    # 23/10/2026 (Fase 8b, item E): volta a ser UMA lista só por bloco — "registro" e
    # "nao_entregue" juntos, ordenados numericamente pelo código da meta (não mais separados em
    # duas tabelas, Fase 8 item B já tinha unificado a renderização; isso fecha a ordenação na
    # origem). Cada região já vem ordenada de `_notas_do_trimestre`; reordena de novo aqui só
    # porque mais de uma região pode ter sido combinada (ex. Guaicuy R4+R5).
    for chave, linhas in combinados.items():
        resultados[chave] = _media_ponderada(linhas, 'nota_contribuicao')
        resultados_sem[chave] = _media_ponderada(linhas, 'nota_contribuicao_sem_pesquisa')
        resultados_com_pesquisa[chave] = _resultado_com_pesquisa(linhas, chave)
        linhas.sort(key=_ordem)
    return combinados, resultados, resultados_sem, atrasadas_combinadas, resultados_com_pesquisa


ORDEM_PLANOS = ['Anexo I.1', 'Participação Informada']


def _painel_do_mes(insts, regioes_mostrar, ano, mes):
    """As linhas da tabela do mês do panorama "Relatório mensal" — extraído de
    `relatorio_lista_view` em 30/10/2026, SEM mudar a lógica, para o PDF do Relatório do Mês
    (`portal/relatorio_pdf.py`) usar exatamente as mesmas metas, na mesma ordem, que a ATI vê na
    tela. Devolve `feitos` (registro nativo por (região, meta)), `planos`/`sem_planos` (linhas
    por Plano de Trabalho) e os contadores `total`/`feitas`."""
    mes_sel = cat.mes_valor(ano, mes)

    # registro existente por (regiao_id, meta_id) neste mês — 24/10/2026, achado do João: quando
    # existe mais de um registro pro mesmo (região, meta, mês) — a ficha NATIVA (enviada no mês
    # certo) e uma Ficha B de resolução tardia (carry-over, Fase 4/8) ainda não concluída — a
    # tabela principal do mês deve sempre mostrar a NATIVA (a enviada na época, travada pra
    # edição), nunca a de resolução tardia. Essa só aparece no quadro "Ver nota do trimestre" e,
    # enquanto não enviada, como a ficha editável atrás da linha "Atrasada desde <mês>". Sem isso,
    # a ordem de iteração do banco decidia por acaso qual das duas "ganhava" a célula da tabela —
    # mascarando o atraso quando a Ficha B (criada depois) vencia.
    feitos = {}
    for r in sorted(_registros_da_conta(insts).filter(periodo_avaliatorio=mes_sel),
                    key=lambda r: r.dt_criacao):
        chave = (r.regiao_id, r.meta_padrao_monitoramento_id)
        if chave not in feitos:   # a primeira (mais antiga) é a nativa — nunca sobrescrita depois
            feitos[chave] = r

    def eh_pi(meta):
        return meta.codigo.upper().startswith('PI')

    def estado_de(registro):
        """Indicador de "preenchida" (Fase 2, 08/10, ajustado 13/10): reflete completude do
        rascunho E o veredito da CAMF (`status`, módulo de revisão do Paulo —
        `portal/revisao.py`), não só se existe registro. `status='incompleto'` é o retorno da
        CAMF (reabre a edição, ver `revisao.revisao_detalhe_view`) — nome igual ao do rascunho sem
        campo, mas estados diferentes, por isso o rótulo na tela diferencia ("Devolvido pela CAMF"
        vs "Rascunho"). **Registro existe mas a ATI ainda não escolheu nada** (`situacao_execucao`/
        `situacao_prazo` em "—escolha—", achado do João 13/10): conta como "vazio" igual a não ter
        registro — "Incompleto" fica reservado pra quando já tem alguma escolha feita mas falta
        outro campo exigido por ela (`_campos_faltando` continua servindo o aviso do formulário
        normalmente; aqui é só o rótulo do panorama que trata esse caso específico como vazio)."""
        if registro is None:
            return 'vazio'
        # Fase 5, item C/G (16/10/2026): status 'incompleto'/'rejeitado' sozinho NÃO significa mais
        # devolvida — desde que a Avaliação da Meta parou de zerar `enviado_em` direto (item C), um
        # veredito pode ficar salvo como rascunho/represado sem nunca ter sido de fato devolvido.
        # "Devolvido" só quando o Consolidado JÁ reabriu de verdade (enviado_em nulo de novo).
        if registro.status in ('incompleto', 'rejeitado') and registro.enviado_em is None:
            return 'devolvido'
        if not registro.situacao_execucao or not registro.situacao_prazo:
            return 'vazio'
        if registro.enviado_em is None:
            return 'rascunho_completo' if not _campos_faltando(registro) else 'rascunho_incompleto'
        if registro.status == 'validado':
            return 'validado'
        if registro.status == 'rejeitado':
            return 'rejeitado'
        if registro.status == 'pendente' and _campos_faltando(registro):
            # Enviado mesmo incompleto (item I, Fase 1c, 15/10/2026) — ainda sem revisão da CAMF.
            return 'enviado_incompleto'
        return 'enviado_pendente'

    def faltando_rotulos(registro):
        """Só os rótulos (sem a chave) — alimenta o `confirm()` do botão Enviar quando incompleto
        (item I, Fase 1c)."""
        return [f['rotulo'] for f in _campos_faltando(registro)] if registro else []

    ORDEM = ORDEM_PLANOS
    planos = {k: [] for k in ORDEM}        # metas do mês, por plano
    sem_planos = {k: [] for k in ORDEM}    # metas sem data fixa, por plano
    total = feitas = 0
    for reg in regioes_mostrar:
        # Preview (13/10/2026, pedido do João, permanente): mostra TODA meta do catálogo, mesmo
        # fora da janela — só não fica clicável, com "Disponível a partir de <mês>" no lugar da
        # entrega. Só as ATIVAS entram na conta de "X de Y preenchidas" do cabeçalho.
        info_por_meta = cat.metas_do_mes_com_preview(ano, mes, reg)
        for meta, info in sorted(info_por_meta.items(), key=lambda kv: _chave_codigo(kv[0].codigo)):
            registro = feitos.get((reg.id, meta.id))
            estado = estado_de(registro)
            if info['ativo']:
                # Achado do João, 16/10/2026: a janela de uma meta pode abrir ANTES do mês exato
                # da entrega (início do trimestre, ou pra fechar o "buraco" de ciclo longo —
                # `_janelas_todas_entregas`), de propósito, pra ATI já ver a obrigação chegando. O
                # rótulo "Vence este mês" só vale quando a `data_prevista` cai de fato no mês
                # visualizado — senão é só uma prévia de um mês futuro, com a data literal.
                entregas = [{'data_prevista': p.data_prevista, 'n_entrega': p.n_entrega,
                            'vence_neste_mes': bool(p.data_prevista)
                                               and (p.data_prevista.year, p.data_prevista.month) == (ano, mes)}
                           for p in info['prazos']]
                # Fase 8b, item D (23/10/2026): avisa no botão "Enviar" quando esta meta vence
                # neste mês e a Execução não está Concluída — é o envio (não o salvar rascunho)
                # que efetivamente gera a pendência "Atrasada" nos meses seguintes (item C).
                gera_atraso = bool(registro and registro.situacao_execucao
                                   and registro.situacao_execucao != 'concluida'
                                   and any(e['vence_neste_mes'] for e in entregas))
                linha = {'meta': meta, 'regiao': reg, 'entregas': entregas,
                         'registro': registro, 'preenchida': registro is not None,
                         'estado': estado, 'pode_enviar': estado in RASCUNHO_ENVIAVEL,
                         'faltando': faltando_rotulos(registro), 'disponivel': True,
                         'gera_atraso': gera_atraso}
                total += 1
                feitas += 1 if registro else 0
            else:
                ano_p, mes_p = info['a_partir']
                linha = {'meta': meta, 'regiao': reg, 'entregas': [],
                         'observacao': f'Disponível a partir de {cat.mes_display(ano_p, mes_p)}',
                         'registro': registro, 'preenchida': registro is not None,
                         'estado': estado, 'pode_enviar': False, 'disponivel': False}
            planos['Participação Informada' if eh_pi(meta) else 'Anexo I.1'].append(linha)

        # Metas sem data com tratamento próprio (meta 7 — rótulo; 16 — periodicidade; 17 — nota de
        # redundância): entram na tabela normal do mês, não no destaque "Sob Demanda" (13/10/2026).
        # Fora da janela (só a meta 16 bloqueia algum mês hoje), continua aparecendo, só não
        # clicável — mesmo tratamento de preview das metas datadas acima.
        for meta in sorted(cat.metas_especiais_sem_data(reg), key=lambda m: _chave_codigo(m.codigo)):
            registro = feitos.get((reg.id, meta.id))
            estado = estado_de(registro)
            liberada = cat.metas_sem_data_liberada_no_mes(meta, ano, mes, reg.grupo_plano_trabalho)
            if liberada:
                padrao_fallback = 'Mensal' if meta.periodicidade_sem_data == 'mensal' else 'Sob demanda'
                observacao = _OBSERVACAO_META_ESPECIAL.get(
                    (reg.grupo_plano_trabalho, meta.codigo), padrao_fallback)
            else:
                ano_p, mes_p = cat.proxima_liberacao_sem_data(meta, ano, mes, reg.grupo_plano_trabalho)
                observacao = f'Disponível a partir de {cat.mes_display(ano_p, mes_p)}'
            planos['Participação Informada' if eh_pi(meta) else 'Anexo I.1'].append(
                {'meta': meta, 'regiao': reg, 'entregas': [], 'observacao': observacao,
                 'registro': registro, 'preenchida': registro is not None, 'estado': estado,
                 'pode_enviar': liberada and estado in RASCUNHO_ENVIAVEL,
                 'faltando': faltando_rotulos(registro), 'disponivel': liberada})
            if liberada:
                total += 1
                feitas += 1 if registro else 0

        # Metas "espelho" (meta 12 → entrega 4 da meta 7): só aparecem quando a meta de origem já
        # tem registro neste mês/região — sincronizadas automaticamente, a ATI não as preenche.
        for meta_espelho in meta_padrao_monitoramento.objects.filter(
                grupo_plano_trabalho=reg.grupo_plano_trabalho, espelha_meta__isnull=False):
            fonte = registro_entrega.objects.filter(
                meta_padrao_monitoramento=meta_espelho.espelha_meta, regiao=reg,
                n_entrega=meta_espelho.espelha_n_entrega, periodo_avaliatorio=mes_sel).first()
            if fonte is None:
                continue
            registro = _sincronizar_espelho(meta_espelho, fonte)
            estado = estado_de(registro)
            planos['Participação Informada' if eh_pi(meta_espelho) else 'Anexo I.1'].append(
                {'meta': meta_espelho, 'regiao': reg, 'entregas': [],
                 'observacao': f'Mesmos dados da meta {meta_espelho.espelha_meta.codigo} '
                               f'(entrega {meta_espelho.espelha_n_entrega})',
                 'registro': registro, 'preenchida': True, 'estado': estado,
                 'pode_enviar': estado in RASCUNHO_ENVIAVEL,
                 'faltando': faltando_rotulos(registro), 'disponivel': True})
            total += 1
            feitas += 1

        # Lista "Sob Demanda": metas sem data genuinamente sob demanda (11) ou mistas (8 — entrega
        # datada já cumprida + uma sem data) — exclui as de tratamento próprio e as espelho acima.
        for meta in sorted(cat.metas_sob_demanda(reg), key=lambda m: _chave_codigo(m.codigo)):
            if not cat.sob_demanda_no_mes(meta, ano, mes):
                continue  # mista ainda com entrega datada por vir — está na tabela do mês (11/11/2026)
            registro = feitos.get((reg.id, meta.id))
            liberada = cat.metas_sem_data_liberada_no_mes(meta, ano, mes, reg.grupo_plano_trabalho)
            estado = estado_de(registro)
            sem_planos['Participação Informada' if eh_pi(meta) else 'Anexo I.1'].append(
                {'meta': meta, 'regiao': reg, 'liberada': liberada, 'registro': registro,
                 'preenchida': registro is not None, 'estado': estado,
                 'pode_enviar': estado in RASCUNHO_ENVIAVEL,
                 'faltando': faltando_rotulos(registro)})

        # Carry-over (Fase 4, redesenhado 14/10/2026, caso real ADAI; 22/10/2026: resolução tardia
        # vira registro PRÓPRIO — ver `_registro_carryover`; 23/10/2026, Fase 8b item C, exemplo da
        # meta 15/ADAI: só conta como "atrasada" quando a ATI já reconheceu isso de propósito — uma
        # ficha ENVIADA com Execução "Em Andamento"/"Não Iniciada". Rascunho não enviado, ou nunca
        # tocado, não gera o aviso aqui — continua visível só no quadro "Ver nota do trimestre"
        # (item A/F da Fase 8b, que agora mostra toda entrega vigente, vencida ou não), não é
        # "sumiço"). O rascunho NATIVO (criado dentro do próprio mês do período) nunca é
        # reaberto/sobrescrito por este fluxo — a linha aponta sempre pro registro de carry-over
        # (se já existir uma tentativa) ou, se não existir nenhum ainda, pro "novo" (que cria o
        # primeiro, sem tocar no nativo).
        for p in cat.prazos_vencidos(ano, mes, reg.grupo_plano_trabalho):
            meta = p.meta_padrao_monitoramento
            periodo_original = cat.mes_valor(p.data_prevista.year, p.data_prevista.month)
            registros_periodo = list(_registros_da_conta(insts).filter(
                meta_padrao_monitoramento=meta, regiao=reg, periodo_avaliatorio=periodo_original))
            # 03/11/2026, achado do João (teste da NACAB): a condição aceitava ficha enviada como
            # CONCLUÍDA — outubro concluído no prazo e enviado em novembro aparecia em novembro como
            # "Concluída (atrasada desde outubro)". Só gera a linha a ficha enviada SEM concluir.
            if not any(r.enviado_em and r.situacao_execucao and r.situacao_execucao != 'concluida'
                       for r in registros_periodo):
                continue  # nada enviado reconhecendo a pendência ainda — não é "atrasada" no painel
            # 24/10/2026, correção do João: resolver (Execução=Concluída) NÃO tira a linha do
            # painel — "o sumiço é o bug" vale aqui também, não só no quadro "Ver nota do
            # trimestre". A nota/situação já são atualizadas lá (confirmado funcionando); aqui só
            # muda o rótulo/cor da linha, de "atrasada" (vermelho) pra "resolvida" (verde) — ela
            # continua visível e clicável, nunca mais volta a ser "—"/desaparece.
            resolvida = any(r.situacao_execucao == 'concluida' for r in registros_periodo)
            registro_carryover = _registro_carryover(registros_periodo)
            estado = estado_de(registro_carryover)
            mes_original_display = cat.mes_display(p.data_prevista.year, p.data_prevista.month)
            observacao = (f'Concluída (atrasada desde {mes_original_display})' if resolvida
                         else f'Atrasada desde {mes_original_display}')
            planos['Participação Informada' if eh_pi(meta) else 'Anexo I.1'].append(
                {'meta': meta, 'regiao': reg, 'entregas': [],
                 'observacao': observacao, 'atrasada': not resolvida, 'resolvida': resolvida,
                 'periodo_original': periodo_original,
                 'registro': registro_carryover, 'preenchida': registro_carryover is not None,
                 'estado': estado, 'pode_enviar': estado in RASCUNHO_ENVIAVEL,
                 'faltando': faltando_rotulos(registro_carryover), 'disponivel': True})
            # Não soma em total/feitas — é de outro período, fora do "X de Y preenchidas" deste mês.

    # As metas especiais sem data e as espelho (acima) entram na tabela DEPOIS do loop principal,
    # cada uma já ordenada dentro do próprio loop — mas como são laços separados, ficavam em
    # blocos soltos no fim da lista em vez de intercaladas por código (achado do João, 13/10).
    # Reordena a lista final da tabela toda junto, por código numérico (e região, pra estabilidade
    # quando há mais de uma — ex. Guaicuy R4+R5).
    for nome in ORDEM:
        planos[nome].sort(key=lambda l: (_chave_codigo(l['meta'].codigo), l['regiao'].codigo))
    return {'feitos': feitos, 'planos': planos, 'sem_planos': sem_planos,
            'total': total, 'feitas': feitas}


def _pct_no_intervalo(dia, inicio, fim):
    """Posição de `dia` entre `inicio` e `fim`, de 0 a 100, como texto com ponto (largura em CSS)."""
    total = (fim - inicio).days or 1
    return f'{max(0, min(100, 100 * (dia - inicio).days / total)):.1f}'


@login_required(login_url='portal:login')
def relatorio_lista_view(request):
    """Relatório mensal: as metas do MÊS selecionado (padrão = mês corrente), separadas por Plano de
    Trabalho (Anexo I.1 × Participação Informada), com quais já foram preenchidas. Filtro para ver
    meses anteriores. Metas sem data fixa numa lista à parte. Calculado na hora — sem tabela nova."""
    from datetime import date as _date
    insts = instituicoes_do_usuario(request.user)
    regioes = list(regiao.objects.filter(instituicao_regiao__instituicao__in=insts)
                   .distinct().order_by('codigo'))
    grupo = regioes[0].grupo_plano_trabalho if regioes else 'padrao'

    meses = cat.meses_disponiveis(grupo)
    valores = [m['valor'] for m in meses]
    hoje = _date.today()
    sel = cat.parse_mes(request.GET.get('mes')) or (hoje.year, hoje.month)
    mes_sel = cat.mes_valor(*sel)
    if valores and mes_sel not in valores:      # mês fora do catálogo -> o mais recente
        mes_sel = valores[0]
        sel = cat.parse_mes(mes_sel)
    ano, mes = sel

    # Filtro de região (útil no Guaicuy, que tem R4 e R5). Vazio = todas as regiões da conta.
    regiao_sel = request.GET.get('regiao') or ''
    regioes_mostrar = regioes
    if regiao_sel.isdigit():
        regioes_mostrar = [r for r in regioes if r.id == int(regiao_sel)]

    # Filtro de Plano de Trabalho (23/10/2026, pedido do João — já previsto no mockup "Panorama
    # (ATI)" desde 17/10, nunca implementado: antes o panorama sempre mostrava as duas tabelas
    # juntas, sem opção de olhar só uma). Vazio = ambos (comportamento de hoje, preservado).
    PLANO_MAP = {'anexo_i1': 'Anexo I.1', 'pi': 'Participação Informada'}
    plano_sel = request.GET.get('plano') or ''
    if plano_sel not in PLANO_MAP:
        plano_sel = ''

    painel = _painel_do_mes(insts, regioes_mostrar, ano, mes)
    feitos, planos, sem_planos = painel['feitos'], painel['planos'], painel['sem_planos']
    total, feitas, ORDEM = painel['total'], painel['feitas'], ORDEM_PLANOS

    # Um bloco por plano, cada um com sua tabela do mês E o dropdown "sem data" logo abaixo —
    # filtrado pelo Plano de Trabalho escolhido, se houver (ver PLANO_MAP acima).
    ordem_filtrada = [PLANO_MAP[plano_sel]] if plano_sel else ORDEM
    blocos = [{'nome': nome, 'linhas': planos[nome], 'sem_data': sem_planos[nome]}
              for nome in ordem_filtrada if planos[nome] or sem_planos[nome]]

    # Indicador de presença "Em preenchimento" (item 3b, 27/10/2026) — pílula extra ao lado do
    # status do envio, no panorama. Atributo dinâmico no próprio objeto (não é campo de banco),
    # só pra esta renderização — `_relatorio_estado_pill.html` lê `l.registro.em_preenchimento`.
    for bloco in blocos:
        for l in bloco['linhas'] + bloco['sem_data']:
            if l.get('registro') is not None:
                l['registro'].em_preenchimento = _quem_esta_editando(
                    l['registro'], excluir_usuario_id=request.user.id)
            # Envio em lote (04/11/2026): entra no lote a ficha pronta para envio e a devolutiva
            # (ficha devolvida pela CAMF, em complementação). `tipo_lote` alimenta o resumo da
            # confirmação na tela.
            reg = l.get('registro')
            l['devolvida'] = l.get('estado') == 'devolvido'
            l['pode_lote'] = bool(reg) and (l.get('pode_enviar') or l['devolvida'])
            if not l['pode_lote']:
                l['tipo_lote'] = ''
            elif l['devolvida']:
                l['tipo_lote'] = 'devolutiva'
            elif l.get('faltando'):
                l['tipo_lote'] = 'incompleta'
            elif l.get('gera_atraso'):
                l['tipo_lote'] = 'atraso'
            elif reg.situacao_execucao != 'concluida':
                l['tipo_lote'] = 'andamento'
            else:
                l['tipo_lote'] = 'completa'

    # Preenchimento do mês (04/11/2026, mockup aprovado "Relatório mensal — proposta 03/11"): quantas
    # metas do mês já foram enviadas, estão em rascunho ou sem registro — no mês e por plano. Conta
    # só as linhas ativas do mês (não as atrasadas de outro período nem as ainda indisponíveis).
    def _contagem(linhas):
        ativas = [l for l in linhas if l.get('disponivel') and 'atrasada' not in l]
        env = sum(1 for l in ativas if l.get('registro') is not None and l['registro'].enviado_em)
        ras = sum(1 for l in ativas if l.get('registro') is not None and not l['registro'].enviado_em)
        tot = len(ativas)
        return {'total': tot, 'enviadas': env, 'rascunho': ras, 'sem': tot - env - ras,
                'feitas': env + ras, 'pct': round(100 * (env + ras) / tot) if tot else 0,
                # largura da barra em CSS: texto com ponto, nunca localizado ("28,6" quebra o estilo)
                'pct_env': f'{100 * env / tot:.1f}' if tot else '0',
                'pct_ras': f'{100 * ras / tot:.1f}' if tot else '0'}

    for bloco in blocos:
        bloco['contagem'] = _contagem(bloco['linhas'])
    contagem_mes = _contagem([l for b in blocos for l in b['linhas']])

    # KPIs provisórios (Fase 2, 08/10) — nota média do mês e do trimestre correspondente. Descartado
    # por ora: indicador de prazo (decisão do João).
    notas_mes = [r.nota_item for r in feitos.values()
                 if r.situacao_execucao == 'concluida' and r.nota_item is not None]
    nota_media_mes = round(sum(notas_mes) / len(notas_mes), 2) if notas_mes else None

    trimestre_label = cat._rotulo_do_periodo(_date(ano, mes, 1), grupo)
    tri_inicio, tri_fim = cat.intervalo_do_periodo(trimestre_label, grupo)
    # Fase 6, item B (16-17/10/2026): prazo-limite da ATI (Cláusula 3.4), destacado — dinâmico nos
    # dois sentidos (dias restantes / dias em atraso), igual o template decide pelo sinal de
    # `prazo_dias_restantes`. Nunca bloqueia o envio (só o "Envio do Relatório Trimestral",
    # mecanismo próprio, decide isso de fato) — aqui é só exibição + aviso.
    prazo_limite = cat.prazo_limite_ati(tri_fim, grupo)
    prazo_dias_restantes = (prazo_limite - timezone.now().date()).days
    prazo_dias_atraso = -prazo_dias_restantes if prazo_dias_restantes < 0 else 0
    meses_trimestre, ano_t, mes_t = [], tri_inicio.year, tri_inicio.month
    while (ano_t, mes_t) <= (tri_fim.year, tri_fim.month):
        meses_trimestre.append(cat.mes_valor(ano_t, mes_t))
        ano_t, mes_t = (ano_t + 1, 1) if mes_t == 12 else (ano_t, mes_t + 1)
    from portal.revisao import filtro_do_trimestre, periodo_de_referencia
    from camf.models import meta_nao_entregue_desconsiderada
    # 03/11/2026: entrega desconsiderada (confirmada) pela CAMF sai também desta média.
    desconsideradas = set(meta_nao_entregue_desconsiderada.objects
                          .filter(regiao__in=regioes_mostrar, periodo_avaliatorio__in=meses_trimestre,
                                  confirmada_em__isnull=False)
                          .values_list('regiao_id', 'meta_padrao_monitoramento_id', 'periodo_avaliatorio'))
    notas_tri = [r.nota_item for r in _registros_da_conta(insts).filter(
        filtro_do_trimestre(meses_trimestre), regiao__in=regioes_mostrar,
        situacao_execucao='concluida', nota_item__isnull=False)
        if (r.regiao_id, r.meta_padrao_monitoramento_id, periodo_de_referencia(r)) not in desconsideradas]
    nota_media_trimestre = round(sum(notas_tri) / len(notas_tri), 2) if notas_tri else None

    # Fase 6, item H (19/10/2026): "Ver nota do trimestre" — síntese autodeclarada do trimestre
    # corrente, mesma lógica que a CAMF vê no Consolidado (inclui "Não Entregue" quando o prazo
    # contratual já passou sem conclusão).
    blocos_tri, resultados_tri, resultados_tri_sem, atrasadas_tri, resultados_tri_com_pesquisa = _nota_trimestre_ati(
        regioes_mostrar, trimestre_label, grupo, meses_trimestre)
    blocos_trimestre_view = [
        {'rotulo': 'Anexo I.1', 'chave': 'anexo_i1', 'linhas': blocos_tri.get('anexo_i1', []),
         'resultado': resultados_tri.get('anexo_i1'), 'resultado_sem_pesquisa': resultados_tri_sem.get('anexo_i1'),
         'resultado_com_pesquisa': resultados_tri_com_pesquisa.get('anexo_i1'),
         'atrasadas': atrasadas_tri.get('anexo_i1', [])},
        {'rotulo': 'Participação Informada', 'chave': 'participacao_informada',
         'linhas': blocos_tri.get('participacao_informada', []),
         'resultado': resultados_tri.get('participacao_informada'),
         'resultado_sem_pesquisa': resultados_tri_sem.get('participacao_informada'),
         'resultado_com_pesquisa': resultados_tri_com_pesquisa.get('participacao_informada'),
         'atrasadas': atrasadas_tri.get('participacao_informada', [])},
    ]
    # Mesmo filtro de Plano de Trabalho também restringe o quadro "Ver nota do trimestre".
    if plano_sel:
        chave_filtro = 'anexo_i1' if plano_sel == 'anexo_i1' else 'participacao_informada'
        blocos_trimestre_view = [b for b in blocos_trimestre_view if b['chave'] == chave_filtro]

    return render(request, 'portal/relatorio_lista.html', _contexto(request, insts, {
        'meses': meses, 'mes_valor': mes_sel, 'mes_display': cat.mes_display(ano, mes),
        'regioes': regioes, 'regiao_sel': regiao_sel, 'plano_sel': plano_sel,
        'blocos': blocos,
        'total': total, 'feitas': feitas,
        'trimestre_label': trimestre_label, 'trimestre_fim': tri_fim,
        'trimestre_de_teste': cat.trimestre_de_teste(grupo, trimestre_label),
        'prazo_limite_ati': prazo_limite, 'prazo_dias_restantes': prazo_dias_restantes,
        'prazo_dias_atraso': prazo_dias_atraso,
        'nota_media_mes': nota_media_mes, 'nota_media_trimestre': nota_media_trimestre,
        'blocos_trimestre_view': blocos_trimestre_view,
        'pode_registrar': _inst_unica(insts) is not None,
        'contagem_mes': contagem_mes,
        # Linha do tempo do prazo do trimestre (04/11/2026): posições em % entre o início do
        # trimestre e o prazo final de envio — texto com ponto, para o CSS.
        'trimestre_inicio': tri_inicio,
        'pct_hoje': _pct_no_intervalo(timezone.now().date(), tri_inicio, prazo_limite),
        'pct_fim': _pct_no_intervalo(tri_fim, tri_inicio, prazo_limite),
        # perto das pontas, o rótulo "Hoje" encosta na borda em vez de centralizar (senão é cortado)
        'hoje_borda': ('ini' if float(_pct_no_intervalo(timezone.now().date(), tri_inicio, prazo_limite)) < 8
                       else 'fim' if float(_pct_no_intervalo(timezone.now().date(), tri_inicio, prazo_limite)) > 92
                       else ''),
        # 04/11/2026: o resumo do quadro da nota avisa quantas fichas estão em complementação.
        'em_complementacao': sum(1 for b in blocos_trimestre_view for l in b['linhas']
                                 if l.get('complementacao_prazo')),
    }))


@login_required(login_url='portal:login')
def relatorio_enviar_view(request, pk):
    """Ação "Enviar" — PRIORIDADE do João, 08/10: mora no panorama (lista), não no formulário
    individual. Reaproveita a trava e a trilha de auditoria que o Paulo já implementou (achava
    nota 2 no módulo de revisão): grava `enviado_em` + `preenchido_por` e um evento 'enviado' em
    `registro_entrega_historico`.

    Enviar incompleto é PERMITIDO desde 15/10/2026 (Fase 1c, item I, pedido do João): na prática a
    ATI às vezes entrega parcialmente, e travar o envio só forçava "completar" artificialmente ou
    represava o relatório indefinidamente — mesmo padrão que "Salvar rascunho" já seguia (avisa,
    não bloqueia). O JS do panorama pede confirmação explícita antes do POST quando está
    incompleto; aqui só varia a mensagem.

    Só o GESTOR da ATI envia (decisão do Paulo, 02/11/2026) — vale para o envio do panorama e para
    a "Enviar devolutiva" do formulário, que postam aqui. O analista escreve e salva rascunho.
    Por isso o envio deixou de gravar `preenchido_por`: ele é de quem ESCREVEU (o salvar grava), e
    sobrescrever com quem clicou trocaria o nome do analista pelo do gestor. Quem enviou fica no
    evento 'enviado' do histórico."""
    insts = instituicoes_do_usuario(request.user)
    registro = get_object_or_404(_registros_da_conta(insts), pk=pk)
    outros = edicao_campo.travas_ativas(registro, excluir_usuario=request.user)
    if request.method == 'POST' and not e_gestor(request.user):
        messages.error(request, msg_so_gestor('O envio para a CAMF é feito pelo gestor da ATI.'))
    elif request.method == 'POST' and registro.enviado_em is None and outros:
        # 05/11/2026: depois do envio a ficha trava, e o texto que a outra pessoa ainda está
        # digitando seria recusado — o envio espera ela terminar.
        messages.error(request, 'Ainda não dá para enviar: ' + edicao_campo.aviso_travas(outros)
                       + '. Aguarde a pessoa terminar de digitar (o campo libera sozinho em até 1 minuto parado).')
        if request.POST.get('voltar') == 'ficha':
            return redirect('portal:relatorio_editar', pk=pk)
    elif request.method == 'POST' and registro.enviado_em is None:
        faltando = _enviar_registro(registro, request.user)
        if faltando:
            messages.warning(request, 'Relatório enviado — a edição fica travada até a CAMF '
                             'revisar. Enviado como incompleto (faltava: '
                             + ', '.join(f['rotulo'] for f in faltando) + '); a CAMF vai ver essa pendência.')
        else:
            messages.success(request, 'Relatório enviado — a edição fica travada até a CAMF revisar.')
    return redirect(f"{reverse('portal:relatorio')}?mes={registro.periodo_avaliatorio}")


def _enviar_registro(registro, usuario):
    """Envia UMA ficha à CAMF (o mesmo caminho do "Enviar" da linha, do "Enviar devolutiva" da ficha e
    do envio em lote). Devolve os campos que faltavam (envio incompleto é permitido, Fase 1c item I)."""
    faltando = _campos_faltando(registro)
    with transaction.atomic():
        registro.enviado_em = timezone.now()
        status_anterior = registro.status
        if registro.complementacao_prazo:
            # Reenvio depois da complementação (achado do João, 03/11/2026): o prazo continuava
            # gravado e a ficha nunca voltava a aparecer para uma nova devolutiva. O reenvio
            # encerra a complementação e abre uma nova revisão — o veredito anterior fica no
            # histórico, e as revisões da CAMF (data, quantidade, critérios) seguem na ficha.
            registro.complementacao_prazo = None
            registro.status = 'pendente'
            _regravar_notas(registro, salvar=False)
            registro.save()
        else:
            registro.save(update_fields=['enviado_em'])
        registro_entrega_historico.objects.create(
            registro_entrega=registro, tipo_evento='enviado', usuario=usuario,
            status_anterior=status_anterior if registro.status != status_anterior else None,
            status_novo=registro.status if registro.status != status_anterior else None)
    return faltando


@login_required(login_url='portal:login')
def relatorio_enviar_lote_view(request):
    """Envio em lote (04/11/2026, mockup aprovado): o gestor marca várias fichas na tela Relatório
    mensal e envia de uma vez — mesma regra do envio de uma ficha (`_enviar_registro`), inclusive a
    devolutiva. A confirmação com o resumo acontece na tela, antes do POST. Só fichas da própria
    ATI e ainda não enviadas; qualquer outra pk é ignorada em silêncio."""
    mes = request.POST.get('mes') or ''
    volta = reverse('portal:relatorio') + (f'?mes={mes}' if cat.parse_mes(mes) else '')
    if request.method != 'POST':
        return redirect(volta)
    if not e_gestor(request.user):
        messages.error(request, msg_so_gestor('O envio para a CAMF é feito pelo gestor da ATI.'))
        return redirect(volta)
    insts = instituicoes_do_usuario(request.user)
    ids = {int(x) for x in request.POST.getlist('registros') if x.isdigit()}
    enviadas, incompletas, em_edicao = 0, [], []
    for registro in _registros_da_conta(insts).filter(pk__in=ids, enviado_em__isnull=True):
        # 05/11/2026: ficha com campo aberto por outra pessoa fica de fora do lote.
        if edicao_campo.travas_ativas(registro, excluir_usuario=request.user):
            em_edicao.append(registro.meta_padrao_monitoramento.codigo)
            continue
        if _enviar_registro(registro, request.user):
            incompletas.append(registro.meta_padrao_monitoramento.codigo)
        enviadas += 1
    if em_edicao:
        messages.warning(request, 'Não enviada(s) porque alguém ainda está digitando: Meta '
                         + ', '.join(em_edicao) + '. Envie de novo quando a pessoa terminar.')
    if not enviadas and not em_edicao:
        messages.info(request, 'Nenhuma ficha enviada: selecione ao menos uma ficha pronta para envio.')
    elif enviadas:
        texto = f'{enviadas} ficha(s) enviada(s) à CAMF — a edição fica travada até a revisão.'
        if incompletas:
            texto += ' Enviada(s) como incompleta(s): Meta ' + ', '.join(incompletas) + '.'
        messages.success(request, texto)
    return redirect(volta)


def _metas_por_grupo():
    return {'padrao': meta_padrao_monitoramento.objects.filter(grupo_plano_trabalho='padrao'),
            'r1r2': meta_padrao_monitoramento.objects.filter(grupo_plano_trabalho='r1r2')}


def _mapa_principais(regioes, metas_padrao):
    """{meta_id: {regiao_id: {id, codigo, descricao}}} — a atividade principal de cada (meta, região),
    derivada do orçamento, no formato que o JS do formulário consome para autopreencher o campo."""
    mapa = {}
    for (meta_id, reg_id), a in cat_ativ.principais_para(list(regioes), metas_padrao).items():
        mapa.setdefault(meta_id, {})[reg_id] = {
            'id': a.id, 'codigo': a.codigo, 'descricao': a.descricao}
    return mapa


def _secundarias_do_plano(plano_obj, excluir_codigo=None):
    """Atividades FINALÍSTICAS do plano (classificação contém 'fim'), UMA por código (dedup) — as de
    apoio/gestão ficam de fora. `excluir_codigo` tira a principal da lista. É de UM plano só — quem
    quiser a lista combinada com o outro plano da mesma instituição/região, ver `_outro_plano`."""
    vistas = {}
    for a in (atividade.objects
              .filter(plano=plano_obj, classificacao_atividade__nome__icontains='fim')
              .order_by('codigo', 'id')):
        if a.codigo and a.codigo != excluir_codigo:
            vistas.setdefault(a.codigo, a)
    return list(vistas.values())


def _outro_plano(plano_obj):
    """O outro Plano de Trabalho da MESMA instituição e região (ex.: Anexo I.1 × Participação
    Informada) — "Secundária de plano distinto" (Fase 5, "Pontos em aberto"; resolvido 27/10/2026,
    sem esperar alinhamento com o financeiro — decisão do João). `None` se não existir um segundo
    plano nessa região (ex. tipo 'processo', sem região definida)."""
    if plano_obj.regiao_id is None:
        return None
    return (plano.objects.filter(instituicao=plano_obj.instituicao, regiao=plano_obj.regiao)
            .exclude(id=plano_obj.id).first())


def _opcoes(atividades):
    return [{'id': a.id, 'codigo': a.codigo, 'descricao': a.descricao} for a in atividades]


def _secundarias_map(regioes, inst):
    """{'regiao_id|tipo_plano': {'mesmo': [...], 'outro_nome': str|None, 'outro': [...]}} — as
    secundárias possíveis por plano (do mesmo plano da meta E do outro plano da região), pro JS do
    'novo' montar o dropdown com as duas seções. A principal é removida no JS (depende da meta)."""
    mapa = {}
    for reg in regioes:
        planos_reg = list(plano.objects.filter(instituicao=inst, regiao=reg))
        for p in planos_reg:
            outro = next((o for o in planos_reg if o.id != p.id), None)
            mapa[f'{reg.id}|{p.tipo_plano}'] = {
                'mesmo': _opcoes(_secundarias_do_plano(p)),
                'outro_nome': outro.get_tipo_plano_display() if outro else None,
                'outro': _opcoes(_secundarias_do_plano(outro)) if outro else [],
            }
    return mapa


def _topo_pre_criacao(regioes, dados):
    """04/11/2026 (achado do João): ao clicar numa meta ainda sem ficha, a criação abria com o layout
    antigo e o novo só aparecia depois de salvar. Com região, mês e meta já vindos da linha, a criação
    mostra o mesmo topo da ficha existente (campos travados, descrição, atividade, prazo). None quando
    falta algum dos três — aí vale a página de busca/registro com os seletores."""
    reg = regioes.filter(id=dados.get('regiao')).first() if dados.get('regiao') else None
    meta = (meta_padrao_monitoramento.objects.filter(id=dados.get('meta_padrao_monitoramento')).first()
            if dados.get('meta_padrao_monitoramento') else None)
    mes = cat.parse_mes(dados.get('periodo_avaliatorio') or '')
    if not (reg and meta and mes):
        return None
    prazos = [p for p in cat.prazos_do_mes(mes[0], mes[1], reg.grupo_plano_trabalho, reg)
              if p.meta_padrao_monitoramento_id == meta.id and p.data_prevista]
    return {'regiao': reg, 'meta': meta, 'mes_display': cat.mes_display(*mes),
            'plano': 'Participação Informada' if meta.codigo.upper().startswith('PI') else 'Anexo I.1',
            'atividade': cat_ativ.atividade_principal(meta, reg),
            'prazo': min((p.data_prevista for p in prazos), default=None)}


@login_required(login_url='portal:login')
def relatorio_novo_view(request):
    insts = instituicoes_do_usuario(request.user)
    inst = _inst_unica(insts)
    if inst is None:
        messages.info(request, 'O relatório mensal é preenchido por conta de ATI.')
        return redirect('portal:relatorio')

    regioes = _regioes_da_conta(inst)
    erros, dados = [], {}
    if request.method == 'GET':
        # Pré-preenchimento quando se chega pelo panorama (link com regiao/mes/meta).
        g = request.GET
        if (g.get('regiao') or '').isdigit():
            dados['regiao'] = int(g['regiao'])
        if (g.get('meta') or '').isdigit():
            dados['meta_padrao_monitoramento'] = int(g['meta'])
        if g.get('mes'):
            dados['periodo_avaliatorio'] = g['mes']
        if g.get('atrasada') == '1':
            dados['atrasada'] = '1'
    if request.method == 'POST':
        dados = request.POST
        reg = regioes.filter(id=dados.get('regiao')).first()
        meta = meta_padrao_monitoramento.objects.filter(id=dados.get('meta_padrao_monitoramento')).first()
        if reg is None:
            erros.append('Escolha uma região da sua instituição.')
        if meta is None:
            erros.append('Escolha uma meta.')
        elif reg is not None and meta.grupo_plano_trabalho != reg.grupo_plano_trabalho:
            erros.append('A meta escolhida não é do grupo de plano de trabalho dessa região.')
        mes = cat.parse_mes(dados.get('periodo_avaliatorio'))
        if mes is None:
            erros.append('Escolha o mês do relatório.')
        elif reg is not None and cat.mes_antes_do_sistema(mes[0], mes[1], reg.grupo_plano_trabalho):
            # 29/10/2026: meses do sistema legado não abrem aqui — nem pelo link "Atrasada".
            erros.append('Este mês foi avaliado pelo sistema legado e não pode ser registrado aqui.')
        elif meta is not None and reg is not None and meta in cat.metas_sem_data(reg):
            if not cat.metas_sem_data_liberada_no_mes(meta, mes[0], mes[1], reg.grupo_plano_trabalho):
                erros.append('Esta meta só pode ser registrada no último mês do trimestre.')
        # Bug do carry-over (achado do João, 27/10/2026 — Meta 3 do IBGP, prazo 31/12 registrada
        # em setembro passou a contar na nota de setembro): faltava, pra metas COM data fixa, a
        # mesma trava que já existia pra metas sem data acima. Sem isso, nada impedia escolher
        # qualquer mês pro `periodo_avaliatorio` de uma meta datada, mesmo um sem nenhum prazo
        # dela — `dt_prevista` ficava None (linha ~668) e `_notas_do_trimestre` (portal/revisao.py)
        # não tinha como saber que aquele mês não era o vencimento real. Isenta metas "atrasada=1"
        # (carry-over genuíno, que resolve de propósito num mês posterior ao vencimento original)
        # e metas com entregas rotuladas (`entrega_rotulo`, ex. meta 7 — processos decisórios —
        # não têm uma data por entrega, a trava de rótulo abaixo já cobre essas). Só entra em jogo
        # pra metas com pelo menos um `meta_prazo` datado cadastrado — uma meta sem nenhum prazo no
        # catálogo (nem datado, nem "sem data" explícito) não tem contra o que validar.
        elif (meta is not None and reg is not None and dados.get('atrasada') != '1'
              and meta not in cat.metas_sem_data(reg)
              and meta_prazo.objects.filter(meta_padrao_monitoramento=meta, data_prevista__isnull=False).exists()
              and not meta_prazo.objects.filter(meta_padrao_monitoramento=meta, rotulo__isnull=False).exists()
              and not any(p.meta_padrao_monitoramento_id == meta.id
                          for p in cat.prazos_do_mes(mes[0], mes[1], reg.grupo_plano_trabalho, reg))):
            erros.append('Esta meta não tem entrega prevista neste mês — escolha o mês do '
                         'cronograma dela, ou use o link "Atrasada" se for complementar um mês em aberto.')
        rotulos_meta = []
        if meta is not None and not erros:
            rotulos_meta = list(meta_prazo.objects.filter(
                meta_padrao_monitoramento=meta, rotulo__isnull=False))
            if rotulos_meta and dados.get('entrega_rotulo') not in [str(p.n_entrega) for p in rotulos_meta]:
                erros.append('Escolha qual processo decisório está sendo relatado.')

        if not erros:
            periodo = cat.mes_valor(*mes)
            # Alerta de duplicidade → registro já enviado: se já existe um registro desta conta
            # para esta meta×região×mês (o jeito "Novo relatório" solto não passa pelo link direto
            # do panorama, que já evita isso), abre o existente em vez de criar um segundo.
            #
            # Carry-over (22/10/2026): vindo do link "Registrar" de uma meta atrasada
            # (`atrasada=1`), o rascunho NATIVO do período original não conta como "já existe" —
            # só um registro de carry-over (resolução tardia) já criado numa tentativa anterior.
            # Sem isso, a checagem normal reabriria/sobrescreveria o rascunho nativo.
            if dados.get('atrasada') == '1':
                existente = _registro_carryover(
                    _registros_da_conta(insts).filter(
                        meta_padrao_monitoramento=meta, regiao=reg, periodo_avaliatorio=periodo))
            else:
                existente = _registros_da_conta(insts).filter(
                    meta_padrao_monitoramento=meta, regiao=reg, periodo_avaliatorio=periodo).first()
            if existente is not None:
                messages.info(request, 'Já existe um registro para esta meta neste mês e região — '
                                       'abrindo o existente.')
                return redirect('portal:relatorio_editar', pk=existente.pk)
            with transaction.atomic():
                r = registro_entrega(
                    id_externo=uuid.uuid4().hex, origem=f'{_sigla(inst)}-{reg.codigo}',
                    meta_padrao_monitoramento=meta, regiao=reg,
                    periodo_avaliatorio=periodo, preenchido_por=request.user,
                )
                # Atrela à entrega do cronograma: se aquele mês tem UMA entrega dessa meta, grava o
                # número e a data prevista. Se tem várias (raro), fica em aberto (ver Questões em aberto).
                prazos = [p for p in cat.prazos_do_mes(mes[0], mes[1], reg.grupo_plano_trabalho, reg)
                          if p.meta_padrao_monitoramento_id == meta.id]
                if len(prazos) == 1:
                    r.n_entrega = prazos[0].n_entrega
                    r.dt_prevista = prazos[0].data_prevista
                elif rotulos_meta:
                    # Meta sem data com entregas rotuladas (ex. meta 7 — processos decisórios não
                    # intercambiáveis): a ATI escolhe qual processo está relatando (Fase 1b).
                    r.n_entrega = int(dados['entrega_rotulo'])
                # Trilha de auditoria (achado do João, 29/10/2026): o que já vem preenchido na
                # tela "Novo relatório" também conta como edição — sem isso, fichas criadas com
                # Seção 2 completa (comum em "Em andamento") ficavam sem nenhuma linha na trilha.
                valores_iniciais = {c: getattr(r, c) for c in CAMPOS_AUDITADOS_ATI}
                _aplicar_campos(r, dados)
                _aplicar_situacao_prazo_automatica(r)
                r.save()
                # Nota só faz sentido quando a meta está Concluída (item H, Fase 1c) e sem "sem
                # demanda" marcada (`_vale_nota`) — mesma régua do editar_view, pro caso raro de
                # já nascer Concluída na criação (o "novo" nem tem o checkbox, então aqui é sempre
                # False, mas reusa o mesmo helper por consistência).
                if _vale_nota(r):
                    notas = regras.calcular_notas(r)
                    for campo, valor in notas.items():
                        setattr(r, campo, valor)
                    r.save()
                _registrar_edicoes(r, valores_iniciais, request.user, 'ati', CAMPOS_AUDITADOS_ATI)
                registro_entrega_historico.objects.create(
                    registro_entrega=r, tipo_evento='criado', usuario=request.user)
                _sincronizar_vinculos(r, inst, dados)
                _registrar_edicoes_avulsas(
                    r, {}, _estado_vinculos(r), request.user, 'ati')
            if r.situacao_execucao == 'concluida':
                messages.success(request, 'Relatório iniciado. Agora anexe as evidências e confira a nota.')
            else:
                messages.success(request, 'Relatório iniciado.')
            faltando = _campos_faltando(r)
            if faltando:
                messages.warning(request, 'Ainda falta preencher: '
                                 + ', '.join(f['rotulo'] for f in faltando) + '.')
            return redirect('portal:relatorio_editar', pk=r.pk)

    grupos = list({r.grupo_plano_trabalho for r in regioes})
    grupo = grupos[0] if len(grupos) == 1 else 'padrao'
    regiao_unica = list(regioes)[0] if len(list(regioes)) == 1 else None
    meses = cat.meses_disponiveis(grupo)
    # {mes_valor: {meta_id: [{n, data}]}} — o JS filtra a lista de metas e mostra a entrega de referência.
    catalogo_mes = {}
    for m in meses:
        ano_m, mes_m = cat.parse_mes(m['valor'])
        por_meta = {}
        for pr in cat.prazos_do_mes(ano_m, mes_m, grupo, regiao_unica):
            por_meta.setdefault(pr.meta_padrao_monitoramento_id, []).append(
                {'n': pr.n_entrega, 'data': pr.data_prevista.isoformat() if pr.data_prevista else None})
        catalogo_mes[m['valor']] = por_meta

    # Metas sem janela de data confiável (Fase 1b + ajustes de 13/10): tanto as "Sob Demanda"
    # genuínas/mistas (8, 11 — `metas_sob_demanda`) quanto as "especiais" (7, 16, 17, PI-3 —
    # `metas_especiais_sem_data`) precisam poder ser escolhidas aqui no formulário "novo", não só
    # aparecer no panorama — senão o JS filtra a meta fora da lista no mês escolhido e os campos
    # dependentes (ID Atividade, atividade principal, descrição da meta) ficam em branco.
    # Liberadas em qualquer mês, exceto periodicidade especial ('ultimo_mes_trimestre', ex. meta
    # 16) — aí só no mês que fecha o trimestre.
    reg_do_grupo = regioes.filter(grupo_plano_trabalho=grupo).first()
    sob_demanda = list(cat.metas_sob_demanda(reg_do_grupo)) if reg_do_grupo else []
    metas_sem_data = sob_demanda + (list(cat.metas_especiais_sem_data(reg_do_grupo))
                                    if reg_do_grupo else [])
    ids_sob_demanda = {m.id for m in sob_demanda}
    sem_data_por_mes = {}
    for m in meses:
        ano_m, mes_m = cat.parse_mes(m['valor'])
        sem_data_por_mes[m['valor']] = [
            meta.id for meta in metas_sem_data
            if cat.metas_sem_data_liberada_no_mes(meta, ano_m, mes_m, grupo)
            and (meta.id not in ids_sob_demanda or cat.sob_demanda_no_mes(meta, ano_m, mes_m))]
    # Conteúdo do painel "Informações da Entrega" pras metas sem data: rótulo por processo
    # decisório (meta 7), nota de redundância (12/17) e aviso de periodicidade (16). Só entra
    # aqui quem tem ALGUMA coisa pra mostrar de fato — 'mensal' (ex. PI-3, achado do João,
    # 14/10/2026) não gera nenhum texto no JS, então deixava o painel aparecer vazio.
    metas_extra_info = {}
    for meta in metas_sem_data:
        rotulos = [{'n': p.n_entrega, 'rotulo': p.rotulo} for p in
                   meta_prazo.objects.filter(meta_padrao_monitoramento=meta, rotulo__isnull=False)
                   .order_by('n_entrega')]
        if rotulos or meta.nota_redundancia or meta.periodicidade_sem_data == 'ultimo_mes_trimestre':
            # Sugestão de processo decisório (14/10/2026, meta 17/14 — "forte correlação" com a
            # meta 7, mas conteúdo independente, diferente da meta 12 que espelha tudo): se já
            # existe um registro da meta referenciada (mesma região) com um dos processos desta
            # lista escolhido, pré-seleciona o mesmo número aqui — só sugestão, a ATI pode trocar.
            sugestao = None
            if meta.sugere_processo_de_id and reg_do_grupo:
                ns = [r['n'] for r in rotulos]
                origem = (registro_entrega.objects
                         .filter(meta_padrao_monitoramento=meta.sugere_processo_de,
                                 regiao=reg_do_grupo, n_entrega__in=ns)
                         .order_by('-dt_atualizacao').values_list('n_entrega', flat=True).first())
                sugestao = origem
            # Descrição curta e dinâmica por processo (14/10/2026): substitui o texto oficial
            # completo quando já se sabe qual processo é — ver _DESCRICAO_DINAMICA_LEAD_IN.
            descricoes_dinamicas = {}
            for r in rotulos:
                texto = _descricao_dinamica(meta, grupo, r['rotulo'])
                if texto:
                    descricoes_dinamicas[r['n']] = texto
            metas_extra_info[meta.id] = {
                'rotulos': rotulos, 'nota_redundancia': meta.nota_redundancia or '',
                'periodicidade': meta.periodicidade_sem_data, 'sugestao': sugestao,
                'avisos_espelho': _avisos_espelho(meta),
                'descricoes_dinamicas': descricoes_dinamicas}

    # Aviso de registro já existente ANTES de salvar (Fase 1c, item C, achado do João 15/10/2026):
    # antes só avisava no POST (redirect automático); quem chega pelo botão solto "Novo relatório"
    # perdia o que tinha digitado. Agora o JS já mostra o aviso ao escolher região/meta/mês, com um
    # botão explícito "Abrir registro existente" — o redirect automático do POST continua existindo
    # como rede de segurança, mas deixa de ser a primeira vez que a ATI fica sabendo.
    registros_existentes = {
        f'{r.regiao_id}|{r.meta_padrao_monitoramento_id}|{r.periodo_avaliatorio}': {
            'pk': r.pk,
            'situacao_execucao': r.get_situacao_execucao_display() if r.situacao_execucao else None,
            'enviado_em': r.enviado_em.strftime('%d/%m/%Y') if r.enviado_em else None,
        }
        for r in _registros_da_conta(insts)
    }

    metas_padrao = meta_padrao_monitoramento.objects.filter(
        grupo_plano_trabalho__in=[r.grupo_plano_trabalho for r in regioes])
    rotulo_tipo = dict(TIPO_PLANO_CHOICES)
    tipos_presentes = (plano.objects.filter(instituicao=inst)
                       .values_list('tipo_plano', flat=True).distinct())
    tipos_plano = [{'value': t, 'label': rotulo_tipo.get(t, t)}
                   for t in ('anexo_i1', 'participacao_informada') if t in tipos_presentes]
    espacos_novo = _ordenar_espacos(_espacos_do_mes_ref(inst, dados.get('periodo_avaliatorio')))

    # Carry-over (Fase 4): quem chega pelo link "Registrar" de uma pendência atrasada (panorama,
    # `?atrasada=1&mes=<período original>`) não escolhe mais o mês — ele é fixo no período
    # original da obrigação, pra não ser trocado por engano pro mês corrente sendo visualizado.
    referente_mes_original = None
    if dados.get('atrasada') == '1' and dados.get('periodo_avaliatorio'):
        mes_ref = cat.parse_mes(dados['periodo_avaliatorio'])
        if mes_ref:
            referente_mes_original = cat.mes_display(*mes_ref)

    topo_pre = _topo_pre_criacao(regioes, dados) if request.method == 'GET' else None

    # Pré-marca os espaços participativos RECONHECIDOS da meta, só na PRIMEIRA abertura da ficha
    # (fluxo "Novo", GET com meta escolhida) — decisão do Paulo, 16/11/2026; regra ampliada em
    # 19/11/2026 para as atividades secundárias do espaço (`_espacos_sugeridos`). Depois de salvar,
    # a edição respeita a escolha manual e só SUGERE. Não desfaz nada: só deixa o checkbox marcado.
    principal_pre = topo_pre.get('atividade') if topo_pre else None
    espacos_motivo = _espacos_sugeridos(espacos_novo, principal_pre)
    espacos_reconhecidos = set(espacos_motivo)

    return render(request, 'portal/relatorio_form.html', _contexto(request, insts, {
        'editando': False, 'erros': erros, 'dados': dados,
        'topo_pre': topo_pre,
        # "Buscar ou registrar meta" (05/11/2026): sem região/mês/meta no link, a página só escolhe
        # a meta — o resto da ficha fica escondido e, escolhidas as três, o JS leva pro mesmo link
        # da linha da meta (topo novo). No POST com erro a ficha aparece inteira, como antes.
        'modo_busca': request.method == 'GET' and topo_pre is None,
        'hoje_iso': timezone.now().date().isoformat(),
        'referente_mes_original': referente_mes_original,
        'regioes': regioes,
        # As regiões de uma ATI são sempre do mesmo grupo — o aviso de entrega antecipada usa o
        # calendário de trimestres dele (29/10/2026).
        'grupo_conta': regioes[0].grupo_plano_trabalho if regioes else '',
        'avisos_sem_data': _avisos_sem_data(regioes[0].grupo_plano_trabalho) if regioes else {},
        'tipos_plano': tipos_plano,
        'meses': meses,
        'catalogo_mes': catalogo_mes,
        'sem_data_por_mes': sem_data_por_mes,
        'metas_extra_info': metas_extra_info,
        'registros_existentes': registros_existentes,
        'metas_padrao': metas_padrao,
        'metas_info': {m.id: {'codigo': m.codigo, 'descricao': m.descricao} for m in metas_padrao},
        'atividades_principais': _mapa_principais(regioes, metas_padrao),
        'secundarias_map': _secundarias_map(regioes, inst),
        'principal_id': None,
        'espacos': espacos_novo,
        'espacos_info': _espacos_info(espacos_novo),
        'espacos_trimestre': None, 'espacos_trimestre_total': None, 'espacos_trimestre_label': None,
        'sel_atividades': set(), 'sel_espacos': espacos_reconhecidos,
        'espacos_reconhecidos': espacos_reconhecidos,
        'espacos_sugeridos': set(),
        'espacos_motivo': {k: MOTIVO_SUGESTAO[v] for k, v in espacos_motivo.items()},
        'situacao_execucao_choices': _choices('situacao_execucao'),
        'situacao_prazo_choices': _choices('situacao_prazo'),
        'mapa_visibilidade': regras.mapa_visibilidade(),
        'metas_quantitativas': list(meta_padrao_monitoramento.objects
                                    .filter(indica_quantitativa=True).values_list('id', flat=True)),
    }))


@login_required(login_url='portal:login')
def relatorio_heartbeat_view(request, pk):
    """Item 3b (27/10/2026): sinal de vida enquanto a aba fica aberta — JS chama a cada 2-3 min
    pra renovar `editando_desde` sem precisar clicar em "Salvar". Só POST, só de quem pode editar
    (mesma régua de `relatorio_editar_view`); não existe o que fazer num GET aqui."""
    if request.method != 'POST':
        return JsonResponse({'ok': False}, status=405)
    insts = instituicoes_do_usuario(request.user)
    inst = _inst_unica(insts)
    registro = get_object_or_404(_registros_da_conta(insts), pk=pk)
    if inst is None or registro.enviado_em is not None:
        return JsonResponse({'ok': False}, status=403)
    _marcar_em_preenchimento(registro, request.user)
    return JsonResponse({'ok': True})


def _ficha_editavel_json(request, pk):
    """Mesma régua do heartbeat para as rotas JSON da edição por campo (05/11/2026): só POST, só
    ficha da conta, só quem pode editar. Devolve `(registro, None)` ou `(None, JsonResponse)`."""
    if request.method != 'POST':
        return None, JsonResponse({'ok': False}, status=405)
    insts = instituicoes_do_usuario(request.user)
    registro = get_object_or_404(_registros_da_conta(insts), pk=pk)
    if _inst_unica(insts) is None:
        return None, JsonResponse({'ok': False}, status=403)
    if registro.enviado_em is not None:
        return None, JsonResponse({'ok': False, 'enviado': True}, status=409)
    return registro, None


@login_required(login_url='portal:login')
def relatorio_campo_view(request, pk):
    """Um campo de texto da ficha (05/11/2026, `portal/edicao_campo.py`): `acao` = `pegar` (ao
    clicar no campo), `soltar` (ao sair dele, ou `campo` vazio = todos, ao fechar a aba) ou
    `salvar` (2 s depois de parar de digitar — grava SÓ este campo)."""
    registro, erro = _ficha_editavel_json(request, pk)
    if erro:
        return erro
    acao, campo = request.POST.get('acao'), request.POST.get('campo') or ''
    if acao == 'soltar':
        edicao_campo.soltar(registro, request.user, campo or None)
        return JsonResponse({'ok': True})
    if campo not in edicao_campo.CAMPOS_TRAVAVEIS:
        return JsonResponse({'ok': False}, status=400)
    # Devolvida como "Incompleto" (US-5.5): só a contestação (`comentario_entrega_ati`) é editável.
    if _criterios_editaveis_na_devolucao(registro) is not None and campo != 'comentario_entrega_ati':
        return JsonResponse({'ok': False}, status=403)
    if acao == 'pegar':
        ok, dono = edicao_campo.pegar(registro, campo, request.user)
        return JsonResponse({'ok': ok} if ok else {'ok': False, 'frase': edicao_campo.frase(dono)})
    if acao == 'salvar':
        r = edicao_campo.salvar_campo(registro, campo, request.POST.get('valor'),
                                      request.POST.get('base'), request.user, _registrar_edicoes)
        if r['ok']:
            r['hora'] = edicao_campo.hora(timezone.now())
        return JsonResponse(r)
    return JsonResponse({'ok': False}, status=400)


@login_required(login_url='portal:login')
def relatorio_estado_view(request, pk):
    """Consulta da tela a cada ~5 s (05/11/2026): quem está com qual campo e os valores atuais.
    `campo` + `ativo=1` = a pessoa está digitando nesse campo há menos de 1 minuto: renova o
    bloqueio dela (ou o retoma, se venceu e ninguém pegou)."""
    registro, erro = _ficha_editavel_json(request, pk)
    if erro:
        return erro
    campo = request.POST.get('campo') or ''
    minha = None
    if campo in edicao_campo.CAMPOS_TRAVAVEIS and request.POST.get('ativo') == '1':
        ok, _dono = edicao_campo.pegar(registro, campo, request.user)
        minha = campo if ok else None
    dados = edicao_campo.estado(registro, request.user)
    dados['minha'] = minha
    return JsonResponse(dados)


@login_required(login_url='portal:login')
def relatorio_editar_view(request, pk):
    insts = instituicoes_do_usuario(request.user)
    inst = _inst_unica(insts)
    registro = get_object_or_404(_registros_da_conta(insts), pk=pk)

    # Trava real (Fase 1): registro enviado vira read-only pela ATI. Reabre automaticamente quando
    # a CAMF marca "Incompleto" no módulo de revisão (`portal/revisao.py` zera `enviado_em`).
    pode_editar = inst is not None and registro.enviado_em is None
    # US-5.4 (20/10/2026): devolvida como "Incompleto", a ATI só mexe nos critérios de qualidade
    # que a CAMF recusou. None = sem restrição.
    criterios_editaveis = _criterios_editaveis_na_devolucao(registro)

    if request.method == 'POST' and request.POST.get('acao') == 'autosave':
        return _autosave_textos(registro, request.POST, pode_editar, criterios_editaveis is not None,
                                request.user)

    erros = []
    erro_anexo = None
    if request.method == 'POST' and pode_editar:
        acao = request.POST.get('acao')
        mini_formulario = acao in ('evidencia', 'remover_evidencia', 'declarar_atendido_por_produto',
                                   'usar_evidencia_anterior')
        if request.POST.get('mesclar') == '1':
            # 05/11/2026 (duas pessoas na mesma ficha, `portal/edicao_campo.py`): a tela manda
            # junto o que o banco tinha quando ela carregou, e só vale o que a pessoa MUDOU — o
            # resto fica com o valor atual do banco. Substitui o aviso de sobrescrita abaixo, que
            # recusava o "Salvar" inteiro sempre que outra pessoa tinha salvo qualquer coisa.
            post = edicao_campo.mesclar_post(request.POST, registro, request.user,
                                             formulario_completo=not mini_formulario)
        else:
            # Tela aberta antes de 05/11 (sem `mesclar`): aviso de sobrescrita do item 3b
            # (27/10/2026) — `dt_atualizacao` como token de versão. Só bloqueia quando o token
            # veio preenchido; os mini-formulários de evidência não têm esse campo.
            token_esperado = request.POST.get('dt_atualizacao_esperada', '')
            if token_esperado and token_esperado != registro.dt_atualizacao.isoformat():
                messages.warning(request, 'Outra pessoa salvou este relatório enquanto você editava — '
                                          'confira o que mudou (seção "Edições de campo") antes de salvar de novo.')
                return redirect('portal:relatorio_editar', pk=pk)
            post = request.POST
        if criterios_editaveis is not None and not mini_formulario:
            # "Salvar rascunho" na devolução restrita (US-5.5): os campos travados não mudam, e o
            # que é editável (anexo de critério recusado) já foi gravado ao anexar.
            # Item 8 (contestação, 27/10/2026): `comentario_entrega_ati` é a única exceção a essa
            # trava — serve pra ATI contestar por escrito prazo/quantidade revisados pela CAMF sem
            # poder sobrescrever os valores já oficializados.
            if 'comentario_entrega_ati' in post:
                novo = (post.get('comentario_entrega_ati') or '').strip() or None
                if novo != registro.comentario_entrega_ati:
                    antigo = {'comentario_entrega_ati': registro.comentario_entrega_ati}
                    registro.comentario_entrega_ati = novo
                    registro.save(update_fields=['comentario_entrega_ati', 'dt_atualizacao'])
                    _registrar_edicoes(registro, antigo, request.user, 'ati')
            messages.success(request, 'Rascunho salvo. Nesta devolução só os critérios recusados '
                                      'pela CAMF podem ser alterados — os anexos já ficam gravados.')
            return redirect('portal:relatorio_editar', pk=pk)
        if criterios_editaveis is not None:
            bloqueio = _bloqueio_na_devolucao(registro, request.POST, criterios_editaveis)
            if bloqueio:
                messages.error(request, bloqueio)
                return redirect('portal:relatorio_editar', pk=pk)
        elif mini_formulario:
            _autosave_pendente(registro, post, request.user)
        if acao == 'evidencia':
            erros_anexo = _adicionar_evidencia(request, registro)
            tipo = request.POST.get('tipo') or 'produto_principal'
            if tipo == 'criterio':
                ancora = f"criterio-{request.POST.get('criterio')}"
            elif tipo == 'produto_principal':
                ancora = 'produto-principal'
            else:
                ancora = 'outros-documentos'
            if not erros_anexo:
                _regravar_notas(registro)
                n = len(request.FILES.getlist('arquivo'))
                messages.success(request, 'Evidência anexada.' if n == 1 else 'Evidências anexadas.')
                return redirect(f"{reverse('portal:relatorio_editar', args=[pk])}#{ancora}")
            # 16/11/2026: o erro do anexo aparece DENTRO do quadro onde a pessoa anexou (o form
            # posta para `#<âncora>`, então o navegador já volta rolado até lá). Antes ficava só
            # no topo da ficha, longe do botão, e sem dizer que nada tinha sido gravado.
            criterio_id = request.POST.get('criterio', '')
            erro_anexo = {'slot': ancora, 'erros': erros_anexo,
                          'criterio_id': int(criterio_id) if tipo == 'criterio' and criterio_id.isdigit() else None}
        elif acao == 'remover_evidencia':
            if request.POST.get('evidencia_id', '').isdigit() and \
                    int(request.POST['evidencia_id']) in _evidencias_protegidas(registro):
                messages.error(request, 'Na devolutiva, os arquivos já enviados à CAMF não podem ser '
                                        'removidos — anexe a complementação junto deles.')
                return redirect('portal:relatorio_editar', pk=pk)
            for ev in registro_entrega_evidencia.objects.filter(
                    registro_entrega=registro, id=request.POST.get('evidencia_id')).select_related('criterio_qualidade_meta'):
                _registrar_evidencia(registro, ev, request.user, 'ati', removida=True)
                ev.delete()
            _regravar_notas(registro)
            messages.success(request, 'Evidência removida.')
            return redirect('portal:relatorio_editar', pk=pk)
        elif acao == 'usar_evidencia_anterior':
            ancora = _usar_evidencia_anterior(request, registro)
            return redirect(f"{reverse('portal:relatorio_editar', args=[pk])}#{ancora}")
        elif acao == 'declarar_atendido_por_produto':
            # Achado do João, 16/10/2026: algumas ATIs resolvem mais de um critério dentro do
            # MESMO arquivo do produto principal (ex. o próprio produto já traz uma seção com
            # listas de presença/fotos — "Dados de Participação"). Em vez de obrigar reanexar o
            # mesmo arquivo no slot do critério, a ATI declara que o produto principal já atende
            # — clona a REFERÊNCIA do arquivo (mesmo caminho em disco, sem duplicar upload) pro
            # slot do critério, com descrição explicando a origem pra CAMF não estranhar na
            # revisão. Conta pra nota de qualidade automaticamente (mesma query de sempre).
            criterio_id = request.POST.get('criterio')
            criterio = criterio_qualidade_meta.objects.filter(id=criterio_id).first()
            produto_evidencias = registro_entrega_evidencia.objects.filter(
                registro_entrega=registro, tipo='produto_principal')
            if criterio is None or not produto_evidencias.exists():
                messages.error(request, 'Não foi possível declarar — anexe o produto principal primeiro.')
            else:
                for ev in produto_evidencias:
                    nova = registro_entrega_evidencia.objects.create(
                        registro_entrega=registro, tipo='criterio', criterio_qualidade_meta=criterio,
                        arquivo=ev.arquivo.name, nome_original=ev.nome_original,
                        descricao='Mesmo arquivo do produto principal — declarado pela ATI que já atende este critério.')
                    _registrar_evidencia(registro, nova, request.user, 'ati')
                _regravar_notas(registro)
                messages.success(request, 'Critério marcado como atendido pelo produto principal.')
            return redirect(f"{reverse('portal:relatorio_editar', args=[pk])}#criterio-{criterio_id}")
        else:
            situacao_antiga = registro.situacao_execucao
            limpou = False
            ficou_em_branco = False
            apagou_resolucao_tardia = False
            # Snapshot pra trilha de auditoria por campo (item 3, 27/10/2026) — precisa ser ANTES
            # de `_aplicar_campos` mutar o registro; o diff só acontece depois de salvar, pra
            # cobrir também o que `_limpar_conteudo_preenchido`/a limpeza de "sair de Concluída"
            # mudarem no caminho, sem duplicar lógica.
            valores_antigos_ati = {c: getattr(registro, c) for c in CAMPOS_AUDITADOS_ATI}
            vinculos_antes = _estado_vinculos(registro)
            with transaction.atomic():
                _aplicar_campos(registro, post)
                registro.periodo_avaliatorio = (post.get('periodo_avaliatorio')
                                                or registro.periodo_avaliatorio)[:30]
                registro.preenchido_por = request.user
                # Qual processo decisório (meta 7/17/14, achado do João 14/10/2026): diferente de
                # meta/região/mês, isso continua editável depois de criado — a ATI pode ter
                # escolhido errado e precisa poder corrigir.
                rotulos_meta = list(meta_prazo.objects.filter(
                    meta_padrao_monitoramento=registro.meta_padrao_monitoramento, rotulo__isnull=False))
                if rotulos_meta:
                    n_escolhido = post.get('entrega_rotulo')
                    if n_escolhido and any(str(p.n_entrega) == n_escolhido for p in rotulos_meta):
                        registro.n_entrega = int(n_escolhido)
                # Voltar Execução pra "— escolha —" (pedido do João, 22/10/2026, achado real: os
                # blocos ficam só escondidos via CSS — `display:none` — então os campos continuam
                # sendo submetidos com o valor antigo, e reabrir a ficha mostrava tudo "de volta").
                # Tratado como "apagar a ficha inteira": mais amplo que o caso abaixo (só sair de
                # Concluída), cobre também os textos da Seção 2 e os vínculos de
                # atividade/espaço — o que fica é só o registro em si (pk, histórico), em branco.
                # O carry-over (Fase 4) não precisa de tratamento à parte pra "desfazer": é
                # recalculado do zero a cada carregamento do panorama a partir do
                # `situacao_execucao` ATUAL do registro (`cat.prazos_vencidos` +
                # `relatorio_lista_view`) — ficando em branco, a meta volta a aparecer como
                # "Atrasada desde <mês>" sozinha, sem precisar de código novo pra isso.
                # `situacao_antiga` (não só o valor novo) evita disparar isso — e a mensagem de
                # "ficha esvaziada" — numa ficha que já nasceu em branco e nunca teve nada a perder.
                if situacao_antiga and not registro.situacao_execucao:
                    for ev in registro_entrega_evidencia.objects.filter(registro_entrega=registro):
                        _registrar_evidencia(registro, ev, request.user, 'ati', removida=True)
                    _limpar_conteudo_preenchido(registro)
                    limpou = True
                    ficou_em_branco = True
                    # Pedido do João, 22/10/2026: se ESTE registro for o rascunho NATIVO do mês
                    # original (não uma resolução tardia já criada por carry-over), esvaziá-lo
                    # apaga de verdade qualquer resolução tardia associada — desde que ela ainda
                    # não tenha sido enviada (o botão "Enviar" já existente serve de gatilho de
                    # "confirmado", até o envio em lote do coordenador existir de fato — Fase 7).
                    if _eh_registro_nativo(registro):
                        apagou_resolucao_tardia = _apagar_resolucao_tardia_nao_enviada(registro)
                # Corrigir um "Concluída" marcado por engano (pedido do João, 07/10/2026): ao
                # sair de Concluída pra qualquer outra situação, apaga o que só fazia sentido
                # como Concluída — evidências, data de entrega, quantidade. O aviso/confirmação
                # já aconteceu no navegador (JS, antes do POST); aqui só executa. Não reverte:
                # se a ATI confirmou, assumimos que foi erro de preenchimento mesmo.
                # 25/11/2026: "Em andamento" também guarda anexos — ao voltar pra ela, as
                # evidências FICAM (só data de entrega e quantidade saem). Relato do Ian (ATI).
                elif situacao_antiga == 'concluida' and registro.situacao_execucao != 'concluida':
                    if registro.situacao_execucao != 'em_andamento':
                        for ev in registro_entrega_evidencia.objects.filter(registro_entrega=registro):
                            _registrar_evidencia(registro, ev, request.user, 'ati', removida=True)
                        registro_entrega_evidencia.objects.filter(registro_entrega=registro).delete()
                    registro.dt_entrega = None
                    registro.qtd_metas_aplicadas = None
                    limpou = True
                _aplicar_situacao_prazo_automatica(registro)
                _regravar_notas(registro, salvar=False)
                registro.save()
                _registrar_edicoes(registro, valores_antigos_ati, request.user, 'ati',
                                   CAMPOS_AUDITADOS_ATI)
                if ficou_em_branco:
                    # Não chama `_sincronizar_vinculos`: ele recria a atividade principal sozinho
                    # (derivada do orçamento, não do POST) — com a ficha em branco, não deveria
                    # sobrar vínculo nenhum.
                    registro_entrega_atividade.objects.filter(registro_entrega=registro).delete()
                    registro_entrega_espaco.objects.filter(registro_entrega=registro).delete()
                else:
                    _sincronizar_vinculos(registro, inst, post)
                _registrar_edicoes_avulsas(registro, vinculos_antes, _estado_vinculos(registro),
                                           request.user, 'ati')
            if ficou_em_branco:
                msg_branco = ('Relatório salvo — como a Execução voltou pra "— escolha —", a '
                              'ficha foi esvaziada (textos, entrega, evidências e vínculos '
                              'apagados).')
                if apagou_resolucao_tardia:
                    msg_branco += (' O registro criado pra resolver a pendência em atraso '
                                   '(ainda não enviado) também foi apagado.')
                messages.success(request, msg_branco)
            elif limpou:
                if registro.situacao_execucao == 'em_andamento':
                    messages.success(request, 'Relatório salvo — como a meta voltou para "Em '
                                              'andamento", a data de entrega e a quantidade foram '
                                              'apagadas. As evidências anexadas foram mantidas.')
                else:
                    messages.success(request, 'Relatório salvo — como a situação deixou de ser '
                                              '"Concluída", as evidências, a data de entrega e a '
                                              'quantidade foram apagadas.')
            elif _vale_nota(registro):
                msg_nota = 'Relatório salvo. Nota recalculada.'
                # Pedido do João, 22/10/2026: metas com data prevista são rastreadas no quadro "Ver
                # nota do trimestre" (sem_registro/pendente/não entregue/nota real) — avisa que a
                # situação lá pode ter mudado, sem recalcular o diff exato aqui (duplicaria a
                # lógica dos 3 estados, que já mora em `portal.revisao._metas_nao_entregues`).
                if registro.dt_prevista:
                    msg_nota += (' O quadro "Ver nota do trimestre" no panorama já reflete a nova '
                                 'situação desta meta.')
                messages.success(request, msg_nota)
            else:
                messages.success(request, 'Relatório salvo.')
            faltando = _campos_faltando(registro)
            if faltando:
                messages.warning(request, 'Ainda falta preencher: '
                                 + ', '.join(f['rotulo'] for f in faltando) + '.')
            # 05/11/2026: quem salva fica sabendo quem mais está com campo aberto nesta ficha.
            outros = edicao_campo.travas_ativas(registro, excluir_usuario=request.user)
            if outros:
                messages.info(request, 'Atenção: ' + edicao_campo.aviso_travas(outros)
                              + ' — o texto será salvo quando a pessoa terminar de digitar.')
            return redirect('portal:relatorio_editar', pk=pk)

    # Indicador de presença "Em preenchimento" (item 3b, 27/10/2026): quem já tinha a ficha
    # marcada (se ainda dentro da janela, outra pessoa) entra no banner ANTES de marcar esta
    # visita por cima — senão a própria marcação apagaria o que a gente quer avisar.
    quem_esta_editando = _quem_esta_editando(registro, excluir_usuario_id=request.user.id)
    if pode_editar:
        _marcar_em_preenchimento(registro, request.user)

    # Sem cálculo quando a declaração de "sem demanda" está marcada, mesmo com Execução
    # "Concluída" (achado do João, 16/10/2026 — ver `_vale_nota`): não há nada a avaliar.
    notas = _notas_vigentes(registro) if _vale_nota(registro) else {}
    principal = cat_ativ.atividade_principal(registro.meta_padrao_monitoramento, registro.regiao)
    plano_meta = cat_ativ.plano_da_meta(registro.meta_padrao_monitoramento, registro.regiao)
    secundarias = _secundarias_do_plano(
        plano_meta, excluir_codigo=principal.codigo if principal else None) if plano_meta else []
    # Secundária de plano distinto (27/10/2026): o outro plano da mesma região entra como uma
    # segunda seção no dropdown, separada visualmente — nunca misturada com `secundarias`, porque
    # o código pode se repetir entre planos (Guaicuy repete código entre R4/R5) e colidiria.
    outro_plano = _outro_plano(plano_meta) if plano_meta else None
    secundarias_outro_plano = _secundarias_do_plano(outro_plano) if outro_plano else []
    # IDs, não códigos (27/10/2026): com duas seções de planos diferentes no mesmo checklist, um
    # código repetido entre eles (ex. Guaicuy) marcaria "selecionada" a atividade errada se a
    # comparação fosse por código — `registro_entrega_atividade` já guarda o vínculo por id.
    sel_ids = set(registro_entrega_atividade.objects
                  .filter(registro_entrega=registro, principal=False)
                  .values_list('atividade_id', flat=True))
    espacos_editar = _espacos_do_mes_ref(inst, registro.periodo_avaliatorio) if inst else []
    # Já vinculados antes deste filtro por mês entrar (ou de um mês diferente, por qualquer
    # motivo) continuam aparecendo no checklist — só não aparecem NOVOS espaços de fora do mês.
    ids_ja_na_lista = {e.id for e in espacos_editar}
    espacos_ja_vinculados = (espaco_participativo.objects
                            .filter(registro_entrega_espaco__registro_entrega=registro)
                            .exclude(id__in=ids_ja_na_lista)
                            .select_related('atividade', 'categoria_espaco_participativo'))
    espacos_editar = _ordenar_espacos(list(espacos_editar) + list(espacos_ja_vinculados))
    sel_espacos = set(registro_entrega_espaco.objects
                      .filter(registro_entrega=registro).values_list('espaco_participativo_id', flat=True))
    espacos_motivo = _espacos_sugeridos(espacos_editar, principal)

    # Quadro "Espaços Participativos (acumulado)" (Fase 5, item B — refinado 17/10/2026, corrigido
    # 19/10/2026): só quando Concluída, no final da Seção 3 (após as evidências anexadas) — soma
    # TODOS os espaços vinculados a essa meta+região dentro do trimestre da conclusão, não só os
    # do mês. Reaproveita `_espacos_trimestre`, já implementada e testada do lado da CAMF
    # (`portal/revisao.py`, usada na Avaliação da Meta) — mesmo quadro que a CAMF vê na revisão.
    espacos_trimestre_lista = espacos_trimestre_total = espacos_trimestre_label = None
    if registro.situacao_execucao == 'concluida':
        from portal.revisao import _espacos_trimestre
        espacos_trimestre_lista, espacos_trimestre_total, espacos_trimestre_label = _espacos_trimestre(registro)

    # Entrega e Evidências (Fase 1): um slot por critério, com o texto de apoio desta meta
    # (meta_padrao_monitoramento_criterio.texto_apoio) e as evidências já anexadas àquele critério.
    evidencias = list(registro_entrega_evidencia.objects.filter(registro_entrega=registro))
    anexado_por = _anexado_por(registro)
    protegidas = _evidencias_protegidas(registro)
    for e in evidencias:
        e.nome_arquivo = e.nome_exibicao
        e.anexado_por = anexado_por.get(e.id)
        e.protegida = e.id in protegidas
    criterios_info = list(
        meta_padrao_monitoramento_criterio.objects
        .filter(meta_padrao_monitoramento=registro.meta_padrao_monitoramento)
        .select_related('criterio_qualidade').order_by('criterio_qualidade__nome'))
    # Comentário por item da CAMF (Fase 5, item B, 19/10/2026) — só visível depois que a meta foi
    # de fato devolvida (mesma régua de `_oculta_status_da_ati`: antes disso é rascunho interno
    # da CAMF, a ATI não deveria ver). Cada comentário aparece junto do slot correspondente,
    # nunca num bloco solto.
    from portal.revisao import _oculta_status_da_ati
    comentarios_item = {}
    if not _oculta_status_da_ati(registro):
        comentarios_item = {
            (c.tipo, c.criterio_qualidade_meta_id): c.comentario
            for c in registro_entrega_comentario_item.objects.filter(registro_entrega=registro)}
    comentario_produto_principal_camf = comentarios_item.get(('produto_principal', None), '')
    comentario_prazo_camf = comentarios_item.get(('prazo', None), '')
    comentario_quantidade_camf = comentarios_item.get(('quantidade', None), '')
    for info in criterios_info:
        info.evidencias = [e for e in evidencias
                           if e.tipo == 'criterio' and e.criterio_qualidade_meta_id == info.criterio_qualidade_id]
        info.comentario_camf = comentarios_item.get(('criterio', info.criterio_qualidade_id), '')
        info.recusado = criterios_editaveis is not None and info.criterio_qualidade_id in criterios_editaveis
        info.editavel = pode_editar and (criterios_editaveis is None or info.recusado)

    # Prévia ao vivo (Nota de Prazo e Nota de Quantidade, sem round-trip — pedido do João em
    # 07/10/2026): o navegador só precisa da régua fixa de dias de atraso (já embutida no JS) e
    # destes dois dados pequenos — a faixa de quantidade da região e o fim do trimestre de
    # `dt_prevista` (pré-calculado aqui, não reimplementamos o cálculo de trimestre em JS).
    faixas_quantidade = list(meta_regra_quantidade.objects.filter(
        meta_padrao_monitoramento=registro.meta_padrao_monitoramento, regiao=registro.regiao
    ).values('valor_min', 'valor_max', 'nota'))
    trimestre_fim_prazo = None
    if registro.dt_prevista:
        trimestre_fim_prazo = cat.fim_do_trimestre(
            registro.dt_prevista, registro.meta_padrao_monitoramento.grupo_plano_trabalho).isoformat()

    # Painel "Informações da Entrega" (Fase 1b) — conteúdo pras metas sem data: qual processo
    # decisório foi escolhido (meta 7), nota de redundância (12/17), aviso de periodicidade (16).
    # O processo decisório (diferente de meta/região/mês) continua editável aqui, não é
    # `valor-fixo` — achado do João, 14/10/2026.
    meta_atual = registro.meta_padrao_monitoramento
    entrega_info = {}
    rotulos_opcoes = [{'n': p.n_entrega, 'rotulo': p.rotulo} for p in
                      meta_prazo.objects.filter(meta_padrao_monitoramento=meta_atual, rotulo__isnull=False)
                      .order_by('n_entrega')]
    if rotulos_opcoes:
        entrega_info['rotulos_opcoes'] = rotulos_opcoes
        entrega_info['n_atual'] = registro.n_entrega
        entrega_info['avisos_espelho'] = _avisos_espelho(meta_atual)
        entrega_info['descricoes_dinamicas'] = {
            op['n']: _descricao_dinamica(meta_atual, meta_atual.grupo_plano_trabalho, op['rotulo'])
            for op in rotulos_opcoes}
        entrega_info['descricoes_dinamicas'] = {
            n: t for n, t in entrega_info['descricoes_dinamicas'].items() if t}
    descricao_meta_exibida = entrega_info.get('descricoes_dinamicas', {}).get(
        registro.n_entrega, meta_atual.descricao)
    if meta_atual.nota_redundancia:
        entrega_info['nota_redundancia'] = meta_atual.nota_redundancia
    if meta_atual.periodicidade_sem_data == 'ultimo_mes_trimestre':
        entrega_info['periodicidade'] = 'ultimo_mes_trimestre'

    # Origem do registro (Fase 1c, item A.5/E): criado por quem, enviado quando, devolvido pela
    # CAMF e por quê — usa dado que já existe (dt_criacao, enviado_em, registro_entrega_historico),
    # nenhum schema novo. Só na edição (achado do João, 14/10/2026).
    historico_criado = (registro_entrega_historico.objects
                        .filter(registro_entrega=registro, tipo_evento='criado')
                        .select_related('usuario').order_by('dt_evento').first())
    historico_revisado = (registro_entrega_historico.objects
                          .filter(registro_entrega=registro, tipo_evento='revisado')
                          .order_by('-dt_evento').first())
    origem_partes = []
    if historico_criado:
        quem = historico_criado.usuario.get_full_name() or historico_criado.usuario.username
        origem_partes.append(f'Criado em {historico_criado.dt_evento:%d/%m/%Y} por {quem}')
    if registro.enviado_em:
        origem_partes.append(f'Enviado em {registro.enviado_em:%d/%m/%Y}')
    if registro.status in ('incompleto', 'rejeitado') and historico_revisado:
        motivo = f' — {historico_revisado.comentario}' if historico_revisado.comentario else ''
        origem_partes.append(f'Devolvido pela CAMF em {historico_revisado.dt_evento:%d/%m/%Y}{motivo}')
        # Fase 5, item E (16/10/2026): alerta de prazo — a ATI precisa saber até quando pode
        # complementar, não só que foi devolvida. Só mostra enquanto estiver de fato reaberta.
        if registro.enviado_em is None and registro.complementacao_prazo:
            origem_partes.append(f'Prazo pra complementar: até {registro.complementacao_prazo:%d/%m/%Y}')
    if origem_partes:
        entrega_info['origem'] = ' · '.join(origem_partes)

    # Resposta da CAMF ao alerta de acompanhamento (Fase 5, item A) — visível à ATI no painel
    # "Contexto da Entrega" deste mês/meta, desde que a CAMF já tenha respondido.
    if registro.resposta_acomp_camf:
        entrega_info['resposta_acomp'] = (
            f'CAMF respondeu em {registro.dt_resposta_acomp_camf:%d/%m/%Y}: '
            f'{registro.resposta_acomp_camf}')

    # US-4.4 (20/10/2026): prazo ainda não escolhido abre sugerido pela data prevista × hoje.
    dados = _dados_de(registro)
    prazo_sugerido = False
    if pode_editar and not dados['situacao_prazo']:
        sugestao = regras.sugerir_situacao_prazo(registro.dt_prevista, timezone.now().date())
        if sugestao:
            dados['situacao_prazo'] = sugestao
            prazo_sugerido = True

    # Pedido do João, 22/10/2026: Execução também abre sugerida (nunca travada) quando a ficha
    # ainda está em branco — pelo MÊS de vencimento da entrega × mês do relatório, não por hoje
    # (ver `regras.sugerir_situacao_execucao`). Só vale enquanto nada foi escolhido/salvo ainda.
    exec_sugerido = False
    if pode_editar and not dados['situacao_execucao']:
        periodo = cat.parse_mes(registro.periodo_avaliatorio)
        sugestao_exec = regras.sugerir_situacao_execucao(registro.dt_prevista, periodo)
        if sugestao_exec:
            dados['situacao_execucao'] = sugestao_exec
            exec_sugerido = True

    # Meta com vencimento NESTE mês do relatório (independente de sugestão ter sido aplicada ou
    # não) — alimenta o aviso de carry-over no formulário: mudar a Execução pra algo diferente de
    # "Concluída" aqui é o que efetivamente gera a pendência atrasada (Fase 4) nos meses seguintes.
    periodo_atual = cat.parse_mes(registro.periodo_avaliatorio)
    vence_neste_mes = bool(
        registro.dt_prevista and periodo_atual
        and (registro.dt_prevista.year, registro.dt_prevista.month) == periodo_atual)

    return render(request, 'portal/relatorio_form.html', _contexto(request, insts, {
        'editando': True, 'registro': registro, 'erros': erros, 'dados': dados,
        'erro_anexo': erro_anexo, 'formatos_evidencia': FORMATOS_EVIDENCIA_TEXTO,
        'extensoes_evidencia': sorted(EXTENSOES_EVIDENCIA),
        'dt_atualizacao_token': registro.dt_atualizacao.isoformat(),
        'quem_esta_editando': quem_esta_editando,
        # Edição por campo (05/11/2026): o que o banco tem agora (a "base" que a tela manda de volta
        # ao salvar) e quem já está com algum campo — a tela pinta de cinza antes do primeiro clique.
        'edicao_config': {
            'url_campo': reverse('portal:relatorio_campo', args=[registro.pk]),
            'url_estado': reverse('portal:relatorio_estado', args=[registro.pk]),
            'base': edicao_campo.valores_atuais(registro),
            'travas': {c: edicao_campo.frase(u) for c, u in
                       edicao_campo.travas_ativas(registro, excluir_usuario=request.user).items()},
            'campos': edicao_campo.CAMPOS_TRAVAVEIS,
            'segundos_parado': edicao_campo.SEGUNDOS_PARADO,
        } if pode_editar else None,
        'prazo_sugerido': prazo_sugerido,
        'exec_sugerido': exec_sugerido,
        'comentarios_anteriores': _comentarios_anteriores(registro),
        'vence_neste_mes': vence_neste_mes,
        'aviso_sem_data': _avisos_sem_data(registro.regiao.grupo_plano_trabalho).get(
            registro.meta_padrao_monitoramento_id),
        'devolucao_restrita': criterios_editaveis is not None,
        'devolvida': _devolvida(registro),
        'motivos_nota_camf': _motivos_nota_camf(registro, criterios_info) if _devolvida(registro) else [],
        **_avaliacao_concluida(registro, criterios_info),
        # Achado 19/10/2026: igual ao "Ver nota do trimestre" (item H), o comentário geral do
        # veredito só pode aparecer pra ATI depois que a meta for DEVOLVIDA de fato — antes disso
        # é rascunho interno da CAMF. O template antigo só checava `status == 'incompleto'`, sem
        # olhar `enviado_em` — vazava o comentário assim que a CAMF salvava qualquer rascunho.
        # Data/quantidade revisadas pela CAMF aparecem nos próprios campos (03/11/2026) — mesma
        # régua dos comentários por item: só depois da devolutiva.
        'revisao_camf_visivel': not _oculta_status_da_ati(registro),
        'mostra_retorno_camf': (registro.status in ('incompleto', 'rejeitado')
                                and registro.enviado_em is None and bool(registro.comentario)),
        'regioes': _regioes_da_conta(inst) if inst else regiao.objects.none(),
        'metas_padrao': meta_padrao_monitoramento.objects.filter(
            grupo_plano_trabalho=registro.regiao.grupo_plano_trabalho),
        'espacos': espacos_editar,
        'espacos_info': _espacos_info(espacos_editar),
        'espacos_trimestre': espacos_trimestre_lista, 'espacos_trimestre_total': espacos_trimestre_total,
        'espacos_trimestre_label': espacos_trimestre_label,
        'atividade_principal_atual': ({'id': principal.id, 'codigo': principal.codigo,
                                       'descricao': principal.descricao} if principal else None),
        'principal_id': principal.id if principal else None,
        # Só as secundárias (finalísticas, do mesmo plano) aparecem no dropdown; a principal tem
        # campo próprio (travado). Pré-seleção por código, porque o id pode variar entre as linhas
        # repetidas da mesma atividade no orçamento.
        'secundarias_opcoes': _opcoes(secundarias),
        'secundarias_outro_plano_opcoes': _opcoes(secundarias_outro_plano),
        'outro_plano_nome': outro_plano.get_tipo_plano_display() if outro_plano else None,
        'secundarias_selecionadas': [a for a in secundarias + secundarias_outro_plano if a.id in sel_ids],
        'sel_ids': sel_ids,
        'sel_espacos': sel_espacos,
        # Pré-marca só vale na primeira abertura (fluxo "Novo"); na edição a escolha salva manda e
        # os que casam com a regra só ganham a etiqueta "sugerido" (+ botão "marcar os sugeridos").
        'espacos_reconhecidos': set(),
        'espacos_sugeridos': set(espacos_motivo) - sel_espacos,
        'espacos_motivo': {k: MOTIVO_SUGESTAO[v] for k, v in espacos_motivo.items()},
        'situacao_execucao_choices': _choices('situacao_execucao'),
        'situacao_prazo_choices': _choices('situacao_prazo'),
        'mapa_visibilidade': regras.mapa_visibilidade(),
        'metas_quantitativas': list(meta_padrao_monitoramento.objects
                                    .filter(indica_quantitativa=True).values_list('id', flat=True)),
        # Fase 5, item D (redesenho 16/10/2026): o JS de visibilidade (`aplicar()`) decide se
        # Fase 5, item D (redesenho 16/10/2026): o checkbox/opção de "sem demanda" só aparece pras
        # metas elegíveis — meta fixa na edição, então decide no servidor mesmo, sem lista JS.
        'permite_sem_demanda': registro.meta_padrao_monitoramento.permite_sem_demanda,
        'criterios_info': criterios_info, 'comentario_produto_principal_camf': comentario_produto_principal_camf,
        'comentario_prazo_camf': comentario_prazo_camf, 'comentario_quantidade_camf': comentario_quantidade_camf,
        'evidencias': evidencias,
        'evidencias_produto_principal': [e for e in evidencias if e.tipo == 'produto_principal'],
        # A declaração de sem demanda é anexada aqui mesmo, como mais um tipo de "Outros documentos".
        'evidencias_outras': [e for e in evidencias if e.tipo in ('relatorio', 'outro', 'declaracao_sem_demanda')],
        'evidencias_anteriores': _evidencias_anteriores(registro) if pode_editar else [],
        'notas': notas,
        'pode_editar': pode_editar,
        'faixas_quantidade': faixas_quantidade,
        'dt_prevista_iso': registro.dt_prevista.isoformat() if registro.dt_prevista else None,
        'trimestre_fim_prazo': trimestre_fim_prazo,
        'entrega_info': entrega_info,
        'descricao_meta_exibida': descricao_meta_exibida,
        'indica_quantitativa': registro.meta_padrao_monitoramento.indica_quantitativa,
        # Destaque visual dos campos faltantes (Fase 1c, item G) — só as chaves; o JS usa pra
        # marcar o campo certo na tela e rolar até o primeiro, em vez de só listar em texto.
        'campos_faltando_chaves': [f['chave'] for f in _campos_faltando(registro)],
        'modelo_declaracao_sem_demanda': registro.meta_padrao_monitoramento.modelo_declaracao_sem_demanda,
        # Trilha de auditoria por campo (item 3, 27/10/2026): legenda por campo (sempre da ATI, não
        # precisa filtrar) + histórico completo (filtra `origem='camf'` enquanto a revisão daquele
        # ciclo for rascunho — mesma régua de `_oculta_status_da_ati`).
        'legendas_edicao': _legendas_edicao(registro, CAMPOS_AUDITADOS_ATI),
        'historico_edicoes': _historico_edicoes(registro, ocultar_camf=_oculta_status_da_ati(registro)),
    }))


# --------------------------------------------------------------------------- helpers

def _choices(campo):
    return registro_entrega._meta.get_field(campo).choices


def _espacos_info(espacos_qs):
    """{id: {...}} pro JS montar a tabela dinâmica de espaços participativos selecionados (Frente
    A, achado do João 16/10/2026) — colunas iguais ao modelo de PDF do relatório mensal
    (`ref_finalistico/Cópia de Proposta modelo relatorio mensal ATI.docx.pdf`): ID · Data ·
    Local/território · Categoria da Atividade · Nº de participantes."""
    return {
        e.id: {
            'id_externo': e.id_externo or 'sem ID',
            'data': e.dt_inicio.strftime('%d/%m/%Y'),
            'local': e.municipio or '—',
            'categoria': e.categoria_exibicao,
            'participantes': e.num_participantes,
        }
        for e in espacos_qs
    }


def _vale_nota(registro):
    """Se faz sentido calcular/mostrar nota pra este registro — "Concluída" (item H, Fase 1c) E
    sem a declaração de "sem demanda" marcada (achado do João, 16/10/2026: marcar a declaração
    não tem nada a avaliar, mesmo com Execução "Concluída" — não é "sem execução", é "sem nota")."""
    return registro.situacao_execucao == 'concluida' and not registro.sem_demanda_no_mes


_CAMPOS_NOTA = ('nota_prazo', 'nota_qualidade', 'nota_quantidade', 'nota_item', 'nota_item_sem_pesquisa')


def _notas_vigentes(registro):
    """A nota que vale para a ATI — com a revisão da CAMF aplicada depois da devolução (US-5.2,
    20/10/2026). A regra mora em `portal.revisao.notas_vigentes`, para os dois lados usarem a
    mesma; antes a tela da ATI chamava `calcular_notas` direto e ignorava a revisão."""
    from portal.revisao import notas_vigentes
    return notas_vigentes(registro)


def _regravar_notas(registro, salvar=True):
    """Recalcula e grava as notas do registro. Nota só faz sentido quando a meta está Concluída
    (item H, Fase 1c) E sem a declaração de "sem demanda" (item D — ver `_vale_nota`): fora disso
    grava None (não 0). Chamado também depois de anexar/remover evidência — a nota de qualidade
    depende do que está anexado, e até 20/10/2026 ela só era regravada no "Salvar rascunho"."""
    notas = _notas_vigentes(registro) if _vale_nota(registro) else dict.fromkeys(_CAMPOS_NOTA)
    for campo, valor in notas.items():
        setattr(registro, campo, valor)
    if salvar:
        registro.save()


def _evidencias_protegidas(registro):
    """Ids das evidências que a ATI NÃO pode remover (João, 09/11/2026): na devolutiva, o que já
    foi enviado à CAMF fica — a ATI complementa, não apaga. Apagar o original quebraria a trilha
    (o que foi enviado antes × depois da devolução). Arquivos anexados nesta complementação
    continuam removíveis (anexou o arquivo errado). Fora da devolutiva, conjunto vazio."""
    if not _devolvida(registro):
        return set()
    ultimo_envio = (registro_entrega_historico.objects
                    .filter(registro_entrega=registro, tipo_evento='enviado')
                    .order_by('-dt_evento').values_list('dt_evento', flat=True).first())
    qs = registro_entrega_evidencia.objects.filter(registro_entrega=registro)
    if ultimo_envio is not None:
        qs = qs.filter(dt_criacao__lte=ultimo_envio)
    # Sem evento de envio registrado (dado antigo): protege tudo o que já existe.
    return set(qs.values_list('id', flat=True))


def _devolvida(registro):
    """A CAMF devolveu e a janela de complementação está aberta (a ATI pode mexer de novo)."""
    return (registro.status in ('incompleto', 'rejeitado') and registro.enviado_em is None
            and registro.complementacao_prazo is not None)


def _criterios_editaveis_na_devolucao(registro):
    """US-5.4 (20/10/2026, decisão do Paulo): devolvida como "Incompleto", a ATI só altera os
    critérios de qualidade que a CAMF recusou — o resto já foi aceito e fica travado. Devolve o
    conjunto de ids de `criterio_qualidade_meta` editáveis, ou None quando não há restrição.

    "Rejeitado" fica SEM restrição de propósito: é a avaliação de "sem condições de avaliar" —
    a ATI precisa poder refazer o relatório, não um critério."""
    if not _devolvida(registro) or registro.status != 'incompleto':
        return None
    from portal.revisao import _recusados_de
    return _recusados_de(registro)


def _bloqueio_na_devolucao(registro, post, criterios_editaveis):
    """Trava do lado do servidor para a US-5.4 — a tela já esconde os controles, mas um POST
    montado à mão não pode passar. Devolve a mensagem de recusa, ou None se a ação é permitida."""
    acao = post.get('acao')
    recusa = ('Nesta devolução, só os critérios de qualidade recusados pela CAMF podem ser '
              'alterados — o restante já foi aceito.')
    if acao == 'evidencia':
        ok = (post.get('tipo') == 'criterio' and (post.get('criterio') or '').isdigit()
              and int(post['criterio']) in criterios_editaveis)
        return None if ok else recusa
    if acao == 'declarar_atendido_por_produto':
        ok = (post.get('criterio') or '').isdigit() and int(post['criterio']) in criterios_editaveis
        return None if ok else recusa
    if acao == 'usar_evidencia_anterior':
        destino = post.get('destino') or ''
        ok = (destino.startswith('criterio:') and destino[9:].isdigit()
              and int(destino[9:]) in criterios_editaveis)
        return None if ok else recusa
    if acao == 'remover_evidencia':
        ok = registro_entrega_evidencia.objects.filter(
            registro_entrega=registro, id=post.get('evidencia_id'), tipo='criterio',
            criterio_qualidade_meta_id__in=criterios_editaveis).exists()
        return None if ok else recusa
    return recusa   # "Salvar rascunho" do formulário principal: textos/execução/datas travados


def _autosave_textos(registro, post, pode_editar, devolucao_restrita, usuario):
    """US-4.1 (20/10/2026): salvamento automático dos campos de texto, chamado pelo navegador
    alguns segundos depois de a pessoa parar de digitar. Bug relatado: digitava os textos, anexava
    uma imagem e o recarregamento da página apagava o que ainda não tinha sido salvo. Só grava os
    campos de texto que vieram no pedido — nada de nota, situação ou vínculo.

    Na devolução restrita (US-5.5), os textos normais ficam travados — exceto
    `comentario_entrega_ati` (item 8, 27/10/2026), a contestação da ATI, que continua autosalvável
    mesmo com os demais campos bloqueados.

    28/10/2026: entra na trilha de auditoria (antes não entrava, e como o texto já estava gravado
    quando a pessoa clicava "Salvar rascunho", os textos nunca apareciam lá) e devolve o `token`
    novo — o salvamento muda `dt_atualizacao`, e sem trocar o token da página o "Salvar rascunho"
    seguinte acusava "Outra pessoa salvou" contra a própria pessoa e descartava o que ela enviou."""
    if not pode_editar:
        return JsonResponse({'ok': False}, status=403)
    if devolucao_restrita and 'comentario_entrega_ati' not in post:
        return JsonResponse({'ok': False}, status=403)
    campos = [c for c in CAMPOS_TEXTO if c in post]
    if devolucao_restrita:
        campos = [c for c in campos if c == 'comentario_entrega_ati']
    antigos = {c: getattr(registro, c) for c in campos}
    for campo in campos:
        setattr(registro, campo, (post.get(campo) or '').strip() or None)
    if campos:
        registro.save(update_fields=campos + ['dt_atualizacao'])
        _registrar_edicoes(registro, antigos, usuario, 'ati', campos)
    # `token`: o autosave muda `dt_atualizacao`, que é o token do aviso de sobrescrita (item 3b) —
    # sem devolver o novo valor pro JS atualizar o campo oculto, o "Salvar" seguinte da própria
    # pessoa seria recusado como se outra pessoa tivesse salvo no meio.
    return JsonResponse({'ok': True, 'hora': timezone.now().strftime('%H:%M'),
                         'token': registro.dt_atualizacao.isoformat()})


def _autosave_pendente(registro, post, usuario):
    """Os mini-formulários da Seção 3 (anexar/remover evidência, declarar critério atendido pelo
    produto principal) são POSTs separados do formulário principal — o JS do template (ver
    `relatorio_form.html`) leva junto o que está na tela e ainda não foi salvo, e esta função
    persiste antes de a página recarregar. Sem isso, a mudança "voltaria" ao valor antigo no
    recarregamento (achado do João, 16/10/2026, para Execução/Prazo).

    20/10/2026 (US-4.1): passou a cobrir também os textos, a data de entrega e a quantidade — o
    bug relatado pelo Paulo era exatamente o texto sumindo ao anexar arquivo. E cada campo só é
    tocado se VEIO no pedido: antes, a ausência do "sem demanda" (que o JS não mandava) era lida
    como "desmarcado", e anexar a própria declaração desmarcava a declaração.

    28/10/2026: o que vem junto entra na trilha de auditoria, como no "Salvar rascunho"."""
    antigos = {c: getattr(registro, c) for c in CAMPOS_AUDITADOS_ATI}
    mudou = False
    for campo in CAMPOS_TEXTO:
        if campo in post:
            valor = (post.get(campo) or '').strip() or None
            if valor != getattr(registro, campo):
                setattr(registro, campo, valor)
                mudou = True
    if 'dt_entrega' in post:
        from django.utils.dateparse import parse_date
        valor = parse_date(post.get('dt_entrega') or '') if post.get('dt_entrega') else None
        if valor != registro.dt_entrega:
            registro.dt_entrega = valor
            mudou = True
    if 'qtd_metas_aplicadas' in post:
        from decimal import Decimal, InvalidOperation
        bruto = (post.get('qtd_metas_aplicadas') or '').strip().replace(',', '.')
        try:
            valor = Decimal(bruto) if bruto else None
        except InvalidOperation:
            valor = registro.qtd_metas_aplicadas   # inválido: mantém o que estava
        if valor != registro.qtd_metas_aplicadas:
            registro.qtd_metas_aplicadas = valor
            mudou = True
    if post.get('situacao_execucao') and post['situacao_execucao'] != registro.situacao_execucao:
        registro.situacao_execucao = post['situacao_execucao']
        mudou = True
    if 'situacao_prazo' in post and (post.get('situacao_prazo') or None) != registro.situacao_prazo:
        registro.situacao_prazo = post.get('situacao_prazo') or None
        mudou = True
    if 'sem_demanda_no_mes' in post and bool(post.get('sem_demanda_no_mes')) != registro.sem_demanda_no_mes:
        registro.sem_demanda_no_mes = bool(post.get('sem_demanda_no_mes'))
        mudou = True
    if mudou:
        _aplicar_situacao_prazo_automatica(registro)
        _regravar_notas(registro)
        _registrar_edicoes(registro, antigos, usuario, 'ati', CAMPOS_AUDITADOS_ATI)


def _motivos_nota_camf(registro, criterios_info):
    """US-5.3 (20/10/2026): na devolução, a ATI vê a nota prévia da CAMF E o que a derrubou —
    critério recusado, data ou quantidade revisadas. Lista de frases curtas para a tela."""
    if registro.status == 'rejeitado':
        return ['Avaliação "Rejeitado": a nota fica zerada até o relatório ser refeito e reavaliado.']
    from portal.revisao import _recusados_de
    recusados = _recusados_de(registro)
    motivos = [f'Critério recusado: {info.criterio_qualidade.nome}'
               for info in criterios_info if info.criterio_qualidade_id in recusados]
    if registro.dt_entrega_revisada:
        motivos.append(f'Data de entrega considerada pela CAMF: {registro.dt_entrega_revisada:%d/%m/%Y}')
    if registro.qtd_metas_aplicadas_revisada is not None:
        motivos.append(f'Quantidade considerada pela CAMF: {registro.qtd_metas_aplicadas_revisada}')
    return motivos


def _avaliacao_concluida(registro, criterios_info):
    """Faixa "Avaliação concluída" na ficha da ATI (04/11/2026, mockup aprovado): Validada (devolvida como
    Validado) ou Incompleto/Rejeitado sem complementação (devolvida com 0 dias). Junto vai o comentário
    geral da CAMF — que antes a ATI não via numa validação — e o que pesou na nota."""
    from portal.revisao import _encerrada_sem_complementacao, _ultima_devolucao, _validado_devolvido
    if registro.status == 'validado' and _validado_devolvido(registro):
        resultado = 'validada'
    elif _encerrada_sem_complementacao(registro):
        resultado = registro.status
    else:
        return {'avaliacao_concluida': None}
    return {'avaliacao_concluida': resultado, 'avaliacao_concluida_em': _ultima_devolucao(registro),
            'motivos_conclusao': [] if resultado == 'validada' else _motivos_nota_camf(registro, criterios_info)}


def _limpar_conteudo_preenchido(registro):
    """Pedido do João, 22/10/2026: Execução de volta pra "— escolha —" (com Prazo também em
    branco) é equivalente a apagar a ficha inteira — sem isso, os campos escondidos só por CSS
    (`display:none`, ainda dentro do `<form>`) continuam sendo submetidos com o valor antigo, e o
    que parecia "limpo" na tela reaparecia ao reabrir o registro. Limpa tudo que só faz sentido com
    alguma Execução escolhida: os textos da Seção 2, entrega/quantidade/acompanhamento da Seção 3,
    as evidências anexadas — vínculos de atividade/espaço são limpos à parte, por quem chama (não
    dá pra fazer aqui sem o `inst`/POST que `_sincronizar_vinculos` pede). NÃO mexe no que é do
    lado da CAMF (status da revisão, comentários por item, critérios revisados) — isso é histórico
    de revisão, não preenchimento da ATI, e sobrevive à ficha ser esvaziada."""
    for campo in CAMPOS_TEXTO:
        setattr(registro, campo, None)
    registro.situacao_prazo = None
    registro.necessita_acomp_camf = False
    registro.sem_demanda_no_mes = False
    registro.dt_entrega = None
    registro.qtd_metas_aplicadas = None
    registro_entrega_evidencia.objects.filter(registro_entrega=registro).delete()


def _apagar_resolucao_tardia_nao_enviada(registro_nativo):
    """Pedido do João, 22/10/2026: a geração "de verdade"/oficial do carry-over só vai acontecer no
    envio em lote do coordenador (Fase 7, ainda não implementada) — até lá, enquanto nada naquela
    cadeia foi enviado, é tudo rascunho, e "desfazer" significa apagar o registro de resolução
    tardia (carry-over, `_registro_carryover`) de verdade, não só mascarar um aviso. A pílula
    "Atrasada desde <mês>" não depende de nenhum registro existir (item E) — continua aparecendo
    normalmente depois do apagão, porque nada foi de fato concluído ainda.

    Só chamar quando `registro_nativo` for o rascunho NATIVO (quem chama já checou isso) — nunca
    apaga o próprio nativo, só a resolução tardia associada, e só se ela ainda não tiver sido
    enviada (`enviado_em is None` — gatilho de "confirmado" por enquanto, reaproveitando o botão
    "Enviar" que já existe em cada ficha). Devolve `True` se apagou algo, pra mensagem ao usuário."""
    # 23/10/2026: `_registro_carryover` espera a lista COM o nativo (é ele quem serve de
    # referência pro "primeiro criado") — não excluir aqui, ou um único "outro" registro nunca
    # seria reconhecido como carry-over (a função devolveria None achando que só existe o nativo).
    todos = registro_entrega.objects.filter(
        meta_padrao_monitoramento=registro_nativo.meta_padrao_monitoramento,
        regiao=registro_nativo.regiao,
        periodo_avaliatorio=registro_nativo.periodo_avaliatorio)
    carryover = _registro_carryover(todos)
    if carryover is not None and carryover.enviado_em is None:
        carryover.delete()
        return True
    return False


def _aplicar_situacao_prazo_automatica(registro):
    """Fonte única de verdade (22/10/2026): quando já existe data de entrega REAL, ela decide a
    "Situação em relação ao prazo" no servidor — o preview do formulário (JS,
    `relatorio_form.html`) já recalcula isso ao vivo, mas o servidor não pode depender do JS ter
    rodado certo (JS desligado, autosave, requisição fora do navegador). Chamar depois de
    `registro.dt_entrega` já estar no valor final (inclusive depois de qualquer limpeza por sair
    de "Concluída") e antes de salvar. Sem as duas datas, não mexe — mantém o que já estava."""
    sugestao = regras.situacao_prazo_de_entrega(registro.dt_entrega, registro.dt_prevista)
    if sugestao:
        registro.situacao_prazo = sugestao


def _aplicar_campos(registro, dados):
    for campo in CAMPOS_TEXTO:
        setattr(registro, campo, (dados.get(campo) or '').strip() or None)
    registro.situacao_execucao = dados.get('situacao_execucao') or None
    registro.situacao_prazo = dados.get('situacao_prazo') or None
    registro.necessita_acomp_camf = bool(dados.get('necessita_acomp_camf'))
    # Fase 5, item D (redesenho 16/10/2026): declaração independente da Execução, só pras metas
    # elegíveis — o checkbox só é renderizado no template quando `permite_sem_demanda`, mas o
    # atributo do model não impõe isso (é a visão quem decide o que mostra).
    registro.sem_demanda_no_mes = bool(dados.get('sem_demanda_no_mes'))
    registro.dt_entrega = dados.get('dt_entrega') or None
    # Campo texto (não "number"): "number" com vírgula decimal (comum no Brasil, ex. "150,5")
    # é inválido pro navegador, que silenciosamente reseta o campo pra vazio sem mostrar erro —
    # era exatamente o bug de "quantidade não salva" relatado em 07/10/2026. Aceita os dois.
    qtd = (dados.get('qtd_metas_aplicadas') or '').strip().replace(',', '.')
    registro.qtd_metas_aplicadas = qtd or None


# Rótulo de cada campo de texto simples (pra compor o aviso de "falta preencher").
_ROTULO_TEXTO = {
    'justificativa': 'Justificativa', 'metodologia': 'Metodologia',
    'desafios': 'Desafios e dificuldades', 'estrategias': 'Estratégias adotadas',
    'proximos_passos': 'Próximos passos',
}


def _campos_faltando(registro):
    """Campos que a situação atual exige (regra da Irla, `campos_visiveis`) e ainda estão vazios —
    vira aviso ao clicar "Salvar rascunho" (não bloqueia o salvar; rascunho pode ficar incompleto,
    a ATI volta depois). Consulta o banco direto, pra servir tanto o 'novo' quanto o 'editar' sem
    precisar que quem chama já tenha os critérios/evidências em mãos.

    Devolve `[{'chave': ..., 'rotulo': ...}]` (não só texto) desde a Fase 1c, item G — `chave` bate
    com o `id`/`data-bloco` real do campo no template, pra o JS destacar visualmente cada campo
    pendente, não só listar em texto no topo da página. Quem só precisa do texto (mensagens) usa
    `rotulo`."""
    if not registro.situacao_execucao or not registro.situacao_prazo:
        return [{'chave': 'situacao_execucao', 'rotulo': 'Situação de execução/prazo'}]
    visiveis = regras.campos_visiveis(registro.situacao_execucao, registro.situacao_prazo or '')
    faltando = []
    for bloco, rotulo in _ROTULO_TEXTO.items():
        if bloco in visiveis and not getattr(registro, bloco):
            faltando.append({'chave': bloco, 'rotulo': rotulo})
    if 'acomp_camf' in visiveis and registro.necessita_acomp_camf and not registro.acomp_camf_descricao:
        faltando.append({'chave': 'acomp_camf_descricao', 'rotulo': 'Descrição do acompanhamento CAMF'})
    if 'data_entrega' in visiveis and not registro.dt_entrega:
        faltando.append({'chave': 'data_entrega', 'rotulo': 'Data de entrega'})
    # "Sem demanda no mês" (Fase 5, item D, redesenho 16/10/2026): a declaração (anexada em
    # "Outros documentos", tipo=declaracao_sem_demanda) dispensa produto principal, critério de
    # qualidade e quantidade — a CAMF decide na revisão se aceita ou exige o envio normal; aqui só
    # exige o anexo em si.
    if registro.sem_demanda_no_mes:
        tem_declaracao = registro_entrega_evidencia.objects.filter(
            registro_entrega=registro, tipo='declaracao_sem_demanda').exists()
        if not tem_declaracao:
            faltando.append({'chave': 'outros-documentos',
                             'rotulo': 'Declaração de sem demanda (anexo em Outros documentos)'})
        return faltando
    if ('quantidade' in visiveis and registro.meta_padrao_monitoramento.indica_quantitativa
            and registro.qtd_metas_aplicadas is None):
        faltando.append({'chave': 'qtd_metas_aplicadas', 'rotulo': 'Quantidade aplicada'})
    if 'documentacao' in visiveis:
        tem_produto_principal = registro_entrega_evidencia.objects.filter(
            registro_entrega=registro, tipo='produto_principal').exists()
        if not tem_produto_principal:
            faltando.append({'chave': 'produto-principal', 'rotulo': 'Produto principal (anexo)'})
    if 'criterios_qualidade' in visiveis:
        exigidos = (meta_padrao_monitoramento_criterio.objects
                    .filter(meta_padrao_monitoramento=registro.meta_padrao_monitoramento)
                    .select_related('criterio_qualidade'))
        atendidos = set(registro_entrega_evidencia.objects.filter(
            registro_entrega=registro, tipo='criterio', criterio_qualidade_meta__isnull=False
        ).values_list('criterio_qualidade_meta_id', flat=True))
        for info in exigidos:
            if info.criterio_qualidade_id not in atendidos:
                faltando.append({'chave': f'criterio-{info.criterio_qualidade_id}',
                                 'rotulo': f'Critério de qualidade: {info.criterio_qualidade.nome}'})
    return faltando


# Lead-in pra descrição curta e dinâmica (14/10/2026, pedido do João): quando a meta tem entregas
# rotuladas por processo decisório, a "Descrição da meta" deixa de mostrar o texto oficial
# completo (com os 5 processos listados) e passa a mostrar só o processo escolhido — chave por
# (grupo, código), igual a `_OBSERVACAO_META_ESPECIAL`.
_DESCRICAO_DINAMICA_LEAD_IN = {
    ('padrao', '7'): 'Envolvimento das pessoas atingidas, incluída fase preparatória e devolutiva, no processo decisório {rotulo}.',
    ('r1r2', '7'): 'Envolvimento das pessoas atingidas, incluída fase preparatória e devolutiva, no processo decisório {rotulo}.',
    ('padrao', '12'): 'Envolvimento das pessoas atingidas para contribuições ao plano participativo, no processo decisório {rotulo}.',
    ('r1r2', '12'): 'Envolvimento das pessoas atingidas para contribuições ao plano participativo, no processo decisório {rotulo}.',
    ('padrao', '17'): 'Entrega/divulgação de material impresso e digital para auxiliar as pessoas atingidas na decisão sobre projetos, referente ao processo decisório {rotulo}.',
    ('r1r2', '14'): 'Entrega/divulgação de material impresso e digital para auxiliar as pessoas atingidas na decisão sobre projetos, referente ao processo decisório {rotulo}.',
}


def _descricao_dinamica(meta, grupo, rotulo):
    """Versão curta da descrição, focada só no processo decisório escolhido — substitui o texto
    oficial completo (que lista os 5 processos) quando já se sabe qual é o processo desta
    entrega. Sem lead-in cadastrado (a maioria das metas), devolve None — mantém a descrição
    oficial como está."""
    modelo = _DESCRICAO_DINAMICA_LEAD_IN.get((grupo, meta.codigo))
    return modelo.format(rotulo=rotulo) if modelo and rotulo else None


def _avisos_espelho(meta):
    """{n_entrega: aviso} — quando essa entrega é escolhida, o que acontece com outra meta
    correlacionada: "espelha" (ver `espelha_meta`) copia TUDO automaticamente (ex. meta 7 entrega
    4 → meta 12); "sugere" (ver `sugere_processo_de`) só pré-seleciona o MESMO processo quando
    essa outra meta for aberta, o conteúdo dela continua independente (ex. meta 7 entrega 1-3 →
    meta 17/14). Mostrado no painel "Contexto da Entrega", achado do João 14/10/2026.

    Bidirecional desde 15/10/2026 (Fase 1c, item B): antes só o lado APONTADO (7/4) recebia aviso
    — a 17/14 (lado que aponta, via `sugere_processo_de`) ficava sem nada daqui, só com o
    `nota_redundancia` estático e desatualizado. Agora os dois lados recebem aviso desta função,
    com o mesmo padrão de frase (o `nota_redundancia` continua existindo no banco como fallback
    pra meta que tenha correlação mas não se encaixe nos dois mecanismos abaixo)."""
    avisos = {}
    # Lado apontado: a própria `meta` espelha/é sugerida por outra — quem a referencia.
    for espelho in meta.espelhada_por.all():
        avisos[espelho.espelha_n_entrega] = (
            f'Ao selecionar esse processo decisório, o registro da meta {espelho.codigo} é criado '
            f'automaticamente com os mesmos dados — não precisa preencher nada nela.')
    for sugerida in meta.sugerida_por.all():
        ns = meta_prazo.objects.filter(
            meta_padrao_monitoramento=sugerida, rotulo__isnull=False).values_list('n_entrega', flat=True)
        for n in ns:
            avisos[n] = (
                f'Ao selecionar esse processo decisório, o mesmo já vem pré-selecionado quando '
                f'você abrir a meta {sugerida.codigo} — o conteúdo dela continua independente.')
    # Lado que aponta: a própria `meta` sugere processo de outra — suas entregas rotuladas
    # (1-3, ex. 17/14) recebem o aviso referenciando a meta de origem (ex. 7/4).
    if meta.sugere_processo_de_id:
        ns = meta_prazo.objects.filter(
            meta_padrao_monitoramento=meta, rotulo__isnull=False).values_list('n_entrega', flat=True)
        origem = meta.sugere_processo_de.codigo
        for n in ns:
            avisos[n] = (
                f'Ao selecionar esse processo decisório, o mesmo já vem pré-selecionado quando '
                f'você abrir a meta {origem} — o conteúdo desta entrega (evidências, descrição) '
                f'continua independente.')
    return avisos


_CAMPOS_ESPELHO = [
    'situacao_execucao', 'situacao_prazo', 'dt_entrega', 'qtd_metas_aplicadas',
    'justificativa', 'metodologia', 'desafios', 'estrategias', 'proximos_passos',
    'necessita_acomp_camf', 'acomp_camf_descricao', 'comentario_entrega_ati', 'nota_prazo',
    'nota_qualidade', 'nota_quantidade', 'nota_item', 'nota_item_sem_pesquisa', 'preenchido_por',
    'enviado_em',
]


def _sincronizar_espelho(meta_espelho, fonte):
    """Cria/atualiza o `registro_entrega` de uma meta "espelho" (hoje só a meta 12, que espelha a
    entrega 4 da meta 7 — `meta_padrao_monitoramento.espelha_meta`/`espelha_n_entrega`, decisão do
    João em 13/10/2026) a partir do registro de origem — mesma região/mês, mesmos dados e
    evidências. A ATI nunca preenche a meta espelho diretamente; isso é chamado sempre que o
    panorama é montado, então fica em dia sem precisar instrumentar todo ponto de salvamento da
    meta de origem. `status`/`comentario` da revisão da CAMF NÃO são copiados — a meta espelho
    tem seu próprio ciclo de revisão, independente do da meta de origem."""
    destino, criado = registro_entrega.objects.get_or_create(
        meta_padrao_monitoramento=meta_espelho, regiao=fonte.regiao,
        periodo_avaliatorio=fonte.periodo_avaliatorio,
        defaults={'id_externo': uuid.uuid4().hex, 'origem': fonte.origem})
    mudou = criado
    for campo in _CAMPOS_ESPELHO:
        if getattr(destino, campo) != getattr(fonte, campo):
            setattr(destino, campo, getattr(fonte, campo))
            mudou = True
    if mudou:
        destino.save()
    evidencias_fonte = list(registro_entrega_evidencia.objects.filter(registro_entrega=fonte))
    assinatura_fonte = {(e.tipo, e.criterio_qualidade_meta_id, e.arquivo.name) for e in evidencias_fonte}
    assinatura_destino = {(e.tipo, e.criterio_qualidade_meta_id, e.arquivo.name)
                          for e in registro_entrega_evidencia.objects.filter(registro_entrega=destino)}
    if assinatura_fonte != assinatura_destino:
        registro_entrega_evidencia.objects.filter(registro_entrega=destino).delete()
        for e in evidencias_fonte:
            nova = registro_entrega_evidencia(
                registro_entrega=destino, tipo=e.tipo,
                criterio_qualidade_meta_id=e.criterio_qualidade_meta_id, descricao=e.descricao,
                nome_original=e.nome_original)
            nova.arquivo.name = e.arquivo.name   # reaproveita o arquivo já salvo, sem duplicar
            nova.save()
    return destino


def _sincronizar_vinculos(registro, inst, dados):
    """Reescreve os vínculos M:N a partir do que veio no POST, sempre limitado ao que é da ATI.

    A atividade PRINCIPAL não vem do formulário (é campo travado): é derivada do orçamento pela
    meta/região e gravada com `principal=True`. As do checkbox entram como secundárias
    (`principal=False`), sem a principal."""
    principal = cat_ativ.atividade_principal(registro.meta_padrao_monitoramento, registro.regiao)
    principal_id = principal.id if principal else None

    # Secundárias podem ser do plano da meta OU do outro plano da mesma região (27/10/2026) —
    # nunca de uma região diferente.
    pl = cat_ativ.plano_da_meta(registro.meta_padrao_monitoramento, registro.regiao)
    outro_pl = _outro_plano(pl) if pl else None
    planos_validos = [p for p in (pl, outro_pl) if p]
    ativ_ids = {int(x) for x in dados.getlist('atividades') if x.isdigit()}
    ativ_ids.discard(principal_id)
    secundarias = (set(atividade.objects.filter(plano__in=planos_validos, id__in=ativ_ids)
                      .values_list('id', flat=True))
                   if planos_validos else set())

    desejadas = set(secundarias) | ({principal_id} if principal_id else set())
    registro_entrega_atividade.objects.filter(registro_entrega=registro).exclude(
        atividade_id__in=desejadas).delete()
    if principal_id:
        registro_entrega_atividade.objects.update_or_create(
            registro_entrega=registro, atividade_id=principal_id, defaults={'principal': True})
    for aid in secundarias:
        registro_entrega_atividade.objects.update_or_create(
            registro_entrega=registro, atividade_id=aid, defaults={'principal': False})

    esp_ids = {int(x) for x in dados.getlist('espacos') if x.isdigit()}
    validos = set(espaco_participativo.objects.filter(
        atividade__plano__instituicao=inst, id__in=esp_ids).values_list('id', flat=True))
    registro_entrega_espaco.objects.filter(registro_entrega=registro).exclude(
        espaco_participativo_id__in=validos).delete()
    for eid in validos:
        registro_entrega_espaco.objects.get_or_create(registro_entrega=registro, espaco_participativo_id=eid)


_ROTULO_TIPO_EVIDENCIA = dict(TIPO_EVIDENCIA_CHOICES)


def _evidencias_anteriores(registro):
    """Arquivos das OUTRAS fichas da mesma entrega — meta + região + nº de entrega (25/11/2026,
    pedido do Paulo). A ATI anexa ao longo dos meses com a meta "Em andamento"; na ficha em que a
    meta é concluída, reaproveita com "Usar este arquivo". A região fixa a ATI (cada região é de
    uma ATI só), então nunca aparece arquivo de outra instituição. Arquivo cujo caminho já está
    nesta ficha não aparece (já foi usado)."""
    ja_aqui = set(registro_entrega_evidencia.objects.filter(registro_entrega=registro)
                  .values_list('arquivo', flat=True))
    qs = (registro_entrega_evidencia.objects
          .filter(registro_entrega__meta_padrao_monitoramento_id=registro.meta_padrao_monitoramento_id,
                  registro_entrega__regiao_id=registro.regiao_id,
                  registro_entrega__n_entrega=registro.n_entrega)
          .exclude(registro_entrega=registro)
          .select_related('registro_entrega', 'criterio_qualidade_meta')
          .order_by('-registro_entrega__periodo_avaliatorio', 'id'))
    vistos, saida = set(), []
    for ev in qs:
        if ev.arquivo.name in ja_aqui or ev.arquivo.name in vistos:
            continue
        vistos.add(ev.arquivo.name)
        ev.nome_arquivo = ev.nome_exibicao
        ev.periodo_origem = ev.registro_entrega.periodo_avaliatorio
        ev.tipo_origem = (ev.criterio_qualidade_meta.nome if ev.tipo == 'criterio' and ev.criterio_qualidade_meta
                          else _ROTULO_TIPO_EVIDENCIA.get(ev.tipo, ev.tipo))
        saida.append(ev)
    return saida


def _usar_evidencia_anterior(request, registro):
    """"Usar este arquivo": cria nesta ficha uma evidência que aponta para o MESMO arquivo em disco
    (sem novo upload) — igual ao "O produto principal já atende". `destino` = 'produto_principal',
    'outro' ou 'criterio:<id>'. Só aceita arquivo da lista de `_evidencias_anteriores` (mesma
    entrega, mesma região): um id digitado à mão de outra ATI ou outra meta é recusado. Devolve a
    âncora para onde a tela volta."""
    origem = {ev.id: ev for ev in _evidencias_anteriores(registro)}.get(
        int(request.POST['evidencia_id']) if request.POST.get('evidencia_id', '').isdigit() else None)
    destino = request.POST.get('destino') or ''
    criterio = None
    if destino.startswith('criterio:') and destino[9:].isdigit():
        criterio = criterio_qualidade_meta.objects.filter(id=int(destino[9:])).first()
        tipo, ancora = 'criterio', f'criterio-{destino[9:]}'
    elif destino == 'produto_principal':
        tipo, ancora = 'produto_principal', 'produto-principal'
    else:
        tipo, ancora = 'outro', 'outros-documentos'
    if origem is None or (tipo == 'criterio' and criterio is None):
        messages.error(request, 'Não foi possível usar o arquivo — atualize a página e tente de novo.')
        return 'arquivos-anteriores'
    with transaction.atomic():
        nova = registro_entrega_evidencia.objects.create(
            registro_entrega=registro, tipo=tipo, criterio_qualidade_meta=criterio,
            arquivo=origem.arquivo.name, nome_original=origem.nome_original,
            descricao=(origem.descricao or f'Arquivo da ficha de {origem.registro_entrega.periodo_avaliatorio}')[:200])
        _registrar_evidencia(registro, nova, request.user, 'ati')
    _regravar_notas(registro)
    messages.success(request, f'Arquivo "{nova.nome_exibicao}" usado nesta ficha.')
    return ancora


def _adicionar_evidencia(request, registro):
    """Anexa um ou mais arquivos de uma vez (seleção múltipla no mesmo slot — produto principal,
    critério ou outros documentos). Um .zip na seleção é aberto em memória e cada arquivo de
    dentro vira uma evidência própria, herdando o tipo/critério do slot onde foi solto (decisão do
    Paulo, 08/10/2026 — ver demandas.md). Tudo ou nada: se qualquer arquivo final (solto ou de
    dentro de um zip) falhar a validação, nenhum é gravado."""
    arquivos = request.FILES.getlist('arquivo')
    if not arquivos:
        return ['Escolha pelo menos um arquivo.']
    tipo = request.POST.get('tipo') or 'produto_principal'
    criterio = None
    if tipo == 'criterio':
        criterio = criterio_qualidade_meta.objects.filter(id=request.POST.get('criterio')).first()
        if criterio is None:
            return ['Escolha o critério de qualidade desta evidência.']

    from django.core.exceptions import ValidationError
    from django.core.files.base import ContentFile
    from camf.models import TAMANHO_MAX_EVIDENCIA, validar_arquivo_evidencia
    from . import seguranca

    erros = []
    finais = []  # [(nome, arquivo_pronto_pra_salvar, nome_do_zip_de_origem_ou_None)]
    for arquivo in arquivos:
        if (arquivo.name or '').lower().endswith('.zip'):
            extraidos, erros_zip = seguranca.extrair_arquivos_zip(arquivo.read(), TAMANHO_MAX_EVIDENCIA)
            if erros_zip:
                erros.extend(f'{arquivo.name}: {e}' for e in erros_zip)
                continue
            for nome, conteudo in extraidos:
                finais.append((nome, ContentFile(conteudo, name=nome), arquivo.name))
        else:
            finais.append((arquivo.name, arquivo, None))

    if erros:
        return erros

    # Teto por submissão, igual para arquivo solto e vindo de zip (08/10/2026): sem isto, a
    # seleção múltipla direta não tinha limite de quantidade/total — só o de 40 MB por arquivo —
    # e dava pra selecionar centenas de arquivos de uma vez sem trava nenhuma. Mesmos números do
    # zip (`seguranca.LIMITE_ARQUIVOS_ZIP`/`LIMITE_TOTAL_DESCOMPACTADO_ZIP`), pra o teto de espaço
    # em disco por envio ser previsível não importa o caminho (direto ou zip).
    if len(finais) > seguranca.LIMITE_ARQUIVOS_ZIP:
        return [f'esta seleção tem {len(finais)} arquivos e o limite é '
                f'{seguranca.LIMITE_ARQUIVOS_ZIP} por envio. Anexe em mais de uma vez.']
    total = sum(p.size for _, p, _ in finais)
    if total > seguranca.LIMITE_TOTAL_DESCOMPACTADO_ZIP:
        return ['o total desta seleção passa de 200 MB. Anexe em mais de uma vez.']

    for nome, pronto, origem in finais:
        try:
            validar_arquivo_evidencia(pronto)
        except ValidationError as e:
            onde = f'{nome} (dentro de {origem})' if origem else nome
            erros.extend(f'{onde}: {m}' for m in e.messages)
    if erros:
        return erros

    descricao = (request.POST.get('descricao') or '').strip()[:200] or None
    with transaction.atomic():
        for nome, pronto, _ in finais:
            nova = registro_entrega_evidencia.objects.create(
                registro_entrega=registro, tipo=tipo, criterio_qualidade_meta=criterio,
                arquivo=pronto, descricao=descricao,
                nome_original=os.path.basename(nome or '')[:255] or None)
            _registrar_evidencia(registro, nova, request.user, 'ati')
    return []


def _dados_de(registro):
    d = {c: getattr(registro, c) or '' for c in CAMPOS_TEXTO}
    d.update({
        'meta_padrao_monitoramento': registro.meta_padrao_monitoramento_id,
        'regiao': registro.regiao_id,
        'periodo_avaliatorio': registro.periodo_avaliatorio or '',
        'situacao_execucao': registro.situacao_execucao or '',
        'situacao_prazo': registro.situacao_prazo or '',
        'necessita_acomp_camf': registro.necessita_acomp_camf,
        'sem_demanda_no_mes': registro.sem_demanda_no_mes,
        'dt_entrega': registro.dt_entrega.isoformat() if registro.dt_entrega else '',
        'qtd_metas_aplicadas': registro.qtd_metas_aplicadas if registro.qtd_metas_aplicadas is not None else '',
    })
    return d
