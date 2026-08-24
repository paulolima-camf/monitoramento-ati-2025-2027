# -*- coding: utf-8 -*-
"""Gera os modelos `.xlsx` de orçamento para uma ATI preencher, com os ids reais dela.

POR QUE NÃO O EXEMPLO DO PORTAL
-------------------------------
O portal já baixa um exemplo por tabela, mas ele **não traz a coluna `id`** — no portal o id é
atribuído na hora. Num arquivo que a ATI preenche e devolve, isso é problema: sem `id` explícito o
banco usaria auto-increment, e o dado cairia **fora do bloco de milhão** reservado à ATI.

Aqui o `id` é a primeira coluna, já com o número inicial do bloco no exemplo. O importador aceita
`id` vindo do arquivo e recusa duplicata (ver `portal/importador.py`).

O QUE SAI
---------
Um `.xlsx` por tabela, cada um com três abas:

    dados        cabeçalho + duas linhas de exemplo — é onde a ATI escreve
    como preencher  coluna por coluna: o que é, obrigatório, formato, cuidados
    ids           os números que ela precisa referenciar (planos, região, rubricas...)

Uso:
    python manage.py gerar_exemplos_orcamento --ati NACAB --saida "c:\\...\\NACAB_exemplos"
"""

from datetime import date
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from django.core.management.base import BaseCommand, CommandError
from django.db import models as djm

from ati_camf.models import (classificacao_atividade, instituicao, plano, regiao, rubrica_padrao,
                             situacao_atividade)

# As 4 tabelas do grupo Orçamento, na ordem de carga (cada uma depende da anterior).
TABELAS = ["meta", "atividade", "orcamento_rubrica", "orcamento_atividade"]

BLOCOS = {"ADAI": 1, "NACAB": 2, "GUAICUY": 4, "IBGP": 5}

VERDE = "1F6F63"
CINZA_CLARO = "EFEDE6"

# Texto por coluna. O que não estiver aqui recebe uma descrição derivada do model.
AJUDA = {
    "id": "O NÚMERO DA LINHA. Comece no primeiro id livre do seu bloco e vá somando 1. "
          "Nunca deixe em branco e nunca repita.",
    "plano_id": "Qual dos seus planos. Ver a aba 'ids'.",
    "codigo_local": "O código da meta como está no SEU plano de trabalho (M1, M2...). "
                    "É único dentro de cada plano.",
    "descricao": "O texto como está no plano de trabalho. Único dentro do plano.",
    "meta_id": "O id da META a que esta atividade pertence — o número que você usou na planilha "
               "de meta. Uma atividade pertence a UMA meta só.",
    "regiao_id": "Opcional. Para a NACAB é sempre 3 (R3). Ver a aba 'ids'.",
    "codigo": "O código da atividade no seu plano (MA01, MG00...).",
    "dt_inicio": "Data no formato AAAA-MM-DD. Ex.: 2026-05-01",
    "dt_fim": "Data no formato AAAA-MM-DD. Ex.: 2027-05-31",
    "descricao_metodologica": "Como a atividade é executada. Pode ficar em branco.",
    "situacao_atividade_id": "Ver a aba 'ids'. Comece com 1 (Planejada).",
    "classificacao_atividade_id": "Ver a aba 'ids'. 1=Fim, 2=Apoio, 3=Gestão.",
    "indica_ausencia_produto": "0 ou 1. Deixe 0.",
    "indica_ausencia_indicador": "0 ou 1. Deixe 0.",
    "indica_gestao": "0 ou 1. Marque 1 se for atividade de gestão.",
    "observacao": "Livre. Pode ficar em branco.",
    "ano": "Ano de 4 dígitos. Ex.: 2026",
    "mes": "Mês de 1 a 12, sem zero à esquerda. Ex.: 5 para maio.",
    "nivel_1": "O primeiro nível da SUA taxonomia de rubrica, como está no seu plano. "
               "Ex.: '2 - DESPESAS ADMINISTRATIVAS'",
    "nivel_2": "O segundo nível. Ex.: '2.10 - Escritórios'",
    "nivel_3": "O terceiro nível — o mais específico. Ex.: '2.10 Locação e condomínio'. "
               "Junto com plano/ano/mês, é o que não pode repetir.",
    "rubrica_padrao_id": "A classificação GROSSA da CAMF que mais se aproxima. Ver a aba 'ids'. "
                         "Não precisa ser exata: serve para somar entre ATIs.",
    "valor": "Valor em reais. Use ponto como separador decimal e não use separador de milhar: "
             "12500.00, não 12.500,00.",
    "valor_nao_alocado_atividades": "Quanto desta rubrica ainda não foi distribuído entre "
                                    "atividades. Se não souber, deixe 0.00.",
    "atividade_id": "O id da ATIVIDADE — o número que você usou na planilha de atividade.",
}

EXEMPLOS = {
    "meta": [
        {"codigo_local": "M1", "descricao": "Assessoria técnica às comissões de atingidos"},
        {"codigo_local": "M2", "descricao": "Formação e capacitação das comunidades"},
    ],
    "atividade": [
        # Os três `indica_*` são booleanos e NÃO aceitam vazio — o importador recusa "None".
        # Por isso vão explícitos como 0 no exemplo.
        {"codigo": "MA01", "dt_inicio": "2026-05-01", "dt_fim": "2027-05-31",
         "descricao": "Mobilização e assessoria às comissões",
         "situacao_atividade_id": 1, "classificacao_atividade_id": 1,
         "indica_ausencia_produto": 0, "indica_ausencia_indicador": 0, "indica_gestao": 0},
        {"codigo": "MA02", "dt_inicio": "2026-05-01", "dt_fim": "2027-05-31",
         "descricao": "Oficinas de formação sobre o Anexo I.1",
         "situacao_atividade_id": 1, "classificacao_atividade_id": 1,
         "indica_ausencia_produto": 0, "indica_ausencia_indicador": 0, "indica_gestao": 0},
    ],
    "orcamento_rubrica": [
        {"ano": 2026, "mes": 5, "nivel_1": "2 - DESPESAS ADMINISTRATIVAS",
         "nivel_2": "2.10 - Escritórios", "nivel_3": "2.10 Locação e condomínio",
         "rubrica_padrao_id": 6, "valor": "12500.00", "valor_nao_alocado_atividades": "0.00"},
        {"ano": 2026, "mes": 6, "nivel_1": "2 - DESPESAS ADMINISTRATIVAS",
         "nivel_2": "2.10 - Escritórios", "nivel_3": "2.10 Locação e condomínio",
         "rubrica_padrao_id": 6, "valor": "12500.00", "valor_nao_alocado_atividades": "0.00"},
    ],
    "orcamento_atividade": [
        {"ano": 2026, "mes": 5, "rubrica_padrao_id": 6, "valor": "8000.00"},
        {"ano": 2026, "mes": 6, "rubrica_padrao_id": 6, "valor": "8000.00"},
    ],
}


class Command(BaseCommand):
    help = "Gera os .xlsx de orçamento para a ATI preencher, com os ids reais dela."

    def add_arguments(self, parser):
        parser.add_argument("--ati", required=True, help="Nome (ou parte) da ATI")
        parser.add_argument("--saida", required=True, help="Pasta de destino")

    def handle(self, *args, **opts):
        from portal.tabelas import TABELAS as REGISTRO

        inst = instituicao.objects.filter(nome__icontains=opts["ati"].strip(), tipo="ATI").first()
        if inst is None:
            raise CommandError(f"ATI '{opts['ati']}' não encontrada.")
        bloco = BLOCOS.get(inst.nome.upper())
        if not bloco:
            raise CommandError(f"Sem bloco de ID conhecido para '{inst.nome}'.")

        planos = list(plano.objects.filter(instituicao=inst).order_by("id"))
        if not planos:
            raise CommandError(f"'{inst.nome}' não tem plano cadastrado.")
        regioes = list(regiao.objects.filter(instituicao_regiao__instituicao=inst).distinct())

        destino = Path(opts["saida"])
        destino.mkdir(parents=True, exist_ok=True)
        primeiro_id = bloco * 1_000_000 + 1

        gerados = []
        for ordem, slug in enumerate(TABELAS, start=1):
            tabela = REGISTRO[slug]
            arq = destino / f"{ordem}_{tabela.tabela_sql}.xlsx"
            self._planilha(arq, tabela, inst, planos, regioes, primeiro_id, bloco)
            gerados.append(arq.name)

        self.stdout.write(self.style.SUCCESS(f"Gerados em {destino}:"))
        for g in gerados:
            self.stdout.write(f"  {g}")
        self.stdout.write(f"\n  ATI: {inst.nome} (instituicao_id={inst.id}) · bloco {bloco} "
                          f"· primeiro id livre: {primeiro_id}")

    # ------------------------------------------------------------------ planilha
    def _planilha(self, arq, tabela, inst, planos, regioes, primeiro_id, bloco):
        colunas = ["id"] + [tabela.model._meta.get_field(c).attname for c in tabela.campos_form]
        if tabela.tem_instituicao_direta:
            colunas.append("instituicao_id")

        wb = openpyxl.Workbook()

        # ---------------- aba 1: dados
        ws = wb.active
        ws.title = "dados"
        cab = Font(bold=True, color="FFFFFF", size=10)
        fundo = PatternFill("solid", fgColor=VERDE)
        for i, c in enumerate(colunas, start=1):
            cel = ws.cell(row=1, column=i, value=c)
            cel.font, cel.fill = cab, fundo
            cel.alignment = Alignment(horizontal="center", vertical="center")
            ws.column_dimensions[get_column_letter(i)].width = max(14, min(len(c) + 6, 34))
        ws.freeze_panes = "A2"

        exemplos = EXEMPLOS.get(tabela.slug, [{}])
        for linha, dados in enumerate(exemplos, start=2):
            base = dict(dados)
            base["id"] = primeiro_id + (linha - 2)
            if "plano_id" in colunas:
                base.setdefault("plano_id", planos[0].id)
            if "instituicao_id" in colunas:
                base.setdefault("instituicao_id", inst.id)
            if "regiao_id" in colunas and regioes:
                base.setdefault("regiao_id", regioes[0].id)
            if "meta_id" in colunas:
                base.setdefault("meta_id", primeiro_id)
            if "atividade_id" in colunas:
                base.setdefault("atividade_id", primeiro_id)
            for i, c in enumerate(colunas, start=1):
                ws.cell(row=linha, column=i, value=base.get(c, ""))

        # NADA de texto solto na aba `dados`: o importador lê TODA linha preenchida como
        # registro, e uma nota vira "id inválido". O aviso vai na aba de instruções.

        # ---------------- aba 2: como preencher
        ws2 = wb.create_sheet("como preencher")
        aviso = ws2.cell(row=1, column=1,
                         value=f"As duas linhas da aba 'dados' são EXEMPLO — apague e escreva os "
                               f"seus dados. Os ids começam em {primeiro_id} e nunca repetem. "
                               f"Não escreva nada fora da tabela: qualquer texto solto na aba "
                               f"'dados' é lido como se fosse uma linha.")
        aviso.font = Font(bold=True, color="B3261E", size=11)
        aviso.alignment = Alignment(wrap_text=True, vertical="top")
        ws2.merge_cells(start_row=1, start_column=1, end_row=2, end_column=3)
        ws2.append([])
        ws2.append([])
        ws2.append(["coluna", "obrigatório?", "o que é / como preencher"])
        for i, larg in enumerate([30, 14, 95], start=1):
            ws2.column_dimensions[get_column_letter(i)].width = larg
        for c in ws2[ws2.max_row]:
            if c.value:
                c.font, c.fill = cab, fundo
        for c in colunas:
            campo = None
            for f in tabela.model._meta.get_fields():
                if getattr(f, "attname", None) == c:
                    campo = f
                    break
            obrig = "SIM" if c == "id" or (campo is not None and not campo.null
                                           and not campo.primary_key) else "não"
            texto = AJUDA.get(c) or (campo.verbose_name if campo is not None else "")
            if campo is not None and isinstance(campo, djm.CharField) and c not in AJUDA:
                texto = f"{texto} (até {campo.max_length} caracteres)"
            linha = ws2.max_row + 1
            ws2.cell(row=linha, column=1, value=c).font = Font(bold=True, size=10)
            ws2.cell(row=linha, column=2, value=obrig)
            cel = ws2.cell(row=linha, column=3, value=str(texto))
            cel.alignment = Alignment(wrap_text=True, vertical="top")

        chave = tabela.model._meta.unique_together
        if chave:
            linha = ws2.max_row + 2
            ws2.cell(row=linha, column=1, value="NÃO PODE REPETIR").font = Font(bold=True,
                                                                               color="B3261E")
            ws2.cell(row=linha, column=3,
                     value="A combinação " + " + ".join(chave[0]) +
                           " tem que ser única. Duas linhas iguais nesses campos = erro.")

        # ---------------- aba 3: ids
        ws3 = wb.create_sheet("ids")
        ws3.column_dimensions["A"].width = 12
        ws3.column_dimensions["B"].width = 62
        def secao(titulo):
            l = ws3.max_row + (2 if ws3.max_row > 1 else 0)
            cel = ws3.cell(row=l, column=1, value=titulo)
            cel.font = Font(bold=True, color="FFFFFF")
            cel.fill = PatternFill("solid", fgColor=VERDE)
            ws3.cell(row=l, column=2).fill = PatternFill("solid", fgColor=VERDE)
        def par(a, b):
            l = ws3.max_row + 1
            ws3.cell(row=l, column=1, value=a)
            ws3.cell(row=l, column=2, value=b)

        secao(f"SEU BLOCO DE ID — {inst.nome}")
        par(bloco, f"todo id que você criar tem que estar entre "
                   f"{bloco}000001 e {bloco}999999")
        secao("plano_id")
        for p in planos:
            par(p.id, f"{p.nome}   (contratado R$ {p.valor_contratado:,.2f})")
        secao("instituicao_id")
        par(inst.id, inst.nome)
        if "regiao_id" in colunas:
            secao("regiao_id")
            for r in regiao.objects.order_by("id"):
                marca = "  ← a sua" if r in regioes else ""
                par(r.id, f"{r.codigo} - {r.nome}{marca}")
        if "situacao_atividade_id" in colunas:
            secao("situacao_atividade_id")
            for s in situacao_atividade.objects.order_by("id"):
                par(s.id, s.nome)
        if "classificacao_atividade_id" in colunas:
            secao("classificacao_atividade_id")
            for c in classificacao_atividade.objects.order_by("id"):
                par(c.id, c.nome)
        if "rubrica_padrao_id" in colunas:
            secao("rubrica_padrao_id")
            for r in rubrica_padrao.objects.order_by("id"):
                par(r.id, f"{r.nome}   [{r.tipo}]")

        wb.save(arq)
