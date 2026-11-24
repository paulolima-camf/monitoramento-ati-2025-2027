# -*- coding: utf-8 -*-
"""Cadastra as 3 comunidades que faltavam para a planilha de espaço participativo da NACAB
(out/2026) — decisão da reunião de 16/11/2026 (ver demandas.md). Idempotente: rodar duas vezes
não duplica. Sem dado pessoal; é só catálogo.

    python manage.py cadastrar_comunidades_nacab_2026_11 [--dry-run]
"""
from django.core.management.base import BaseCommand

from camf.models import comunidade

# (nome exatamente como vem na planilha da NACAB, município, é zona rural?)
COMUNIDADES = [
    ('Zona Rural (Pequi)', 'Pequi', True),
    ('Sede (Papagaios)', 'Papagaios', False),
    ('Zona Rural (Pará de Minas)', 'Pará de Minas', True),
]


class Command(BaseCommand):
    help = 'Cadastra as 3 comunidades da NACAB faltantes (espaço participativo, 16/11/2026).'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true', help='Só mostra o que faria.')

    def handle(self, *args, **opts):
        dry = opts['dry_run']
        for nome, municipio, rural in COMUNIDADES:
            existe = comunidade.objects.filter(nome=nome).first()
            if existe:
                self.stdout.write(f'  já existe: {nome}')
            elif dry:
                self.stdout.write(f'  criaria: {nome} ({municipio}, rural={rural})')
                continue
            else:
                existe = comunidade.objects.create(nome=nome, municipio=municipio, estado='MG',
                                                   indica_rural=rural)
                self.stdout.write(self.style.SUCCESS(f'  criada: {nome} ({municipio})'))
            if not dry:
                # Liga à NACAB (catálogo por ATI, 24/11/2026).
                from ati_camf.models import instituicao
                from camf.models import comunidade_instituicao
                comunidade_instituicao.objects.get_or_create(
                    comunidade=existe, instituicao=instituicao.objects.get(nome__iexact='NACAB'))
        self.stdout.write('Pronto.' if not dry else 'Dry-run: nada gravado.')
