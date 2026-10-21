# -*- coding: utf-8 -*-
"""Configuração usada SÓ pela suíte de testes.

    manage.py test --settings=ati.settings_test

POR QUE EXISTE
--------------
O `manage.py test` cria um banco próprio (`test_...`), roda a suíte lá dentro e o destrói. Criar
banco é privilégio, e o usuário do projeto não tem: ele tem `ALL PRIVILEGES` só em
`monitoramento_ati_2025_2027` e em `monitoramento_ati`. Conceder exigiria a senha do `root` do
MySQL, que ninguém tem à mão.

⚠️ **E NÃO SE APONTA O BANCO DE TESTE PARA `monitoramento_ati`**, ainda que o usuário tenha
permissão total nele: aquele banco é a cópia local da produção ANTIGA — 157 tabelas, 181 mil linhas
de timesheet, as tabelas `...202301` por ciclo. O runner de teste faz `DROP DATABASE` no banco que
lhe indicam. Seria destruição de dado real, com CPF e salário.

Então a suíte roda em SQLite, em memória. Não precisa de credencial nenhuma, sobe em segundos e é
descartada ao fim do processo.

O QUE ISSO CUSTA, DITO CLARAMENTE
---------------------------------
SQLite não é MySQL. Os 71 testes desta suíte verificam REGRA DE APLICAÇÃO — escopo por
instituição, validação de importação, sintaxe de template na tela, troca de senha, contraste do
CSS — e nada disso depende do motor. As duas exceções são as de chave única
(`ChaveUnicaDoTimesheet`, `UmaAtividadePertenceAUmaMeta`), e nessas o comportamento coincide:
SQLite também recusa duplicata em índice único e também trata NULL como distinto.

O que esta suíte **não** prova, e é bom não se enganar:

  · collation e comparação de texto acentuado (MySQL utf8mb4 vs SQLite BINARY);
  · o que `db_comment` e `db_default` geram como DDL no MySQL;
  · desempenho de consulta, plano de execução, bloqueio;
  · qualquer coisa escrita em SQL bruto específico do MySQL.

Para essas, o que vale é o banco local de verdade — e é por isso que os comandos
`verificar_telas`, `verificar_mapa_arquivos` e `seed_planos --dry-run` continuam existindo: eles
rodam contra o MySQL local, com o dado real.

SE A SENHA DO ROOT APARECER, o caminho melhor é conceder `test\\_%` ao usuário do projeto (ver
`conceder_banco_de_teste.py`) e rodar `manage.py test` sem `--settings`, contra MySQL.
"""
from .settings import *  # noqa: F401,F403

# SQLite em memória: sem arquivo em disco, sem credencial, descartado ao fim do processo.
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': ':memory:',
    }
}

# Hash de senha rápido. A suíte troca senha várias vezes, e o PBKDF2 do padrão existe para ser
# lento de propósito — em teste isso é só espera. Não muda o que está sendo verificado: os
# validadores de senha e o `update_session_auth_hash` são os mesmos.
PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']

# `DEBUG=False` é o estado de produção, e é nele que a faixa "ambiente de desenvolvimento" não
# pode aparecer. Os testes que precisam do contrário usam `override_settings(DEBUG=True)`.
DEBUG = False

# O `ManifestStaticFilesStorage` exige `collectstatic` rodado e um manifesto no disco. Em teste
# isso faria toda tela quebrar ao resolver `{% static %}`.
STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
}

ALLOWED_HOSTS = ['testserver', 'localhost', '127.0.0.1']

# E-mail em memória: nenhum envio de verdade, e o teste que garante que "esqueci minha senha" não
# foi anunciado sem SMTP sabe distinguir este backend de um real.
EMAIL_BACKEND = 'django.core.mail.backends.locmem.EmailBackend'
EMAIL_CONFIGURADO = True
DOIS_FATORES_ATIVO = False   # os testes de 2 etapas ligam com override_settings

# Os 13 avisos `fields.W163` ("SQLite does not support comments on columns") são consequência
# direta de rodar em SQLite: os `db_comment` existem para o MySQL, onde a documentação da coluna
# fica no próprio banco e o Carlos a lê pelo DBeaver. Silenciados aqui para que a saída da suíte
# mostre só o que é falha de verdade — no MySQL eles não aparecem.
SILENCED_SYSTEM_CHECKS = ['fields.W163']
