# -*- coding: utf-8 -*-
"""Regras do relatório mensal (Frente B) — visibilidade de campos e cálculo de nota.

Dois assuntos, os dois de APLICAÇÃO (não de banco):

1. `campos_visiveis(execucao, prazo)` — a "regra da Irla" (reflexões.csv): quais blocos do
   formulário abrem em cada combinação de STATUS DA META × SITUAÇÃO EM RELAÇÃO AO PRAZO. O banco
   guarda todos os campos; é aqui que se decide o que a tela mostra e o que ela exige.

2. `calcular_notas(registro)` — pesos e tetos vêm do Dicionário de Metas (aba "Critérios
   Gerais", `ref_finalistico/Dicionário Metas R3,R4,R5...xlsx` e `...R1 e R2...xlsx`, conferidos
   com o João em 07/10/2026 — fonte oficial, substitui a referência antiga a
   `explicação/monitoramento.md`, que não está neste repositório). A nota de quantidade sai das
   faixas de `meta_regra_quantidade`; a de qualidade, da faixa de critérios com evidência
   (`nota_qualidade`, abaixo); a de prazo (`nota_prazo`, abaixo), da régua fixa de dias de
   atraso entre `dt_entrega` e `dt_prevista`.
"""

from decimal import Decimal, ROUND_HALF_UP


# --------------------------------------------------------------------------- visibilidade

def campos_visiveis(execucao, prazo):
    """Conjunto de blocos que abrem para (execucao, prazo). Blocos possíveis:
    justificativa, espaco, metodologia, desafios, estrategias, proximos_passos, acomp_camf,
    data_entrega, criterios_qualidade, quantidade, documentacao, avaliacao, anexos.

    `anexos` = o painel e os quadros de anexo (em andamento e concluída). `documentacao` e
    `criterios_qualidade` continuam só em concluída: são o que torna o anexo EXIGIDO.

    `avaliacao` (prévia da nota + nota de prazo) e os campos de avaliação só abrem em "Concluída":
    meta em andamento não é avaliada (regra do João, 01/10). `quantidade` abre em "Concluída" mas o
    formulário ainda a esconde quando a meta não é quantitativa (JS, por `indica_quantitativa`).

    `declaracao_sem_demanda` (Fase 5, item D, redesenho 16/10/2026) NÃO depende desta matriz —
    é uma declaração independente da Execução/Prazo, mostrada na Seção 3 (Entrega e Evidências)
    sempre que a meta for elegível (`meta_padrao_monitoramento.permite_sem_demanda=True`),
    qualquer que seja o valor de `execucao`/`prazo`. Ver `portal/relatorio.py` e o JS do
    formulário — a elegibilidade decide essa visibilidade, não esta função.

    Fonte: reflexões.csv. "Não iniciada + Em atraso" não consta da planilha e foi inferida de forma
    conservadora (abre o mesmo que a antiga variante "Atenção", que saiu em 20/10/2026). A
    inferência só ADICIONA campo, nunca esconde."""
    v = set()
    if execucao == 'nao_iniciada':
        if prazo == 'atraso':
            v |= {'justificativa', 'acomp_camf'}
        return v
    if execucao == 'em_andamento':
        # `anexos` (25/11/2026, pedido do Paulo): a ATI guarda documentos ao longo dos meses. Só os
        # QUADROS de anexo — sem data de entrega, quantidade nem nota, e nada disso é exigido.
        v |= {'espaco', 'metodologia', 'desafios', 'estrategias', 'proximos_passos', 'acomp_camf',
              'anexos', 'anexos_andamento'}
        return v
    if execucao == 'concluida':
        v |= {'espaco', 'metodologia', 'desafios', 'estrategias',
              'data_entrega', 'criterios_qualidade', 'quantidade', 'documentacao', 'avaliacao',
              'anexos'}
        # "Dentro do prazo" fecha próximos passos e acompanhamento (reflexões.csv); "Em atraso" os
        # abre.
        if prazo != 'dentro':
            v |= {'proximos_passos', 'acomp_camf'}
        return v
    return v


def mapa_visibilidade():
    """Todas as combinações → lista de blocos, para o JavaScript do formulário mostrar/esconder sem
    ida ao servidor. Chave 'execucao|prazo'."""
    execs = ['nao_iniciada', 'em_andamento', 'concluida']
    prazos = ['dentro', 'atraso']
    return {f'{e}|{p}': sorted(campos_visiveis(e, p)) for e in execs for p in prazos}


def sugerir_situacao_prazo(dt_prevista, hoje):
    """US-4.4 (20/10/2026): a "Situação em relação ao prazo" já abre sugerida, comparando a data
    prevista da entrega com o dia em que a ATI está preenchendo — até a data prevista (inclusive)
    é "dentro", depois é "atraso". Sem data prevista (prazo relativo, sob demanda) não há o que
    comparar: devolve None e o campo abre em branco. É só sugestão — a ATI pode trocar."""
    if dt_prevista is None:
        return None
    return 'dentro' if hoje <= dt_prevista else 'atraso'


def situacao_prazo_de_entrega(dt_entrega, dt_prevista):
    """Pedido do João, 22/10/2026: fonte ÚNICA de verdade pra "Situação em relação ao prazo"
    quando já existe uma data de entrega REAL — diferente de `sugerir_situacao_prazo` (acima), que
    só é um palpite inicial por "hoje" enquanto não há data de entrega nenhuma. Aqui é dado real:
    entrega posterior à data prevista é "atraso", senão "dentro". Aceita string ISO ou `date` nos
    dois parâmetros, igual `nota_prazo` (abaixo) — quem chama (`portal/relatorio.py`) usa isso no
    SERVIDOR, no momento de salvar, pra não depender só do preview em JS do formulário (que roda a
    mesma conta, mas só pra feedback instantâneo — JS desligado, autosave ou qualquer requisição
    fora do navegador passariam por baixo dele). Sem as duas datas, devolve None — quem chama
    mantém o que já estava (ex. a sugestão por "hoje", acima, só vale enquanto não há entrega)."""
    from datetime import date as _date
    from django.utils.dateparse import parse_date

    def _as_date(v):
        if v is None or isinstance(v, _date):
            return v
        return parse_date(v)

    dt_entrega = _as_date(dt_entrega)
    dt_prevista = _as_date(dt_prevista)
    if dt_entrega is None or dt_prevista is None:
        return None
    return 'atraso' if dt_entrega > dt_prevista else 'dentro'


def sugerir_situacao_execucao(dt_prevista, periodo_avaliatorio):
    """Pedido do João, 22/10/2026: a Execução também abre sugerida (nunca travada), a partir do MÊS
    de vencimento da entrega comparado ao mês do relatório sendo preenchido (`periodo_avaliatorio`,
    tupla (ano, mes) — não o dia de hoje, diferente de `sugerir_situacao_prazo`):

    - vencimento DENTRO do mês do relatório → "Concluída" (é o que já era esperado para aquele mês).
    - vencimento em mês FUTURO (a ATI abriu a ficha adiantada, prévia) → "Em andamento".
    - vencimento em mês PASSADO (já vencida sem registro) → sem sugestão (None) — isso é terreno
      do carry-over (Fase 4), tratado à parte, não por esta sugestão.
    - sem data prevista (sob demanda) → sem sugestão (None): não há "mês de vencimento" a comparar.

    É só sugestão, pré-selecionada no campo — a ATI pode trocar livremente, e só passa a valer de
    verdade quando ela salva o rascunho."""
    if dt_prevista is None or periodo_avaliatorio is None:
        return None
    ano_p, mes_p = periodo_avaliatorio
    mes_prevista = (dt_prevista.year, dt_prevista.month)
    mes_periodo = (ano_p, mes_p)
    if mes_prevista == mes_periodo:
        return 'concluida'
    if mes_prevista > mes_periodo:
        return 'em_andamento'
    return None


# --------------------------------------------------------------------------- nota

def _q(valor):
    return Decimal(valor).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def pesos(indica_quantitativa, com_pesquisa):
    """(peso_prazo, peso_quantidade, peso_qualidade). Fonte: monitoramento.md.
    Com pesquisa somam 0,85 (os 0,15 restantes são a nota de satisfação, manual) → teto 8,5.
    Sem pesquisa somam 1,0 → teto 10."""
    if com_pesquisa:
        return (Decimal('0.35'), Decimal('0.35'), Decimal('0.15')) if indica_quantitativa \
            else (Decimal('0.70'), Decimal('0'), Decimal('0.15'))
    return (Decimal('0.35'), Decimal('0.35'), Decimal('0.30')) if indica_quantitativa \
        else (Decimal('0.70'), Decimal('0'), Decimal('0.30'))


def nota_quantidade(meta_padrao, regiao, valor):
    """A nota da faixa de `meta_regra_quantidade` em que `valor` cai, para esta meta e região.
    `None` se a meta não é quantitativa, não há faixa, ou `valor` é nulo."""
    from camf.models import meta_regra_quantidade
    if valor is None or not meta_padrao.indica_quantitativa:
        return None
    valor = Decimal(valor)
    for faixa in meta_regra_quantidade.objects.filter(
            meta_padrao_monitoramento=meta_padrao, regiao=regiao):
        acima = faixa.valor_min is None or valor >= faixa.valor_min
        abaixo = faixa.valor_max is None or valor <= faixa.valor_max
        if acima and abaixo:
            return faixa.nota
    return None


def nota_prazo(registro):
    """Régua fixa de dias de atraso entre `dt_entrega` (real) e `dt_prevista` (catálogo):
    no prazo = 10; até 10 dias de atraso = 9; até 20 = 8; até 30 = 7; mais de 30 dias mas ainda
    dentro do período avaliatório (trimestre de `dt_prevista`) = 6; fora do período = 0.

    `None` quando falta `dt_entrega` — nada foi relatado ainda, nada a avaliar.

    Meta sem `dt_prevista` cadastrada (sem cronograma próprio, ex. depende de calendário de
    terceiros) mas já com `dt_entrega`: nota automática **10**, igual ao sistema legado — fica
    documentado nas evidências (espaços participativos preparatórios/decisórios/devolutivos
    dentro do ciclo da Entidade Gestora), sujeito a ajuste manual pela CAMF no módulo de revisão
    se a data não for considerada válida (achado do João, 14/10/2026 — vale pra qualquer meta sem
    data prevista, não só Anexo I.1/Cáritas)."""
    from datetime import date as _date
    from django.utils.dateparse import parse_date

    def _as_date(v):
        if v is None or isinstance(v, _date):
            return v
        return parse_date(v)

    dt_entrega = _as_date(registro.dt_entrega)
    dt_prevista = _as_date(registro.dt_prevista)
    if dt_entrega is None:
        return None
    if dt_prevista is None:
        return Decimal('10')
    atraso = (dt_entrega - dt_prevista).days
    if atraso <= 0:
        return Decimal('10')
    if atraso <= 10:
        return Decimal('9')
    if atraso <= 20:
        return Decimal('8')
    if atraso <= 30:
        return Decimal('7')
    from camf.catalogo_datas import fim_do_trimestre
    grupo = registro.meta_padrao_monitoramento.grupo_plano_trabalho
    fim = fim_do_trimestre(dt_prevista, grupo)
    return Decimal('6') if dt_entrega <= fim else Decimal('0')


def nota_qualidade(registro, recusados=None):
    """Por faixa de critérios atendidos (fonte: Dicionário de Metas, aba "Critérios Gerais",
    confirmado com o João em 07/10/2026 — substitui a fórmula contínua antiga, que estava
    errada): 100% atendidos = 10; no mínimo 50% = 7; abaixo de 50% (mas acima de 0%) = 4;
    nenhum atendido = 0. "Atendido" = tem evidência do tipo 'criterio' apontando para aquele
    critério. Sem critério exigido, devolve None (não entra na conta).

    `recusados` (Fase 5, item B, per-critério — 17/10/2026): conjunto opcional de ids de
    `criterio_qualidade_meta` que a CAMF recusou nesta revisão (`registro_entrega_criterio_revisao`,
    aceito=False) mesmo havendo evidência anexada — saem da contagem de "atendidos". `None`
    (padrão) preserva o comportamento de sempre, usado pelo lado da ATI."""
    from camf.models import registro_entrega_evidencia
    total = registro.meta_padrao_monitoramento.criterios_qualidade.count()
    if total == 0:
        return None
    ids_atendidos = set(registro_entrega_evidencia.objects
                        .filter(registro_entrega=registro, tipo='criterio',
                                criterio_qualidade_meta__isnull=False)
                        .values_list('criterio_qualidade_meta', flat=True).distinct())
    if recusados:
        ids_atendidos -= set(recusados)
    atendidos = len(ids_atendidos)
    fracao = Decimal(min(atendidos, total)) / Decimal(total)
    if fracao >= 1:
        return Decimal('10')
    if fracao >= Decimal('0.5'):
        return Decimal('7')
    if fracao > 0:
        return Decimal('4')
    return Decimal('0')


def calcular_notas(registro, com_pesquisa=True, recusados=None):
    """Devolve dict com nota_prazo, nota_qualidade, nota_quantidade, nota_item (com pesquisa, teto
    8,5) e nota_item_sem_pesquisa (teto 10). Não grava nada — quem chama decide persistir.
    `recusados`: ver `nota_qualidade` (per-critério, Fase 5 item B) — repassado direto."""
    meta = registro.meta_padrao_monitoramento
    n_prazo = nota_prazo(registro)
    n_qual = nota_qualidade(registro, recusados=recusados)
    n_quant = nota_quantidade(meta, registro.regiao, registro.qtd_metas_aplicadas)

    prazo = Decimal(n_prazo) if n_prazo is not None else Decimal('0')
    qual = Decimal(n_qual) if n_qual is not None else Decimal('0')
    quant = Decimal(n_quant) if n_quant is not None else Decimal('0')

    def composto(com_pesq, teto):
        wp, wq, wql = pesos(meta.indica_quantitativa, com_pesq)
        soma = prazo * wp + quant * wq + qual * wql
        return _q(min(soma, Decimal(teto)))

    return {
        'nota_prazo': n_prazo,
        'nota_qualidade': n_qual,
        'nota_quantidade': n_quant,
        'nota_item': composto(True, '8.5'),
        'nota_item_sem_pesquisa': composto(False, '10'),
    }
