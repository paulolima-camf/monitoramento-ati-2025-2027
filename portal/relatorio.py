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
import uuid

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render

from ati_camf.blocos import BLOCOS
from ati_camf.models import TIPO_PLANO_CHOICES, instituicao_regiao, plano, regiao
from ati_orc.models import atividade
from ati_acomp.models import espaco_participativo
from camf import catalogo_atividades as cat_ativ
from camf import catalogo_datas as cat
from camf import monitoramento_regras as regras
from camf.models import (criterio_qualidade_meta, meta_padrao_monitoramento, registro_entrega,
                         registro_entrega_atividade, registro_entrega_espaco,
                         registro_entrega_evidencia)

from .views import escopo_do_usuario, instituicoes_do_usuario

# Campos de texto do relatório (nome do input = nome do campo no model).
CAMPOS_TEXTO = ['justificativa', 'metodologia', 'desafios', 'estrategias', 'proximos_passos',
                'acomp_camf_descricao']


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


def _registros_da_conta(insts):
    regioes = regiao.objects.filter(instituicao_regiao__instituicao__in=insts)
    return (registro_entrega.objects.filter(regiao__in=regioes)
            .select_related('meta_padrao_monitoramento', 'regiao'))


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

    # registro existente por (regiao_id, meta_id) neste mês
    feitos = {(r.regiao_id, r.meta_padrao_monitoramento_id): r
              for r in _registros_da_conta(insts).filter(periodo_avaliatorio=mes_sel)}

    def eh_pi(meta):
        return meta.codigo.upper().startswith('PI')

    ORDEM = ['Anexo I.1', 'Participação Informada']
    planos = {k: [] for k in ORDEM}        # metas do mês, por plano
    sem_planos = {k: [] for k in ORDEM}    # metas sem data fixa, por plano
    total = feitas = 0
    for reg in regioes_mostrar:
        for meta, prazos in sorted(cat.metas_do_mes(ano, mes, reg).items(), key=lambda kv: kv[0].codigo):
            registro = feitos.get((reg.id, meta.id))
            planos['Participação Informada' if eh_pi(meta) else 'Anexo I.1'].append(
                {'meta': meta, 'regiao': reg, 'entregas': prazos,
                 'registro': registro, 'preenchida': registro is not None})
            total += 1
            feitas += 1 if registro else 0
        for meta in cat.metas_sem_data(reg):
            registro = feitos.get((reg.id, meta.id))
            sem_planos['Participação Informada' if eh_pi(meta) else 'Anexo I.1'].append(
                {'meta': meta, 'regiao': reg,
                 'registro': registro, 'preenchida': registro is not None})

    # Um bloco por plano, cada um com sua tabela do mês E o dropdown "sem data" logo abaixo.
    blocos = [{'nome': nome, 'linhas': planos[nome], 'sem_data': sem_planos[nome]}
              for nome in ORDEM if planos[nome] or sem_planos[nome]]

    return render(request, 'portal/relatorio_lista.html', _contexto(request, insts, {
        'meses': meses, 'mes_valor': mes_sel, 'mes_display': cat.mes_display(ano, mes),
        'regioes': regioes, 'regiao_sel': regiao_sel,
        'blocos': blocos,
        'total': total, 'feitas': feitas,
        'pode_registrar': _inst_unica(insts) is not None,
    }))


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
    apoio/gestão ficam de fora. `excluir_codigo` tira a principal da lista. É sempre de UM plano só:
    uma secundária nunca pode ser de outro plano (ponto a alinhar com o financeiro — ver memória)."""
    vistas = {}
    for a in (atividade.objects
              .filter(plano=plano_obj, classificacao_atividade__nome__icontains='fim')
              .order_by('codigo', 'id')):
        if a.codigo and a.codigo != excluir_codigo:
            vistas.setdefault(a.codigo, a)
    return list(vistas.values())


def _opcoes(atividades):
    return [{'id': a.id, 'codigo': a.codigo, 'descricao': a.descricao} for a in atividades]


def _secundarias_map(regioes, inst):
    """{'regiao_id|tipo_plano': [atividade...]} — as secundárias possíveis por plano, para o JS do
    'novo' montar o dropdown conforme região e meta. A principal é removida no JS (depende da meta)."""
    mapa = {}
    for reg in regioes:
        for p in plano.objects.filter(instituicao=inst, regiao=reg):
            mapa[f'{reg.id}|{p.tipo_plano}'] = _opcoes(_secundarias_do_plano(p))
    return mapa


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

        if not erros:
            periodo = cat.mes_valor(*mes)
            with transaction.atomic():
                r = registro_entrega(
                    id_externo=uuid.uuid4().hex, origem=f'{_sigla(inst)}-{reg.codigo}',
                    meta_padrao_monitoramento=meta, regiao=reg,
                    periodo_avaliatorio=periodo,
                )
                # Atrela à entrega do cronograma: se aquele mês tem UMA entrega dessa meta, grava o
                # número e a data prevista. Se tem várias (raro), fica em aberto (ver Questões em aberto).
                prazos = [p for p in cat.prazos_do_mes(mes[0], mes[1], reg.grupo_plano_trabalho)
                          if p.meta_padrao_monitoramento_id == meta.id]
                if len(prazos) == 1:
                    r.n_entrega = prazos[0].n_entrega
                    r.dt_prevista = prazos[0].data_prevista
                _aplicar_campos(r, dados)
                r.save()
                _sincronizar_vinculos(r, inst, dados)
            messages.success(request, 'Relatório iniciado. Agora anexe as evidências e confira a nota.')
            return redirect('portal:relatorio_editar', pk=r.pk)

    grupos = list({r.grupo_plano_trabalho for r in regioes})
    grupo = grupos[0] if len(grupos) == 1 else 'padrao'
    meses = cat.meses_disponiveis(grupo)
    # {mes_valor: {meta_id: [{n, data}]}} — o JS filtra a lista de metas e mostra a entrega de referência.
    catalogo_mes = {}
    for m in meses:
        ano_m, mes_m = cat.parse_mes(m['valor'])
        por_meta = {}
        for pr in cat.prazos_do_mes(ano_m, mes_m, grupo):
            por_meta.setdefault(pr.meta_padrao_monitoramento_id, []).append(
                {'n': pr.n_entrega, 'data': pr.data_prevista.isoformat() if pr.data_prevista else None})
        catalogo_mes[m['valor']] = por_meta

    metas_padrao = meta_padrao_monitoramento.objects.filter(
        grupo_plano_trabalho__in=[r.grupo_plano_trabalho for r in regioes])
    rotulo_tipo = dict(TIPO_PLANO_CHOICES)
    tipos_presentes = (plano.objects.filter(instituicao=inst)
                       .values_list('tipo_plano', flat=True).distinct())
    tipos_plano = [{'value': t, 'label': rotulo_tipo.get(t, t)}
                   for t in ('anexo_i1', 'participacao_informada') if t in tipos_presentes]
    return render(request, 'portal/relatorio_form.html', _contexto(request, insts, {
        'editando': False, 'erros': erros, 'dados': dados,
        'regioes': regioes,
        'tipos_plano': tipos_plano,
        'meses': meses,
        'catalogo_mes': catalogo_mes,
        'metas_padrao': metas_padrao,
        'metas_info': {m.id: {'codigo': m.codigo, 'descricao': m.descricao} for m in metas_padrao},
        'atividades_principais': _mapa_principais(regioes, metas_padrao),
        'secundarias_map': _secundarias_map(regioes, inst),
        'principal_id': None,
        'espacos': espaco_participativo.objects.filter(atividade__plano__instituicao=inst)
                   .select_related('atividade')[:500],
        'sel_atividades': set(), 'sel_espacos': set(),
        'situacao_execucao_choices': _choices('situacao_execucao'),
        'situacao_prazo_choices': _choices('situacao_prazo'),
        'mapa_visibilidade': regras.mapa_visibilidade(),
        'metas_quantitativas': list(meta_padrao_monitoramento.objects
                                    .filter(indica_quantitativa=True).values_list('id', flat=True)),
    }))


@login_required(login_url='portal:login')
def relatorio_editar_view(request, pk):
    insts = instituicoes_do_usuario(request.user)
    inst = _inst_unica(insts)
    registro = get_object_or_404(_registros_da_conta(insts), pk=pk)

    erros = []
    if request.method == 'POST' and inst is not None:
        acao = request.POST.get('acao')
        if acao == 'evidencia':
            erros = _adicionar_evidencia(request, registro)
            if not erros:
                messages.success(request, 'Evidência anexada.')
                return redirect('portal:relatorio_editar', pk=pk)
        elif acao == 'remover_evidencia':
            registro_entrega_evidencia.objects.filter(
                registro_entrega=registro, id=request.POST.get('evidencia_id')).delete()
            messages.success(request, 'Evidência removida.')
            return redirect('portal:relatorio_editar', pk=pk)
        else:
            with transaction.atomic():
                _aplicar_campos(registro, request.POST)
                registro.periodo_avaliatorio = (request.POST.get('periodo_avaliatorio')
                                                or registro.periodo_avaliatorio)[:30]
                # nota_prazo é entrada (a régua de prazo/J5 está em aberto) — aceita se enviada.
                np = request.POST.get('nota_prazo')
                if np not in (None, ''):
                    registro.nota_prazo = np
                notas = regras.calcular_notas(registro)
                for campo, valor in notas.items():
                    setattr(registro, campo, valor)
                registro.save()
                _sincronizar_vinculos(registro, inst, request.POST)
            messages.success(request, 'Relatório salvo. Nota recalculada.')
            return redirect('portal:relatorio_editar', pk=pk)

    notas = regras.calcular_notas(registro)
    criterios = registro.meta_padrao_monitoramento.criterios_qualidade.all()
    principal = cat_ativ.atividade_principal(registro.meta_padrao_monitoramento, registro.regiao)
    plano_meta = cat_ativ.plano_da_meta(registro.meta_padrao_monitoramento, registro.regiao)
    secundarias = _secundarias_do_plano(
        plano_meta, excluir_codigo=principal.codigo if principal else None) if plano_meta else []
    return render(request, 'portal/relatorio_form.html', _contexto(request, insts, {
        'editando': True, 'registro': registro, 'erros': erros, 'dados': _dados_de(registro),
        'regioes': _regioes_da_conta(inst) if inst else regiao.objects.none(),
        'metas_padrao': meta_padrao_monitoramento.objects.filter(
            grupo_plano_trabalho=registro.regiao.grupo_plano_trabalho),
        'espacos': (espaco_participativo.objects.filter(atividade__plano__instituicao=inst)
                    .select_related('atividade')[:500] if inst else espaco_participativo.objects.none()),
        'atividade_principal_atual': ({'id': principal.id, 'codigo': principal.codigo,
                                       'descricao': principal.descricao} if principal else None),
        'principal_id': principal.id if principal else None,
        # Só as secundárias (finalísticas, do mesmo plano) aparecem no dropdown; a principal tem
        # campo próprio (travado). Pré-seleção por código, porque o id pode variar entre as linhas
        # repetidas da mesma atividade no orçamento.
        'secundarias_opcoes': _opcoes(secundarias),
        'sel_codigos': set(registro_entrega_atividade.objects
                           .filter(registro_entrega=registro, principal=False)
                           .values_list('atividade__codigo', flat=True)),
        'sel_espacos': set(registro_entrega_espaco.objects
                           .filter(registro_entrega=registro).values_list('espaco_participativo_id', flat=True)),
        'situacao_execucao_choices': _choices('situacao_execucao'),
        'situacao_prazo_choices': _choices('situacao_prazo'),
        'mapa_visibilidade': regras.mapa_visibilidade(),
        'metas_quantitativas': list(meta_padrao_monitoramento.objects
                                    .filter(indica_quantitativa=True).values_list('id', flat=True)),
        'criterios': criterios,
        'evidencias': registro_entrega_evidencia.objects.filter(registro_entrega=registro),
        'notas': notas,
        'pode_editar': inst is not None,
    }))


# --------------------------------------------------------------------------- helpers

def _choices(campo):
    return registro_entrega._meta.get_field(campo).choices


def _aplicar_campos(registro, dados):
    for campo in CAMPOS_TEXTO:
        setattr(registro, campo, (dados.get(campo) or '').strip() or None)
    registro.situacao_execucao = dados.get('situacao_execucao') or None
    registro.situacao_prazo = dados.get('situacao_prazo') or None
    registro.necessita_acomp_camf = bool(dados.get('necessita_acomp_camf'))
    registro.dt_entrega = dados.get('dt_entrega') or None
    qtd = dados.get('qtd_metas_aplicadas')
    registro.qtd_metas_aplicadas = qtd if qtd not in (None, '') else None


def _sincronizar_vinculos(registro, inst, dados):
    """Reescreve os vínculos M:N a partir do que veio no POST, sempre limitado ao que é da ATI.

    A atividade PRINCIPAL não vem do formulário (é campo travado): é derivada do orçamento pela
    meta/região e gravada com `principal=True`. As do checkbox entram como secundárias
    (`principal=False`), sem a principal."""
    principal = cat_ativ.atividade_principal(registro.meta_padrao_monitoramento, registro.regiao)
    principal_id = principal.id if principal else None

    # Secundárias só podem ser do MESMO plano da meta — nunca de outro plano/região.
    pl = cat_ativ.plano_da_meta(registro.meta_padrao_monitoramento, registro.regiao)
    ativ_ids = {int(x) for x in dados.getlist('atividades') if x.isdigit()}
    ativ_ids.discard(principal_id)
    secundarias = (set(atividade.objects.filter(plano=pl, id__in=ativ_ids).values_list('id', flat=True))
                   if pl else set())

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


def _adicionar_evidencia(request, registro):
    arquivo = request.FILES.get('arquivo')
    if arquivo is None:
        return ['Escolha um arquivo.']
    tipo = request.POST.get('tipo') or 'produto_principal'
    criterio = None
    if tipo == 'criterio':
        criterio = criterio_qualidade_meta.objects.filter(id=request.POST.get('criterio')).first()
        if criterio is None:
            return ['Escolha o critério de qualidade desta evidência.']
    from django.core.exceptions import ValidationError
    from camf.models import validar_arquivo_evidencia
    try:
        validar_arquivo_evidencia(arquivo)
    except ValidationError as e:
        return list(e.messages)
    registro_entrega_evidencia.objects.create(
        registro_entrega=registro, tipo=tipo, criterio_qualidade_meta=criterio,
        arquivo=arquivo, descricao=(request.POST.get('descricao') or '').strip()[:200] or None)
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
        'dt_entrega': registro.dt_entrega.isoformat() if registro.dt_entrega else '',
        'qtd_metas_aplicadas': registro.qtd_metas_aplicadas if registro.qtd_metas_aplicadas is not None else '',
        'nota_prazo': registro.nota_prazo if registro.nota_prazo is not None else '',
    })
    return d
