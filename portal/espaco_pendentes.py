# -*- coding: utf-8 -*-
"""Nomes pendentes do espaço participativo — só a TI (superusuário), decisão D2 de 24/11/2026.

Comunidade ou categoria que a ATI escreveu e que não está ligada a ela no catálogo fica gravada
como texto (`espaco_participativo_comunidade.nome_informado` / `espaco_participativo.categoria_informada`).
Aqui a TI escolhe o item do catálogo correspondente: isso resolve TODOS os espaços daquela ATI com
o mesmo nome e LIGA o item à ATI, para os próximos envios já casarem sozinhos.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, F
from django.http import Http404
from django.shortcuts import redirect, render

from ati_acomp.models import espaco_participativo, espaco_participativo_comunidade
from ati_camf.models import (categoria_espaco_participativo,
                             categoria_espaco_participativo_instituicao, instituicao)
from camf.models import comunidade, comunidade_instituicao

from .views import escopo_do_usuario, instituicoes_do_usuario


def _comunidades_pendentes():
    return list(espaco_participativo_comunidade.objects
                .filter(comunidade__isnull=True)
                .annotate(inst_id=F('espaco_participativo__atividade__plano__instituicao_id'),
                          inst_nome=F('espaco_participativo__atividade__plano__instituicao__nome'))
                .values('inst_id', 'inst_nome', 'nome_informado')
                .annotate(n=Count('espaco_participativo', distinct=True))
                .order_by('inst_nome', 'nome_informado'))


def _categorias_pendentes():
    return list(espaco_participativo.objects
                .filter(categoria_espaco_participativo__isnull=True)
                .annotate(inst_id=F('atividade__plano__instituicao_id'),
                          inst_nome=F('atividade__plano__instituicao__nome'))
                .values('inst_id', 'inst_nome', 'categoria_informada')
                .annotate(n=Count('id'))
                .order_by('inst_nome', 'categoria_informada'))


@transaction.atomic
def resolver_comunidade(inst, nome, alvo):
    """Liga todos os pendentes `nome` da ATI `inst` à comunidade `alvo`. Se o espaço já tinha
    `alvo`, soma as pessoas na linha existente (a chave é espaço + comunidade). Devolve quantos."""
    linhas = espaco_participativo_comunidade.objects.filter(
        comunidade__isnull=True, nome_informado=nome,
        espaco_participativo__atividade__plano__instituicao=inst).select_for_update()
    n = 0
    for linha in linhas:
        ja = espaco_participativo_comunidade.objects.filter(
            espaco_participativo_id=linha.espaco_participativo_id, comunidade=alvo).first()
        if ja is not None:
            ja.num_pessoas += linha.num_pessoas
            ja.save(update_fields=['num_pessoas', 'dt_atualizacao'])
            linha.delete()
        else:
            linha.comunidade, linha.nome_informado = alvo, None
            linha.save(update_fields=['comunidade', 'nome_informado', 'dt_atualizacao'])
        n += 1
    comunidade_instituicao.objects.get_or_create(comunidade=alvo, instituicao=inst)
    return n


@transaction.atomic
def resolver_categoria(inst, nome, alvo):
    n = espaco_participativo.objects.filter(
        categoria_espaco_participativo__isnull=True, categoria_informada=nome,
        atividade__plano__instituicao=inst).update(categoria_espaco_participativo=alvo,
                                                   categoria_informada=None)
    categoria_espaco_participativo_instituicao.objects.get_or_create(
        categoria_espaco_participativo=alvo, instituicao=inst)
    return n


@login_required(login_url='portal:login')
def pendentes_view(request):
    if not request.user.is_superuser:
        raise Http404()
    if request.method == 'POST':
        inst = instituicao.objects.filter(pk=request.POST.get('inst')).first()
        nome = request.POST.get('nome') or ''
        alvo_id = request.POST.get('alvo')
        if inst is None or not nome or not alvo_id:
            messages.error(request, 'Escolha o item do catálogo antes de resolver.')
        elif request.POST.get('tipo') == 'comunidade':
            alvo = comunidade.objects.filter(pk=alvo_id).first()
            if alvo:
                n = resolver_comunidade(inst, nome, alvo)
                messages.success(request, f'"{nome}" ({inst.nome}) → {alvo}: {n} registro(s) resolvido(s); '
                                          f'a comunidade foi ligada à {inst.nome}.')
        elif request.POST.get('tipo') == 'categoria':
            alvo = categoria_espaco_participativo.objects.filter(pk=alvo_id).first()
            if alvo:
                n = resolver_categoria(inst, nome, alvo)
                messages.success(request, f'"{nome}" ({inst.nome}) → {alvo.nome}: {n} espaço(s) resolvido(s); '
                                          f'a categoria foi ligada à {inst.nome}.')
        return redirect('portal:espaco_pendentes')

    insts = instituicoes_do_usuario(request.user)
    return render(request, 'portal/espaco_pendentes.html', {
        'instituicao_atual': escopo_do_usuario(request.user, insts),
        'pagina_ativa': 'espaco',
        'comunidades_pend': _comunidades_pendentes(),
        'categorias_pend': _categorias_pendentes(),
        'catalogo_comunidades': comunidade.objects.order_by('nome', 'municipio'),
        'catalogo_categorias': categoria_espaco_participativo.objects.order_by('nome'),
    })
