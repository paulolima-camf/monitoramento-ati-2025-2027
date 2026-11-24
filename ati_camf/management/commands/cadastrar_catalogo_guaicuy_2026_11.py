# -*- coding: utf-8 -*-
"""Categorias de espaço participativo do Instituto Guaicuy (R4 e R5) — 24/11/2026.

Fonte: "Quadro 2 — Categorias de espaços participativos com pessoas atingidas" dos QUATRO planos
de trabalho do Guaicuy (Participação Informada R4/R5 e Anexo 1.1 R4/R5, revisão 2026, em
`documentos-orcamento/Guacuy/`). A lista é a mesma nos quatro: 13 categorias.

Só CATEGORIAS: os planos não listam as comunidades pelo nome (só os totais — 22 na R4, 86 na R5).
As comunidades entram quando o Guaicuy mandar a planilha (pedida por e-mail em 24/11).

Categoria com o mesmo nome de outra ATI ("Reunião de Comissão", "Reunião da Instância Regional")
é reaproveitada e ligada ao Guaicuy. Idempotente; `--dry-run` só lista.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from ati_camf.models import (categoria_espaco_participativo,
                             categoria_espaco_participativo_instituicao, instituicao)

SIGLA = 'Guaicuy'

CATEGORIAS = [
    'Atividades especializadas de comunicação',
    'Acompanhamento de Atividades Externas',
    'Atividades Mobilizadoras',
    'Articulação com pessoas atingidas',
    'Reunião Comunitária',
    'Reunião Regional',
    'Reunião de Comissão',
    'Reunião Microrregional',
    'Reunião da Instância Regional',
    'Reunião de Conselho / Setor Local',
    'Reunião de Conselho / Setor Regional',
    'Reunião de Conselho / Setor Inter-regional',
    'Ponto de Apoio',
]


class Command(BaseCommand):
    help = 'Cadastra e liga ao Guaicuy as 13 categorias de espaço participativo dos planos (24/11/2026).'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true', help='Só lista; não grava nada.')

    def handle(self, *args, **opts):
        seco = opts['dry_run']
        inst = instituicao.objects.filter(nome__iexact=SIGLA).first()
        if inst is None:
            raise CommandError(f'Instituição "{SIGLA}" não encontrada.')
        novas = reuso = 0
        with transaction.atomic():
            for nome in CATEGORIAS:
                cat = categoria_espaco_participativo.objects.filter(nome__iexact=nome).first()
                if cat is None:
                    novas += 1
                    self.stdout.write(f'  categoria nova: {nome}')
                    if not seco:
                        cat = categoria_espaco_participativo.objects.create(nome=nome)
                else:
                    reuso += 1
                    self.stdout.write(f'  categoria já existe, só liga ao Guaicuy: {cat.nome}')
                if cat is not None and not seco:
                    categoria_espaco_participativo_instituicao.objects.get_or_create(
                        categoria_espaco_participativo=cat, instituicao=inst)
        verbo = 'Criaria' if seco else 'Pronto'
        self.stdout.write(self.style.SUCCESS(
            f'{verbo}: {novas} categorias novas + {reuso} já existentes — todas ligadas ao Guaicuy.'))
