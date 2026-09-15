# -*- coding: utf-8 -*-
"""Todo campo de arquivo do sistema está no mapa de permissão de `portal/arquivos.py`?

POR QUE ISTO EXISTE
-------------------
`portal/arquivos.py` só entrega um arquivo se algum registro do banco o referenciar E o mapa
`donos` souber de quem é aquele registro. O padrão é negar: campo de arquivo que não está no mapa
resulta em 404 — o arquivo fica inacessível, nunca acessível sem checagem.

Isso é seguro, mas silencioso. Quem acrescentar um `FileField` novo e esquecer o mapa só descobre
quando alguém reclamar que não consegue baixar. E quem REMOVER um modelo (foi o caso de
`conta_bancaria_documento`, em 15/09/2026) precisa saber se sobrou entrada órfã apontando para
modelo que já não existe.

Este comando compara os dois lados e falha com código de saída 1 se divergirem.
"""
from django.apps import apps
from django.core.management.base import BaseCommand
from django.db import models

APPS = ('ati_camf', 'ati_orc', 'ati_acomp', 'camf')


class Command(BaseCommand):
    help = 'Confere se todo FileField/ImageField dos 4 apps está no mapa de portal/arquivos.py.'

    def handle(self, *args, **opts):
        from portal.arquivos import _registro_dono

        # o mapa não é uma constante: vive dentro de `_registro_dono`, para que os imports
        # aconteçam tarde. Lê-se pelas próprias closures/consts da função.
        import inspect
        fonte = inspect.getsource(_registro_dono)

        no_codigo = set()
        for rotulo in APPS:
            for model in apps.get_app_config(rotulo).get_models():
                for f in model._meta.get_fields():
                    if isinstance(f, (models.FileField, models.ImageField)):
                        no_codigo.add((model.__name__, f.name))

        faltando = sorted(
            f'{m}.{c}' for m, c in no_codigo
            if not (f"'{c}'" in fonte and m in fonte)
        )

        self.stdout.write(f'Campos de arquivo nos 4 apps: {len(no_codigo)}')
        for m, c in sorted(no_codigo):
            marca = 'ok ' if f'{m}.{c}' not in faltando else 'FORA'
            self.stdout.write(f'  [{marca}] {m}.{c}')

        if faltando:
            self.stderr.write('')
            self.stderr.write('FALTANDO no mapa de portal/arquivos.py — esses arquivos ficariam '
                              'inacessíveis (404):')
            for nome in faltando:
                self.stderr.write(f'  - {nome}')
            raise SystemExit(1)

        self.stdout.write('')
        self.stdout.write(self.style.SUCCESS('Todos os campos de arquivo estão no mapa.'))
