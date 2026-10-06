# -*- coding: utf-8 -*-
"""
Gera um dump `.sql` COMPLETO — estrutura + TODO o dado de negócio das 4 ATIs juntas — para alguém
da própria CAMF (ex.: o Carlos) restaurar num MySQL local e conferir contra o plano de trabalho.

Diferença para os outros dois geradores de dump deste diretório:
    `gerar_dump_ati`        — vai PARA uma ATI, estrutura + catálogo, ZERO dado de ATI (nem a
                              própria, nem de outra). É o que ela recebe pra começar a preencher.
    `gerar_dump_producao`   — carga inicial de uma VM nova, só catálogo/cadastro/CAMF.
    `gerar_dump_completo` (este) — para USO INTERNO da CAMF. Leva o dado de TODAS as ATIs
                              junto, porque quem recebe (Carlos) já tem acesso a tudo e precisa
                              comparar o que está no banco com o que está no plano de trabalho de
                              cada uma — pedido explícito dele na reunião de 06/10/2026.

O QUE NÃO VAI, DE PROPÓSITO (mesmo sendo uso interno)
------------------------------------------------------
Credencial e sessão nunca saem daqui, mesmo para a própria equipe — não há necessidade de negócio
para isso, e reduz o estrago se o arquivo for perdido ou mal guardado:
    auth_user, auth_group, auth_permission, auth_user_groups, auth_user_user_permissions,
    auth_group_permissions, django_content_type, admin_interface_theme,
    ati_camf_usuario_instituicao   -> vão SÓ COM ESTRUTURA (sem linha).
    django_session, django_admin_log, django_migrations -> NEM a estrutura entra (ruído do
    Django, Carlos não vai rodar `migrate` a partir deste arquivo).

TUDO o resto — ati_camf_*, ati_orc_*, ati_acomp_*, camf_* — vai com estrutura E dado completo.
É o ponto deste comando: diferente dos outros dois, aqui o dado de ATI é exatamente o que se quer
entregar.

SEGURANÇA DE EXECUÇÃO
----------------------
Roda contra `settings.DATABASES["default"]`, o que o Django já tem configurado no ambiente onde
o comando é chamado. Em desenvolvimento isso é o banco local; **em produção (a VM), é o banco de
produção** — e é para rodar ali mesmo que este comando existe (dado real == banco de produção).
Nenhuma senha é lida, impressa ou digitada por este comando: ela já está em
`settings.DATABASES["default"]["PASSWORD"]` (o Django leu do `.env`) e só é usada como variável
de ambiente do subprocesso `mysqldump`, nunca aparece em texto no terminal nem no arquivo gerado.

Uso (rodar NA MÁQUINA/VM cujo banco se quer exportar):
    python manage.py gerar_dump_completo --saida /tmp/dump_carlos
"""

import os
import re
import subprocess
from datetime import date
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

# Nem estrutura, nem dado — ruído do Django que Carlos não precisa pra só consultar dado.
SEM_ESTRUTURA = [
    "django_session", "django_admin_log", "django_migrations",
]

# Estrutura entra (pra não deixar FK pendurada), dado nunca.
SEM_DADO = [
    "auth_user", "auth_group", "auth_permission", "auth_user_groups",
    "auth_user_user_permissions", "auth_group_permissions",
    "django_content_type", "admin_interface_theme",
    "ati_camf_usuario_instituicao",
]


class Command(BaseCommand):
    help = ("Dump completo (estrutura + dado de TODAS as ATIs) para uso interno da CAMF — "
            "nunca para enviar a uma ATI.")

    def add_arguments(self, parser):
        parser.add_argument("--saida", required=True, help="Pasta de destino")
        parser.add_argument("--nome", default=None, help="Base do nome do arquivo")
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
        raise CommandError(
            "mysqldump não encontrado. Passe o caminho com --mysqldump.")

    def handle(self, *args, **opts):
        db = settings.DATABASES["default"]

        destino = Path(opts["saida"])
        destino.mkdir(parents=True, exist_ok=True)
        base_nome = opts.get("nome") or "monitoramento_ati_2025_2027_completo"
        base_nome = "".join(ch for ch in base_nome if ch.isalnum() or ch in "-_.")
        arquivo = destino / f"{base_nome}_{date.today():%Y%m%d}.sql"

        with connection.cursor() as c:
            c.execute("SELECT DATABASE()")
            banco = c.fetchone()[0]
            c.execute("SHOW TABLES")
            todas = sorted(t for (t,) in c.fetchall())

        estrutura = [t for t in todas if t not in SEM_ESTRUTURA]
        com_dado = [t for t in estrutura if t not in SEM_DADO]

        base = [
            self._mysqldump(opts.get("mysqldump")),
            f"--host={db['HOST'] or 'localhost'}",
            f"--port={db['PORT']}",
            f"--user={db['USER']}",
            "--default-character-set=utf8mb4",
            "--skip-add-locks",
            "--single-transaction",
            "--skip-add-drop-table",   # nunca DROP — seguro rodar/restaurar mais de uma vez
            "--insert-ignore",
        ]
        env = dict(os.environ, MYSQL_PWD=db["PASSWORD"])

        r1 = subprocess.run(base + ["--no-data", banco] + estrutura, capture_output=True, env=env)
        if r1.returncode:
            raise CommandError(f"mysqldump (estrutura) falhou: {r1.stderr.decode('utf-8','replace')[:500]}")

        r2 = subprocess.run(
            base + ["--no-create-info", "--complete-insert", banco] + com_dado,
            capture_output=True, env=env,
        )
        if r2.returncode:
            raise CommandError(f"mysqldump (dados) falhou: {r2.stderr.decode('utf-8','replace')[:500]}")

        corpo_estrutura = r1.stdout.decode("utf-8", "replace")
        corpo_estrutura, _ = re.subn(
            r"^CREATE TABLE `", "CREATE TABLE IF NOT EXISTS `", corpo_estrutura, flags=re.M)

        # `utf8mb4_0900_ai_ci` só existe a partir do MySQL 8.0.1 — quem recebe o dump pode ter
        # uma versão mais antiga (achado real: o Carlos não conseguiu restaurar por isso, 07/10,
        # "Unknown collation"). `utf8mb4_unicode_ci` existe desde o MySQL 5.5 e é compatível com
        # qualquer instalação razoavelmente recente, sem trocar dado nenhum — só a colação.
        corpo_estrutura = corpo_estrutura.replace("utf8mb4_0900_ai_ci", "utf8mb4_unicode_ci")

        drops = [l for l in corpo_estrutura.splitlines() if l.lstrip().upper().startswith("DROP ")]
        if drops:
            raise CommandError(f"Saiu com {len(drops)} DROP — abortado. Primeiro: {drops[0][:120]}")

        contagens = []
        with connection.cursor() as c:
            for t in com_dado:
                c.execute(f"SELECT COUNT(*) FROM `{t}`")
                contagens.append((t, c.fetchone()[0]))
        total_linhas = sum(n for _, n in contagens)

        cabecalho = f"""-- ============================================================================
-- Monitoramento ATI — ciclo 2025-2027 — DUMP COMPLETO (uso interno CAMF)
--
-- Gerado em {date.today():%d/%m/%Y} a partir do banco `{banco}`.
-- Contém estrutura + dado de TODAS as tabelas de negócio (ati_camf, ati_orc, ati_acomp, camf),
-- de TODAS as ATIs juntas. NÃO é o arquivo que vai para uma ATI — aquele é o `gerar_dump_ati`.
--
-- O QUE NÃO ENTRA, DE PROPÓSITO
--   * Credencial e sessão: {", ".join(SEM_DADO)} vão SÓ COM ESTRUTURA, zero linha.
--   * {", ".join(SEM_ESTRUTURA)} — nem estrutura, ruído do Django.
--
-- SEGURO RODAR MAIS DE UMA VEZ: tudo é "crie se não existir" + INSERT IGNORE, sem DROP.
--
-- DADO PESSOAL (LGPD): este arquivo tem CPF, salário e dado de pessoa atingida de TODAS as
-- 4 ATIs. Não copiar para fora do ambiente de trabalho do Carlos, não anexar em e-mail sem
-- necessidade, apagar quando não precisar mais.
--
-- COMO RESTAURAR
--     mysql -u root -p < {arquivo.name}
--
-- TABELAS COM DADO ({len(com_dado)}), linhas por tabela:
{chr(10).join(f'--   {n:>6}  {t}' for t, n in contagens if n)}
-- ============================================================================

CREATE DATABASE IF NOT EXISTS `{banco}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE `{banco}`;

SET FOREIGN_KEY_CHECKS = 0;

"""
        rodape = "\nSET FOREIGN_KEY_CHECKS = 1;\n"
        corpo_dados = r2.stdout.decode("utf-8", "replace")

        arquivo.write_text(
            cabecalho
            + "-- ==================== ESTRUTURA ====================\n"
            + corpo_estrutura
            + "\n-- ==================== DADOS ====================\n"
            + corpo_dados
            + rodape,
            encoding="utf-8",
        )

        tam = arquivo.stat().st_size / 1024 / 1024
        self.stdout.write(self.style.SUCCESS(f"Dump completo gerado: {arquivo}  ({tam:.1f} MB)"))
        self.stdout.write(f"  banco de origem: {banco} @ {db['HOST'] or 'localhost'}:{db['PORT']}")
        self.stdout.write(f"  {len(estrutura)} tabelas com estrutura, {len(com_dado)} com dado, "
                          f"{total_linhas} linhas no total")
        self.stdout.write(self.style.WARNING(
            "  Contém dado pessoal de TODAS as ATIs (LGPD) — uso interno CAMF, não enviar a ATI."))
