# -*- coding: utf-8 -*-
"""
Migração pontual (07/10/2026): o banco LOCAL está mais atualizado que produção para o Guaicuy em
dois pontos — os 4 planos (6, 7, 12, 13) têm `valor_contratado = 0.00` em produção, e as 55
metas/55 atividades dele (já com a duplicação por meta — mesma atividade em mais de uma meta vira
duas linhas, decisão da reunião de 06/10) não existem em produção (confirmado: zero linha nos 4
planos do Guaicuy no dump de produção de hoje).

Este comando roda contra o banco LOCAL (fonte dos dados corretos) e gera um `.sql` para ser
executado EM PRODUÇÃO — ele não escreve em produção sozinho, só prepara o arquivo.

Conteúdo do arquivo, nesta ordem:
    1. 4 UPDATE em ati_camf_plano (valor_contratado dos planos do Guaicuy).
    2. INSERT IGNORE em ati_orc_meta (as metas do Guaicuy).
    3. INSERT IGNORE em ati_orc_atividade (as atividades do Guaicuy).

Seguro rodar mais de uma vez: UPDATE idempotente (mesmo valor), INSERT IGNORE (não duplica).
Nenhum DROP.

Uso (rodar LOCAL, onde o banco já tem o dado certo):
    python manage.py gerar_migracao_guaicuy_producao --saida "C:\\...\\dumps\\Guaicuy"
"""

import os
import subprocess
from datetime import date
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

PLANOS_GUAICUY = [6, 7, 12, 13]


class Command(BaseCommand):
    help = "Gera o .sql de migração do Guaicuy (valor dos planos + meta/atividade) para produção."

    def add_arguments(self, parser):
        parser.add_argument("--saida", required=True, help="Pasta de destino")
        parser.add_argument("--mysqldump", default=None,
                            help="Caminho do mysqldump, se não estiver no PATH")

    def _mysqldump(self, informado):
        import shutil
        candidatos = [informado] if informado else []
        candidatos += [
            shutil.which("mysqldump"),
            r"C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqldump.exe",
            r"C:\Program Files\MySQL\MySQL Server 8.4\bin\mysqldump.exe",
        ]
        for cand in candidatos:
            if cand and Path(cand).exists():
                return cand
        raise CommandError("mysqldump não encontrado. Passe o caminho com --mysqldump.")

    def handle(self, *args, **opts):
        db = settings.DATABASES["default"]
        if db["HOST"] not in ("localhost", "127.0.0.1", ""):
            raise CommandError(
                f"Recusando: host '{db['HOST']}' não é local. Este comando lê do banco LOCAL "
                f"(a fonte correta) para gerar o script que você roda em produção.")

        from ati_camf.models import plano as m_plano

        planos = {p.id: p for p in m_plano.objects.filter(id__in=PLANOS_GUAICUY)}
        faltando = [i for i in PLANOS_GUAICUY if i not in planos]
        if faltando:
            raise CommandError(f"Plano(s) do Guaicuy não encontrado(s) no local: {faltando}")

        destino = Path(opts["saida"])
        destino.mkdir(parents=True, exist_ok=True)
        arquivo = destino / f"migracao_guaicuy_producao_{date.today():%Y%m%d}.sql"

        banco = connection.settings_dict["NAME"]

        base = [
            self._mysqldump(opts.get("mysqldump")),
            f"--host={db['HOST'] or 'localhost'}",
            f"--port={db['PORT']}",
            f"--user={db['USER']}",
            "--default-character-set=utf8mb4",
            "--skip-add-locks",
            "--single-transaction",
            "--skip-add-drop-table",
            "--no-create-info",
            "--complete-insert",
            "--insert-ignore",
        ]
        env = dict(os.environ, MYSQL_PWD=db["PASSWORD"])

        where_planos = f"plano_id IN ({','.join(str(i) for i in PLANOS_GUAICUY)})"
        partes = []
        for tabela in ("ati_orc_meta", "ati_orc_atividade"):
            r = subprocess.run(
                base + [f"--where={where_planos}", banco, tabela],
                capture_output=True, env=env,
            )
            if r.returncode:
                raise CommandError(f"mysqldump ({tabela}) falhou: {r.stderr.decode('utf-8','replace')[:500]}")
            saida = r.stdout.decode("utf-8", "replace")
            if "INSERT" not in saida:
                raise CommandError(f"{tabela}: zero linha encontrada para os planos do Guaicuy no "
                                   f"banco local — não há o que migrar. Confira o banco local antes de seguir.")
            partes.append(saida)

        updates = "\n".join(
            f"UPDATE ati_camf_plano SET valor_contratado = {planos[i].valor_contratado} WHERE id = {i};"
            for i in PLANOS_GUAICUY
        )

        cabecalho = f"""-- ============================================================================
-- Migração pontual — Guaicuy: valor dos planos + meta/atividade
-- Gerado em {date.today():%d/%m/%Y} a partir do banco LOCAL — fonte mais atualizada.
-- RODAR EM PRODUÇÃO.
--
-- O QUE FAZ
--   1. Atualiza valor_contratado dos 4 planos do Guaicuy (estavam em 0.00 em produção):
{chr(10).join(f'--        plano {i}: {planos[i].nome} -> R$ {planos[i].valor_contratado}' for i in PLANOS_GUAICUY)}
--   2. Insere as metas e atividades do Guaicuy (zero linha em produção até agora).
--
-- SEGURO RODAR MAIS DE UMA VEZ: UPDATE idempotente (mesmo valor), INSERT IGNORE (sem duplicar).
-- Nenhum DROP.
--
-- COMO RODAR
--     mysql -u <usuario> -p monitoramento_ati_2025_2027 < {arquivo.name}
-- ============================================================================

-- ---------------- 1) valor dos planos ----------------
{updates}

-- ---------------- 2) metas ----------------
{partes[0]}
-- ---------------- 3) atividades ----------------
{partes[1]}
"""
        arquivo.write_text(cabecalho, encoding="utf-8")

        tam = arquivo.stat().st_size / 1024
        self.stdout.write(self.style.SUCCESS(f"Script gerado: {arquivo}  ({tam:,.0f} KB)"))
        for i in PLANOS_GUAICUY:
            self.stdout.write(f"  plano {i}: valor_contratado -> R$ {planos[i].valor_contratado}")
        from ati_orc.models import meta as m_meta, atividade as m_atividade
        self.stdout.write(f"  metas incluídas: {m_meta.objects.filter(plano_id__in=PLANOS_GUAICUY).count()}")
        self.stdout.write(f"  atividades incluídas: {m_atividade.objects.filter(plano_id__in=PLANOS_GUAICUY).count()}")
