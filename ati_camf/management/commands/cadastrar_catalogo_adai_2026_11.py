# -*- coding: utf-8 -*-
"""Cadastra o catálogo da ADAI (R2) pedido em 23-24/11/2026: as 9 categorias de espaço
participativo do plano de trabalho dela e as 145 comunidades da planilha "Comunidade R2.xlsx".

Só catálogo — sem dado pessoal. Idempotente: rodar duas vezes não duplica nada.

    python manage.py cadastrar_catalogo_adai_2026_11 --dry-run   # confere e lista, não grava
    python manage.py cadastrar_catalogo_adai_2026_11             # grava

Decisões (Paulo, 24/11/2026):
- As categorias entram no catálogo GERAL (hoje não há categoria por ATI). Reestruturar para
  categoria por ATI é demanda futura — ver demandas.md.
- Travessão (–) e apóstrofo curvo (’) dos nomes viraram hífen e apóstrofo comuns, para a ATI
  conseguir digitar o nome igual no envio.
- "Familiares de Vítimas Fatais" veio sem município; entra com município "Região 2".

Trava: o envio acha a comunidade só pelo NOME (`portal/espaco_servico.py`). Se um nome desta lista
já existir no catálogo em OUTRO município, o espaço poderia ser ligado à comunidade errada — então o
comando para antes de gravar qualquer coisa e lista os conflitos.
"""
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from ati_camf.models import categoria_espaco_participativo
from camf.models import comunidade

CATEGORIAS = [
    'Reunião da Instância Regional do Sistema de Participação',
    'Reuniões Instâncias locais do Sistema de Participação',
    'Reunião instância do Sistema de Participação - Povos e Comunidades Tradicionais',
    'Reuniões Instâncias locais (conselhos e setores)',
    'Reuniões Instâncias Regionais (conselhos e setores)',
    'Formação',
    'Visitas Técnicas',
    'Troca de Saberes',
    'Reunião com Atores externos',
    # Criadas em produção depois da carga de 24/11; confirmadas pelo Paulo como da ADAI (24/11 noite).
    'Roda de Diálogo',
    'Espaços Entidade Gestora (logística)',
]

# (nome, município) — "Comunidade R2.xlsx", enviada pela ADAI em 23/11/2026
COMUNIDADES = [
    ('Alto Boa Vista', 'Betim'),
    ('Assentamento 02 de Julho', 'Betim'),
    ('C. H. Dicalino de Cabral', 'Betim'),
    ('Casa de Pai Benedito', 'Betim'),
    ('Casa de Umbanda Pai José de Angola', 'Betim'),
    ('Centro Cultural Afro Brasileiro Ilê Asé Olodum', 'Betim'),
    ('Centro Espírita Nossa Senhora do Rosário', 'Betim'),
    ('Charneca', 'Betim'),
    ('Colônia Santa Isabel', 'Betim'),
    ('Fernão Dias 2a Seção', 'Betim'),
    ('Flores e Floresta', 'Betim'),
    ('Furtado/Vale Verde', 'Betim'),
    ('Guarda de Congo Nossa Senhora do Rosário de Betim', 'Betim'),
    ('Ilê Axé Bàbá Odearoomi', 'Betim'),
    ('Jardim Paulista', 'Betim'),
    ('Limas', 'Betim'),
    ('Monte Calvário', 'Betim'),
    ('Paquetá', 'Betim'),
    ('Reinado de Nossa Senhora do Rosário da Colônia Santa Isabel', 'Betim'),
    ('São Jorge', 'Betim'),
    ('São José', 'Betim'),
    ('São Marcos', 'Betim'),
    ('São Salvador I', 'Betim'),
    ('São Salvador II', 'Betim'),
    ('Templo Cigano São Sebastião e Santa Bárbara', 'Betim'),
    ('Templo de Umbanda Luz dos Orixás', 'Betim'),
    ('Tenda Cigana Guerreiros de Ogum', 'Betim'),
    ('Tenda de Preto Velho Luz de Aruanda', 'Betim'),
    ('Tenda Umbandista Nossa Senhora da Conceição', 'Betim'),
    ('Terreiro Caminhos de Ogum/ Nzo Mona Jindanji', 'Betim'),
    ('Vila Cruzeiro', 'Betim'),
    ('Vila Machadinho', 'Betim'),
    ('Vila Navegantes', 'Betim'),
    ('Vila Nova', 'Betim'),
    ('Vila Rica', 'Betim'),
    ('Vila Sol Nascente', 'Betim'),
    ('Ylê Axé Orixá Xangô', 'Betim'),
    ('Bervely - Seção 1', 'Igarapé'),
    ('Bervely - Seção 2', 'Igarapé'),
    ('Borba Gato', 'Igarapé'),
    ('Guarda de Congo de Nossa Senhora do Rosário do município de Igarapé', 'Igarapé'),
    ('Ilè Axé Palacio de Oxossi', 'Igarapé'),
    ('Jardim Ipiranga', 'Igarapé'),
    ('Nossa Senhora de Fátima I', 'Igarapé'),
    ('Nossa Senhora de Fátima II', 'Igarapé'),
    ('Reinado de Rosário de Maria', 'Igarapé'),
    ('Santa Ana I', 'Igarapé'),
    ('Santa Ana II', 'Igarapé'),
    ('Templo de Umbanda Cigana Xangô e Iemanjá', 'Igarapé'),
    ('Templo Sagrado Sansão de Fogo', 'Igarapé'),
    ('Bakise Mona Uakongo', 'Juatuba'),
    ('Centro Espírita Vovó Ana de Moçambique', 'Juatuba'),
    ('Cidade Satélite', 'Juatuba'),
    ('Colorado', 'Juatuba'),
    ('Comunidade Indígena Aranã', 'Juatuba'),
    ('Diamantina', 'Juatuba'),
    ('Eldorado', 'Juatuba'),
    ('Francelinos', 'Juatuba'),
    ('Guarda de Moçambique Nossa Senhora do Rosário de São Sebastião de Juatuba', 'Juatuba'),
    ('Ilê Axé Alá Tooloribi', 'Juatuba'),
    ('Ilê Axé Baba Jacunam Joei', 'Juatuba'),
    ('Ilê Axé Baba Odé Orum Omin', 'Juatuba'),
    ('Ilê Axé Iya Omi Oju Okan', 'Juatuba'),
    ('Ilê Olu Ayê', 'Juatuba'),
    ('Industrial Castelo Branco I', 'Juatuba'),
    ('Industrial Castelo Branco II', 'Juatuba'),
    ('Nova Esperança', 'Juatuba'),
    ('Nzo Atim Kaiango Ua Mukongo', 'Juatuba'),
    ('Nzo Atim Kilumin Uá Nzila', 'Juatuba'),
    ('Nzo Atim Ngunzo Ua Kaiaia', 'Juatuba'),
    ("Nzo Nguzu Menha N'dandalunda", 'Juatuba'),
    ('Oyá Izo Ojú Omí', 'Juatuba'),
    ('Ponte Nova', 'Juatuba'),
    ('Residencial Coqueiro Verde', 'Juatuba'),
    ('Samambaia (Juatuba)', 'Juatuba'),
    ('Santa Fé', 'Juatuba'),
    ('Sítio São Pedro', 'Juatuba'),
    ('Tenda de Umbanda São Jorge Guerreiro', 'Juatuba'),
    ('Terreiro Vovó Maria Conga', 'Juatuba'),
    ('Vargem Santo Antônio', 'Juatuba'),
    ('Veredas da Serra', 'Juatuba'),
    ('Bambuí', 'Mário Campos'),
    ('Bela Vista (MC)', 'Mário Campos'),
    ('Bom Jardim', 'Mário Campos'),
    ('Campo Belo', 'Mário Campos'),
    ('Campo Verde', 'Mário Campos'),
    ('Centro Espírita Aldeia de Canjira', 'Mário Campos'),
    ('Chácara Maria Antonieta', 'Mário Campos'),
    ('Estância Balneário', 'Mário Campos'),
    ('Funil (MC)', 'Mário Campos'),
    ('Jardim Primavera', 'Mário Campos'),
    ("N'zo Kissaba Kilembe Netos do Bate-Folhinha", 'Mário Campos'),
    ('Palmeiras', 'Mário Campos'),
    ('Quilombo Família Zé Pretinho', 'Mário Campos'),
    ('Reta 2', 'Mário Campos'),
    ('Reta do Jacaré', 'Mário Campos'),
    ('São Rafael', 'Mário Campos'),
    ('Tangará', 'Mário Campos'),
    ('Vila da Serra', 'Mário Campos'),
    ('Vila das Amoreiras', 'Mário Campos'),
    ('Vila Eny', 'Mário Campos'),
    ('Vila Lourdes', 'Mário Campos'),
    ('Vila Mário Campos/Centro', 'Mário Campos'),
    ('Vila Ondina', 'Mário Campos'),
    ('Vila São Tarcísio', 'Mário Campos'),
    ('Vila Tânia', 'Mário Campos'),
    ('Bakise Bantu Kasanje', 'Mateus Leme'),
    ('Bakise Mona Ixi', 'Mateus Leme'),
    ('Guarda de Congo e Moçambique Nossa Senhora das Graças', 'Mateus Leme'),
    ('Guarda de Congo e Moçambique Nossa Senhora do Rosário de Azurita', 'Mateus Leme'),
    ('Nzo Nguzu Kukia', 'Mateus Leme'),
    ('Quilombo de Vó Maria', 'Mateus Leme'),
    ('Boa Esperança', 'São Joaquim de Bicas'),
    ('Campo do Além', 'São Joaquim de Bicas'),
    ('Centro (SJB)', 'São Joaquim de Bicas'),
    ("Centro Cultural Religioso e Afro Brasileiro Ilê D' Loyá", 'São Joaquim de Bicas'),
    ('Centro Espírita Mãe Maria Conga de Aruanda', 'São Joaquim de Bicas'),
    ('Chacreamento do Baú', 'São Joaquim de Bicas'),
    ('Condomínio Dallas', 'São Joaquim de Bicas'),
    ('Estância Paraopeba', 'São Joaquim de Bicas'),
    ('Estância Serra Negra', 'São Joaquim de Bicas'),
    ('Farofa', 'São Joaquim de Bicas'),
    ('Fernando Costa', 'São Joaquim de Bicas'),
    ('FHEMIG', 'São Joaquim de Bicas'),
    ('Flor de Minas', 'São Joaquim de Bicas'),
    ('Funil (SJB)', 'São Joaquim de Bicas'),
    ('Imperador', 'São Joaquim de Bicas'),
    ('Imperador da Mata', 'São Joaquim de Bicas'),
    ('Nazaré', 'São Joaquim de Bicas'),
    ('Nzo Nvula Kilumbu', 'São Joaquim de Bicas'),
    ('Paciência', 'São Joaquim de Bicas'),
    ('Pedra Branca', 'São Joaquim de Bicas'),
    ('Pompéu', 'São Joaquim de Bicas'),
    ('Primavera', 'São Joaquim de Bicas'),
    ('Residencial Casa Grande', 'São Joaquim de Bicas'),
    ('Santa Rita', 'São Joaquim de Bicas'),
    ('Santo Antônio (SJB)', 'São Joaquim de Bicas'),
    ('Serra Verde', 'São Joaquim de Bicas'),
    ('Tenda Cabocla Janaína', 'São Joaquim de Bicas'),
    ('Tereza Cristina', 'São Joaquim de Bicas'),
    ('Tijuca', 'São Joaquim de Bicas'),
    ('Tupanuara', 'São Joaquim de Bicas'),
    ('Vale do Sol I', 'São Joaquim de Bicas'),
    ('Vale do Sol II', 'São Joaquim de Bicas'),
    ('Familiares de Vítimas Fatais', 'Região 2'),
]


class Command(BaseCommand):
    help = 'Cadastra as 9 categorias e as 145 comunidades da ADAI (R2), 24/11/2026.'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true', help='Só confere e lista; não grava.')

    def handle(self, *args, **opts):
        dry = opts['dry_run']
        # "Familiares de Vítimas Fatais" é UMA só para todas as ATIs (município "Várias regiões",
        # 24/11/2026) — tratada pelo `ligar_catalogo_por_ati`, não por este comando.
        comunidades = [(n, m) for n, m in COMUNIDADES if n != 'Familiares de Vítimas Fatais']
        conflitos = []
        for nome, municipio in comunidades:
            for c in comunidade.objects.filter(nome=nome).exclude(municipio=municipio):
                conflitos.append(f'{nome} ({municipio}) — já existe em {c.municipio} (id {c.id})')
        if conflitos:
            raise CommandError('Nome de comunidade repetido em outro município — nada foi gravado:'
                               + ''.join('\n  ' + c for c in conflitos))

        novas_cat = [n for n in CATEGORIAS if not categoria_espaco_participativo.objects.filter(nome=n).exists()]
        novas_com = [(n, m) for n, m in comunidades
                     if not comunidade.objects.filter(nome=n, municipio=m).exists()]
        self.stdout.write(f'Categorias: {len(novas_cat)} novas, {len(CATEGORIAS) - len(novas_cat)} já existiam.')
        self.stdout.write(f'Comunidades: {len(novas_com)} novas, {len(comunidades) - len(novas_com)} já existiam.')
        if dry:
            for n in novas_cat:
                self.stdout.write(f'  criaria categoria: {n}')
            for n, m in novas_com:
                self.stdout.write(f'  criaria comunidade: {n} ({m})')
            self.stdout.write('Dry-run: nada gravado.')
            return
        with transaction.atomic():
            for n in novas_cat:
                categoria_espaco_participativo.objects.create(nome=n)
            for n, m in novas_com:
                comunidade.objects.create(nome=n, municipio=m, estado='MG')
            # Liga tudo à ADAI (catálogo por ATI, 24/11/2026).
            from ati_camf.models import categoria_espaco_participativo_instituicao, instituicao
            from camf.models import comunidade_instituicao
            inst = instituicao.objects.get(nome__iexact='ADAI')
            for n in CATEGORIAS:
                categoria_espaco_participativo_instituicao.objects.get_or_create(
                    categoria_espaco_participativo=categoria_espaco_participativo.objects.get(nome=n), instituicao=inst)
            for n, m in comunidades:
                comunidade_instituicao.objects.get_or_create(
                    comunidade=comunidade.objects.get(nome=n, municipio=m), instituicao=inst)
        self.stdout.write(self.style.SUCCESS(
            f'Pronto: {len(novas_cat)} categorias e {len(novas_com)} comunidades criadas.'))
