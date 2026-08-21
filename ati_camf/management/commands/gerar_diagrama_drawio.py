# -*- coding: utf-8 -*-
"""Gera o diagrama do banco como arquivo `.drawio`, para abrir em app.diagrams.net.

POR QUE ESTE FORMATO
--------------------
O `gerar_diagrama_er` produz Mermaid, que é ótimo para versionar mas tem layout automático — não
se arrasta caixa. O DBeaver deixa arrastar, mas organiza por proximidade de chave estrangeira, e
com 24 caixas vira um novelo.

O `.drawio` junta as duas coisas: as posições são calculadas aqui, **agrupadas por assunto**, e no
app.diagrams.net dá para arrastar, recolorir e exportar PNG/SVG/PDF. É o mais próximo de um Miro
para este caso, e não custa nada.

COMO USAR O ARQUIVO
-------------------
1. Abra <https://app.diagrams.net> (não precisa de conta).
2. *Open Existing Diagram* e escolha o `.drawio` gerado.
3. Arraste o que quiser; exporte em *File > Export as*.

O LAYOUT
--------
Três faixas horizontais, na ordem em que a ATI trabalha:

    O PLANEJADO   plano -> meta -> atividade -> orçamento
    AS PESSOAS    funcionario e as tabelas de RH
    O DINHEIRO    fornecedor -> lançamento

`atividade` fica no centro e destacada: é o eixo por onde o custo sobe até a meta. Catálogo da
CAMF (que já vem preenchido no dump) sai tracejado, para a ATI ver de relance o que ela não
precisa criar.

Uso:
    python manage.py gerar_diagrama_drawio --saida "c:\\...\\dumps\\NACAB"
"""

from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

from django.core.management.base import BaseCommand

# ------------------------------------------------------------------ layout, por assunto
# (tabela, x, y, largura, altura, papel)
#   papel: 'eixo' destaca | 'catalogo' tracejado (a CAMF preenche) | 'ati' normal
CAIXAS = [
    # ---- O PLANEJADO
    ("ati_camf_plano",             400,  60, 200, 50, "catalogo"),
    ("ati_orc_orcamento_rubrica",  720,  60, 220, 50, "ati"),
    ("ati_orc_meta",               400, 160, 200, 50, "ati"),
    ("ati_orc_atividade",          380, 260, 240, 60, "eixo"),
    # ---- as quatro que apontam para atividade
    ("ati_orc_planejamento_atividade",  40, 400, 220, 50, "ati"),
    ("ati_acomp_timesheet",            290, 400, 190, 50, "ati"),
    ("ati_orc_orcamento_atividade",    520, 400, 220, 50, "ati"),
    ("ati_acomp_lancamento",           780, 400, 190, 50, "ati"),
    # ---- AS PESSOAS
    ("ati_orc_funcionario",            180, 510, 200, 50, "ati"),
    ("ati_orc_rateio_planejado",       520, 510, 200, 50, "ati"),
    ("ati_acomp_funcionario_cargo",     20, 610, 180, 50, "ati"),
    ("ati_acomp_funcionario_pagamento",220, 610, 200, 50, "ati"),
    ("ati_orc_funcionario_custo",      440, 610, 180, 50, "ati"),
    # ---- O DINHEIRO
    ("ati_acomp_fornecedor",           700, 510, 180, 50, "ati"),
    ("ati_acomp_conta_bancaria",       900, 510, 180, 50, "catalogo"),
]

LEGENDAS = {
    "ati_camf_plano": "já vem no dump",
    "ati_orc_meta": "o que precisa ser entregue",
    "ati_orc_atividade": "TUDO PASSA POR AQUI",
    "ati_orc_orcamento_rubrica": "por tipo de despesa, mês a mês",
    "ati_orc_orcamento_atividade": "quanto foi orçado",
    "ati_acomp_timesheet": "horas gastas",
    "ati_orc_planejamento_atividade": "horas previstas",
    "ati_acomp_lancamento": "a despesa paga",
    "ati_orc_funcionario": "só o identificador, sem nome",
    "ati_acomp_funcionario_cargo": "cargo por mês",
    "ati_acomp_funcionario_pagamento": "a folha",
    "ati_orc_funcionario_custo": "custo previsto",
    "ati_orc_rateio_planejado": "% do RH em cada plano",
    "ati_acomp_fornecedor": "quem recebeu",
    "ati_acomp_conta_bancaria": "a CAMF cadastra",
}

# (origem, destino, rótulo, destaque)
SETAS = [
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

FAIXAS = [
    ("O PLANEJADO — o que está no plano de trabalho aprovado", 0, 20, 1100, 330, "#DCEAE6"),
    ("AS PESSOAS — quem executa", 0, 370, 660, 320, "#F0EEE8"),
    ("O DINHEIRO — o que foi pago", 680, 370, 420, 320, "#F0EEE8"),
]

ESTILO = {
    "eixo": ("rounded=1;whiteSpace=wrap;html=1;fillColor=#DCEAE6;strokeColor=#1F6F63;"
             "strokeWidth=3;fontStyle=1;fontSize=14;fontColor=#123F38;"),
    "catalogo": ("rounded=1;whiteSpace=wrap;html=1;fillColor=none;strokeColor=#6B7570;"
                 "dashed=1;fontSize=12;fontColor=#3C463F;"),
    "ati": ("rounded=1;whiteSpace=wrap;html=1;fillColor=#FFFFFF;strokeColor=#3C463F;"
            "strokeWidth=1.5;fontSize=12;fontColor=#17231F;"),
}


class Command(BaseCommand):
    help = "Gera o diagrama do banco em .drawio, para abrir e arrastar em app.diagrams.net."

    def add_arguments(self, parser):
        parser.add_argument("--saida", required=True, help="Pasta de destino")

    def handle(self, *args, **opts):
        partes = []
        for i, (titulo, x, y, w, h, cor) in enumerate(FAIXAS, start=1):
            partes.append(
                f'<mxCell id="faixa{i}" value="{escape(titulo)}" '
                f'style="rounded=1;whiteSpace=wrap;html=1;fillColor={cor};strokeColor=none;'
                f'verticalAlign=top;align=left;spacingLeft=12;spacingTop=6;fontSize=11;'
                f'fontColor=#6B7570;fontStyle=1;opacity=45;" vertex="1" parent="1">'
                f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')

        for tabela, x, y, w, h, papel in CAIXAS:
            legenda = LEGENDAS.get(tabela, "")
            # O `value` do draw.io é HTML, mas mora dentro de um ATRIBUTO XML: a marcação toda
            # precisa ir escapada, senão o arquivo não abre.
            html = f"<b>{tabela}</b>"
            if legenda:
                html += f"<br><font style='font-size:10px;color:#6B7570'>{legenda}</font>"
            rotulo = escape(html, {'"': "&quot;"})
            partes.append(
                f'<mxCell id="{tabela}" value="{rotulo}" style="{ESTILO[papel]}" '
                f'vertex="1" parent="1">'
                f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')

        for n, (origem, destino, rotulo, destaque) in enumerate(SETAS, start=1):
            cor = "#1F6F63" if destaque else "#3C463F"
            largura = 2.5 if destaque else 1.3
            partes.append(
                f'<mxCell id="seta{n}" value="{escape(rotulo)}" '
                f'style="edgeStyle=orthogonalEdgeStyle;rounded=1;html=1;strokeColor={cor};'
                f'strokeWidth={largura};fontSize=10;fontColor={cor};endArrow=blockThin;'
                f'endFill=1;" edge="1" parent="1" source="{origem}" target="{destino}">'
                f'<mxGeometry relative="1" as="geometry"/></mxCell>')

        html_titulo = (
            "<b>Banco de dados da ATI — ciclo 2025-2027</b><br>"
            "<font style='font-size:11px;color:#6B7570'>As 13 tabelas que a assessoria "
            f"preenche · CAMF · {date.today():%d/%m/%Y}</font>")
        titulo = (f'<mxCell id="titulo" value="{escape(html_titulo, {chr(34): "&quot;"})}" '
                  f'style="text;html=1;align=left;verticalAlign=middle;fontSize=17;" '
                  f'vertex="1" parent="1">'
                  f'<mxGeometry x="0" y="-50" width="600" height="44" as="geometry"/></mxCell>')

        xml = (
            '<mxfile host="app.diagrams.net">\n'
            '  <diagram name="Banco da ATI">\n'
            '    <mxGraphModel dx="1400" dy="900" grid="1" gridSize="10" guides="1" '
            'tooltips="1" connect="1" arrows="1" fold="1" page="1" pageScale="1" '
            'pageWidth="1169" pageHeight="826" math="0" shadow="0">\n'
            '      <root>\n'
            '        <mxCell id="0"/>\n'
            '        <mxCell id="1" parent="0"/>\n'
            f'        {titulo}\n        ' + "\n        ".join(partes) + '\n'
            '      </root>\n'
            '    </mxGraphModel>\n'
            '  </diagram>\n'
            '</mxfile>\n'
        )

        destino = Path(opts["saida"])
        destino.mkdir(parents=True, exist_ok=True)
        arq = destino / f"diagrama_ati_{date.today():%Y%m%d}.drawio"
        arq.write_text(xml, encoding="utf-8")

        self.stdout.write(self.style.SUCCESS(f"Gerado: {arq}"))
        self.stdout.write(f"  {len(CAIXAS)} tabelas · {len(SETAS)} relações · {len(FAIXAS)} faixas")
        self.stdout.write("\n  Abra em https://app.diagrams.net -> Open Existing Diagram.")
        self.stdout.write("  La da para arrastar as caixas e exportar em File > Export as.")
