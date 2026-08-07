"""
Corrige um achado crítico (2026-08-07): os catálogos pequenos deste projeto (cargo_padrao, cbo,
classificacao_rh, categoria_atividade, classificacao_atividade, situacao_atividade,
atividade_padrao, indicador_padrao, produto_padrao, rubrica_padrao, tipo_demissao) foram
semeados pelo `seed_demo` com `get_or_create` **sem IDs explícitos** — cada catálogo acabou com
uma numeração própria, diferente da numeração real de produção.

Isso é um problema sério e silencioso: um script real de ATI referencia essas tabelas pelo
**número** (`cargo_padrao_id=9`, por exemplo) — não pelo nome. Se o número 9 significa
"Coordenador" em produção mas "outra coisa" (ou nada) no nosso banco, o INSERT ou (a) falha por
violação de FK (se o ID nem existir aqui) ou pior, (b) **funciona e grava o dado errado
silenciosamente** (se o ID existir aqui apontando pra outro valor). Confirmado com um exemplo
real: no script `20250930 - ati_acomp_funcionario_cargo (1).sql` (lote real do Guaicuy),
`cargo_padrao_id=7` aparece pra "CHEFE ADMINISTRATIVO" — produção tem id=7 como "Chefe", mas
nosso banco (antes desta correção) tinha id=7 como "Assistente administrativo".

Este comando lê um dump SQL de produção (`mysqldump` completo) e recarrega esses catálogos
**com os mesmos IDs da produção**, usando uma tabela de staging temporária (a extração é feita
pelo próprio MySQL, não por regex frágil em cima do texto do dump). Uso:

    python manage.py import_catalogo_producao "C:\\caminho\\pro\\dump_producao.sql"

Idempotente-o-bastante: apaga e recria as linhas de cada catálogo (são tabelas pequenas, sem
dado real de ATI dependendo delas ainda — só dado fictício do seed_demo, que referencia objetos
por nome, não por ID, então continua funcionando depois).
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import connection


# (tabela produção, DDL de staging, colunas na ordem do INSERT, tabela real Django)
TABELAS = [
    (
        'ati_camf_cargo_padrao',
        "CREATE TABLE zzstage_cargo_padrao (id int(11) NOT NULL, nome varchar(50) NOT NULL, "
        "dt_criacao datetime(6) NOT NULL, dt_atualizacao datetime(6) NOT NULL, PRIMARY KEY (id))",
        'ati_camf_cargo_padrao',
    ),
    (
        'ati_camf_cbo',
        "CREATE TABLE zzstage_cbo (id int(11) NOT NULL, cbo varchar(7) NOT NULL, nome varchar(150) NOT NULL, "
        "dt_criacao datetime(6) NOT NULL, dt_atualizacao datetime(6) NOT NULL, PRIMARY KEY (id))",
        'ati_camf_cbo',
    ),
    (
        'ati_camf_classificacao_rh',
        "CREATE TABLE zzstage_classificacao_rh (id int(11) NOT NULL, nome varchar(50) NOT NULL, "
        "dt_criacao datetime(6) NOT NULL, dt_atualizacao datetime(6) NOT NULL, PRIMARY KEY (id))",
        'ati_camf_classificacao_rh',
    ),
    (
        'ati_camf_categoria_atividade',
        "CREATE TABLE zzstage_categoria_atividade (id int(11) NOT NULL, classificacao varchar(10) NOT NULL, "
        "nome varchar(100) NOT NULL, descricao longtext NOT NULL, dt_criacao datetime(6) NOT NULL, "
        "dt_atualizacao datetime(6) NOT NULL, PRIMARY KEY (id))",
        'ati_camf_categoria_atividade',
    ),
    (
        'ati_camf_classificacao_atividade',
        "CREATE TABLE zzstage_classificacao_atividade (id int(11) NOT NULL, nome varchar(50) NOT NULL, "
        "dt_criacao datetime(6) NOT NULL, dt_atualizacao datetime(6) NOT NULL, PRIMARY KEY (id))",
        'ati_camf_classificacao_atividade',
    ),
    (
        'ati_camf_situacao_atividade',
        "CREATE TABLE zzstage_situacao_atividade (id int(11) NOT NULL, nome varchar(50) NOT NULL, "
        "dt_criacao datetime(6) NOT NULL, dt_atualizacao datetime(6) NOT NULL, PRIMARY KEY (id))",
        'ati_camf_situacao_atividade',
    ),
    (
        'ati_camf_atividade_padrao',
        "CREATE TABLE zzstage_atividade_padrao (id int(11) NOT NULL, nome varchar(350) NOT NULL, "
        "dt_criacao datetime(6) NOT NULL, dt_atualizacao datetime(6) NOT NULL, PRIMARY KEY (id))",
        'ati_camf_atividade_padrao',
    ),
    (
        'ati_camf_indicador_padrao',
        "CREATE TABLE zzstage_indicador_padrao (id int(11) NOT NULL, nome varchar(50) NOT NULL, "
        "descricao longtext NOT NULL, classificacao_indicador int(11) NOT NULL, "
        "dt_criacao datetime(6) NOT NULL, dt_atualizacao datetime(6) NOT NULL, PRIMARY KEY (id))",
        'ati_camf_indicador_padrao',
    ),
    (
        'ati_camf_produto_padrao',
        "CREATE TABLE zzstage_produto_padrao (id int(11) NOT NULL, nome varchar(50) NOT NULL, "
        "descricao longtext NOT NULL, indica_anexo_i1 tinyint(1) NOT NULL, indica_anexo_i2 tinyint(1) NOT NULL, "
        "indica_anexo_i3_i4 tinyint(1) NOT NULL, indica_anexo_ii tinyint(1) NOT NULL, "
        "indica_organizacao_social tinyint(1) NOT NULL, indica_reconhecimento tinyint(1) NOT NULL, "
        "dt_criacao datetime(6) NOT NULL, dt_atualizacao datetime(6) NOT NULL, PRIMARY KEY (id))",
        'ati_camf_produto_padrao',
        # Nosso model cortou os 4 booleanos indica_anexo_* — SELECT explícito só das colunas que sobraram.
        'id, nome, descricao, indica_organizacao_social, indica_reconhecimento, dt_criacao, dt_atualizacao',
    ),
    (
        'ati_camf_rubrica_padrao',
        "CREATE TABLE zzstage_rubrica_padrao (id int(11) NOT NULL, nome varchar(50) NOT NULL, "
        "tipo varchar(15) NOT NULL, dt_criacao datetime(6) NOT NULL, dt_atualizacao datetime(6) NOT NULL, "
        "PRIMARY KEY (id))",
        'ati_camf_rubrica_padrao',
    ),
    (
        'ati_camf_tipo_demissao',
        "CREATE TABLE zzstage_tipo_demissao (id int(11) NOT NULL, nome varchar(50) NOT NULL, "
        "dt_criacao datetime(6) NOT NULL, dt_atualizacao datetime(6) NOT NULL, PRIMARY KEY (id))",
        'ati_camf_tipo_demissao',
    ),
]


def extrai_insert(conteudo, tabela_producao):
    marcador = f"INSERT INTO `{tabela_producao}`"
    inicio = conteudo.find(marcador)
    if inicio == -1:
        return None
    fim = conteudo.find(";\n", inicio)
    if fim == -1:
        fim = conteudo.find(";", inicio)
    return conteudo[inicio:fim + 1]


class Command(BaseCommand):
    help = 'Recarrega catálogos pequenos com os IDs reais de produção, a partir de um dump SQL.'

    def add_arguments(self, parser):
        parser.add_argument('dump_path')

    def handle(self, *args, **options):
        dump_path = options['dump_path']
        self.stdout.write(f'Lendo {dump_path}...')
        with open(dump_path, 'r', encoding='utf-8', errors='replace') as f:
            conteudo = f.read()

        with connection.cursor() as cursor:
            for item in TABELAS:
                tabela_producao, ddl_staging, tabela_real = item[0], item[1], item[2]
                colunas = item[3] if len(item) > 3 else '*'
                insert_sql = extrai_insert(conteudo, tabela_producao)
                if not insert_sql:
                    self.stdout.write(self.style.WARNING(f'{tabela_producao}: INSERT não encontrado no dump, pulando.'))
                    continue

                nome_staging = ddl_staging.split()[2]  # zzstage_xxx
                cursor.execute(f'DROP TABLE IF EXISTS {nome_staging}')
                cursor.execute(ddl_staging)
                insert_staging = insert_sql.replace(f'`{tabela_producao}`', nome_staging, 1)
                cursor.execute(insert_staging)

                cursor.execute(f'SELECT COUNT(*) FROM {nome_staging}')
                n_staging = cursor.fetchone()[0]

                cursor.execute(f'DELETE FROM {tabela_real}')
                cursor.execute(f'INSERT INTO {tabela_real} SELECT {colunas} FROM {nome_staging}')
                cursor.execute(f'DROP TABLE {nome_staging}')

                self.stdout.write(self.style.SUCCESS(f'{tabela_real}: {n_staging} linhas recarregadas com IDs de produção.'))

        self.stdout.write(self.style.SUCCESS('Concluído. Rode "python manage.py seed_demo" de novo pra recriar o dado fictício (ele usa get_or_create por nome, então não duplica).'))
