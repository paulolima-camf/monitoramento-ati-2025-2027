# -*- coding: utf-8 -*-
"""Popula alguns `espaco_participativo` de EXEMPLO para uma ATI, em 3 meses seguidos.

Serve só pra visualização local (achado/pedido do João, 16/10/2026): antes do pipeline real da
Frente A (planilha/CSV padronizada que as ATIs vão enviar — já modelada em
`ati_acomp.management.commands.importar_espaco_participativo`/`portal/espaco_servico.py`, mas
ainda não roda localmente porque depende do arquivo externo do João), não tinha como ver como o
vínculo de espaços participativos se comporta dentro do Relatório Individual da meta (seletor de
ID de espaço participativo + tabela dinâmica).

NÃO é dado real — é só exemplo pra desenvolvimento/teste local. Idempotente por
`(atividade, categoria_espaco_participativo, dt_inicio)`: rodar de novo não duplica.

Uso:
    python manage.py popular_espacos_exemplo --ati NACAB
"""
from datetime import datetime

from django.core.management.base import BaseCommand, CommandError

from ati_acomp.models import espaco_participativo
from ati_camf.models import categoria_espaco_participativo, instituicao, regiao
from ati_orc.models import atividade

# 3 meses seguidos, cada um com 1-2 espaços — o suficiente pra ver o comportamento no Relatório
# Individual sem poluir a tela. `codigo_atividade` usa o código real da ATI (MA07 = "Apoiar os
# processos decisórios...", que corresponde à meta 7 — o caso mais rico pra testar, já que
# "Dados de Participação" é justamente o critério de qualidade que a soma de espaços alimenta).
EXEMPLOS = [
    {'codigo_atividade': 'MA07', 'categoria': 'Reunião do Conselho Regional', 'mes': (2026, 8),
     'dia_inicio': 12, 'municipio': 'Betim', 'num_participantes': 48, 'num_profissionais_ati': 3,
     'pauta': 'Apresentação da priorização de danos — Inauguração dos Conselhos (processo decisório 1).'},
    {'codigo_atividade': 'MA07', 'categoria': 'Reunião Local', 'mes': (2026, 8),
     'dia_inicio': 26, 'municipio': 'Betim', 'num_participantes': 22, 'num_profissionais_ati': 2,
     'pauta': 'Devolutiva local da priorização de danos.'},
    {'codigo_atividade': 'MA07', 'categoria': 'Reunião do Conselho Regional', 'mes': (2026, 9),
     'dia_inicio': 9, 'municipio': 'Betim', 'num_participantes': 51, 'num_profissionais_ati': 3,
     'pauta': '1ª Onda de Crédito e Microcrédito — processo decisório 2, fase preparatória.'},
    {'codigo_atividade': 'MA12', 'categoria': 'Trabalho de Base/Visitas em Campo', 'mes': (2026, 9),
     'dia_inicio': 23, 'municipio': 'Esmeraldas', 'num_participantes': 15, 'num_profissionais_ati': 2,
     'pauta': 'Contribuições ao plano participativo — mesma evidência da meta 7, entrega 4.'},
    {'codigo_atividade': 'MA07', 'categoria': 'Reunião do Conselho Regional', 'mes': (2026, 10),
     'dia_inicio': 14, 'municipio': 'Betim', 'num_participantes': 44, 'num_profissionais_ati': 3,
     'pauta': '1ª Onda de Crédito e Microcrédito — processo decisório 2, devolutiva.'},
]


class Command(BaseCommand):
    help = "Popula espaço participativo de EXEMPLO (3 meses) pra uma ATI, só pra visualização local."

    def add_arguments(self, parser):
        parser.add_argument('--ati', required=True, help='Nome (ou parte) da ATI, ex.: NACAB')

    def handle(self, *args, **opts):
        inst = instituicao.objects.filter(nome__icontains=opts['ati'].strip(), tipo='ATI').first()
        if inst is None:
            raise CommandError(f"ATI '{opts['ati']}' não encontrada.")
        reg = regiao.objects.filter(instituicao_regiao__instituicao=inst).first()
        if reg is None:
            raise CommandError(f"'{inst.nome}' não tem região cadastrada.")

        criados = 0
        for ex in EXEMPLOS:
            ativ = atividade.objects.filter(plano__instituicao=inst, codigo=ex['codigo_atividade']).first()
            if ativ is None:
                self.stdout.write(self.style.WARNING(
                    f"Atividade {ex['codigo_atividade']} não encontrada em {inst.nome} — pulando."))
                continue
            cat = categoria_espaco_participativo.objects.filter(nome=ex['categoria']).first()
            if cat is None:
                self.stdout.write(self.style.WARNING(
                    f"Categoria '{ex['categoria']}' não cadastrada — pulando (rode "
                    f"seed_espaco_participativo_catalogo antes)."))
                continue
            ano, mes = ex['mes']
            dt_inicio = datetime(ano, mes, ex['dia_inicio'], 9, 0)
            dt_fim = datetime(ano, mes, ex['dia_inicio'], 12, 0)
            _, novo = espaco_participativo.objects.get_or_create(
                atividade=ativ, categoria_espaco_participativo=cat, dt_inicio=dt_inicio,
                defaults={
                    'modalidade': 'presencial', 'regiao': reg, 'dt_fim': dt_fim,
                    'municipio': ex['municipio'], 'num_participantes': ex['num_participantes'],
                    'num_profissionais_ati': ex['num_profissionais_ati'], 'pauta': ex['pauta'],
                })
            criados += novo

        self.stdout.write(self.style.SUCCESS(
            f"{criados} espaço(s) participativo(s) de exemplo criado(s) para {inst.nome} "
            f"(de {len(EXEMPLOS)} no total — os demais já existiam ou foram pulados)."))
