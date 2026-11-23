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
gravar `complementacao_prazo`, a janela de complementação) é ação em lote e consciente, com o
limite legal do Termo Aditivo (15 dias úteis após o fim do trimestre) — **movida em 17/10/2026**
da aba "Pendentes de veredito" (antigo Consolidado Trimestral) pra dentro da própria lista da aba
"Revisão" (`revisao_lista_view`/`revisao_devolver_view`, abaixo): o Consolidado Trimestral virou
só leitura/agregação (nota do trimestre, "Metas Não Entregues", Pesquisa de Satisfação, prazos do
Termo Aditivo) — nenhuma ação de devolver/desconsiderar acontece mais lá.
"""
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from ati_camf.models import instituicao, instituicao_regiao, regiao
from camf import catalogo_datas as cat
from camf.models import (meta_nao_entregue_desconsiderada, meta_prazo, nota_pesquisa_satisfacao,
                         registro_entrega, registro_entrega_comentario_item,
                         registro_entrega_criterio_revisao, registro_entrega_edicao,
                         registro_entrega_espaco, registro_entrega_evidencia, registro_entrega_historico)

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


def _filtrar_por_ati(qs, ati_sel, trimestre_sel=''):
    """Instituição não é FK direta do registro (sai da região) — filtra em Python, lista é pequena
    (um relatório mensal por meta/região/mês, não por lançamento financeiro). `trimestre_sel`
    (achado do João comparando com o mockup "Monitoramento Metas", 24/10/2026 — só Plano de
    Trabalho tinha entrado em 23/10, Região e Período ficaram de fora) também é filtrado aqui
    porque depende do grupo (calendário) da região do próprio registro, não dá pra fazer no banco
    sem um `case/when` — a lista já é pequena, mesmo raciocínio do filtro de ATI."""
    linhas = []
    for reg in qs:
        if trimestre_sel and _trimestre_do_registro(reg) != trimestre_sel:
            continue
        inst = _instituicao_do_registro(reg)
        if ati_sel and (inst is None or inst.nome.lower() != ati_sel.lower()):
            continue
        linhas.append({'reg': reg, 'inst': inst})
    return linhas


def _trimestre_do_registro(reg):
    """Rótulo do trimestre ("3º Trimestre de 2026") a que o mês do registro pertence, no
    calendário (grupo) da PRÓPRIA região — o mesmo "AAAA-MM" pode cair em trimestres diferentes
    dependendo do grupo (padrão × r1r2, ver `camf/catalogo_datas.py`)."""
    ano, mes = cat.parse_mes(reg.periodo_avaliatorio)
    return cat._rotulo_do_periodo(date(ano, mes, 1), reg.regiao.grupo_plano_trabalho)


def _trimestres_disponiveis_revisao():
    """Rótulos de trimestre presentes nos registros enviados, mais recente primeiro — pro filtro
    de Período em Monitoramento Metas. Cada registro usa o calendário da própria região, então
    não dá pra reaproveitar `_trimestres_disponiveis` (que assume um grupo só, como no
    Consolidado) sem misturar regiões de grupos diferentes."""
    vistos = {}
    for reg in _registros_enviados().select_related('regiao'):
        label = _trimestre_do_registro(reg)
        if label not in vistos:
            m = cat._RE_TRIMESTRE.search(label)
            vistos[label] = (int(m.group(2)), int(m.group(1)))
    return sorted(vistos, key=vistos.get, reverse=True)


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


def _filtrar_por_plano(qs, plano_sel):
    """23/10/2026, achado do João comparando com o mockup "Monitoramento Metas": faltava o filtro
    de Plano de Trabalho (Anexo I.1 × Participação Informada), previsto desde 17/10. Não é FK — a
    classificação é pelo prefixo "PI" do código da meta (mesma convenção de `_eh_pi`)."""
    if plano_sel == 'pi':
        return qs.filter(meta_padrao_monitoramento__codigo__istartswith='PI')
    if plano_sel == 'anexo_i1':
        return qs.exclude(meta_padrao_monitoramento__codigo__istartswith='PI')
    return qs


def _relatorios_mensais(ati_sel='', periodo_sel='', plano_sel='', regiao_sel='', trimestre_sel=''):
    """Fase 5, item F2 (16/10/2026) — aba "Relatório Mensal" (1ª aba): uma linha por ATI × mês,
    não por meta. Só relatórios com pelo menos uma meta já enviada aparecem (mesmo escopo de
    `enviado_em` do resto da Revisão)."""
    qs = _filtrar_por_plano(_registros_enviados(), plano_sel)
    if periodo_sel:
        qs = qs.filter(periodo_avaliatorio=periodo_sel)
    if regiao_sel:
        qs = qs.filter(regiao_id=regiao_sel)
    grupos = {}
    for reg in qs:
        if trimestre_sel and _trimestre_do_registro(reg) != trimestre_sel:
            continue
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
    # Região e Período (trimestre) — pedido do João, 24/10/2026: estavam no mockup "Monitoramento
    # Metas" mas só existem de fato no Consolidado Trimestral hoje; aqui entram como filtros a
    # MAIS (Período é por trimestre, não substitui o filtro de Mês abaixo, que continua por mês
    # específico dentro do trimestre).
    regiao_sel = request.GET.get('regiao', '')
    trimestre_sel = request.GET.get('trimestre', '')
    periodo_sel = request.GET.get('periodo', '')
    plano_sel = request.GET.get('plano', '')
    if plano_sel not in ('anexo_i1', 'pi'):
        plano_sel = ''

    qs_pendentes = _filtrar_por_plano(
        _registros_enviados().filter(situacao_execucao='concluida'), plano_sel)
    qs_alertas = _filtrar_por_plano(
        _registros_enviados().filter(necessita_acomp_camf=True).exclude(situacao_execucao='concluida'),
        plano_sel)
    if periodo_sel:
        qs_pendentes = qs_pendentes.filter(periodo_avaliatorio=periodo_sel)
        qs_alertas = qs_alertas.filter(periodo_avaliatorio=periodo_sel)
    if regiao_sel:
        qs_pendentes = qs_pendentes.filter(regiao_id=regiao_sel)
        qs_alertas = qs_alertas.filter(regiao_id=regiao_sel)

    status_sel = request.GET.get('status', '')
    if status_sel and aba == 'pendentes':
        qs_pendentes = qs_pendentes.filter(status=status_sel)

    linhas_pendentes = _filtrar_por_ati(qs_pendentes, ati_sel, trimestre_sel)
    linhas_alertas = _filtrar_por_ati(qs_alertas, ati_sel, trimestre_sel)
    relatorios_mensais = _relatorios_mensais(ati_sel, periodo_sel, plano_sel, regiao_sel, trimestre_sel)

    # Indicador de "2ª devolutiva" etc. (achado do João, 27/10/2026) — uma query em lote, não
    # por linha.
    devolutivas = _devolutivas_por_pk([l['reg'] for l in linhas_pendentes])
    from portal.relatorio import _quem_esta_editando
    for l in linhas_pendentes:
        l['qtd_devolutivas'] = devolutivas.get(l['reg'].pk, 0)
        # Indicador de presença "Em preenchimento" (item 3b, 27/10/2026) — mesma mecânica do lado
        # ATI, pílula extra na lista de pendentes.
        l['em_preenchimento'] = _quem_esta_editando(l['reg'], excluir_usuario_id=request.user.id)

    # Fase 5, "Atualização de implementação — 17/10/2026": a devolução pra ATI mora aqui agora
    # (não mais no Consolidado) — checkbox por linha, só nas que têm veredito Incompleto/Rejeitado
    # ainda não devolvido (`complementacao_prazo` vazio é o sinal de "ainda não devolvida").
    # "Validado" entrou aqui em 24/10/2026 (achado do João) — usa `_validado_devolvido`
    # (histórico) em vez de `complementacao_prazo`, que Validado nunca toca.
    pks_aguardando_devolucao = {
        l['reg'].pk for l in linhas_pendentes
        if (l['reg'].status in ('incompleto', 'rejeitado') and l['reg'].complementacao_prazo is None
            and not _encerrada_sem_complementacao(l['reg']))
        or (l['reg'].status == 'validado' and not _validado_devolvido(l['reg']))}

    atis = instituicao.objects.filter(instituicao_regiao__dt_fim__isnull=True).distinct().order_by('nome')
    regioes = regiao.objects.filter(instituicao_regiao__dt_fim__isnull=True).distinct().order_by('codigo')
    trimestres = _trimestres_disponiveis_revisao()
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
        'atis': atis, 'periodos': periodos, 'regioes': regioes, 'trimestres': trimestres,
        'status_choices': registro_entrega._meta.get_field('status').choices,
        'status_sel': status_sel, 'ati_sel': ati_sel, 'periodo_sel': periodo_sel,
        'plano_sel': plano_sel, 'regiao_sel': regiao_sel, 'trimestre_sel': trimestre_sel,
        'pks_aguardando_devolucao': pks_aguardando_devolucao,
        'total_aguardando_devolucao': len(pks_aguardando_devolucao),
        'prazo_min': 0, 'prazo_max': PRAZO_COMPLEMENTACAO_MAX_DIAS,
    })


@login_required(login_url='portal:login')
def revisao_devolver_view(request):
    """Fase 5, "Atualização de implementação — 17/10/2026": a devolução pra ATI sai do
    Consolidado Trimestral e passa a acontecer aqui, direto na aba "Revisão" — junto de onde o
    veredito é salvo. "Devolver selecionadas" usa os pks marcados; "Devolver todas" aplica a
    TODAS as linhas aguardando devolução dentro do filtro já aplicado em cima (ATI/Região/
    Período/Mês/Status) — nunca mais do que isso (nunca "todas as ATIs do sistema"). O prazo de
    complementação (1-30
    dias corridos, escolhido aqui) nunca passa do limite legal (Cláusula 3.4, 15 dias úteis após
    o fim do trimestre de CADA registro — calculado por registro, já que o filtro pode misturar
    períodos diferentes quando "Mês" = Todos)."""
    _exigir_staff(request)
    if request.method != 'POST':
        return redirect('portal:revisao')

    ati_sel = request.POST.get('ati', '')
    regiao_sel = request.POST.get('regiao', '')
    trimestre_sel = request.POST.get('trimestre', '')
    periodo_sel = request.POST.get('periodo', '')
    status_sel = request.POST.get('status', '')
    plano_sel = request.POST.get('plano', '')
    volta = f"{reverse('portal:revisao')}?aba=pendentes"
    if ati_sel:
        volta += f"&ati={ati_sel}"
    if regiao_sel:
        volta += f"&regiao={regiao_sel}"
    if trimestre_sel:
        volta += f"&trimestre={trimestre_sel}"
    if periodo_sel:
        volta += f"&periodo={periodo_sel}"
    if status_sel:
        volta += f"&status={status_sel}"
    if plano_sel:
        volta += f"&plano={plano_sel}"

    # "Validado" entrou na devolução em 24/10/2026 (achado do João) — `complementacao_prazo` não
    # exclui nenhum "Validado" (nunca é tocado por esse status), então a exclusão de quem já foi
    # devolvido é feita abaixo via `_validado_devolvido` (histórico).
    qs = _filtrar_por_plano(_registros_enviados(), plano_sel).filter(
        situacao_execucao='concluida', status__in=['incompleto', 'rejeitado', 'validado'],
        complementacao_prazo__isnull=True)
    if periodo_sel:
        qs = qs.filter(periodo_avaliatorio=periodo_sel)
    if regiao_sel:
        qs = qs.filter(regiao_id=regiao_sel)
    candidatas = {
        l['reg'].pk: l['reg'] for l in _filtrar_por_ati(qs, ati_sel, trimestre_sel)
        if (l['reg'].status != 'validado' or not _validado_devolvido(l['reg']))
        and not _encerrada_sem_complementacao(l['reg'])}

    todas = request.POST.get('devolver_todas') == '1'
    if todas:
        pks_selecionadas = list(candidatas.keys())
    else:
        pks_selecionadas = [int(pk) for pk in request.POST.getlist('devolver')]

    if not pks_selecionadas:
        messages.error(request, 'Selecione ao menos uma meta para devolver.')
        return redirect(volta)

    try:
        n_dias = int(request.POST.get('prazo_dias') or 0)
    except ValueError:
        n_dias = 0
    # 04/11/2026 (opção 1 aprovada pelo João): 0 dias = a CAMF conclui a avaliação sem abrir
    # complementação — a ficha não reabre e a nota revisada passa a valer.
    sem_complementacao = (request.POST.get('prazo_dias') or '').strip() == '0'
    n_dias = max(PRAZO_COMPLEMENTACAO_MIN_DIAS,
                min(PRAZO_COMPLEMENTACAO_MAX_DIAS, n_dias or PRAZO_COMPLEMENTACAO_MIN_DIAS))

    hoje = timezone.now().date()
    qtd = 0
    devolvidas = []
    with transaction.atomic():
        for pk in pks_selecionadas:
            reg = candidatas.get(pk)
            if reg is None:
                continue
            if reg.status == 'validado':
                # Achado do João, 24/10/2026: "Validado" não reabre edição (não há o que a ATI
                # corrigir) — devolver aqui só confirma de vez que a nota é oficial e libera a
                # visão da ATI (`_validado_devolvido`), sem tocar `enviado_em`/
                # `complementacao_prazo`, que não se aplicam a este status.
                registro_entrega_historico.objects.create(
                    registro_entrega=reg, tipo_evento='revisado', usuario=request.user,
                    status_anterior=reg.status, status_novo=reg.status,
                    comentario='Devolvida pela aba Revisão — nota confirmada, visível pra ATI.')
                qtd += 1
                devolvidas.append(reg)
                continue
            if sem_complementacao:
                if reg.status == 'incompleto':
                    _aplicar_notas_ao_registro(reg, notas_vigentes(reg))
                    reg.save()
                registro_entrega_historico.objects.create(
                    registro_entrega=reg, tipo_evento='revisado', usuario=request.user,
                    status_anterior=reg.status, status_novo=reg.status,
                    comentario='Avaliação concluída sem complementação.')
                qtd += 1
                devolvidas.append(reg)
                continue
            grupo = reg.regiao.grupo_plano_trabalho
            ano, mes = cat.parse_mes(reg.periodo_avaliatorio)
            limite_legal = cat.prazo_limite_ati(date(ano, mes, 1), grupo)
            prazo = min(hoje + timedelta(days=n_dias), limite_legal)
            reg.complementacao_prazo = prazo
            reg.enviado_em = None
            # 03/11/2026 (pedido do João): na complementação o comentário sobre a entrega volta
            # limpo, para a ATI escrever o desta rodada; o anterior fica como referência — vai pra
            # trilha de edições (`_comentarios_anteriores`), sem coluna nova.
            if reg.comentario_entrega_ati:
                registro_entrega_edicao.objects.create(
                    registro_entrega=reg, usuario=request.user, campo='comentario_entrega_ati',
                    origem='camf', valor_anterior=reg.comentario_entrega_ati, valor_novo=None)
                reg.comentario_entrega_ati = None
            # US-5.2/5.3 (20/10/2026): é na devolução que a revisão da CAMF vira oficial — a
            # prévia de `revisar_dados` (critérios recusados, data/quantidade revisadas) passa a
            # ser a nota gravada, e é ela que volta para a ATI. "Rejeitado" já está zerado.
            if reg.status == 'incompleto':
                _aplicar_notas_ao_registro(reg, notas_vigentes(reg))
            reg.save()
            registro_entrega_historico.objects.create(
                registro_entrega=reg, tipo_evento='revisado', usuario=request.user,
                status_anterior=reg.status, status_novo=reg.status,
                comentario=f'Devolvida pela aba Revisão — prazo de complementação até {prazo:%d/%m/%Y}.')
            qtd += 1
            devolvidas.append(reg)
        # 03/11/2026: desconsideração marcada na Avaliação da Meta passa a valer junto da devolução.
        for reg in devolvidas:
            rascunho = desconsideracao_da_ficha(reg)
            if rascunho and not rascunho.confirmada_em:
                rascunho.confirmada_em, rascunho.confirmada_por = timezone.now(), request.user
                rascunho.registro_entrega = reg
                rascunho.save(update_fields=['confirmada_em', 'confirmada_por', 'registro_entrega'])
    if qtd:
        messages.success(request, f'{qtd} meta(s) devolvida(s) pra ATI.')
        _avisar_ati_por_email(request, devolvidas)
    return redirect(volta)


def _avisar_ati_por_email(request, devolvidas):
    """US-2.1 (20/10/2026): devolveu, a ATI recebe e-mail — um por ATI, listando as metas, para
    todos os usuários ativos dela. Roda DEPOIS da transação: a devolução já está gravada, e
    falha de envio só vira aviso na tela (ver `portal/emails.py`). O e-mail não leva nota nem
    comentário — só o aviso e o link; o conteúdo fica atrás do login."""
    from . import emails
    por_ati = {}
    for reg in devolvidas:
        inst = _instituicao_do_registro(reg)
        if inst is not None:
            por_ati.setdefault(inst, []).append(reg)
    for inst, regs in por_ati.items():
        com_email, sem_email = emails.destinatarios_da_ati(inst)
        if sem_email:
            messages.warning(request, f'{inst.nome}: sem e-mail cadastrado, não recebe o aviso — '
                                      f'{", ".join(sem_email)}. Corrija no admin (Usuários).')
        if not com_email:
            continue
        # "Validado" entrou na devolução em 24/10/2026 — não tem prazo de complementação (nada
        # a corrigir), então o e-mail/assunto precisam valer pros dois casos, não só "devolvida
        # para complementação".
        metas = [{'codigo': r.meta_padrao_monitoramento.codigo, 'regiao': r.regiao.codigo,
                  'periodo': r.periodo_avaliatorio, 'prazo': r.complementacao_prazo,
                  'validada': r.status == 'validado'} for r in regs]
        mes = regs[0].periodo_avaliatorio
        link = request.build_absolute_uri(f"{reverse('portal:relatorio')}?mes={mes}")
        enviados = emails.enviar(
            f'CAMF avaliou o relatório mensal ({inst.nome})',
            com_email, 'portal/email/devolucao.txt',
            {'instituicao': inst, 'metas': metas, 'link': link})
        if enviados < len(com_email):
            messages.warning(request, f'{inst.nome}: o aviso por e-mail não pôde ser enviado — a '
                                      'devolução foi feita; avise a ATI por outro meio.')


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


def _recusados_de(reg):
    return set(registro_entrega_criterio_revisao.objects
              .filter(registro_entrega=reg, aceito=False)
              .values_list('criterio_qualidade_meta_id', flat=True))


def _notas_revisadas(reg, regras, recusados_ids=None):
    """Fase 5, item B (per-critério + revisar data/quantidade, 19/10/2026) — calcula as notas
    considerando as revisões da CAMF: `dt_entrega_revisada`/`qtd_metas_aplicadas_revisada`
    (substituem o declarado pela ATI no cálculo, quando preenchidos) e os critérios recusados
    (`registro_entrega_criterio_revisao`, aceito=False). NÃO persiste nada — quem chama decide
    gravar. `recusados_ids` é opcional (evita reconsultar quando quem chama já tem o set)."""
    if recusados_ids is None:
        recusados_ids = _recusados_de(reg)
    dt_original, qtd_original = reg.dt_entrega, reg.qtd_metas_aplicadas
    if reg.dt_entrega_revisada:
        reg.dt_entrega = reg.dt_entrega_revisada
    if reg.qtd_metas_aplicadas_revisada is not None:
        reg.qtd_metas_aplicadas = reg.qtd_metas_aplicadas_revisada
    try:
        notas = regras.calcular_notas(reg, recusados=recusados_ids)
    finally:
        reg.dt_entrega, reg.qtd_metas_aplicadas = dt_original, qtd_original
    return notas


@login_required(login_url='portal:login')
def revisao_previa_notas_view(request, pk):
    """Endpoint AJAX (item 6, 27/10/2026) — recalcula a prévia de notas ao vivo, conforme o
    analista marca/desmarca critério ou digita prazo/quantidade revisados, sem reload de página e
    sem gravar nada no banco. Reaproveita `_notas_revisadas`/`regras.calcular_notas` — a única
    diferença é que os valores revisados vêm do POST (o que está na tela agora), não do banco."""
    _exigir_staff(request)
    from camf.models import meta_padrao_monitoramento_criterio
    from camf import monitoramento_regras as regras
    from django.utils.dateparse import parse_date

    reg = get_object_or_404(registro_entrega, pk=pk, enviado_em__isnull=False)
    dados = request.POST

    dt_rev = (dados.get('dt_entrega_revisada') or '').strip()
    reg.dt_entrega_revisada = parse_date(dt_rev) if dt_rev else None
    qtd_rev = (dados.get('qtd_metas_aplicadas_revisada') or '').strip().replace(',', '.')
    try:
        reg.qtd_metas_aplicadas_revisada = Decimal(qtd_rev) if qtd_rev else None
    except InvalidOperation:
        reg.qtd_metas_aplicadas_revisada = None

    criterios_ids = (meta_padrao_monitoramento_criterio.objects
                     .filter(meta_padrao_monitoramento=reg.meta_padrao_monitoramento_id)
                     .values_list('criterio_qualidade_id', flat=True))
    recusados_ids = {cid for cid in criterios_ids if dados.get(f'recusar_criterio_{cid}') == '1'}

    notas = _notas_revisadas(reg, regras, recusados_ids)
    resposta = {campo: ('—' if valor is None else str(valor)) for campo, valor in notas.items()}
    # Sugestão automática de status (item 7, 27/10/2026) — mesma régua que já existia só na hora
    # de salvar: sem nenhum ajuste vira "Validado", qualquer ajuste vira "Incompleto". Nunca
    # sugere "Rejeitado" — isso continua sendo escolha manual do analista, só no painel ao lado.
    tem_ajuste = bool(recusados_ids) or reg.dt_entrega_revisada is not None or reg.qtd_metas_aplicadas_revisada is not None
    resposta['status_sugerido'] = 'incompleto' if tem_ajuste else 'validado'
    return JsonResponse(resposta)


def _aplicar_notas_ao_registro(reg, notas):
    for campo, valor in notas.items():
        setattr(reg, campo, valor)


def _estado_revisao_por_item(reg, ids_criterios):
    """Critérios recusados e comentários por item da CAMF como `{campo: texto ou None}`, para a
    trilha (`_registrar_edicoes_avulsas`, 29/10/2026) — essas tabelas só guardam a versão atual."""
    recusados = set(registro_entrega_criterio_revisao.objects
                    .filter(registro_entrega=reg, aceito=False)
                    .values_list('criterio_qualidade_meta_id', flat=True))
    estado = {f'criterio:{cid}': ('Recusado' if cid in recusados else None) for cid in ids_criterios}
    for c in registro_entrega_comentario_item.objects.filter(registro_entrega=reg):
        item = f'criterio:{c.criterio_qualidade_meta_id}' if c.tipo == 'criterio' else c.tipo
        estado[f'comentario_item:{item}'] = c.comentario
    return estado


def _historico_revisao(reg):
    """Tabela única "Histórico de revisão" da Avaliação da Meta (pedido do João, 29/10/2026): os
    marcos do relatório (`registro_entrega_historico`) e as revisões da CAMF campo a campo
    (`registro_entrega_edicao`, origem 'camf'). Status e comentário geral já vêm no marco, então as
    edições desses dois campos não se repetem. O preenchimento da ATI fica no "Registro da ATI"."""
    from portal.relatorio import _historico_edicoes, _nome_usuario_edicao
    linhas = []
    for h in (registro_entrega_historico.objects.filter(registro_entrega=reg)
              .select_related('usuario')):
        detalhe = ''
        if h.tipo_evento in ('revisado', 'revisao_rascunho'):
            detalhe = f'{h.get_status_anterior_display() or "—"} → {h.get_status_novo_display()}'
        linhas.append({'quando': h.dt_evento, 'evento': h.get_tipo_evento_display(),
                       'quem': _nome_usuario_edicao(h.usuario), 'detalhe': detalhe,
                       'comentario': h.comentario or '', 'ordem': (h.dt_evento, 0, h.id)})
    for e in _historico_edicoes(reg):
        if e.origem != 'camf' or e.campo in ('status', 'comentario'):
            continue
        linhas.append({'quando': e.dt_edicao, 'evento': e.campo_exibido, 'quem': e.quem_exibido,
                       'detalhe': f'{e.valor_anterior_exibido or "—"} → {e.valor_novo_exibido or "—"}',
                       'comentario': '', 'ordem': (e.dt_edicao, 1, e.id)})
    linhas.sort(key=lambda l: l['ordem'])
    return linhas


def _legendas_revisao(reg, criterios_info):
    """"Última edição por Fulano em dd/mm HH:MM" embaixo de cada campo da Avaliação da Meta, como
    a ficha da ATI já tem (pedido do João, 29/10/2026). As de cada critério vão no próprio `info`
    (`legenda_recusa`, `legenda_comentario`); as demais, num dict com chaves que o template lê."""
    from portal.relatorio import _legendas_edicao
    ids = [info.criterio_qualidade_id for info in criterios_info]
    campos = {'status': 'status', 'comentario': 'comentario', 'dt': 'dt_entrega_revisada',
              'qtd': 'qtd_metas_aplicadas_revisada', 'com_pp': 'comentario_item:produto_principal',
              'com_prazo': 'comentario_item:prazo', 'com_qtd': 'comentario_item:quantidade'}
    todos = list(campos.values()) + [f'criterio:{i}' for i in ids] + [f'comentario_item:criterio:{i}' for i in ids]
    legendas = {campo: texto.replace('Preenchido por', 'Última edição por', 1)
                for campo, texto in _legendas_edicao(reg, todos).items()}
    for info in criterios_info:
        info.legenda_recusa = legendas.get(f'criterio:{info.criterio_qualidade_id}', '')
        info.legenda_comentario = legendas.get(f'comentario_item:criterio:{info.criterio_qualidade_id}', '')
    return {chave: legendas.get(campo, '') for chave, campo in campos.items()}


def _escala_prazo(reg):
    """A régua de `regras.nota_prazo` com as datas DESTA entrega (pedido do João, 29/10/2026: a
    CAMF ajusta a data sem ver a escala aplicada). Lista vazia quando a meta não tem data prevista
    — aí a nota é 10 automática (ver o texto no template)."""
    if not reg.dt_prevista:
        return []
    prevista = reg.dt_prevista
    fim = cat.fim_do_trimestre(prevista, reg.meta_padrao_monitoramento.grupo_plano_trabalho)

    def d(dias):
        return (prevista + timedelta(days=dias)).strftime('%d/%m/%Y')
    return [
        {'faixa': f'até {prevista:%d/%m/%Y} (no prazo)', 'nota': '10'},
        {'faixa': f'até {d(10)} (até 10 dias de atraso)', 'nota': '9'},
        {'faixa': f'até {d(20)} (até 20 dias)', 'nota': '8'},
        {'faixa': f'até {d(30)} (até 30 dias)', 'nota': '7'},
        {'faixa': f'até {fim:%d/%m/%Y} (mais de 30 dias, ainda no trimestre)', 'nota': '6'},
        {'faixa': f'depois de {fim:%d/%m/%Y} (fora do trimestre)', 'nota': '0'},
    ]


def _escala_quantidade(reg):
    """As faixas de `meta_regra_quantidade` desta meta e região — a régua que
    `regras.nota_quantidade` aplica (pedido do João, 29/10/2026)."""
    from camf.models import meta_regra_quantidade
    if not reg.meta_padrao_monitoramento.indica_quantitativa:
        return []
    escala = []
    for f in (meta_regra_quantidade.objects
              .filter(meta_padrao_monitoramento=reg.meta_padrao_monitoramento, regiao=reg.regiao)
              .order_by('valor_min')):
        if f.valor_min is None:
            faixa = f'até {f.valor_max}'
        elif f.valor_max is None:
            faixa = f'{f.valor_min} ou mais'
        else:
            faixa = f'de {f.valor_min} a {f.valor_max}'
        escala.append({'faixa': faixa, 'nota': f'{f.nota.normalize():f}'})
    return escala


def _salvar_comentario_item(reg, tipo, texto, usuario, criterio=None):
    """Comentário por item (Fase 5, item B) — upsert se tem texto, remove se ficou vazio. Mesmo
    padrão pros 4 tipos possíveis (produto_principal/criterio/prazo/quantidade)."""
    texto = (texto or '').strip()
    if texto:
        registro_entrega_comentario_item.objects.update_or_create(
            registro_entrega=reg, tipo=tipo, criterio_qualidade_meta=criterio,
            defaults={'comentario': texto, 'usuario': usuario})
    else:
        registro_entrega_comentario_item.objects.filter(
            registro_entrega=reg, tipo=tipo, criterio_qualidade_meta=criterio).delete()


NOTAS_ZERADAS = {'nota_prazo': Decimal('0'), 'nota_qualidade': Decimal('0'), 'nota_quantidade': Decimal('0'),
                 'nota_item': Decimal('0'), 'nota_item_sem_pesquisa': Decimal('0')}


def notas_vigentes(reg):
    """A nota que vale para este registro agora, do ponto de vista da ATI (US-5.2/5.3, 20/10/2026).

    Bug relatado pelo Paulo: a CAMF avaliava, devolvia, e a ATI continuava vendo a nota que ela
    mesma declarou — `revisar_dados` só calcula PRÉVIA, a devolução nunca gravava nada, e a tela da
    ATI recalculava com `calcular_notas(registro)` sem olhar critério recusado nem data/quantidade
    revisadas (e ainda gravava esse valor por cima a cada "Salvar"). Regra única agora:

    - rascunho da CAMF ainda não devolvido (`_oculta_status_da_ati` e nunca devolvida): a ATI vê o
      que declarou — o rascunho é interno;
    - "Rejeitado" já visível/devolvido: zero (mesma régua do veredito);
    - qualquer outro caso: a nota com as revisões da CAMF aplicadas. Sem revisão nenhuma, isso dá
      exatamente o mesmo que `calcular_notas`, então serve também ao rascunho normal da ATI."""
    from camf import monitoramento_regras as regras
    # "Nunca devolvida" era `complementacao_prazo is None` — deixou de servir em 03/11/2026, quando o
    # reenvio da ATI passou a encerrar o prazo de complementação (ver `relatorio_enviar_view`).
    if _oculta_status_da_ati(reg) and not _qtd_devolutivas(reg):
        return regras.calcular_notas(reg)
    if reg.status == 'rejeitado':
        return dict(NOTAS_ZERADAS)
    return _notas_revisadas(reg, regras, recusados_ids=_recusas_vigentes(reg))


def _recusas_vigentes(reg):
    """Critérios recusados pela CAMF que ainda valem para a nota da ATI. Achado do João, 03/11/2026:
    na complementação, a ATI anexava nova evidência ao critério recusado e a nota do trimestre não
    mudava — a recusa continuava tirando o critério da conta. A recusa perde o efeito quando há
    evidência daquele critério anexada DEPOIS dela; se a CAMF salvar a revisão de novo com o
    critério ainda recusado, `dt_atualizacao` avança e a recusa volta a valer."""
    vigentes = set()
    for recusa in registro_entrega_criterio_revisao.objects.filter(registro_entrega=reg, aceito=False):
        nova = registro_entrega_evidencia.objects.filter(
            registro_entrega=reg, tipo='criterio', criterio_qualidade_meta_id=recusa.criterio_qualidade_meta_id,
            dt_criacao__gt=recusa.dt_atualizacao).exists()
        if not nova:
            vigentes.add(recusa.criterio_qualidade_meta_id)
    return vigentes


def _oculta_status_da_ati(reg):
    """Fase 5, item C (achado 19/10/2026) + achado do João 24/10/2026 ("Validado" vazava pro
    panorama da ATI antes de qualquer devolutiva, e a pílula de Monitoramento Metas não avisava
    que era rascunho — a decisão de 19/10 abaixo tratava "Validado" como caso especial sem
    devolução; deixou de ser assim):

    "Incompleto"/"Rejeitado" são só um RASCUNHO de veredito enquanto `enviado_em` não for zerado
    pela devolução de fato (mesma régua de `portal.relatorio.estado_de`/
    `_relatorio_estado_pill.html`). "Validado" não reabre edição (não há o que a ATI corrigir),
    então não usa `enviado_em` — fica rascunho até existir um evento 'revisado' no histórico pra
    ele (criado pelo MESMO botão "Devolver" da aba Revisão, ver `_validado_devolvido`). Usado pela
    visão "Ver nota do trimestre" (item H) e pelos comentários por item — enquanto True, mostra
    "Pendente" e esconde nota/comentário ainda não oficiais."""
    if reg.status == 'validado':
        return not _validado_devolvido(reg)
    return (reg.status in ('incompleto', 'rejeitado') and reg.enviado_em is not None
            and not _encerrada_sem_complementacao(reg))


def _encerrada_sem_complementacao(reg):
    """04/11/2026: Incompleto/Rejeitado devolvido com 0 dias — a ficha continua enviada (não reabre)
    e a última devolução é posterior ao último envio. Sem campo novo: sai do histórico."""
    if reg.status not in ('incompleto', 'rejeitado') or reg.enviado_em is None:
        return False
    eventos = registro_entrega_historico.objects.filter(registro_entrega=reg)
    ultimo_envio = (eventos.filter(tipo_evento='enviado').order_by('-dt_evento')
                    .values_list('dt_evento', flat=True).first())
    ultima_devolucao = (eventos.filter(tipo_evento='revisado').order_by('-dt_evento')
                        .values_list('dt_evento', flat=True).first())
    return bool(ultima_devolucao and (ultimo_envio is None or ultima_devolucao > ultimo_envio))


def _validado_devolvido(reg):
    """Sem campo novo (schema-free, decisão do João 24/10/2026): um "Validado" só deixa de ser
    rascunho interno quando existe um evento 'revisado' gravado pro MESMO status no histórico —
    `enviado_em`/`complementacao_prazo` não servem aqui porque Validado nunca os toca."""
    return registro_entrega_historico.objects.filter(
        registro_entrega=reg, tipo_evento='revisado', status_novo='validado').exists()


def _qtd_devolutivas(reg):
    """Quantas vezes esta ficha já foi devolvida de fato pra ATI — generaliza `_validado_devolvido`
    (que só confere "pelo menos uma") pra contar todas, não só a de "Validado". Achado do João,
    27/10/2026: a tela de revisão trata toda avaliação como se fosse a primeira, sem indicar
    reincidência. Sem schema novo — reaproveita `registro_entrega_historico`."""
    return registro_entrega_historico.objects.filter(
        registro_entrega=reg, tipo_evento='revisado').count()


def _ultima_devolucao(reg):
    """Quando a CAMF devolveu esta ficha pela última vez (evento 'revisado'), ou None."""
    return (registro_entrega_historico.objects.filter(registro_entrega=reg, tipo_evento='revisado')
            .order_by('-dt_evento').values_list('dt_evento', flat=True).first())


def _devolutivas_por_pk(regs):
    """Versão em lote de `_qtd_devolutivas`, uma query só — pra listas (evita N+1 por linha)."""
    contagem = (registro_entrega_historico.objects
                .filter(registro_entrega__in=regs, tipo_evento='revisado')
                .values('registro_entrega_id').annotate(qtd=Count('id'))
                .values_list('registro_entrega_id', 'qtd'))
    return dict(contagem)


@login_required(login_url='portal:login')
def revisao_heartbeat_view(request, pk):
    """Item 3b (27/10/2026): mesmo heartbeat do lado ATI (`relatorio.relatorio_heartbeat_view`),
    pro lado CAMF — só POST, só de quem é staff."""
    if request.method != 'POST':
        return JsonResponse({'ok': False}, status=405)
    _exigir_staff(request)
    reg = get_object_or_404(registro_entrega, pk=pk)
    from portal.relatorio import _marcar_em_preenchimento
    _marcar_em_preenchimento(reg, request.user)
    return JsonResponse({'ok': True})


@login_required(login_url='portal:login')
def revisao_detalhe_view(request, pk):
    _exigir_staff(request)
    from camf.models import meta_padrao_monitoramento_criterio
    from camf import monitoramento_regras as regras
    import os

    reg = get_object_or_404(registro_entrega.objects.select_related('meta_padrao_monitoramento', 'regiao'),
                             pk=pk, enviado_em__isnull=False)
    if reg.situacao_execucao != 'concluida':
        # Fase 5, item A: só meta Concluída (há evidência) entra como "Pendente" pra revisão de
        # nota de verdade — "Em andamento"/"Não iniciada" não tem o que validar aqui.
        messages.info(request, 'Esta meta ainda não está Concluída — não há nota pra revisar. '
                               'Se precisar responder ao acompanhamento, use a aba "Alertas".')
        return redirect(f"{reverse('portal:revisao')}?aba=alertas")

    criterios_qs = list(
        meta_padrao_monitoramento_criterio.objects
        .filter(meta_padrao_monitoramento=reg.meta_padrao_monitoramento)
        .select_related('criterio_qualidade').order_by('criterio_qualidade__nome'))

    if request.method == 'POST':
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

        # Item 7 (27/10/2026) — botão único: antes eram duas ações separadas ("revisar_dados" e
        # "veredito"), por desenho deliberado (Fase 5, item C, 15/10/2026), não por restrição
        # técnica. Unificado a pedido do João: críticos recusados, comentários por item, data/
        # quantidade revisadas e o veredito (status + comentário geral) salvam juntos, num clique
        # só. O <select> de status chega à tela com a sugestão automática pré-marcada (JS, mesmo
        # endpoint da prévia ao vivo) mas continua sempre editável — o servidor confia no que foi
        # de fato submetido, nunca sobrescreve a escolha do analista.
        novo_status = request.POST.get('status')
        if novo_status not in STATUS_REVISAO_ESCOLHIVEIS:
            messages.error(request, 'Escolha um status de revisão válido.')
            return redirect('portal:revisao_detalhe', pk=pk)
        desconsiderar = request.POST.get('desconsiderar') == '1'
        justificativa_desc = (request.POST.get('justificativa_desconsiderar') or '').strip()
        if desconsiderar and not justificativa_desc:
            messages.error(request, 'Escreva a justificativa para desconsiderar esta meta na nota do trimestre.')
            return redirect('portal:revisao_detalhe', pk=pk)
        status_anterior = reg.status
        comentario = (request.POST.get('comentario') or '').strip() or None
        # Trilha de auditoria por campo (item 3, 27/10/2026) — snapshot antes de mudar nada;
        # o diff roda depois de salvar, junto do veredito, num único evento por campo.
        campos_auditados_camf = ['status', 'comentario', 'dt_entrega_revisada', 'qtd_metas_aplicadas_revisada']
        valores_antigos_camf = {c: getattr(reg, c) for c in campos_auditados_camf}
        ids_criterios = [info.criterio_qualidade_id for info in criterios_qs]
        itens_antes = _estado_revisao_por_item(reg, ids_criterios)
        with transaction.atomic():
            for info in criterios_qs:
                recusado = request.POST.get(f'recusar_criterio_{info.criterio_qualidade_id}') == '1'
                if recusado:
                    registro_entrega_criterio_revisao.objects.update_or_create(
                        registro_entrega=reg, criterio_qualidade_meta=info.criterio_qualidade,
                        defaults={'aceito': False, 'usuario': request.user})
                else:
                    registro_entrega_criterio_revisao.objects.filter(
                        registro_entrega=reg, criterio_qualidade_meta=info.criterio_qualidade).delete()

                # Comentário por item (Fase 5, item B — 19/10/2026): um comentário por
                # critério, independente de recusa — só visível à ATI quando devolvida
                # (mesma régua de `_oculta_status_da_ati`).
                coment = (request.POST.get(f'comentario_criterio_{info.criterio_qualidade_id}') or '').strip()
                if coment:
                    registro_entrega_comentario_item.objects.update_or_create(
                        registro_entrega=reg, tipo='criterio', criterio_qualidade_meta=info.criterio_qualidade,
                        defaults={'comentario': coment, 'usuario': request.user})
                else:
                    registro_entrega_comentario_item.objects.filter(
                        registro_entrega=reg, tipo='criterio',
                        criterio_qualidade_meta=info.criterio_qualidade).delete()

            _salvar_comentario_item(reg, 'produto_principal',
                                    request.POST.get('comentario_produto_principal'), request.user)
            _salvar_comentario_item(reg, 'prazo', request.POST.get('comentario_prazo'), request.user)
            _salvar_comentario_item(reg, 'quantidade', request.POST.get('comentario_quantidade'), request.user)

            from django.utils.dateparse import parse_date
            dt_rev = (request.POST.get('dt_entrega_revisada') or '').strip()
            reg.dt_entrega_revisada = parse_date(dt_rev) if dt_rev else None
            qtd_rev = (request.POST.get('qtd_metas_aplicadas_revisada') or '').strip().replace(',', '.')
            try:
                reg.qtd_metas_aplicadas_revisada = Decimal(qtd_rev) if qtd_rev else None
            except InvalidOperation:
                reg.qtd_metas_aplicadas_revisada = None
                messages.warning(request, 'Quantidade revisada inválida — ignorada.')

            # Fase 5, item C (redesenho 15/10/2026, confirmado pelo João): a Avaliação da Meta NUNCA
            # mais devolve a meta pra ATI diretamente — só salva o veredito sugerido/ajustado
            # (rascunho ou definitivo) junto do registro. `enviado_em` não é mais tocado aqui; a
            # devolução de fato (zerar enviado_em + gravar complementacao_prazo) é ação em lote e
            # consciente, feita na aba "Revisão" (revisao_devolver_view) — nunca efeito colateral
            # de salvar uma meta isolada.
            # "Rejeitado" zera as notas (achado 17/10/2026) — caso drástico, trava a contribuição
            # do registro em 0 enquanto ESTIVER rejeitado. Reversível: ao sair de Rejeitado, as
            # notas são recalculadas considerando os critérios recusados e data/quantidade
            # revisadas que já estiverem salvos (mesma régua de `revisar_dados`).
            #
            # Snapshot pré-rejeição (achado 19/10/2026): o 0 é gravado de verdade na hora, mas
            # enquanto a meta não for DEVOLVIDA isso ainda é só rascunho interno — a ATI não pode
            # ver o 0 antes disso (ver `_oculta_status_da_ati`/`_nota_trimestre_ati`). Guarda o
            # valor de ANTES da rejeição só na PRIMEIRA transição pra Rejeitado (não sobrescreve
            # se já estava rejeitado); limpa de novo ao sair, pra não ficar sujeira pra próxima vez.
            if novo_status == 'rejeitado':
                if status_anterior != 'rejeitado':
                    reg.nota_prazo_pre_rejeicao = reg.nota_prazo
                    reg.nota_qualidade_pre_rejeicao = reg.nota_qualidade
                    reg.nota_quantidade_pre_rejeicao = reg.nota_quantidade
                    reg.nota_item_pre_rejeicao = reg.nota_item
                    reg.nota_item_sem_pesquisa_pre_rejeicao = reg.nota_item_sem_pesquisa
                _aplicar_notas_ao_registro(reg, NOTAS_ZERADAS)
            elif status_anterior == 'rejeitado':
                _aplicar_notas_ao_registro(reg, _notas_revisadas(reg, regras))
                reg.nota_prazo_pre_rejeicao = reg.nota_qualidade_pre_rejeicao = None
                reg.nota_quantidade_pre_rejeicao = None
                reg.nota_item_pre_rejeicao = reg.nota_item_sem_pesquisa_pre_rejeicao = None
            elif novo_status == 'validado':
                _aplicar_notas_ao_registro(reg, _notas_revisadas(reg, regras))   # US-5.2

            reg.status = novo_status
            reg.comentario = comentario
            reg.save()
            registro_entrega_historico.objects.create(
                registro_entrega=reg, tipo_evento='revisao_rascunho', usuario=request.user,
                status_anterior=status_anterior, status_novo=novo_status, comentario=comentario)
            from portal.relatorio import _registrar_edicoes, _registrar_edicoes_avulsas
            _registrar_edicoes(reg, valores_antigos_camf, request.user, 'camf', campos_auditados_camf)
            _registrar_edicoes_avulsas(reg, itens_antes, _estado_revisao_por_item(reg, ids_criterios),
                                       request.user, 'camf')
            # Desconsiderar na nota (03/11/2026): rascunho junto da revisão; a confirmada não se
            # mexe daqui (só "Reconsiderar", no Consolidado).
            existente = desconsideracao_da_ficha(reg)
            if desconsiderar and not (existente and existente.confirmada_em):
                meta_nao_entregue_desconsiderada.objects.update_or_create(
                    meta_padrao_monitoramento=reg.meta_padrao_monitoramento, regiao=reg.regiao,
                    periodo_avaliatorio=periodo_de_referencia(reg),
                    defaults={'justificativa': justificativa_desc, 'usuario': request.user, 'registro_entrega': reg})
            elif not desconsiderar and existente and not existente.confirmada_em:
                existente.delete()
        messages.success(request, f'Rascunho da revisão salvo — avaliação: {reg.get_status_display()}. '
                                   'A devolução pra ATI — que faz este resultado valer pra ela — '
                                   'acontece na aba "Revisão".')
        return redirect('portal:revisao_detalhe', pk=pk)

    inst = _instituicao_do_registro(reg)
    recusados_ids = _recusados_de(reg)
    # Achado 19/10/2026: enquanto Rejeitado, o painel "Notas (calculadas)" tem que mostrar os
    # mesmos zeros gravados no registro — antes ele sempre recalculava ao vivo (ignorando o
    # Rejeitado), mostrando o valor original/ajustado por critério em vez de 0 em tudo.
    notas = dict(NOTAS_ZERADAS) if reg.status == 'rejeitado' else _notas_revisadas(reg, regras, recusados_ids=recusados_ids)
    evidencias = list(registro_entrega_evidencia.objects.filter(registro_entrega=reg))
    from portal.relatorio import _anexado_por
    anexado_por = _anexado_por(reg)
    # Achado do João, 03/11/2026: na segunda rodada (depois da complementação) nada mostrava o que a
    # ATI mudou — arquivo novo ganha "novo", e um painel lista as edições desde a última devolutiva.
    ultima_devolucao = _ultima_devolucao(reg)
    for e in evidencias:
        e.nome_arquivo = e.nome_exibicao
        e.anexado_por = anexado_por.get(e.id)
        e.nova = bool(ultima_devolucao and e.dt_criacao > ultima_devolucao)
    from portal.relatorio import _comentarios_anteriores, _historico_edicoes
    alteracoes_ati = ([e for e in _historico_edicoes(reg) if e.origem == 'ati' and e.dt_edicao > ultima_devolucao]
                      if ultima_devolucao else [])
    recusas_vigentes = _recusas_vigentes(reg)
    comentarios_criterio = {
        c.criterio_qualidade_meta_id: c.comentario
        for c in registro_entrega_comentario_item.objects.filter(registro_entrega=reg, tipo='criterio')}
    comentario_pp = (registro_entrega_comentario_item.objects
                     .filter(registro_entrega=reg, tipo='produto_principal').values_list('comentario', flat=True).first())
    comentario_prazo = (registro_entrega_comentario_item.objects
                        .filter(registro_entrega=reg, tipo='prazo').values_list('comentario', flat=True).first())
    comentario_quantidade = (registro_entrega_comentario_item.objects
                            .filter(registro_entrega=reg, tipo='quantidade').values_list('comentario', flat=True).first())
    criterios_info = criterios_qs
    for info in criterios_info:
        info.evidencias = [e for e in evidencias
                           if e.tipo == 'criterio' and e.criterio_qualidade_meta_id == info.criterio_qualidade_id]
        info.recusado = info.criterio_qualidade_id in recusados_ids
        info.nova_apos_recusa = info.recusado and info.criterio_qualidade_id not in recusas_vigentes
        info.comentario_item = comentarios_criterio.get(info.criterio_qualidade_id, '')

    historico = _historico_revisao(reg)
    legendas_revisao = _legendas_revisao(reg, criterios_info)
    espacos_trimestre, espacos_total, espacos_trimestre_label = _espacos_trimestre(reg)
    # Indicador de presença "Em preenchimento" (item 3b, 27/10/2026) — vale pros dois lados, mesma
    # tabela: quem já tinha a ficha marcada entra no banner ANTES de marcar esta visita por cima.
    from portal.relatorio import _marcar_em_preenchimento, _quem_esta_editando
    quem_esta_editando = _quem_esta_editando(reg, excluir_usuario_id=request.user.id)
    _marcar_em_preenchimento(reg, request.user)

    # Entrega concluída antes do mês do vencimento (achado do João, 29/10/2026): a CAMF avalia
    # já, mas a nota só conta no trimestre do vencimento (`filtro_do_trimestre`).
    antecipada = None
    if reg.entrega_antecipada:
        grupo = reg.regiao.grupo_plano_trabalho
        ano, mes = cat.parse_mes(reg.periodo_avaliatorio)
        tri_relatorio = cat._rotulo_do_periodo(date(ano, mes, 1), grupo)
        tri_vencimento = cat._rotulo_do_periodo(reg.dt_prevista, grupo)
        antecipada = {'vencimento': reg.dt_prevista, 'tri_vencimento': tri_vencimento,
                      'tri_relatorio': tri_relatorio, 'outro_trimestre': tri_vencimento != tri_relatorio}

    return render(request, 'portal/revisao_detalhe.html', {
        'pagina_ativa': 'revisao',
        'antecipada': antecipada,
        'desconsideracao': desconsideracao_da_ficha(reg),
        'aviso_par': _avisos_par(reg.regiao.grupo_plano_trabalho).get(reg.meta_padrao_monitoramento_id),
        'registro': reg, 'instituicao': inst, 'notas': notas,
        'criterios_info': criterios_info, 'comentario_produto_principal': comentario_pp or '',
        'comentario_prazo': comentario_prazo or '', 'comentario_quantidade': comentario_quantidade or '',
        'evidencias_produto_principal': [e for e in evidencias if e.tipo == 'produto_principal'],
        'evidencias_outras': [e for e in evidencias if e.tipo in ('relatorio', 'outro')],
        'status_choices': [(v, l) for v, l in registro_entrega._meta.get_field('status').choices
                           if v in STATUS_REVISAO_ESCOLHIVEIS],
        'historico': historico,
        'legendas_revisao': legendas_revisao,
        'escala_prazo': _escala_prazo(reg),
        'escala_quantidade': _escala_quantidade(reg),
        'espacos_trimestre': espacos_trimestre, 'espacos_total': espacos_total,
        'espacos_trimestre_label': espacos_trimestre_label,
        'dt_atualizacao_token': reg.dt_atualizacao.isoformat(),
        # Achado do João, 24/10/2026: "Status atual" não avisava que Validado/Incompleto/
        # Rejeitado ainda são só rascunho enquanto não passam pela devolução da aba Revisão.
        'ja_devolvido': not _oculta_status_da_ati(reg),
        'qtd_devolutivas': _qtd_devolutivas(reg),
        'quem_esta_editando': quem_esta_editando,
        'ultima_devolucao': ultima_devolucao, 'alteracoes_ati': alteracoes_ati,
        'comentarios_anteriores': _comentarios_anteriores(reg),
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

    # Preenchimento da ATI campo a campo (29/10/2026): saiu da Avaliação da Meta e fica aqui, só
    # para consulta da CAMF — quem anexou o quê, quem mudou a data de entrega, etc.
    from portal.relatorio import _historico_edicoes
    edicoes_ati = [e for e in _historico_edicoes(reg) if e.origem == 'ati']

    return render(request, 'portal/revisao_individual.html', {
        'pagina_ativa': 'revisao',
        'registro': reg, 'instituicao': inst,
        'registro_anterior': registro_anterior,
        'edicoes_ati': edicoes_ati,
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
        # Botão "PDF do mês" (30/10/2026), um por região da ATI — portal/relatorio_pdf.py.
        'regioes_pdf': regiao.objects.filter(id__in=regioes_ids).order_by('codigo'),
    })


# =============================================================================================
# Consolidado Trimestral (Fase 5, item G — 15/10/2026; devolução MOVIDA pra aba "Revisão" em
# 17/10/2026 — ver nota no topo do arquivo). Virou só leitura/agregação: nota do trimestre
# (incluindo "Metas Não Entregues", Fase 6 item C) + a trava definitiva do item E (entrega
# tardia nunca "sobe" a nota do trimestre original) + desconsiderar (item F).
#
# AINDA NÃO NESTA ETAPA: Pesquisa de Satisfação (tabela nova); datas manuais do Termo Aditivo
# (Itens 3.4/3.5); "Fechar avaliação oficial" (liga no `avaliacao_desempenho_ati`).

PRAZO_COMPLEMENTACAO_MIN_DIAS = 1
PRAZO_COMPLEMENTACAO_MAX_DIAS = 30


def _eh_pi(meta):
    return meta.codigo.upper().startswith('PI')


def _trimestres_disponiveis(grupo):
    """Rótulos de trimestre ('3º Trimestre de 2026') cobertos pelo catálogo de datas do grupo —
    do mais recente ao mais antigo, sem repetir."""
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


def _intervalo_dos_periodos(periodos):
    """(primeiro dia, último dia) cobertos por uma lista de 'AAAA-MM' em ordem."""
    ano_ini, mes_ini = cat.parse_mes(periodos[0])
    ano_fim, mes_fim = cat.parse_mes(periodos[-1])
    if mes_fim == 12:
        fim = date(ano_fim + 1, 1, 1) - timedelta(days=1)
    else:
        fim = date(ano_fim, mes_fim + 1, 1) - timedelta(days=1)
    return date(ano_ini, mes_ini, 1), fim


def filtro_do_trimestre(periodos):
    """Fichas que pertencem a este trimestre. Achado do João, 29/10/2026 (contagem dupla): a
    janela deixa registrar uma entrega datada ANTES do mês do vencimento (ex. meta 4 do padrão,
    vence 31/12, janela desde setembro). Filtrar só por `periodo_avaliatorio` punha a nota no
    trimestre do mês do relatório e deixava o vencimento sem ficha — que virava "Não entregue"
    com nota 0 no trimestre certo. Entrega com data conta pelo VENCIMENTO (`dt_prevista`, gravada
    na criação da ficha); sem data (sob demanda, processos da meta 7), pelo mês do relatório."""
    inicio, fim = _intervalo_dos_periodos(periodos)
    return (Q(dt_prevista__range=(inicio, fim))
            | Q(dt_prevista__isnull=True, periodo_avaliatorio__in=periodos))


def periodo_de_referencia(reg):
    """Mês ('AAAA-MM') que identifica a entrega de uma ficha no trimestre: o do vencimento
    (`dt_prevista`) quando a meta tem data; o do relatório quando não tem. Mesma régua de
    `filtro_do_trimestre`, e chave do Desconsiderar (`meta_nao_entregue_desconsiderada`)."""
    if reg.dt_prevista:
        return cat.mes_valor(reg.dt_prevista.year, reg.dt_prevista.month)
    return reg.periodo_avaliatorio


def _desconsideracoes(regiao_obj, periodos):
    """`{(meta_id, mês): meta_nao_entregue_desconsiderada}` do trimestre — rascunhos e confirmadas."""
    return {(d.meta_padrao_monitoramento_id, d.periodo_avaliatorio): d
            for d in meta_nao_entregue_desconsiderada.objects.filter(
                regiao=regiao_obj, periodo_avaliatorio__in=periodos)}


def desconsideracao_da_ficha(reg):
    return meta_nao_entregue_desconsiderada.objects.filter(
        meta_padrao_monitoramento=reg.meta_padrao_monitoramento, regiao=reg.regiao,
        periodo_avaliatorio=periodo_de_referencia(reg)).first()


def _metas_nao_entregues(regiao_obj, periodo_sel, grupo, periodos):
    """Fase 6, itens C/E (16-17/10/2026, refinado 19/10, 22/10 e 23/10/2026): entregas DATADAS
    devidas em algum mês deste período, sem registro Concluído pra aquele mês específico. Dois
    estados (reduzido de três em 23/10/2026 — ver nota abaixo):

    - **'sem_registro'**: o mês da entrega já chegou (`mes_disponivel`, abaixo) e não existe
      NENHUM `registro_entrega` com `situacao_execucao` preenchida — rótulo "Em branco/Sem
      Registro", nota 0, pílula cinza — provisório (a ATI pode preencher e enviar antes do prazo
      contratual do trimestre; a nota recalcula na próxima vez que a página carregar).
    - **'nao_entregue'**: existe rascunho (`situacao_execucao` preenchida) mas não Concluído, OU o
      prazo contratual do trimestre inteiro já passou — sempre nota 0, rótulo "Não entregue". A
      flag `definitivo` distingue os dois: `False` enquanto o trimestre ainda está aberto (pílula
      CINZA — é provisório, vira nota real sozinho se a meta for concluída antes do prazo
      contratual, sem tratamento especial, só sai desta lista); `True` só depois que o prazo
      CONTRATUAL do trimestre inteiro (`cat.prazo_limite_ati`) também já passou — aí sim é
      oficial, PERMANENTE (trava a nota em 0 pra sempre neste trimestre, mesmo com entrega tardia
      depois — item E; pílula VERMELHA) e elegível pra "Desconsiderar" pela CAMF (item F — só
      quando `definitivo=True`, nunca antes).

    23/10/2026, achado do João: a situação **'pendente'** (rascunho existe, só não concluiu a
    tempo) deixou de existir como rótulo próprio — ela representava a MESMA coisa que "Não
    Entregue" pro efeito prático (nota 0), só não estava sendo tratada assim. A palavra "Pendente"
    fica reservada exclusivamente pro status de REVISÃO da CAMF (`registro.status`, item G da Fase
    8b) — um conceito totalmente diferente, que só existe pra meta já Concluída e enviada.

    22/10/2026: 'nao_entregue'/'sem_registro' exigem um registro com `situacao_execucao` REALMENTE
    preenchida (não só "existe uma linha") — uma ficha esvaziada (`_limpar_conteudo_preenchido`)
    mantém a linha no banco só com os campos em branco, e isso não é "ainda em andamento", é "sem
    registro de novo". O `registro` devolvido no dict prefere o de carry-over (resolução tardia,
    Fase 4 redesenhada) sobre o rascunho nativo, via `_registro_carryover` — mesma função que
    `relatorio.py` usa pro link "Registrar" do panorama, pra abrir sempre o lugar certo.

    23/10/2026: passa a listar TODA entrega do período, do mês que já chegou ou não. "Disponível"
    é por MÊS (`mes_disponivel`), igual `cat.meses_disponiveis` já usa pro seletor do panorama — o
    mês libera inteiro assim que começa (ex. outubro já é preenchível desde 1/10, mesmo a entrega
    vencendo só dia 31), não dia a dia. Uma entrega de um mês que ainda NEM COMEÇOU sempre entra
    como 'sem_registro' e `disponivel=False` (quem chama trava o link/clique), A MENOS que a ATI já
    tenha criado algum registro pra ela mesmo assim — nesse caso `disponivel=True`, porque já
    existe o que reabrir. Cada item também devolve `data_prevista` (a data exata da entrega, não
    só o mês) — usado pela coluna "Prazo" do quadro."""
    from portal.relatorio import _registro_carryover
    fim_periodo = cat.intervalo_do_periodo(periodo_sel, grupo)[1]
    limite_trimestre = cat.prazo_limite_ati(fim_periodo, grupo)
    hoje = timezone.now().date()
    trimestre_fechado = hoje > limite_trimestre
    # 03/11/2026: a linha desconsiderada continua na lista — `_notas_do_trimestre` marca e tira
    # da média. Aqui só importa para o par 7 ↔ 17/14 (meta concluída desconsiderada não cobra a outra).
    desconsideradas = {chave for chave, d in _desconsideracoes(regiao_obj, periodos).items() if d.confirmada_em}
    # 03/11/2026 (achado do João): entrega de mês que ainda não chegou, mas cuja JANELA já está
    # aberta no mês corrente — a tabela de fichas já deixa registrar ("Vence em 31/12"); o quadro
    # não pode dizer "Disponível a partir de dezembro". Mesma régua: `cat.prazos_do_mes`.
    mes_corrente = cat.mes_valor(hoje.year, hoje.month)
    abertas_agora = {p.pk for p in cat.prazos_do_mes(hoje.year, hoje.month, grupo, regiao_obj)}
    resultado = []
    for p_valor in periodos:
        ano, mes = cat.parse_mes(p_valor)
        # 29/10/2026, decisão do João: mês do sistema legado (antes de `cat.PRIMEIRO_MES_SISTEMA`,
        # ex. ago/set no trimestre de teste da R1/R2) não gera linha nenhuma — a ATI não tem como
        # registrar esses meses aqui, e depois do prazo virariam "Não entregue" com nota 0.
        if cat.mes_antes_do_sistema(ano, mes, grupo):
            continue
        # 23/10/2026, correção do João: "disponível" é por MÊS (mesma régua de
        # `cat.meses_disponiveis` — o mês libera inteiro assim que começa, não dia a dia), não pelo
        # dia exato do prazo. Meta com vencimento 31/10 já é preenchível desde 1/10 — o panorama já
        # deixa a ficha clicável o mês inteiro; o quadro não pode dizer o contrário.
        mes_disponivel = (ano, mes) <= (hoje.year, hoje.month)
        entregas = (meta_prazo.objects
                   .filter(meta_padrao_monitoramento__grupo_plano_trabalho=grupo,
                           data_prevista__year=ano, data_prevista__month=mes)
                   .select_related('meta_padrao_monitoramento'))
        for mp in entregas:
            if cat.cumprida_no_legado(mp, regiao_obj):
                continue   # entregue no sistema legado (29/10/2026) — ver cat.ENTREGAS_CUMPRIDAS_NO_LEGADO
            meta = mp.meta_padrao_monitoramento
            registros_do_periodo = list(registro_entrega.objects.filter(
                meta_padrao_monitoramento=meta, regiao=regiao_obj, periodo_avaliatorio=p_valor))
            if any(r.situacao_execucao == 'concluida' for r in registros_do_periodo):
                continue  # já tem registro Concluído — vira linha 'registro' normal, não aqui
            # 29/10/2026: concluída ANTES do mês do vencimento (outro `periodo_avaliatorio`, mesma
            # entrega pela `dt_prevista`) também cumpre — ver `filtro_do_trimestre`.
            if registro_entrega.objects.filter(
                    meta_padrao_monitoramento=meta, regiao=regiao_obj, dt_prevista=mp.data_prevista,
                    situacao_execucao='concluida').exists():
                continue
            tem_rascunho_real = any(r.situacao_execucao for r in registros_do_periodo)
            # 23/10/2026, achado do João: "Pendente" (rascunho existe, mas não concluiu a tempo)
            # é a MESMA coisa que "Não Entregue" pro efeito prático (nota 0) — a palavra "Pendente"
            # fica reservada só pro status de REVISÃO da CAMF (`registro.status`, item G), que é um
            # conceito totalmente diferente (esse só existe pra meta já Concluída/enviada). Aqui
            # 'pendente' deixa de existir como situação própria — vira 'nao_entregue', com
            # `definitivo` distinguindo visual/ação: provisório (trimestre ainda aberto — pílula
            # cinza, sem "Desconsiderar", pode virar nota real a qualquer momento se for concluída)
            # vs definitivo (prazo contratual já vencido — pílula vermelha, trava pra sempre,
            # elegível pra "Desconsiderar").
            definitivo = False
            if not mes_disponivel:
                situacao = 'sem_registro'  # mês ainda nem começou — só prévia informativa
            elif trimestre_fechado:
                situacao = 'nao_entregue'
                definitivo = True
            elif tem_rascunho_real:
                situacao = 'nao_entregue'
            else:
                situacao = 'sem_registro'
            registro_exibido = (_registro_carryover(registros_do_periodo)
                                or (registros_do_periodo[0] if registros_do_periodo else None))
            janela_aberta = not mes_disponivel and mp.pk in abertas_agora
            if janela_aberta and registro_exibido is None:
                # ficha da mesma entrega aberta num mês anterior da janela (ex. "Em andamento" em
                # novembro para a entrega de 31/12) — a mais recente.
                registro_exibido = (registro_entrega.objects
                                    .filter(meta_padrao_monitoramento=meta, regiao=regiao_obj,
                                            dt_prevista=mp.data_prevista, situacao_execucao__isnull=False)
                                    .exclude(situacao_execucao='').order_by('-periodo_avaliatorio').first())
            resultado.append({'meta': meta, 'periodo': p_valor, 'situacao': situacao,
                              'definitivo': definitivo, 'registro': registro_exibido,
                              'disponivel': mes_disponivel or bool(registros_do_periodo),
                              'data_prevista': mp.data_prevista,
                              'janela_aberta': janela_aberta, 'mes_registro': mes_corrente if janela_aberta else None})
    resultado.extend(_pares_complementares_pendentes(regiao_obj, grupo, periodos, trimestre_fechado,
                                                     desconsideradas))
    return resultado


def _pares_complementares_pendentes(regiao_obj, grupo, periodos, trimestre_fechado, desconsideradas):
    """Metas complementares sem data (decisão do João, 29/10/2026): a meta 7 e a 17 (padrão) / 14
    (R1/R2) andam juntas nos processos decisórios 1 a 3 — o par vem de `sugere_processo_de` e os
    processos, dos rótulos da meta complementar (Plano Participativo e Assembleia Final ficam de
    fora). Se uma das duas foi concluída no trimestre num processo e a outra não, a outra entra
    como "Não entregue", nos dois sentidos, com a mesma régua das metas com data: sem ficha =
    "Em branco" enquanto o trimestre está aberto; ficha não concluída = nota 0 provisória; prazo
    contratual vencido = 0 definitivo."""
    from camf.models import meta_padrao_monitoramento
    resultado = []
    for comp in (meta_padrao_monitoramento.objects
                 .filter(grupo_plano_trabalho=grupo, sugere_processo_de__isnull=False)
                 .select_related('sugere_processo_de')):
        base = comp.sugere_processo_de
        rotulos = dict(meta_prazo.objects.filter(meta_padrao_monitoramento=comp, rotulo__isnull=False)
                       .values_list('n_entrega', 'rotulo'))
        for concluida, cobrada in ((base, comp), (comp, base)):
            for n, rotulo in sorted(rotulos.items()):
                # 03/11/2026: concluída e desconsiderada pela CAMF não cobra a outra meta do par.
                feita = next((r for r in registro_entrega.objects
                              .filter(meta_padrao_monitoramento=concluida, regiao=regiao_obj, n_entrega=n,
                                      situacao_execucao='concluida', periodo_avaliatorio__in=periodos)
                              .order_by('periodo_avaliatorio')
                              if (concluida.id, periodo_de_referencia(r)) not in desconsideradas), None)
                if feita is None:
                    continue
                fichas = list(registro_entrega.objects.filter(
                    meta_padrao_monitoramento=cobrada, regiao=regiao_obj, n_entrega=n,
                    periodo_avaliatorio__in=periodos))
                if any(r.situacao_execucao == 'concluida' for r in fichas):
                    continue
                periodo = feita.periodo_avaliatorio
                if trimestre_fechado:
                    situacao, definitivo = 'nao_entregue', True
                elif any(r.situacao_execucao for r in fichas):
                    situacao, definitivo = 'nao_entregue', False
                else:
                    situacao, definitivo = 'sem_registro', False
                resultado.append({
                    'meta': cobrada, 'periodo': periodo, 'situacao': situacao, 'definitivo': definitivo,
                    'registro': fichas[0] if fichas else None, 'disponivel': True, 'data_prevista': None,
                    'observacao': f'Complementar à meta {concluida.codigo}, concluída no processo {rotulo}'})
    return resultado


def _notas_do_trimestre(regiao_obj, periodo_sel, grupo, periodos):
    """Nota Item × Peso → Resultado por Plano de Trabalho. Fase 6 (16-17/10/2026): inclui as
    linhas sintéticas "Metas Não Entregues" (nota 0, item C) e aplica a trava definitiva do item
    E — entrega registrada DEPOIS do prazo_limite_ati do período contribui 0 na soma, não o
    nota_item real, mesmo que tenha sido concluída e revisada (o registro em si não é alterado,
    isso é só leitura/agregação).

    23/10/2026: as linhas 'registro' e 'nao_entregue' viram uma lista ÚNICA por bloco, ordenada
    numericamente pelo código da meta (`_chave_codigo`, mesma função do panorama — "2" antes de
    "11"), com a data prevista como critério de desempate — uma meta mensal (ex. a 4) aparece em
    sequência cronológica, não espalhada em dois grupos separados (achado do João, 23/10/2026).
    Entregas de mês que ainda nem começou (`disponivel=False`, vindas de `_metas_nao_entregues`)
    entram na lista mas ficam fora da média (nota None) — só são preview informativo."""
    from portal.relatorio import _chave_codigo
    fim_periodo = cat.intervalo_do_periodo(periodo_sel, grupo)[1]
    limite = cat.prazo_limite_ati(fim_periodo, grupo)
    registros = (registro_entrega.objects
                .filter(filtro_do_trimestre(periodos), regiao=regiao_obj, situacao_execucao='concluida')
                .select_related('meta_padrao_monitoramento'))
    nao_entregues = _metas_nao_entregues(regiao_obj, periodo_sel, grupo, periodos)
    desconsideracoes = _desconsideracoes(regiao_obj, periodos)

    def _marcar_desconsideracao(linha, chave, ficha):
        """03/11/2026: `desconsideracao` (rascunho ou confirmada) vai para a tela da CAMF;
        `desconsiderada` (só confirmada) tira a linha da média — nota e peso."""
        d = desconsideracoes.get(chave)
        linha['desc_meta_id'], linha['desc_periodo'], linha['desc_ficha'] = chave[0], chave[1], ficha
        linha['desconsideracao'] = d
        linha['desconsiderada'] = bool(d and d.confirmada_em)
        if linha['desconsiderada']:
            linha['nota_contribuicao'] = linha['nota_contribuicao_sem_pesquisa'] = None

    blocos = {'anexo_i1': [], 'participacao_informada': []}
    for reg in registros:
        atrasada_demais = bool(reg.dt_entrega) and reg.dt_entrega > limite
        linha = {'tipo': 'registro', 'reg': reg, 'atrasada_demais': atrasada_demais,
                 'peso': reg.meta_padrao_monitoramento.peso,
                 'nota_contribuicao': Decimal('0') if atrasada_demais else reg.nota_item,
                 'nota_contribuicao_sem_pesquisa': Decimal('0') if atrasada_demais else reg.nota_item_sem_pesquisa,
                 '_ordem': (_chave_codigo(reg.meta_padrao_monitoramento.codigo), reg.dt_prevista or date.min)}
        _marcar_desconsideracao(linha, (reg.meta_padrao_monitoramento_id, periodo_de_referencia(reg)), reg)
        blocos['participacao_informada' if _eh_pi(reg.meta_padrao_monitoramento) else 'anexo_i1'].append(linha)
    for ne in nao_entregues:
        # 23/10/2026, corrigido no mesmo dia: só 'nao_entregue' (rascunho existe mas não concluiu,
        # ou prazo contratual já vencido) conta nota 0 — 'sem_registro' (mês já disponível mas
        # NENHUM registro ainda, ou mês futuro) mostra "-" (None), igual sempre foi no painel
        # principal. Nota 0 é reservada pro estado realmente "Não Entregue".
        nota = Decimal('0') if ne['situacao'] == 'nao_entregue' else None
        linha = {'tipo': 'nao_entregue', 'situacao': ne['situacao'], 'definitivo': ne['definitivo'],
                 'meta': ne['meta'], 'periodo': ne['periodo'], 'regiao': regiao_obj, 'registro': ne['registro'],
                 'peso': ne['meta'].peso, 'disponivel': ne['disponivel'], 'data_prevista': ne['data_prevista'],
                 'observacao': ne.get('observacao', ''),
                 'janela_aberta': ne.get('janela_aberta', False), 'mes_registro': ne.get('mes_registro'),
                 'nota_contribuicao': nota, 'nota_contribuicao_sem_pesquisa': nota,
                 '_ordem': (_chave_codigo(ne['meta'].codigo), ne['data_prevista'] or date.min)}
        _marcar_desconsideracao(linha, (ne['meta'].id, ne['periodo']), ne['registro'])
        blocos['participacao_informada' if _eh_pi(ne['meta']) else 'anexo_i1'].append(linha)

    for linhas in blocos.values():
        linhas.sort(key=lambda l: l['_ordem'])
        for l in linhas:
            del l['_ordem']

    def _media_ponderada(linhas, campo):
        validas = [l for l in linhas if l[campo] is not None]
        soma_peso = sum(l['peso'] for l in validas)
        soma_ponderada = sum(l['peso'] * l[campo] for l in validas)
        return soma_ponderada / soma_peso if soma_peso else None

    resultados, resultados_sem_pesquisa = {}, {}
    for chave, linhas in blocos.items():
        resultados[chave] = _media_ponderada(linhas, 'nota_contribuicao')
        resultados_sem_pesquisa[chave] = _media_ponderada(linhas, 'nota_contribuicao_sem_pesquisa')
    return blocos, resultados, resultados_sem_pesquisa


def _entregas_atrasadas_fora_do_trimestre(regiao_obj, grupo, periodos):
    """Fase 6, item E ("Pedido novo do João", 16/10, precisado 17/10/2026) — uma entrega
    Concluída cujo `periodo_avaliatorio` (mês ORIGINAL da obrigação) e cujo `dt_entrega` (mês real
    da entrega) caem em TRIMESTRES DIFERENTES: nunca conta pra nota de nenhum dos dois (o filtro já
    é por `periodo_avaliatorio__in=periodos`, então isso já "não conta" de graça — ver
    `_notas_do_trimestre`) — mas precisa aparecer, só pra contexto/transparência, numa lista
    PRÓPRIA, nos DOIS trimestres: no original (mostrando que foi resolvida tardiamente, mesmo sem
    mudar o 0 que já está em "Não Entregue" lá) e no trimestre em que a entrega de fato aconteceu
    (mostrando que chegou aqui mas não conta pra nota DESTE trimestre).

    29/10/2026 (contagem dupla): o mês de referência de uma entrega com data é o do VENCIMENTO
    (`dt_prevista`), não o do relatório — mesma régua de `filtro_do_trimestre`. Concluída ANTES do
    trimestre do vencimento aparece aqui como 'antecipada' no trimestre em que foi entregue (conta
    no do vencimento); no trimestre do vencimento ela é uma linha normal, não entra nesta lista."""
    inicio, fim = _intervalo_dos_periodos(periodos)
    candidatos = (registro_entrega.objects
                 .filter(Q(periodo_avaliatorio__in=periodos) | Q(dt_entrega__range=(inicio, fim))
                         | Q(dt_prevista__range=(inicio, fim)),
                         regiao=regiao_obj, situacao_execucao='concluida', dt_entrega__isnull=False)
                 .exclude(periodo_avaliatorio__isnull=True)
                 .select_related('meta_padrao_monitoramento'))
    blocos = {'anexo_i1': [], 'participacao_informada': []}
    for reg in candidatos:
        mes_entrega_valor = cat.mes_valor(reg.dt_entrega.year, reg.dt_entrega.month)
        mes_referencia = (cat.mes_valor(reg.dt_prevista.year, reg.dt_prevista.month)
                          if reg.dt_prevista else reg.periodo_avaliatorio)
        original_no_trimestre = mes_referencia in periodos
        entrega_no_trimestre = mes_entrega_valor in periodos
        if original_no_trimestre and not entrega_no_trimestre:
            if reg.dt_entrega < inicio:
                continue  # antecipada vinda de trimestre anterior: aqui conta como linha normal
            linha = {'reg': reg, 'motivo': 'entregue_tarde', 'mes_entrega_real': mes_entrega_valor}
        elif entrega_no_trimestre and not original_no_trimestre:
            if mes_referencia > periodos[-1]:
                linha = {'reg': reg, 'motivo': 'antecipada'}
            else:
                linha = {'reg': reg, 'motivo': 'de_trimestre_anterior'}
        else:
            continue  # os dois dentro (caso normal) ou os dois fora (não é deste trimestre)
        blocos['participacao_informada' if _eh_pi(reg.meta_padrao_monitoramento) else 'anexo_i1'].append(linha)
    return blocos


@login_required(login_url='portal:login')
def revisao_desconsiderar_view(request):
    """Desconsiderar na nota (Fase 6, item F; geral desde 03/11/2026, decisão do João) — a CAMF
    tira uma entrega do cálculo do trimestre, com justificativa obrigatória: a meta sai INTEIRA
    da média (nem o peso entra). Vale para qualquer linha, com ou sem ficha. `acao`:
    'rascunho' (grava, ainda conta), 'confirmar' (passa a valer e a ATI vê), 'cancelar' (apaga o
    rascunho) e 'reconsiderar' (apaga a confirmada, a linha volta a contar). Pela Avaliação da
    Meta o rascunho nasce junto da revisão e é confirmado na devolução (`revisao_devolver_view`)."""
    _exigir_staff(request)
    if request.method != 'POST':
        return redirect('portal:revisao_consolidado')
    regiao_sel_id = request.POST.get('regiao')
    periodo_sel = request.POST.get('periodo')
    periodo_meta = request.POST.get('periodo_meta')
    acao = request.POST.get('acao') or 'rascunho'
    volta = f"{reverse('portal:revisao_consolidado')}?regiao={regiao_sel_id}&periodo={periodo_sel}"
    reg_obj = get_object_or_404(regiao, pk=regiao_sel_id)
    from camf.models import meta_padrao_monitoramento
    meta_obj = get_object_or_404(meta_padrao_monitoramento, pk=request.POST.get('meta_id'))
    chave = {'meta_padrao_monitoramento': meta_obj, 'regiao': reg_obj, 'periodo_avaliatorio': periodo_meta}
    existente = meta_nao_entregue_desconsiderada.objects.filter(**chave).first()
    rotulo = f'Meta {meta_obj.codigo} ({periodo_meta})'

    if acao == 'rascunho':
        justificativa = (request.POST.get('justificativa') or '').strip()
        if not justificativa:
            messages.error(request, 'Escreva uma justificativa antes de desconsiderar.')
            return redirect(volta)
        ficha = registro_entrega.objects.filter(
            pk=request.POST.get('registro_id') or None, regiao=reg_obj, meta_padrao_monitoramento=meta_obj).first()
        meta_nao_entregue_desconsiderada.objects.update_or_create(
            **chave, defaults={'justificativa': justificativa, 'usuario': request.user,
                               'registro_entrega': ficha or (existente.registro_entrega if existente else None)})
        if existente and existente.confirmada_em:
            messages.success(request, f'{rotulo}: justificativa atualizada.')
        else:
            messages.success(request, f'{rotulo}: desconsideração salva como rascunho — ainda conta na nota. '
                                      'Confirme para passar a valer.')
    elif acao == 'confirmar' and existente and not existente.confirmada_em:
        existente.confirmada_em, existente.confirmada_por = timezone.now(), request.user
        existente.save(update_fields=['confirmada_em', 'confirmada_por'])
        messages.success(request, f'{rotulo} desconsiderada da nota deste trimestre.')
    elif acao in ('cancelar', 'reconsiderar') and existente:
        existente.delete()
        messages.success(request, f'{rotulo}: volta a contar na nota deste trimestre.')
    return redirect(volta)


def _pesquisa_por_mes(regiao_obj, trimestre_label):
    """`{tipo_plano: [{'mes', 'display', 'nota', 'respostas'}, ...]}` — um item por mês do
    trimestre (calendário do grupo da região), com o que a CAMF já digitou (29/10/2026)."""
    grupo = regiao_obj.grupo_plano_trabalho
    meses = _periodos_do_label(trimestre_label, grupo)
    salvos = {(n.tipo_plano, n.mes): n for n in nota_pesquisa_satisfacao.objects.filter(
        regiao=regiao_obj, mes__in=meses)}
    resultado = {}
    for tipo in ('anexo_i1', 'participacao_informada'):
        resultado[tipo] = []
        for mes in meses:
            n = salvos.get((tipo, mes))
            resultado[tipo].append({'mes': mes, 'display': cat.mes_display(*cat.parse_mes(mes)),
                                    'nota': n.nota if n else None,
                                    'respostas': n.respostas_validas if n else None})
    return resultado


def _nota_pesquisa_do_trimestre(regiao_obj, trimestre_label):
    """`{tipo_plano: Decimal}` — MÉDIA dos meses do trimestre que têm nota da Pesquisa de
    Satisfação (item 11; por mês desde 29/10/2026 — mês sem respostas fica fora da média). Tipo
    ausente = nenhum mês preenchido ainda."""
    medias = {}
    for tipo, meses in _pesquisa_por_mes(regiao_obj, trimestre_label).items():
        notas = [m['nota'] for m in meses if m['nota'] is not None]
        if notas:
            medias[tipo] = sum(notas) / len(notas)
    return medias


def _contribuicao_pesquisa(media):
    """Média da pesquisa × 0,15 — o que ela soma na Nota Final com Pesquisa (até 1,5 ponto)."""
    return None if media is None else media * Decimal('0.15')


@login_required(login_url='portal:login')
def revisao_consolidado_view(request):
    _exigir_staff(request)
    if request.method == 'POST':
        # Item 11 (27/10/2026): nota manual da Pesquisa de Satisfação, por Plano de Trabalho
        # (região × tipo_plano) × trimestre — mesma chave que o painel já usa pra agrupar.
        regiao_id_post = request.POST.get('regiao')
        periodo_post = request.POST.get('periodo')
        tipo_plano_post = request.POST.get('tipo_plano')
        reg_post = regiao.objects.filter(id=regiao_id_post).first()
        erro = None
        valores = {}
        if not reg_post or not periodo_post or tipo_plano_post not in ('anexo_i1', 'participacao_informada'):
            erro = 'Dados inválidos — recarregue a página e tente de novo.'
        else:
            # 29/10/2026: uma nota (e, opcional, o nº de respostas) por mês do trimestre. Nota vazia
            # = mês sem respostas, fora da média; mês todo vazio = apaga o que havia.
            for mes in _periodos_do_label(periodo_post, reg_post.grupo_plano_trabalho):
                bruto = (request.POST.get(f'nota_{mes}') or '').strip().replace(',', '.')
                resp = (request.POST.get(f'respostas_{mes}') or '').strip()
                try:
                    nota_valor = Decimal(bruto) if bruto else None
                except InvalidOperation:
                    erro = f'Nota inválida em {mes} — use um número de 0 a 10.'
                    break
                if nota_valor is not None and not (0 <= nota_valor <= 10):
                    erro = 'A nota da Pesquisa de Satisfação deve estar entre 0 e 10.'
                    break
                if resp and not resp.isdigit():
                    erro = f'Respostas válidas em {mes}: use um número inteiro.'
                    break
                valores[mes] = (nota_valor, int(resp) if resp else None)
        if erro:
            messages.error(request, erro)
        else:
            for mes, (nota_valor, respostas) in valores.items():
                if nota_valor is None and respostas is None:
                    nota_pesquisa_satisfacao.objects.filter(
                        regiao=reg_post, tipo_plano=tipo_plano_post, mes=mes).delete()
                else:
                    nota_pesquisa_satisfacao.objects.update_or_create(
                        regiao=reg_post, tipo_plano=tipo_plano_post, mes=mes,
                        defaults={'nota': nota_valor, 'respostas_validas': respostas, 'usuario': request.user})
            messages.success(request, 'Notas da Pesquisa de Satisfação salvas.')
        return redirect(f"{reverse('portal:revisao_consolidado')}?regiao={regiao_id_post}&periodo={periodo_post}")

    regioes = regiao.objects.filter(instituicao_regiao__dt_fim__isnull=True).distinct().order_by('codigo')
    regiao_sel_id = request.GET.get('regiao') or (regioes.first().id if regioes else None)
    reg_obj = regioes.filter(id=regiao_sel_id).first()
    grupo = reg_obj.grupo_plano_trabalho if reg_obj else 'padrao'
    trimestres = _trimestres_disponiveis(grupo)
    periodo_sel = request.GET.get('periodo') or (trimestres[0] if trimestres else None)

    periodos = _periodos_do_label(periodo_sel, grupo) if periodo_sel else []
    if reg_obj and periodo_sel:
        blocos, resultados, resultados_sem_pesquisa = _notas_do_trimestre(reg_obj, periodo_sel, grupo, periodos)
        atrasadas = _entregas_atrasadas_fora_do_trimestre(reg_obj, grupo, periodos)
        pesquisa = _nota_pesquisa_do_trimestre(reg_obj, periodo_sel)
        pesquisa_meses = _pesquisa_por_mes(reg_obj, periodo_sel)
    else:
        blocos, resultados, resultados_sem_pesquisa = {}, {}, {}
        atrasadas, pesquisa, pesquisa_meses = {}, {}, {}

    def _resultado_com_pesquisa(chave):
        # Item 11: a nota do item "com pesquisa" (nota_item, teto 8,5) já reserva peso 0,15 pra
        # pesquisa sem preenchê-lo (`pesos()`) — soma linear é exata porque o peso é o mesmo em
        # toda linha do bloco, então dá pra somar depois da média ponderada em vez de refazer o
        # cálculo linha a linha (ver achado em `camf/models.py:nota_pesquisa_satisfacao`).
        r, p = resultados.get(chave), pesquisa.get(chave)
        if r is None or p is None:
            return None
        return r + p * Decimal('0.15')

    blocos_view = [
        {'rotulo': 'Anexo I.1', 'chave': 'anexo_i1', 'linhas': blocos.get('anexo_i1', []),
         'resultado': resultados.get('anexo_i1'), 'resultado_sem_pesquisa': resultados_sem_pesquisa.get('anexo_i1'),
         'resultado_com_pesquisa': _resultado_com_pesquisa('anexo_i1'),
         'pesquisa_nota': pesquisa.get('anexo_i1'), 'pesquisa_meses': pesquisa_meses.get('anexo_i1', []),
         'pesquisa_contribuicao': _contribuicao_pesquisa(pesquisa.get('anexo_i1')),
         'atrasadas': atrasadas.get('anexo_i1', [])},
        {'rotulo': 'Participação Informada', 'chave': 'participacao_informada',
         'linhas': blocos.get('participacao_informada', []),
         'resultado': resultados.get('participacao_informada'),
         'resultado_sem_pesquisa': resultados_sem_pesquisa.get('participacao_informada'),
         'resultado_com_pesquisa': _resultado_com_pesquisa('participacao_informada'),
         'pesquisa_nota': pesquisa.get('participacao_informada'),
         'pesquisa_meses': pesquisa_meses.get('participacao_informada', []),
         'pesquisa_contribuicao': _contribuicao_pesquisa(pesquisa.get('participacao_informada')),
         'atrasadas': atrasadas.get('participacao_informada', [])},
    ]
    trimestre_fim = cat.intervalo_do_periodo(periodo_sel, grupo)[1] if periodo_sel else None
    prazo_limite = cat.prazo_limite_ati(trimestre_fim, grupo) if trimestre_fim else None

    return render(request, 'portal/revisao_consolidado.html', {
        'pagina_ativa': 'revisao',
        'regioes': regioes, 'regiao_sel': reg_obj, 'trimestres': trimestres, 'periodo_sel': periodo_sel,
        'trimestre_de_teste': bool(periodo_sel) and cat.trimestre_de_teste(grupo, periodo_sel),
        'blocos_view': blocos_view,
        'trimestre_fim': trimestre_fim, 'prazo_limite_ati': prazo_limite,
        'avisos_par': _avisos_par(grupo) if reg_obj else {},
    })


def _avisos_par(grupo):
    """`{meta_id: código da outra meta do par 7 ↔ 17/14}` — alerta da CAMF ao desconsiderar
    (pedido do João, 03/11/2026): concluída e desconsiderada, a meta deixa de cobrar a outra."""
    from portal.relatorio import _avisos_sem_data
    return {mid: a['par'] for mid, a in _avisos_sem_data(grupo).items() if a['par']}
