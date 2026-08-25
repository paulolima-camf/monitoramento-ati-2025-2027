# -*- coding: utf-8 -*-
"""
Gera a MESMA documentação do `gerar_pdf_ati`, em .docx editável.

Motivo (pedido do usuário, 14/08): o PDF não dá para editar, e o texto precisa ser revisado por
quem conhece o processo antes de ir para as ATIs. O .docx sai do mesmo dicionário de tabelas
(`_dicionario_tabelas.py`) e da mesma leitura do banco, então os dois arquivos não divergem —
mas o .docx é o que se corrige à mão.

Fluxo esperado: gera o .docx -> você edita no Word -> exporta o PDF final dali, ou pede para o
texto corrigido voltar para `_dicionario_tabelas.py` e regenera os dois.

Uso:
    python manage.py gerar_docx_ati --saida "c:\\Users\\PauloLima\\Documents\\dumps"
"""

from datetime import date
from pathlib import Path

from django.apps import apps
from django.core.management.base import BaseCommand, CommandError

from ati_camf.blocos import BLOCOS

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from ati_camf.management.commands._dicionario_tabelas import ATI_ACOMP, ATI_ORC
from ati_camf.management.commands.gerar_pdf_ati import (
    APPS_DESCRICAO, DE_PARA_NASCEU, DE_PARA_SUMIU, SEIS_TABELAS, apps_apendice, total_tabelas,
)

AZUL = RGBColor(0x1F, 0x4E, 0x79)
VERMELHO = RGBColor(0xB0, 0x00, 0x20)
CINZA = RGBColor(0x55, 0x55, 0x55)

COR_STATUS = {
    "novo": (RGBColor(0x1E, 0x7A, 0x4C), "NOVO"),
    "removido": (RGBColor(0xB2, 0x3B, 0x3B), "REMOVIDO"),
    "alterado": (RGBColor(0xA6, 0x69, 0x0A), "ALTERADO"),
}


def _sombrear(celula, hexcor):
    """python-docx não expõe cor de fundo de célula — precisa ir no XML."""
    tc = celula._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hexcor)
    tc.append(shd)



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
    help = "Gera a documentação do banco em .docx editável (mesmo conteúdo do PDF)."

    def add_arguments(self, parser):
        parser.add_argument("--saida", required=True)
        parser.add_argument("--ati", default="NACAB", help="ATI de destino — filtra os IDs listados")
        parser.add_argument("--bloco-id", default=None,
                            help="Bloco de milhão da ATI. Por padrão vem de ati_camf/blocos.py — só passe para sobrepor.")

    # ------------------------------------------------------------------ helpers
    def _h1(self, doc, texto):
        p = doc.add_heading(texto, level=1)
        for r in p.runs:
            r.font.color.rgb = AZUL
            r.font.size = Pt(16)
        return p

    def _h2(self, doc, texto):
        p = doc.add_heading(texto, level=2)
        for r in p.runs:
            r.font.color.rgb = AZUL
            r.font.size = Pt(12.5)
        return p

    def _p(self, doc, texto, tamanho=10, cor=None, negrito=False, italico=False):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        r = p.add_run(texto)
        r.font.size = Pt(tamanho)
        r.bold = negrito
        r.italic = italico
        if cor is not None:
            r.font.color.rgb = cor
        return p

    def _mono(self, doc, texto, tamanho=8):
        p = doc.add_paragraph()
        r = p.add_run(texto)
        r.font.name = "Consolas"
        r.font.size = Pt(tamanho)
        return p

    def _alerta(self, doc, texto):
        p = self._p(doc, texto, tamanho=9.5, cor=VERMELHO)
        p.paragraph_format.left_indent = Cm(0.4)
        p.paragraph_format.space_before = Pt(4)
        p.paragraph_format.space_after = Pt(8)
        return p

    def _tabela(self, doc, cabecalhos, linhas, larguras):
        t = doc.add_table(rows=1, cols=len(cabecalhos))
        t.style = "Table Grid"
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        hdr = t.rows[0].cells
        for i, texto in enumerate(cabecalhos):
            hdr[i].text = ""
            r = hdr[i].paragraphs[0].add_run(texto)
            r.bold = True
            r.font.size = Pt(8.5)
            r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
            _sombrear(hdr[i], "1F4E79")
        for linha in linhas:
            cels = t.add_row().cells
            for i, valor in enumerate(linha):
                cels[i].text = ""
                par = cels[i].paragraphs[0]
                if isinstance(valor, tuple):          # (texto, status) da coluna "Mudou?"
                    texto, status = valor
                    r = par.add_run(texto)
                    r.font.size = Pt(7)
                    r.bold = True
                    if status in COR_STATUS:
                        r.font.color.rgb = COR_STATUS[status][0]
                    else:
                        r.font.color.rgb = RGBColor(0x99, 0x99, 0x99)
                else:
                    r = par.add_run(str(valor))
                    r.font.size = Pt(8.5)
        for i, larg in enumerate(larguras):
            for linha in t.rows:
                linha.cells[i].width = Cm(larg)
        doc.add_paragraph()
        return t

    # ------------------------------------------------------------------ handle
    def handle(self, *args, **opts):
        destino = Path(opts["saida"])
        destino.mkdir(parents=True, exist_ok=True)
        ati = opts["ati"]
        arq = destino / f"Banco_Dados_2025-2027_documentacao_{ati}_{date.today():%Y%m%d}.docx"
        bloco = opts["bloco_id"] or _bloco_da_ati(ati)

        doc = Document()
        sec = doc.sections[0]
        sec.left_margin = sec.right_margin = Cm(2.2)
        sec.top_margin = sec.bottom_margin = Cm(2.0)
        estilo = doc.styles["Normal"]
        estilo.font.name = "Calibri"
        estilo.font.size = Pt(10)

        # ------------------------------------------------------------ capa
        t = doc.add_heading(f"Banco de dados da ATI {ati}", level=0)
        for r in t.runs:
            r.font.color.rgb = AZUL
        self._p(doc, f"Ciclo 2025-2027 — documentação completa para a equipe técnica da {ati}",
                tamanho=12, cor=CINZA)
        self._p(doc, f"Versão de {date.today():%d/%m/%Y}", tamanho=9, cor=CINZA, italico=True)
        doc.add_paragraph()

        self._p(doc, "Este documento acompanha o arquivo .sql enviado junto. O arquivo contém a "
                     "estrutura completa do banco, os catálogos da CAMF e o cadastro base "
                     "(regiões, instituições e planos) já preenchidos.")
        self._p(doc, "A leitura recomendada é sequencial: o bloco 1 mostra o que mudou em relação "
                     "ao banco anterior; o bloco 2 é o passo a passo de como montar o script; o "
                     "bloco 3 explica a regra que mais gera dúvida; e o bloco 4 descreve a "
                     "estrutura de espaços participativos.")
        self._p(doc, "Os blocos 5 e 6 são a referência de trabalho — cada tabela de ati_orc (o "
                     "planejado) e de ati_acomp (o executado), com a função de cada coluna e o "
                     "que mudou nela. As tabelas aparecem em ordem de importância da mudança.")

        self._tabela(doc, ["Bloco", "Assunto"], [
            ["1", "De-para: o que mudou do banco antigo para o novo"],
            ["2", "Como montar o script SQL — as 6 tabelas, ordem e faixa de IDs"],
            ["3", "Meta ↔ atividade: a regra de ouro deste ciclo"],
            ["4", "Espaço participativo: a estrutura nova"],
            ["5", "ati_orc tabela a tabela — o que planejar, coluna por coluna"],
            ["6", "ati_acomp tabela a tabela — o que executar, coluna por coluna"],
            ["A", f"Apêndice: as {total_tabelas()} tabelas do banco, por grupo"],
        ], [2.0, 14.5])

        # -------------------------------------------------- os 4 grupos + IDs
        doc.add_page_break()
        self._h1(doc, "Antes de tudo: os quatro grupos de tabelas")
        self._p(doc, "O banco é dividido em quatro apps, e o nome de cada tabela começa com o do "
                     "app a que pertence. Saber a que grupo uma tabela pertence já diz quem a "
                     "preenche:")
        self._tabela(doc, ["Grupo", "É", "Quem preenche e o que significa"],
                     [[n, r, d] for n, r, d in APPS_DESCRICAO], [2.6, 3.4, 10.5])

        self._alerta(doc, "O preenchimento do orçamento é responsabilidade da ATI. As tabelas de "
                          "ati_orc — metas, atividades e o orçamento mês a mês — são preenchidas "
                          "pela sua equipe, a partir do plano de trabalho da sua ATI. É esse dado "
                          "que a CAMF usa para acompanhar a execução, e é por isso que ele "
                          "precisa refletir exatamente o que está no seu plano.")
        self._p(doc, "O cadastro base já vem preenchido no arquivo — regiao, instituicao, "
                     "instituicao_regiao e plano. São os IDs que você referencia em todo INSERT: "
                     "sem eles, nenhuma linha de fornecedor, funcionário ou atividade entra.")

        self._bloco_ids(doc, ati)

        # ------------------------------------------------------------ bloco 1
        doc.add_page_break()
        self._h1(doc, "Bloco 1 · De-para: banco antigo → banco novo")
        self._h2(doc, "O que saiu")
        self._tabela(doc, ["O que era", "Onde ficava", "Por quê"],
                     [[a, b, c] for a, b, c in DE_PARA_SUMIU], [4.6, 4.4, 7.5])
        self._h2(doc, "O que nasceu")
        self._tabela(doc, ["Tabela / campo", "Grupo", "O que é"],
                     [[a, b, c] for a, b, c in DE_PARA_NASCEU], [4.6, 2.4, 9.5])
        self._h2(doc, "O que mudou de granularidade")
        self._p(doc, "O orçamento passou de ano + semestre para ano + mês. As tabelas "
                     "orcamento_rubrica e orcamento_atividade têm as colunas ano e mes. Motivo: a "
                     "auditoria externa (Ernst & Young) confere orçado contra realizado mês a "
                     "mês, e com dado semestral a conferência não fechava.")

        # ------------------------------------------------------------ bloco 2
        doc.add_page_break()
        self._h1(doc, "Bloco 2 · Como montar o script SQL")
        self._h2(doc, "As 6 tabelas e a ordem de envio")
        self._p(doc, "A ordem importa: cada tabela depende de FKs que já precisam existir no "
                     "banco. Enviar fora de ordem gera erro de constraint.")
        self._tabela(doc, ["#", "Tabela", "Depende de", "O que é"],
                     [[a, b, c, d] for a, b, c, d in SEIS_TABELAS], [0.9, 5.2, 4.2, 6.2])

        self._h2(doc, f"A faixa de IDs reservada à {ati}: bloco {bloco}")
        self._p(doc, f"A sua ATI tem um bloco de milhão inteiro reservado, usado em todas as "
                     f"tabelas que ela popula por script. O bloco da {ati} é o {bloco}: todo id "
                     f"que você gerar deve começar em {int(bloco)}.000.001.")
        self._alerta(doc, "Isso vale para atividade, fornecedor, funcionario, lancamento e "
                          "timesheet. Nunca use AUTO_INCREMENT nessas tabelas — sempre informe o "
                          "id explicitamente. Se duas ATIs deixarem o banco escolher o id, os "
                          "blocos se misturam e não há como separar depois.")

        # O instituicao_id do exemplo vem do banco, não fixo: com 4 ATIs, um `3` cravado no
        # código mandaria o id da NACAB no documento das outras três.
        from ati_camf.models import instituicao as _m_inst
        _inst_ex = _m_inst.objects.filter(nome__icontains=ati).first()
        id_inst = _inst_ex.id if _inst_ex else 0

        self._h2(doc, "Exemplo de INSERT")
        self._mono(doc, f"""-- 1) Fornecedor
INSERT INTO ati_acomp_fornecedor
  (id, instituicao_id, cnpj, nome, cidade, sigla_estado, cep, dt_criacao, dt_atualizacao)
VALUES
  ({bloco}000001, {id_inst}, '12345678000199', 'Grafica Regional Ltda',
   'Paraopeba', 'MG', '35774000', NOW(), NOW());

-- 2) Funcionario  (identificador = o codigo interno da ATI, nao o nome)
INSERT INTO ati_orc_funcionario
  (id, instituicao_id, identificador, dt_contratacao,
   saldo_anterior_13, saldo_anterior_ferias, saldo_anterior_rescisao,
   saldo_anterior_total, dt_criacao, dt_atualizacao)
VALUES
  ({bloco}000001, {id_inst}, 'FUNC-0421', '2026-05-04',
   0.00, 0.00, 0.00, 0.00, NOW(), NOW());

-- 3) Timesheet  (uma linha por funcionario + dia + atividade)
INSERT INTO ati_acomp_timesheet
  (id, funcionario_id, atividade_id, dt_timesheet,
   horas_realizadas, indica_rateio_padrao, dt_criacao, dt_atualizacao)
VALUES
  ({bloco}000001, {bloco}000001, {bloco}000001, '2026-06-15',
   4.00, 0, NOW(), NOW());""")

        self._h2(doc, "Como restaurar o arquivo .sql")
        self._p(doc, "Linha de comando:  mysql -u root -p < nome_do_arquivo.sql")
        self._p(doc, "DBeaver: clique direito na conexão → Tools → Restore database → selecione o "
                     "arquivo. O arquivo já cria o banco (CREATE DATABASE) e o seleciona, então "
                     "não é preciso criar nada antes. Gerado em MySQL 8.0, charset utf8mb4.")
        self._alerta(doc, "Este arquivo não apaga nada. Não há DROP DATABASE nem DROP TABLE nele. "
                          "Tudo é “crie se não existir”: o banco, as tabelas e os dados de "
                          "catálogo. Se você rodar o arquivo duas vezes por engano, ou rodar por "
                          "cima de um banco em que já trabalhou, nada do que você preencheu é "
                          "perdido.")
        self._p(doc, "A contrapartida: se a CAMF mudar o valor de uma linha de catálogo, rodar "
                     "este arquivo de novo não atualiza a linha antiga — ela é ignorada por já "
                     "existir. Quando um catálogo mudar, a CAMF avisa e manda o UPDATE junto.")

        # ------------------------------------------------------------ bloco 3
        doc.add_page_break()
        self._h1(doc, "Bloco 3 · Meta ↔ atividade: a regra de ouro")
        self._alerta(doc, "Uma atividade pertence a uma única meta. Não é uma sugestão de "
                          "preenchimento — é uma FK obrigatória em ati_orc_atividade.meta_id. Sem "
                          "meta, a atividade não entra no banco.")
        self._h2(doc, "Por que a CAMF exige isso")
        self._p(doc, "Porque é o que torna possível responder “quanto custou a meta 7?”. O custo "
                     "sobe pela cadeia: cada lançamento aponta para uma atividade, cada atividade "
                     "aponta para uma meta. Se uma atividade pudesse pertencer a duas metas, o "
                     "mesmo real seria contado duas vezes e o rollup por meta deixaria de fechar "
                     "com o total do plano.")
        self._h2(doc, "Como o vínculo sobe")
        self._tabela(doc, ["Nível", "Tabela", "Aponta para"], [
            ["Despesa", "ati_acomp_lancamento", "uma atividade"],
            ["Horas", "ati_acomp_timesheet", "uma atividade"],
            ["Execução", "ati_orc_atividade", "uma meta (obrigatório)"],
            ["Entrega", "ati_orc_meta", "um plano"],
            ["Contrato", "ati_camf_plano", "uma instituição"],
        ], [2.4, 6.6, 6.5])
        self._h2(doc, "Como conferir se o seu vínculo está correto")
        self._mono(doc, """SELECT m.codigo_local, m.descricao, COUNT(a.id) AS atividades
FROM ati_orc_meta m
LEFT JOIN ati_orc_atividade a ON a.meta_id = m.id
WHERE m.plano_id = <id do seu plano>
GROUP BY m.id ORDER BY m.codigo_local;""")
        self._p(doc, "Toda meta do seu plano deve aparecer. Meta com 0 atividades é sinal de que "
                     "faltou vincular alguma coisa — ou de que a meta não tem execução prevista "
                     "neste ciclo, o que também acontece e é legítimo.")
        self._p(doc, "A numeração da meta é local ao seu plano. Use em codigo_local exatamente o "
                     "código que está no seu plano de trabalho — inclusive se for alfanumérico "
                     "(MA04, MR01).")

        # ------------------------------------------------------------ bloco 4
        doc.add_page_break()
        self._h1(doc, "Bloco 4 · Espaço participativo")
        self._p(doc, "Um espaço participativo é a granularidade abaixo da atividade: uma reunião "
                     "de conselho, uma comissão, uma visita técnica, um atendimento. São cinco "
                     "tabelas — uma principal e quatro de detalhe. Vamos implementar os espaços "
                     "participativos no banco de dados e manter a possibilidade de envio por "
                     "excel.")
        self._tabela(doc, ["Tabela", "O que guarda"], [
            ["espaco_participativo",
             "O encontro em si: atividade principal, categoria, modalidade, região, início e fim "
             "(com hora), município, nº de participantes, nº de profissionais, pauta, "
             "encaminhamentos, demandas e origem da demanda."],
            ["..._comunidade",
             "Quantas pessoas de cada comunidade vieram. Uma linha por comunidade."],
            ["..._atividade",
             "As atividades secundárias, quando o encontro cobre mais de uma pauta."],
            ["..._profissional",
             "A composição da equipe por função e quantidade (Facilitador: 2, Relatoria: 1...)."],
            ["..._participante",
             "Quem participou, pelo ID que a própria ATI usa. Guardamos só o ID, nunca o nome."],
        ], [4.6, 11.9])

        self._h2(doc, "O que muda no que você manda hoje")
        self._p(doc, "Três colunas que hoje chegam agregadas numa string só continuam podendo vir "
                     "assim — a CAMF normaliza na importação — mas agora cada uma vira uma tabela:")
        self._tabela(doc, ["Coluna", "Formato", "Vira"], [
            ["comunidade", "Pontinha: 19;Lagoinha: 4", "uma linha por comunidade + nº de pessoas"],
            ["equipe_executora", "Facilitador: 2;Relatoria: 1", "uma linha por função + quantidade"],
            ["id_participantes", "15378;15359;14184", "uma linha por pessoa/espaço"],
        ], [3.8, 5.7, 7.0])

        self._h2(doc, "O pedido concreto: o código da atividade")
        self._alerta(doc, "É o único ponto em que precisamos de mudança no que você envia. Hoje a "
                          "coluna que liga o espaço à atividade vem preenchida em cerca de 18% "
                          "das linhas e como texto livre, não como código. Sem esse vínculo não é "
                          "possível cruzar o que aconteceu no território com o que foi gasto.")
        self._p(doc, "O que pedimos é uma coluna codigo_atividade preenchida com o código da "
                     "atividade do plano vigente (MA04, MR01, MG00...) — o mesmo código que você "
                     "usa no ati_orc. Se o encontro cobriu mais de uma atividade, mande as demais "
                     "numa coluna separada; elas entram como atividades secundárias.")
        self._p(doc, "Sobre duração: o campo agora é início + fim, com data e hora. Encontros que "
                     "atravessam vários dias são aceitos, e o atendimento de escritório agregado "
                     "por mês inteiro também.")

        # -------------------------------------------------------- blocos 5 e 6
        self._bloco_dicionario(
            doc, "Bloco 5 · ati_orc tabela a tabela — o planejado",
            "Este é o módulo do planejado, preenchido pela sua equipe. Ele traduz o plano de "
            "trabalho da sua ATI para o banco: as metas, as atividades que as cumprem e o "
            "orçamento de cada uma, mês a mês.",
            ATI_ORC)

        self._bloco_dicionario(
            doc, "Bloco 6 · ati_acomp tabela a tabela — o executado",
            "Este é o módulo que você já enviava por script — RH, folha, lançamentos e horas. Boa "
            "parte não mudou e está marcada como tal. O que mudou de verdade está no topo. Todas "
            "estas tabelas dependem de ati_orc já estar carregado: um lançamento ou um timesheet "
            "cuja atividade não exista é recusado por chave estrangeira.",
            ATI_ACOMP)

        # ------------------------------------------------------------ apêndice
        doc.add_page_break()
        self._h1(doc, f"Apêndice · As {total_tabelas()} tabelas do banco")
        self._p(doc, "Todas as tabelas, por grupo, com o número de colunas — inclusive as de "
                     "ati_camf e camf, que os blocos 5 e 6 não cobrem porque não são preenchidas "
                     "pela ATI.")
        for app_label, resumo, _ in apps_apendice():
            modelos = sorted(apps.get_app_config(app_label).get_models(),
                             key=lambda m: m._meta.db_table)
            self._h2(doc, f"{app_label} — {resumo} ({len(modelos)} tabelas)")
            self._tabela(doc, ["Tabela", "Colunas", "Descrição"],
                         [[m._meta.db_table, str(len(m._meta.fields)),
                           str(m._meta.verbose_name).capitalize()] for m in modelos],
                         [7.0, 1.8, 7.7])

        # ------------------------------------------------------------- dúvidas
        doc.add_page_break()
        self._h1(doc, "Dúvidas")
        self._p(doc, "Qualquer dúvida sobre a estrutura, sobre um campo específico ou sobre como "
                     "montar o script, fale diretamente com a coordenação de TI da CAMF.")
        self._p(doc, "Se algo neste documento divergir do que você observa no arquivo .sql, o "
                     "arquivo está certo e o documento precisa ser corrigido: avise.")

        doc.save(str(arq))
        tam = arq.stat().st_size / 1024
        self.stdout.write(self.style.SUCCESS(f"DOCX gerado: {arq}  ({tam:,.0f} KB)"))

    # ------------------------------------------------------------------ blocos
    def _bloco_ids(self, doc, ati):
        """Mesma regra de filtro do `gerar_dump_ati` — o documento não pode listar um id que não
        esteja no arquivo .sql."""
        from ati_camf.models import instituicao, plano, regiao

        inst = instituicao.objects.filter(nome__icontains=ati).first()

        self._h2(doc, "Os IDs que você vai usar")
        self._p(doc, "Identificadores do cadastro base, já incluídos no arquivo .sql. Toda linha "
                     "que você inserir aponta para um deles — pode conferir direto no banco "
                     "depois de restaurar.")

        self._tabela(doc, ["id", "Código", "Nome"],
                     [[str(r.id), r.codigo, r.nome] for r in regiao.objects.order_by("id")],
                     [1.6, 2.4, 12.5])

        qs = instituicao.objects.filter(id=inst.id) if inst else instituicao.objects.none()
        qs = (qs | instituicao.objects.filter(tipo__icontains="Gestora")).distinct().order_by("id")
        self._tabela(doc, ["id", "Instituição", "Tipo"],
                     [[str(i.id), i.nome, str(i.tipo)] for i in qs], [1.6, 9.0, 5.9])
        self._p(doc, "A Entidade Gestora (Cáritas) aparece porque parte dos registros a "
                     "referencia. As demais assessorias não vão no arquivo.", tamanho=9)

        planos = list(plano.objects.filter(instituicao=inst).order_by("id")) if inst else []
        if planos:
            self._tabela(doc, ["id", "Plano", "Tipo"],
                         [[str(p.id), p.nome, p.get_tipo_plano_display()] for p in planos],
                         [1.4, 9.6, 5.5])
            self._p(doc, "É para estes ids que a sua meta, a sua atividade e o seu orçamento "
                         "apontam. Cada ATI tem o seu próprio plano de trabalho, com o valor "
                         "contratado dela — o plano não é compartilhado entre assessorias.")
        else:
            self._alerta(doc, "Nenhum plano cadastrado ainda para esta ATI — peça o cadastro à "
                              "CAMF antes de montar o script.")

    def _bloco_dicionario(self, doc, titulo, intro, entradas):
        doc.add_page_break()
        self._h1(doc, titulo)
        self._p(doc, intro)
        self._p(doc, "As tabelas estão em ordem de importância da mudança, não em ordem "
                     "alfabética: o que mudou mais vem primeiro. Na coluna “Mudou?”: NOVO = campo "
                     "que não existia · REMOVIDO = saiu do banco, apague do seu script · ALTERADO "
                     "= existe, mas mudou de sentido ou de regra.")

        for ent in entradas:
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(14)
            r = p.add_run(ent["tabela"])
            r.font.name = "Consolas"
            r.font.size = Pt(12)
            r.bold = True
            r.font.color.rgb = AZUL

            self._p(doc, ent["titulo"], tamanho=10.5, negrito=True)
            self._p(doc, ent["mudanca"], tamanho=8, cor=AZUL, negrito=True)
            self._p(doc, ent["resumo"], tamanho=9.5)
            if ent.get("unico") and ent["unico"] != "—":
                self._p(doc, f"Chave única: {ent['unico']}", tamanho=8.5, cor=CINZA)

            if ent["colunas"]:
                linhas = []
                for nome, status, desc in ent["colunas"]:
                    rotulo = COR_STATUS[status][1] if status in COR_STATUS else "—"
                    linhas.append([nome, (rotulo, status), desc])
                self._tabela(doc, ["Coluna", "Mudou?", "O que é"], linhas, [4.3, 2.0, 10.2])

            if ent.get("atencao"):
                self._alerta(doc, f"Atenção. {ent['atencao']}")
