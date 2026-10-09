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
from ati_camf.models import categoria_espaco_participativo, instituicao_regiao, plano, regiao as m_regiao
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

# Cabeçalho canônico do CSV/planilha. Reestruturado em 08/10/2026 a partir do "Novo Modelo Planilha
# Espaços Participativos" do João — decisão do Paulo: a planilha nova é a referência correta.
# Mudança central: `plano_bruto`/`atividade_bruta`/`atividades_secundarias` NÃO são mais validados
# na hora do envio — chegam como texto livre e só são vinculados depois, na tela de Revisão da
# CAMF (automático por heurística, em `vincular_automaticamente()`, ou manual). `regiao` passou a
# ser a ÚNICA forma de saber de qual ATI é o espaço — antes vinha indiretamente da atividade.
COLUNAS = [
    'regiao', 'plano_bruto', 'atividade_bruta', 'categoria_atividade', 'modalidade_atividade',
    'municipio', 'origem_demanda', 'inicio', 'fim', 'n_participantes', 'total_profissionais',
    'pautas', 'encaminhamento_demandas', 'comunidade', 'equipe_executora', 'id_participantes',
    'atividades_secundarias', 'observacao',
]

# Uma linha de exemplo, para o download de modelo (feedback do Paulo, 28/09). `atividade_bruta` no
# formato "código - descrição", igual à planilha real do João — é esse texto que
# `vincular_automaticamente()` tenta casar depois.
EXEMPLO_LINHA = {
    'regiao': 'R3',
    'plano_bruto': 'Anexo I.1',
    'atividade_bruta': 'MA04 - Assessoria às comissões',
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
    'atividades_secundarias': '',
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
    """Uma linha lógica já validada e pronta para gravar — o pai e o material das filhas.

    `atividade` fica `None` na grande maioria dos envios agora (08/10/2026) — só é preenchida se
    algum dia um chamador já trouxer o vínculo pronto (ex.: um comando administrativo). O normal é
    nascer pendente e ser resolvida depois, na Revisão."""
    categoria: object
    modalidade: str
    regiao: object
    dt_inicio: datetime.datetime
    dt_fim: datetime.datetime
    num_participantes: int
    num_profissionais_ati: int
    pauta: str
    atividade: object = None
    municipio: str = None
    encaminhamento_demandas: str = None
    origem_demanda: str = None
    observacao: str = None
    plano_bruto: str = None
    atividade_bruta: str = None
    atividades_secundarias_bruto: str = None
    comunidades: list = field(default_factory=list)      # [(nome, qtd)]
    profissionais: list = field(default_factory=list)    # [(funcao, qtd)]
    participantes: list = field(default_factory=list)    # [id_externo]


def preparar(dados, inst):
    """Valida UMA linha lógica (dict com as chaves de COLUNAS). Devolve (RegistroEspaco, []) quando
    tudo casa, ou (None, [erros]) com mensagens legíveis — nunca levanta por dado da ATI.

    Desde 08/10/2026 (decisão do Paulo — "Novo Modelo Planilha Espaços Participativos" é a
    referência correta): `plano_bruto`/`atividade_bruta`/`atividades_secundarias` NÃO são validados
    nem vinculados aqui — chegam como texto livre e ficam pendentes até a Revisão da CAMF rodar
    `vincular_automaticamente()` ou alguém vincular à mão. A única coisa que precisa bater com o
    catálogo pra saber de quem é o espaço é a REGIÃO — por isso ela é obrigatória e checada contra
    a instituição de quem está enviando."""
    erros = []

    reg_cod = _norm(dados.get('regiao'))
    reg = m_regiao.objects.filter(codigo__iexact=reg_cod).first() if reg_cod else None
    if not reg_cod:
        erros.append('Falta a região (regiao).')
    elif reg is None:
        erros.append(f'Região "{reg_cod}" não existe no catálogo.')
    elif not instituicao_regiao.objects.filter(instituicao=inst, regiao=reg, dt_fim__isnull=True).exists():
        erros.append(f'A região "{reg_cod}" não é vigente para a sua instituição.')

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
        plano_bruto=(_norm(dados.get('plano_bruto'))[:255] or None),
        atividade_bruta=(_norm(dados.get('atividade_bruta'))[:500] or None),
        atividades_secundarias_bruto=(_norm(dados.get('atividades_secundarias')) or None),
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
        plano_bruto=r.plano_bruto, atividade_bruta=r.atividade_bruta,
        atividades_secundarias_bruto=r.atividades_secundarias_bruto,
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
    return esp


# --------------------------------------------------------------------------- vínculo (Revisão)

def _tipo_plano_do_texto(texto):
    """Heurística pra adivinhar o TIPO do plano a partir do texto livre que a ATI mandou em
    `plano_bruto` (ex.: "R5 Participação informada", "Anexo I.1"). Mesmo espírito de
    `camf/catalogo_atividades.py:_tipo_plano`, adaptado pra texto solto em vez de código de meta.
    Devolve `None` quando não reconhece nenhuma palavra-chave — aí quem chama decide o que fazer."""
    t = _norm(texto).lower()
    if 'particip' in t:
        return 'participacao_informada'
    if 'anexo' in t:
        return 'anexo_i1'
    return None


def _extrair_codigo(texto_bruto):
    """`"03 - Acompanhamento de reuniões..."` -> `"03"`. Sem ` - `, usa o texto inteiro (pode já
    ser só o código)."""
    if not texto_bruto:
        return None
    return _norm(texto_bruto.split(' - ', 1)[0])


def _resolver_plano(esp):
    """Plano candidato pra este espaço: instituição vem da REGIÃO (vigente), e o universo de
    planos já é pequeno (1 ou 2 por região) — por isso às vezes nem precisa adivinhar o tipo pelo
    texto, basta ter um candidato só."""
    vinc = (instituicao_regiao.objects.filter(regiao=esp.regiao, dt_fim__isnull=True)
            .select_related('instituicao').first())
    if vinc is None:
        return None, None
    candidatos = list(plano.objects.filter(instituicao=vinc.instituicao, regiao=esp.regiao))
    if len(candidatos) == 1:
        return vinc.instituicao, candidatos[0]
    tipo = _tipo_plano_do_texto(esp.plano_bruto) if esp.plano_bruto else None
    if tipo:
        por_tipo = [p for p in candidatos if p.tipo_plano == tipo]
        if len(por_tipo) == 1:
            return vinc.instituicao, por_tipo[0]
    return vinc.instituicao, None


def vincular_automaticamente(esp):
    """Tenta resolver a atividade principal e as secundárias a partir do texto bruto que a ATI
    mandou. SÓ roda quando alguém da CAMF clica em "Vincular automaticamente" na tela de Revisão
    (decisão do Paulo, 08/10/2026) — nunca sozinho no upload. Não levanta exceção por dado ruim:
    o que não resolve fica como estava (pendente), pra completar à mão depois.

    Devolve um dict com o resultado, pra view mostrar mensagem: `atividade_vinculada` (bool),
    `secundarias_resolvidas`/`secundarias_total` (int) e `mensagens` (list[str])."""
    msgs = []
    _inst, plano_resolvido = _resolver_plano(esp)

    atividade_vinculada = esp.atividade_id is not None
    if not atividade_vinculada:
        if plano_resolvido is None:
            msgs.append(f'Não consegui identificar o plano de trabalho a partir de '
                       f'"{esp.plano_bruto or "(em branco)"}" — vincule manualmente.')
        elif not esp.atividade_bruta:
            msgs.append('Não há texto de atividade principal para tentar vincular.')
        else:
            codigo = _extrair_codigo(esp.atividade_bruta)
            alvo = m_atividade.objects.filter(plano=plano_resolvido, codigo__iexact=codigo).first()
            if alvo is None:
                msgs.append(f'Código "{codigo}" não encontrado nas atividades do plano '
                           f'"{plano_resolvido.nome}".')
            else:
                esp.atividade = alvo
                esp.plano_bruto = None
                esp.atividade_bruta = None
                atividade_vinculada = True

    secundarias_total = secundarias_resolvidas = 0
    if esp.atividades_secundarias_bruto:
        plano_secundarias = plano_resolvido or (esp.atividade.plano if esp.atividade_id else None)
        itens = [i for i in re.split(r'[;,]', esp.atividades_secundarias_bruto) if _norm(i)]
        secundarias_total = len(itens)
        restantes = []
        for item in itens:
            codigo = _extrair_codigo(item)
            alvo = (m_atividade.objects.filter(plano=plano_secundarias, codigo__iexact=codigo).first()
                    if plano_secundarias is not None else None)
            if alvo is not None and (esp.atividade_id is None or alvo.id != esp.atividade_id):
                espaco_participativo_atividade.objects.get_or_create(espaco_participativo=esp, atividade=alvo)
                secundarias_resolvidas += 1
            else:
                restantes.append(item)
        esp.atividades_secundarias_bruto = '; '.join(restantes) if restantes else None
        if restantes:
            msgs.append(f'{len(restantes)} de {secundarias_total} atividade(s) secundária(s) sem '
                       f'correspondência: {", ".join(restantes[:5])}.')

    esp.save()
    if atividade_vinculada and not msgs:
        msgs.append('Vinculado automaticamente com sucesso.')
    return {
        'atividade_vinculada': atividade_vinculada,
        'secundarias_resolvidas': secundarias_resolvidas,
        'secundarias_total': secundarias_total,
        'mensagens': msgs,
    }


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
