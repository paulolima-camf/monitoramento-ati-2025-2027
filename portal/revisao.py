# -*- coding: utf-8 -*-
"""Módulo de Revisão (CAMF) do relatório mensal — Fase 1, 08/10/2026 (ver demandas.md).

A CAMF lista os relatórios mensais ENVIADOS pelas ATIs (`registro_entrega.enviado_em` não nulo),
abre o detalhe de qualquer um (de qualquer ATI — `portal/arquivos.py:servir_arquivo` já libera
`is_staff`/grupo CAMF pra qualquer evidência, nenhuma mudança necessária lá) e registra um
veredito: `status` (validado/incompleto/rejeitado) + `comentario`. Marcar como "incompleto" zera
`enviado_em` — como `relatorio.py:relatorio_editar_view` já trava a edição só por esse campo, a ATI
recupera a edição automaticamente, sem precisar de "janela de complementação" nem campo novo.

Zero tabela nova nesta fase: reaproveita `registro_entrega.status` e `.comentario`, que já existiam
e não eram usados por nenhuma tela até hoje. A trilha de auditoria completa (quem revisou o quê,
toda vez) é a Fase 2 — schema novo, fica para depois do aval do Paulo.

SÓ LEITURA quanto aos dados da ATI: a única escrita que esta tela faz é o veredito de revisão.
"""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render

from ati_camf.models import instituicao, instituicao_regiao
from camf.models import registro_entrega, registro_entrega_evidencia, registro_entrega_historico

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


@login_required(login_url='portal:login')
def revisao_lista_view(request):
    _exigir_staff(request)
    qs = _registros_enviados()

    status_sel = request.GET.get('status', '')
    if status_sel:
        qs = qs.filter(status=status_sel)

    ati_sel = request.GET.get('ati', '')
    periodo_sel = request.GET.get('periodo', '')
    if periodo_sel:
        qs = qs.filter(periodo_avaliatorio=periodo_sel)

    # Instituição não é FK direta do registro (sai da região) — filtra em Python, lista é pequena
    # (um relatório mensal por meta/região/mês, não por lançamento financeiro).
    linhas = []
    for reg in qs:
        inst = _instituicao_do_registro(reg)
        if ati_sel and (inst is None or inst.nome.lower() != ati_sel.lower()):
            continue
        linhas.append({'reg': reg, 'inst': inst})

    atis = instituicao.objects.filter(instituicao_regiao__dt_fim__isnull=True).distinct().order_by('nome')
    periodos = (_registros_enviados().values_list('periodo_avaliatorio', flat=True)
                .distinct().order_by('-periodo_avaliatorio'))

    pendentes = sum(1 for l in linhas if l['reg'].status == 'pendente')
    return render(request, 'portal/revisao_lista.html', {
        'pagina_ativa': 'revisao',
        'linhas': linhas, 'total': len(linhas), 'pendentes': pendentes,
        'atis': atis, 'periodos': periodos,
        'status_choices': registro_entrega._meta.get_field('status').choices,
        'status_sel': status_sel, 'ati_sel': ati_sel, 'periodo_sel': periodo_sel,
    })


# Vereditos que fazem sentido como ação humana de revisão — 'pendente' é o estado inicial (não se
# escolhe), 'cancelado'/'excluido_fonte' são ciclo de vida do dado, não veredito (Fase 0, demandas.md).
STATUS_REVISAO_ESCOLHIVEIS = ['validado', 'incompleto', 'rejeitado']


@login_required(login_url='portal:login')
def revisao_detalhe_view(request, pk):
    _exigir_staff(request)
    reg = get_object_or_404(registro_entrega.objects.select_related('meta_padrao_monitoramento', 'regiao'),
                             pk=pk, enviado_em__isnull=False)

    if request.method == 'POST':
        novo_status = request.POST.get('status')
        if novo_status not in STATUS_REVISAO_ESCOLHIVEIS:
            messages.error(request, 'Escolha um status de revisão válido.')
            return redirect('portal:revisao_detalhe', pk=pk)
        status_anterior = reg.status
        comentario = (request.POST.get('comentario') or '').strip() or None
        with transaction.atomic():
            reg.status = novo_status
            reg.comentario = comentario
            if novo_status == 'incompleto':
                reg.enviado_em = None
            reg.save()
            registro_entrega_historico.objects.create(
                registro_entrega=reg, tipo_evento='revisado', usuario=request.user,
                status_anterior=status_anterior, status_novo=novo_status, comentario=comentario)
        if novo_status == 'incompleto':
            messages.success(request, 'Marcado como incompleto — a edição voltou a ficar aberta para a ATI.')
            return redirect('portal:revisao')
        messages.success(request, 'Revisão registrada.')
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

    return render(request, 'portal/revisao_detalhe.html', {
        'pagina_ativa': 'revisao',
        'registro': reg, 'instituicao': inst, 'notas': notas,
        'criterios_info': criterios_info,
        'evidencias_produto_principal': [e for e in evidencias if e.tipo == 'produto_principal'],
        'evidencias_outras': [e for e in evidencias if e.tipo in ('relatorio', 'outro')],
        'status_choices': [(v, l) for v, l in registro_entrega._meta.get_field('status').choices
                           if v in STATUS_REVISAO_ESCOLHIVEIS],
        'historico': historico,
    })
