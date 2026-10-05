# -*- coding: utf-8 -*-
"""Atividade PRINCIPAL de cada meta do relatório mensal — derivada ao vivo do orçamento.

Decisão (reunião 05/10/2026 + verificação nos dados): o mapa meta→atividade principal já existe em
`ati_orc` — cada `atividade` aponta para uma `meta` local (`atividade.meta_id`), e cada meta do
catálogo de monitoramento tem exatamente UMA atividade naquele plano (os únicos casos com duas são
metas que nem entram no catálogo). Então não há tabela nem seed: a principal é calculada quando
precisa, e acompanha sozinha o que o Paulo for subindo no orçamento.

A ponte entre a meta do relatório (`camf.meta_padrao_monitoramento.codigo`: 'PI-2', '18'…) e a meta
local do orçamento (`ati_orc.meta.codigo_local`) é por CONVENÇÃO DE CÓDIGO:
- plano de Participação Informada  -> código 'PI-<n>'
- plano Anexo I.1                  -> código '<n>'
Com uma inconsistência real a tolerar: ADAI e Guaicuy gravaram a meta local de PI como '1','2'…;
IBGP e NACAB, como 'PI-1','PI-2'…. Por isso, para PI, casa tanto 'PI-<n>' quanto '<n>'.

Metas sem atividade correspondente no plano da ATI (ou metas 'PH-*'/'N/A' que não têm meta local)
retornam None — o formulário degrada mostrando "sem atividade principal", nunca quebra.

Premissa deste ciclo: uma região pertence a uma única instituição (R1 IBGP · R2 ADAI · R3 NACAB ·
R4/R5 Guaicuy).
"""
import logging

from ati_camf.models import instituicao_regiao, plano
from ati_orc.models import atividade, meta

logger = logging.getLogger(__name__)


def _tipo_plano(codigo_meta):
    return 'participacao_informada' if str(codigo_meta).upper().startswith('PI') else 'anexo_i1'


def _codigos_locais_candidatos(codigo_meta):
    """Os códigos de meta LOCAL que podem corresponder a esta meta-padrão.

    'PI-2' -> {'PI-2', '2'} (ATIs gravam de um jeito ou de outro); '18' -> {'18'}.
    """
    cod = str(codigo_meta).strip()
    candidatos = {cod}
    if cod.upper().startswith('PI'):
        candidatos.add(cod[2:].lstrip('-').strip())  # 'PI-2' -> '2', 'PI2' -> '2'
    return {c for c in candidatos if c}


def _plano_da(instituicao_id, regiao, tipo):
    return plano.objects.filter(
        instituicao_id=instituicao_id, regiao=regiao, tipo_plano=tipo).first()


def _instituicao_da_regiao(regiao):
    return (instituicao_regiao.objects.filter(regiao=regiao)
            .values_list('instituicao_id', flat=True).first())


def _escolher(atividades):
    """Uma atividade só por meta. Se houver mais de uma (não ocorre para metas do catálogo),
    escolhe determinística por menor código e avisa — nunca quebra."""
    atividades = list(atividades)
    if not atividades:
        return None
    if len(atividades) > 1:
        logger.warning('Meta com %d atividades no orçamento; usando a de menor código (%s).',
                       len(atividades), atividades[0].codigo)
    return atividades[0]


def plano_da_meta(meta_padrao, regiao):
    """O plano de trabalho (instituição × região × tipo) a que esta meta-padrão se refere. None se
    não houver. É deste plano que saem a atividade principal e as secundárias — nunca de outro."""
    inst_id = _instituicao_da_regiao(regiao)
    if inst_id is None:
        return None
    return _plano_da(inst_id, regiao, _tipo_plano(meta_padrao.codigo))


def atividade_principal(meta_padrao, regiao):
    """A atividade principal de (meta-padrão, região), derivada do orçamento. None se não houver."""
    pl = plano_da_meta(meta_padrao, regiao)
    if pl is None:
        return None
    meta_local = (meta.objects
                  .filter(plano=pl, codigo_local__in=_codigos_locais_candidatos(meta_padrao.codigo))
                  .values_list('id', flat=True).first())
    if meta_local is None:
        return None
    return _escolher(atividade.objects.filter(meta_id=meta_local).order_by('codigo'))


def principais_para(regioes, metas_padrao):
    """Mapa {(meta_padrao_id, regiao_id): atividade} para todas as (meta, região) de uma vez.

    `metas_padrao` é o queryset/lista das metas-padrão candidatas (do(s) grupo(s) das regiões).
    Pré-carrega plano/meta/atividade por região para não consultar uma vez por célula.
    """
    resultado = {}
    for reg in regioes:
        inst_id = _instituicao_da_regiao(reg)
        if inst_id is None:
            continue
        # planos da instituição nesta região, por tipo
        planos = {p.tipo_plano: p for p in plano.objects.filter(instituicao_id=inst_id, regiao=reg)}
        if not planos:
            continue
        # (plano_id, codigo_local) -> meta_local_id
        metas_locais = {(m.plano_id, m.codigo_local): m.id
                        for m in meta.objects.filter(plano__in=planos.values())}
        # meta_local_id -> [atividades] (menor código primeiro)
        por_meta = {}
        for a in atividade.objects.filter(plano__in=planos.values()).order_by('codigo'):
            por_meta.setdefault(a.meta_id, []).append(a)
        for mp in metas_padrao:
            if mp.grupo_plano_trabalho != reg.grupo_plano_trabalho:
                continue
            pl = planos.get(_tipo_plano(mp.codigo))
            if pl is None:
                continue
            meta_local_id = next((metas_locais[(pl.id, c)]
                                  for c in _codigos_locais_candidatos(mp.codigo)
                                  if (pl.id, c) in metas_locais), None)
            if meta_local_id is None:
                continue
            ativ = _escolher(por_meta.get(meta_local_id, []))
            if ativ is not None:
                resultado[(mp.id, reg.id)] = ativ
    return resultado
