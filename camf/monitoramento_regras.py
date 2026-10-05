# -*- coding: utf-8 -*-
"""Regras do relatório mensal (Frente B) — visibilidade de campos e cálculo de nota.

Dois assuntos, os dois de APLICAÇÃO (não de banco):

1. `campos_visiveis(execucao, prazo)` — a "regra da Irla" (reflexões.csv): quais blocos do
   formulário abrem em cada combinação de STATUS DA META × SITUAÇÃO EM RELAÇÃO AO PRAZO. O banco
   guarda todos os campos; é aqui que se decide o que a tela mostra e o que ela exige.

2. `calcular_notas(registro)` — a fórmula documentada em `explicação/monitoramento.md`. Pesos e
   tetos são conhecidos; a nota de quantidade sai das faixas de `meta_regra_quantidade`; a de
   qualidade, da fração de critérios com evidência. A nota de PRAZO fica como entrada (o campo
   `registro_entrega.nota_prazo`) — a régua exata de prazo e a pergunta J5 (÷2/÷3 dos Quadros 7/8)
   ainda estão em aberto (ver perguntas.md), então não a inventamos aqui.
"""

from decimal import Decimal, ROUND_HALF_UP


# --------------------------------------------------------------------------- visibilidade

def campos_visiveis(execucao, prazo):
    """Conjunto de blocos que abrem para (execucao, prazo). Blocos possíveis:
    justificativa, espaco, metodologia, desafios, estrategias, proximos_passos, acomp_camf,
    data_entrega, criterios_qualidade, quantidade, documentacao, avaliacao.

    `avaliacao` (prévia da nota + nota de prazo) e os campos de avaliação só abrem em "Concluída":
    meta em andamento não é avaliada (regra do João, 01/10). `quantidade` abre em "Concluída" mas o
    formulário ainda a esconde quando a meta não é quantitativa (JS, por `indica_quantitativa`).

    Fonte: reflexões.csv. Duas combinações não constam da planilha e foram inferidas de forma
    conservadora (abrem o mesmo que a variante "Atenção"/"Em atraso"): "Não iniciada + Em atraso"
    e "Em andamento/Concluída + Atenção". A inferência só ADICIONA campo, nunca esconde."""
    v = set()
    if execucao == 'nao_iniciada':
        if prazo in ('atencao', 'atraso'):
            v |= {'justificativa', 'acomp_camf'}
        return v
    if execucao == 'em_andamento':
        v |= {'espaco', 'metodologia', 'desafios', 'estrategias', 'proximos_passos', 'acomp_camf'}
        return v
    if execucao == 'concluida':
        v |= {'espaco', 'metodologia', 'desafios', 'estrategias',
              'data_entrega', 'criterios_qualidade', 'quantidade', 'documentacao', 'avaliacao'}
        # "Dentro do prazo" fecha próximos passos e acompanhamento (reflexões.csv); qualquer outro
        # prazo (atraso/atenção) os abre.
        if prazo != 'dentro':
            v |= {'proximos_passos', 'acomp_camf'}
        return v
    return v


def mapa_visibilidade():
    """Todas as combinações → lista de blocos, para o JavaScript do formulário mostrar/esconder sem
    ida ao servidor. Chave 'execucao|prazo'."""
    execs = ['nao_iniciada', 'em_andamento', 'concluida']
    prazos = ['dentro', 'atencao', 'atraso']
    return {f'{e}|{p}': sorted(campos_visiveis(e, p)) for e in execs for p in prazos}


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


def nota_qualidade(registro):
    """10 × (critérios atendidos ÷ critérios exigidos). "Atendido" = tem evidência do tipo
    'criterio' apontando para aquele critério. Sem critério exigido, devolve None (não entra na
    conta)."""
    from camf.models import registro_entrega_evidencia
    total = registro.meta_padrao_monitoramento.criterios_qualidade.count()
    if total == 0:
        return None
    atendidos = (registro_entrega_evidencia.objects
                 .filter(registro_entrega=registro, tipo='criterio',
                         criterio_qualidade_meta__isnull=False)
                 .values('criterio_qualidade_meta').distinct().count())
    return _q(Decimal(min(atendidos, total)) / Decimal(total) * 10)


def calcular_notas(registro, com_pesquisa=True):
    """Devolve dict com nota_prazo (passada adiante), nota_qualidade, nota_quantidade, nota_item
    (com pesquisa, teto 8,5) e nota_item_sem_pesquisa (teto 10). Não grava nada — quem chama decide
    persistir. A nota de prazo é o campo `registro.nota_prazo`, tratado como entrada."""
    meta = registro.meta_padrao_monitoramento
    n_prazo = registro.nota_prazo if registro.nota_prazo is not None else Decimal('0')
    n_qual = nota_qualidade(registro)
    n_quant = nota_quantidade(meta, registro.regiao, registro.qtd_metas_aplicadas)

    prazo = Decimal(n_prazo)
    qual = Decimal(n_qual) if n_qual is not None else Decimal('0')
    quant = Decimal(n_quant) if n_quant is not None else Decimal('0')

    def composto(com_pesq, teto):
        wp, wq, wql = pesos(meta.indica_quantitativa, com_pesq)
        soma = prazo * wp + quant * wq + qual * wql
        return _q(min(soma, Decimal(teto)))

    return {
        'nota_prazo': _q(prazo),
        'nota_qualidade': n_qual,
        'nota_quantidade': n_quant,
        'nota_item': composto(True, '8.5'),
        'nota_item_sem_pesquisa': composto(False, '10'),
    }
