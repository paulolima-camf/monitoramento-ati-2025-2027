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
from camf.models import comunidade, registro_entrega_espaco

from . import catalogo_ati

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
    'id_externo', 'regiao', 'plano', 'atividade', 'categoria_atividade', 'modalidade_atividade',
    'municipio', 'origem_demanda', 'inicio', 'fim', 'n_participantes', 'total_profissionais',
    'pautas', 'encaminhamento_demandas', 'comunidade', 'equipe_executora', 'id_participantes',
    'atividades_secundarias', 'observacao',
]

# `plano` deixou de ser coluna obrigatória na planilha (16/11/2026): o "Novo Modelo" da NACAB tirou
# a coluna de Plano (atividades rateadas), e o sistema deduz o plano pelo código da atividade (ver
# `_plano_do_codigo`). Continua obrigatório conhecer o plano — só a FONTE dele mudou.

# Nomes antigos de coluna que continuam aceitos — planilha montada no modelo de 08/10 não quebra.
_SINONIMOS = {
    'plano': ('plano', 'plano_bruto'),
    'atividade': ('atividade', 'atividade_bruta'),
}

# Uma linha de exemplo, para o download de modelo (feedback do Paulo, 28/09).
EXEMPLO_LINHA = {
    'id_externo': '6328',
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
            out.append((_nome_ou_outra(m.group(1)), int(m.group(2))))
        else:
            out.append((parte, None))
    return out


def _nome_ou_outra(nome):
    """`N/A`, `-`, "Não se aplica", "Outros"... COM número de pessoas viram a comunidade "Outra"
    (24/11/2026) — antes eram descartados e a soma por comunidade ficava menor que o total."""
    nome = _norm(nome)
    return catalogo_ati.NOME_OUTRA if nome.lower() in catalogo_ati.APELIDOS_OUTRA else nome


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
    id_externo: str = None
    municipio: str = None
    encaminhamento_demandas: str = None
    origem_demanda: str = None
    observacao: str = None
    secundarias: list = field(default_factory=list)      # [atividade]
    comunidades: list = field(default_factory=list)      # [(nome, qtd)]
    profissionais: list = field(default_factory=list)    # [(funcao, qtd)]
    participantes: list = field(default_factory=list)    # [id_externo]
    categoria_informada: str = None                      # categoria pendente (fora do catálogo da ATI)
    pendentes: list = field(default_factory=list)        # textos para avisar a ATI


# --------------------------------------------------------------------------- layout da NACAB/João
# O "Novo Modelo Planilha Espaços Participativos" (distribuído às ATIs) usa cabeçalho legível em vez
# dos nomes curtos de COLUNAS, e põe DUAS linhas de descrição logo abaixo do cabeçalho. Desde
# 16/11/2026 o sistema aprende esses nomes (apelidos), pula as linhas de descrição, deduz o plano
# pelo código e aceita os formatos da NACAB — sem mudar schema. Ver demandas.md 16/11 (2).

import unicodedata


def _norm_cab(s):
    """Normaliza um nome de coluna para casar apelidos: minúsculo, sem acento, só alfanumérico."""
    t = unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode('ascii')
    return re.sub(r'[^a-z0-9]+', ' ', t.lower()).strip()


# Colunas da NACAB/João que exigem fusão — tratadas à parte em `normalizar_linha`.
_COL_ASSUNTO, _COL_RELATO = '__assunto__', '__relato__'
_COL_DEMANDAS, _COL_ENCAMINHAMENTOS = '__demandas__', '__encaminhamentos__'

# apelido normalizado -> coluna canônica (ou pseudo-coluna de fusão).
_APELIDOS = {
    'id espaco participativo': 'id_externo',
    'id unico do espaco participativo': 'id_externo',
    'id nome da atividade': 'atividade',
    'nome da atividade do plano de trabalho': 'atividade',
    'data hora do espaco inicio': 'inicio',
    'data hora do espaco fim': 'fim',
    'categoria do espaco participativo': 'categoria_atividade',
    'modalidade da atividade': 'modalidade_atividade',
    'municipio realizado': 'municipio',
    'origem da demanda opcional': 'origem_demanda',
    'origem da demanda': 'origem_demanda',
    'numero de participantes': 'n_participantes',
    'id participantes': 'id_participantes',
    'numero de profissionais': 'total_profissionais',
    'equipe por funcao': 'equipe_executora',
    'id outras atividades': 'atividades_secundarias',
    'pauta': 'pautas',
    'assunto': _COL_ASSUNTO,
    'relato da atividade': _COL_RELATO,
    'demandas': _COL_DEMANDAS,
    'encaminhamentos': _COL_ENCAMINHAMENTOS,
    # Nomes antigos (modelo de 08/10) continuam aceitos — ver `_SINONIMOS`.
    'plano bruto': 'plano',
    'atividade bruta': 'atividade',
    # Rótulos internos da NACAB (export do Dataverse) — a planilha dela sai com ESTES nomes de
    # coluna. Decisão de aceitar o formato da NACAB sem schema (16/11/2026).
    'id': 'id_externo',
    'linhadeatividade sintetico': 'atividade',
    'tipo de atividade': 'categoria_atividade',
    'modalidade': 'modalidade_atividade',
    'qtdatingidos': 'n_participantes',
    'qtdparticipantesnacab': 'total_profissionais',
    'localidades': 'comunidade',
    'participantesnacab': 'equipe_executora',
    'idatingido': 'id_participantes',
    'linhasacessorias': 'atividades_secundarias',
    'relatodaatividade': _COL_RELATO,
}
# As colunas canônicas também casam consigo mesmas (formulário manual e modelo de 08/10).
_CANON = {_norm_cab(c): c for c in COLUNAS}
_CANON.update(_APELIDOS)


def _coluna_canonica(chave):
    """Nome canônico (ou pseudo-coluna de fusão) de um cabeçalho; None se desconhecido."""
    return _CANON.get(_norm_cab(chave))


# Código do PTr 07 da NACAB -> categoria do catálogo (de-para aprovado em 16/11/2026). EPL e EPR são
# provisórios (confirmar a legenda A/B/G com a NACAB), mas os NOMES-alvo já existem no catálogo.
_CATEGORIA_POR_CODIGO = {
    'VCA': 'Trabalho de Base/Visitas em Campo',
    'AIN': 'Atividades Internas',
    'AEX': 'Atividades Externas',
    'ATE': 'Atendimento no Escritório',
    'EPC': 'Reunião de Comissão',
    'EPL': 'Reunião Local',
    'EPR': 'Reunião da Instância Regional',
}


def _categoria_do_codigo(bruto):
    """"VCA-A Visita Em Campo" -> "Trabalho de Base/Visitas em Campo". Devolve o texto original
    quando não começa por um código conhecido (deixa o catálogo decidir e, se não existir, recusar)."""
    t = _norm(bruto)
    m = re.match(r'^([A-Za-z]{2,4})', t)
    if m:
        alvo = _CATEGORIA_POR_CODIGO.get(m.group(1).upper())
        if alvo:
            return alvo
    return t


def pares_comunidade(bruto):
    """Aceita os DOIS formatos de comunidade:
      · novo (NACAB/João): `"Nome (3), Outra (1)"` — a quantidade é sempre `(n)` ao FIM de cada item,
        e o nome pode ter vírgula e parênteses dentro ("Cachoeirinha (São José da Varginha) (1)");
      · antigo: `"Nome: 3;Outra: 1"` — delegado a `pares()`.
    """
    texto = _norm(bruto)
    if re.search(r'\(\s*\d+\s*\)', texto):
        out = []
        for m in re.finditer(r'(.+?)\(\s*(\d+)\s*\)(?:\s*,\s*|\s*$)', texto):
            nome = _norm(m.group(1))
            if nome:
                out.append((_nome_ou_outra(nome), int(m.group(2))))
        return out
    return pares(texto)


def pares_equipe(bruto):
    """Equipe da NACAB vem por vírgula (`"Facilitador: 1, Relatoria: 1"`); o padrão histórico é `;`.
    A vírgula vira `;` (função não tem vírgula dentro), e `pares()` faz o resto."""
    return pares(str(bruto or '').replace(',', ';'))


def _plano_do_codigo(codigo):
    """Deduz o tipo de plano pelo código da atividade, quando a planilha não traz coluna Plano.
    Devolve (tipo_plano, None) ou (None, mensagem de erro). MP = Plano do Processo (fora do escopo,
    recusado com mensagem específica — decisão de 16/11/2026)."""
    c = _norm(codigo).upper()
    if c.startswith('MP'):
        return None, (f'A atividade "{codigo}" é do Plano do Processo, que está fora do escopo do '
                      f'monitoramento — o sistema não registra espaços desse plano.')
    if c.startswith(('MG00A', 'MF00A')):
        return 'anexo_i1', None
    if c.startswith(('MG00R', 'MF00R')):
        return 'participacao_informada', None
    if c.startswith(('MG00', 'MF00')):
        return None, (f'A atividade "{codigo}" existe nos dois planos (Anexo I.1 e Participação '
                      f'Informada) — mande o código com a letra do plano: {codigo}A ou {codigo}R.')
    if c.startswith('MA'):
        return 'anexo_i1', None
    if c.startswith('MR'):
        return 'participacao_informada', None
    return None, (f'Não consegui deduzir o plano pelo código "{codigo}". Informe a coluna "plano" '
                  f'("Anexo I.1" ou "Participação Informada").')


def _plano_por_tipo(inst, reg, tipo):
    """O plano da instituição naquela região e tipo, ou None."""
    return plano.objects.filter(instituicao=inst, regiao=reg, tipo_plano=tipo).first()


def normalizar_linha(dados):
    """Traduz os nomes de coluna do modelo da NACAB/João para as chaves canônicas de COLUNAS, e
    FUNDE as colunas que o banco guarda juntas: Assunto + Relato da atividade -> `observacao` (com
    rótulo, decisão de 16/11); Demandas + Encaminhamentos -> `encaminhamento_demandas` (com rótulo).
    Idempotente para quem já manda as chaves canônicas (formulário manual, modelo de 08/10)."""
    out, esp = {}, {}
    for chave, valor in dados.items():
        canon = _coluna_canonica(chave)
        if canon is None:
            continue
        if canon in (_COL_ASSUNTO, _COL_RELATO, _COL_DEMANDAS, _COL_ENCAMINHAMENTOS):
            esp[canon] = valor
        elif _norm(valor) or canon not in out:
            out[canon] = valor

    # Assunto + Relato -> observacao (preserva uma observacao canônica, se vier).
    obs_partes = []
    if _norm(esp.get(_COL_ASSUNTO)):
        obs_partes.append('Assunto: ' + _norm(esp[_COL_ASSUNTO]))
    if _norm(esp.get(_COL_RELATO)):
        obs_partes.append('Relato: ' + _norm(esp[_COL_RELATO]))
    if _norm(out.get('observacao')):
        obs_partes.append(_norm(out['observacao']))
    if obs_partes:
        out['observacao'] = '\n'.join(obs_partes)

    # Demandas + Encaminhamentos -> encaminhamento_demandas (só se a canônica não veio preenchida).
    if not _norm(out.get('encaminhamento_demandas')):
        enc_partes = []
        if _norm(esp.get(_COL_DEMANDAS)):
            enc_partes.append('Demandas: ' + _norm(esp[_COL_DEMANDAS]))
        if _norm(esp.get(_COL_ENCAMINHAMENTOS)):
            enc_partes.append('Encaminhamentos: ' + _norm(esp[_COL_ENCAMINHAMENTOS]))
        if enc_partes:
            out['encaminhamento_demandas'] = '\n'.join(enc_partes)

    # "N/A" em município (campo texto livre) vira vazio.
    if _norm(out.get('municipio')) in COMUNIDADE_IGNORAR:
        out['municipio'] = ''
    return out


def e_linha_descricao(dados):
    """True quando a linha é uma das linhas de DESCRIÇÃO do modelo do João (as linhas 2 e 3, lidas
    como dado): sem região plausível E sem data de início reconhecível. Usada para pular o cabeçalho
    estendido no começo do arquivo, sem recusá-lo como erro."""
    d = normalizar_linha(dados)
    if re.match(r'(?i)^\s*R\d', _norm(d.get('regiao'))):
        return False
    return parse_dt(d.get('inicio')) is None


def preparar(dados, inst):
    """Valida UMA linha lógica (dict com as chaves de COLUNAS, OU com os nomes do modelo da NACAB/
    João — ver `normalizar_linha`). Devolve (RegistroEspaco, []) quando tudo casa, ou (None, [erros])
    com mensagens legíveis — nunca levanta por dado da ATI.

    A REGIÃO diz de quem é o espaço (checada contra a instituição de quem envia); o PLANO vem da
    coluna `plano` OU é deduzido do CÓDIGO da atividade (16/11/2026), e PLANO + CÓDIGO dizem a
    atividade (21/10/2026 — ver o comentário de COLUNAS)."""
    dados = normalizar_linha(dados)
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
    if not ativ_txt:
        erros.append('Falta o código da atividade principal (atividade), como está no plano de '
                     'trabalho — ex.: MA04.')

    # O plano vem da coluna `plano` OU é deduzido do código da atividade (a NACAB não manda a coluna
    # Plano — atividades rateadas). Decisão de 16/11/2026.
    tipo_plano = None
    if plano_txt:
        tipo_plano = _tipo_plano_do_texto(plano_txt)
        if tipo_plano is None:
            erros.append(f'Plano "{plano_txt}" não reconhecido — use "Anexo I.1" ou '
                         f'"Participação Informada".')
    elif ativ_txt:
        tipo_plano, erro_ded = _plano_do_codigo(_extrair_codigo(ativ_txt))
        if erro_ded:
            erros.append(erro_ded)

    if tipo_plano and reg is not None:
        pl = _plano_por_tipo(inst, reg, tipo_plano)
        if pl is None:
            erros.append(f'Sua instituição não tem plano "{_ROTULO_PLANO[tipo_plano]}" na região '
                         f'{reg.codigo}.')
        else:
            if ativ_txt:
                principal, erro = _atividade(pl, ativ_txt)
                if erro:
                    erros.append(erro)
            for item in re.split(r'[;,]', _norm(dados.get('atividades_secundarias'))):
                item = _norm(item)
                if not item:
                    continue
                # MP (Plano do Processo) como secundária: retira em silêncio (16/11), não trava a linha.
                if _extrair_codigo(item).upper().startswith('MP'):
                    continue
                sec, erro = _atividade(pl, item)
                if erro:
                    erros.append('Atividade secundária: ' + erro)
                elif sec != principal and sec not in secundarias:
                    secundarias.append(sec)

    # Categoria e comunidade: só as LIGADAS à ATI (24/11/2026). Fora disso o nome NÃO recusa a
    # linha — fica pendente (texto guardado) para a TI resolver. Ver portal/catalogo_ati.py.
    cat_nome = normalizar_categoria(_categoria_do_codigo(dados.get('categoria_atividade')))
    cat = catalogo_ati.buscar_categoria(inst, cat_nome) if cat_nome else None
    if not cat_nome:
        erros.append('Falta a categoria (categoria_atividade).')
    pendentes = []
    if cat_nome and cat is None:
        pendentes.append(f'categoria "{cat_nome}"')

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

    comunidades = []          # [(comunidade | None, nome_informado | None, qtd)]
    for nome, qtd in pares_comunidade(dados.get('comunidade')):
        com = catalogo_ati.buscar_comunidade(inst, nome)
        if com is None:
            comunidades.append((None, nome[:150], qtd or 0))
            pendentes.append(f'comunidade "{nome}"')
        else:
            comunidades.append((com, None, qtd or 0))

    profissionais = [(funcao[:100], qtd or 0) for funcao, qtd in pares_equipe(dados.get('equipe_executora'))]
    participantes = list(dict.fromkeys(i[:50] for i in _ids(dados.get('id_participantes'))))

    # Identidade do espaço = (id_externo + atividade principal). Reenviar o mesmo par ATUALIZA
    # (ver `_criar_um`) — mas não quando o espaço já está numa ficha de relatório mensal ENVIADA:
    # a CAMF já recebeu aquele dado. Decisão de 16/11/2026.
    # `id_externo` OBRIGATÓRIO desde 24/11/2026 (Paulo): sem ele o reenvio duplicava o espaço.
    # Trava (24/11): espaço em ficha ENVIADA ou com prazo vencido só muda com liberação da CAMF.
    id_externo = _norm(dados.get('id_externo'))[:100] or None
    if not id_externo:
        erros.append('Falta o ID do espaço participativo (id_externo) — o número que a sua ATI dá '
                     'a este espaço. É por ele que o sistema reconhece o espaço num reenvio.')
    if not erros and id_externo and principal is not None:
        existente = espaco_participativo.objects.filter(
            id_externo=id_externo, atividade=principal).first()
        motivo = catalogo_ati.motivo_trava(existente)
        if motivo:
            erros.append(motivo + f' (ID {id_externo}, atividade {principal.codigo})')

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
        id_externo=id_externo,
        municipio=(_norm(dados.get('municipio'))[:200] or None),
        encaminhamento_demandas=(_norm(dados.get('encaminhamento_demandas')) or None),
        origem_demanda=(_norm(dados.get('origem_demanda')) or None),
        observacao=(_norm(dados.get('observacao')) or None),
        atividade=principal, secundarias=secundarias,
        comunidades=comunidades, profissionais=profissionais, participantes=participantes,
        categoria_informada=(cat_nome[:150] if cat is None else None), pendentes=pendentes,
    )
    return registro, []


def _em_ficha_enviada(esp):
    """True se o espaço está vinculado a alguma ficha de relatório mensal já ENVIADA à CAMF."""
    return registro_entrega_espaco.objects.filter(
        espaco_participativo=esp, registro_entrega__enviado_em__isnull=False).exists()


def _criar_um(inst, r, existente=None):
    """Grava um `RegistroEspaco` e suas filhas. Chamar DENTRO de transação — é ela que trava a
    faixa de ids do bloco contra envio simultâneo da mesma ATI.

    Quando `id_externo` está preenchido e já existe um espaço com o mesmo (id_externo + atividade),
    ATUALIZA esse espaço no lugar — mantém o `id` do bloco e as ligações com o relatório mensal, e
    não duplica (decisão de 16/11/2026). A recusa sobre ficha ENVIADA é feita em `preparar`."""
    if existente is None and r.id_externo:
        existente = (espaco_participativo.objects
                     .filter(id_externo=r.id_externo, atividade=r.atividade).first())

    if existente is not None:
        esp = existente
        esp.id_externo = r.id_externo
        esp.categoria_espaco_participativo = r.categoria
        esp.categoria_informada = r.categoria_informada
        # A liberação da CAMF vale para UMA gravação (24/11/2026).
        esp.edicao_liberada_em, esp.edicao_liberada_por = None, None
        esp.modalidade = r.modalidade
        esp.regiao = r.regiao
        esp.dt_inicio, esp.dt_fim = r.dt_inicio, r.dt_fim
        esp.municipio = r.municipio
        esp.num_participantes = r.num_participantes
        esp.num_profissionais_ati = r.num_profissionais_ati
        esp.pauta = r.pauta
        esp.encaminhamento_demandas = r.encaminhamento_demandas
        esp.origem_demanda = r.origem_demanda
        esp.observacao = r.observacao
        esp.save()
        # Regrava as filhas do zero (a composição pode ter mudado no reenvio). As ligações com o
        # relatório mensal (`registro_entrega_espaco`) NÃO são tocadas: apontam para o `id`, que fica.
        espaco_participativo_atividade.objects.filter(espaco_participativo=esp).delete()
        espaco_participativo_comunidade.objects.filter(espaco_participativo=esp).delete()
        espaco_participativo_profissional.objects.filter(espaco_participativo=esp).delete()
        espaco_participativo_participante.objects.filter(espaco_participativo=esp).delete()
    else:
        esp = espaco_participativo(
            id_externo=r.id_externo,
            atividade=r.atividade, categoria_espaco_participativo=r.categoria,
            categoria_informada=r.categoria_informada,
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
    for com, nome_inf, qtd in r.comunidades:
        if com is not None:
            espaco_participativo_comunidade.objects.get_or_create(
                espaco_participativo=esp, comunidade=com, defaults={'num_pessoas': qtd})
        else:
            espaco_participativo_comunidade.objects.create(
                espaco_participativo=esp, comunidade=None, nome_informado=nome_inf, num_pessoas=qtd)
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


@transaction.atomic
def atualizar(inst, esp, registro):
    """Botão "Editar" (24/11/2026): grava no MESMO espaço `esp` (mantém o id e os vínculos com o
    relatório mensal). A atividade principal não muda — quem chama garante isso."""
    return _criar_um(inst, registro, existente=esp)


def _dt_form(dt):
    return dt.strftime('%Y-%m-%dT%H:%M') if dt else ''


def dados_do_espaco(esp):
    """O espaço gravado de volta no formato do formulário (chaves de COLUNAS) — para o Editar abrir
    preenchido e passar pela MESMA validação do envio ao salvar."""
    from ati_acomp.models import espaco_participativo_atividade as epa
    coms = espaco_participativo_comunidade.objects.filter(espaco_participativo=esp).select_related('comunidade')
    equipe = espaco_participativo_profissional.objects.filter(espaco_participativo=esp)
    parts = espaco_participativo_participante.objects.filter(espaco_participativo=esp).select_related('participante')
    secs = epa.objects.filter(espaco_participativo=esp).select_related('atividade')
    pl = esp.atividade.plano
    return {
        'id_externo': esp.id_externo or '',
        'regiao': esp.regiao.codigo if esp.regiao_id else '',
        'plano': _ROTULO_PLANO.get(pl.tipo_plano, pl.tipo_plano),
        'atividade': esp.atividade.codigo,
        'categoria_atividade': (esp.categoria_espaco_participativo.nome if esp.categoria_espaco_participativo_id
                                else (esp.categoria_informada or '')),
        'modalidade_atividade': esp.modalidade,
        'municipio': esp.municipio or '',
        'origem_demanda': esp.origem_demanda or '',
        'inicio': _dt_form(esp.dt_inicio),
        'fim': _dt_form(esp.dt_fim),
        'n_participantes': esp.num_participantes,
        'total_profissionais': esp.num_profissionais_ati,
        'pautas': esp.pauta or '',
        'encaminhamento_demandas': esp.encaminhamento_demandas or '',
        'comunidade': ', '.join(f'{(c.comunidade.nome if c.comunidade_id else c.nome_informado)} ({c.num_pessoas})'
                                for c in coms),
        'equipe_executora': ';'.join(f'{e.funcao}: {e.quantidade}' for e in equipe),
        'id_participantes': ';'.join(p.participante.id_externo for p in parts),
        'atividades_secundarias': ';'.join(s.atividade.codigo for s in secs if s.atividade.codigo),
        'observacao': esp.observacao or '',
    }


def gerar_exemplo_csv():
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(COLUNAS)
    writer.writerow([EXEMPLO_LINHA.get(c, '') for c in COLUNAS])
    return buffer.getvalue()


def gerar_recusadas_xlsx(colunas, linhas):
    """Planilha só com as linhas RECUSADAS, com as colunas `linha` (nº no Excel) e `motivo` na
    frente e o resto do conteúdo original — a ATI corrige e reenvia só essas (Etapa 1, 16/11/2026).
    `linhas` é uma lista de dicts com `_linha`, `_motivo` e as colunas originais."""
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'recusadas'
    cabec = ['linha', 'motivo'] + list(colunas)
    ws.append(cabec)
    for d in linhas:
        ws.append([d.get('_linha', ''), d.get('_motivo', '')] + [d.get(c, '') for c in colunas])
    for celula in ws[1]:
        celula.font = openpyxl.styles.Font(bold=True)
    ws.freeze_panes = 'A2'
    buffer = io.BytesIO()
    wb.save(buffer)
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
