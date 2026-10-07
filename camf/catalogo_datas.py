# -*- coding: utf-8 -*-
"""Lógica de período do catálogo de datas — o relatório é MENSAL.

Em cada mês aparecem só as metas relevantes àquele mês. A regra (confirmada com o João Pedro):

  Uma meta aparece no mês M se M estiver entre o INÍCIO DO TRIMESTRE da entrega (ou o mês seguinte à
  entrega anterior, o que for mais tarde) e o MÊS DA ENTREGA.

Isso dá: meta trimestral aparece nos 3 meses do trimestre; duas entregas no mesmo trimestre não se
sobrepõem (a de julho ocupa julho, a de setembro puxa ago–set); metas mensais aparecem todo mês.

O trimestre (usado só para achar o início da janela) difere por grupo de plano de trabalho:
- PADRAO (R3/R4/R5): trimestre de calendário (jan–mar, abr–jun, jul–set, out–dez).
- R1R2 (R1/R2): deslocado +1 mês (fev–abr, mai–jul, ago–out, nov–jan), Termo homologado em 05/2026.

As datas vêm de `camf.meta_prazo`. Entregas sem data (`data_prevista` nula) são de prazo relativo
("sob demanda", "10 dias após o ciclo") — vão para uma lista "sem data" à parte, fora do filtro
mensal por padrão.

**Atualizado 08/10/2026 (decisão do João, Fase 1b do plano):** metas 100% sem data (nenhuma entrega
com `data_prevista`, `metas_sem_data` abaixo) PODEM ser registradas pela ATI em qualquer mês do
relatório — o mês escolhido só define o `periodo_avaliatorio`, sem exigir que exista uma entrega
datada casando com ele. A única exceção é a periodicidade especial
(`meta_padrao_monitoramento.periodicidade_sem_data='ultimo_mes_trimestre'`, hoje só a meta 16): essas
só ficam liberadas para registro no último mês de cada trimestre (ver `metas_sem_data_liberada_no_mes`).
"""
import re
from datetime import date, timedelta

from camf.models import meta_padrao_monitoramento, meta_prazo

_RE_TRIMESTRE = re.compile(r'(\d+)\s*[ºo°]\s*trimestre\s+de\s+(\d{4})', re.IGNORECASE)

MESES_PT = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho',
            'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro']


# ------------------------------------------------------------------ rótulos de mês
def mes_valor(ano, mes):
    """Chave canônica do mês, gravada em `periodo_avaliatorio`: 'AAAA-MM'."""
    return f'{ano:04d}-{mes:02d}'


def mes_display(ano, mes):
    """Rótulo legível: 'Setembro de 2026'."""
    return f'{MESES_PT[mes - 1].capitalize()} de {ano}'


def parse_mes(valor):
    """'2026-09' -> (2026, 9); None se não reconhecer."""
    m = re.match(r'^(\d{4})-(\d{2})$', str(valor or '').strip())
    if not m:
        return None
    ano, mes = int(m.group(1)), int(m.group(2))
    return (ano, mes) if 1 <= mes <= 12 else None


# ------------------------------------------------------------------ trimestre (interno)
def _data_de(ano, mes_0based, dia):
    ano += mes_0based // 12
    mes_0based %= 12
    return date(ano, mes_0based + 1, dia)


def intervalo_do_periodo(label, grupo):
    """"3º Trimestre de 2026" + grupo -> (inicio, fim), ou None."""
    if not label:
        return None
    m = _RE_TRIMESTRE.search(str(label).strip())
    if not m:
        return None
    trimestre, ano = int(m.group(1)), int(m.group(2))
    if not (1 <= trimestre <= 4):
        return None
    mes_inicio = (trimestre - 1) * 3 + (1 if grupo == 'r1r2' else 0)
    inicio = _data_de(ano, mes_inicio, 1)
    fim = _data_de(ano, mes_inicio + 3, 1) - timedelta(days=1)
    return inicio, fim


def _rotulo_do_periodo(d, grupo):
    """A data -> o rótulo do trimestre a que ela pertence, no grupo dado."""
    mes_0based = d.month - 1 - (1 if grupo == 'r1r2' else 0)
    ano = d.year
    if mes_0based < 0:  # jan de R1R2 pertence ao 4º trimestre do ano anterior
        mes_0based += 12
        ano -= 1
    trimestre = mes_0based // 3 + 1
    return f'{trimestre}º Trimestre de {ano}'


def fim_do_trimestre(d, grupo):
    """A data de fim do trimestre (grupo) que contém `d` — usado pela nota de prazo (período
    avaliatório) e pela janela de complementação (nunca passa do fim do trimestre)."""
    return intervalo_do_periodo(_rotulo_do_periodo(d, grupo), grupo)[1]


# ------------------------------------------------------------------ metas por mês
def _idx(ano, mes):
    """Índice absoluto de mês (1-based mes), para comparar janelas."""
    return ano * 12 + (mes - 1)


def _idx_data(d):
    return d.year * 12 + (d.month - 1)


def prazos_do_mes(ano, mes, grupo):
    """Os `meta_prazo` cuja JANELA inclui o mês (ano, mes), para o grupo. Aplica a regra de janela
    (início do trimestre da entrega, sem sobrepor a entrega anterior da mesma meta)."""
    alvo = _idx(ano, mes)
    prazos = list(meta_prazo.objects
                  .filter(meta_padrao_monitoramento__grupo_plano_trabalho=grupo,
                          data_prevista__isnull=False)
                  .select_related('meta_padrao_monitoramento')
                  .order_by('meta_padrao_monitoramento_id', 'data_prevista'))
    resultado = []
    prev_idx = None
    meta_atual = None
    for p in prazos:
        if p.meta_padrao_monitoramento_id != meta_atual:
            meta_atual, prev_idx = p.meta_padrao_monitoramento_id, None
        entrega_idx = _idx_data(p.data_prevista)
        tri_inicio = intervalo_do_periodo(_rotulo_do_periodo(p.data_prevista, grupo), grupo)[0]
        tri_idx = _idx_data(tri_inicio)
        inicio_janela = tri_idx if prev_idx is None else max(tri_idx, prev_idx + 1)
        if inicio_janela <= alvo <= entrega_idx:
            resultado.append(p)
        prev_idx = entrega_idx
    return resultado


def metas_do_mes(ano, mes, regiao):
    """{meta_padrao -> [meta_prazo,...]} das metas que aparecem no mês, para a região (usa o grupo)."""
    por_meta = {}
    for p in prazos_do_mes(ano, mes, regiao.grupo_plano_trabalho):
        por_meta.setdefault(p.meta_padrao_monitoramento, []).append(p)
    return por_meta


def metas_sem_data(regiao):
    """As metas TOTALMENTE sem data fixa (nenhuma entrega com data) — a lista 'sem data' à parte.

    Metas "mistas" (ex.: PI-3, que é mensal mas tem a entrega 1 sem data; ou a meta 8, com uma
    entrega 'sob demanda' além da datada) NÃO entram aqui: elas já aparecem no filtro mensal pelas
    suas entregas com data. Só as metas de prazo 100% relativo (7, 11, 12, 16, 17...) ficam na lista."""
    grupo = regiao.grupo_plano_trabalho
    com_data = set(meta_prazo.objects
                   .filter(meta_padrao_monitoramento__grupo_plano_trabalho=grupo,
                           data_prevista__isnull=False)
                   .values_list('meta_padrao_monitoramento_id', flat=True))
    sem_data = set(meta_prazo.objects
                   .filter(meta_padrao_monitoramento__grupo_plano_trabalho=grupo,
                           data_prevista__isnull=True)
                   .values_list('meta_padrao_monitoramento_id', flat=True))
    ids = sem_data - com_data
    return meta_padrao_monitoramento.objects.filter(id__in=ids).order_by('codigo')


def metas_sem_data_liberada_no_mes(meta, ano, mes, grupo):
    """A meta (100% sem data) pode ser registrada no mês (ano, mes)? `'livre'` (padrão) sempre pode;
    `'ultimo_mes_trimestre'` só pode quando (ano, mes) é o último mês do trimestre que o contém."""
    if meta.periodicidade_sem_data != 'ultimo_mes_trimestre':
        return True
    d = _data_de(ano, mes - 1, 1)
    fim = fim_do_trimestre(d, grupo)
    return (ano, mes) == (fim.year, fim.month)


MESES_JANELA_PREENCHIMENTO = 3   # quantos meses (incluindo o corrente) ficam disponíveis pra escolha


def meses_disponiveis(grupo):
    """Lista de meses (do mais recente ao mais antigo) que o catálogo cobre, ATÉ o mês corrente —
    limitada a `MESES_JANELA_PREENCHIMENTO` meses (pedido do João, 08/10/2026: a lista estava indo
    até a entrega mais antiga do catálogo, ~14 meses atrás, poluindo o seletor; o preenchimento real
    só acontece no mês corrente ou pouco antes). Meses futuros ficam ocultos — não se preenche
    relatório de mês que ainda não chegou. Cada item: {'valor': 'AAAA-MM', 'display': 'Setembro de
    2026'}."""
    from datetime import date as _date
    datas = list(meta_prazo.objects
                 .filter(meta_padrao_monitoramento__grupo_plano_trabalho=grupo,
                         data_prevista__isnull=False)
                 .values_list('data_prevista', flat=True))
    if not datas:
        return []
    hoje = _date.today()
    fim = min(_idx_data(max(datas)), _idx(hoje.year, hoje.month))  # não passa do mês corrente
    ini = max(_idx_data(min(datas)), fim - (MESES_JANELA_PREENCHIMENTO - 1))
    itens = []
    for idx in range(fim, ini - 1, -1):
        ano, mes = idx // 12, idx % 12 + 1
        itens.append({'valor': mes_valor(ano, mes), 'display': mes_display(ano, mes)})
    return itens
