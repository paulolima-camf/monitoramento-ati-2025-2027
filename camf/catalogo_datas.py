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

from django.conf import settings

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


# Feriados nacionais 2026/2027 usados no cálculo oficial do Cronograma (achado 16/10/2026, fonte:
# `ref_finalistico/Cronograma_Prazos_ATIs_Auditoria_CAMF_2026_2027.xlsx`, aba "Premissas e
# Feriados" — Portaria MGI nº 11.460/2025 + Lei nº 662/1949, com redação da Lei nº 10.607/2002,
# mais a Lei nº 14.759/2023 para Consciência Negra). Validado contra as 13 datas-limite de ATI
# (Cláusula 3.4) das duas abas de cronograma (R1R2 e R3R4R5) — todas batem com `somar_dias_uteis`
# abaixo usando esta lista. **Precisa ganhar os feriados de 2028+ conforme o contrato avança**
# (vigência vai até 31/05/2027 + fluxo de análise até 26/07/2027 — não deveria precisar de 2028,
# mas revisar se o Termo Aditivo for prorrogado).
FERIADOS_NACIONAIS = {
    date(2026, 4, 3),    # Paixão de Cristo
    date(2026, 4, 21),   # Tiradentes
    date(2026, 5, 1),    # Dia Mundial do Trabalho
    date(2026, 9, 7),    # Independência do Brasil
    date(2026, 10, 12),  # Nossa Senhora Aparecida
    date(2026, 11, 2),   # Finados
    date(2026, 11, 15),  # Proclamação da República (cai num domingo em 2026, listado mesmo assim)
    date(2026, 11, 20),  # Dia Nacional de Zumbi e da Consciência Negra
    date(2026, 12, 25),  # Natal
    date(2027, 1, 1),    # Confraternização Universal
    date(2027, 3, 26),   # Paixão de Cristo (a confirmar p/ 2027, não impacta os prazos calculados)
    date(2027, 4, 21),   # Tiradentes
    date(2027, 5, 1),    # Dia Mundial do Trabalho (cai num sábado em 2027, listado mesmo assim)
}

PRAZO_ATI_DIAS_UTEIS = 15  # Termo Aditivo, Cláusula 3.4 — dono único da constante (revisao.py
                           # importa daqui em vez de manter a própria cópia local).


def somar_dias_uteis(data, n):
    """`data` + N dias úteis (seg-sex, pulando `FERIADOS_NACIONAIS`). Usado pelo limite legal do
    Termo Aditivo (Item 3.4: 15 dias úteis após o fim do trimestre) e pela janela de complementação
    da Fase 5 (item E). **Corrigido 16/10/2026**: antes só pulava sáb/dom — `prazo_limite_ati`
    pro 3º Trimestre de 2026 (padrão) dava 21/10, um dia a menos que o 22/10 oficial da planilha,
    porque 12/10 (Nª Sª Aparecida) caía dentro da janela sem ser descontado."""
    from datetime import timedelta
    d, restante = data, n
    while restante > 0:
        d += timedelta(days=1)
        if d.weekday() < 5 and d not in FERIADOS_NACIONAIS:
            restante -= 1
    return d


def prazo_limite_ati(d, grupo):
    """Prazo-limite da ATI (Cláusula 3.4: 15 dias úteis após o fim do trimestre que contém `d`) —
    dono único da conta, usado tanto pelo panorama (`relatorio.py`, Fase 6 item B) quanto pelo
    Consolidado/"Metas Não Entregues" (`revisao.py`, Fase 6 item C), em vez de cada um compor
    `fim_do_trimestre` + `somar_dias_uteis` por conta própria."""
    return somar_dias_uteis(fim_do_trimestre(d, grupo), PRAZO_ATI_DIAS_UTEIS)


# ------------------------------------------------------------------ metas por mês
def _idx(ano, mes):
    """Índice absoluto de mês (1-based mes), para comparar janelas."""
    return ano * 12 + (mes - 1)


def _idx_data(d):
    return d.year * 12 + (d.month - 1)


GAP_CICLO_LONGO = 3   # meses — a partir daqui a janela abre logo após a entrega anterior, sem
                      # esperar o início do trimestre (achado do João, 13/10/2026: metas com ciclo
                      # mais espaçado que um trimestre — ex. semestral — ficavam com um "buraco" de
                      # meses sem aparecer em lugar nenhum entre uma entrega e a próxima).


# Entregas do catálogo já cumpridas no sistema legado, que não aparecem no sistema novo — nem no
# Panorama, nem como "Em branco"/"Não entregue" no quadro do trimestre (decisão do João, 29/10/2026).
# (grupo, código da meta, n_entrega). Padrão, meta 14 (reuniões para a manifestação técnica da EG
# sobre divisão de recursos, 30/11/2026): já entregue e resolvida no legado. A meta 16 da R1/R2,
# a mesma reunião, continua valendo.
# 23/11/2026 (Paulo): a trava passou a ser POR REGIÃO — {chave: códigos de região onde foi cumprida}. A
# NACAB (R3) não tinha entregado a meta 14 no legado e vai registrar pelo sistema; Guaicuy (R4/R5)
# continua com a entrega dada como cumprida. Sem região conhecida, vale a trava (comportamento antigo).
ENTREGAS_CUMPRIDAS_NO_LEGADO = {('padrao', '14', 1): {'R4', 'R5'}}


# Entregas que abrem ANTES do que a regra da janela daria (decisão do João, 29/10/2026): (grupo,
# código da meta, n_entrega) -> (ano, mês) de abertura. R1/R2: metas 1 e 2 (entrega de 30/12/2026)
# e 16 (30/11/2026) abriam só em novembro, início do trimestre deles; ficam abertas desde outubro.
ABERTURA_ANTECIPADA = {
    ('r1r2', '1', 2): (2026, 10),
    ('r1r2', '2', 2): (2026, 10),
    ('r1r2', '16', 1): (2026, 10),
}


def cumprida_no_legado(prazo, regiao=None):
    """True se este `meta_prazo` está em `ENTREGAS_CUMPRIDAS_NO_LEGADO` para a região (sem região:
    True se está para alguma)."""
    meta = prazo.meta_padrao_monitoramento
    regioes = ENTREGAS_CUMPRIDAS_NO_LEGADO.get((meta.grupo_plano_trabalho, meta.codigo, prazo.n_entrega))
    if regioes is None:
        return False
    return regiao is None or regiao.codigo in regioes


def _janelas_todas_entregas(grupo, regiao=None):
    """[(meta_prazo, início_idx, fim_idx), ...] — a janela de TODAS as entregas datadas do grupo,
    sem filtrar por mês. Aplica a regra de janela (início do trimestre da entrega, sem sobrepor a
    entrega anterior da mesma meta) — EXCETO quando o intervalo até a entrega anterior for maior
    que `GAP_CICLO_LONGO` meses: nesse caso a janela abre logo no mês seguinte à entrega anterior,
    fechando o "buraco" sem nada pendente no meio. Cadência trimestral normal (a maioria do
    catálogo) não muda nada — só os ciclos longos (ex. metas 4, 6, 9, PI-6) ganham janela maior.
    Ver `ref_finalistico/regra_janela_prazo_mes_*`. Base de `prazos_do_mes` (filtra por mês) e de
    `metas_do_mes_com_preview` (mostra também o que ainda não abriu).

    Metas com `periodicidade_sem_data` diferente de 'livre' (ex. PI-3, 'mensal') ficam de fora
    daqui mesmo tendo entregas datadas no catálogo — a periodicidade manda nelas, não a data
    específica (achado do João, 13/10/2026: a PI-3 tinha datas só até set/2026, cadastradas mês a
    mês no sistema legado, e sem entrega futura ela "desaparecia" a partir de outubro).

    `janela_mes_exato=True` (decisão da Irla, 14/10/2026 — Prestação de Contas e PI-2): ignora as
    duas regras de antecipação acima (início do trimestre E o ajuste de ciclo longo) — a janela
    da entrega é só o próprio mês dela, nunca antes."""
    prazos = list(meta_prazo.objects
                  .filter(meta_padrao_monitoramento__grupo_plano_trabalho=grupo,
                          meta_padrao_monitoramento__periodicidade_sem_data='livre',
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
        if p.meta_padrao_monitoramento.janela_mes_exato:
            inicio_janela = entrega_idx
        else:
            tri_inicio = intervalo_do_periodo(_rotulo_do_periodo(p.data_prevista, grupo), grupo)[0]
            tri_idx = _idx_data(tri_inicio)
            if prev_idx is None:
                inicio_janela = tri_idx
            elif tri_idx - (prev_idx + 1) >= GAP_CICLO_LONGO:
                inicio_janela = prev_idx + 1
            else:
                inicio_janela = max(tri_idx, prev_idx + 1)
        prev_idx = entrega_idx
        if cumprida_no_legado(p, regiao):
            continue
        meta = p.meta_padrao_monitoramento
        abertura = ABERTURA_ANTECIPADA.get((meta.grupo_plano_trabalho, meta.codigo, p.n_entrega))
        if abertura:
            inicio_janela = min(inicio_janela, _idx(*abertura))
        resultado.append((p, inicio_janela, entrega_idx))
    return resultado


def prazos_do_mes(ano, mes, grupo, regiao=None):
    """Os `meta_prazo` cuja JANELA inclui o mês (ano, mes), para o grupo — ver regra em
    `_janelas_todas_entregas`."""
    alvo = _idx(ano, mes)
    return [p for p, ini, fim in _janelas_todas_entregas(grupo, regiao) if ini <= alvo <= fim]


def metas_do_mes_com_preview(ano, mes, regiao):
    """Pra cada meta do catálogo com entrega datada (grupo da região), diz se ela está na janela
    deste mês ("ativo", mesmo de `metas_do_mes`) ou, se não estiver, qual é a PRÓXIMA janela que
    abre — pra o panorama mostrar a meta mesmo fora da janela, só sem poder clicar (achado do
    João, 13/10/2026: "quero ver o filtro todo, não só o que já está liberado").
    {meta_padrao -> {'ativo': True, 'prazos': [...]} | {'ativo': False, 'a_partir': (ano, mes)}}."""
    alvo = _idx(ano, mes)
    por_meta = {}
    for p, ini, fim in _janelas_todas_entregas(regiao.grupo_plano_trabalho, regiao):
        meta = p.meta_padrao_monitoramento
        info = por_meta.setdefault(meta, {'ativo': False, 'prazos': [], 'proximo_idx': None})
        if ini <= alvo <= fim:
            info['ativo'] = True
            info['prazos'].append(p)
        elif ini > alvo and (info['proximo_idx'] is None or ini < info['proximo_idx']):
            info['proximo_idx'] = ini
    resultado = {}
    for meta, info in por_meta.items():
        if info['ativo']:
            resultado[meta] = {'ativo': True, 'prazos': info['prazos']}
        elif info['proximo_idx'] is not None:
            ano_p, mes_p = divmod(info['proximo_idx'], 12)
            resultado[meta] = {'ativo': False, 'a_partir': (ano_p, mes_p + 1)}
        # Nem ativo nem com janela futura (todas as entregas já passaram) -> meta "encerrada",
        # não entra no preview (não há o que mostrar nem esperar).
    return resultado


# Corte do carry-over (16/10/2026, achado do João): o sistema novo não tem nenhum dado migrado do
# legado (planilha GAS "Monitoramento Metas - Termo Aditivo") — toda entrega vencida ANTES do
# corte já foi de fato entregue por lá (confirmado inspecionando a planilha: toda linha até o 3º
# Trimestre de 2026 já tem Data_de_Entrega preenchida, qualquer que seja o status), mas o carry-over
# não tem como saber disso sem um `registro_entrega` aqui — sem o corte, aparecia "Atrasada desde"
# pra entregas de 2025 que a ATI já cumpriu há muito tempo.
#
# 23/10/2026, achado real do João testando o IBGP (r1r2): um corte único global, calibrado pelo
# calendário do grupo PADRÃO (3º Trimestre = jul-set), excluía indevidamente a entrega de agosto da
# meta 4 (r1r2) — para esse grupo, o trimestre é deslocado em 1 mês (3º Trimestre = ago-out), então
# agosto já é o INÍCIO do ciclo que o corte deveria cobrir, não algo "antes" dele. Virou dict por
# grupo, cada um com seu corte 1 mês antes do início do respectivo "3º Trimestre" — mesma lógica
# relativa, só respeitando o calendário de cada grupo. Ajustável por grupo se precisar de novo.
#
# 29/10/2026, decisão do João: o 3º trimestre INTEIRO de cada grupo é avaliado pelo legado (padrão:
# jul–set; R1/R2: ago–out, com outubro só como teste no sistema novo). O corte passou para o
# primeiro mês do trimestre que vale aqui — assim uma ficha de teste de outubro da R1/R2, enviada
# sem concluir, nunca vira "Atrasada desde outubro" no painel de novembro.
INICIO_CARRYOVER = {'padrao': date(2026, 10, 1), 'r1r2': date(2026, 11, 1)}


def prazos_vencidos(ano, mes, grupo):
    """Entregas datadas cujo mês (o fim da própria janela, `meta_prazo.data_prevista`) já passou em
    relação a (ano, mes) — candidatas a "Atrasada desde `<mês>`" no panorama (Fase 4, carry-over,
    redesenhado 14/10/2026 a partir do caso real da ADAI — prestação de contas prevista pra 29/09,
    cumprida só em novembro). Só a parte de DATA: quem chama (`relatorio_lista_view`) decide se cada
    uma é atrasada DE FATO, checando se já existe `registro_entrega` concluído pra aquele período
    específico — esta função não acessa `registro_entrega`, só o catálogo de datas, mesmo padrão de
    `prazos_do_mes`. Sem limite de quantos meses atrás a partir do corte (`INICIO_CARRYOVER`, por
    grupo): uma pendência continua aparecendo até ser resolvida ("o sumiço é o bug" — ver Fase 4 do
    plano) — mas nunca antes do corte do próprio grupo, que é presumido coberto pelo legado."""
    alvo = _idx(ano, mes)
    corte = INICIO_CARRYOVER.get(grupo, date(2026, 10, 1))
    return [p for p, _ini, fim in _janelas_todas_entregas(grupo)
            if fim < alvo and p.data_prevista >= corte]


def metas_do_mes(ano, mes, regiao):
    """{meta_padrao -> [meta_prazo,...]} das metas que aparecem no mês, para a região (usa o grupo)."""
    por_meta = {}
    for p in prazos_do_mes(ano, mes, regiao.grupo_plano_trabalho, regiao):
        por_meta.setdefault(p.meta_padrao_monitoramento, []).append(p)
    return por_meta


def metas_sem_data(regiao):
    """As metas TOTALMENTE sem data fixa (nenhuma entrega com data) — mantida por compatibilidade
    (usada hoje só por `metas_sem_data_liberada_no_mes`). Pra montar a lista "Sob Demanda" do
    panorama, usar `metas_sob_demanda`/`metas_especiais_sem_data` abaixo, que também cobrem metas
    "mistas" como a 8 (tem entrega datada já cumprida + uma sob demanda)."""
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


def _ids_com_entrega_sem_data(grupo):
    return set(meta_prazo.objects
               .filter(meta_padrao_monitoramento__grupo_plano_trabalho=grupo,
                       data_prevista__isnull=True)
               .values_list('meta_padrao_monitoramento_id', flat=True))


def _ids_metas_especiais(grupo):
    """Metas sem data que têm tratamento próprio (não são "sob demanda" genéricas): rótulo de
    processo decisório (meta 7), ou periodicidade diferente de 'livre' (meta 16), ou nota de
    redundância (meta 17) — essas vão pra tabela normal do mês, não pra lista "Sob Demanda"
    (achado do João, 13/10/2026). A meta 12 TAMBÉM tem nota de redundância mas é excluída daqui de
    propósito — ela não aparece por nenhum desses mecanismos genéricos, só pelo espelhamento da
    entrega 4 da meta 7 (ver `relatorio.py`)."""
    tem_rotulo = set(meta_prazo.objects
                     .filter(meta_padrao_monitoramento__grupo_plano_trabalho=grupo,
                             rotulo__isnull=False)
                     .values_list('meta_padrao_monitoramento_id', flat=True))
    outras = set(meta_padrao_monitoramento.objects
                .filter(grupo_plano_trabalho=grupo)
                .exclude(periodicidade_sem_data='livre', nota_redundancia__isnull=True)
                .exclude(espelha_meta__isnull=False)
                .values_list('id', flat=True))
    return tem_rotulo | outras


def metas_sob_demanda(regiao):
    """Metas "Sob Demanda" de verdade (destaque do panorama, achado do João 13/10): têm ao menos
    uma entrega sem data E não têm tratamento especial próprio (ver `_ids_metas_especiais`) nem
    são espelho de outra meta (`espelha_meta`, ex. meta 12). Inclui metas mistas como a 8."""
    grupo = regiao.grupo_plano_trabalho
    ids = _ids_com_entrega_sem_data(grupo) - _ids_metas_especiais(grupo)
    return (meta_padrao_monitoramento.objects.filter(id__in=ids, espelha_meta__isnull=True)
            .order_by('codigo'))


def sob_demanda_no_mes(meta, ano, mes):
    """A meta entra em "Sob Demanda" no mês (ano, mes)? Meta MISTA (entregas datadas + uma sem data)
    só entra DEPOIS do mês da última entrega datada (decisão do Paulo, 11/11/2026, meta 10 do
    padrão: tem vencimentos, mas depois de concluída continua podendo ser preenchida sob demanda).
    Antes disso ela já está na tabela normal do mês pela entrega datada — aparecer nos dois lugares
    deixava a ATI registrar pela linha errada, sem o vínculo com a entrega do cronograma. Meta 100%
    sem data: sempre."""
    ultima = (meta_prazo.objects
              .filter(meta_padrao_monitoramento=meta, data_prevista__isnull=False)
              .order_by('-data_prevista').values_list('data_prevista', flat=True).first())
    return ultima is None or _idx(ano, mes) > _idx_data(ultima)


def metas_especiais_sem_data(regiao):
    """Metas com tratamento próprio (meta 7 — rótulo; 16 — periodicidade 'ultimo_mes_trimestre';
    17 — nota de redundância; PI-3 — periodicidade 'mensal') — aparecem na tabela normal do mês do
    panorama, não no destaque "Sob Demanda". Não exige ter entrega sem data no catálogo (achado do
    João 13/10/2026: a PI-3 do r1r2 é 100% datada, sem nenhuma entrega sem data — quem decide se
    ela é "especial" é só a periodicidade, não a presença de uma entrega sem data)."""
    grupo = regiao.grupo_plano_trabalho
    return meta_padrao_monitoramento.objects.filter(id__in=_ids_metas_especiais(grupo)).order_by('codigo')


def metas_sem_data_liberada_no_mes(meta, ano, mes, grupo):
    """A meta (100% sem data) pode ser registrada no mês (ano, mes)? `'livre'` (padrão) sempre pode;
    `'ultimo_mes_trimestre'` só pode quando (ano, mes) é o último mês do trimestre que o contém."""
    if meta.periodicidade_sem_data != 'ultimo_mes_trimestre':
        return True
    d = _data_de(ano, mes - 1, 1)
    fim = fim_do_trimestre(d, grupo)
    return (ano, mes) == (fim.year, fim.month)


def proxima_liberacao_sem_data(meta, ano, mes, grupo):
    """Quando `metas_sem_data_liberada_no_mes` for False, diz em que (ano, mes) a meta libera —
    pra mostrar "disponível a partir de" no panorama (achado do João, 13/10/2026). Só tem sentido
    pra periodicidade 'ultimo_mes_trimestre' (a única que bloqueia algum mês hoje)."""
    fim = fim_do_trimestre(_data_de(ano, mes - 1, 1), grupo)
    return (fim.year, fim.month)


MESES_JANELA_PREENCHIMENTO = 3   # quantos meses (incluindo o corrente) ficam disponíveis pra escolha

# Primeiro mês do relatório mensal no sistema novo, por grupo (decisão do João, 29/10/2026): o que
# vem antes foi avaliado pelo sistema legado e não pode ser aberto aqui — sem isso, a janela móvel
# de 3 meses deixava setembro aberto em novembro. Padrão: outubro/2026 é o 1º mês do 4º trimestre.
# R1/R2: o 3º trimestre deles (ago–out) é do legado; outubro/2026 fica aberto SÓ COMO TESTE — no
# fim do teste, trocar para (2026, 11).
# 10/11/2026, reunião com ADAI e IBGP: agosto e setembro abertos na R1/R2 para que as ATIs possam
# registrar as metas concluídas do 3º trimestre (ago–out) no sistema, se assim decidirem (prazo do
# trimestral: 24/11). O trimestre segue em TRIMESTRES_DE_TESTE até a ATI confirmar que este registro
# vale como entrega oficial. Depois do fechamento, voltar para (2026, 11).
PRIMEIRO_MES_SISTEMA = {'padrao': (2026, 10), 'r1r2': (2026, 8)}

# Janela maior por grupo (10/11/2026): com 3 meses, em novembro a R1/R2 só via set–nov e agosto
# ficava de fora. Temporário, junto com o PRIMEIRO_MES_SISTEMA da R1/R2 acima.
MESES_JANELA_POR_GRUPO = {'r1r2': 4}


# Trimestres abertos no sistema novo SÓ COMO TESTE (29/10/2026): a avaliação oficial deles é pelo
# legado e nada lançado aqui vale. R1/R2: 3º trimestre de 2026 (ago–out), com outubro aberto para
# a ATI aprender a usar o sistema.
TRIMESTRES_DE_TESTE = {('r1r2', '3º Trimestre de 2026')}


def trimestre_de_teste(grupo, label):
    return (grupo, label) in TRIMESTRES_DE_TESTE


def mes_antes_do_sistema(ano, mes, grupo):
    """True se (ano, mes) é anterior ao primeiro mês aberto no sistema novo para o grupo."""
    primeiro = PRIMEIRO_MES_SISTEMA.get(grupo)
    return bool(primeiro) and (ano, mes) < primeiro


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
    # Não passa do mês corrente. `MESES_FUTUROS_NO_SELETOR` (0 no oficial) existe só pra testar no
    # ambiente de desenvolvimento como fica o mês seguinte (pedido do João, 29/10/2026).
    adiante = getattr(settings, 'MESES_FUTUROS_NO_SELETOR', 0)
    fim = min(_idx_data(max(datas)), _idx(hoje.year, hoje.month) + adiante)
    janela = MESES_JANELA_POR_GRUPO.get(grupo, MESES_JANELA_PREENCHIMENTO)
    ini = max(_idx_data(min(datas)), fim - (janela - 1))
    if grupo in PRIMEIRO_MES_SISTEMA:
        ini = max(ini, _idx(*PRIMEIRO_MES_SISTEMA[grupo]))
    itens = []
    for idx in range(fim, ini - 1, -1):
        ano, mes = idx // 12, idx % 12 + 1
        itens.append({'valor': mes_valor(ano, mes), 'display': mes_display(ano, mes)})
    return itens
