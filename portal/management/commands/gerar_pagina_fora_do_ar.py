# -*- coding: utf-8 -*-
"""Gera `STATIC_ROOT/fora_do_ar.html`, a página que o nginx mostra quando o Django está fora
(US-6.2, 20/10/2026).

    python manage.py gerar_pagina_fora_do_ar

Rode depois de todo `collectstatic` no deploy. No nginx, dentro do `server` do HTTPS:

    error_page 502 503 504 /static/fora_do_ar.html;

(`/static/` já é servido pelo nginx direto do disco — por isso funciona com o gunicorn parado.)

Por que gerar em vez de escrever o HTML à mão: o texto e o visual vêm dos mesmos templates do 500
(`templates/_erro.html` + `_erro_contingencia.html`), então não há duas versões para divergir.
"""
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.template.loader import render_to_string


class Command(BaseCommand):
    help = 'Gera a página estática de "sistema fora do ar" para o nginx (502/503/504).'

    def handle(self, *args, **opts):
        destino = Path(settings.STATIC_ROOT) / 'fora_do_ar.html'
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(render_to_string('fora_do_ar.html'), encoding='utf-8')
        self.stdout.write(self.style.SUCCESS(f'Gerada: {destino}'))
