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

from django.db import transaction

from ati_camf.blocos import faixa as faixa_do_bloco, proximo_id_livre
from ati_camf.management.commands.seed_espaco_participativo_catalogo import NORMALIZA_CATEGORIA
from ati_camf.models import categoria_espaco_participativo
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

# Cabeçalho canônico do CSV/planilha. São os mesmos nomes que o comando da CAMF já lê da planilha
# consolidada do João — de propósito: assim o MESMO arquivo serve para o upload da ATI e para o
# comando da CAMF. `codigo_atividade` é o código do plano (MA04, PI.1.1...), não o id do banco.
COLUNAS = [
    'codigo_atividade', 'categoria_atividade', 'modalidade_atividade', 'inicio', 'fim',
    'municipio', 'n_participantes', 'total_profissionais', 'pautas', 'encaminhamentos',
    'demandas', 'origem_demanda', 'comunidade', 'equipe_executora', 'id_participantes',
]

# Uma linha de exemplo, para o download de modelo (feedback do Paulo, 28/09). Os valores são
# ilustrativos — o `codigo_atividade` e as comunidades precisam existir de verdade no banco da ATI.
EXEMPLO_LINHA = {
    'codigo_atividade': 'MA04',
    'categoria_atividade': 'Comissão',
    'modalidade_atividade': 'Presencial',
    'inicio': '2026-05-04 09:00',
    'fim': '2026-05-04 12:00',
    'municipio': 'Paraopeba',
    'n_participantes': '18',
    'total_profissionais': '3',
    'pautas': 'Apresentação do plano de trabalho e escuta das demandas da comunidade',
    'encaminhamentos': 'Agendar visita técnica à comunidade em junho',
    'demandas': 'Reparação de acesso à água',
    'origem_demanda': 'Demanda de Atingidos',
    'comunidade': 'Shopping da Minhoca: 12;Lagoinha e Adjacências: 6',
    'equipe_executora': 'Facilitador: 2;Relatoria: 1',
    'id_participantes': '15378;15359;14184',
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
    return [_norm(x) for x in str(bruto or '').split(';') if _norm(x)]


_FORMATOS_DT = (
    '%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M', '%Y-%m-%dT%H:%M:%S', '%Y-%m-%dT%H:%M',
    '%Y-%m-%d', '%d/%m/%Y %H:%M:%S', '%d/%m/%Y %H:%M', '%d/%m/%Y',
)


def parse_dt(valor):
    """Aceita o que o Excel/CSV entrega (string) ou um datetime/date já pronto. Só-data vira 00:00.
    Devolve `None` quando não reconhece — quem chama transforma em erro de linha."""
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
    return None


def _inteiro(valor, padrao=0):
    try:
        return int(float(str(valor)))
    except (TypeError, ValueError):
        return padrao


def indice_atividades(inst):
    """{codigo -> atividade} das atividades da ATI, e o conjunto de códigos AMBÍGUOS (o mesmo
    código em mais de um plano da mesma ATI). Vincular um espaço a um código ambíguo é erro duro:
    o vínculo não pode ser chutado (P12), e um vínculo errado é pior que ausente. Mesma regra do
    comando `importar_espaco_participativo`."""
    por_codigo = {}
    for a in m_atividade.objects.filter(plano__instituicao=inst).select_related('plano', 'regiao'):
        if a.codigo:
            por_codigo.setdefault(_norm(a.codigo), []).append(a)
    ambiguos = {cod for cod, itens in por_codigo.items() if len(itens) > 1}
    indice = {cod: itens[0] for cod, itens in por_codigo.items() if len(itens) == 1}
    return indice, ambiguos


@dataclass
class RegistroEspaco:
    """Uma linha lógica já validada e pronta para gravar — o pai e o material das filhas."""
    atividade: object
    categoria: object
    modalidade: str
    regiao: object
    dt_inicio: datetime.datetime
    dt_fim: datetime.datetime
    num_participantes: int
    num_profissionais_ati: int
    pauta: str
    municipio: str = None
    encaminhamentos: str = None
    demandas: str = None
    origem_demanda: str = None
    observacao: str = None
    comunidades: list = field(default_factory=list)      # [(nome, qtd)]
    profissionais: list = field(default_factory=list)    # [(funcao, qtd)]
    participantes: list = field(default_factory=list)    # [id_externo]
    atividades_secundarias: list = field(default_factory=list)  # [atividade]


def preparar(dados, inst, indice, ambiguos):
    """Valida UMA linha lógica (dict com as chaves de COLUNAS). Devolve (RegistroEspaco, []) quando
    tudo casa, ou (None, [erros]) com mensagens legíveis — nunca levanta por dado da ATI.

    `indice`/`ambiguos` vêm de `indice_atividades(inst)`; passados de fora para não reconsultar o
    banco a cada linha de um lote."""
    erros = []

    cod = _norm(dados.get('codigo_atividade'))
    atv = indice.get(cod)
    if not cod:
        erros.append('Falta o código da atividade (codigo_atividade).')
    elif cod in ambiguos:
        erros.append(f'O código de atividade "{cod}" existe em mais de um plano da sua instituição '
                     f'— não dá para saber a qual atividade o espaço pertence.')
    elif atv is None:
        erros.append(f'Código de atividade "{cod}" não corresponde a nenhuma atividade da sua '
                     f'instituição.')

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

    secundarias, faltando_sec = [], []
    for cod_sec in _ids(dados.get('atividades_secundarias')):
        alvo = indice.get(_norm(cod_sec))
        if alvo is None or (atv is not None and alvo.id == atv.id):
            if alvo is None:
                faltando_sec.append(cod_sec)
            continue
        secundarias.append(alvo)
    if faltando_sec:
        erros.append('Atividade(s) secundária(s) sem correspondência: ' + ', '.join(faltando_sec) + '.')

    if erros:
        return None, erros

    regiao = atv.regiao or (atv.plano.regiao if atv.plano_id else None)
    registro = RegistroEspaco(
        atividade=atv, categoria=cat, modalidade=modalidade, regiao=regiao,
        dt_inicio=dt_inicio, dt_fim=dt_fim,
        num_participantes=_inteiro(dados.get('n_participantes')),
        num_profissionais_ati=_inteiro(dados.get('total_profissionais')),
        pauta=pauta,
        municipio=(_norm(dados.get('municipio'))[:200] or None),
        encaminhamentos=(_norm(dados.get('encaminhamentos')) or None),
        demandas=(_norm(dados.get('demandas')) or None),
        origem_demanda=(_norm(dados.get('origem_demanda')) or None),
        observacao=(_norm(dados.get('observacao')) or None),
        comunidades=comunidades, profissionais=profissionais,
        participantes=participantes, atividades_secundarias=secundarias,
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
        pauta=r.pauta, encaminhamentos=r.encaminhamentos, demandas=r.demandas,
        origem_demanda=r.origem_demanda, observacao=r.observacao,
    )
    # Id no bloco da ATI (regra de 25/09). Sem bloco (Entidade Gestora), segue no auto-increment.
    limites = faixa_do_bloco(inst)
    if limites is not None:
        esp.pk = proximo_id_livre(espaco_participativo, limites, travar=True)
        esp.save(force_insert=True)
    else:
        esp.save()

    for com, qtd in r.comunidades:
        espaco_participativo_comunidade.objects.get_or_create(
            espaco_participativo=esp, comunidade=com, defaults={'num_pessoas': qtd})
    for funcao, qtd in r.profissionais:
        espaco_participativo_profissional.objects.get_or_create(
            espaco_participativo=esp, funcao=funcao, defaults={'quantidade': qtd})
    for id_ext in r.participantes:
        p, _ = participante.objects.get_or_create(instituicao=inst, id_externo=id_ext)
        espaco_participativo_participante.objects.get_or_create(espaco_participativo=esp, participante=p)
    for alvo in r.atividades_secundarias:
        espaco_participativo_atividade.objects.get_or_create(espaco_participativo=esp, atividade=alvo)
    return esp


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
