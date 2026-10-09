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
import uuid

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from ati_camf.blocos import BLOCOS
from ati_camf.models import TIPO_PLANO_CHOICES, instituicao_regiao, plano, regiao
from ati_orc.models import atividade
from ati_acomp.models import espaco_participativo
from camf import catalogo_atividades as cat_ativ
from camf import catalogo_datas as cat
from camf import monitoramento_regras as regras
from camf.models import (criterio_qualidade_meta, meta_padrao_monitoramento,
                         meta_padrao_monitoramento_criterio, meta_prazo, meta_regra_quantidade,
                         registro_entrega, registro_entrega_atividade, registro_entrega_espaco,
                         registro_entrega_evidencia, registro_entrega_historico)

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
            liberada = cat.metas_sem_data_liberada_no_mes(meta, ano, mes, reg.grupo_plano_trabalho)
            sem_planos['Participação Informada' if eh_pi(meta) else 'Anexo I.1'].append(
                {'meta': meta, 'regiao': reg, 'liberada': liberada,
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
        elif meta is not None and reg is not None and meta in cat.metas_sem_data(reg):
            if not cat.metas_sem_data_liberada_no_mes(meta, mes[0], mes[1], reg.grupo_plano_trabalho):
                erros.append('Esta meta só pode ser registrada no último mês do trimestre.')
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
                prazos = [p for p in cat.prazos_do_mes(mes[0], mes[1], reg.grupo_plano_trabalho)
                          if p.meta_padrao_monitoramento_id == meta.id]
                if len(prazos) == 1:
                    r.n_entrega = prazos[0].n_entrega
                    r.dt_prevista = prazos[0].data_prevista
                elif rotulos_meta:
                    # Meta sem data com entregas rotuladas (ex. meta 7 — processos decisórios não
                    # intercambiáveis): a ATI escolhe qual processo está relatando (Fase 1b).
                    r.n_entrega = int(dados['entrega_rotulo'])
                _aplicar_campos(r, dados)
                r.save()
                notas = regras.calcular_notas(r)
                for campo, valor in notas.items():
                    setattr(r, campo, valor)
                r.save()
                registro_entrega_historico.objects.create(
                    registro_entrega=r, tipo_evento='criado', usuario=request.user)
                _sincronizar_vinculos(r, inst, dados)
            if r.situacao_execucao == 'concluida':
                messages.success(request, 'Relatório iniciado. Agora anexe as evidências e confira a nota.')
            else:
                messages.success(request, 'Relatório iniciado.')
            faltando = _campos_faltando(r)
            if faltando:
                messages.warning(request, 'Ainda falta preencher: ' + ', '.join(faltando) + '.')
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

    # Metas 100% sem data (Fase 1b): liberadas em qualquer mês, exceto periodicidade especial
    # ('ultimo_mes_trimestre', ex. meta 16) — aí só no mês que fecha o trimestre.
    reg_do_grupo = regioes.filter(grupo_plano_trabalho=grupo).first()
    metas_sem_data = list(cat.metas_sem_data(reg_do_grupo)) if reg_do_grupo else []
    sem_data_por_mes = {}
    for m in meses:
        ano_m, mes_m = cat.parse_mes(m['valor'])
        sem_data_por_mes[m['valor']] = [
            meta.id for meta in metas_sem_data
            if cat.metas_sem_data_liberada_no_mes(meta, ano_m, mes_m, grupo)]
    # Conteúdo do painel "Informações da Entrega" pras metas sem data: rótulo por processo
    # decisório (meta 7), nota de redundância (12/17) e aviso de periodicidade (16).
    metas_extra_info = {}
    for meta in metas_sem_data:
        rotulos = [{'n': p.n_entrega, 'rotulo': p.rotulo} for p in
                   meta_prazo.objects.filter(meta_padrao_monitoramento=meta, rotulo__isnull=False)
                   .order_by('n_entrega')]
        if rotulos or meta.nota_redundancia or meta.periodicidade_sem_data != 'livre':
            metas_extra_info[meta.id] = {
                'rotulos': rotulos, 'nota_redundancia': meta.nota_redundancia or '',
                'periodicidade': meta.periodicidade_sem_data}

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
        'sem_data_por_mes': sem_data_por_mes,
        'metas_extra_info': metas_extra_info,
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

    # Trava real (Fase 1): registro enviado vira read-only pela ATI. Nenhuma reabertura por
    # complementação ainda (Fase 5) — essa condição entra quando a janela existir.
    pode_editar = inst is not None and registro.enviado_em is None

    erros = []
    if request.method == 'POST' and pode_editar:
        acao = request.POST.get('acao')
        if acao == 'evidencia':
            erros = _adicionar_evidencia(request, registro)
            if not erros:
                messages.success(request, 'Evidência anexada.')
                tipo = request.POST.get('tipo') or 'produto_principal'
                ancora = 'produto-principal' if tipo != 'criterio' else f"criterio-{request.POST.get('criterio')}"
                return redirect(f"{reverse('portal:relatorio_editar', args=[pk])}#{ancora}")
        elif acao == 'remover_evidencia':
            registro_entrega_evidencia.objects.filter(
                registro_entrega=registro, id=request.POST.get('evidencia_id')).delete()
            messages.success(request, 'Evidência removida.')
            return redirect('portal:relatorio_editar', pk=pk)
        elif acao == 'enviar':
            # Liga a trava que o campo já previa (`enviado_em`, commit do João 01ab6ee) mas que
            # nenhuma tela de fato acionava até 08/10/2026 — ver demandas.md, achado do módulo de
            # revisão. Bloqueia envio incompleto pela mesma régua do aviso de rascunho.
            faltando = _campos_faltando(registro)
            if faltando:
                messages.error(request, 'Não dá para enviar — ainda falta: ' + ', '.join(faltando) + '.')
                return redirect('portal:relatorio_editar', pk=pk)
            with transaction.atomic():
                registro.enviado_em = timezone.now()
                registro.preenchido_por = request.user
                registro.save()
                registro_entrega_historico.objects.create(
                    registro_entrega=registro, tipo_evento='enviado', usuario=request.user)
            messages.success(request, 'Relatório enviado — a edição fica travada até a CAMF revisar.')
            return redirect('portal:relatorio_editar', pk=pk)
        else:
            situacao_antiga = registro.situacao_execucao
            limpou = False
            with transaction.atomic():
                _aplicar_campos(registro, request.POST)
                registro.periodo_avaliatorio = (request.POST.get('periodo_avaliatorio')
                                                or registro.periodo_avaliatorio)[:30]
                registro.preenchido_por = request.user
                # Corrigir um "Concluída" marcado por engano (pedido do João, 07/10/2026): ao
                # sair de Concluída pra qualquer outra situação, apaga o que só fazia sentido
                # como Concluída — evidências, data de entrega, quantidade. O aviso/confirmação
                # já aconteceu no navegador (JS, antes do POST); aqui só executa. Não reverte:
                # se a ATI confirmou, assumimos que foi erro de preenchimento mesmo.
                if situacao_antiga == 'concluida' and registro.situacao_execucao != 'concluida':
                    registro_entrega_evidencia.objects.filter(registro_entrega=registro).delete()
                    registro.dt_entrega = None
                    registro.qtd_metas_aplicadas = None
                    limpou = True
                notas = regras.calcular_notas(registro)
                for campo, valor in notas.items():
                    setattr(registro, campo, valor)
                registro.save()
                _sincronizar_vinculos(registro, inst, request.POST)
            if limpou:
                messages.success(request, 'Relatório salvo — como a situação deixou de ser '
                                          '"Concluída", as evidências, a data de entrega e a '
                                          'quantidade foram apagadas.')
            else:
                messages.success(request, 'Relatório salvo. Nota recalculada.')
            faltando = _campos_faltando(registro)
            if faltando:
                messages.warning(request, 'Ainda falta preencher: ' + ', '.join(faltando) + '.')
            return redirect('portal:relatorio_editar', pk=pk)

    notas = regras.calcular_notas(registro)
    principal = cat_ativ.atividade_principal(registro.meta_padrao_monitoramento, registro.regiao)
    plano_meta = cat_ativ.plano_da_meta(registro.meta_padrao_monitoramento, registro.regiao)
    secundarias = _secundarias_do_plano(
        plano_meta, excluir_codigo=principal.codigo if principal else None) if plano_meta else []
    sel_codigos = set(registro_entrega_atividade.objects
                      .filter(registro_entrega=registro, principal=False)
                      .values_list('atividade__codigo', flat=True))

    # Entrega e Evidências (Fase 1): um slot por critério, com o texto de apoio desta meta
    # (meta_padrao_monitoramento_criterio.texto_apoio) e as evidências já anexadas àquele critério.
    evidencias = list(registro_entrega_evidencia.objects.filter(registro_entrega=registro))
    for e in evidencias:
        e.nome_arquivo = os.path.basename(e.arquivo.name)
    criterios_info = list(
        meta_padrao_monitoramento_criterio.objects
        .filter(meta_padrao_monitoramento=registro.meta_padrao_monitoramento)
        .select_related('criterio_qualidade').order_by('criterio_qualidade__nome'))
    for info in criterios_info:
        info.evidencias = [e for e in evidencias
                           if e.tipo == 'criterio' and e.criterio_qualidade_meta_id == info.criterio_qualidade_id]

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
    meta_atual = registro.meta_padrao_monitoramento
    entrega_info = {}
    if registro.n_entrega:
        rotulo = meta_prazo.objects.filter(
            meta_padrao_monitoramento=meta_atual, n_entrega=registro.n_entrega,
            rotulo__isnull=False).values_list('rotulo', flat=True).first()
        if rotulo:
            entrega_info['rotulo'] = rotulo
    if meta_atual.nota_redundancia:
        entrega_info['nota_redundancia'] = meta_atual.nota_redundancia
    if meta_atual.periodicidade_sem_data == 'ultimo_mes_trimestre':
        entrega_info['periodicidade'] = 'ultimo_mes_trimestre'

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
        'secundarias_selecionadas': [a for a in secundarias if a.codigo in sel_codigos],
        'sel_codigos': sel_codigos,
        'sel_espacos': set(registro_entrega_espaco.objects
                           .filter(registro_entrega=registro).values_list('espaco_participativo_id', flat=True)),
        'situacao_execucao_choices': _choices('situacao_execucao'),
        'situacao_prazo_choices': _choices('situacao_prazo'),
        'mapa_visibilidade': regras.mapa_visibilidade(),
        'metas_quantitativas': list(meta_padrao_monitoramento.objects
                                    .filter(indica_quantitativa=True).values_list('id', flat=True)),
        'criterios_info': criterios_info,
        'evidencias': evidencias,
        'evidencias_produto_principal': [e for e in evidencias if e.tipo == 'produto_principal'],
        'evidencias_outras': [e for e in evidencias if e.tipo in ('relatorio', 'outro')],
        'notas': notas,
        'pode_editar': pode_editar,
        'faixas_quantidade': faixas_quantidade,
        'dt_prevista_iso': registro.dt_prevista.isoformat() if registro.dt_prevista else None,
        'trimestre_fim_prazo': trimestre_fim_prazo,
        'entrega_info': entrega_info,
        'indica_quantitativa': registro.meta_padrao_monitoramento.indica_quantitativa,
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
    precisar que quem chama já tenha os critérios/evidências em mãos."""
    visiveis = regras.campos_visiveis(registro.situacao_execucao, registro.situacao_prazo)
    faltando = []
    for bloco, rotulo in _ROTULO_TEXTO.items():
        if bloco in visiveis and not getattr(registro, bloco):
            faltando.append(rotulo)
    if 'acomp_camf' in visiveis and registro.necessita_acomp_camf and not registro.acomp_camf_descricao:
        faltando.append('Descrição do acompanhamento CAMF')
    if 'data_entrega' in visiveis and not registro.dt_entrega:
        faltando.append('Data de entrega')
    if ('quantidade' in visiveis and registro.meta_padrao_monitoramento.indica_quantitativa
            and registro.qtd_metas_aplicadas is None):
        faltando.append('Quantidade aplicada')
    if 'documentacao' in visiveis:
        tem_produto_principal = registro_entrega_evidencia.objects.filter(
            registro_entrega=registro, tipo='produto_principal').exists()
        if not tem_produto_principal:
            faltando.append('Produto principal (anexo)')
    if 'criterios_qualidade' in visiveis:
        exigidos = (meta_padrao_monitoramento_criterio.objects
                    .filter(meta_padrao_monitoramento=registro.meta_padrao_monitoramento)
                    .select_related('criterio_qualidade'))
        atendidos = set(registro_entrega_evidencia.objects.filter(
            registro_entrega=registro, tipo='criterio', criterio_qualidade_meta__isnull=False
        ).values_list('criterio_qualidade_meta_id', flat=True))
        for info in exigidos:
            if info.criterio_qualidade_id not in atendidos:
                faltando.append(f'Critério de qualidade: {info.criterio_qualidade.nome}')
    return faltando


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
    finais = []  # [(nome, arquivo_pronto_pra_salvar)]
    for arquivo in arquivos:
        if (arquivo.name or '').lower().endswith('.zip'):
            extraidos, erros_zip = seguranca.extrair_arquivos_zip(arquivo.read(), TAMANHO_MAX_EVIDENCIA)
            if erros_zip:
                erros.extend(f'{arquivo.name}: {e}' for e in erros_zip)
                continue
            for nome, conteudo in extraidos:
                finais.append((nome, ContentFile(conteudo, name=nome)))
        else:
            finais.append((arquivo.name, arquivo))

    if erros:
        return erros

    # Teto por submissão, igual para arquivo solto e vindo de zip (08/10/2026): sem isto, a
    # seleção múltipla direta não tinha limite de quantidade/total — só o de 40 MB por arquivo —
    # e dava pra selecionar centenas de arquivos de uma vez sem trava nenhuma. Mesmos números do
    # zip (`seguranca.LIMITE_ARQUIVOS_ZIP`/`LIMITE_TOTAL_DESCOMPACTADO_ZIP`), pra o teto de espaço
    # em disco por envio ser previsível não importa o caminho (direto ou zip).
    if len(finais) > seguranca.LIMITE_ARQUIVOS_ZIP:
        return [f'{len(finais)} arquivos nesta seleção — o limite é {seguranca.LIMITE_ARQUIVOS_ZIP} por envio.']
    total = sum(p.size for _, p in finais)
    if total > seguranca.LIMITE_TOTAL_DESCOMPACTADO_ZIP:
        return ['O total desta seleção passa de 200 MB — envie em lotes menores.']

    for nome, pronto in finais:
        try:
            validar_arquivo_evidencia(pronto)
        except ValidationError as e:
            erros.extend(f'{nome}: {m}' for m in e.messages)
    if erros:
        return erros

    descricao = (request.POST.get('descricao') or '').strip()[:200] or None
    with transaction.atomic():
        for nome, pronto in finais:
            registro_entrega_evidencia.objects.create(
                registro_entrega=registro, tipo=tipo, criterio_qualidade_meta=criterio,
                arquivo=pronto, descricao=descricao)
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
    })
    return d
