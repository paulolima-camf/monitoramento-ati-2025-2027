# -*- coding: utf-8 -*-
"""Revisão de vínculo do espaço participativo (CAMF) — 08/10/2026 (ver demandas.md).

Desde a adoção do "Novo Modelo Planilha Espaços Participativos", a ATI pode enviar um espaço sem
plano/atividade (viram texto livre — `plano_bruto`/`atividade_bruta`). Esta tela lista o que ficou
PENDENTE de vínculo e deixa a CAMF: (1) clicar "Vincular automaticamente" — roda a heurística de
`espaco_servico.vincular_automaticamente()`, que tenta sozinha e nunca falha, só relata o que não
conseguiu; (2) vincular à mão quando a automática não resolve. Nunca roda sozinha no upload —
decisão explícita do Paulo: só dispara quando alguém da CAMF clica.
"""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render

from ati_camf.models import instituicao, instituicao_regiao
from ati_orc.models import atividade as m_atividade
from ati_acomp.models import (espaco_participativo, espaco_participativo_atividade)

from . import espaco_servico as servico
from .preenchimento import _exigir_staff


def _instituicao_do_espaco(esp):
    vinc = (instituicao_regiao.objects.filter(regiao_id=esp.regiao_id, dt_fim__isnull=True)
            .select_related('instituicao').first())
    return vinc.instituicao if vinc else None


def _pendentes():
    return (espaco_participativo.objects.filter(atividade__isnull=True)
            .select_related('regiao', 'categoria_espaco_participativo').order_by('-dt_criacao'))


@login_required(login_url='portal:login')
def revisao_espaco_lista_view(request):
    _exigir_staff(request)
    qs = _pendentes()

    ati_sel = request.GET.get('ati', '')
    linhas = []
    for esp in qs:
        inst = _instituicao_do_espaco(esp)
        if ati_sel and (inst is None or inst.nome.lower() != ati_sel.lower()):
            continue
        linhas.append({'esp': esp, 'inst': inst})

    atis = instituicao.objects.filter(instituicao_regiao__dt_fim__isnull=True).distinct().order_by('nome')
    return render(request, 'portal/revisao_espaco_lista.html', {
        'pagina_ativa': 'revisao_espaco',
        'linhas': linhas, 'total': len(linhas), 'atis': atis, 'ati_sel': ati_sel,
    })


@login_required(login_url='portal:login')
def revisao_espaco_detalhe_view(request, pk):
    _exigir_staff(request)
    esp = get_object_or_404(espaco_participativo, pk=pk)
    inst = _instituicao_do_espaco(esp)

    if request.method == 'POST':
        acao = request.POST.get('acao')
        if acao == 'auto':
            resultado = servico.vincular_automaticamente(esp)
            for msg in resultado['mensagens']:
                (messages.success if resultado['atividade_vinculada'] else messages.warning)(request, msg)
            return redirect('portal:revisao_espaco_detalhe', pk=pk)
        elif acao == 'manual':
            atv_id = request.POST.get('atividade')
            if inst is not None and atv_id:
                alvo = m_atividade.objects.filter(plano__instituicao=inst, id=atv_id).first()
                if alvo is not None:
                    esp.atividade = alvo
                    esp.plano_bruto = None
                    esp.atividade_bruta = None
                    esp.save()
            secundarias_ids = {int(x) for x in request.POST.getlist('secundarias') if x.isdigit()}
            if inst is not None and secundarias_ids:
                validas = m_atividade.objects.filter(plano__instituicao=inst, id__in=secundarias_ids)
                for alvo in validas:
                    if esp.atividade_id is None or alvo.id != esp.atividade_id:
                        espaco_participativo_atividade.objects.get_or_create(
                            espaco_participativo=esp, atividade=alvo)
                esp.atividades_secundarias_bruto = None
                esp.save()
            messages.success(request, 'Vínculo manual salvo.')
            return redirect('portal:revisao_espaco')

    atividades_inst = (m_atividade.objects.filter(plano__instituicao=inst).select_related('plano')
                       .order_by('plano__nome', 'codigo') if inst else m_atividade.objects.none())
    secundarias_atuais = list(espaco_participativo_atividade.objects
                              .filter(espaco_participativo=esp).values_list('atividade_id', flat=True))

    return render(request, 'portal/revisao_espaco_detalhe.html', {
        'pagina_ativa': 'revisao_espaco',
        'esp': esp, 'instituicao': inst, 'atividades_inst': atividades_inst,
        'secundarias_atuais': secundarias_atuais,
    })
