# -*- coding: utf-8 -*-
"""Gera o diagrama do banco como arquivo `.drawio`, para abrir em app.diagrams.net.

POR QUE ESTE FORMATO
--------------------
O `gerar_diagrama_er` produz Mermaid: ótimo para versionar, mas layout automático — não se
arrasta caixa. O DBeaver deixa arrastar, mas organiza por proximidade de chave estrangeira, e com
24 caixas vira um novelo.

O `.drawio` junta as duas coisas: as posições são calculadas aqui, **agrupadas por assunto**, e no
app.diagrams.net dá para arrastar, recolorir e exportar PNG/SVG/PDF. Gratuito e sem conta.

DOIS MODOS
----------
    --modo resumo    (padrão) uma caixa por tabela, só o nome e o que ela é.
                     Cabe numa folha. É o desenho para explicar o sistema.

    --modo colunas   toda coluna de toda tabela, com tipo, PK/FK e para onde a FK aponta.
                     São 197 colunas em 13 tabelas — não cabe em folha nenhuma, mas é a
                     referência de quem está escrevendo o script de carga.

COMO USAR O ARQUIVO
-------------------
1. Abra <https://app.diagrams.net> (não precisa de conta).
2. *Open Existing Diagram* e escolha o `.drawio`.
3. Arraste o que quiser; exporte em *File > Export as*.

Uso:
    python manage.py gerar_diagrama_drawio --saida PASTA
    python manage.py gerar_diagrama_drawio --saida PASTA --modo colunas
"""

from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

from django.core.management.base import BaseCommand
from django.db import models as djm

VERDE, CINZA, TINTA = "#1F6F63", "#6B7570", "#17231F"

# ---------------------------------------------------------------- modo resumo: posições à mão
CAIXAS_RESUMO = [
    ("ati_camf_plano",                  400,  60, 200, 50, "catalogo"),
    ("ati_orc_orcamento_rubrica",       720,  60, 220, 50, "ati"),
    ("ati_orc_meta",                    400, 160, 200, 50, "ati"),
    ("ati_orc_atividade",               380, 260, 240, 60, "eixo"),
    ("ati_orc_planejamento_atividade",   40, 400, 220, 50, "ati"),
    ("ati_acomp_timesheet",             290, 400, 190, 50, "ati"),
    ("ati_orc_orcamento_atividade",     520, 400, 220, 50, "ati"),
    ("ati_acomp_lancamento",            780, 400, 190, 50, "ati"),
    ("ati_orc_funcionario",             180, 510, 200, 50, "ati"),
    ("ati_orc_rateio_planejado",        520, 510, 200, 50, "ati"),
    ("ati_acomp_funcionario_cargo",      20, 610, 180, 50, "ati"),
    ("ati_acomp_funcionario_pagamento", 220, 610, 200, 50, "ati"),
    ("ati_orc_funcionario_custo",       440, 610, 180, 50, "ati"),
    ("ati_acomp_fornecedor",            700, 510, 180, 50, "ati"),
    ("ati_acomp_conta_bancaria",        900, 510, 180, 50, "catalogo"),
]

LEGENDAS = {
    "ati_camf_plano": "já vem no dump",
    "ati_orc_meta": "o que precisa ser entregue",
    "ati_orc_atividade": "TUDO PASSA POR AQUI",
    "ati_orc_orcamento_rubrica": "por tipo de despesa, mês a mês",
    "ati_orc_orcamento_atividade": "quanto foi orçado, mês a mês",
    "ati_acomp_timesheet": "horas gastas por atividade",
    "ati_orc_planejamento_atividade": "horas previstas",
    "ati_acomp_lancamento": "a despesa paga",
    "ati_orc_funcionario": "só o identificador, sem nome",
    "ati_acomp_funcionario_cargo": "cargo em cada mês",
    "ati_acomp_funcionario_pagamento": "a folha, mês a mês",
    "ati_orc_funcionario_custo": "custo previsto da folha",
    "ati_orc_rateio_planejado": "% do RH em cada plano",
    "ati_acomp_fornecedor": "quem recebeu o pagamento",
    "ati_acomp_conta_bancaria": "a CAMF cadastra",
}

SETAS_RESUMO = [
    ("ati_camf_plano", "ati_orc_meta", "tem várias", False),
    ("ati_camf_plano", "ati_orc_orcamento_rubrica", "", False),
    ("ati_orc_meta", "ati_orc_atividade", "uma meta por atividade", True),
    ("ati_orc_planejamento_atividade", "ati_orc_atividade", "", False),
    ("ati_acomp_timesheet", "ati_orc_atividade", "", False),
    ("ati_orc_orcamento_atividade", "ati_orc_atividade", "", False),
    ("ati_acomp_lancamento", "ati_orc_atividade", "o custo sobe por aqui", True),
    ("ati_orc_funcionario", "ati_acomp_timesheet", "", False),
    ("ati_orc_funcionario", "ati_orc_planejamento_atividade", "", False),
    ("ati_acomp_funcionario_cargo", "ati_orc_funcionario", "", False),
    ("ati_acomp_funcionario_pagamento", "ati_orc_funcionario", "", False),
    ("ati_orc_funcionario_custo", "ati_orc_funcionario", "", False),
    ("ati_orc_rateio_planejado", "ati_orc_funcionario", "", False),
    ("ati_acomp_fornecedor", "ati_acomp_lancamento", "", False),
    ("ati_acomp_conta_bancaria", "ati_acomp_lancamento", "", False),
]

FAIXAS_RESUMO = [
    ("O PLANEJADO — o que está no plano de trabalho aprovado", 0, 20, 1100, 330, "#DCEAE6"),
    ("AS PESSOAS — quem executa", 0, 370, 660, 320, "#F0EEE8"),
    ("O DINHEIRO — o que foi pago", 680, 370, 420, 320, "#F0EEE8"),
]

# ---------------------------------------------------------------- modo colunas: colunas por faixa
# Uma coluna do desenho por lista. `funcionario_custo` tem 46 campos e fica sozinho na dele.
COLUNAS_DO_DESENHO = [
    ("O PLANEJADO", VERDE, [
        "ati_orc_meta", "ati_orc_atividade",
        "ati_orc_orcamento_atividade", "ati_orc_orcamento_rubrica"]),
    ("AS PESSOAS · quem e quanto", CINZA, [
        "ati_orc_funcionario", "ati_acomp_timesheet",
        "ati_orc_planejamento_atividade", "ati_orc_rateio_planejado"]),
    ("AS PESSOAS · folha", CINZA, [
        "ati_acomp_funcionario_cargo", "ati_acomp_funcionario_pagamento"]),
    ("AS PESSOAS · custo previsto", CINZA, ["ati_orc_funcionario_custo"]),
    ("O DINHEIRO", CINZA, ["ati_acomp_fornecedor", "ati_acomp_lancamento"]),
]

LARGURA, ALTURA_LINHA, TOPO, GAP_X, GAP_Y = 330, 22, 30, 40, 60

ESTILO = {
    "eixo": (f"rounded=1;whiteSpace=wrap;html=1;fillColor=#DCEAE6;strokeColor={VERDE};"
             "strokeWidth=3;fontStyle=1;fontSize=14;fontColor=#123F38;"),
    "catalogo": (f"rounded=1;whiteSpace=wrap;html=1;fillColor=none;strokeColor={CINZA};"
                 "dashed=1;fontSize=12;fontColor=#3C463F;"),
    "ati": (f"rounded=1;whiteSpace=wrap;html=1;fillColor=#FFFFFF;strokeColor=#3C463F;"
            f"strokeWidth=1.5;fontSize=12;fontColor={TINTA};"),
}


def esc(html):
    return escape(html, {'"': "&quot;"})


def tipo_sql(campo):
    if isinstance(campo, djm.AutoField):
        return "int AI"
    if isinstance(campo, djm.ForeignKey):
        return "int"
    if isinstance(campo, djm.CharField):
        return f"varchar({campo.max_length})"
    if isinstance(campo, djm.DecimalField):
        return f"decimal({campo.max_digits},{campo.decimal_places})"
    if isinstance(campo, djm.TextField):
        return "longtext"
    if isinstance(campo, djm.BooleanField):
        return "tinyint(1)"
    if isinstance(campo, djm.DateTimeField):
        return "datetime"
    if isinstance(campo, djm.DateField):
        return "date"
    if isinstance(campo, djm.SmallIntegerField):
        return "smallint"
    if isinstance(campo, djm.IntegerField):
        return "int"
    return campo.get_internal_type().lower()


class Command(BaseCommand):
    help = "Gera o diagrama do banco em .drawio, para abrir e arrastar em app.diagrams.net."

    def add_arguments(self, parser):
        parser.add_argument("--saida", required=True, help="Pasta de destino")
        parser.add_argument("--modo", default="resumo", choices=["resumo", "colunas"])

    # ------------------------------------------------------------------ resumo
    def _resumo(self):
        partes = []
        for i, (titulo, x, y, w, h, cor) in enumerate(FAIXAS_RESUMO, start=1):
            partes.append(
                f'<mxCell id="faixa{i}" value="{escape(titulo)}" '
                f'style="rounded=1;whiteSpace=wrap;html=1;fillColor={cor};strokeColor=none;'
                f'verticalAlign=top;align=left;spacingLeft=12;spacingTop=6;fontSize=11;'
                f'fontColor={CINZA};fontStyle=1;opacity=45;" vertex="1" parent="1">'
                f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')
        for tabela, x, y, w, h, papel in CAIXAS_RESUMO:
            legenda = LEGENDAS.get(tabela, "")
            html = f"<b>{tabela}</b>"
            if legenda:
                html += f"<br><font style='font-size:10px;color:{CINZA}'>{legenda}</font>"
            partes.append(
                f'<mxCell id="{tabela}" value="{esc(html)}" style="{ESTILO[papel]}" '
                f'vertex="1" parent="1">'
                f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')
        for n, (orig, dest, rot, destaque) in enumerate(SETAS_RESUMO, start=1):
            cor = VERDE if destaque else "#3C463F"
            partes.append(
                f'<mxCell id="seta{n}" value="{escape(rot)}" '
                f'style="edgeStyle=orthogonalEdgeStyle;rounded=1;html=1;strokeColor={cor};'
                f'strokeWidth={2.5 if destaque else 1.3};fontSize=10;fontColor={cor};'
                f'endArrow=blockThin;endFill=1;" edge="1" parent="1" '
                f'source="{orig}" target="{dest}"><mxGeometry relative="1" as="geometry"/>'
                f'</mxCell>')
        return partes, 1120

    # ------------------------------------------------------------------ colunas
    def _colunas(self):
        from portal.tabelas import TABELAS
        por_nome = {t.tabela_sql: t.model for t in TABELAS.values()}
        detalhadas = set(por_nome)
        partes, x, largura_total, altura_max = [], 20, 0, 0

        for faixa, (titulo, cor, tabelas) in enumerate(COLUNAS_DO_DESENHO, start=1):
            y = 70
            partes.append(
                f'<mxCell id="tit{faixa}" value="{escape(titulo)}" '
                f'style="text;html=1;align=left;verticalAlign=middle;fontSize=12;fontStyle=1;'
                f'fontColor={cor};" vertex="1" parent="1">'
                f'<mxGeometry x="{x}" y="30" width="{LARGURA}" height="26" as="geometry"/></mxCell>')

            for nome in tabelas:
                model = por_nome[nome]
                campos = [f for f in model._meta.get_fields()
                          if hasattr(f, "attname") and not f.many_to_many]
                altura = TOPO + len(campos) * ALTURA_LINHA
                eixo = nome == "ati_orc_atividade"
                borda, espessura = (VERDE, 3) if eixo else ("#3C463F", 1.5)
                fundo = "#DCEAE6" if eixo else "#FFFFFF"
                legenda = LEGENDAS.get(nome, "")
                cab = f"<b>{nome}</b>"
                if legenda:
                    cab += f"<br><font style='font-size:9px;color:{CINZA}'>{legenda}</font>"

                partes.append(
                    f'<mxCell id="{nome}" value="{esc(cab)}" '
                    f'style="swimlane;html=1;childLayout=stackLayout;horizontal=1;startSize={TOPO};'
                    f'horizontalStack=0;resizeParent=0;collapsible=0;marginBottom=0;'
                    f'fillColor={fundo};strokeColor={borda};strokeWidth={espessura};'
                    f'fontSize=12;fontColor={TINTA};rounded=1;arcSize=4;" vertex="1" parent="1">'
                    f'<mxGeometry x="{x}" y="{y}" width="{LARGURA}" height="{altura}" '
                    f'as="geometry"/></mxCell>')

                for i, f in enumerate(campos):
                    marca, cor_marca = "", CINZA
                    if f.primary_key:
                        marca, cor_marca = "PK", VERDE
                    elif f.is_relation:
                        alvo = f.related_model._meta.db_table
                        marca = f"FK &#8594; {alvo}"
                        cor_marca = VERDE if alvo in detalhadas else CINZA
                    obrig = "" if (f.null or f.primary_key) else " *"
                    linha = (f"<b>{f.attname}</b>{obrig} "
                             f"<font style='color:{CINZA};font-size:9px'>{tipo_sql(f)}</font>")
                    if marca:
                        linha += f" <font style='color:{cor_marca};font-size:9px'>{marca}</font>"
                    partes.append(
                        f'<mxCell id="{nome}__{f.attname}" value="{esc(linha)}" '
                        f'style="text;html=1;align=left;verticalAlign=middle;spacingLeft=8;'
                        f'strokeColor=none;fillColor=none;overflow=hidden;rotatable=0;'
                        f'points=[[0,0.5],[1,0.5]];portConstraint=eastwest;fontSize=10;" '
                        f'vertex="1" parent="{nome}">'
                        f'<mxGeometry y="{TOPO + i * ALTURA_LINHA}" width="{LARGURA}" '
                        f'height="{ALTURA_LINHA}" as="geometry"/></mxCell>')

                y += altura + GAP_Y
                altura_max = max(altura_max, y)
            largura_total = x + LARGURA
            x += LARGURA + GAP_X

        # Setas só entre as tabelas desenhadas. FK para catálogo já está escrita na própria linha —
        # puxar linha para fora do desenho só cruzaria tudo sem informar nada.
        n = 0
        for nome, model in por_nome.items():
            for f in model._meta.get_fields():
                if not (f.many_to_one or f.one_to_one) or not hasattr(f, "attname"):
                    continue
                alvo = f.related_model._meta.db_table
                if alvo not in detalhadas or alvo == nome:
                    continue
                n += 1
                destaque = alvo == "ati_orc_atividade"
                cor = VERDE if destaque else "#8A9490"
                partes.append(
                    f'<mxCell id="lig{n}" style="edgeStyle=orthogonalEdgeStyle;rounded=1;html=1;'
                    f'strokeColor={cor};strokeWidth={2 if destaque else 1.2};'
                    f'endArrow=blockThin;endFill=1;exitX=1;exitY=0.5;entryX=0;entryY=0.5;" '
                    f'edge="1" parent="1" source="{nome}__{f.attname}" target="{alvo}">'
                    f'<mxGeometry relative="1" as="geometry"/></mxCell>')

        partes.append(self._legenda(20, altura_max + 30))
        return partes, largura_total

    def _legenda(self, x, y):
        html = (
            "<b>Como ler</b><br><br>"
            f"<b>nome</b> <font style='color:{CINZA};font-size:9px'>tipo</font> — a coluna e o tipo no MySQL<br>"
            "<b>*</b> — obrigatório (a coluna não aceita nulo)<br>"
            f"<font style='color:{VERDE}'>PK</font> — chave primária<br>"
            f"<font style='color:{VERDE}'>FK &#8594; tabela</font> — aponta para outra tabela DESTE desenho<br>"
            f"<font style='color:{CINZA}'>FK &#8594; tabela</font> — aponta para um catálogo da CAMF, "
            "que já vem preenchido no dump: você só referencia o id<br><br>"
            f"<font style='color:{VERDE}'><b>ati_orc_atividade</b></font> está destacada porque é o eixo: "
            "toda despesa, hora e orçamento aponta para ela, e ela aponta para uma única meta. "
            "É essa corrente que responde \"quanto custou a meta 7?\".<br><br>"
            "<b>Os dois eixos de orçamento descrevem o mesmo dinheiro.</b> "
            "orcamento_rubrica vê por tipo de despesa, orcamento_atividade vê por atividade. "
            "Não se somam — se conferem: os dois totais têm que fechar igual."
        )
        return (f'<mxCell id="legenda" value="{esc(html)}" '
                f'style="rounded=1;whiteSpace=wrap;html=1;fillColor=#F7F6F2;strokeColor={CINZA};'
                f'align=left;verticalAlign=top;spacingLeft=14;spacingTop=10;fontSize=11;" '
                f'vertex="1" parent="1">'
                f'<mxGeometry x="{x}" y="{y}" width="760" height="230" as="geometry"/></mxCell>')

    # ------------------------------------------------------------------ handle
    def handle(self, *args, **opts):
        modo = opts["modo"]
        partes, largura = self._resumo() if modo == "resumo" else self._colunas()

        sub = ("As 13 tabelas que a assessoria preenche" if modo == "resumo"
               else "As 13 tabelas que a assessoria preenche, coluna por coluna")
        html_titulo = (f"<b>Banco de dados da ATI — ciclo 2025-2027</b><br>"
                       f"<font style='font-size:11px;color:{CINZA}'>{sub} · CAMF · "
                       f"{date.today():%d/%m/%Y}</font>")
        titulo = (f'<mxCell id="titulo" value="{esc(html_titulo)}" '
                  f'style="text;html=1;align=left;verticalAlign=middle;fontSize=17;" '
                  f'vertex="1" parent="1">'
                  f'<mxGeometry x="20" y="-52" width="700" height="44" as="geometry"/></mxCell>')

        xml = ('<mxfile host="app.diagrams.net">\n'
               f'  <diagram name="Banco da ATI - {modo}">\n'
               '    <mxGraphModel dx="1400" dy="900" grid="1" gridSize="10" guides="1" '
               'tooltips="1" connect="1" arrows="1" fold="1" page="1" pageScale="1" '
               'pageWidth="1169" pageHeight="826" math="0" shadow="0">\n'
               '      <root>\n        <mxCell id="0"/>\n        <mxCell id="1" parent="0"/>\n'
               f'        {titulo}\n        ' + "\n        ".join(partes) +
               '\n      </root>\n    </mxGraphModel>\n  </diagram>\n</mxfile>\n')

        destino = Path(opts["saida"])
        destino.mkdir(parents=True, exist_ok=True)
        arq = destino / f"diagrama_ati_{modo}_{date.today():%Y%m%d}.drawio"
        arq.write_text(xml, encoding="utf-8")

        caixas = sum(1 for p in partes if 'vertex="1"' in p)
        setas = sum(1 for p in partes if 'edge="1"' in p)
        self.stdout.write(self.style.SUCCESS(f"Gerado: {arq}"))
        self.stdout.write(f"  modo {modo} - {caixas} caixas, {setas} setas, ~{largura}px de largura")
        self.stdout.write("\n  Abra em https://app.diagrams.net -> Open Existing Diagram.")
