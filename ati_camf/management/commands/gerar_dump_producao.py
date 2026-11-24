# -*- coding: utf-8 -*-
"""
Gera a CARGA INICIAL do banco de produção — só o que é da CAMF, com os ids originais.

Isto não é o dump que vai para a ATI (esse é o `gerar_dump_ati`). Aqui o destinatário é a VM
nova: um banco recém-criado, onde o `migrate` já rodou e as 77 tabelas existem vazias.

O QUE SOBE, E POR QUÊ SÓ ISSO
-----------------------------
Decisão do Paulo (21/08): *"os únicos dados que devem subir são esses relatos e funcionário da
CAMF, os dados que já decidimos aqui como os planos e outras coisas, mantendo os mesmos IDs que
estão no arquivo. E qualquer outra tabela auxiliar como o CBO."*

Ou seja: **catálogo e cadastro da CAMF, mais o histórico que a equipe já escreveu**. Nada de
`ati_orc` nem de `ati_acomp` — o planejado e o executado são das ATIs, e elas mandam. Hoje essas
tabelas estão vazias no banco local de qualquer forma, mas a garantia não pode depender disso:
há uma checagem explícita no fim, e ela é erro duro.

Os ids vão **iguais**. A equipe usa URL do admin com o id dentro
(`?funcionario_camf__id__exact=33`), e link antigo apontando para a pessoa errada é o tipo de
defeito que ninguém percebe.

O QUE NÃO SOBE POR AQUI, E COMO RESOLVER
----------------------------------------
`auth_group`, `auth_permission`, `auth_group_permissions` e `django_content_type` **não entram**.
Elas são criadas pelo próprio `migrate` no banco de destino, com a numeração daquele banco;
mandar as daqui por cima é a receita para um usuário ficar com a permissão de outro. O caminho é
`seed_grupos_permissoes` lá, e depois religar as pessoas aos grupos **pelo nome** — está no
procedimento (`explicação/deploy-vm-nova.md`, passo 8).

`auth_user` entra, com o hash da senha como está: os dois sistemas são Django e usam
`pbkdf2_sha256`, então a equipe entra com a senha que já usa.

FORMATO
-------
Só dados (`--no-create-info`), `INSERT IGNORE`, sem `DROP` nenhum, `--complete-insert` (nome da
coluna em toda linha, para o arquivo continuar válido se a ordem das colunas mudar). Rodar duas
vezes não apaga nem sobrescreve nada.

Uso:
    python manage.py gerar_dump_producao --saida "c:\\Users\\PauloLima\\Documents\\dumps\\PRODUCAO"
"""

import os
import subprocess
from datetime import date
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

# ---------------------------------------------------------------------------------------------
# O que sobe. Lista explícita, não regra por prefixo: uma tabela nova de `ati_camf` não deve
# entrar na carga de produção só por ter nascido com o prefixo certo — alguém tem que decidir.
CATALOGOS = [
    "ati_camf_rubrica_padrao",
    "ati_camf_classificacao_atividade",
    "ati_camf_situacao_atividade",
    "ati_camf_classificacao_indicador",   # Processo/Resultado — catálogo desde 25/08
    "ati_camf_situacao_evento",           # substituiu evento.indica_cancelado
    "ati_camf_cargo_padrao",
    "ati_camf_cbo",                      # 2.694 — tabela oficial do Ministério do Trabalho
    "ati_camf_classificacao_rh",
    "ati_camf_tipo_demissao",
    "ati_camf_produto_padrao",
    "ati_camf_indicador_padrao",
    "ati_camf_tipo_evento",
    "ati_camf_classificacao_evento",
    "ati_camf_tipo_documento_evento",
    "ati_camf_tipo_ocorrencia_evento",
    "ati_camf_instituicao_evento",
    "ati_camf_categoria_espaco_participativo",
    "ati_camf_classificacao_grupo_social",
    "camf_comunidade",
]

# Cadastro base: quem são as ATIs, onde ficam, e os planos do ciclo. Tudo com id de produção.
CADASTRO = [
    "ati_camf_regiao",
    "ati_camf_instituicao",
    "ati_camf_instituicao_regiao",
    "ati_camf_plano",
    "ati_camf_plano_parcela",
    # Catálogo por ATI (24/11/2026): as ligações dependem de instituicao, por isso vêm aqui.
    "ati_camf_categoria_espaco_participativo_instituicao",
    "camf_comunidade_instituicao",
]

# O que a CAMF escreveu sobre si — vem do sistema antigo pelo `importar_camf_do_antigo`, que já
# rodou aqui. Sobe pronto, e não é reimportado lá: o banco antigo não é alcançável da VM nova.
DOMINIO_CAMF = [
    "ati_camf_funcionario_camf",
    "camf_objetivo_camf",
    "camf_objetivo_camf_relatorio",
]

# Contas. Ver a docstring sobre por que grupo e permissão ficam de fora.
ACESSO = [
    "auth_user",
    "ati_camf_usuario_instituicao",
]

# ---------------------------------------------------------------------------------------------
# O que NUNCA pode ter dado neste arquivo. Se qualquer uma tiver linha, o comando para.
#
# `ati_orc` é o planejado e `ati_acomp` é o executado: os dois são da ATI. Subir um resquício de
# teste local para produção contamina o banco no dia zero, e depois não há como distinguir o que
# é dado real da ATI do que foi semente.
PREFIXOS_PROIBIDOS = ("ati_orc_", "ati_acomp_")


class Command(BaseCommand):
    help = "Gera a carga inicial do banco de produção: só catálogo, cadastro e dado da CAMF."

    def add_arguments(self, parser):
        parser.add_argument("--saida", required=True, help="Pasta de destino (fora do repositório)")
        parser.add_argument("--mysqldump", default=None, help="Caminho do mysqldump, se não estiver no PATH")

    def _mysqldump(self, informado):
        """Mesma busca do `gerar_dump_ati`: o MySQL Server 8.0 no Windows instala em Program
        Files e não entra no PATH."""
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
            r'(ex.: "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqldump.exe").')


    def handle(self, *args, **opts):
        destino = Path(opts["saida"])
        destino.mkdir(parents=True, exist_ok=True)
        arquivo = destino / f"carga_inicial_producao_{date.today():%Y%m%d}.sql"

        db = settings.DATABASES["default"]
        with connection.cursor() as c:
            c.execute("SELECT DATABASE()")
            banco = c.fetchone()[0]
            c.execute("SHOW TABLES")
            todas = {t for (t,) in c.fetchall()}

        planejadas = CATALOGOS + CADASTRO + DOMINIO_CAMF + ACESSO
        faltando = [t for t in planejadas if t not in todas]
        if faltando:
            raise CommandError(f"Tabelas que não existem no banco: {faltando}")

        # Nenhuma tabela de ATI pode ter entrado na lista por descuido.
        indevidas = [t for t in planejadas if t.startswith(PREFIXOS_PROIBIDOS)]
        if indevidas:
            raise CommandError(
                f"Tabela de ATI na lista da carga de produção: {indevidas}. "
                f"O planejado e o executado são da ATI — ela é quem manda.")

        # E o banco de origem não pode ter dado de ATI sobrando: se tiver, é resíduo de teste
        # local e a carga precisa ser revista antes, não depois.
        com_dado_de_ati = []
        with connection.cursor() as c:
            for t in sorted(todas):
                if not t.startswith(PREFIXOS_PROIBIDOS):
                    continue
                c.execute(f"SELECT COUNT(*) FROM `{t}`")
                n = c.fetchone()[0]
                if n:
                    com_dado_de_ati.append(f"{t} ({n})")
        if com_dado_de_ati:
            raise CommandError(
                "O banco local tem dado nas tabelas de ATI, e ele NÃO deve ir para produção:\n  "
                + "\n  ".join(com_dado_de_ati)
                + "\nLimpe (ou confirme que é intencional e ajuste este comando) antes de gerar.")

        base = [
            self._mysqldump(opts.get("mysqldump")),
            f"--host={db['HOST'] or 'localhost'}",
            f"--port={db['PORT']}",
            f"--user={db['USER']}",
            "--default-character-set=utf8mb4",
            "--skip-add-locks",
            "--single-transaction",
            "--skip-add-drop-table",
            "--no-create-info",       # a estrutura quem cria é o `migrate` lá
            "--insert-ignore",
            "--complete-insert",
        ]
        env = dict(os.environ, MYSQL_PWD=db["PASSWORD"])

        blocos = []
        for titulo, tabelas in (
            ("CATÁLOGOS — valores de referência da CAMF", CATALOGOS),
            ("CADASTRO BASE — regiões, ATIs e planos do ciclo", CADASTRO),
            ("DOMÍNIO CAMF — a equipe e o que ela registrou", DOMINIO_CAMF),
            ("ACESSO — contas, com o hash de senha preservado", ACESSO),
        ):
            r = subprocess.run(base + [banco] + tabelas, capture_output=True, env=env)
            if r.returncode:
                raise CommandError(
                    f"mysqldump ({titulo}) falhou: {r.stderr.decode('utf-8', 'replace')[:400]}")
            blocos.append(f"\n-- {'-' * 90}\n-- {titulo}\n-- {'-' * 90}\n"
                          + r.stdout.decode("utf-8", "replace"))

        corpo = "".join(blocos)

        drops = [l for l in corpo.splitlines() if l.lstrip().upper().startswith("DROP ")]
        if drops:
            raise CommandError(f"Saiu com {len(drops)} DROP — abortado. Primeiro: {drops[0][:120]}")

        contagens = []
        with connection.cursor() as c:
            for t in planejadas:
                c.execute(f"SELECT COUNT(*) FROM `{t}`")
                contagens.append((t, c.fetchone()[0]))

        cabecalho = f"""-- ============================================================================
-- Monitoramento ATI — ciclo 2025-2027
-- CARGA INICIAL DO BANCO DE PRODUÇÃO
--
-- Gerado em {date.today():%d/%m/%Y} a partir do banco de desenvolvimento da CAMF.
-- Destino: a VM nova (Google Cloud, southamerica-east1), banco `{banco}`.
--
-- PRÉ-REQUISITO: o `migrate` já rodou no banco de destino e as tabelas existem vazias.
-- Este arquivo NÃO cria tabela nenhuma — só insere dado.
--
-- O QUE CONTÉM ({len(planejadas)} tabelas)
{chr(10).join(f'--   {n:>6}  {t}' for t, n in contagens)}
--
-- O QUE NÃO CONTÉM, DE PROPÓSITO
--   * Nada de `ati_orc` (o planejado) nem de `ati_acomp` (o executado) — é dado da ATI,
--     e ela é quem manda. Verificado na geração: as duas famílias estão vazias na origem.
--   * `auth_group`, `auth_permission`, `auth_group_permissions`, `django_content_type` —
--     são criadas pelo `migrate` no destino, com a numeração de lá. Rode
--     `seed_grupos_permissoes` e religue as pessoas aos grupos PELO NOME (passo 8 do
--     procedimento de deploy).
--   * Sessões (`django_session`) e histórico do admin (`django_admin_log`).
--
-- SENHAS
--   `auth_user` vai com o hash como está. Os dois sistemas são Django e usam pbkdf2_sha256,
--   então a equipe entra com a MESMA senha do sistema antigo. Nenhuma senha em texto puro
--   aparece neste arquivo — mas ele contém hash e dado pessoal (LGPD): não versione, não
--   mande por e-mail, apague da VM depois de carregar.
--
-- SEGURO RODAR DUAS VEZES
--   Todo INSERT é IGNORE e não há DROP nenhum. Rodar de novo não apaga e não sobrescreve;
--   a contrapartida é que também não ATUALIZA linha que já exista.
--
-- COMO CARREGAR
--   mysql -u monitoramento_ati -p {banco} < {arquivo.name}
-- ============================================================================

SET FOREIGN_KEY_CHECKS = 0;
"""
        rodape = "\nSET FOREIGN_KEY_CHECKS = 1;\n"

        arquivo.write_text(cabecalho + corpo + rodape, encoding="utf-8")

        tamanho = arquivo.stat().st_size / 1024
        self.stdout.write(self.style.SUCCESS(f"\nCarga inicial gerada: {arquivo}  ({tamanho:.0f} KB)"))
        self.stdout.write(f"  {len(planejadas)} tabelas, {sum(n for _, n in contagens)} linhas")
        self.stdout.write("  0 DROP · 0 CREATE TABLE · nada de ati_orc/ati_acomp")
        self.stdout.write(self.style.WARNING(
            "  Contém hash de senha e dado pessoal — não versione e apague da VM após carregar."))
