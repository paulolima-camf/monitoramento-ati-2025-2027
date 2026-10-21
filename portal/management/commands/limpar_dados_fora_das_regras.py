# -*- coding: utf-8 -*-
"""Acha — e, com --aplicar, apaga — o que já está no banco quebrando as regras de conteúdo das
tabelas das ATIs (`portal/regras_tabelas.py`, auditoria de 21/10/2026).

    python manage.py limpar_dados_fora_das_regras            # só lista, não apaga nada
    python manage.py limpar_dados_fora_das_regras --aplicar  # apaga o que listou

As regras são as MESMAS que barram o envio novo — o que este comando acha é exatamente o que
hoje seria recusado na entrada.

Ordem: das tabelas que referenciam para as referenciadas (lançamento antes da atividade, custo
antes do funcionário), para uma linha inválida não ser travada por um filho que também sai.
Linha que outra tabela segura por PROTECT e que não sai nesta limpeza NÃO é apagada: aparece no
relatório como "travada", com quem a segura, para decisão manual. O que cai em CASCADE junto é
contado e mostrado antes.

Autorização do Paulo (21/10/2026): os bancos local e de produção têm só dado de teste; pode
limpar deixando o que está correto. Em PRODUÇÃO, rodar primeiro sem --aplicar e mostrar a lista.
"""
from collections import Counter

from django.core.management.base import BaseCommand
from django.db import router, transaction
from django.db.models.deletion import Collector, ProtectedError

from portal.regras_tabelas import violacoes
from portal.tabelas import TABELAS

ORDEM = ['lancamento', 'timesheet', 'funcionario_pagamento', 'funcionario_cargo',
         'planejamento_atividade', 'rateio_planejado', 'funcionario_custo', 'orcamento_atividade',
         'orcamento_rubrica', 'atividade', 'meta', 'funcionario', 'fornecedor']


class Command(BaseCommand):
    help = 'Lista (e com --aplicar apaga) linhas das tabelas das ATIs que quebram as regras de conteúdo.'

    def add_arguments(self, parser):
        parser.add_argument('--aplicar', action='store_true', help='Apaga de verdade. Sem isto, só lista.')

    def handle(self, *args, **opts):
        from django.db import connection
        aplicar = opts['aplicar']
        faltando = set(TABELAS) - set(ORDEM)
        assert not faltando, f'tabela sem lugar na ORDEM: {faltando}'
        self.stdout.write(f"Banco: {connection.settings_dict['NAME']} @ {connection.settings_dict['HOST']}:"
                          f"{connection.settings_dict['PORT']} — {'APAGANDO' if aplicar else 'só listando'}\n")

        total_invalidas = total_apagadas = 0
        travadas = []
        with transaction.atomic():
            for slug in ORDEM:
                model = TABELAS[slug].model
                invalidas = []
                for obj in model.objects.all().iterator():
                    regras = violacoes(slug, obj)
                    if regras:
                        invalidas.append((obj, regras))
                if not invalidas:
                    continue
                total_invalidas += len(invalidas)
                motivos = Counter(m.split(' — ')[-1] if ' — ' in m else m for _o, rs in invalidas for _c, m in rs)
                self.stdout.write(self.style.WARNING(f'{slug}: {len(invalidas)} linha(s) fora das regras'))
                for motivo, n in motivos.most_common():
                    self.stdout.write(f'    {n:5}× {motivo}')
                for obj, _regras in invalidas[:5]:
                    self.stdout.write(f'    ex.: id={obj.pk}  ' + '; '.join(m for _c, m in _regras)[:140])

                cascata = Counter()
                for obj, _regras in invalidas:
                    collector = Collector(using=router.db_for_write(model))
                    try:
                        collector.collect([obj])
                    except ProtectedError as e:
                        donos = Counter(type(p).__name__ for p in e.protected_objects)
                        travadas.append((slug, obj.pk, dict(donos)))
                        continue
                    for m, objs in collector.data.items():
                        if m is not model:
                            cascata[m.__name__] += len(objs)
                    if aplicar:
                        obj.delete()
                        total_apagadas += 1
                if cascata:
                    self.stdout.write('    em cascata junto: ' + ', '.join(f'{n} {m}' for m, n in cascata.items()))

            if travadas:
                self.stdout.write(self.style.ERROR(f'\n{len(travadas)} linha(s) TRAVADA(S) por PROTECT — não apagadas:'))
                for slug, pk, donos in travadas[:20]:
                    self.stdout.write(f'    {slug} id={pk} — segurada por {donos}')

            if not total_invalidas:
                self.stdout.write(self.style.SUCCESS('Nenhuma linha fora das regras.'))
            elif aplicar:
                self.stdout.write(self.style.SUCCESS(f'\n{total_apagadas} de {total_invalidas} linha(s) apagada(s).'))
            else:
                self.stdout.write(f'\n{total_invalidas} linha(s) fora das regras. Nada foi apagado — '
                                  f'rode com --aplicar para apagar.')
