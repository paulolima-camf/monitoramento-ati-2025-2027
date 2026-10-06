# -*- coding: utf-8 -*-
"""Gera os modelos `.xlsx` de ACOMPANHAMENTO (o executado) para uma ATI preencher.

É o par de `gerar_exemplos_orcamento.py` — mesma estrutura de 3 abas (dados / como preencher /
ids), mesma regra de bloco de ID, só que para as 5 tabelas de `ati_acomp` que a ATI de fato
preenche (`conta_bancaria` fica de fora: quem cadastra é a CAMF, ver CLAUDE.md regra de ouro).

Uso:
    python manage.py gerar_exemplos_acompanhamento --ati IBGP \\
        --saida "c:\\Users\\PauloLima\\Documents\\dumps\\IBGP\\planilhas_exemplos\\Acompanhamento"
"""

from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from django.core.management.base import BaseCommand, CommandError
from django.db import models as djm

from ati_camf.blocos import BLOCOS, TAMANHO
from ati_camf.models import (cargo_padrao, cbo, classificacao_rh, instituicao, plano,
                             rubrica_padrao)
from ati_orc.models import atividade, funcionario

# As 5 tabelas de `ati_acomp` que a ATI preenche, na ordem de carga. `conta_bancaria` fora de
# propósito: é a CAMF que cadastra (regra de ouro nº do CLAUDE.md da raiz).
TABELAS = ["fornecedor", "funcionario_cargo", "funcionario_pagamento", "timesheet", "lancamento"]

VERDE = "1F6F63"
CINZA_CLARO = "EFEDE6"

AJUDA = {
    "id": "O NÚMERO DA LINHA. Comece no primeiro id livre do seu bloco e vá somando 1. "
          "Nunca deixe em branco e nunca repita.",
    "cnpj": "14 caracteres para CNPJ (aceita letras desde 2026) ou 11 para CPF. Sem ponto, "
            "barra ou hífen. Vazio para fornecedor estrangeiro.",
    "nome": "Razão social ou nome do fornecedor.",
    "endereco": "Endereço completo. Pode ficar em branco.",
    "cidade": "Cidade do fornecedor.",
    "sigla_estado": "UF com 2 letras. Ver a aba 'ids'.",
    "cep": "8 dígitos, com o zero à esquerda quando houver. Sem hífen. Vazio para fornecedor "
           "estrangeiro.",
    "funcionario_id": "O id do FUNCIONÁRIO — o mesmo cadastrado no pacote de Orçamento/RH.",
    "ano": "Ano de 4 dígitos. Ex.: 2026",
    "mes": "Mês de 1 a 12, sem zero à esquerda. Ex.: 5 para maio.",
    "carga_horaria": "Horas no mês. Número inteiro.",
    "cargo": "O nome do cargo como está no seu RH (texto livre).",
    "indica_chefia": "0 ou 1.",
    "cargo_padrao_id": "O cargo equivalente no catálogo da CAMF. Ver a aba 'ids'.",
    "cbo_id": "O código CBO. São 2.694 — use a aba 'cbo' para procurar.",
    "perc_atuacao_acordo": "Percentual do tempo dedicado ao acordo. Ex.: 100.00",
    "departamento": "Texto livre. Pode ficar em branco.",
    "equipe": "Texto livre. Pode ficar em branco.",
    "classificacao_rh_id": "Ver a aba 'ids'. 1=Fim, 2=Apoio, 3=Gestão...",
    "indica_apropriacao_atividade": "0 ou 1 — se o valor do mês será rateado por atividade.",
    "total_proventos_bruto": "Valor em reais. Ponto como separador decimal, sem separador de "
                             "milhar: 6200.00, não 6.200,00.",
    "atividade_id": "O id da ATIVIDADE — a mesma cadastrada no pacote de Orçamento.",
    "dt_timesheet": "Data no formato AAAA-MM-DD.",
    "horas_realizadas": "Horas trabalhadas naquele dia, nessa atividade. Ex.: 4.00",
    "conta_bancaria_id": "Opcional. A conta é cadastrada pela CAMF — deixe em branco se ainda "
                         "não souber qual é, ou preencha com o id informado por ela.",
    "descricao": "Descrição da despesa.",
    "dt_lancamento": "Data em que foi pago. Formato AAAA-MM-DD.",
    "competencia": "Competência no formato AAAAMM. Ex.: 202605",
    "fornecedor_id": "O id do FORNECEDOR — o número que você usou na planilha de fornecedor.",
    "num_documento": "Número da nota ou documento fiscal.",
    "valor_lancamento": "Valor TOTAL do documento. Ponto como separador decimal.",
    "indica_dispendio": "0 ou 1 — se é dispêndio. Normalmente 1.",
    "rubrica_ati": "O nome da rubrica como VOCÊ a chama (texto livre).",
    "rubrica_padrao_id": "Opcional. A classificação grossa da CAMF. Ver a aba 'ids'.",
    "valor_atividade": "A parte do valor atribuída a esta atividade (pode ser igual ao valor "
                       "total, ou menor se a nota for rateada entre atividades).",
}

EXEMPLOS = {
    "fornecedor": [
        {"cnpj": "12345678000199", "nome": "Papelaria Central Ltda",
         "endereco": "Rua Exemplo, 100", "cidade": "Belo Horizonte", "sigla_estado": "MG",
         "cep": "30000000"},
        {"cnpj": "98765432000111", "nome": "Transportes Alfa Ltda",
         "endereco": "Av. Exemplo, 200", "cidade": "Belo Horizonte", "sigla_estado": "MG",
         "cep": "30100000"},
    ],
    "funcionario_cargo": [
        {"ano": 2026, "mes": 5, "carga_horaria": 200, "cargo": "Analista técnico",
         "indica_chefia": 0, "cargo_padrao_id": 2, "cbo_id": 1,
         "perc_atuacao_acordo": "100.00", "classificacao_rh_id": 1},
        {"ano": 2026, "mes": 6, "carga_horaria": 200, "cargo": "Analista técnico",
         "indica_chefia": 0, "cargo_padrao_id": 2, "cbo_id": 1,
         "perc_atuacao_acordo": "100.00", "classificacao_rh_id": 1},
    ],
    "funcionario_pagamento": [
        {"ano": 2026, "mes": 5, "indica_apropriacao_atividade": 1,
         "total_proventos_bruto": "6200.00"},
        {"ano": 2026, "mes": 6, "indica_apropriacao_atividade": 1,
         "total_proventos_bruto": "6200.00"},
    ],
    "timesheet": [
        {"dt_timesheet": "2026-05-05", "horas_realizadas": "4.00"},
        {"dt_timesheet": "2026-05-06", "horas_realizadas": "8.00"},
    ],
    "lancamento": [
        {"descricao": "Material de escritório", "dt_lancamento": "2026-05-10",
         "competencia": "202605", "num_documento": "NF-00123", "valor_lancamento": "800.00",
         "indica_dispendio": 1, "rubrica_ati": "1.2 - Material de Consumo e Expediente",
         "valor_atividade": "800.00"},
        {"descricao": "Passagem rodoviária", "dt_lancamento": "2026-06-12",
         "competencia": "202606", "num_documento": "NF-00456", "valor_lancamento": "350.00",
         "indica_dispendio": 1, "rubrica_ati": "1.3 - Transporte",
         "valor_atividade": "350.00"},
    ],
}


class Command(BaseCommand):
    help = "Gera os .xlsx de acompanhamento (executado) para a ATI preencher, com os ids reais dela."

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

        destino = Path(opts["saida"])
        destino.mkdir(parents=True, exist_ok=True)
        primeiro_id = bloco * TAMANHO + 1

        gerados = []
        for ordem, slug in enumerate(TABELAS, start=1):
            tabela = REGISTRO[slug]
            arq = destino / f"{ordem}_{tabela.tabela_sql}.xlsx"
            self._planilha(arq, tabela, inst, primeiro_id)
            gerados.append(arq.name)

        self.stdout.write(self.style.SUCCESS(f"Gerados em {destino}:"))
        for g in gerados:
            self.stdout.write(f"  {g}")
        self.stdout.write(f"\n  ATI: {inst.nome} (instituicao_id={inst.id}) · bloco {bloco} "
                          f"· primeiro id livre: {primeiro_id}")

    # ------------------------------------------------------------------ planilha
    def _planilha(self, arq, tabela, inst, primeiro_id):
        colunas = ["id"] + [tabela.model._meta.get_field(c).attname for c in tabela.campos_form]
        if tabela.tem_instituicao_direta:
            colunas.append("instituicao_id")
        campos_por_attname = {getattr(f, "attname", None): f
                              for f in tabela.model._meta.get_fields()}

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
            if "instituicao_id" in colunas:
                base.setdefault("instituicao_id", inst.id)
            if "funcionario_id" in colunas:
                base.setdefault("funcionario_id", primeiro_id)
            if "atividade_id" in colunas:
                base.setdefault("atividade_id", primeiro_id)
            if "fornecedor_id" in colunas:
                base.setdefault("fornecedor_id", primeiro_id)
            for c in colunas:
                if c in base:
                    continue
                campo = campos_por_attname.get(c)
                if campo is None or campo.null or campo.primary_key or campo.is_relation:
                    continue
                if isinstance(campo, djm.DecimalField):
                    base[c] = "0.00"
                elif isinstance(campo, djm.BooleanField):
                    base[c] = 1 if campo.default else 0
                elif isinstance(campo, djm.IntegerField):
                    base[c] = 0

            for i, c in enumerate(colunas, start=1):
                ws.cell(row=linha, column=i, value=base.get(c, ""))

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
            campo = campos_por_attname.get(c)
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
        bloco_num = BLOCOS.get(inst.nome.upper())
        par(bloco_num, f"todo id que você criar tem que estar entre "
                       f"{bloco_num}000001 e {bloco_num}999999")
        secao("instituicao_id")
        par(inst.id, inst.nome)
        if "sigla_estado" in colunas:
            secao("sigla_estado")
            par("—", "Use a sigla de 2 letras do estado (MG, SP, RJ...).")
        if "cargo_padrao_id" in colunas:
            secao("cargo_padrao_id")
            for x in cargo_padrao.objects.order_by("id"):
                par(x.id, x.nome)
        if "classificacao_rh_id" in colunas:
            secao("classificacao_rh_id")
            for x in classificacao_rh.objects.order_by("id"):
                par(x.id, x.nome)
        if "rubrica_padrao_id" in colunas:
            secao("rubrica_padrao_id")
            for r in rubrica_padrao.objects.order_by("id"):
                par(r.id, f"{r.nome}   [{r.tipo}]")
        if "atividade_id" in colunas:
            secao("atividade_id (exemplo — use as SUAS atividades)")
            for a in atividade.objects.filter(plano__instituicao=inst).order_by("id")[:10]:
                par(a.id, f"{a.codigo or ''} {a.descricao}"[:80])
        if "funcionario_id" in colunas:
            secao("funcionario_id (exemplo — use os SEUS funcionários)")
            for f in funcionario.objects.filter(instituicao=inst).order_by("id")[:10]:
                par(f.id, f.identificador)

        if "cbo_id" in colunas:
            ws4 = wb.create_sheet("cbo")
            ws4.append(["cbo_id", "ocupação"])
            for c in ws4[1]:
                c.font, c.fill = cab, fundo
            ws4.column_dimensions["A"].width = 12
            ws4.column_dimensions["B"].width = 90
            for x in cbo.objects.order_by("id"):
                ws4.append([x.id, x.nome])
            ws4.freeze_panes = "A2"

        wb.save(arq)
