# -*- coding: utf-8 -*-
"""
Gera o PDF de documentação do banco que acompanha o dump enviado à ATI.

Decisão P17 (reunião de 13/08): *"sim, num bloco 4 separado. Essa documentação tem que ser
completa, explica para ele tudo do banco para caso seja necessário consultar."*

Quatro blocos:
  1. De-para: banco antigo (ciclo 2023-2025) -> banco novo (2025-2027)
  2. Como montar o script SQL — as 6 tabelas, ordem, FKs, bloco de ID, exemplo real
  3. Meta <-> atividade — a regra "uma atividade pertence a uma única meta"
  4. Espaço participativo — a estrutura nova e o que a ATI passa a mandar
  + Apêndice: dicionário das tabelas que a ATI usa (ati_camf + ati_orc + ati_acomp).
    O app `camf` fica de fora — a ATI não preenche nada lá. A contagem é calculada
    (`total_tabelas()`), nunca escrita à mão.

O portal fica FORA do escopo (decidido na reunião — o Rodrigo não vai usar por enquanto).

Uso:
    python manage.py gerar_pdf_ati --saida "c:\\Users\\PauloLima\\Documents\\dumps"
"""

from datetime import date
from pathlib import Path

from django.apps import apps
from django.core.management.base import BaseCommand, CommandError

from ati_camf.blocos import BLOCOS

from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

from ati_camf.management.commands._dicionario_tabelas import ATI_ACOMP, ATI_ORC

AZUL = colors.HexColor("#1F4E79")
CINZA = colors.HexColor("#F2F2F2")
VERMELHO = colors.HexColor("#B00020")

APPS_DESCRICAO = [
    ("ati_camf", "Catálogo e cadastros base",
     "Mantido pela CAMF. São os valores de referência que todo mundo usa: rubricas, cargos, CBO, "
     "situações, tipos. Também vivem aqui `instituicao`, `regiao` e `plano` — que já vêm "
     "preenchidos no arquivo, com os IDs que você vai referenciar."),
    ("ati_orc", "O que foi PLANEJADO",
     "Metas, atividades e o orçamento mês a mês, conforme o plano de trabalho da sua ATI. "
     "É a sua equipe que preenche estas tabelas."),
    ("ati_acomp", "O que foi EXECUTADO",
     "RH, folha de pagamento, lançamentos financeiros, timesheet e espaços participativos. É o "
     "que você já enviava por script — continua igual, com os ajustes do bloco 1."),
    ("camf", "O que a CAMF registra ao acompanhar", "Acompanhamento Camf"),
]

# Os apps que entram no apêndice. `camf` fica FORA: a ATI não preenche nada lá, então listar
# aquelas tabelas só aumenta o documento sem mudar nada do que ela faz.
APPS_APENDICE = ("ati_camf", "ati_orc", "ati_acomp")


def apps_apendice():
    """As linhas de APPS_DESCRICAO que entram no apêndice, na mesma ordem."""
    return [t for t in APPS_DESCRICAO if t[0] in APPS_APENDICE]


def total_tabelas():
    """Contagem CALCULADA das tabelas do apêndice — nunca escrita à mão.

    O índice da capa e o título do apêndice leem daqui, então não há como divergirem (já
    divergiram: o índice dizia 76 e o título, 54)."""
    return sum(len(list(apps.get_app_config(a).get_models())) for a, _, _ in apps_apendice())

DE_PARA_SUMIU = [
    ("indica_anexo_i1 / i2 / i3_i4 / ii", "ati_orc.atividade e ati_camf.produto_padrao",
     "Eram 4 colunas booleanas para representar UM conceito (o eixo do plano). O tipo de plano "
     "agora vem de plano.tipo_plano."),
    ("atividade202301, lancamento202301, atividade_ati202301", "—",
     "Tabelas paralelas por ciclo. O banco novo já nasce escopado ao 2025-2027."),
    ("categoria_atividade", "ati_camf (tabela) + ati_orc.atividade (coluna)",
     "Catálogo de categoria macro. A META passa a dar essa granularidade."),
    ("atividade_padrao", "ati_camf (tabela) + ati_orc.atividade (coluna)",
     "Catálogo de 'atividade tipo' que nunca se firmou — as ATIs sempre descreveram a atividade "
     "com o texto delas. A META é o novo padrão."),
    ("timesheet.produto_padrao", "ati_acomp.timesheet",
     "O produto deixou de qualificar o apontamento de horas. ATENÇÃO: a chave única mudou — "
     "ver bloco 2."),
    ("timesheet.indica_rateio_padrao", "ati_acomp.timesheet",
     "O rateio padrão passou a viver só em ati_orc.rateio_planejado, que é por funcionário × "
     "plano — o lugar certo para um percentual que não muda a cada apontamento de horas."),
    ("conta_bancaria_documento, conta_bancaria_extrato", "ati_acomp (as duas tabelas)",
     "A maquinaria de extrato bancário, usada até outubro/2023 e sem nenhum registro desde então. "
     "O extrato chega à CAMF em PDF por fora do sistema. A conta_bancaria em si CONTINUA."),
]

DE_PARA_NASCEU = [
    ("Meta", "ati_orc",
     "A tabela mais importante do ciclo. Toda atividade aponta para uma meta — ver bloco 3."),
    ("regiao / instituicao_regiao", "ati_camf",
     "O vínculo instituição↔região deixou de ser fixo e passou a ter vigência (dt_inicio/dt_fim)."),
    ("rateio_planejado", "ati_orc",
     "Percentual de rateio de RH de cada funcionário entre os planos."),
    ("conta_bancaria.finalidade", "ati_acomp",
     "Operacional / fundo de reserva / reserva trabalhista."),
    ("avaliacao_desempenho_ati", "camf",
     "Nota trimestral que gera desconto automático no repasse seguinte."),
    ("lancamento.tipo", "ati_acomp",
     "Despesa / Folha de pagamento / Transferência entre contas. Se o script omitir, grava "
     "Despesa. É esta coluna que dispensa a atividade inventada que a folha precisava."),
    ("lancamento.conta_bancaria_destino", "ati_acomp",
     "Para onde o dinheiro foi, só em lançamento de tipo Transferência. Uma linha por "
     "transferência, com origem e destino — não duas."),
]

SEIS_TABELAS = [
    ("1", "ati_acomp_fornecedor", "instituicao",
     "Quem emitiu a nota. Precisa existir antes do lançamento."),
    ("2", "ati_orc_funcionario", "instituicao, tipo_demissao",
     "A pessoa. `identificador` é o código que VOCÊ usa internamente — não mandamos nome."),
    ("3", "ati_acomp_funcionario_cargo", "funcionario, cargo_padrao, cbo, classificacao_rh",
     "Cargo do funcionário em cada ano/mês. Uma linha por competência."),
    ("4", "ati_acomp_funcionario_pagamento", "funcionario",
     "A folha: proventos, encargos, descontos. Uma linha por funcionário/mês."),
    ("5", "ati_acomp_timesheet", "funcionario, atividade",
     "Horas por atividade. Deixou de ser opcional neste ciclo."),
    ("6", "ati_acomp_lancamento", "conta_bancaria, fornecedor, atividade, rubrica_padrao",
     "A despesa. Precisa das outras já carregadas."),
]



def _bloco_da_ati(ati):
    """O bloco de milhão da ATI, de `ati_camf/blocos.py`.

    O número vai IMPRESSO no documento que a ATI recebe: se sair errado, ela monta o script
    inteiro na faixa de outra assessoria. Por isso é erro duro, não um valor padrão qualquer.
    """
    bloco = BLOCOS.get(ati.strip().upper())
    if bloco is None:
        raise CommandError(
            f"Não sei o bloco de ID da ATI '{ati}'. Cadastre em ati_camf/blocos.py "
            f"ou passe --bloco-id explicitamente.")
    return str(bloco)


class Command(BaseCommand):
    help = "Gera o PDF de documentação do banco que acompanha o dump da ATI."

    def add_arguments(self, parser):
        parser.add_argument("--saida", required=True)
        parser.add_argument("--ati", default="NACAB")
        parser.add_argument("--bloco-id", default=None,
                            help="Bloco de milhão da ATI. Por padrão vem de ati_camf/blocos.py — só passe para sobrepor.")

    # ------------------------------------------------------------------ estilos
    def _estilos(self):
        ss = getSampleStyleSheet()
        e = {
            "titulo": ParagraphStyle("t", parent=ss["Title"], fontSize=22, textColor=AZUL, spaceAfter=6),
            "sub": ParagraphStyle("s", parent=ss["Normal"], fontSize=11, textColor=colors.grey,
                                  alignment=1, spaceAfter=18),
            "h1": ParagraphStyle("h1", parent=ss["Heading1"], fontSize=16, textColor=AZUL,
                                 spaceBefore=16, spaceAfter=8),
            "h2": ParagraphStyle("h2", parent=ss["Heading2"], fontSize=12.5, textColor=AZUL,
                                 spaceBefore=12, spaceAfter=6),
            "p": ParagraphStyle("p", parent=ss["Normal"], fontSize=9.5, leading=14,
                                alignment=TA_JUSTIFY, spaceAfter=6),
            "cel": ParagraphStyle("cel", parent=ss["Normal"], fontSize=8, leading=11),
            "celb": ParagraphStyle("celb", parent=ss["Normal"], fontSize=8, leading=11,
                                   fontName="Helvetica-Bold"),
            "cod": ParagraphStyle("cod", parent=ss["Normal"], fontName="Courier", fontSize=7.5,
                                  leading=10.5, backColor=CINZA, borderPadding=6, spaceAfter=8),
            "alerta": ParagraphStyle("a", parent=ss["Normal"], fontSize=9.5, leading=14,
                                     textColor=VERMELHO, alignment=TA_JUSTIFY,
                                     borderPadding=6, spaceAfter=8),
            # --- blocos 5 e 6 (dicionário tabela a tabela)
            "tab_nome": ParagraphStyle("tn", parent=ss["Normal"], fontName="Courier-Bold",
                                       fontSize=12, textColor=AZUL, spaceBefore=14, spaceAfter=2),
            "tab_titulo": ParagraphStyle("tt", parent=ss["Normal"], fontSize=10.5,
                                         fontName="Helvetica-Bold", textColor=colors.HexColor("#333333"),
                                         spaceAfter=4),
            "tab_mudanca": ParagraphStyle("tm", parent=ss["Normal"], fontSize=7.5,
                                          fontName="Helvetica-Bold", textColor=colors.white,
                                          backColor=AZUL, borderPadding=(3, 5, 3, 5), spaceAfter=6),
            "tab_resumo": ParagraphStyle("tr", parent=ss["Normal"], fontSize=9, leading=13,
                                         alignment=TA_JUSTIFY, spaceAfter=5),
            "tab_unico": ParagraphStyle("tu", parent=ss["Normal"], fontSize=8, leading=11,
                                        textColor=colors.HexColor("#555555"), spaceAfter=6),
            "tab_atencao": ParagraphStyle("ta", parent=ss["Normal"], fontSize=8.5, leading=12.5,
                                          alignment=TA_JUSTIFY, textColor=VERMELHO,
                                          backColor=colors.HexColor("#FDF2F2"),
                                          borderPadding=(6, 7, 6, 7), spaceBefore=4, spaceAfter=10),
        }
        return e

    # ------------------------------------------------- tarjas de status de coluna
    STATUS_CORES = {
        "novo": (colors.HexColor("#1E7A4C"), colors.HexColor("#E1F1E7"), "NOVO"),
        "removido": (colors.HexColor("#B23B3B"), colors.HexColor("#F8E6E5"), "REMOVIDO"),
        "alterado": (colors.HexColor("#A6690A"), colors.HexColor("#F7EBD8"), "ALTERADO"),
    }

    def _status_par(self, status, e):
        """Devolve o Paragraph da coluna 'Mudou?' — vazio vira travessão discreto."""
        if status not in self.STATUS_CORES:
            return Paragraph('<font color="#999999">—</font>', e["cel"])
        cor, fundo, rotulo = self.STATUS_CORES[status]
        st = ParagraphStyle(
            f"st_{status}", parent=e["cel"], fontSize=6.5, fontName="Helvetica-Bold",
            textColor=cor, backColor=fundo, borderPadding=(2, 3, 2, 3), alignment=1,
        )
        return Paragraph(rotulo, st)

    def _tabela_ids(self, e, ati):
        """Lista os IDs de regiao / instituicao / plano que vão no dump desta ATI.

        Lido do banco na hora de gerar, não escrito à mão, e FILTRADO pela mesma regra do
        `gerar_dump_ati` — se os dois divergissem, o Rodrigo leria um id no PDF que não existe no
        arquivo .sql."""
        from ati_camf.models import instituicao, plano, regiao

        inst = instituicao.objects.filter(nome__icontains=ati).first()

        P = lambda t, s="p": Paragraph(t, e[s])
        out = [PageBreak(), P("Os IDs que você vai usar", "h1"),
               P("Estes são os identificadores do cadastro base, já incluídos no arquivo .sql. "
                 "Toda linha que você inserir aponta para um deles — pode conferir direto no "
                 "banco depois de restaurar.", "p")]

        out.append(P("Regiões", "h2"))
        linhas = [[Paragraph("<b>id</b>", e["celb"]), Paragraph("<b>Código</b>", e["celb"]),
                   Paragraph("<b>Nome</b>", e["celb"])]]
        for r in regiao.objects.order_by("id"):
            linhas.append([Paragraph(str(r.id), e["cel"]), Paragraph(r.codigo, e["cel"]),
                           Paragraph(r.nome, e["cel"])])
        out.append(self._tabela(linhas, [1.6 * cm, 2.4 * cm, 11.5 * cm], e))

        out.append(P("Instituições", "h2"))
        linhas = [[Paragraph("<b>id</b>", e["celb"]), Paragraph("<b>Nome</b>", e["celb"]),
                   Paragraph("<b>Tipo</b>", e["celb"])]]
        qs_inst = instituicao.objects.filter(id=inst.id) if inst else instituicao.objects.none()
        qs_inst = qs_inst | instituicao.objects.filter(tipo__icontains="Gestora")
        for i in qs_inst.distinct().order_by("id"):
            linhas.append([Paragraph(str(i.id), e["cel"]), Paragraph(i.nome, e["cel"]),
                           Paragraph(str(i.tipo), e["cel"])])
        out.append(self._tabela(linhas, [1.6 * cm, 8.4 * cm, 5.5 * cm], e))
        out.append(P("A Entidade Gestora (Cáritas) aparece porque parte dos registros a "
                     "referencia. As demais assessorias não vão no arquivo.", "p"))

        out.append(P("Seus planos de trabalho", "h2"))
        planos = plano.objects.filter(instituicao=inst).order_by("id") if inst else []
        if planos:
            linhas = [[Paragraph("<b>id</b>", e["celb"]), Paragraph("<b>Plano</b>", e["celb"]),
                       Paragraph("<b>Tipo</b>", e["celb"])]]
            for p in planos:
                linhas.append([
                    Paragraph(str(p.id), e["cel"]),
                    Paragraph(p.nome, e["cel"]),
                    Paragraph(p.get_tipo_plano_display(), e["cel"]),
                ])
            out.append(self._tabela(linhas, [1.4 * cm, 9.1 * cm, 5.0 * cm], e))
            out.append(P(
                "<b>É para estes ids que a sua meta, a sua atividade e o seu orçamento apontam.</b> "
                "Cada ATI tem o seu próprio plano de trabalho, com o valor contratado dela — o "
                "plano não é compartilhado entre assessorias.", "p"))
        else:
            out.append(P("Nenhum plano cadastrado ainda para esta ATI — peça o cadastro à CAMF "
                         "antes de montar o script.", "alerta"))
        return out

    def _bloco_dicionario(self, S, e, titulo, intro, entradas):
        """Renderiza um bloco 'tabela a tabela' (blocos 5 e 6)."""
        P = lambda t, s="p": Paragraph(t, e[s])
        S += [PageBreak(), P(titulo, "h1"), P(intro, "p")]

        S.append(P(
            "As tabelas estão em <b>ordem de importância da mudança</b>, não em ordem alfabética: "
            "o que mudou mais vem primeiro, porque é o que exige releitura. O que não mudou fica "
            "no fim, resumido. Na coluna <i>Mudou?</i>: "
            "<font color='#1E7A4C'><b>NOVO</b></font> = campo que não existia · "
            "<font color='#B23B3B'><b>REMOVIDO</b></font> = saiu do banco, apague do seu script · "
            "<font color='#A6690A'><b>ALTERADO</b></font> = existe, mas mudou de sentido ou de regra.",
            "p"))

        for ent in entradas:
            partes = [
                Paragraph(ent["tabela"], e["tab_nome"]),
                Paragraph(ent["titulo"], e["tab_titulo"]),
                Paragraph(ent["mudanca"], e["tab_mudanca"]),
                Paragraph(ent["resumo"], e["tab_resumo"]),
            ]
            if ent.get("unico") and ent["unico"] != "—":
                partes.append(Paragraph(
                    f"<b>Chave única:</b> <font face='Courier' size='7.5'>{ent['unico']}</font>",
                    e["tab_unico"]))

            if ent["colunas"]:
                linhas = [[
                    Paragraph("<b>Coluna</b>", e["celb"]),
                    Paragraph("<b>Mudou?</b>", e["celb"]),
                    Paragraph("<b>O que é</b>", e["celb"]),
                ]]
                for nome, status, desc in ent["colunas"]:
                    linhas.append([
                        Paragraph(f"<font face='Courier' size='7'>{nome}</font>", e["cel"]),
                        self._status_par(status, e),
                        Paragraph(desc, e["cel"]),
                    ])
                partes.append(self._tabela(linhas, [4.3 * cm, 1.7 * cm, 9.5 * cm], e))

            if ent.get("atencao"):
                partes.append(Paragraph(f"<b>Atenção.</b> {ent['atencao']}", e["tab_atencao"]))

            # Cabeçalho + resumo sempre juntos; a tabela de colunas pode quebrar de página.
            cabecalho = partes[:4] if ent["colunas"] else partes
            S.append(KeepTogether(cabecalho))
            S.extend(partes[len(cabecalho):])

    def _tabela(self, dados, larguras, e, cabecalho=True):
        t = Table(dados, colWidths=larguras, repeatRows=1 if cabecalho else 0)
        estilo = [
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CCCCCC")),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#FAFAFA")]),
        ]
        if cabecalho:
            estilo += [("BACKGROUND", (0, 0), (-1, 0), AZUL),
                       ("TEXTCOLOR", (0, 0), (-1, 0), colors.white)]
        t.setStyle(TableStyle(estilo))
        return t

    # ------------------------------------------------------------------ handle
    def handle(self, *args, **opts):
        destino = Path(opts["saida"])
        destino.mkdir(parents=True, exist_ok=True)
        ati = opts["ati"]
        bloco = opts["bloco_id"] or _bloco_da_ati(ati)
        arq = destino / f"Banco_Dados_2025-2027_documentacao_{ati}_{date.today():%Y%m%d}.pdf"

        e = self._estilos()
        doc = SimpleDocTemplate(
            str(arq), pagesize=A4,
            leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2 * cm, bottomMargin=2 * cm,
            title=f"Banco de dados da ATI {ati} — ciclo 2025-2027",
            author="CAMF — Coordenação de TI",
        )
        S = []
        P = lambda txt, st="p": Paragraph(txt, e[st])

        # ---------------------------------------------------------------- capa
        S += [
            Spacer(1, 3 * cm),
            P(f"Banco de dados da ATI {ati}", "titulo"),
            P("Ciclo 2025-2027 — documentação completa", "titulo"),
            P(f"Preparado para a equipe técnica da {ati} &nbsp;•&nbsp; "
              f"{date.today():%d/%m/%Y}", "sub"),
            Spacer(1, 1 * cm),
            P("Este documento acompanha o arquivo <b>.sql</b> enviado junto. O arquivo contém a "
              "estrutura completa do banco novo e os catálogos da CAMF já preenchidos — sem "
              "nenhum dado de ATI, nem da sua nem de terceiros.", "p"),
            P("A leitura recomendada é sequencial: o <b>bloco 1</b> mostra o que mudou em relação "
              "ao banco que você já conhece; o <b>bloco 2</b> é o passo a passo prático de como "
              "montar o script; o <b>bloco 3</b> explica a regra que mais gera dúvida entre as "
              "ATIs; e o <b>bloco 4</b> descreve a estrutura nova de espaços participativos, que "
              "passa a ser preenchida a partir deste ciclo.", "p"),
            P("Os <b>blocos 5 e 6 são a referência de trabalho</b> — cada tabela de "
              "<b>ati_orc</b> (o que você planeja) e de <b>ati_acomp</b> (o que você executa), "
              "com a função de cada coluna e o que mudou nela. As tabelas aparecem em ordem de "
              "importância da mudança, então lendo de cima para baixo você encontra primeiro o "
              "que exige mais atenção. É a parte para consultar enquanto monta o script, não para "
              "decorar.", "p"),
            Spacer(1, 0.8 * cm),
        ]

        S.append(self._tabela([
            [Paragraph("<b>Bloco</b>", e["celb"]), Paragraph("<b>Assunto</b>", e["celb"])],
            [Paragraph("1", e["cel"]), Paragraph("De-para: o que mudou do banco antigo para o novo", e["cel"])],
            [Paragraph("2", e["cel"]), Paragraph("Como montar o script SQL — as 6 tabelas, ordem e faixa de IDs", e["cel"])],
            [Paragraph("3", e["cel"]), Paragraph("Meta ↔ atividade: a regra de ouro deste ciclo", e["cel"])],
            [Paragraph("4", e["cel"]), Paragraph("Espaço participativo: a estrutura nova", e["cel"])],
            [Paragraph("5", e["cel"]), Paragraph("<b>ati_orc</b> tabela a tabela — o que planejar, coluna por coluna", e["cel"])],
            [Paragraph("6", e["cel"]), Paragraph("<b>ati_acomp</b> tabela a tabela — o que executar, coluna por coluna", e["cel"])],
            [Paragraph("A", e["cel"]),
             Paragraph(f"Apêndice: as {total_tabelas()} tabelas do banco, por grupo", e["cel"])],
        ], [2 * cm, 13 * cm], e))

        S.append(PageBreak())

        # ------------------------------------------------- os 4 grupos de tabelas
        S += [
            P("Antes de tudo: os quatro grupos de tabelas", "h1"),
            P("O banco é dividido em quatro <i>apps</i>, e o nome de cada tabela começa com o do "
              "app a que pertence. Saber a que grupo uma tabela pertence já diz quem a preenche:", "p"),
        ]
        linhas = [[Paragraph("<b>Grupo</b>", e["celb"]), Paragraph("<b>É</b>", e["celb"]),
                   Paragraph("<b>Quem preenche e o que significa</b>", e["celb"])]]
        for nome, resumo, desc in APPS_DESCRICAO:
            linhas.append([Paragraph(f"<b>{nome}</b>", e["cel"]), Paragraph(resumo, e["cel"]),
                           Paragraph(desc, e["cel"])])
        S.append(self._tabela(linhas, [2.6 * cm, 3.4 * cm, 10.5 * cm], e))

        S += [
            Spacer(1, 0.4 * cm),
            P("<b>O preenchimento do orçamento é responsabilidade da ATI.</b> As tabelas de "
              "<b>ati_orc</b> — metas, atividades e o orçamento mês a mês — são preenchidas pela "
              "sua equipe, a partir do plano de trabalho da sua ATI. É esse dado que a CAMF usa "
              "para acompanhar a execução, e é por isso que ele precisa refletir exatamente o que "
              "está no seu plano.", "alerta"),
            P("O <b>cadastro base já vem preenchido</b> no arquivo — <b>regiao</b>, "
              "<b>instituicao</b>, <b>instituicao_regiao</b> e <b>plano</b>. São os IDs que você "
              "referencia em todo INSERT: sem eles, nenhuma linha de fornecedor, funcionário ou "
              "atividade entra. Estão listados na próxima página e podem ser conferidos direto no "
              "banco.", "p"),
        ]

        S += self._tabela_ids(e, ati)

        # ------------------------------------------------------------- BLOCO 1
        S += [PageBreak(), P("Bloco 1 · De-para: banco antigo → banco novo", "h1"),
              P("O que <b>saiu</b>", "h2")]
        linhas = [[Paragraph("<b>O que era</b>", e["celb"]), Paragraph("<b>Onde ficava</b>", e["celb"]),
                   Paragraph("<b>Por quê</b>", e["celb"])]]
        for a, b, c in DE_PARA_SUMIU:
            linhas.append([Paragraph(a, e["cel"]), Paragraph(b, e["cel"]), Paragraph(c, e["cel"])])
        S.append(self._tabela(linhas, [4.6 * cm, 4.4 * cm, 7.5 * cm], e))

        S += [P("O que <b>nasceu</b>", "h2")]
        linhas = [[Paragraph("<b>Tabela / campo</b>", e["celb"]), Paragraph("<b>Grupo</b>", e["celb"]),
                   Paragraph("<b>O que é</b>", e["celb"])]]
        for a, b, c in DE_PARA_NASCEU:
            linhas.append([Paragraph(a, e["cel"]), Paragraph(b, e["cel"]), Paragraph(c, e["cel"])])
        S.append(self._tabela(linhas, [4.6 * cm, 2.4 * cm, 9.5 * cm], e))

        S += [
            P("O que mudou de <b>granularidade</b>", "h2"),
            P("O orçamento passou de <b>ano + semestre</b> para <b>ano + mês</b>. As tabelas "
              "<font face='Courier' size='8.5'>orcamento_rubrica</font> e "
              "<font face='Courier' size='8.5'>orcamento_atividade</font> têm as colunas "
              "<font face='Courier' size='8.5'>ano</font> e "
              "<font face='Courier' size='8.5'>mes</font>. Motivo: a auditoria externa (Ernst &amp; "
              "Young) confere orçado contra realizado mês a mês, e com dado semestral a conferência "
              "não fechava.", "p"),
        ]

        # ------------------------------------------------------------- BLOCO 2
        S += [PageBreak(), P("Bloco 2 · Como montar o script SQL", "h1"),
              P("As 6 tabelas e a ordem de envio", "h2"),
              P("A ordem importa: cada tabela depende de FKs que já precisam existir no banco. "
                "Enviar fora de ordem gera erro de constraint.", "p")]
        linhas = [[Paragraph("<b>#</b>", e["celb"]), Paragraph("<b>Tabela</b>", e["celb"]),
                   Paragraph("<b>Depende de</b>", e["celb"]), Paragraph("<b>O que é</b>", e["celb"])]]
        for a, b, c, d in SEIS_TABELAS:
            linhas.append([Paragraph(a, e["cel"]), Paragraph(f"<font face='Courier' size='7.5'>{b}</font>", e["cel"]),
                           Paragraph(c, e["cel"]), Paragraph(d, e["cel"])])
        S.append(self._tabela(linhas, [0.9 * cm, 5.2 * cm, 4.2 * cm, 6.2 * cm], e))

        S += [
            P(f"A faixa de IDs reservada à {ati}: bloco {bloco}", "h2"),
            P(f"Cada ATI tem um <b>bloco de milhão inteiro</b> reservado, usado em todas as tabelas "
              f"que ela popula por script. O bloco da {ati} é o <b>{bloco}</b>, ou seja: todo id que "
              f"você gerar deve começar em <b>{int(bloco)},000,001</b>.".replace(",", "."), "p"),
            P("Isso vale para <font face='Courier' size='8.5'>atividade</font>, "
              "<font face='Courier' size='8.5'>fornecedor</font>, "
              "<font face='Courier' size='8.5'>funcionario</font>, "
              "<font face='Courier' size='8.5'>lancamento</font> e "
              "<font face='Courier' size='8.5'>timesheet</font>. <b>Nunca use AUTO_INCREMENT nessas "
              "tabelas</b> — sempre informe o id explicitamente. Se duas ATIs deixarem o banco "
              "escolher o id, os blocos se misturam e não há como separar depois.", "alerta"),
            P("Exemplo real de INSERT", "h2"),
            P("Substitua <font face='Courier' size='8.5'>@INSTITUICAO</font>, "
              "<font face='Courier' size='8.5'>@PLANO</font> e "
              "<font face='Courier' size='8.5'>@META</font> pelos ids que a CAMF informar.", "p"),
        ]

        exemplo = f"""-- 1) Fornecedor
INSERT INTO ati_acomp_fornecedor
  (id, instituicao_id, cnpj, nome, cidade, sigla_estado, cep, dt_criacao, dt_atualizacao)
VALUES
  ({bloco}000001, @INSTITUICAO, '12345678000199', 'Grafica Regional Ltda',
   'Paraopeba', 'MG', '35774000', NOW(), NOW());

-- 2) Funcionario  (identificador = o codigo interno da ATI, nao o nome)
INSERT INTO ati_orc_funcionario
  (id, instituicao_id, identificador, dt_contratacao,
   saldo_anterior_13, saldo_anterior_ferias, saldo_anterior_rescisao,
   saldo_anterior_total, dt_criacao, dt_atualizacao)
VALUES
  ({bloco}000001, @INSTITUICAO, 'FUNC-0421', '2026-05-04',
   0.00, 0.00, 0.00, 0.00, NOW(), NOW());

-- 5) Timesheet  (uma linha por funcionario + dia + atividade)
INSERT INTO ati_acomp_timesheet
  (id, funcionario_id, atividade_id, dt_timesheet,
   horas_realizadas, dt_criacao, dt_atualizacao)
VALUES
  ({bloco}000001, {bloco}000001, {bloco}000001, '2026-06-15',
   4.00, NOW(), NOW());"""
        S.append(Paragraph(exemplo.replace("\n", "<br/>").replace(" ", "&nbsp;"), e["cod"]))

        S += [
            P("Como restaurar o arquivo .sql", "h2"),
            P("<b>Linha de comando:</b> &nbsp;"
              "<font face='Courier' size='8.5'>mysql -u root -p &lt; nome_do_arquivo.sql</font>", "p"),
            P("<b>DBeaver:</b> clique direito na conexão → <i>Tools</i> → <i>Restore database</i> → "
              "selecione o arquivo. O arquivo já cria o banco (<font face='Courier' size='8.5'>"
              "CREATE DATABASE</font>) e seleciona ele, então não é preciso criar nada antes.", "p"),
            P("<b>Este arquivo não apaga nada.</b> Não há <font face='Courier' size='8.5'>DROP "
              "DATABASE</font> nem <font face='Courier' size='8.5'>DROP TABLE</font> nele. Tudo é "
              "“crie se não existir”: o banco, as tabelas e os dados de catálogo. Se você rodar o "
              "arquivo duas vezes por engano, ou rodar por cima de um banco em que já trabalhou, "
              "nada do que você preencheu é perdido.", "alerta"),
            P("A contrapartida: se a CAMF mudar o valor de uma linha de catálogo, rodar este "
              "arquivo de novo não atualiza a linha antiga — ela é ignorada por já existir. Quando "
              "um catálogo mudar, a CAMF avisa e manda o <font face='Courier' size='8.5'>UPDATE"
              "</font> junto.", "p"),
            # A confirmação de que a ATI usa MySQL só existe para a NACAB (conversa com o
            # Rodrigo). Afirmar o mesmo no documento das outras três seria inventar.
            P("<b>Confirmado com você que a NACAB usa MySQL</b> — o arquivo foi gerado em MySQL 8.0 "
              "e usa <font face='Courier' size='8.5'>utf8mb4</font>.", "p")
            if ati.upper() == "NACAB" else
            P("O arquivo foi gerado em <b>MySQL 8.0</b> e usa "
              "<font face='Courier' size='8.5'>utf8mb4</font>. Se a sua ATI usa outro banco, "
              "avise a CAMF — a estrutura é portável, mas a sintaxe do arquivo não.", "p"),
        ]

        # ------------------------------------------------------------- BLOCO 3
        S += [PageBreak(), P("Bloco 3 · Meta ↔ atividade: a regra de ouro", "h1"),
              P("<b>Uma atividade pertence a uma única meta.</b> Não é uma sugestão de "
                "preenchimento — é uma FK obrigatória em "
                "<font face='Courier' size='8.5'>ati_orc_atividade.meta_id</font>. Sem meta, a "
                "atividade não entra no banco.", "alerta"),
              P("Por que a CAMF exige isso", "h2"),
              P("Porque é o que torna possível responder <i>“quanto custou a meta 7?”</i>. O custo "
                "sobe pela cadeia: cada lançamento aponta para uma atividade, cada atividade aponta "
                "para uma meta. Se uma atividade pudesse pertencer a duas metas, o mesmo real seria "
                "contado duas vezes e o rollup por meta deixaria de fechar com o total do plano.", "p"),
              P("Como o vínculo sobe", "h2")]

        S.append(self._tabela([
            [Paragraph("<b>Nível</b>", e["celb"]), Paragraph("<b>Tabela</b>", e["celb"]),
             Paragraph("<b>Aponta para</b>", e["celb"])],
            [Paragraph("Despesa", e["cel"]), Paragraph("<font face='Courier' size='7.5'>ati_acomp_lancamento</font>", e["cel"]), Paragraph("uma atividade", e["cel"])],
            [Paragraph("Horas", e["cel"]), Paragraph("<font face='Courier' size='7.5'>ati_acomp_timesheet</font>", e["cel"]), Paragraph("uma atividade", e["cel"])],
            [Paragraph("Execução", e["cel"]), Paragraph("<font face='Courier' size='7.5'>ati_orc_atividade</font>", e["cel"]), Paragraph("<b>uma meta</b> (obrigatório)", e["cel"])],
            [Paragraph("Entrega", e["cel"]), Paragraph("<font face='Courier' size='7.5'>ati_orc_meta</font>", e["cel"]), Paragraph("um plano", e["cel"])],
            [Paragraph("Contrato", e["cel"]), Paragraph("<font face='Courier' size='7.5'>ati_camf_plano</font>", e["cel"]), Paragraph("uma instituição", e["cel"])],
        ], [2.4 * cm, 6.6 * cm, 6.5 * cm], e))

        S += [
            Spacer(1, 0.3 * cm),
            P("Como conferir se o seu vínculo está correto", "h2"),
            P("Depois de carregar as suas metas e atividades, rode:", "p"),
            Paragraph(
                ("SELECT m.codigo_local, m.descricao, COUNT(a.id) AS atividades<br/>"
                 "FROM ati_orc_meta m<br/>"
                 "LEFT JOIN ati_orc_atividade a ON a.meta_id = m.id<br/>"
                 "WHERE m.plano_id = @PLANO<br/>"
                 "GROUP BY m.id ORDER BY m.codigo_local;").replace(" ", "&nbsp;"),
                e["cod"]),
            P("Toda meta do seu plano deve aparecer. Meta com <b>0 atividades</b> é sinal de que "
              "faltou vincular alguma coisa — ou de que a meta não tem execução prevista neste "
              "ciclo, o que também acontece e é legítimo.", "p"),
            P("<b>A numeração da meta é local ao seu plano.</b> A meta 1 da " + ati + " não é a "
              "meta 1 de outra ATI. Use em <font face='Courier' size='8.5'>codigo_local</font> "
              "exatamente o código que está no seu plano de trabalho — inclusive se ele for "
              "alfanumérico (MA04, MR01).", "p"),
        ]

        # ------------------------------------------------------------- BLOCO 4
        S += [PageBreak(), P("Bloco 4 · Espaço participativo", "h1"),
              P("Esta é a parte <b>mais nova</b> do banco e a que exige mais atenção: a estrutura "
                "foi desenhada em agosto/2026 a partir da planilha real que o time finalístico da "
                "CAMF já consolidava, e passa a ser preenchida diretamente pela ATI.", "p"),
              P("Um <b>espaço participativo</b> é a granularidade abaixo da atividade: uma reunião "
                "de conselho, uma comissão, uma visita técnica, um atendimento. São cinco tabelas — "
                "uma principal e quatro de detalhe. Vamos implementar os espaços participativos "
                "no banco de dados e manter a possibilidade de envio por excel.", "p")]

        S.append(self._tabela([
            [Paragraph("<b>Tabela</b>", e["celb"]), Paragraph("<b>O que guarda</b>", e["celb"])],
            [Paragraph("<font face='Courier' size='7.5'>espaco_participativo</font>", e["cel"]),
             Paragraph("O encontro em si: atividade principal, categoria, modalidade, região, "
                       "início e fim (com hora), município, nº de participantes, nº de "
                       "profissionais, pauta, encaminhamentos, demandas e origem da demanda.", e["cel"])],
            [Paragraph("<font face='Courier' size='7.5'>..._comunidade</font>", e["cel"]),
             Paragraph("<b>Quantas pessoas de cada comunidade</b> vieram. Uma linha por "
                       "comunidade, com o número de pessoas.", e["cel"])],
            [Paragraph("<font face='Courier' size='7.5'>..._atividade</font>", e["cel"]),
             Paragraph("As atividades <b>secundárias</b>, quando o encontro cobre mais de uma "
                       "pauta. A principal fica na tabela de cima.", e["cel"])],
            [Paragraph("<font face='Courier' size='7.5'>..._profissional</font>", e["cel"]),
             Paragraph("A composição da equipe por <b>função e quantidade</b> "
                       "(Facilitador: 2, Relatoria: 1...).", e["cel"])],
            [Paragraph("<font face='Courier' size='7.5'>..._participante</font>", e["cel"]),
             Paragraph("Quem participou, pelo <b>ID que a própria ATI usa</b>. Guardamos só o ID, "
                       "nunca o nome.", e["cel"])],
        ], [5.2 * cm, 10.3 * cm], e))

        S += [
            Spacer(1, 0.3 * cm),
            P("O que muda no que você manda hoje", "h2"),
            P("A planilha que a CAMF recebe hoje traz três colunas <b>agregadas numa string só</b>. "
              "Elas continuam podendo vir assim — a CAMF normaliza na importação — mas agora cada "
              "uma vira uma tabela:", "p"),
        ]
        S.append(self._tabela([
            [Paragraph("<b>Coluna da planilha</b>", e["celb"]), Paragraph("<b>Formato</b>", e["celb"]),
             Paragraph("<b>Vira</b>", e["celb"])],
            [Paragraph("comunidade", e["cel"]),
             Paragraph("<font face='Courier' size='7'>Pontinha: 19;Lagoinha: 4</font>", e["cel"]),
             Paragraph("uma linha por comunidade + nº de pessoas", e["cel"])],
            [Paragraph("equipe_executora", e["cel"]),
             Paragraph("<font face='Courier' size='7'>Facilitador: 2;Relatoria: 1</font>", e["cel"]),
             Paragraph("uma linha por função + quantidade", e["cel"])],
            [Paragraph("id_participantes", e["cel"]),
             Paragraph("<font face='Courier' size='7'>15378;15359;14184</font>", e["cel"]),
             Paragraph("uma linha por pessoa/espaço", e["cel"])],
        ], [3.8 * cm, 5.7 * cm, 6 * cm], e))

        S += [
            Spacer(1, 0.3 * cm),
            P("O pedido concreto: o código da atividade", "h2"),
            P("<b>É o único ponto em que precisamos de mudança no que você envia.</b> Hoje a "
              "coluna que liga o espaço à atividade vem preenchida em cerca de 18% das linhas, e "
              "como <b>texto livre</b> — não como código. Sem esse vínculo não é possível cruzar "
              "o que aconteceu no território (finalístico) com o que foi gasto (financeiro), que é "
              "justamente o que a CAMF e as ATIs querem conseguir fazer.", "alerta"),
            P("A partir deste ciclo, o espaço participativo tem <b>atividade obrigatória</b>. O que "
              "pedimos é uma coluna <font face='Courier' size='8.5'>codigo_atividade</font> "
              "preenchida com o <b>código da atividade do plano vigente</b> (MA04, MR01, MG00...) — "
              "o mesmo código que você usa no ati_orc. Se o encontro cobriu mais de uma atividade, "
              "mande as demais numa coluna separada; elas entram como atividades secundárias.", "p"),
            P("Sobre duração: o campo agora é <b>início + fim, com data e hora</b>. Encontros que "
              "atravessam vários dias são aceitos, e o caso do atendimento de escritório agregado "
              "por mês inteiro também — não é necessário quebrar em um registro por dia.", "p"),
            P("Sobre a categoria: o catálogo "
              "<font face='Courier' size='8.5'>categoria_espaco_participativo</font> já vem "
              "preenchido no arquivo, com 13 valores padronizados a partir dos que a "
              f"{ati} já usa. Se faltar algum, avise — a lista deve crescer conforme as outras "
              "ATIs entrarem.", "p"),
        ]

        # ------------------------------------------------------- BLOCO 5 · ati_orc
        self._bloco_dicionario(
            S, e,
            "Bloco 5 · <font face='Courier'>ati_orc</font> tabela a tabela — o planejado",
            "Este é o módulo do planejado, preenchido pela sua equipe. Ele traduz o plano de "
            "trabalho da sua ATI para o banco: as metas, as atividades que as cumprem e o "
            "orçamento de cada uma, mês a mês. É a partir daqui que a CAMF acompanha a execução, "
            "então o que estiver nestas tabelas precisa refletir exatamente o seu plano.",
            ATI_ORC,
        )

        # ----------------------------------------------------- BLOCO 6 · ati_acomp
        self._bloco_dicionario(
            S, e,
            "Bloco 6 · <font face='Courier'>ati_acomp</font> tabela a tabela — o executado",
            "Este é o módulo que você já enviava por script — RH, folha, lançamentos e horas. "
            "Boa parte não mudou e está marcada como tal. O que mudou de verdade está no topo: "
            "a estrutura nova de espaço participativo e a chave única do timesheet. Todas estas "
            "tabelas dependem de <font face='Courier' size='8.5'>ati_orc</font> já estar "
            "carregado: um lançamento ou um timesheet cuja atividade não exista é recusado por "
            "chave estrangeira.",
            ATI_ACOMP,
        )

        # ------------------------------------------------------------- APÊNDICE
        S += [PageBreak(), P(f"Apêndice · As {total_tabelas()} tabelas do banco", "h1"),
              P("Todas as tabelas, por grupo, com o número de colunas — inclusive as de "
                "<font face='Courier' size='8.5'>ati_camf</font> e "
                "<font face='Courier' size='8.5'>camf</font>, que os blocos 5 e 6 não cobrem "
                "porque não são preenchidas pela ATI. Serve para consulta pontual: a estrutura "
                "completa de cada uma (tipos, tamanhos, valores padrão e comentários explicando "
                "decisões) está no próprio arquivo .sql, nos comandos "
                "<font face='Courier' size='8.5'>CREATE TABLE</font>.", "p")]

        for app_label, resumo, _ in apps_apendice():
            modelos = sorted(apps.get_app_config(app_label).get_models(),
                             key=lambda m: m._meta.db_table)
            S.append(Paragraph(f"{app_label} — {resumo} ({len(modelos)} tabelas)", e["h2"]))
            linhas = [[Paragraph("<b>Tabela</b>", e["celb"]),
                       Paragraph("<b>Colunas</b>", e["celb"]),
                       Paragraph("<b>Descrição</b>", e["celb"])]]
            for m in modelos:
                linhas.append([
                    Paragraph(f"<font face='Courier' size='7'>{m._meta.db_table}</font>", e["cel"]),
                    Paragraph(str(len(m._meta.fields)), e["cel"]),
                    Paragraph(str(m._meta.verbose_name).capitalize(), e["cel"]),
                ])
            S.append(KeepTogether([]) if False else self._tabela(
                linhas, [7 * cm, 1.6 * cm, 6.9 * cm], e))

        # ------------------------------------------------------------- contato
        S += [
            PageBreak(),
            P("Dúvidas", "h1"),
            P("Qualquer dúvida sobre a estrutura, sobre um campo específico ou sobre como montar "
              "o script, fale diretamente com a coordenação de TI da CAMF. A intenção é que este "
              "documento resolva a maior parte das perguntas, mas ele não substitui a conversa — "
              "e já está combinada uma reunião semanal curta para acompanhar essa transição.", "p"),
            P("Se algo neste documento divergir do que você observa no arquivo .sql, <b>o arquivo "
              "está certo</b> e o documento precisa ser corrigido: avise.", "p"),
        ]

        doc.build(S, onFirstPage=self._rodape, onLaterPages=self._rodape)
        tam = arq.stat().st_size / 1024
        self.stdout.write(self.style.SUCCESS(f"PDF gerado: {arq}  ({tam:,.0f} KB)"))

    def _rodape(self, canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(colors.grey)
        canvas.drawString(2 * cm, 1.2 * cm, "CAMF — Banco de dados do ciclo 2025-2027")
        canvas.drawRightString(A4[0] - 2 * cm, 1.2 * cm, f"pág. {doc.page}")
        canvas.restoreState()
