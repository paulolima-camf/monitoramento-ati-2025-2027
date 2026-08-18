# -*- coding: utf-8 -*-
"""Recria as 3 ATIs que faltavam no banco local (Guaicuy, IBGP, ADAI) e cadastra os 6 planos
de trabalho do ciclo 2025-2027 — dois por ATI.

CONTEXTO
--------
O `seed_igual_ao_dump`, rodado em 17/08/2026, deixou o banco local espelhando SÓ a NACAB: apagou
Guaicuy, IBGP e ADAI da tabela `instituicao`. Elas precisam voltar com os **IDs originais**, que
são os mesmos de produção — o dump de cada ATI depende deles.

    ATENÇÃO: NÃO rode `seed_igual_ao_dump` depois deste comando. Ele apagaria tudo de novo — foi
    feito para o momento em que só a NACAB existia. Com 4 ATIs no banco, quem isola cada uma é o
    `gerar_dump_ati --ati` na hora de gerar o arquivo.

DE ONDE VEM CADA DADO (nada aqui foi inventado)
-----------------------------------------------
IDs e nome das instituições
    Guaicuy id=2 — literal do backup de produção
    `monitoramento-ati/backup_monitoramento_ati_2026-08-07.sql.gz`:
        INSERT INTO ati_camf_instituicao VALUES
            (1,'Aedas',0.0450,...),(2,'Guaicuy',0.0580,...),(3,'NACAB',0.0580,...)
    O nome em produção é "Guaicuy", sem o "Instituto" — é o que usamos, para id e nome baterem
    com o espelho que a própria ATI consulta.
    IBGP id=4 e ADAI id=5 — ainda NÃO existem em produção (lá só existem Aedas, Guaicuy e NACAB).
    Os ids 4 e 5 e os nomes "IBGP" e "ADAI" vêm do `seed_demo.py` deste projeto, que é onde eles
    foram criados originalmente no banco local — e é o que os dumps de 14 e 17/08 já refletiam.
    Aedas (id=1) NÃO é recriada: fora do ciclo 2025-2027.

perc_inss_terceiros = 0.0580
    Mesmo valor de Guaicuy e NACAB em produção. A Aedas é a única com 0.0450, e está fora.

Vínculo instituição - região e a vigência
    Guaicuy -> R4 e R5 · IBGP -> R1 · ADAI -> R2 (CLAUDE.md do workspace, "Regiões x ATIs").
    `dt_inicio` é NOT NULL, então precisa de um valor: usamos os mesmos do `seed_demo.py`
    (2025-08-01 para o Guaicuy, coerente com a linha da NACAB que já está no banco; 2026-03-05
    para IBGP e ADAI, data do Termo de Compromisso que as trouxe para o ciclo).

valor_contratado dos 6 planos — confirmados pelo Paulo em 18/08/2026
    IBGP    Literal do plano do Anexo I.1, pág. 48: "os quais totalizam R$ 7.496.024,58
            destinados ao Anexo I.1 e R$ 3.601.629,78 ao projeto de Participação Informada".
            Confirmado na pág. 65 e na pág. 55 do plano de PI ("montante global").
    ADAI    O plano dá o teto — "valor total máximo disponibilizado de R$ 11.570.181,88" — e diz
            que a Participação Informada (R$ 3.652.077,82) representa 32%. A subtração dá
            R$ 7.918.104,06, valor que também aparece no documento.
    Guaicuy Decisão do Paulo: 2 planos com o valor global (R$ 23.795.228,50 no Anexo I.1 e
            R$ 15.065.000,00 na Participação Informada), não 4 por região. Os PDFs de R4 e R5
            trazem o mesmo total, então não há como separar por região a partir deles. A região
            de cada atividade fica em `atividade.regiao`, que já existe.

    O registro completo dessa proveniência está em `explicação/planos-2025-2027-valores.md`.
    `plano` NÃO tem coluna `observacao` e não deve ganhar uma: uma coluna nova apareceria no
    apêndice do .docx e quebraria o critério de diff-zero da Fase 1.

O QUE ESTE COMANDO **NÃO** FAZ, DE PROPÓSITO
--------------------------------------------
Nada de `meta`, `atividade` nem `orcamento_*` para estas 3 ATIs. Decisão do Paulo em 18/08:
preencher o orçamento é responsabilidade da ATI — elas farão isso pelo portal ou por script, a
partir do `exemplo_orc.sql`. A NACAB é a exceção histórica (`popular_nacab_orc_v2`); não replicar.

Idempotente: pode rodar quantas vezes quiser. Casa por id (instituição) e por
(instituição, nome) (plano); atualiza o que mudou, nunca duplica.

Uso:
    python manage.py cadastrar_atis_2025_2027
    python manage.py cadastrar_atis_2025_2027 --dry-run
"""

from decimal import Decimal
from datetime import date

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from ati_camf.models import instituicao, instituicao_regiao, plano, regiao


# id, nome, tipo, perc_inss_terceiros
INSTITUICOES = [
    (2, "Guaicuy", "ATI", Decimal("0.0580")),
    (4, "IBGP",    "ATI", Decimal("0.0580")),
    (5, "ADAI",    "ATI", Decimal("0.0580")),
]

# id da instituição, código da região, início da vigência
VINCULOS_REGIAO = [
    (2, "R4", date(2025, 8, 1)),
    (2, "R5", date(2025, 8, 1)),
    (4, "R1", date(2026, 3, 5)),
    (5, "R2", date(2026, 3, 5)),
]

# id da instituição, nome do plano (max_length=50), tipo_plano, valor_contratado
# A ordem aqui é a ordem em que os ids de plano são atribuídos (auto-increment, a partir de 6).
PLANOS = [
    (2, "Anexo I.1 - Guaicuy (R4/R5) 2025-2027",              "anexo_i1",               Decimal("23795228.50")),
    (2, "Participação Informada - Guaicuy (R4/R5) 2025-2027", "participacao_informada", Decimal("15065000.00")),
    (4, "Anexo I.1 - IBGP (R1) 2025-2027",                    "anexo_i1",               Decimal("7496024.58")),
    (4, "Participação Informada - IBGP (R1) 2025-2027",       "participacao_informada", Decimal("3601629.78")),
    (5, "Anexo I.1 - ADAI (R2) 2025-2027",                    "anexo_i1",               Decimal("7918104.06")),
    (5, "Participação Informada - ADAI (R2) 2025-2027",       "participacao_informada", Decimal("3652077.82")),
]


class _Rollback(Exception):
    """Só para desfazer a transação no --dry-run."""


def _brl(valor):
    return f"R$ {valor:,.2f}".replace(",", "@").replace(".", ",").replace("@", ".")


class Command(BaseCommand):
    help = ("Recria Guaicuy (id=2), IBGP (id=4) e ADAI (id=5) com os ids originais, vincula as "
            "regioes e cadastra os 6 planos do ciclo 2025-2027. Idempotente.")

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true",
                            help="Mostra o que faria e desfaz tudo no fim.")

    def handle(self, *args, **opts):
        db = settings.DATABASES["default"]
        if db["HOST"] not in ("localhost", "127.0.0.1", ""):
            raise CommandError(
                f"Recusando: host '{db['HOST']}' nao e local. Este comando e so pro banco de dev.")

        with connection.cursor() as c:
            c.execute("SELECT DATABASE()")
            banco = c.fetchone()[0]
        if banco != "monitoramento_ati_2025_2027":
            raise CommandError(f"Recusando: banco '{banco}' nao e o monitoramento_ati_2025_2027.")
        self.stdout.write(f"Banco: {banco} (porta {db['PORT']})")

        # Nenhum nome pode estourar o max_length=50 de plano.nome.
        for _, nome, _, _ in PLANOS:
            if len(nome) > 50:
                raise CommandError(f"Nome de plano com {len(nome)} caracteres (max 50): {nome}")

        try:
            with transaction.atomic():
                self._instituicoes()
                self._regioes()
                self._planos()
                self._resumo()
                if opts["dry_run"]:
                    raise _Rollback()
        except _Rollback:
            self.stdout.write(self.style.WARNING("\n--dry-run: nada foi gravado."))

    # ------------------------------------------------------------------ passos
    def _instituicoes(self):
        self.stdout.write("\n== instituicao ==")
        for pk, nome, tipo, perc in INSTITUICOES:
            # Casa pelo ID, que e o que precisa ser preservado. Se ja existir uma linha com esse
            # nome em OUTRO id, para: recriar com id diferente quebraria o dump da ATI.
            conflito = instituicao.objects.filter(nome=nome).exclude(id=pk).first()
            if conflito:
                raise CommandError(
                    f"'{nome}' ja existe com id={conflito.id}, esperado id={pk}. "
                    "Resolva a mao antes de rodar de novo — o id vai no dump da ATI.")
            obj, criado = instituicao.objects.update_or_create(
                id=pk, defaults={"nome": nome, "tipo": tipo, "perc_inss_terceiros": perc})
            self.stdout.write(
                f"  {'criada' if criado else 'ja ok '} id={obj.id:<3} {obj.nome} "
                f"({obj.tipo}, INSS terceiros {obj.perc_inss_terceiros})")

    def _regioes(self):
        self.stdout.write("\n== instituicao_regiao ==")
        for inst_id, cod, dt_inicio in VINCULOS_REGIAO:
            reg = regiao.objects.filter(codigo=cod).first()
            if reg is None:
                raise CommandError(f"Regiao '{cod}' nao existe no banco.")
            obj, criado = instituicao_regiao.objects.get_or_create(
                instituicao_id=inst_id, regiao=reg, defaults={"dt_inicio": dt_inicio})
            inst_nome = instituicao.objects.get(id=inst_id).nome
            self.stdout.write(
                f"  {'criado' if criado else 'ja ok '} {inst_nome} <-> {reg.codigo} "
                f"(desde {obj.dt_inicio})")

    def _planos(self):
        self.stdout.write("\n== plano ==")
        for inst_id, nome, tipo, valor in PLANOS:
            obj, criado = plano.objects.update_or_create(
                instituicao_id=inst_id, nome=nome,
                defaults={"tipo_plano": tipo, "valor_contratado": valor})
            self.stdout.write(
                f"  {'criado' if criado else 'ja ok '} id={obj.id:<3} {obj.nome} = "
                f"{_brl(obj.valor_contratado)}")

    def _resumo(self):
        self.stdout.write("\n== estado final ==")
        for i in instituicao.objects.order_by("id"):
            regs = ", ".join(
                r.regiao.codigo
                for r in instituicao_regiao.objects.filter(instituicao=i)
                                                   .select_related("regiao")
                                                   .order_by("regiao__codigo"))
            self.stdout.write(f"  instituicao id={i.id:<3} {i.nome:<45} [{regs}]")
        for p in plano.objects.order_by("id"):
            self.stdout.write(f"  plano       id={p.id:<3} inst={p.instituicao_id:<3} {p.nome}")
        self.stdout.write(self.style.SUCCESS(
            f"\n{instituicao.objects.count()} instituicoes, "
            f"{instituicao_regiao.objects.count()} vinculos de regiao, "
            f"{plano.objects.count()} planos."))
