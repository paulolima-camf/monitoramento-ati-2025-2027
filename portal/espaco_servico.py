# -*- coding: utf-8 -*-
"""Serviço compartilhado do espaço participativo — a normalização e a gravação em UM lugar só.

POR QUE ESTE MÓDULO EXISTE (Frente A do finalístico, 30/09/2026)
----------------------------------------------------------------
A ATI passa a registrar espaço participativo pelo portal (upload de CSV como forma principal,
formulário manual como reserva). A lógica de transformar UMA linha lógica — com os três campos que
chegam agregados numa célula só (`comunidade`, `equipe_executora`, `id_participantes`) — em um
`espaco_participativo` + suas filhas normalizadas já existia dentro do comando
`importar_espaco_participativo` (que a CAMF roda). Duplicar isso na view seria manter a mesma regra
em dois lugares e deixá-los divergir.

Então a regra mora aqui, e os dois consumidores importam daqui:
  · `ati_acomp/management/commands/importar_espaco_participativo.py` (a CAMF, em lote, da planilha)
  · `portal/espaco.py` (a ATI, pelo portal — upload e formulário manual)

O QUE ESTE MÓDULO **NÃO** MUDA
------------------------------
Nenhum schema. As tabelas do espaço participativo (`espaco_participativo` + as 4 de apoio) já
existem desde 14/08/2026. A "lista fixa" de função (item 3 do plano — o "Adicionário") e de origem
da demanda (item 4) vivem SÓ na interface, como sugestão — os campos continuam texto no banco, como
o `db_comment` deles já previa. É a opção (a) do plano: manter texto, oferecer lista na UI.

O `id` do `espaco_participativo` sai no bloco de milhão da ATI (regra de 25/09/2026, a mesma dos
outros registros criados pelo portal — ver `portal/ids_bloco.py`). As filhas cascateiam do pai pela
FK e não precisam de bloco próprio: o dono de cada linha é o pai, e o pai já está no bloco.
"""

import csv
import datetime
import io
import re
from dataclasses import dataclass, field
from zoneinfo import ZoneInfo

from django.db import transaction

from ati_camf.blocos import faixa as faixa_do_bloco, proximo_id_livre
from ati_camf.management.commands.seed_espaco_participativo_catalogo import NORMALIZA_CATEGORIA
from ati_camf.models import (TIPO_PLANO_CHOICES, categoria_espaco_participativo, instituicao_regiao,
                             plano, regiao as m_regiao)
from ati_orc.models import atividade as m_atividade
from ati_acomp.models import (
    espaco_participativo, espaco_participativo_atividade,
    espaco_participativo_comunidade, espaco_participativo_participante,
    espaco_participativo_profissional, participante,
)
from camf.models import comunidade

# `modalidade` da tela chega em português; o banco guarda o valor curto (choices do model).
MODALIDADES = {
    'presencial': 'presencial', 'virtual': 'virtual',
    'híbrida': 'hibrida', 'hibrida': 'hibrida',
}
COMUNIDADE_IGNORAR = {'N/A', 'NA', '-', ''}

# Item 3 do plano ("Adicionário") e item 4 (origem da demanda): listas fixas oferecidas na UI.
# NÃO são catálogo no banco — o campo continua texto. Servem de sugestão (datalist/select); a ATI
# pode digitar fora da lista. Fonte das funções: composição de equipe que a planilha da NACAB traz;
# fonte das origens: os valores reais do campo `origem_demanda` (ver db_comment do model).
FUNCOES_SUGERIDAS = [
    'Facilitador', 'Relatoria', 'Acompanhamento técnico', 'Coordenação',
    'Assessoria jurídica', 'Assessoria técnica', 'Mobilização', 'Apoio logístico',
    'Psicossocial', 'Comunicação',
]
ORIGENS_DEMANDA_SUGERIDAS = [
    'Demanda de Atingidos', 'Demanda de Outros Atores', 'Demanda da ATI',
    'Demanda das Instituições de Justiça', 'Demanda da CAMF',
]

# Cabeçalho canônico do CSV/planilha.
#
# 21/10/2026 (decisão do Paulo): plano e atividade voltam a ser OBRIGATÓRIOS e resolvidos na hora
# do envio — fim do texto livre de 08/10 (`plano_bruto`/`atividade_bruta`) e da tela "Vincular
# espaços participativos", que a CAMF achou inútil. A atividade é identificada por REGIÃO + PLANO
# + CÓDIGO, como está no documento do plano de trabalho (ex.: R3 · Anexo I.1 · MA04): só o código
# não basta — no Guaicuy o mesmo código existe no Anexo I.1 e na PI, e R4/R5 repetem os códigos.
# Código que não existe = linha recusada, com a lista de códigos válidos daquele plano.
COLUNAS = [
    'regiao', 'plano', 'atividade', 'categoria_atividade', 'modalidade_atividade',
    'municipio', 'origem_demanda', 'inicio', 'fim', 'n_participantes', 'total_profissionais',
    'pautas', 'encaminhamento_demandas', 'comunidade', 'equipe_executora', 'id_participantes',
    'atividades_secundarias', 'observacao',
]

# Nomes antigos de coluna que continuam aceitos — planilha montada no modelo de 08/10 não quebra.
_SINONIMOS = {
    'plano': ('plano', 'plano_bruto'),
    'atividade': ('atividade', 'atividade_bruta'),
}

# Uma linha de exemplo, para o download de modelo (feedback do Paulo, 28/09).
EXEMPLO_LINHA = {
    'regiao': 'R3',
    'plano': 'Anexo I.1',
    'atividade': 'MA04',
    'categoria_atividade': 'Comissão',
    'modalidade_atividade': 'Presencial',
    'municipio': 'Paraopeba',
    'origem_demanda': 'Demanda de Atingidos',
    'inicio': '2026-05-04 09:00',
    'fim': '2026-05-04 12:00',
    'n_participantes': '18',
    'total_profissionais': '3',
    'pautas': 'Apresentação do plano de trabalho e escuta das demandas da comunidade',
    'encaminhamento_demandas': 'Agendar visita técnica à comunidade em junho. Demanda de acesso à água.',
    'comunidade': 'Shopping da Minhoca: 12;Lagoinha e Adjacências: 6',
    'equipe_executora': 'Facilitador: 2;Relatoria: 1',
    'id_participantes': '15378,15359,14184',
    'atividades_secundarias': 'MA05;MA07',
    'observacao': '',
}


def _norm(v):
    return re.sub(r'\s+', ' ', str(v)).strip() if v is not None else ''


def normalizar_categoria(v):
    """Mesma padronização que o seed do catálogo aplicou (P14) — sem ela, o nome bruto da planilha
    ("Atividades Internas (Equipe Nacab)") não casa com o catálogo gravado."""
    bruto = _norm(v)
    return NORMALIZA_CATEGORIA.get(bruto, bruto)


def pares(bruto):
    """`"Nome: 19;Outro: 4"` -> [("Nome", 19), ("Outro", 4)]. Sem número, quantidade = None."""
    out = []
    for parte in str(bruto or '').split(';'):
        parte = _norm(parte)
        if not parte or parte in COMUNIDADE_IGNORAR:
            continue
        m = re.match(r'^(.*?):\s*(\d+)\s*$', parte)
        if m:
            out.append((_norm(m.group(1)), int(m.group(2))))
        else:
            out.append((parte, None))
    return out


def _ids(bruto):
    """Separador ';' (padrão histórico — Comunidades e Equipe continuam só com ';') ou ',' (o
    "Novo Modelo Planilha Espaços Participativos" do João pede vírgula para ID Participantes,
    08/10/2026 — decisão do Paulo: a planilha nova é a referência correta). Aceita os dois pra não
    quebrar quem ainda manda no formato antigo."""
    return [_norm(x) for x in re.split(r'[;,]', str(bruto or '')) if _norm(x)]


_FORMATOS_DT = (
    '%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M', '%Y-%m-%dT%H:%M:%S', '%Y-%m-%dT%H:%M',
    '%Y-%m-%d', '%d/%m/%Y %H:%M:%S', '%d/%m/%Y %H:%M', '%d/%m/%Y',
)


def parse_dt(valor):
    """Aceita o que o Excel/CSV entrega (string) ou um datetime/date já pronto. Só-data vira 00:00.
    Devolve `None` quando não reconhece — quem chama transforma em erro de linha.

    Desde 08/10/2026: também aceita ISO 8601 COM FUSO (`2026-05-04T09:00:00-03:00` ou terminando em
    `Z`) — é o formato que o "Novo Modelo Planilha Espaços Participativos" pede ("formato
    timezone"). `USE_TZ=False` no projeto (horário local ingênuo em todo o resto do sistema), então
    um valor com fuso é convertido para `America/Sao_Paulo` e devolvido SEM tzinfo — manter
    tz-aware aqui quebraria a consistência com o resto do banco."""
    if valor is None or valor == '':
        return None
    if isinstance(valor, datetime.datetime):
        return valor
    if isinstance(valor, datetime.date):
        return datetime.datetime(valor.year, valor.month, valor.day)
    texto = _norm(valor)
    for fmt in _FORMATOS_DT:
        try:
            return datetime.datetime.strptime(texto, fmt)
        except ValueError:
            continue
    texto_iso = texto[:-1] + '+00:00' if texto.endswith('Z') else texto
    try:
        dt = datetime.datetime.fromisoformat(texto_iso)
    except ValueError:
        return None
    if dt.tzinfo is not None:
        dt = dt.astimezone(ZoneInfo('America/Sao_Paulo')).replace(tzinfo=None)
    return dt


def _inteiro(valor, padrao=0):
    try:
        return int(float(str(valor)))
    except (TypeError, ValueError):
        return padrao


@dataclass
class RegistroEspaco:
    """Uma linha lógica já validada e pronta para gravar — o pai e o material das filhas.
    `atividade` (principal) é sempre resolvida; `secundarias` são as demais atividades do mesmo
    plano tratadas no espaço."""
    categoria: object
    modalidade: str
    regiao: object
    dt_inicio: datetime.datetime
    dt_fim: datetime.datetime
    num_participantes: int
    num_profissionais_ati: int
    pauta: str
    atividade: object
    municipio: str = None
    encaminhamento_demandas: str = None
    origem_demanda: str = None
    observacao: str = None
    secundarias: list = field(default_factory=list)      # [atividade]
    comunidades: list = field(default_factory=list)      # [(nome, qtd)]
    profissionais: list = field(default_factory=list)    # [(funcao, qtd)]
    participantes: list = field(default_factory=list)    # [id_externo]


def preparar(dados, inst):
    """Valida UMA linha lógica (dict com as chaves de COLUNAS). Devolve (RegistroEspaco, []) quando
    tudo casa, ou (None, [erros]) com mensagens legíveis — nunca levanta por dado da ATI.

    A REGIÃO diz de quem é o espaço (checada contra a instituição de quem envia); PLANO + CÓDIGO
    dizem a atividade (21/10/2026 — ver o comentário de COLUNAS)."""
    erros = []

    reg_cod = _norm(dados.get('regiao'))
    reg = m_regiao.objects.filter(codigo__iexact=reg_cod).first() if reg_cod else None
    if not reg_cod:
        erros.append('Falta a região (regiao).')
    elif reg is None:
        erros.append(f'Região "{reg_cod}" não existe no catálogo.')
    elif not instituicao_regiao.objects.filter(instituicao=inst, regiao=reg, dt_fim__isnull=True).exists():
        erros.append(f'A região "{reg_cod}" não é vigente para a sua instituição.')
        reg = None

    principal, secundarias = None, []
    plano_txt, ativ_txt = _campo(dados, 'plano'), _campo(dados, 'atividade')
    if not plano_txt:
        erros.append('Falta o plano de trabalho (plano): "Anexo I.1" ou "Participação Informada".')
    if not ativ_txt:
        erros.append('Falta o código da atividade principal (atividade), como está no plano de '
                     'trabalho — ex.: MA04.')
    if plano_txt and reg is not None:
        pl, erro_plano = _plano(inst, reg, plano_txt)
        if erro_plano:
            erros.append(erro_plano)
        else:
            if ativ_txt:
                principal, erro = _atividade(pl, ativ_txt)
                if erro:
                    erros.append(erro)
            for item in re.split(r'[;,]', _norm(dados.get('atividades_secundarias'))):
                if not _norm(item):
                    continue
                sec, erro = _atividade(pl, item)
                if erro:
                    erros.append('Atividade secundária: ' + erro)
                elif sec != principal and sec not in secundarias:
                    secundarias.append(sec)

    cat_nome = normalizar_categoria(dados.get('categoria_atividade'))
    cat = categoria_espaco_participativo.objects.filter(nome=cat_nome).first() if cat_nome else None
    if not cat_nome:
        erros.append('Falta a categoria (categoria_atividade).')
    elif cat is None:
        erros.append(f'Categoria "{cat_nome}" não está no catálogo de categorias de espaço '
                     f'participativo.')

    modalidade = MODALIDADES.get(_norm(dados.get('modalidade_atividade')).lower(), 'presencial')

    dt_inicio = parse_dt(dados.get('inicio'))
    dt_fim = parse_dt(dados.get('fim'))
    if dt_inicio is None:
        erros.append('Data/hora de início (inicio) ausente ou em formato não reconhecido '
                     '(use AAAA-MM-DD HH:MM).')
    if dt_fim is None:
        erros.append('Data/hora de fim (fim) ausente ou em formato não reconhecido '
                     '(use AAAA-MM-DD HH:MM).')
    if dt_inicio and dt_fim and dt_fim < dt_inicio:
        erros.append('A data de fim é anterior à de início.')

    pauta = _norm(dados.get('pautas'))
    if not pauta:
        erros.append('A pauta é obrigatória.')

    comunidades, faltando_com = [], []
    for nome, qtd in pares(dados.get('comunidade')):
        com = comunidade.objects.filter(nome=nome).first()
        if com is None:
            faltando_com.append(nome)
        else:
            comunidades.append((com, qtd or 0))
    if faltando_com:
        erros.append('Comunidade(s) fora do catálogo: ' + ', '.join(faltando_com) +
                     '. Confira o nome ou peça à CAMF para cadastrar.')

    profissionais = [(funcao[:100], qtd or 0) for funcao, qtd in pares(dados.get('equipe_executora'))]
    participantes = list(dict.fromkeys(i[:50] for i in _ids(dados.get('id_participantes'))))

    if erros:
        return None, erros

    # "Novo Modelo Planilha Espaços Participativos" (08/10/2026) não tem coluna de total agregado
    # — só "Equipe (por função)". Sem `total_profissionais` na linha o total é a SOMA do detalhe
    # por função, em vez de 0. Quem ainda manda a coluna antiga continua funcionando igual (ela
    # prevalece sobre a soma).
    total_informado = dados.get('total_profissionais')
    if total_informado not in (None, ''):
        num_profissionais_ati = _inteiro(total_informado)
    else:
        num_profissionais_ati = sum(qtd for _funcao, qtd in profissionais)

    registro = RegistroEspaco(
        categoria=cat, modalidade=modalidade, regiao=reg,
        dt_inicio=dt_inicio, dt_fim=dt_fim,
        num_participantes=_inteiro(dados.get('n_participantes')),
        num_profissionais_ati=num_profissionais_ati,
        pauta=pauta,
        municipio=(_norm(dados.get('municipio'))[:200] or None),
        encaminhamento_demandas=(_norm(dados.get('encaminhamento_demandas')) or None),
        origem_demanda=(_norm(dados.get('origem_demanda')) or None),
        observacao=(_norm(dados.get('observacao')) or None),
        atividade=principal, secundarias=secundarias,
        comunidades=comunidades, profissionais=profissionais, participantes=participantes,
    )
    return registro, []


def _criar_um(inst, r):
    """Grava um `RegistroEspaco` e suas filhas. Chamar DENTRO de transação — é ela que trava a
    faixa de ids do bloco contra envio simultâneo da mesma ATI."""
    esp = espaco_participativo(
        atividade=r.atividade, categoria_espaco_participativo=r.categoria,
        modalidade=r.modalidade, regiao=r.regiao,
        dt_inicio=r.dt_inicio, dt_fim=r.dt_fim, municipio=r.municipio,
        num_participantes=r.num_participantes, num_profissionais_ati=r.num_profissionais_ati,
        pauta=r.pauta, encaminhamento_demandas=r.encaminhamento_demandas,
        origem_demanda=r.origem_demanda, observacao=r.observacao,
    )
    # Id no bloco da ATI (regra de 25/09). Sem bloco (Entidade Gestora), segue no auto-increment.
    limites = faixa_do_bloco(inst)
    if limites is not None:
        esp.pk = proximo_id_livre(espaco_participativo, limites, travar=True)
        esp.save(force_insert=True)
    else:
        esp.save()

    for sec in r.secundarias:
        espaco_participativo_atividade.objects.get_or_create(espaco_participativo=esp, atividade=sec)
    for com, qtd in r.comunidades:
        espaco_participativo_comunidade.objects.get_or_create(
            espaco_participativo=esp, comunidade=com, defaults={'num_pessoas': qtd})
    for funcao, qtd in r.profissionais:
        espaco_participativo_profissional.objects.get_or_create(
            espaco_participativo=esp, funcao=funcao, defaults={'quantidade': qtd})
    for id_ext in r.participantes:
        p, _ = participante.objects.get_or_create(instituicao=inst, id_externo=id_ext)
        espaco_participativo_participante.objects.get_or_create(espaco_participativo=esp, participante=p)
    return esp


# --------------------------------------------------------------------------- plano e atividade

_ROTULO_PLANO = dict(TIPO_PLANO_CHOICES)


def _campo(dados, chave):
    """Valor da coluna, aceitando também o nome antigo dela (ver `_SINONIMOS`)."""
    for nome in _SINONIMOS.get(chave, (chave,)):
        valor = _norm(dados.get(nome))
        if valor:
            return valor
    return ''


def _tipo_plano_do_texto(texto):
    """"Anexo I.1", "Anexo 1", "I.1" → anexo_i1; "Participação Informada", "PI" → participacao_informada.
    `None` quando não reconhece."""
    t = _norm(texto).lower()
    if 'particip' in t or t == 'pi' or t.startswith(('pi ', 'pi-')):
        return 'participacao_informada'
    if 'anexo' in t or t.startswith(('i.1', 'i1')):
        return 'anexo_i1'
    return None


def _plano(inst, reg, texto):
    """(plano, None) ou (None, mensagem de erro)."""
    tipo = _tipo_plano_do_texto(texto)
    if tipo is None:
        return None, f'Plano "{texto}" não reconhecido — use "Anexo I.1" ou "Participação Informada".'
    pl = plano.objects.filter(instituicao=inst, regiao=reg, tipo_plano=tipo).first()
    if pl is None:
        return None, (f'Sua instituição não tem plano "{_ROTULO_PLANO[tipo]}" na região '
                      f'{reg.codigo}.')
    return pl, None


def _extrair_codigo(texto):
    """`"MA04 - Assessoria às comissões"` → `"MA04"` (aceita o formato antigo, código + descrição)."""
    return _norm(_norm(texto).split(' - ', 1)[0])


def codigos_do_plano(pl):
    return sorted({c for c in m_atividade.objects.filter(plano=pl).values_list('codigo', flat=True) if c})


def _atividade(pl, texto):
    """(atividade, None) ou (None, mensagem). O mesmo código aparece em várias linhas de
    `atividade` (uma por rubrica/mês do orçamento) — fica a de menor id, a mesma escolha do
    relatório mensal (`portal/relatorio.py:_secundarias_do_plano`)."""
    codigo = _extrair_codigo(texto)
    alvo = m_atividade.objects.filter(plano=pl, codigo__iexact=codigo).order_by('id').first()
    if alvo is None:
        validos = codigos_do_plano(pl)
        lista = ', '.join(validos[:40]) + (' ...' if len(validos) > 40 else '')
        return None, (f'Atividade "{codigo}" não existe no {_ROTULO_PLANO[pl.tipo_plano]} da região '
                      f'{pl.regiao.codigo}. Códigos deste plano: {lista or "(nenhum cadastrado)"}.')
    return alvo, None


@transaction.atomic
def criar_muitos(inst, registros):
    """Grava vários registros numa transação — ou todos, ou nenhum. Devolve os espaços criados."""
    return [_criar_um(inst, r) for r in registros]


def criar(inst, registro):
    """Um registro só, também transacional."""
    return criar_muitos(inst, [registro])[0]


def gerar_exemplo_csv():
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(COLUNAS)
    writer.writerow([EXEMPLO_LINHA.get(c, '') for c in COLUNAS])
    return buffer.getvalue()


def gerar_exemplo_xlsx():
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'espaco_participativo'
    ws.append(COLUNAS)
    ws.append([EXEMPLO_LINHA.get(c, '') for c in COLUNAS])
    for celula in ws[1]:
        celula.font = openpyxl.styles.Font(bold=True)
        ws.column_dimensions[celula.column_letter].width = max(12, min(40, len(str(celula.value)) + 4))
    ws.freeze_panes = 'A2'
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
