# -*- coding: utf-8 -*-
"""Módulo de Revisão (CAMF) do relatório mensal — Fase 1 (08/10/2026), redesenhado na Fase 5
(15/10/2026, ver demandas.md e o plano).

A CAMF lista os relatórios mensais ENVIADOS pelas ATIs, separados por situação (item A: só meta
Concluída entra como "Pendente de veredito"; "Em andamento"/"Não iniciada" com
`necessita_acomp_camf` cai na aba "Alertas de acompanhamento", que é resposta/apoio, não revisão
de nota). A revisão de uma meta Concluída vira duas páginas que se linkam (item B):
"Avaliação da Meta" (ação — nota, evidência, veredito) e "Registro da ATI" (só leitura da
narrativa completa).

Importante (item C): salvar um veredito na Avaliação da Meta NUNCA devolve a meta pra ATI direto
— só grava `status`/`comentario` como sugestão/rascunho. A devolução de fato (zerar `enviado_em` +
gravar `complementacao_prazo`, a janela de complementação) é ação exclusiva do Consolidado
Trimestral (`revisao_consolidado_view`), em lote e consciente, com o limite legal do Termo
Aditivo (15 dias úteis após o fim do trimestre).
"""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from ati_camf.models import instituicao, instituicao_regiao, regiao
from camf import catalogo_datas as cat
from camf.models import (registro_entrega, registro_entrega_espaco, registro_entrega_evidencia,
                         registro_entrega_historico)

from .preenchimento import _exigir_staff


def _instituicao_do_registro(reg):
    """A ATI dona do relatório, pela região vigente (mesma regra de `portal/arquivos.py`)."""
    vinc = (instituicao_regiao.objects
            .filter(regiao_id=reg.regiao_id, dt_fim__isnull=True)
            .select_related('instituicao').first())
    return vinc.instituicao if vinc else None


def _registros_enviados():
    return (registro_entrega.objects.filter(enviado_em__isnull=False)
            .select_related('meta_padrao_monitoramento', 'regiao')
            .order_by('-enviado_em'))


def _filtrar_por_ati(qs, ati_sel):
    """Instituição não é FK direta do registro (sai da região) — filtra em Python, lista é pequena
    (um relatório mensal por meta/região/mês, não por lançamento financeiro)."""
    linhas = []
    for reg in qs:
        inst = _instituicao_do_registro(reg)
        if ati_sel and (inst is None or inst.nome.lower() != ati_sel.lower()):
            continue
        linhas.append({'reg': reg, 'inst': inst})
    return linhas


def _periodos_do_trimestre(dt_referencia, grupo):
    """Lista de 'AAAA-MM' cobrindo o trimestre (do grupo) que contém `dt_referencia`."""
    label = cat._rotulo_do_periodo(dt_referencia, grupo)
    inicio, fim = cat.intervalo_do_periodo(label, grupo)
    periodos, ano, mes = [], inicio.year, inicio.month
    while (ano, mes) <= (fim.year, fim.month):
        periodos.append(cat.mes_valor(ano, mes))
        mes += 1
        if mes > 12:
            mes, ano = 1, ano + 1
    return periodos, label


def _espacos_trimestre(reg):
    """Soma os espaços participativos vinculados à MESMA meta+região dentro do trimestre em que a
    conclusão caiu (Fase 5, item B, 15/10/2026) — não a cadeia inteira desde o início "Em
    andamento" (frágil se houver lacuna no meio). Apoia a conferência da quantidade declarada e o
    critério de qualidade "Dados de Participação". Nem toda meta tem espaço vinculado — opcional,
    não é erro quando vem vazio (achado do João, 15/10/2026 — ex. metas de material impresso)."""
    from datetime import date
    if reg.dt_entrega:
        ref = reg.dt_entrega
    elif reg.periodo_avaliatorio:
        ano, mes = cat.parse_mes(reg.periodo_avaliatorio)
        ref = date(ano, mes, 1)
    else:
        return [], 0, None
    grupo = reg.regiao.grupo_plano_trabalho
    periodos, label = _periodos_do_trimestre(ref, grupo)
    registros_trimestre = registro_entrega.objects.filter(
        meta_padrao_monitoramento=reg.meta_padrao_monitoramento, regiao=reg.regiao,
        periodo_avaliatorio__in=periodos)
    vinculos = (registro_entrega_espaco.objects
               .filter(registro_entrega__in=registros_trimestre)
               .select_related('espaco_participativo').order_by('espaco_participativo__dt_inicio'))
    espacos = [v.espaco_participativo for v in vinculos]
    total = sum((e.num_participantes or 0) for e in espacos)
    return espacos, total, label


def _espacos_do_mes(reg):
    """Espaços vinculados a ESTE registro específico (não a cadeia do trimestre) — usado pela
    ficha de meta reutilizável (item F2/B): "Registro da ATI" e "Relatório do Mês"."""
    vinculos = (registro_entrega_espaco.objects.filter(registro_entrega=reg)
               .select_related('espaco_participativo').order_by('espaco_participativo__dt_inicio'))
    return [v.espaco_participativo for v in vinculos]


ABAS_REVISAO = ('geral', 'pendentes', 'alertas')


def _relatorios_mensais(ati_sel='', periodo_sel=''):
    """Fase 5, item F2 (16/10/2026) — aba "Relatório Mensal" (1ª aba): uma linha por ATI × mês,
    não por meta. Só relatórios com pelo menos uma meta já enviada aparecem (mesmo escopo de
    `enviado_em` do resto da Revisão)."""
    qs = _registros_enviados()
    if periodo_sel:
        qs = qs.filter(periodo_avaliatorio=periodo_sel)
    grupos = {}
    for reg in qs:
        inst = _instituicao_do_registro(reg)
        if inst is None or (ati_sel and inst.nome.lower() != ati_sel.lower()):
            continue
        chave = (inst.id, reg.periodo_avaliatorio)
        grupos.setdefault(chave, {'inst': inst, 'periodo': reg.periodo_avaliatorio, 'qtd': 0})
        grupos[chave]['qtd'] += 1
    return sorted(grupos.values(), key=lambda g: (g['periodo'], g['inst'].nome), reverse=True)


@login_required(login_url='portal:login')
def revisao_lista_view(request):
    """Fila separada por situação (Fase 5, item A, 15/10/2026): só meta Concluída (há evidência)
    entra como "Pendente" de verdade — "Em andamento"/"Não iniciada" não tem nota pra validar; o
    que importa ali é `necessita_acomp_camf`, que vira um alerta separado (pedido de apoio, não
    revisão). 1ª aba "Relatório Mensal" (item F2, renomeada/reordenada 16/10/2026, era "Geral do
    mês" em 3º lugar) — uma linha por ATI × mês, abre a subpágina "Relatório do Mês"."""
    _exigir_staff(request)
    aba = request.GET.get('aba', 'geral')
    if aba not in ABAS_REVISAO:
        aba = 'geral'

    ati_sel = request.GET.get('ati', '')
    periodo_sel = request.GET.get('periodo', '')

    qs_pendentes = _registros_enviados().filter(situacao_execucao='concluida')
    qs_alertas = (_registros_enviados()
                  .filter(necessita_acomp_camf=True)
                  .exclude(situacao_execucao='concluida'))
    if periodo_sel:
        qs_pendentes = qs_pendentes.filter(periodo_avaliatorio=periodo_sel)
        qs_alertas = qs_alertas.filter(periodo_avaliatorio=periodo_sel)

    status_sel = request.GET.get('status', '')
    if status_sel and aba == 'pendentes':
        qs_pendentes = qs_pendentes.filter(status=status_sel)

    linhas_pendentes = _filtrar_por_ati(qs_pendentes, ati_sel)
    linhas_alertas = _filtrar_por_ati(qs_alertas, ati_sel)
    relatorios_mensais = _relatorios_mensais(ati_sel, periodo_sel)

    atis = instituicao.objects.filter(instituicao_regiao__dt_fim__isnull=True).distinct().order_by('nome')
    periodos = (_registros_enviados().values_list('periodo_avaliatorio', flat=True)
                .distinct().order_by('-periodo_avaliatorio'))

    pendentes_count = sum(1 for l in linhas_pendentes if l['reg'].status == 'pendente')
    # Alerta respondido não soma mais na contagem "aberta" da aba (item A) — mas continua
    # listado, com a pílula "Respondido em dd/mm".
    alertas_abertos_count = sum(1 for l in linhas_alertas if l['reg'].resposta_acomp_camf is None)
    return render(request, 'portal/revisao_lista.html', {
        'pagina_ativa': 'revisao',
        'aba': aba,
        'linhas_pendentes': linhas_pendentes, 'linhas_alertas': linhas_alertas,
        'relatorios_mensais': relatorios_mensais,
        'total_pendentes': len(linhas_pendentes), 'total_alertas': len(linhas_alertas),
        'total_relatorios': len(relatorios_mensais),
        'pendentes': pendentes_count, 'alertas_abertos': alertas_abertos_count,
        'atis': atis, 'periodos': periodos,
        'status_choices': registro_entrega._meta.get_field('status').choices,
        'status_sel': status_sel, 'ati_sel': ati_sel, 'periodo_sel': periodo_sel,
    })


@login_required(login_url='portal:login')
def revisao_responder_acomp_view(request, pk):
    """Fase 5, item A (achado 15/10/2026): sem isso, o alerta de acompanhamento nunca "resolve" e
    a ATI nunca vê retorno. Cada mês é um registro novo — não existe "reabrir", só responder ou
    não. A resposta fica visível à ATI no painel "Contexto da Entrega" daquele mês/meta."""
    _exigir_staff(request)
    reg = get_object_or_404(registro_entrega, pk=pk, necessita_acomp_camf=True)
    if request.method != 'POST':
        return redirect('portal:revisao')
    resposta = (request.POST.get('resposta_acomp_camf') or '').strip()
    if not resposta:
        messages.error(request, 'Escreva uma resposta antes de salvar.')
        return redirect(f"{reverse('portal:revisao')}?aba=alertas")
    with transaction.atomic():
        reg.resposta_acomp_camf = resposta
        reg.dt_resposta_acomp_camf = timezone.now()
        reg.resposta_acomp_por = request.user
        reg.save()
        registro_entrega_historico.objects.create(
            registro_entrega=reg, tipo_evento='resposta_acomp', usuario=request.user,
            comentario=resposta)
    messages.success(request, 'Resposta enviada — a ATI vai ver no painel "Contexto da Entrega".')
    return redirect(f"{reverse('portal:revisao')}?aba=alertas")


# Vereditos que fazem sentido como ação humana de revisão — 'pendente' é o estado inicial (não se
# escolhe), 'cancelado'/'excluido_fonte' são ciclo de vida do dado, não veredito (Fase 0, demandas.md).
STATUS_REVISAO_ESCOLHIVEIS = ['validado', 'incompleto', 'rejeitado']


@login_required(login_url='portal:login')
def revisao_detalhe_view(request, pk):
    _exigir_staff(request)
    reg = get_object_or_404(registro_entrega.objects.select_related('meta_padrao_monitoramento', 'regiao'),
                             pk=pk, enviado_em__isnull=False)
    if reg.situacao_execucao != 'concluida':
        # Fase 5, item A: só meta Concluída (há evidência) entra como "Pendente" pra revisão de
        # nota de verdade — "Em andamento"/"Não iniciada" não tem o que validar aqui.
        messages.info(request, 'Esta meta ainda não está Concluída — não há nota pra revisar. '
                               'Se precisar responder ao acompanhamento, use a aba "Alertas".')
        return redirect(f"{reverse('portal:revisao')}?aba=alertas")

    if request.method == 'POST':
        # Fase 5, item C (redesenho 15/10/2026, confirmado pelo João): a Avaliação da Meta NUNCA
        # mais devolve a meta pra ATI diretamente — só salva o veredito sugerido/ajustado (rascunho
        # ou definitivo) junto do registro. `enviado_em` não é mais tocado aqui; a devolução de
        # fato (zerar enviado_em + gravar complementacao_prazo) é ação exclusiva do Consolidado
        # Trimestral (revisao_consolidado_view), em lote e consciente — nunca efeito colateral de
        # salvar uma meta isolada.
        novo_status = request.POST.get('status')
        if novo_status not in STATUS_REVISAO_ESCOLHIVEIS:
            messages.error(request, 'Escolha um status de revisão válido.')
            return redirect('portal:revisao_detalhe', pk=pk)
        # Edição otimista (item F, 16/10/2026): rascunho colaborativo — qualquer analista CAMF
        # pode continuar o rascunho de qualquer outro, mas sem edição simultânea ao vivo (sem
        # WebSockets). Usa `dt_atualizacao` (já existe, auto_now) como token de versão — sem
        # schema novo. Se alguém salvou desde que esta página foi carregada, avisa e NÃO
        # sobrescreve silenciosamente.
        token_esperado = request.POST.get('dt_atualizacao_esperada', '')
        if token_esperado and token_esperado != reg.dt_atualizacao.isoformat():
            messages.warning(request, 'Outro analista salvou esta revisão enquanto você editava — '
                                       'confira o que mudou (linha do tempo abaixo) antes de salvar de novo.')
            return redirect('portal:revisao_detalhe', pk=pk)
        status_anterior = reg.status
        comentario = (request.POST.get('comentario') or '').strip() or None
        with transaction.atomic():
            reg.status = novo_status
            reg.comentario = comentario
            reg.save()
            registro_entrega_historico.objects.create(
                registro_entrega=reg, tipo_evento='revisao_rascunho', usuario=request.user,
                status_anterior=status_anterior, status_novo=novo_status, comentario=comentario)
        messages.success(request, 'Rascunho da revisão salvo. A devolução pra ATI (se for o caso) '
                                   'acontece só no Consolidado Trimestral.')
        return redirect('portal:revisao_detalhe', pk=pk)

    from camf.models import meta_padrao_monitoramento_criterio
    from camf import monitoramento_regras as regras
    import os

    inst = _instituicao_do_registro(reg)
    notas = regras.calcular_notas(reg)
    evidencias = list(registro_entrega_evidencia.objects.filter(registro_entrega=reg))
    for e in evidencias:
        e.nome_arquivo = os.path.basename(e.arquivo.name)
    criterios_info = list(
        meta_padrao_monitoramento_criterio.objects
        .filter(meta_padrao_monitoramento=reg.meta_padrao_monitoramento)
        .select_related('criterio_qualidade').order_by('criterio_qualidade__nome'))
    for info in criterios_info:
        info.evidencias = [e for e in evidencias
                           if e.tipo == 'criterio' and e.criterio_qualidade_meta_id == info.criterio_qualidade_id]

    historico = (registro_entrega_historico.objects.filter(registro_entrega=reg)
                .select_related('usuario').order_by('dt_evento'))
    espacos_trimestre, espacos_total, espacos_trimestre_label = _espacos_trimestre(reg)

    return render(request, 'portal/revisao_detalhe.html', {
        'pagina_ativa': 'revisao',
        'registro': reg, 'instituicao': inst, 'notas': notas,
        'criterios_info': criterios_info,
        'evidencias_produto_principal': [e for e in evidencias if e.tipo == 'produto_principal'],
        'evidencias_outras': [e for e in evidencias if e.tipo in ('relatorio', 'outro')],
        'status_choices': [(v, l) for v, l in registro_entrega._meta.get_field('status').choices
                           if v in STATUS_REVISAO_ESCOLHIVEIS],
        'historico': historico,
        'espacos_trimestre': espacos_trimestre, 'espacos_total': espacos_total,
        'espacos_trimestre_label': espacos_trimestre_label,
        'dt_atualizacao_token': reg.dt_atualizacao.isoformat(),
    })


@login_required(login_url='portal:login')
def revisao_individual_view(request, pk):
    """Página "Registro da ATI" (Fase 5, item B, 15/10/2026): só leitura do que a ATI preencheu —
    narrativa completa, espaços participativos SÓ do mês (a soma do trimestre é exclusiva da
    página "Avaliação da Meta") e histórico (alerta de revisão pendente + link pro mês anterior
    da mesma meta). Nunca mostra nota/evidência — isso é só na Avaliação da Meta."""
    _exigir_staff(request)
    reg = get_object_or_404(registro_entrega.objects.select_related('meta_padrao_monitoramento', 'regiao'),
                             pk=pk, enviado_em__isnull=False)
    inst = _instituicao_do_registro(reg)
    reg.espacos_mes = _espacos_do_mes(reg)   # consumido pela ficha reutilizável (_revisao_ficha_meta.html)

    registro_anterior = (registro_entrega.objects
                         .filter(meta_padrao_monitoramento=reg.meta_padrao_monitoramento,
                                 regiao=reg.regiao, enviado_em__isnull=False)
                         .exclude(pk=reg.pk).filter(periodo_avaliatorio__lt=reg.periodo_avaliatorio)
                         .order_by('-periodo_avaliatorio').first())

    return render(request, 'portal/revisao_individual.html', {
        'pagina_ativa': 'revisao',
        'registro': reg, 'instituicao': inst,
        'registro_anterior': registro_anterior,
    })


@login_required(login_url='portal:login')
def revisao_relatorio_mes_view(request, instituicao_id, periodo):
    """Página "Relatório do Mês" (Fase 5, item F2, 16/10/2026) — ATI × mês: Quadro Resumo de
    todas as metas já enviadas naquele mês (qualquer situação) seguido de TODAS as fichas por
    extenso, inline, reaproveitando a MESMA ficha da página "Registro da ATI"
    (_revisao_ficha_meta.html) — monta uma vez, usa nos dois lugares (e no PDF/3b, quando existir).
    """
    _exigir_staff(request)
    inst = get_object_or_404(instituicao, pk=instituicao_id)
    regioes_ids = (instituicao_regiao.objects
                  .filter(instituicao=inst, dt_fim__isnull=True).values_list('regiao_id', flat=True))
    registros = list(registro_entrega.objects
                     .filter(regiao_id__in=regioes_ids, periodo_avaliatorio=periodo, enviado_em__isnull=False)
                     .select_related('meta_padrao_monitoramento', 'regiao')
                     .order_by('meta_padrao_monitoramento__codigo'))
    if not registros:
        raise Http404
    for reg in registros:
        reg.espacos_mes = _espacos_do_mes(reg)
        reg.n_evidencias = registro_entrega_evidencia.objects.filter(registro_entrega=reg).count()

    return render(request, 'portal/revisao_relatorio_mes.html', {
        'pagina_ativa': 'revisao',
        'instituicao': inst, 'periodo': periodo, 'registros': registros,
    })


# =============================================================================================
# Consolidado Trimestral (Fase 5, item G — 15/10/2026). Começa pela peça que desbloqueia o item C
# (a Avaliação da Meta parar de devolver direto pra ATI): a devolução em lote com prazo de
# complementação. A pedido do João: construir o Consolidado primeiro, trocar o Detalhe depois —
# enquanto isso, as duas vias coexistem (Detalhe ainda zera `enviado_em` direto ao marcar
# Incompleto/Rejeitado; o Consolidado por ora só ACRESCENTA o prazo de complementação por cima,
# sem remover o comportamento atual).
#
# AINDA NÃO NESTA ETAPA (fica pra próxima): linha sintética "Metas Não Entregues" (precisa cruzar
# com o catálogo de prazos do panorama, igual `portal/relatorio.py` já faz — integração própria,
# maior que cabe aqui); Pesquisa de Satisfação (tabela nova); datas manuais do Termo Aditivo
# (Itens 3.4/3.5); "Fechar avaliação oficial" (liga no `avaliacao_desempenho_ati`).

PRAZO_COMPLEMENTACAO_MIN_DIAS = 1
PRAZO_COMPLEMENTACAO_MAX_DIAS = 30
PRAZO_LEGAL_DIAS_UTEIS_POS_TRIMESTRE = 15  # Termo Aditivo, Item 3.4 — limite que a janela de
                                           # complementação nunca pode passar.


def _eh_pi(meta):
    return meta.codigo.upper().startswith('PI')


def _trimestres_disponiveis(grupo):
    """Rótulos de trimestre ('3º Trimestre de 2026') cobertos pelo catálogo de datas do grupo —
    do mais recente ao mais antigo, sem repetir."""
    from datetime import date
    vistos = []
    for m in cat.meses_disponiveis(grupo):
        ano, mes = cat.parse_mes(m['valor'])
        label = cat._rotulo_do_periodo(date(ano, mes, 1), grupo)
        if label not in vistos:
            vistos.append(label)
    return vistos


def _periodos_do_label(label, grupo):
    inicio, fim = cat.intervalo_do_periodo(label, grupo)
    periodos, ano, mes = [], inicio.year, inicio.month
    while (ano, mes) <= (fim.year, fim.month):
        periodos.append(cat.mes_valor(ano, mes))
        mes += 1
        if mes > 12:
            mes, ano = 1, ano + 1
    return periodos


def _metas_aguardando_devolucao(regiao_obj, periodos):
    """Vereditos já salvos (Incompleto/Rejeitado) que ainda não foram devolvidos pra ATI com
    prazo — `complementacao_prazo` é o sinal de "já devolvida pelo Consolidado", independente de
    `enviado_em` (que o Detalhe pode já ter zerado, nesta etapa de transição)."""
    return list(registro_entrega.objects
               .filter(regiao=regiao_obj, situacao_execucao='concluida',
                       periodo_avaliatorio__in=periodos, status__in=['incompleto', 'rejeitado'],
                       complementacao_prazo__isnull=True)
               .select_related('meta_padrao_monitoramento').order_by('meta_padrao_monitoramento__codigo'))


def _notas_do_trimestre(regiao_obj, periodos):
    """Nota Item × Peso → Resultado por Plano de Trabalho — só o que JÁ tem registro Concluído
    neste trimestre (a linha sintética "Metas Não Entregues" fica pra próxima etapa, ver nota do
    módulo)."""
    registros = (registro_entrega.objects
                .filter(regiao=regiao_obj, situacao_execucao='concluida', periodo_avaliatorio__in=periodos)
                .select_related('meta_padrao_monitoramento').order_by('meta_padrao_monitoramento__codigo'))
    blocos = {'anexo_i1': [], 'participacao_informada': []}
    for reg in registros:
        blocos['participacao_informada' if _eh_pi(reg.meta_padrao_monitoramento) else 'anexo_i1'].append(reg)
    resultados = {}
    for chave, linhas in blocos.items():
        soma_peso = sum(l.meta_padrao_monitoramento.peso for l in linhas if l.nota_item is not None)
        soma_ponderada = sum(l.nota_item * l.meta_padrao_monitoramento.peso
                             for l in linhas if l.nota_item is not None)
        resultados[chave] = soma_ponderada / soma_peso if soma_peso else None
    return blocos, resultados


@login_required(login_url='portal:login')
def revisao_consolidado_view(request):
    _exigir_staff(request)
    regioes = regiao.objects.filter(instituicao_regiao__dt_fim__isnull=True).distinct().order_by('codigo')
    regiao_sel_id = request.GET.get('regiao') or (regioes.first().id if regioes else None)
    reg_obj = regioes.filter(id=regiao_sel_id).first()
    grupo = reg_obj.grupo_plano_trabalho if reg_obj else 'padrao'
    trimestres = _trimestres_disponiveis(grupo)
    periodo_sel = request.GET.get('periodo') or (trimestres[0] if trimestres else None)

    if request.method == 'POST':
        if reg_obj is None or periodo_sel is None:
            messages.error(request, 'Escolha região e trimestre antes de devolver.')
            return redirect('portal:revisao_consolidado')
        periodos = _periodos_do_label(periodo_sel, grupo)
        candidatas = {r.pk: r for r in _metas_aguardando_devolucao(reg_obj, periodos)}
        pks_selecionadas = [int(pk) for pk in request.POST.getlist('devolver')]
        if not pks_selecionadas:
            messages.error(request, 'Selecione ao menos uma meta para devolver.')
        else:
            from datetime import timedelta
            hoje = timezone.now().date()
            qtd = 0
            # Limite legal (Termo Aditivo, Item 3.4): 15 dias úteis após o fim do TRIMESTRE
            # REVISADO (não do trimestre de hoje) — é o prazo que a própria ATI já tem.
            fim_trimestre_revisado = cat.intervalo_do_periodo(periodo_sel, grupo)[1]
            limite_legal = cat.somar_dias_uteis(fim_trimestre_revisado, PRAZO_LEGAL_DIAS_UTEIS_POS_TRIMESTRE)
            with transaction.atomic():
                for pk in pks_selecionadas:
                    reg = candidatas.get(pk)
                    if reg is None:
                        continue
                    try:
                        n_dias = int(request.POST.get(f'prazo_{pk}') or 0)
                    except ValueError:
                        n_dias = 0
                    n_dias = max(PRAZO_COMPLEMENTACAO_MIN_DIAS,
                                min(PRAZO_COMPLEMENTACAO_MAX_DIAS, n_dias or PRAZO_COMPLEMENTACAO_MIN_DIAS))
                    prazo = min(hoje + timedelta(days=n_dias), limite_legal)
                    reg.complementacao_prazo = prazo
                    reg.enviado_em = None
                    reg.save()
                    registro_entrega_historico.objects.create(
                        registro_entrega=reg, tipo_evento='revisado', usuario=request.user,
                        status_anterior=reg.status, status_novo=reg.status,
                        comentario=f'Devolvida pelo Consolidado — prazo de complementação até {prazo:%d/%m/%Y}.')
                    qtd += 1
            if qtd:
                messages.success(request, f'{qtd} meta(s) devolvida(s) com prazo de complementação.')
        return redirect(f"{reverse('portal:revisao_consolidado')}?regiao={regiao_sel_id}&periodo={periodo_sel}")

    periodos = _periodos_do_label(periodo_sel, grupo) if periodo_sel else []
    aguardando = _metas_aguardando_devolucao(reg_obj, periodos) if reg_obj else []
    blocos, resultados = _notas_do_trimestre(reg_obj, periodos) if reg_obj else ({}, {})
    blocos_view = [
        {'rotulo': 'Anexo I.1', 'linhas': blocos.get('anexo_i1', []), 'resultado': resultados.get('anexo_i1')},
        {'rotulo': 'Participação Informada', 'linhas': blocos.get('participacao_informada', []),
         'resultado': resultados.get('participacao_informada')},
    ]

    return render(request, 'portal/revisao_consolidado.html', {
        'pagina_ativa': 'revisao',
        'regioes': regioes, 'regiao_sel': reg_obj, 'trimestres': trimestres, 'periodo_sel': periodo_sel,
        'aguardando': aguardando, 'blocos_view': blocos_view,
        'prazo_min': PRAZO_COMPLEMENTACAO_MIN_DIAS, 'prazo_max': PRAZO_COMPLEMENTACAO_MAX_DIAS,
    })
