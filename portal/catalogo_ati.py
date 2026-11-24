# -*- coding: utf-8 -*-
"""Catálogo de comunidade e categoria POR ATI + trava de edição do espaço participativo (24/11/2026).

Decisões do Paulo (ver demandas.md da raiz, 24/11 noite):
  · Cada ATI só usa as comunidades e categorias LIGADAS a ela (`camf.comunidade_instituicao`,
    `ati_camf.categoria_espaco_participativo_instituicao`). Nome fora disso não recusa a linha:
    fica PENDENTE (texto guardado), para a TI resolver na tela "Nomes pendentes".
  · Espaço vinculado a ficha de relatório mensal cujo PRAZO venceu (ou já enviada) trava para a
    ATI. Só a CAMF libera ("Liberar edição"), e a liberação vale para uma gravação.
"""

import datetime

from ati_camf.models import categoria_espaco_participativo
from camf.models import comunidade, meta_prazo, registro_entrega_espaco

MENSAGEM_TRAVA = ('Esse espaço participativo já foi enviado como evidência para a CAMF. Se precisar '
                  'alterá-lo, chame a CAMF para que ela possa liberar para você.')

# Comunidade "Outra" (criada pelo Paulo em 24/11): quem não é de comunidade da lista. Estes textos,
# quando vêm COM número de pessoas, entram como "Outra" — antes eram descartados e a soma por
# comunidade ficava menor que o total de participantes.
NOME_OUTRA = 'Outra'
APELIDOS_OUTRA = {'outra', 'outras', 'outro', 'outros', 'nao se aplica', 'não se aplica',
                  'n/a', 'na', '-'}


def comunidades_da(inst):
    return comunidade.objects.filter(comunidade_instituicao__instituicao=inst).distinct()


def categorias_da(inst):
    return categoria_espaco_participativo.objects.filter(
        categoria_espaco_participativo_instituicao__instituicao=inst).distinct()


_TRACOS = '‐‑‒–—―−-'     # hífen, travessões, sinal de menos
_APOSTROFOS = "‘’‚‛´`'"            # aspas simples curvas, acento agudo solto


def chave_nome(nome):
    """Forma de comparar nomes ignorando diferença de DIGITAÇÃO (24/11/2026): a ADAI escreve
    "Bervely – Seção 1" (travessão, que o Word/Excel põe sozinho) e "N’zo" (apóstrofo curvo); o
    catálogo tem "Bervely - Seção 1" e "N'zo". Ignora traços, apóstrofos, maiúsculas e espaços
    repetidos — mas NÃO acentos (Seção ≠ Secao continua diferente, para não juntar nomes distintos)."""
    import unicodedata
    # NFC: "ç" pode vir como 1 caractere ou como "c" + cedilha (cópia de PDF/Word) — o mesmo para a
    # tela. Caracteres invisíveis (espaço de largura zero, BOM) somem.
    t = unicodedata.normalize('NFC', str(nome or '')).casefold()
    for c in '​‌‍﻿­':
        t = t.replace(c, '')
    for c in _TRACOS + _APOSTROFOS:
        t = t.replace(c, ' ')
    return ' '.join(t.split())


def _por_chave(qs, nome):
    alvo = chave_nome(nome)
    return [obj for obj in qs if chave_nome(obj.nome) == alvo]


def buscar_comunidade(inst, nome):
    """A comunidade da ATI com esse nome, ou None (fora do catálogo da ATI, ou nome AMBÍGUO —
    dois municípios com o mesmo nome: nunca escolhe sozinho, vira pendente). Compara pela
    `chave_nome` (tolera travessão × hífen, apóstrofo curvo × reto)."""
    achadas = list(comunidades_da(inst).filter(nome__iexact=nome)[:2]) or _por_chave(comunidades_da(inst), nome)
    return achadas[0] if len(achadas) == 1 else None


def buscar_categoria(inst, nome):
    achadas = list(categorias_da(inst).filter(nome__iexact=nome)[:2]) or _por_chave(categorias_da(inst), nome)
    return achadas[0] if len(achadas) == 1 else None


def _prazo_da_ficha(reg):
    """Data-limite da ficha: `meta_prazo.data_prevista` da entrega (meta + n_entrega); se a meta não
    tiver essa entrega cadastrada, a `dt_prevista` da própria ficha. None = sem data fixa."""
    if reg.n_entrega is not None:
        mp = meta_prazo.objects.filter(meta_padrao_monitoramento_id=reg.meta_padrao_monitoramento_id,
                                       n_entrega=reg.n_entrega).first()
        if mp is not None:
            return mp.data_prevista
    return reg.dt_prevista


def motivo_trava(esp, hoje=None):
    """Texto do motivo quando o espaço está TRAVADO para a ATI; None quando pode editar.

    Trava se estiver vinculado a alguma ficha (a) já ENVIADA à CAMF ou (b) cuja data prevista já
    passou. Espaço sem vínculo nenhum nunca trava. Liberação da CAMF (`edicao_liberada_em`) destrava."""
    if esp is None or esp.pk is None or esp.edicao_liberada_em:
        return None
    hoje = hoje or datetime.date.today()
    for v in (registro_entrega_espaco.objects.filter(espaco_participativo=esp)
              .select_related('registro_entrega')):
        reg = v.registro_entrega
        if reg.enviado_em:
            return MENSAGEM_TRAVA
        prazo = _prazo_da_ficha(reg)
        if prazo and prazo < hoje:
            return MENSAGEM_TRAVA
    return None


def travados_em_lote(espacos, hoje=None):
    """{id do espaço: True} dos TRAVADOS de uma lista — mesma regra de `motivo_trava`, com 2 consultas
    no total (a listagem mostra até 500 espaços)."""
    hoje = hoje or datetime.date.today()
    ids = [e.id for e in espacos if not e.edicao_liberada_em]
    if not ids:
        return {}
    vinculos = list(registro_entrega_espaco.objects.filter(espaco_participativo_id__in=ids)
                    .select_related('registro_entrega'))
    metas = {v.registro_entrega.meta_padrao_monitoramento_id for v in vinculos}
    prazos = {(m, n): d for m, n, d in meta_prazo.objects.filter(
        meta_padrao_monitoramento_id__in=metas).values_list('meta_padrao_monitoramento_id', 'n_entrega', 'data_prevista')}
    travados = {}
    for v in vinculos:
        reg = v.registro_entrega
        prazo = prazos.get((reg.meta_padrao_monitoramento_id, reg.n_entrega), reg.dt_prevista) \
            if reg.n_entrega is not None else reg.dt_prevista
        if reg.enviado_em or (prazo and prazo < hoje):
            travados[v.espaco_participativo_id] = True
    return travados
