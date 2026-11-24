# -*- coding: utf-8 -*-
"""
Gera o dump `.sql` que vai pra ATI (NACAB primeiro) — estrutura completa dos 4 apps + catálogos da
CAMF populados, e ZERO dado de ATI nenhuma.

Decisões P15/P16 (reunião de 13/08). A resposta do Paulo na P16 foi:
    "O dump deve conter tudo para ajudar ele a entender o banco de dados, ele vai popular as
     tabelas de ati_orc e depois vai enviar sempre as tabelas de ati_acomp. Imagino que para
     preencher isso ele vai precisar de coisas da ati_camf."

Por isso a regra é por TABELA, não por app: toda tabela entra no dump com CREATE TABLE, e só as
listadas em COM_DADOS levam INSERT junto. O resto vai vazio, de propósito — a ATI vê a estrutura
que precisa preencher sem receber dado de terceiro.

O CADASTRO BASE ENTRA COM DADO, FILTRADO PELA ATI — ver `CADASTRO_BASE_SQL`:
    regiao                  catálogo fixo R1..R5, vai inteiro
    instituicao             só a linha da ATI de destino + a Entidade Gestora
    instituicao_regiao      só os vínculos dela
    plano                   só os planos dela, com os ids reais

    Sem isso o dump é inútil na prática: a ATI restaura, abre o `exemplo_orc.sql`, e o primeiro
    `INSERT ... plano_id = 6` falha com erro de chave estrangeira porque o plano não existe no
    banco dela.

    ⚠️ CORREÇÃO DE 17/09/2026: esta docstring dizia que `instituicao`, `regiao`,
    `instituicao_regiao` e `plano` "NUNCA entram com dado". Era falso desde que o
    `CADASTRO_BASE_SQL` foi acrescentado — o cabeçalho do arquivo gerado sempre disse a verdade,
    e só este texto ficou velho.

⚠️ O que NUNCA entra com dado, e por quê:
    meta / atividade / orcamento_*             — é o que a ATI planeja; ela mesma popula
    qualquer coisa de ati_acomp                — é o que a ATI manda, não o que recebe
    auth_user / usuario_instituicao / django_* — credencial e sessão, nunca sai daqui
    fornecedor / funcionario_camf / grupo_social — sobra de seed_demo, é dado de ATI/pessoa
    instituicao_evento                         — as 8 linhas nomeiam as ATIs uma a uma

Gera FORA da pasta do repositório de propósito (`*.sql` é gitignored em todos os níveis, mas o
arquivo continua sendo dado sensível no disco).

Uso:
    python manage.py gerar_dump_ati --ati NACAB --saida "c:\\Users\\PauloLima\\Documents\\dumps\\NACAB"

O `--ati` entra no nome do arquivo (`..._estrutura_<ATI>_<data>.sql`). Desde 18/08/2026 há 4 ATIs
no banco, e sem isso dois dumps do mesmo dia se sobrescreveriam.
"""

import re
import subprocess
from datetime import date
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

# ---------------------------------------------------------------------------------------------
# Catálogos da CAMF — entram COM dado. Tudo que não está aqui vai só com a estrutura.
COM_DADOS = [
    # --- catálogo de orçamento e atividade
    "ati_camf_rubrica_padrao",
    "ati_camf_classificacao_atividade",
    "ati_camf_situacao_atividade",
    # --- catálogo de RH
    "ati_camf_cargo_padrao",
    "ati_camf_cbo",                      # 2.694 — tabela oficial do Ministério do Trabalho (P6)
    "ati_camf_classificacao_rh",
    "ati_camf_tipo_demissao",
    # --- catálogo de produto/indicador (stand-by, mas o Paulo vai popular à mão — P5)
    "ati_camf_produto_padrao",
    "ati_camf_indicador_padrao",
    "ati_camf_classificacao_indicador",   # Processo/Resultado (era inteiro solto)
    # --- catálogo de evento e documento
    "ati_camf_tipo_evento",
    "ati_camf_classificacao_evento",
    "ati_camf_tipo_documento_evento",
    "ati_camf_tipo_ocorrencia_evento",
    "ati_camf_situacao_evento",           # substituiu evento.indica_cancelado
    # ati_camf_instituicao_evento NÃO entra: apesar de parecer catálogo, as 8 linhas nomeiam as
    # ATIs uma a uma (Guaicuy, NACAB, IBGP, ADAI...). Mandar isso é mandar a lista de terceiros
    # pra uma ATI — exatamente o que a P15 proíbe. Só a estrutura vai.
    # --- catálogo do espaço participativo e comunidade: desde 24/11/2026 vão FILTRADOS pela ATI,
    #     em CADASTRO_BASE_SQL (cada ATI recebe só o próprio catálogo).
    # --- catálogo do domínio CAMF
    "ati_camf_classificacao_grupo_social",
]

# ---------------------------------------------------------------------------------------------
# Cadastro base — entra COM dado, mas FILTRADO pela ATI de destino.
#
# São as tabelas de que toda FK da ATI depende: sem `instituicao` e `plano`, nenhum INSERT de
# fornecedor, funcionário ou atividade funciona. Por isso não dá pra deixar de fora.
#
# O filtro existe porque o dump é enviado a UMA ATI (decisão do usuário, 14/08 — o foco é a NACAB).
# Mandar a tabela `instituicao` inteira entregaria a ela a lista das outras assessorias, que é
# justamente o que a regra "sem dado de outras ATIs" existe pra evitar. Então vai a linha da ATI
# de destino + a Entidade Gestora (que ela referencia), as 5 regiões (catálogo fixo, sem dono) e
# só os planos dela.
CADASTRO_BASE_SQL = {
    # tabela -> WHERE aplicado no mysqldump. {inst} vira o id da instituição de destino.
    "ati_camf_regiao": None,                                    # catálogo fixo R1-R5, vai inteiro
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

# Tabelas que nem estrutura levam — são do Django/admin, não do domínio.
#
# ⚠️ `auth_user` NÃO está aqui, e é de propósito. `ati_camf_funcionario_camf` tem chave estrangeira
# para ela, e era a ÚNICA FK pendurada do dump: com `FOREIGN_KEY_CHECKS = 0` o restore passa, mas
# a constraint aponta para tabela que não existe, e qualquer INSERT em `funcionario_camf` falharia
# depois, já com a checagem religada. Defeito latente em arquivo que vai para fora é o pior tipo —
# aparece meses depois, na mão de quem recebeu, sem contexto.
#
# Ela entra com **ESTRUTURA APENAS**: estrutura é "toda tabela fora desta lista", e dado é só o
# que está em COM_DADOS e CADASTRO_BASE_SQL. `auth_user` não está em nenhuma das duas, então vai
# vazia. Não há perda de sigilo: a estrutura é a tabela padrão do Django, documentada
# publicamente. O que não pode sair — e não sai — é uma linha dela.
IGNORAR = [
    "auth_group", "auth_permission", "auth_user_groups",
    "auth_user_user_permissions", "auth_group_permissions",
    "django_admin_log", "django_content_type", "django_migrations", "django_session",
    "admin_interface_theme",
    "ati_camf_usuario_instituicao",      # vínculo usuário↔ATI: controle de acesso, não catálogo
]


class Command(BaseCommand):
    help = "Gera o dump .sql de estrutura + catálogos pra mandar pra uma ATI."

    def add_arguments(self, parser):
        parser.add_argument("--saida", required=True, help="Pasta de destino (fora do repositório)")
        parser.add_argument("--ati", default="NACAB",
                            help="Nome (ou parte) da ATI de destino — filtra o cadastro base")
        parser.add_argument(
            "--nome", default=None,
            help="Base do nome do arquivo. O rótulo da ATI é sempre acrescentado, porque o "
                 "arquivo vai anexado a um e-mail e sem ele não há como saber de quem é.")
        parser.add_argument(
            "--mysqldump", default=None,
            help="Caminho do mysqldump.exe (o instalador do MySQL no Windows não põe no PATH)",
        )

    def _mysqldump(self, informado):
        """O MySQL Server 8.0 no Windows instala em Program Files e não entra no PATH."""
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
            "mysqldump não encontrado. Passe o caminho com --mysqldump "
            r'(ex.: "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqldump.exe").'
        )

    def handle(self, *args, **opts):
        db = settings.DATABASES["default"]
        if db["HOST"] not in ("localhost", "127.0.0.1", ""):
            raise CommandError(f"Recusando: host '{db['HOST']}' não é local. Este comando é só pro banco de dev.")

        # A ATI de destino é resolvida ANTES do nome do arquivo: com 4 ATIs no banco, cada dump
        # precisa dizer no próprio nome para quem foi gerado — senão dois arquivos do mesmo dia
        # se sobrescrevem e não há como saber depois qual é qual.
        from ati_camf.models import instituicao as m_instituicao

        inst = m_instituicao.objects.filter(nome__icontains=opts["ati"]).first()
        if inst is None:
            raise CommandError(f"Instituição não encontrada: {opts['ati']}")

        destino = Path(opts["saida"])
        destino.mkdir(parents=True, exist_ok=True)
        rotulo = "".join(ch for ch in opts["ati"] if ch.isalnum() or ch in "-_")
        # O rótulo da ATI entra no nome SEMPRE, mesmo com `--nome`: o arquivo vai anexado a um
        # e-mail, longe da pasta que o identificava, e dois dumps do mesmo dia se sobrescreveriam.
        if opts.get("nome"):
            base_nome = "".join(ch for ch in opts["nome"] if ch.isalnum() or ch in "-_.")
            arquivo = destino / f"{base_nome}_{rotulo}.sql"
        else:
            arquivo = destino / (
                f"monitoramento_ati_2025_2027_estrutura_{rotulo}_{date.today():%Y%m%d}.sql")

        with connection.cursor() as c:
            c.execute("SELECT DATABASE()")
            banco = c.fetchone()[0]
            c.execute("SHOW TABLES")
            todas = sorted(t for (t,) in c.fetchall())

        estrutura = [t for t in todas if t not in IGNORAR]
        com_dados = [t for t in COM_DADOS if t in todas]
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
            # NADA DE DROP. Quem recebe este arquivo não necessariamente sabe SQL, e um
            # `DROP TABLE` no meio de um script de 400 KB apaga o trabalho da ATI sem aviso.
            # O arquivo tem que ser seguro de rodar duas vezes por engano.
            "--skip-add-drop-table",
            # Mesma razão: rodar de novo não pode abortar com "duplicate key" no meio. Com
            # IGNORE, o que já existe fica como está e o que falta entra.
            "--insert-ignore",
        ]
        env_senha = {"MYSQL_PWD": db["PASSWORD"]}

        import os
        env = dict(os.environ, **env_senha)

        # 1) estrutura de todas as tabelas do domínio
        r1 = subprocess.run(
            base + ["--no-data", banco] + estrutura,
            capture_output=True, env=env,
        )
        if r1.returncode:
            raise CommandError(f"mysqldump (estrutura) falhou: {r1.stderr.decode('utf-8', 'replace')[:500]}")

        # 2) dado só dos catálogos
        r2 = subprocess.run(
            base + ["--no-create-info", "--complete-insert", banco] + com_dados,
            capture_output=True, env=env,
        )
        if r2.returncode:
            raise CommandError(f"mysqldump (dados) falhou: {r2.stderr.decode('utf-8', 'replace')[:500]}")

        # 3) cadastro base, filtrado pela ATI de destino (ver CADASTRO_BASE_SQL).
        #    Uma chamada por tabela, porque cada uma tem o seu WHERE. `inst` já foi resolvida
        #    lá em cima, junto com o nome do arquivo.
        partes_cadastro = []
        for tabela, where in CADASTRO_BASE_SQL.items():
            if tabela not in todas:
                raise CommandError(f"Tabela de cadastro não existe no banco: {tabela}")
            cmd = base + ["--no-create-info", "--complete-insert"]
            if where:
                cmd += [f"--where={where.format(inst=inst.id)}"]
            cmd += [banco, tabela]
            r = subprocess.run(cmd, capture_output=True, env=env)
            if r.returncode:
                raise CommandError(
                    f"mysqldump (cadastro/{tabela}) falhou: "
                    f"{r.stderr.decode('utf-8', 'replace')[:400]}")
            partes_cadastro.append(r.stdout.decode("utf-8", "replace"))

        cabecalho = f"""-- ============================================================================
-- Monitoramento ATI — ciclo 2025-2027
-- Banco de dados da CAMF: ESTRUTURA COMPLETA + CATÁLOGOS
--
-- Gerado em {date.today():%d/%m/%Y} a partir do banco de desenvolvimento da CAMF.
-- Destinatário: {inst.nome} (instituicao_id = {inst.id}).
--
-- O QUE ESTE ARQUIVO CONTÉM
--   * A estrutura (CREATE TABLE) de TODAS as tabelas dos 4 apps do sistema:
--       ati_camf   — catálogos e cadastros base, mantidos pela CAMF
--       ati_orc    — o PLANEJADO: metas, atividades, orçamento mês a mês
--       ati_acomp  — o EXECUTADO: RH, folha, lançamentos, timesheet, espaços participativos
--       camf       — o que a CAMF registra ao acompanhar a ATI
--   * Os dados dos CATÁLOGOS da CAMF ({len(com_dados)} tabelas) — os valores de referência
--     que você usa para preencher as suas tabelas.
--   * O CADASTRO BASE já preenchido: regiao, instituicao, instituicao_regiao e plano.
--     São os IDs de que você precisa para montar qualquer INSERT. Consulte-os com:
--         SELECT id, nome, tipo FROM ati_camf_instituicao;
--         SELECT id, instituicao_id, nome, tipo_plano FROM ati_camf_plano;
--     Os mesmos IDs estão listados no PDF que acompanha este arquivo.
--
-- O QUE ESTE ARQUIVO **NÃO** CONTÉM, DE PROPÓSITO
--   * Nenhum dado de execução, de orçamento ou de folha — de nenhuma ATI.
--   * Usuários, senhas e sessões. A tabela `auth_user` vem **vazia, só a estrutura**: a
--     `ati_camf_funcionario_camf` tem chave estrangeira para ela, e sem a estrutura essa chave
--     apontaria para o vazio. Nenhuma linha de usuário sai daqui.
--   * NENHUM COMANDO DESTRUTIVO. Não há DROP DATABASE nem DROP TABLE em lugar nenhum
--     deste arquivo. Ele **não apaga nada**, em hipótese alguma.
--
-- É SEGURO RODAR ESTE ARQUIVO MAIS DE UMA VEZ
--   Tudo aqui é "crie se não existir":
--     * o banco     -> CREATE DATABASE IF NOT EXISTS
--     * as tabelas  -> CREATE TABLE IF NOT EXISTS
--     * os dados    -> INSERT IGNORE
--   Se você rodar de novo por engano, nada é apagado e nada é sobrescrito: o que já está
--   no banco fica como está, e só entra o que estiver faltando.
--
--   A contrapartida: se a CAMF mudar o valor de uma linha de catálogo, rodar este arquivo
--   de novo **não** atualiza a linha antiga — ela é ignorada por já existir. Quando um
--   catálogo mudar, a CAMF avisa e manda o UPDATE junto.
--
-- COMO RESTAURAR (linha de comando)
--     mysql -u root -p < {arquivo.name}
--
-- COMO RESTAURAR (DBeaver)
--     clique direito na conexão > Tools > Restore database > selecione este arquivo
--
-- A documentação completa (o que cada grupo de tabelas significa, como montar o
-- script, a faixa de IDs reservada à sua ATI) está no PDF que acompanha este arquivo.
-- ============================================================================

CREATE DATABASE IF NOT EXISTS `{banco}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE `{banco}`;

SET FOREIGN_KEY_CHECKS = 0;

"""

        rodape = "\nSET FOREIGN_KEY_CHECKS = 1;\n"

        corpo_estrutura = r1.stdout.decode("utf-8", "replace")

        # O mysqldump não tem opção para `CREATE TABLE IF NOT EXISTS` — só dá para pós-processar.
        # Sem isto, rodar o arquivo num banco que já tem as tabelas aborta no primeiro CREATE.
        corpo_estrutura, n_create = re.subn(
            r"^CREATE TABLE `", "CREATE TABLE IF NOT EXISTS `", corpo_estrutura, flags=re.M)

        # Tira o contador de auto-increment. O mysqldump o inclui no CREATE TABLE, e ele vem do
        # banco de DESENVOLVIMENTO — então os dumps de ADAI, IBGP e Guaicuy saíam com contador na
        # faixa 2, que é da NACAB, resíduo de teste local. Se uma delas deixasse o banco escolher
        # um id, ele nasceria dentro do bloco de outra assessoria: exatamente a colisão que o
        # esquema de blocos existe para impedir.
        corpo_estrutura, n_auto = re.subn(r" AUTO_INCREMENT=\d+", "", corpo_estrutura)

        # `utf8mb4_0900_ai_ci` só existe a partir do MySQL 8.0.1 — a ATI que recebe isto pode ter
        # uma versão mais antiga. Achado real: o Carlos não conseguiu restaurar o dump completo
        # por isso ("Unknown collation", 07/10/2026). `utf8mb4_unicode_ci` existe desde o MySQL
        # 5.5 e não muda dado nenhum, só a colação.
        corpo_estrutura = corpo_estrutura.replace("utf8mb4_0900_ai_ci", "utf8mb4_unicode_ci")

        # Tira os COMMENT das colunas e das tabelas. Os `db_comment` do projeto são notas NOSSAS —
        # número de decisão ("P12"), data de reunião, quem disse o quê, percentual de
        # preenchimento da planilha de uma ATI específica — e um deles lista as quatro
        # assessorias pelo nome. Escritos de dentro para fora, exatamente o que o
        # `reuniões/17-08/licoes-docx.md` mandou parar de fazer; só que aqui estavam escondidos
        # dentro do CREATE TABLE, onde ninguém olhava.
        #
        # Eles continuam no models.py, que é onde servem. O que a ATI precisa saber sobre cada
        # tabela está no PDF e no DOCX que acompanham o dump, escritos para ela.
        #
        # O `(?:[^'\\]|\\.)*` é para não parar no meio de um comentário que tenha aspas escapadas.
        corpo_estrutura, n_com_col = re.subn(r" COMMENT '(?:[^'\\]|\\.)*'", "", corpo_estrutura)
        corpo_estrutura, n_com_tab = re.subn(r" COMMENT='(?:[^'\\]|\\.)*'", "", corpo_estrutura)

        sobrou = re.search(r"COMMENT\s*=?\s*'", corpo_estrutura)
        if sobrou:
            raise CommandError(
                "Sobrou um COMMENT no dump depois da limpeza — pode conter nota interna. "
                f"Trecho: {corpo_estrutura[max(0, sobrou.start() - 60):sobrou.start() + 90]!r}")

        # Rede de segurança: se um dia alguém tirar o --skip-add-drop-table, isto aqui grita em vez
        # de deixar um DROP passar despercebido para dentro do arquivo que vai para a ATI.
        drops = [l for l in corpo_estrutura.splitlines() if l.lstrip().upper().startswith("DROP ")]
        if drops:
            raise CommandError(
                f"O dump saiu com {len(drops)} comando(s) DROP — não pode ir para a ATI. "
                f"Primeiro: {drops[0][:120]}")
        corpo_dados = r2.stdout.decode("utf-8", "replace")
        corpo_cadastro = "\n".join(partes_cadastro)

        arquivo.write_text(
            cabecalho
            + "-- ==================== ESTRUTURA ====================\n"
            + corpo_estrutura
            + "\n-- ==================== CATÁLOGOS (dados) ====================\n"
            + corpo_dados
            + "\n-- ==================== CADASTRO BASE (regiao, instituicao, plano) ====================\n"
            + "-- Os IDs abaixo são os que você referencia nos seus INSERTs.\n"
            + corpo_cadastro
            + rodape,
            encoding="utf-8",
        )

        tam = arquivo.stat().st_size / 1024
        self.stdout.write(self.style.SUCCESS(f"Dump gerado: {arquivo}  ({tam:,.0f} KB)"))
        self.stdout.write(f"  estrutura: {len(estrutura)} tabelas")
        self.stdout.write(f"  catalogos: {len(com_dados)} tabelas com dado")
        self.stdout.write(f"  cadastro:  {len(CADASTRO_BASE_SQL)} tabelas, filtradas para {inst.nome}")
        self.stdout.write(f"  ignoradas: {len(IGNORAR)} (auth/django/admin)")
        self.stdout.write(f"  limpeza:   {n_auto} AUTO_INCREMENT, "
                          f"{n_com_col + n_com_tab} COMMENT interno")

        # Imprime exatamente os IDs que foram incluídos — os mesmos que o PDF/DOCX listam.
        from ati_camf.models import plano as m_plano
        planos = list(m_plano.objects.filter(instituicao=inst).order_by("id"))
        self.stdout.write(f"  instituicao: id={inst.id} ({inst.nome})".encode("ascii", "replace").decode())
        for p in planos:
            self.stdout.write(f"  plano:       id={p.id} ({p.nome})".encode("ascii", "replace").decode())
        if not planos:
            self.stdout.write(self.style.WARNING(
                "  ATENCAO: esta ATI nao tem plano cadastrado — sem isso ela nao consegue "
                "inserir atividade nem orcamento."))
