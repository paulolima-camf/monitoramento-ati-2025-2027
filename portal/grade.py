"""
Grade tipo planilha — o motor por trás das telas de edição em lote do portal (Fase 2).

Por que existe: o CRUD do portal era **uma linha por vez**. Um plano de trabalho tem ~1.088
linhas de `orcamento_rubrica`; preencher isso um formulário de cada vez é inviável, e IBGP e ADAI
não têm equipe de TI pra mandar SQL. A grade resolve isso sem trazer nenhuma biblioteca de fora:
HTML de tabela + `portal/static/portal/grade.js` (JS puro).

Dois modos, declarados em `portal/tabelas.py`:

- **genérica** — uma linha da tela vira uma linha no banco.
- **mês a mês** — uma linha da tela é `chave + um valor por mês do ciclo`, e o salvamento gera
  **uma linha no banco por mês preenchido**. É como o plano de trabalho já é montado em Excel, e
  é o que torna as 1.088 linhas viáveis: 2 rubricas × 12 meses = 2 linhas na tela, 24 no banco.

O que este módulo faz: descrever as colunas (incluindo as opções de cada FK, **já filtradas pela
ATI logada**), ler o POST de volta em linhas, e devolver a grade re-renderizada com o erro
pintado na célula certa. Quem valida e grava continua sendo `portal/importador.py` — a grade não
tem caminho próprio até o banco.
"""

import re
from datetime import date

from django.db import models as djm

# Acima disso, o `<select>` vira campo de texto pro ID (o CBO tem 2.694 linhas — renderizar isso
# em toda linha da grade travaria o navegador). Não é o caso de nenhuma tabela com grade hoje,
# mas o limite existe pra não virar um bug quando alguém acrescentar uma.
LIMITE_OPCOES_SELECT = 400

LINHAS_PADRAO = 6
MAX_LINHAS = 400

# Ciclo 2025-2027: execução física de maio/2026 a agosto/2027. É só o padrão da tela — a ATI
# escolhe o intervalo que o plano dela usa (a NACAB, por Termo Aditivo, vai de mai/26 a mai/27).
MES_INICIO_PADRAO = '2026-05'
MES_FIM_PADRAO = '2027-08'
MAX_MESES = 36

NOMES_MES = ('jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez')

VALOR_AMBIGUO = object()


class Coluna:
    def __init__(self, campo, rotulo, tipo, opcoes=None, obrigatorio=False, aviso=''):
        self.campo = campo            # nome do campo no model (ex.: 'plano')
        self.attname = None           # nome da coluna no banco (ex.: 'plano_id') — setado abaixo
        self.rotulo = rotulo
        self.tipo = tipo              # select | texto | decimal | inteiro | data | bool
        self.opcoes = opcoes or []
        self.obrigatorio = obrigatorio
        self.aviso = aviso

    @property
    def eh_select(self):
        return self.tipo in ('select', 'bool')

    @property
    def classe_css(self):
        return f'col-{self.tipo}'


def _opcoes_de_fk(tabela, campo, insts):
    resolver = tabela.fk_restritas.get(campo.name)
    qs = resolver(insts) if resolver else campo.related_model.objects.all()
    if qs.count() > LIMITE_OPCOES_SELECT:
        return None
    return [(str(obj.pk), str(obj)) for obj in qs]


def _tipo_do_campo(campo):
    if isinstance(campo, djm.BooleanField):
        return 'bool'
    if isinstance(campo, djm.DateField):
        return 'data'
    if isinstance(campo, (djm.DecimalField, djm.FloatField)):
        return 'decimal'
    if isinstance(campo, djm.IntegerField):
        return 'inteiro'
    return 'texto'


def colunas_grade(tabela, insts, campos=None):
    """Descreve as colunas da grade. `campos` limita a lista (usado pela grade mês a mês, que só
    mostra os campos-chave)."""
    nomes = campos if campos is not None else tabela.campos_form
    colunas = []
    for nome in nomes:
        campo = tabela.model._meta.get_field(nome)
        obrigatorio = not (campo.blank or campo.null)
        if campo.is_relation:
            opcoes = _opcoes_de_fk(tabela, campo, insts)
            if opcoes is None:
                coluna = Coluna(nome, campo.verbose_name, 'inteiro', obrigatorio=obrigatorio,
                                aviso='catálogo grande demais pra lista — informe o ID')
            else:
                coluna = Coluna(nome, campo.verbose_name, 'select', opcoes=opcoes, obrigatorio=obrigatorio)
        elif isinstance(campo, djm.BooleanField):
            coluna = Coluna(nome, campo.verbose_name, 'bool',
                            opcoes=[('0', 'Não'), ('1', 'Sim')], obrigatorio=False)
        else:
            coluna = Coluna(nome, campo.verbose_name, _tipo_do_campo(campo), obrigatorio=obrigatorio)
        coluna.attname = campo.attname
        colunas.append(coluna)
    return colunas


# --------------------------------------------------------------------------- números


_RE_SO_DIGITOS = re.compile(r'^\d+$')


def normalizar_decimal(texto):
    """"12.500,00", "R$ 12.500,00" e "12500.00" viram "12500.00".

    Quem preenche vem do Excel em português: separador de milhar é ponto e decimal é vírgula. Se
    a gente entregasse isso cru pro Django, `12.500,00` daria erro (ok) mas **`1.234` viraria
    1,234 silenciosamente** — que é exatamente o tipo de corrupção calada que este projeto já
    pagou caro (ver `system_design.md`). Por isso o caso ambíguo devolve `VALOR_AMBIGUO` e vira
    erro na célula, em vez de um palpite.
    """
    t = str(texto).replace('R$', '').replace('\xa0', '').replace(' ', '').strip()
    if not t:
        return t
    sinal = '-' if t.startswith('-') else ''
    t = t.lstrip('+-')
    tem_virgula, tem_ponto = ',' in t, '.' in t
    if tem_virgula and tem_ponto:
        if t.rfind(',') > t.rfind('.'):
            t = t.replace('.', '').replace(',', '.')   # 1.234,56
        else:
            t = t.replace(',', '')                     # 1,234.56
    elif tem_virgula:
        t = t.replace(',', '.')                        # 1234,56
    elif t.count('.') > 1:
        t = t.replace('.', '')                         # 1.234.567
    elif tem_ponto:
        inteiro, frac = t.rsplit('.', 1)
        if len(frac) == 3 and _RE_SO_DIGITOS.match(inteiro) and _RE_SO_DIGITOS.match(frac):
            return VALOR_AMBIGUO                       # 1.234 — milhar ou decimal? não adivinhamos
    return sinal + t


def _converter(coluna, bruto):
    """Devolve (valor, erro_ou_None). Valor vazio vira None."""
    if bruto is None:
        return None, None
    valor = bruto.strip()
    if valor == '':
        return None, None
    if coluna.tipo == 'decimal':
        convertido = normalizar_decimal(valor)
        if convertido is VALOR_AMBIGUO:
            return None, (f'"{valor}" é ambíguo: o ponto pode ser milhar ou decimal. '
                          f'Escreva {valor.replace(".", "")} (milhar) ou {valor}0 (decimal).')
        return convertido, None
    if coluna.tipo == 'inteiro':
        limpo = valor.replace('.', '').replace(' ', '')
        return limpo, None
    return valor, None


# --------------------------------------------------------------------------- meses


def _parse_aaaamm(texto, padrao):
    try:
        ano, mes = str(texto).split('-')
        ano, mes = int(ano), int(mes)
        if 2000 <= ano <= 2099 and 1 <= mes <= 12:
            return ano, mes
    except (ValueError, AttributeError):
        pass
    ano, mes = padrao.split('-')
    return int(ano), int(mes)


def intervalo_de_meses(mes_inicio, mes_fim):
    """[(ano, mes, 'mai/26', 'm-2026-5'), ...] — vazio nunca, sempre pelo menos um mês."""
    ano_i, mes_i = _parse_aaaamm(mes_inicio, MES_INICIO_PADRAO)
    ano_f, mes_f = _parse_aaaamm(mes_fim, MES_FIM_PADRAO)
    if (ano_f, mes_f) < (ano_i, mes_i):
        ano_f, mes_f = ano_i, mes_i
    meses = []
    ano, mes = ano_i, mes_i
    while (ano, mes) <= (ano_f, mes_f) and len(meses) < MAX_MESES:
        meses.append({
            'ano': ano, 'mes': mes,
            'rotulo': f'{NOMES_MES[mes - 1]}/{str(ano)[2:]}',
            'chave': f'm-{ano}-{mes}',
            # Faixa alternada a cada 3 colunas: 12 meses idênticos lado a lado viram um paredão,
            # e a pessoa perde a conta de qual coluna está preenchendo. O trimestre é o ritmo
            # natural aqui porque é como o acompanhamento da CAMF é reportado.
            'tri_par': (len(meses) // 3) % 2 == 1,
        })
        mes += 1
        if mes == 13:
            ano, mes = ano + 1, 1
    return meses


def rotulo_intervalo(meses):
    if not meses:
        return ''
    if len(meses) == 1:
        return meses[0]['rotulo']
    return f"{meses[0]['rotulo']} a {meses[-1]['rotulo']} ({len(meses)} meses)"


# --------------------------------------------------------------------------- POST -> linhas


def _num_linhas(post):
    try:
        return max(0, min(MAX_LINHAS, int(post.get('num_linhas', 0))))
    except (TypeError, ValueError):
        return 0


def ler_grade_generica(post, colunas):
    """Devolve (linhas, erros_por_linha_tela, brutos).

    - `linhas`: lista de dicts {attname: valor} pronta pro importador (só linhas preenchidas)
    - `erros_por_linha_tela`: {idx_tela: {attname: [msg]}} de erros de conversão (número ambíguo)
    - `brutos`: lista com o que foi digitado, por linha da tela (pra re-renderizar)
    """
    total = _num_linhas(post)
    brutos, linhas, origens, erros = [], [], [], {}
    for i in range(total):
        bruto = {c.attname: (post.get(f'c-{i}-{c.attname}') or '').strip() for c in colunas}
        brutos.append(bruto)
        if not any(bruto.values()):
            continue
        linha = {}
        for coluna in colunas:
            valor, erro = _converter(coluna, bruto[coluna.attname])
            if erro:
                erros.setdefault(i, {}).setdefault(coluna.attname, []).append(erro)
            linha[coluna.attname] = valor
        linhas.append(linha)
        origens.append((i, None))
    return brutos, linhas, origens, erros


def ler_grade_meses(post, tabela, colunas_chave, meses):
    """Explode a grade mês a mês em uma linha por mês preenchido.

    Devolve (brutos, linhas, origens, erros). `brutos[i]` tem `chave` (dict attname->str) e
    `meses` (dict 'm-2026-5' -> str). `origens[k] = (idx_tela, 'm-2026-5')` — é o que permite ao
    importador devolver o erro exatamente na célula do mês, e não numa lista genérica no fim.
    """
    config = tabela.grade_meses
    campo_valor = tabela.model._meta.get_field(config.campo_valor)
    coluna_valor = Coluna(config.campo_valor, config.rotulo_valor, _tipo_do_campo(campo_valor))
    coluna_valor.attname = campo_valor.attname

    total = _num_linhas(post)
    brutos, linhas, origens, erros = [], [], [], {}
    for i in range(total):
        chave_bruta = {c.attname: (post.get(f'c-{i}-{c.attname}') or '').strip() for c in colunas_chave}
        meses_brutos = {m['chave']: (post.get(f'm-{i}-{m["ano"]}-{m["mes"]}') or '').strip() for m in meses}
        brutos.append({'chave': chave_bruta, 'meses': meses_brutos})

        tem_chave = any(chave_bruta.values())
        preenchidos = [m for m in meses if meses_brutos[m['chave']] != '']
        if not tem_chave and not preenchidos:
            continue
        if tem_chave and not preenchidos:
            erros.setdefault(i, {}).setdefault('__linha__', []).append(
                'Linha sem nenhum valor de mês — preencha ao menos um mês ou apague a linha.')
            continue
        if preenchidos and not tem_chave:
            erros.setdefault(i, {}).setdefault('__linha__', []).append(
                'Linha com valor de mês mas sem identificação — preencha as primeiras colunas.')
            continue

        chave_convertida = {}
        for coluna in colunas_chave:
            valor, erro = _converter(coluna, chave_bruta[coluna.attname])
            if erro:
                erros.setdefault(i, {}).setdefault(coluna.attname, []).append(erro)
            chave_convertida[coluna.attname] = valor

        for m in preenchidos:
            valor, erro = _converter(coluna_valor, meses_brutos[m['chave']])
            if erro:
                erros.setdefault(i, {}).setdefault(m['chave'], []).append(erro)
                continue
            linha = dict(chave_convertida)
            linha['ano'] = str(m['ano'])
            linha['mes'] = str(m['mes'])
            linha[coluna_valor.attname] = valor
            for attname, padrao in config.defaults.items():
                linha.setdefault(attname, padrao)
            linhas.append(linha)
            origens.append((i, m['chave']))
    return brutos, linhas, origens, erros


# --------------------------------------------------------------------------- linhas -> template


def _celula(coluna, valor, erros):
    return {
        'coluna': coluna,
        'valor': valor if valor is not None else '',
        'erros': erros or [],
        'tem_erro': bool(erros),
    }


def render_generica(colunas, brutos, erros_por_linha, minimo=LINHAS_PADRAO):
    """Monta a estrutura que o template desenha. `brutos` vazio => grade nova com `minimo` linhas."""
    if not brutos:
        brutos = [{c.attname: '' for c in colunas} for _ in range(minimo)]
    linhas = []
    for i, bruto in enumerate(brutos):
        erros_linha = erros_por_linha.get(i, {})
        linhas.append({
            'idx': i,
            'erros_gerais': erros_linha.get('__linha__', []),
            'celulas': [_celula(c, bruto.get(c.attname, ''), erros_linha.get(c.attname)) for c in colunas],
        })
    return linhas


def render_meses(colunas_chave, meses, brutos, erros_por_linha, minimo=LINHAS_PADRAO):
    if not brutos:
        brutos = [{'chave': {c.attname: '' for c in colunas_chave},
                   'meses': {m['chave']: '' for m in meses}} for _ in range(minimo)]
    linhas = []
    for i, bruto in enumerate(brutos):
        erros_linha = erros_por_linha.get(i, {})
        celulas_chave = [_celula(c, bruto['chave'].get(c.attname, ''), erros_linha.get(c.attname))
                         for c in colunas_chave]
        celulas_mes = []
        for m in meses:
            valor = bruto['meses'].get(m['chave'], '')
            celulas_mes.append({
                'mes': m,
                'valor': valor,
                'erros': erros_linha.get(m['chave'], []),
                'tem_erro': bool(erros_linha.get(m['chave'])),
            })
        linhas.append({
            'idx': i,
            'erros_gerais': erros_linha.get('__linha__', []),
            'celulas': celulas_chave,
            'celulas_mes': celulas_mes,
        })
    return linhas


def contar_erros(erros_por_linha):
    return sum(len(msgs) for linha in erros_por_linha.values() for msgs in linha.values())


def hoje_iso():
    return date.today().isoformat()
