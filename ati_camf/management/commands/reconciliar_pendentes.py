# -*- coding: utf-8 -*-
"""Revisa os nomes PENDENTES do espaço participativo e liga os que agora casam com o catálogo (24/11/2026).

    manage.py reconciliar_pendentes            # só lista o que resolveria
    manage.py reconciliar_pendentes --gravar   # resolve

Criado quando a ADAI enviou "Bervely – Seção 1" (travessão) e "N’zo…" (apóstrofo curvo) e o
catálogo tinha hífen e apóstrofo reto: os nomes ficaram pendentes. Com a comparação tolerante
(`portal.catalogo_ati.chave_nome`), estes pendentes passam a casar — este comando os resolve, pela
mesma rotina da tela "Nomes pendentes". Nome ambíguo ou que continua sem par fica como está.
"""

from django.core.management.base import BaseCommand

from ati_acomp.models import espaco_participativo, espaco_participativo_comunidade
from ati_camf.models import instituicao
from portal import catalogo_ati
from portal.espaco_pendentes import resolver_categoria, resolver_comunidade


class Command(BaseCommand):
    help = 'Liga os nomes pendentes que agora casam com o catálogo da ATI.'

    def add_arguments(self, parser):
        parser.add_argument('--gravar', action='store_true', help='Resolve. Sem isto, só lista.')

    def handle(self, *args, **o):
        gravar = o['gravar']
        insts = {i.pk: i for i in instituicao.objects.all()}
        n_ok = n_resto = 0

        pares = set(espaco_participativo_comunidade.objects.filter(comunidade__isnull=True)
                    .values_list('espaco_participativo__atividade__plano__instituicao_id', 'nome_informado'))
        for iid, nome in sorted(pares, key=lambda x: (x[0], x[1] or '')):
            inst = insts[iid]
            alvo = catalogo_ati.buscar_comunidade(inst, nome)
            if alvo is None:
                n_resto += 1
                self.stdout.write(f'  continua pendente  {inst.nome:8} comunidade "{nome}"')
                continue
            n = resolver_comunidade(inst, nome, alvo) if gravar else '-'
            n_ok += 1
            self.stdout.write(f'  {"resolvido" if gravar else "resolveria"}  {inst.nome:8} comunidade "{nome}" → {alvo} ({n})')

        pares = set(espaco_participativo.objects.filter(categoria_espaco_participativo__isnull=True)
                    .values_list('atividade__plano__instituicao_id', 'categoria_informada'))
        for iid, nome in sorted(pares, key=lambda x: (x[0], x[1] or '')):
            inst = insts[iid]
            alvo = catalogo_ati.buscar_categoria(inst, nome)
            if alvo is None:
                n_resto += 1
                self.stdout.write(f'  continua pendente  {inst.nome:8} categoria "{nome}"')
                continue
            n = resolver_categoria(inst, nome, alvo) if gravar else '-'
            n_ok += 1
            self.stdout.write(f'  {"resolvido" if gravar else "resolveria"}  {inst.nome:8} categoria "{nome}" → {alvo.nome} ({n})')

        fim = 'Resolvidos' if gravar else 'Resolveria (nada gravado; use --gravar)'
        self.stdout.write(self.style.SUCCESS(f'{fim}: {n_ok} nome(s). Continuam pendentes: {n_resto}.'))
