# -*- coding: utf-8 -*-
"""Gera os modelos `.xlsx` de orçamento para uma ATI preencher, com os ids reais dela.

POR QUE NÃO O EXEMPLO DO PORTAL
-------------------------------
O portal baixa um exemplo por tabela — e desde 24/08/2026 ele também traz a coluna `id` no bloco
da ATI (antes não trazia, e o dado entrava por auto-increment fora do bloco). Os dois caminhos
concordam; o que este comando faz a mais é o **pacote para trabalhar fora do sistema**: as 8
tabelas de uma vez, com duas linhas de exemplo, a aba de instruções coluna a coluna e a aba de
ids para consultar. É o que vai para o Drive quando a ATI ainda não usa o portal.

O importador aceita `id` vindo do arquivo e recusa duplicata (ver `portal/importador.py`).

O QUE SAI
---------
Um `.xlsx` por tabela, cada um com três abas:

    dados        cabeçalho + duas linhas de exemplo — é onde a ATI escreve
    como preencher  coluna por coluna: o que é, obrigatório, formato, cuidados
    ids           os números que ela precisa referenciar (planos, região, rubricas...)

Uso — a saída vai DENTRO da pasta da ATI, junto com o dump e a documentação. Uma pasta por
ATI, com tudo dentro, é a regra desde 25/08/2026 (ver README, "Onde ficam os entregáveis"):

    python manage.py gerar_exemplos_orcamento --ati IBGP \\
        --saida "c:\\Users\\PauloLima\\Documents\\dumps\\IBGP\\IBGP_exemplos"
"""

from datetime import date
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from django.core.management.base import BaseCommand, CommandError
from django.db import models as djm

from ati_camf.blocos import BLOCOS, TAMANHO
from ati_camf.management.commands import _como_preencher as como_preencher
from ati_camf.models import (cargo_padrao, cbo, classificacao_atividade, classificacao_rh,
                             instituicao, plano, regiao, rubrica_padrao, situacao_atividade,
                             tipo_demissao)

# TODAS as tabelas de `ati_orc` que a ATI preenche, na ordem de carga — cada uma depende das
# anteriores. As 4 primeiras são o orçamento do plano; as 4 últimas são o RH planejado (moram em
# `ati_orc` também, embora o portal as agrupe em "RH").
TABELAS = [
    "meta", "atividade", "orcamento_rubrica", "orcamento_atividade",
    "funcionario", "funcionario_custo", "rateio_planejado", "planejamento_atividade",
]

VERDE = "1F6F63"
CINZA_CLARO = "EFEDE6"


def ajuda_regiao(regioes, planos=None):
    """`regiao_id` é a única ajuda que muda de ATI para ATI — as demais valem para todas.

    Ficava cravada com o valor da NACAB, então Guaicuy, IBGP e ADAI recebiam a instrução de usar
    a região dela. Erro silencioso: a planilha subiria, com a região errada em toda atividade.

    ⚠️ E desde 15/09/2026 a instrução para ATI de mais de uma região MUDOU. Antes dizia "escolha a
    da atividade", o que era verdade quando um plano cobria R4 e R5. Com um plano POR REGIÃO, a
    região tem de ser **a do plano** — `atividade.clean()` recusa a contradição. Seguir a
    instrução antiga produziria script recusado, e é por isso que ela é montada a partir dos
    planos, não escrita à mão.
    """
    if not regioes:
        return "Opcional. Ver a aba 'ids'."
    if len(regioes) == 1:
        r = regioes[0]
        return f"Opcional. Para a sua ATI é sempre {r.id} ({r.codigo}). Ver a aba 'ids'."

    com_regiao = [p for p in (planos or []) if getattr(p, "regiao_id", None)]
    if com_regiao:
        pares = " · ".join(f"plano {p.id} → {p.regiao.id} ({p.regiao.codigo})"
                           for p in com_regiao)
        return ("Opcional, MAS se preencher tem de ser a região DO PLANO da linha — o sistema "
                f"recusa a contradição. {pares}. Ver a aba 'ids'.")
    opcoes = ", ".join(f"{r.id} ({r.codigo})" for r in regioes)
    return (f"Opcional. A sua ATI atende mais de uma região — escolha a da atividade: "
            f"{opcoes}. Ver a aba 'ids'.")


# Texto por coluna. O que não estiver aqui recebe uma descrição derivada do model.
# `regiao_id` não entra: depende da ATI, ver `ajuda_regiao`.
AJUDA = {
    "id": "O NÚMERO DA LINHA. Comece no primeiro id livre do seu bloco e vá somando 1. "
          "Nunca deixe em branco e nunca repita.",
    "plano_id": "Qual dos seus planos. Ver a aba 'ids'.",
    "codigo_local": "O código da meta como está no SEU plano de trabalho (M1, M2...). "
                    "É único dentro de cada plano.",
    "descricao": "O texto como está no plano de trabalho. Único dentro do plano.",
    "meta_id": "O id da META a que esta atividade pertence — o número que você usou na planilha "
               "de meta. Uma atividade pertence a UMA meta só.",
    "codigo": "O código da atividade no seu plano (MA01, MG00...).",
    "dt_inicio": "Data no formato AAAA-MM-DD. Ex.: 2026-05-01",
    "dt_fim": "Data no formato AAAA-MM-DD. Ex.: 2027-05-31",
    "descricao_metodologica": "Como a atividade é executada. Pode ficar em branco.",
    "situacao_atividade_id": "Ver a aba 'ids'. Comece com 1 (Planejada).",
    "classificacao_atividade_id": "Ver a aba 'ids'. 1=Fim, 2=Apoio, 3=Gestão.",
    "indica_ausencia_produto": "0 ou 1. Deixe 0.",
    "indica_ausencia_indicador": "0 ou 1. Deixe 0.",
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
    # --- RH planejado
    "identificador": "O código interno que VOCÊ usa para a pessoa. Não mandamos nome — este "
                     "código é a identificação. Único dentro da sua instituição.",
    "dt_contratacao": "Data no formato AAAA-MM-DD.",
    "dt_demissao": "Só se a pessoa saiu. Em branco se está ativa.",
    "tipo_demissao_id": "Só se houve demissão. Ver a aba 'ids'.",
    "saldo_anterior_13": "Saldo de 13º trazido do ciclo anterior. Se não houver, 0.00.",
    "saldo_anterior_ferias": "Saldo de férias trazido do ciclo anterior. Se não houver, 0.00.",
    "saldo_anterior_rescisao": "Saldo de rescisão trazido do ciclo anterior. Se não houver, 0.00.",
    "saldo_anterior_total": "Soma dos três saldos anteriores. Se não houver, 0.00.",
    "funcionario_id": "O id do FUNCIONÁRIO — o número que você usou na planilha de funcionário.",
    "percentual": "Quanto do tempo da pessoa é deste plano. Ex.: 38.00 para 38%. "
                  "Os percentuais podem NÃO somar 100%: pode haver parte em plano fora do escopo.",
    "carga_horaria": "Horas no mês. Número inteiro.",
    "cargo": "O nome do cargo como está no seu RH (texto livre).",
    "indica_chefia": "0 ou 1.",
    "cargo_padrao_id": "O cargo equivalente no catálogo da CAMF. Ver a aba 'ids'.",
    "cbo_id": "O código CBO. São 2.694 — use a aba 'cbo' para procurar.",
    "perc_atuacao_acordo": "Percentual do tempo dedicado ao acordo. Ex.: 100.00",
    "departamento": "Texto livre. Pode ficar em branco.",
    "equipe": "Texto livre. Pode ficar em branco.",
    "classificacao_rh_id": "Ver a aba 'ids'. 1=Fim, 2=Apoio, 3=Gestão...",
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
         "indica_ausencia_produto": 0, "indica_ausencia_indicador": 0},
        {"codigo": "MA02", "dt_inicio": "2026-05-01", "dt_fim": "2027-05-31",
         "descricao": "Oficinas de formação sobre o Anexo I.1",
         "situacao_atividade_id": 1, "classificacao_atividade_id": 1,
         "indica_ausencia_produto": 0, "indica_ausencia_indicador": 0},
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
    "funcionario": [
        {"identificador": "F001", "dt_contratacao": "2026-05-01"},
        {"identificador": "F002", "dt_contratacao": "2026-05-01"},
    ],
    "funcionario_custo": [
        {"ano": 2026, "mes": 5, "carga_horaria": 220, "cargo": "Analista técnico",
         "indica_chefia": 0, "cargo_padrao_id": 2, "cbo_id": 1,
         "perc_atuacao_acordo": "100.00", "classificacao_rh_id": 1},
        {"ano": 2026, "mes": 6, "carga_horaria": 220, "cargo": "Analista técnico",
         "indica_chefia": 0, "cargo_padrao_id": 2, "cbo_id": 1,
         "perc_atuacao_acordo": "100.00", "classificacao_rh_id": 1},
    ],
    "rateio_planejado": [
        {"percentual": "70.00"},
        {"percentual": "30.00"},
    ],
    "planejamento_atividade": [
        {"ano": 2026, "mes": 5, "carga_horaria": 40},
        {"ano": 2026, "mes": 6, "carga_horaria": 40},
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
        primeiro_id = bloco * TAMANHO + 1

        gerados = []
        for ordem, slug in enumerate(TABELAS, start=1):
            tabela = REGISTRO[slug]
            arq = destino / f"{ordem}_{tabela.tabela_sql}.xlsx"
            self._planilha(arq, tabela, inst, planos, regioes, primeiro_id, bloco)
            gerados.append(arq.name)

        # O documento sai junto, gerado dos mesmos números — ver `_como_preencher.py` para o
        # porquê de ele não ser escrito à mão.
        guia = destino / "COMO_PREENCHER.md"
        guia.write_text(como_preencher.montar(inst, bloco), encoding="utf-8")
        gerados.append(guia.name)

        self.stdout.write(self.style.SUCCESS(f"Gerados em {destino}:"))
        for g in gerados:
            self.stdout.write(f"  {g}")
        self.stdout.write(f"\n  ATI: {inst.nome} (instituicao_id={inst.id}) · bloco {bloco} "
                          f"· primeiro id livre: {primeiro_id}")

    # ------------------------------------------------------------------ dado real (meta/atividade)
    def _linhas_reais(self, tabela, inst, colunas):
        """Para `meta` e `atividade`: quando a ATI já tem plano aprovado e carregado, a planilha
        sai com as linhas REAIS já cadastradas (id incluído), não com 2 linhas fictícias — pedido
        do Paulo em 07/10/2026, porque a CAMF já monta essas duas tabelas a partir do plano de
        trabalho antes de mandar (ver `demandas.md`, seção "3b"). `None` quando não há dado real
        ainda — aí cai no exemplo fictício de sempre.

        Os valores vêm diretamente do objeto (não reconstruídos), então plano/meta/região/situação
        já são os reais — nada de inferir placeholder."""
        if tabela.slug == "meta":
            qs = tabela.model.objects.filter(plano__instituicao=inst).order_by("plano_id", "codigo_local")
        elif tabela.slug == "atividade":
            qs = tabela.model.objects.filter(plano__instituicao=inst).order_by("plano_id", "codigo")
        else:
            return None
        if not qs.exists():
            return None

        linhas = []
        for obj in qs:
            linha = {}
            for c in colunas:
                valor = getattr(obj, c)
                if valor is None:
                    continue
                if isinstance(valor, bool):
                    valor = int(valor)
                elif hasattr(valor, "isoformat"):
                    valor = valor.isoformat()
                linha[c] = valor
            linhas.append(linha)
        return linhas

    # ------------------------------------------------------------------ planilha
    def _planilha(self, arq, tabela, inst, planos, regioes, primeiro_id, bloco):
        colunas = ["id"] + [tabela.model._meta.get_field(c).attname for c in tabela.campos_form]
        if tabela.tem_instituicao_direta:
            colunas.append("instituicao_id")
        campos_por_attname = {getattr(f, "attname", None): f
                              for f in tabela.model._meta.get_fields()}

        linhas_reais = self._linhas_reais(tabela, inst, colunas)
        usa_dado_real = linhas_reais is not None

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

        exemplos = linhas_reais if usa_dado_real else EXEMPLOS.get(tabela.slug, [{}])
        for linha, dados in enumerate(exemplos, start=2):
            base = dict(dados)
            if usa_dado_real:
                # O dicionário já veio do objeto real — id, plano_id, meta_id, região etc. já são
                # os verdadeiros. Nada de placeholder a inferir; só falta o preenchimento de
                # campo obrigatório que porventura esteja vazio, feito pelo laço logo abaixo.
                pass
            else:
                base["id"] = primeiro_id + (linha - 2)
                if "plano_id" in colunas:
                    # `rateio_planejado` é único por (funcionario, plano): as duas linhas de
                    # exemplo precisam de planos diferentes, senão o próprio exemplo colide.
                    if tabela.slug == "rateio_planejado" and len(planos) > 1:
                        base.setdefault("plano_id", planos[linha - 2].id)
                    else:
                        base.setdefault("plano_id", planos[0].id)
                if "instituicao_id" in colunas:
                    base.setdefault("instituicao_id", inst.id)
                if "regiao_id" in colunas and regioes:
                    # A região vem do PLANO usado NESTA linha, não de `regioes[0]`. Com um plano
                    # por região (Guaicuy desde 15/09/2026), pegar a primeira região da ATI
                    # produziria uma linha de exemplo que o próprio sistema recusa —
                    # `atividade.clean()` exige que a região bata com a do plano.
                    plano_da_linha = next((p for p in planos if p.id == base.get("plano_id")), None)
                    if plano_da_linha is not None and plano_da_linha.regiao_id:
                        base.setdefault("regiao_id", plano_da_linha.regiao_id)
                    else:
                        base.setdefault("regiao_id", regioes[0].id)
                if "meta_id" in colunas:
                    base.setdefault("meta_id", primeiro_id)
                if "atividade_id" in colunas:
                    base.setdefault("atividade_id", primeiro_id)
                if "funcionario_id" in colunas:
                    base.setdefault("funcionario_id", primeiro_id)
            # `funcionario_custo` tem ~30 campos de folha obrigatórios que não aceitam vazio.
            # Preencher cada um à mão no exemplo seria ruído; o que a ATI precisa ver é que eles
            # NÃO podem ficar em branco. Numérico obrigatório sem valor no exemplo entra como 0.
            for c in colunas:
                if c in base:
                    continue
                campo = campos_por_attname.get(c)
                if campo is None or campo.null or campo.primary_key or campo.is_relation:
                    continue
                if isinstance(campo, djm.DecimalField):
                    base[c] = "0.00"
                elif isinstance(campo, djm.BooleanField):
                    base[c] = 0
                elif isinstance(campo, djm.IntegerField):
                    base[c] = 0

            for i, c in enumerate(colunas, start=1):
                ws.cell(row=linha, column=i, value=base.get(c, ""))

        # NADA de texto solto na aba `dados`: o importador lê TODA linha preenchida como
        # registro, e uma nota vira "id inválido". O aviso vai na aba de instruções.

        # ---------------- aba 2: como preencher
        ws2 = wb.create_sheet("como preencher")
        if usa_dado_real:
            texto_aviso = (
                f"As {len(exemplos)} linhas da aba 'dados' são o que JÁ ESTÁ CADASTRADO no "
                f"sistema para a sua instituição — a CAMF montou a partir do seu plano de "
                f"trabalho aprovado. Confira se bate com o que você tem; não é para apagar. "
                f"Use esses mesmos ids ({tabela.slug}_id) nas demais planilhas deste pacote. "
                f"Não escreva nada fora da tabela: qualquer texto solto na aba 'dados' é lido "
                f"como se fosse uma linha.")
        else:
            texto_aviso = (
                f"As duas linhas da aba 'dados' são EXEMPLO — apague e escreva os "
                f"seus dados. Os ids começam em {primeiro_id} e nunca repetem. "
                f"Não escreva nada fora da tabela: qualquer texto solto na aba "
                f"'dados' é lido como se fosse uma linha.")
        aviso = ws2.cell(row=1, column=1, value=texto_aviso)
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
            texto = (ajuda_regiao(regioes, planos) if c == "regiao_id"
                     else AJUDA.get(c) or (campo.verbose_name if campo is not None else ""))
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
            # A região do plano aparece aqui de propósito: com um plano por região, é este par
            # que a pessoa precisa ter à vista ao preencher `regiao_id`.
            reg = f"   ·   região {p.regiao.id} ({p.regiao.codigo})" if p.regiao_id else ""
            val = (f"contratado R$ {p.valor_contratado:,.2f}" if p.valor_contratado
                   else "valor contratado a preencher")
            par(p.id, f"{p.nome}   ({val}){reg}")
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
        if "cargo_padrao_id" in colunas:
            secao("cargo_padrao_id")
            for x in cargo_padrao.objects.order_by("id"):
                par(x.id, x.nome)
        if "classificacao_rh_id" in colunas:
            secao("classificacao_rh_id")
            for x in classificacao_rh.objects.order_by("id"):
                par(x.id, x.nome)
        if "tipo_demissao_id" in colunas:
            secao("tipo_demissao_id")
            for x in tipo_demissao.objects.order_by("id"):
                par(x.id, x.nome)

        # O CBO tem 2.694 entradas: aba própria, senão a de ids fica impossível de navegar.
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
