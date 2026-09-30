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
from ati_camf.models import instituicao_regiao, regiao
from ati_orc.models import atividade
from ati_acomp.models import espaco_participativo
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
    insts = instituicoes_do_usuario(request.user)
    registros = _registros_da_conta(insts)[:500]
    return render(request, 'portal/relatorio_lista.html', _contexto(request, insts, {
        'registros': registros,
        'pode_registrar': _inst_unica(insts) is not None,
    }))


def _metas_por_grupo():
    return {'padrao': meta_padrao_monitoramento.objects.filter(grupo_plano_trabalho='padrao'),
            'r1r2': meta_padrao_monitoramento.objects.filter(grupo_plano_trabalho='r1r2')}


@login_required(login_url='portal:login')
def relatorio_novo_view(request):
    insts = instituicoes_do_usuario(request.user)
    inst = _inst_unica(insts)
    if inst is None:
        messages.info(request, 'O relatório mensal é preenchido por conta de ATI.')
        return redirect('portal:relatorio')

    regioes = _regioes_da_conta(inst)
    erros, dados = [], {}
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
        if not dados.get('periodo_avaliatorio'):
            erros.append('Informe o período avaliatório (ex.: 2026-09).')

        if not erros:
            with transaction.atomic():
                r = registro_entrega(
                    id_externo=uuid.uuid4().hex, origem=f'{_sigla(inst)}-{reg.codigo}',
                    meta_padrao_monitoramento=meta, regiao=reg,
                    periodo_avaliatorio=dados.get('periodo_avaliatorio')[:30],
                )
                _aplicar_campos(r, dados)
                r.save()
                _sincronizar_vinculos(r, inst, dados)
            messages.success(request, 'Relatório iniciado. Agora anexe as evidências e confira a nota.')
            return redirect('portal:relatorio_editar', pk=r.pk)

    return render(request, 'portal/relatorio_form.html', _contexto(request, insts, {
        'editando': False, 'erros': erros, 'dados': dados,
        'regioes': regioes,
        'metas_padrao': meta_padrao_monitoramento.objects.filter(
            grupo_plano_trabalho__in=[r.grupo_plano_trabalho for r in regioes]),
        'atividades': atividade.objects.filter(plano__instituicao=inst).select_related('plano'),
        'espacos': espaco_participativo.objects.filter(atividade__plano__instituicao=inst)
                   .select_related('atividade')[:500],
        'sel_atividades': set(), 'sel_espacos': set(),
        'situacao_execucao_choices': _choices('situacao_execucao'),
        'situacao_prazo_choices': _choices('situacao_prazo'),
        'mapa_visibilidade': regras.mapa_visibilidade(),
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
    return render(request, 'portal/relatorio_form.html', _contexto(request, insts, {
        'editando': True, 'registro': registro, 'erros': erros, 'dados': _dados_de(registro),
        'regioes': _regioes_da_conta(inst) if inst else regiao.objects.none(),
        'metas_padrao': meta_padrao_monitoramento.objects.filter(
            grupo_plano_trabalho=registro.regiao.grupo_plano_trabalho),
        'atividades': (atividade.objects.filter(plano__instituicao=inst).select_related('plano')
                       if inst else atividade.objects.none()),
        'espacos': (espaco_participativo.objects.filter(atividade__plano__instituicao=inst)
                    .select_related('atividade')[:500] if inst else espaco_participativo.objects.none()),
        'sel_atividades': set(registro_entrega_atividade.objects
                              .filter(registro_entrega=registro).values_list('atividade_id', flat=True)),
        'sel_espacos': set(registro_entrega_espaco.objects
                           .filter(registro_entrega=registro).values_list('espaco_participativo_id', flat=True)),
        'situacao_execucao_choices': _choices('situacao_execucao'),
        'situacao_prazo_choices': _choices('situacao_prazo'),
        'mapa_visibilidade': regras.mapa_visibilidade(),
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
    """Reescreve os vínculos M:N a partir do que veio no POST, sempre limitado ao que é da ATI."""
    ativ_ids = {int(x) for x in dados.getlist('atividades') if x.isdigit()}
    validas = set(atividade.objects.filter(plano__instituicao=inst, id__in=ativ_ids)
                  .values_list('id', flat=True))
    registro_entrega_atividade.objects.filter(registro_entrega=registro).exclude(
        atividade_id__in=validas).delete()
    for aid in validas:
        registro_entrega_atividade.objects.get_or_create(registro_entrega=registro, atividade_id=aid)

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
