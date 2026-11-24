# -*- coding: utf-8 -*-
"""Catálogo do IBGP (R1) para o espaço participativo — 24/11/2026.

Fonte: planos de trabalho do IBGP (rev08), em `documentos-orcamento/IBGP/`:
  · CATEGORIAS — "Quadro 1 – Categoria de espaços participativos" do Anexo I.1 (p. 24–25) e da
    Participação Informada (p. 16–17), unidos: 11 nomes.
  · COMUNIDADES — "Lista das comunidades e dos conselhos locais" do Anexo I.1 (p. 18–19): 13
    Conselhos Locais de Brumadinho.

Decisões do Paulo (24/11/2026):
  1. "Córrego de Areia" continua UMA comunidade só (já existia, em Fortuna de Minas): é ligada
     também ao IBGP, sem cadastro novo.
  2. Nomes como estão no plano de trabalho (sem sufixo "(Brumadinho)").
  3. "Progresso I e II" vira DUAS comunidades.
  4. "Familiares de Vítimas Fatais" não é cadastrada aqui — a que existe é ligada a todas as ATIs
     pelo `ligar_catalogo_por_ati`.

Tudo é ligado ao IBGP (`comunidade_instituicao` / `categoria_espaco_participativo_instituicao`).
Categoria com o mesmo nome de outra ATI ("Reunião de Comissão", "Atividades Externas") é
reaproveitada e ligada ao IBGP. Idempotente; `--dry-run` só lista.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from ati_camf.models import (categoria_espaco_participativo,
                             categoria_espaco_participativo_instituicao, instituicao)
from camf.models import comunidade, comunidade_instituicao

SIGLA = 'IBGP'
MUNICIPIO = 'Brumadinho'

CATEGORIAS = [
    'Atividades de Mobilização',
    'Atividades de Formação e Capacitação',
    'Atividades de Comunicação e Divulgação',
    'Atividades de Engajamento',
    'Reunião de Comissão',
    'Reunião de Atingidos',
    'Reunião de Conselho Local / Setor',
    'Reunião de Conselho Regional / Setor',
    'Reunião Instância Regional',
    'Atividades Externas',
    'IBGP Brumadinho',
]

# Comunidades que JÁ EXISTEM em outro município e são reaproveitadas (decisão 1).
REAPROVEITAR = {'Córrego de Areia'}

CONSELHOS = {
    '01': ['Bairro da Ponte', 'Casa Branca', 'Jangada', 'Jardim Casa Branca', 'Parque das Águas',
           'Recanto da Aldeia', 'Recanto do Vale', 'Parque da Andorinha', 'Córrego de Areia'],
    '02': ['Campinho', 'Carneiros', 'Córrego Ferreira', 'Gorduras', 'Marques', 'Palhano',
           'Piedade do Paraopeba', 'Samambaia', 'Suzano', "Reino do Kongo - Angola Kilombo do N'Gunga",
           'Bragas', 'Candeias', 'Grota (Piedade)', 'Grota Grande', 'Paulo Preto', 'Quintiliano'],
    '03': ['Quilombo Casinhas', 'Colégio', 'Quilombo Gomes', 'Quilombo Grota', 'Martins',
           'Quilombo Massangano', 'São José do Paraopeba', 'Quilombo Taquaraçu'],
    '04': ['Aranha', 'Coronel Eurico', 'Estiva', 'Vila do Pintinho', 'Córrego de Almas',
           'Quilombo Vargem da Lagoa', 'Melo Franco', 'Conceição do Itaguá'],
    '05': ['Dom Bosco', 'Grajaú', 'Pinheiro', 'Presidente', 'Residencial Bela Vista',
           'Retiro do Brumado', 'Sol Nascente', 'São Judas Tadeu', 'Jardim América'],
    '06': ['Águas Claras', 'Cachoeira', 'Eixo Quebrado', 'José Henriques', 'Soares'],
    '07': ['Centro', 'COHAB', 'Do Carmo', 'Ipiranga', 'Lourdes', 'Progresso I', 'Progresso II',
           'Santa Efigênia', 'Santo Antônio', 'Silva Prado', 'São Bento', 'São Conrado',
           'São Sebastião', 'Kilombu Família Bibiano'],
    '08': ['Aurora', 'Bela Vista', 'Jota', 'Planalto', 'Salgado Filho', 'Varjão'],
    '09': ['Quilombo Marinhos', 'Quilombo Ribeirão', 'Quilombo Rodrigues', 'Quilombo Sapé'],
    '10': ['Córrego do Feijão'],
    '11': ['Alberto Flores', 'Assentamento Pastorinhas', 'Córrego Fundo', 'Monte Cristo',
           'Parque da Cachoeira', 'Parque do Lago', 'Quilombo Sanhudo', 'Tejuco'],
    '12': ['Maricota', 'Ponte das Almorreimas'],
    '13': ['Toca de Cima', 'Comunidade Tradicional Ribeirinha Rua Amianto'],
}
COMUNIDADES = [nome for lista in CONSELHOS.values() for nome in lista]


class Command(BaseCommand):
    help = 'Cadastra e liga ao IBGP as 11 categorias e as 92 comunidades do plano de trabalho (24/11/2026).'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true', help='Só lista; não grava nada.')

    def handle(self, *args, **opts):
        seco = opts['dry_run']
        if len(set(COMUNIDADES)) != len(COMUNIDADES):
            raise CommandError('Comunidade repetida dentro da lista do IBGP.')
        inst = instituicao.objects.filter(nome__iexact=SIGLA).first()
        if inst is None:
            raise CommandError(f'Instituição "{SIGLA}" não encontrada.')

        cat_novas = cat_reuso = com_novas = com_reuso = 0
        with transaction.atomic():
            for nome in CATEGORIAS:
                cat = categoria_espaco_participativo.objects.filter(nome__iexact=nome).first()
                if cat is None:
                    cat_novas += 1
                    self.stdout.write(f'  categoria nova: {nome}')
                    if not seco:
                        cat = categoria_espaco_participativo.objects.create(nome=nome)
                else:
                    cat_reuso += 1
                    self.stdout.write(f'  categoria já existe, só liga ao IBGP: {cat.nome}')
                if cat is not None and not seco:
                    categoria_espaco_participativo_instituicao.objects.get_or_create(
                        categoria_espaco_participativo=cat, instituicao=inst)

            for nome in COMUNIDADES:
                if nome in REAPROVEITAR:
                    achadas = list(comunidade.objects.filter(nome=nome))
                    if len(achadas) != 1:
                        raise CommandError(f'Esperava 1 comunidade "{nome}" para reaproveitar, achei {len(achadas)}.')
                    com = achadas[0]
                    com_reuso += 1
                    self.stdout.write(f'  comunidade reaproveitada, só liga ao IBGP: {com}')
                else:
                    com = comunidade.objects.filter(nome=nome, municipio=MUNICIPIO).first()
                    if com is None:
                        com_novas += 1
                        if not seco:
                            com = comunidade.objects.create(nome=nome, municipio=MUNICIPIO, estado='MG')
                    else:
                        com_reuso += 1
                if com is not None and not seco:
                    comunidade_instituicao.objects.get_or_create(comunidade=com, instituicao=inst)
            if seco:
                transaction.set_rollback(True)

        verbo = 'Criaria' if seco else 'Pronto'
        self.stdout.write(self.style.SUCCESS(
            f'{verbo}: categorias {cat_novas} novas + {cat_reuso} já existentes; comunidades '
            f'{com_novas} novas + {com_reuso} já existentes — tudo ligado ao {SIGLA}.'))
