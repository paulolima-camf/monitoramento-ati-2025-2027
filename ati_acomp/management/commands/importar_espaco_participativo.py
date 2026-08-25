# -*- coding: utf-8 -*-
"""
Importa espaços participativos da planilha consolidada do finalístico (João) para o schema novo.

É o comando que a CAMF vai rodar quando a ATI mandar o arquivo no formato combinado na reunião de
13/08. Normaliza os três campos que chegam como string agregada (decisões P7, P11, P13):

    comunidade        "Shopping da Minhoca: 19;Lagoinha e Adjacências: 4"
                      -> espaco_participativo_comunidade (uma linha por comunidade + nº pessoas)
    equipe_executora  "Facilitador: 2;Relatoria: 1;Acompanhamento técnico: 1"
                      -> espaco_participativo_profissional (função + quantidade)
    id_participantes  "15378;15359;14184"
                      -> participante + espaco_participativo_participante

⚠️ POR QUE ELE AINDA NÃO RODOU CONTRA A PLANILHA ATUAL (2026-08-14)

`atividade` é obrigatória no espaço participativo (decisão P12). A planilha que temos hoje traz
`atividade_plano` preenchido em 71 das 390 linhas (18%), como TEXTO LIVRE — e os 9 valores
distintos que aparecem lá são do plano do ciclo ANTERIOR (PT07/2025: "Formação sobre o Anexo 1.1",
"Organização das comissões"...). Nenhum casa com as 21 atividades reais da NACAB no ciclo
2025-2027 (MA04..MG00, MR01..MF00). Vincular seria inventar o dado que a Bárbara pediu justamente
pra parar de inventar ("acrescenta a coluna de ID da atividade e da meta vinculada").

Então: o comando está pronto e testado na normalização, mas **espera a planilha no formato novo**,
com `codigo_atividade` preenchido com o código real da atividade (MA04, MR01, ...). É exatamente
o que o PDF pede pra ATI passar a mandar.

Use `--dry-run` pra ver o que entraria sem gravar nada. Sem `--dry-run` e sem a coluna de código
preenchida, o comando recusa a importação em vez de chutar o vínculo.

Uso:
    python manage.py importar_espaco_participativo --arquivo <caminho.xlsx> --instituicao NACAB --dry-run
"""

import collections
import re
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from ati_camf.management.commands.seed_espaco_participativo_catalogo import (
    NORMALIZA_CATEGORIA,
)
from ati_camf.models import categoria_espaco_participativo, instituicao, regiao
from ati_orc.models import atividade
from ati_acomp.models import (
    espaco_participativo, espaco_participativo_atividade,
    espaco_participativo_comunidade, espaco_participativo_participante,
    espaco_participativo_profissional, participante,
)
from camf.models import comunidade

MODALIDADES = {"presencial": "presencial", "virtual": "virtual", "híbrida": "hibrida", "hibrida": "hibrida"}
COMUNIDADE_IGNORAR = {"N/A", "NA", "-", ""}


def _norm(v):
    return re.sub(r"\s+", " ", str(v)).strip() if v is not None else ""


def _ascii(t):
    """Console do Windows é cp1252 — só afeta a impressão, não o que vai pro banco."""
    return str(t).encode("ascii", "replace").decode("ascii")


def _categoria(v):
    """Mesma padronização que o seed do catálogo aplicou (P14) — importar precisa casar com o que
    foi gravado lá, senão toda linha com nome bruto ("Atividades Internas (Equipe Nacab)") cairia
    fora do catálogo."""
    bruto = _norm(v)
    return NORMALIZA_CATEGORIA.get(bruto, bruto)


def _pares(bruto):
    """`"Nome: 19;Outro: 4"` -> [("Nome", 19), ("Outro", 4)]. Sem número, quantidade = None."""
    out = []
    for parte in str(bruto or "").split(";"):
        parte = _norm(parte)
        if not parte or parte in COMUNIDADE_IGNORAR:
            continue
        m = re.match(r"^(.*?):\s*(\d+)\s*$", parte)
        if m:
            out.append((_norm(m.group(1)), int(m.group(2))))
        else:
            out.append((parte, None))
    return out


class Command(BaseCommand):
    help = "Importa espaços participativos da planilha do finalístico para o schema novo."

    def add_arguments(self, parser):
        parser.add_argument("--arquivo", required=True, help="Caminho do .xlsx")
        parser.add_argument("--instituicao", required=True, help="Nome (ou parte) da instituição da ATI")
        parser.add_argument("--dry-run", action="store_true", help="Só relata, não grava")

    def handle(self, *args, **opts):
        caminho = Path(opts["arquivo"])
        if not caminho.exists():
            raise CommandError(f"Arquivo não encontrado: {caminho}")

        import openpyxl

        inst = instituicao.objects.filter(nome__icontains=opts["instituicao"]).first()
        if inst is None:
            raise CommandError(f"Instituição não encontrada: {opts['instituicao']}")

        rows = list(openpyxl.load_workbook(caminho, data_only=True).worksheets[0].iter_rows(values_only=True))
        idx = {h: i for i, h in enumerate(rows[0])}
        linhas = rows[1:]

        # ---------------------------------------------------------- o gate do vínculo (P12)
        #
        # O `codigo` da atividade (MA01, MG00...) é o número da ATI, não do banco — e o banco
        # NÃO exige que ele seja único: `atividade` só tem unique_together em (plano, descricao).
        # Este índice é montado sobre TODOS os planos da instituição, então dois planos que reusem
        # o mesmo código fariam o segundo sobrescrever o primeiro em silêncio, e os espaços
        # participativos iriam parar na atividade errada — sem erro nenhum na carga.
        #
        # Repetir código entre planos é NORMAL e esperado: na NACAB, `MF00` (suporte às
        # finalísticas) e `MG00` (gestão) existem nos dois planos, cada um debaixo da meta de
        # "Apoio e Gestão" do seu — meta 19 no Anexo I.1, PI-7 na Participação Informada.
        #
        # Por isso a checagem é sobre os códigos que o ARQUIVO usa, não sobre todos: um código
        # ambíguo só é problema se alguma linha o referenciar. Aí sim é erro duro — o vínculo não
        # pode ser chutado (P12), e um vínculo errado é pior que um ausente, porque ninguém vê.
        por_codigo = {}
        for a in atividade.objects.filter(plano__instituicao=inst).select_related("plano"):
            if a.codigo:
                por_codigo.setdefault(a.codigo, []).append(a)

        col_codigo = "codigo_atividade" if "codigo_atividade" in idx else None
        usados = {_norm(r[idx[col_codigo]]) for r in linhas} if col_codigo else set()
        ambiguos = {cod: itens for cod, itens in por_codigo.items()
                    if len(itens) > 1 and cod in usados}
        if ambiguos:
            detalhe = "; ".join(
                f"{cod} existe nos planos {', '.join(str(a.plano_id) for a in itens)}"
                for cod, itens in sorted(ambiguos.items())[:5])
            raise CommandError(
                f"{len(ambiguos)} codigo(s) usado(s) na planilha existe(m) em mais de um plano de "
                f"{_ascii(inst.nome)}: {detalhe}. Nao da para saber a qual atividade cada espaco "
                f"pertence. Peca uma coluna 'plano' na planilha, ou codigos distintos por plano.")
        atividades = {cod: itens[0] for cod, itens in por_codigo.items() if len(itens) == 1}
        com_codigo = sum(
            1 for r in linhas
            if col_codigo and _norm(r[idx[col_codigo]]) in atividades
        )

        self.stdout.write(f"Linhas na planilha: {len(linhas)}")
        self.stdout.write(f"Atividades de {_ascii(inst.nome)} no banco: {len(atividades)}")
        self.stdout.write(f"Linhas com codigo_atividade valido: {com_codigo}")

        if com_codigo < len(linhas):
            faltam = len(linhas) - com_codigo
            msg = (
                f"{faltam} de {len(linhas)} linhas NAO tem 'codigo_atividade' que case com uma "
                f"atividade de {_ascii(inst.nome)}. A atividade e obrigatoria no espaco "
                f"participativo (decisao P12) e nao pode ser chutada."
            )
            if not opts["dry_run"]:
                raise CommandError(
                    msg + " Peca a planilha no formato novo, com o codigo real da atividade "
                    "(MA04, MR01, ...). Rode com --dry-run pra inspecionar sem gravar."
                )
            self.stdout.write(self.style.WARNING("AVISO: " + msg))

        self._relatorio(linhas, idx)

        if opts["dry_run"]:
            self.stdout.write(self.style.WARNING("\n--dry-run: nada foi gravado."))
            return

        self._importar(linhas, idx, inst, atividades, col_codigo)

    # ------------------------------------------------------------------ relatório
    def _relatorio(self, linhas, idx):
        cats, coms, funcs, parts = collections.Counter(), set(), collections.Counter(), set()
        for r in linhas:
            if "categoria_atividade" in idx:
                cats[_categoria(r[idx["categoria_atividade"]])] += 1
            if "comunidade" in idx:
                coms.update(n for n, _ in _pares(r[idx["comunidade"]]))
            if "equipe_executora" in idx:
                funcs.update(n for n, _ in _pares(r[idx["equipe_executora"]]))
            if "id_participantes" in idx:
                parts.update(_norm(x) for x in str(r[idx["id_participantes"]] or "").split(";") if _norm(x))

        self.stdout.write(
            f"\nNormalizacao: {len(cats)} categorias, {len(coms)} comunidades, "
            f"{len(funcs)} funcoes de equipe, {len(parts)} participantes distintos"
        )

        faltando_cat = [c for c in cats if c and not categoria_espaco_participativo.objects.filter(nome=c).exists()]
        faltando_com = [c for c in coms if not comunidade.objects.filter(nome=c).exists()]
        for rotulo, faltando in (("categoria", faltando_cat), ("comunidade", faltando_com)):
            if faltando:
                self.stdout.write(self.style.WARNING(
                    f"  {len(faltando)} {rotulo}(s) fora do catalogo — rode "
                    f"seed_espaco_participativo_catalogo antes: {_ascii(faltando[:5])}"
                ))

    # ------------------------------------------------------------------ importação
    @transaction.atomic
    def _importar(self, linhas, idx, inst, atividades, col_codigo):
        reg_padrao = regiao.objects.filter(codigo="R3").first()
        criados = 0

        for r in linhas:
            cod = _norm(r[idx[col_codigo]]) if col_codigo else ""
            atv = atividades.get(cod)
            if atv is None:
                continue

            cat = categoria_espaco_participativo.objects.filter(
                nome=_categoria(r[idx["categoria_atividade"]])
            ).first()
            if cat is None:
                continue

            esp = espaco_participativo.objects.create(
                atividade=atv,
                categoria_espaco_participativo=cat,
                modalidade=MODALIDADES.get(_norm(r[idx["modalidade_atividade"]]).lower(), "presencial"),
                regiao=atv.regiao or reg_padrao,
                dt_inicio=r[idx["inicio"]],
                dt_fim=r[idx["fim"]],
                municipio=_norm(r[idx["municipio"]])[:200] or None,
                num_participantes=int(r[idx["n_participantes"]] or 0),
                num_profissionais_ati=int(r[idx["total_profissionais"]] or 0),
                pauta=_norm(r[idx["pautas"]]),
                encaminhamentos=_norm(r[idx["encaminhamentos"]]) or None,
                demandas=_norm(r[idx["demandas"]]) or None,
                origem_demanda=_norm(r[idx["origem_demanda"]]) or None,
            )
            criados += 1

            for nome, qtd in _pares(r[idx["comunidade"]]):
                com = comunidade.objects.filter(nome=nome).first()
                if com:
                    espaco_participativo_comunidade.objects.get_or_create(
                        espaco_participativo=esp, comunidade=com,
                        defaults={"num_pessoas": qtd or 0},
                    )

            for funcao, qtd in _pares(r[idx["equipe_executora"]]):
                espaco_participativo_profissional.objects.get_or_create(
                    espaco_participativo=esp, funcao=funcao[:100],
                    defaults={"quantidade": qtd or 0},
                )

            for id_ext in {_norm(x) for x in str(r[idx["id_participantes"]] or "").split(";") if _norm(x)}:
                p, _ = participante.objects.get_or_create(instituicao=inst, id_externo=id_ext[:50])
                espaco_participativo_participante.objects.get_or_create(
                    espaco_participativo=esp, participante=p,
                )

        self.stdout.write(self.style.SUCCESS(f"\n{criados} espacos participativos importados."))
