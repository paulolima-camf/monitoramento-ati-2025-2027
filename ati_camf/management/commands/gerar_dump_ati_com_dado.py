# -*- coding: utf-8 -*-
"""
Dump para UMA ATI que já tem dado real em produção: estrutura completa + catálogos + cadastro
base (igual ao `gerar_dump_ati`) **+ o próprio dado dela** em `ati_orc`/`ati_acomp`, filtrado só
para essa ATI — nunca uma linha de outra.

Por que este comando existe, e não só o `gerar_dump_ati`
----------------------------------------------------------
O `gerar_dump_ati` nasceu para o momento em que a ATI ainda não tinha enviado nada: estrutura
vazia, pronta para ela popular do zero. A NACAB (e as outras) já passaram dessa fase — o
orçamento e o RH planejado dela já estão carregados em produção (pedido do Carlos/Rodrigo,
06-07/10/2026: eles precisam ver os ids reais de `atividade`/`meta`/`funcionario` que já existem
para montar os scripts de **acompanhamento** referenciando o id certo). Mandar de novo um dump
vazio obrigaria a ATI a adivinhar os próprios ids.

ISOLAMENTO — a regra que não pode falhar
------------------------------------------
Todo filtro aqui é construído a partir do ORM (querysets escopados pela instituição de destino),
nunca por substring/regex no SQL já gerado — é estruturalmente impossível um id de outra ATI
entrar, porque a lista de ids que vai no `--where=id IN (...)` do mysqldump nunca contém ids de
fora do escopo. Tabela cujo escopo resulta em **zero** linhas simplesmente não é chamada na
segunda passada (estrutura continua saindo, só não tem INSERT).

O que entra, com dado, filtrado para a ATI de destino
--------------------------------------------------------
`ati_orc`: meta, atividade, orcamento_rubrica, orcamento_atividade, funcionario,
funcionario_custo, rateio_planejado, planejamento_atividade.
`ati_acomp`: fornecedor, funcionario_cargo, funcionario_pagamento, timesheet, lancamento,
conta_bancaria, espaco_participativo (+ as 4 tabelas de apoio), participante.

O resto é igual ao `gerar_dump_ati`: catálogos da CAMF inteiros (`COM_DADOS`), cadastro base
filtrado (`regiao` inteiro, só a linha da instituição + Entidade Gestora, só os planos dela),
nenhum `DROP`, `CREATE TABLE IF NOT EXISTS`, `INSERT IGNORE`, `COMMENT` interno removido.

Uso (rodar NA MÁQUINA/VM cujo banco se quer exportar):
    python manage.py gerar_dump_ati_com_dado --ati NACAB --saida /tmp/dump_nacab
"""

import os
import re
import subprocess
from datetime import date
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

# ---------------------------------------------------------------------------------------------
# Catálogos da CAMF — entram COM dado, inteiros (mesma lista do gerar_dump_ati).
COM_DADOS = [
    "ati_camf_rubrica_padrao", "ati_camf_classificacao_atividade", "ati_camf_situacao_atividade",
    "ati_camf_cargo_padrao", "ati_camf_cbo", "ati_camf_classificacao_rh", "ati_camf_tipo_demissao",
    "ati_camf_produto_padrao", "ati_camf_indicador_padrao", "ati_camf_classificacao_indicador",
    "ati_camf_tipo_evento", "ati_camf_classificacao_evento", "ati_camf_tipo_documento_evento",
    "ati_camf_tipo_ocorrencia_evento", "ati_camf_situacao_evento",
    "ati_camf_classificacao_grupo_social",
]

# Cadastro base — mesma regra do gerar_dump_ati: WHERE aplicado no mysqldump, {inst} vira o id.
CADASTRO_BASE_SQL = {
    "ati_camf_regiao": None,
    "ati_camf_instituicao": "id = {inst} OR tipo = 'Entidade Gestora'",
    "ati_camf_instituicao_regiao": "instituicao_id = {inst}",
    "ati_camf_plano": "instituicao_id = {inst}",
    # Catálogo do espaço participativo POR ATI (24/11/2026): só o que é ligado a ela, mais o que
    # os espaços dela já usam (para nenhuma FK do dump ficar pendurada).
    "ati_camf_categoria_espaco_participativo": "id IN (SELECT categoria_espaco_participativo_id FROM ati_camf_categoria_espaco_participativo_instituicao WHERE instituicao_id = {inst}) OR id IN (SELECT e.categoria_espaco_participativo_id FROM ati_acomp_espaco_participativo e JOIN ati_orc_atividade a ON a.id = e.atividade_id JOIN ati_camf_plano p ON p.id = a.plano_id WHERE p.instituicao_id = {inst})",
    "ati_camf_categoria_espaco_participativo_instituicao": "instituicao_id = {inst}",
    "camf_comunidade": "id IN (SELECT comunidade_id FROM camf_comunidade_instituicao WHERE instituicao_id = {inst}) OR id IN (SELECT epc.comunidade_id FROM ati_acomp_espaco_participativo_comunidade epc JOIN ati_acomp_espaco_participativo e ON e.id = epc.espaco_participativo_id JOIN ati_orc_atividade a ON a.id = e.atividade_id JOIN ati_camf_plano p ON p.id = a.plano_id WHERE p.instituicao_id = {inst})",
    "camf_comunidade_instituicao": "instituicao_id = {inst}",
}

IGNORAR = [
    "auth_group", "auth_permission", "auth_user_groups",
    "auth_user_user_permissions", "auth_group_permissions",
    "django_admin_log", "django_content_type", "django_migrations", "django_session",
    "admin_interface_theme", "ati_camf_usuario_instituicao",
]


class Command(BaseCommand):
    help = ("Dump para uma ATI com estrutura + catálogos + cadastro + o PRÓPRIO dado dela em "
            "ati_orc/ati_acomp, isolado das demais.")

    def add_arguments(self, parser):
        parser.add_argument("--saida", required=True, help="Pasta de destino")
        parser.add_argument("--ati", required=True, help="Nome (ou parte) da ATI de destino")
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

    def _ids_da_ati(self, inst):
        """Querysets do ORM, escopados pela instituição — a única fonte dos ids usados nos
        filtros abaixo. Nenhum id de outra ATI passa por aqui."""
        from ati_orc.models import (atividade, funcionario, meta, orcamento_atividade,
                                    orcamento_rubrica, planejamento_atividade, plano,
                                    rateio_planejado)
        from ati_acomp.models import espaco_participativo, participante

        planos = list(plano.objects.filter(instituicao=inst).values_list("id", flat=True))
        metas = list(meta.objects.filter(plano_id__in=planos).values_list("id", flat=True))
        atividades = list(atividade.objects.filter(plano_id__in=planos).values_list("id", flat=True))
        funcionarios = list(funcionario.objects.filter(instituicao=inst).values_list("id", flat=True))
        espacos = list(espaco_participativo.objects.filter(atividade_id__in=atividades)
                       .values_list("id", flat=True))
        participantes = list(participante.objects.filter(instituicao=inst).values_list("id", flat=True))
        return {
            "planos": planos, "metas": metas, "atividades": atividades,
            "funcionarios": funcionarios, "espacos": espacos, "participantes": participantes,
        }

    def _where_in(self, coluna, ids):
        """`None` quando a lista está vazia — sinal para o chamador pular a tabela (zero linha,
        não precisa chamar o mysqldump pra isso)."""
        if not ids:
            return None
        return f"{coluna} IN ({','.join(str(i) for i in ids)})"

    def handle(self, *args, **opts):
        from ati_camf.models import instituicao as m_instituicao

        inst = m_instituicao.objects.filter(nome__icontains=opts["ati"].strip(), tipo="ATI").first()
        if inst is None:
            raise CommandError(f"ATI '{opts['ati']}' não encontrada.")

        ids = self._ids_da_ati(inst)

        destino = Path(opts["saida"])
        destino.mkdir(parents=True, exist_ok=True)
        rotulo = "".join(ch for ch in inst.nome if ch.isalnum() or ch in "-_")
        arquivo = destino / f"monitoramento_ati_2025_2027_com_dado_{rotulo}_{date.today():%Y%m%d}.sql"

        db = settings.DATABASES["default"]
        with connection.cursor() as c:
            c.execute("SELECT DATABASE()")
            banco = c.fetchone()[0]
            c.execute("SHOW TABLES")
            todas = sorted(t for (t,) in c.fetchall())

        estrutura = [t for t in todas if t not in IGNORAR]
        com_dados_catalogo = [t for t in COM_DADOS if t in todas]
        faltando = [t for t in COM_DADOS if t not in todas]
        if faltando:
            raise CommandError(f"Tabelas de catálogo não existem no banco: {faltando}")

        base = [
            self._mysqldump(opts.get("mysqldump")),
            f"--host={db['HOST'] or 'localhost'}",
            f"--port={db['PORT']}",
            f"--user={db['USER']}",
            "--default-character-set=utf8mb4",
            "--skip-add-locks",
            "--single-transaction",
            "--skip-add-drop-table",
        ]
        env = dict(os.environ, MYSQL_PWD=db["PASSWORD"])

        # 1) estrutura de todas as tabelas do domínio
        r1 = subprocess.run(base + ["--no-data", banco] + estrutura, capture_output=True, env=env)
        if r1.returncode:
            raise CommandError(f"mysqldump (estrutura) falhou: {r1.stderr.decode('utf-8','replace')[:500]}")

        # 2) dado dos catálogos da CAMF, inteiros
        r2 = subprocess.run(
            base + ["--no-create-info", "--complete-insert", "--insert-ignore", banco] + com_dados_catalogo,
            capture_output=True, env=env,
        )
        if r2.returncode:
            raise CommandError(f"mysqldump (catálogos) falhou: {r2.stderr.decode('utf-8','replace')[:500]}")

        # 3) cadastro base, filtrado pela ATI de destino
        partes_cadastro = []
        for tabela, where in CADASTRO_BASE_SQL.items():
            if tabela not in todas:
                raise CommandError(f"Tabela de cadastro não existe no banco: {tabela}")
            cmd = base + ["--no-create-info", "--complete-insert", "--insert-ignore"]
            if where:
                cmd += [f"--where={where.format(inst=inst.id)}"]
            cmd += [banco, tabela]
            r = subprocess.run(cmd, capture_output=True, env=env)
            if r.returncode:
                raise CommandError(f"mysqldump (cadastro/{tabela}) falhou: "
                                   f"{r.stderr.decode('utf-8','replace')[:400]}")
            partes_cadastro.append(r.stdout.decode("utf-8", "replace"))

        # 4) o dado da PRÓPRIA ati, tabela por tabela, cada uma com o filtro certo.
        #    (tabela_sql, coluna, chave_em_`ids`) — chave None = tabela sem filtro de escopo
        #    direto (não deveria existir aqui, mas documentado por clareza).
        ESCOPO = [
            ("ati_orc_meta", "plano_id", "planos"),
            ("ati_orc_atividade", "plano_id", "planos"),
            ("ati_orc_orcamento_rubrica", "plano_id", "planos"),
            ("ati_orc_orcamento_atividade", "atividade_id", "atividades"),
            ("ati_orc_funcionario", "instituicao_id", None),  # tratado à parte (id direto da inst)
            ("ati_orc_funcionario_custo", "funcionario_id", "funcionarios"),
            ("ati_orc_rateio_planejado", "funcionario_id", "funcionarios"),
            ("ati_orc_planejamento_atividade", "atividade_id", "atividades"),
            ("ati_acomp_fornecedor", "instituicao_id", None),
            ("ati_acomp_funcionario_cargo", "funcionario_id", "funcionarios"),
            ("ati_acomp_funcionario_pagamento", "funcionario_id", "funcionarios"),
            ("ati_acomp_timesheet", "funcionario_id", "funcionarios"),
            ("ati_acomp_lancamento", "atividade_id", "atividades"),
            ("ati_acomp_conta_bancaria", "plano_id", "planos"),
            ("ati_acomp_espaco_participativo", "atividade_id", "atividades"),
            ("ati_acomp_espaco_participativo_comunidade", "espaco_participativo_id", "espacos"),
            ("ati_acomp_espaco_participativo_atividade", "espaco_participativo_id", "espacos"),
            ("ati_acomp_espaco_participativo_profissional", "espaco_participativo_id", "espacos"),
            ("ati_acomp_participante", "instituicao_id", None),
            ("ati_acomp_espaco_participativo_participante", "espaco_participativo_id", "espacos"),
        ]

        partes_ati = []
        linhas_por_tabela = []
        for tabela, coluna, chave in ESCOPO:
            if tabela not in todas:
                continue  # tabela pode não existir em bancos mais antigos; não é erro aqui
            if chave is None:
                where = f"{coluna} = {inst.id}"
            else:
                where = self._where_in(coluna, ids[chave])
                if where is None:
                    continue  # zero linha nessa tabela pra essa ATI — não chama o mysqldump
            cmd = base + ["--no-create-info", "--complete-insert", "--insert-ignore",
                         f"--where={where}", banco, tabela]
            r = subprocess.run(cmd, capture_output=True, env=env)
            if r.returncode:
                raise CommandError(f"mysqldump ({tabela}) falhou: "
                                   f"{r.stderr.decode('utf-8','replace')[:400]}")
            saida = r.stdout.decode("utf-8", "replace")
            # Conta LINHAS, não comandos: o mysqldump junta milhares de linhas num INSERT só, e
            # contar "INSERT" imprimia "1" no cabeçalho de toda tabela (dump da NACAB, 06/10/2026).
            # Mesmo WHERE do mysqldump, então o número é o do arquivo.
            with connection.cursor() as c:
                c.execute(f"SELECT COUNT(*) FROM `{tabela}` WHERE {where}")
                n = c.fetchone()[0] if "INSERT" in saida else 0
            if n:
                partes_ati.append(saida)
                linhas_por_tabela.append((tabela, n))

        corpo_estrutura = r1.stdout.decode("utf-8", "replace")
        corpo_estrutura, n_create = re.subn(
            r"^CREATE TABLE `", "CREATE TABLE IF NOT EXISTS `", corpo_estrutura, flags=re.M)

        # `utf8mb4_0900_ai_ci` só existe a partir do MySQL 8.0.1 — a ATI pode ter versão mais
        # antiga. Achado real: o Carlos não conseguiu restaurar por isso ("Unknown collation",
        # 07/10/2026). `utf8mb4_unicode_ci` existe desde o MySQL 5.5, não muda dado nenhum.
        corpo_estrutura = corpo_estrutura.replace("utf8mb4_0900_ai_ci", "utf8mb4_unicode_ci")

        # Mesma limpeza do gerar_dump_ati: nenhuma nota interna sai num arquivo que vai pra fora.
        corpo_estrutura, n_com_col = re.subn(r" COMMENT '(?:[^'\\]|\\.)*'", "", corpo_estrutura)
        corpo_estrutura, n_com_tab = re.subn(r" COMMENT='(?:[^'\\]|\\.)*'", "", corpo_estrutura)
        sobrou = re.search(r"COMMENT\s*=?\s*'", corpo_estrutura)
        if sobrou:
            raise CommandError("Sobrou um COMMENT no dump depois da limpeza — "
                               f"trecho: {corpo_estrutura[max(0, sobrou.start()-60):sobrou.start()+90]!r}")

        drops = [l for l in corpo_estrutura.splitlines() if l.lstrip().upper().startswith("DROP ")]
        if drops:
            raise CommandError(f"Saiu com {len(drops)} DROP — abortado. Primeiro: {drops[0][:120]}")

        corpo_catalogo = r2.stdout.decode("utf-8", "replace")
        corpo_cadastro = "\n".join(partes_cadastro)
        corpo_ati = "\n".join(partes_ati)

        cabecalho = f"""-- ============================================================================
-- Monitoramento ATI — ciclo 2025-2027
-- Dump para: {inst.nome} (instituicao_id = {inst.id})
--
-- Gerado em {date.today():%d/%m/%Y}.
--
-- O QUE ESTE ARQUIVO CONTÉM
--   * Estrutura (CREATE TABLE) de todas as tabelas do sistema.
--   * Catálogos da CAMF inteiros ({len(com_dados_catalogo)} tabelas).
--   * Cadastro base filtrado: sua instituição, seus planos, as 5 regiões.
--   * O DADO QUE VOCÊ JÁ ENVIOU, carregado em produção até hoje — orçamento, metas, atividades,
--     RH planejado e (se já tiver) acompanhamento. Veja a lista de tabelas com dado abaixo.
--   * ZERO dado de qualquer outra ATI. O isolamento é construído a partir dos seus próprios ids
--     de plano/atividade/funcionário — nunca por filtro de texto.
--
-- TABELAS COM O SEU DADO:
{chr(10).join(f'--   {n:>6}  {t}' for t, n in linhas_por_tabela) if linhas_por_tabela else '--   (nenhuma tabela de acompanhamento com dado ainda)'}
--
-- É SEGURO RODAR ESTE ARQUIVO MAIS DE UMA VEZ — nenhum DROP, tudo "crie se não existir" /
-- INSERT IGNORE. Rodar de novo não apaga nem sobrescreve o que já está no seu banco.
--
-- COMO RESTAURAR
--     mysql -u root -p < {arquivo.name}
-- ============================================================================

CREATE DATABASE IF NOT EXISTS `{banco}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE `{banco}`;

SET FOREIGN_KEY_CHECKS = 0;

"""
        rodape = "\nSET FOREIGN_KEY_CHECKS = 1;\n"

        arquivo.write_text(
            cabecalho
            + "-- ==================== ESTRUTURA ====================\n"
            + corpo_estrutura
            + "\n-- ==================== CATÁLOGOS (dados) ====================\n"
            + corpo_catalogo
            + "\n-- ==================== CADASTRO BASE ====================\n"
            + corpo_cadastro
            + f"\n-- ==================== DADO DE {inst.nome.upper()} ====================\n"
            + corpo_ati
            + rodape,
            encoding="utf-8",
        )
        # Fim de linha sempre LF, igual ao dump gerado na VM. No Windows o mysqldump já devolve
        # CRLF e o write_text converteria cada \n de novo — saía "\r\r\n" (achado em 28/10/2026).
        # Quebra de linha DENTRO de um valor o mysqldump escreve escapada (`\n` literal), então
        # todo CR cru aqui é fim de linha.
        arquivo.write_bytes(arquivo.read_bytes().replace(b"\r\n", b"\n").replace(b"\r\n", b"\n"))

        tam = arquivo.stat().st_size / 1024
        self.stdout.write(self.style.SUCCESS(f"Dump gerado: {arquivo}  ({tam:,.0f} KB)"))
        self.stdout.write(f"  ATI: {inst.nome} (instituicao_id={inst.id})")
        self.stdout.write(f"  planos: {ids['planos']}")
        self.stdout.write(f"  {len(estrutura)} tabelas de estrutura, "
                          f"{len(com_dados_catalogo)} catálogos, "
                          f"{len(linhas_por_tabela)} tabelas com dado próprio")
        for t, n in linhas_por_tabela:
            self.stdout.write(f"    {t}: {n} linha(s)")
