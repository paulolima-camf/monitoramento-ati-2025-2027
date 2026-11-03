# -*- coding: utf-8 -*-
"""Configuração para RODAR o sistema em desenvolvimento SEM um MySQL instalado.

    python manage.py migrate     --settings=ati.settings_dev
    python manage.py runserver   --settings=ati.settings_dev

Espelha a escolha de `settings_test.py`: usa SQLite para que o site suba sem credencial e sem
servidor de banco. Aqui, ao contrário do teste, o banco é um ARQUIVO em disco (`db_dev.sqlite3`),
para que o dado criado (superusuário, seed) persista entre reinícios do runserver.

⚠️ NÃO é o motor de produção. Serve para VER a interface e as regras de aplicação funcionando.
O que SQLite não cobre (collation utf8mb4, `db_comment`/DDL do MySQL, SQL bruto, desempenho) está
descrito em `settings_test.py`. Para fidelidade a produção, instale MySQL 8 e use `ati.settings`.
"""
from .settings import *  # noqa: F401,F403

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db_dev.sqlite3',  # noqa: F405
    }
}

# Os 13 avisos `fields.W163` ("SQLite does not support comments on columns") vêm dos `db_comment`
# que existem para o MySQL. Silenciados para não poluir a saída — no MySQL não aparecem.
SILENCED_SYSTEM_CHECKS = ['fields.W163']

# Só no desenvolvimento: libera no seletor de meses do Panorama o mês SEGUINTE ao corrente, pra
# ver como ele vai ficar (pedido do João, 29/10/2026). O oficial (`settings.py`) não define isto,
# então lá vale 0 — nunca se preenche relatório de mês que ainda não chegou. Volte para 0 aqui
# se quiser o comportamento real. Voltou para 0 em 03/11/2026 (pedido do João: dezembro aparecia).
MESES_FUTUROS_NO_SELETOR = 0
