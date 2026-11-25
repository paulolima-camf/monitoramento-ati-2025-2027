# -*- coding: utf-8 -*-
"""Comunidades do Instituto Guaicuy (R4 e R5) — 25/11/2026.

Fonte: planilha "Comunidades_Guaicuy (1).xlsx" enviada pelo Guaicuy (110 comunidades: 24 na R4,
86 na R5). A lista está copiada aqui porque a planilha não vai para a VM.

Nomes repetidos em municípios diferentes (Aldeia Indígena Kaxixó, Campo Alegre, Porto das
Melancias, Porto Novo) levam o município entre parênteses — decisão do Paulo, 25/11: o envio de
espaço participativo casa a comunidade SÓ pelo nome, e nome ambíguo vira pendente. Mesmo padrão
da NACAB ("Sede (Papagaios)").

Casa pelo par (nome, município): o "Campo Alegre" de Esmeraldas (NACAB) não é reaproveitado.
Liga cada comunidade ao Guaicuy (`camf.comunidade_instituicao`). Idempotente; `--dry-run` só lista.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from ati_camf.models import instituicao
from camf.models import comunidade, comunidade_instituicao

SIGLA = 'Guaicuy'

# (nome como fica no sistema, município, região)
COMUNIDADES = [
    ('Aldeia Indígena Kaxixó (Pompéu)', 'Pompéu', 'R4'),
    ('Angueretá', 'Curvelo', 'R4'),
    ('Balneário Reino dos Lagos', 'Pompéu', 'R4'),
    ('Cachoeira do Choro', 'Curvelo', 'R4'),
    ('Campo Alegre (Pompéu)', 'Pompéu', 'R4'),
    ('Canto da Seriema', 'Pompéu', 'R4'),
    ('Chácaras/Fazendinhas do Paraopeba', 'Curvelo', 'R4'),
    ('Comunidade Recanto das Águas', 'Pompéu', 'R4'),
    ('Condomínio Ari Castelo Branco', 'Pompéu', 'R4'),
    ('Condomínio Recanto do Piau', 'Pompéu', 'R4'),
    ('Condomínio Santa Cecília', 'Pompéu', 'R4'),
    ('Condomínio São Marcos', 'Pompéu', 'R4'),
    ('Encontro das Águas', 'Curvelo', 'R4'),
    ('Fazendinhas Baú', 'Pompéu', 'R4'),
    ('Novilha Brava', 'Pompéu', 'R4'),
    ('P.A Chácara Chórius', 'Pompéu', 'R4'),
    ('P.A Queima-Fogo', 'Pompéu', 'R4'),
    ('Quilombo Saco Barreiro', 'Pompéu', 'R4'),
    ('Recanto da Sucupira', 'Pompéu', 'R4'),
    ('Recanto das Águas', 'Pompéu', 'R4'),
    ('Recanto do Funil', 'Pompéu', 'R4'),
    ('Recanto do Laranjo', 'Pompéu', 'R4'),
    ('Recanto dos Pássaros', 'Pompéu', 'R4'),
    ('Vista da Lagoa', 'Pompéu', 'R4'),
    ('Abaeté', 'Abaeté', 'R5'),
    ('Tronco', 'Felixlândia', 'R5'),
    ('Morada Nova de Minas', 'Morada Nova de Minas', 'R5'),
    ('Vau das Flores', 'Morada Nova de Minas', 'R5'),
    ('Morro da Povoação', 'Morada Nova de Minas', 'R5'),
    ('Porto São Vicente', 'Paineiras', 'R5'),
    ('Porto Indaiá de Baixo', 'Morada Nova de Minas', 'R5'),
    ('Traçadal', 'Morada Nova de Minas', 'R5'),
    ('Porto Indaiá de Cima', 'Morada Nova de Minas', 'R5'),
    ('Biquinhas', 'Biquinhas', 'R5'),
    ('Paineiras', 'Paineiras', 'R5'),
    ('Poções', 'Paineiras', 'R5'),
    ('Aldeia Indígena Kaxixó (Martinho Campos)', 'Martinho Campos', 'R5'),
    ('Felixlândia', 'Felixlândia', 'R5'),
    ('Ribeiro Manso', 'Felixlândia', 'R5'),
    ('La Poveda', 'Felixlândia', 'R5'),
    ('Quintas da Boa Vista', 'Felixlândia', 'R5'),
    ('Barra do Paraopeba', 'Felixlândia', 'R5'),
    ('Recanto do Peixe Vivo', 'Felixlândia', 'R5'),
    ('Condomínio Recanto da Siriema', 'Felixlândia', 'R5'),
    ('Náutico do Tucunaré', 'Felixlândia', 'R5'),
    ('Praia Nova', 'Felixlândia', 'R5'),
    ('Lago dos Cisnes', 'Felixlândia', 'R5'),
    ('Estância das Garças', 'Felixlândia', 'R5'),
    ('Condomínio Wenceslau', 'Felixlândia', 'R5'),
    ('Lagoa do Meio', 'Felixlândia', 'R5'),
    ('São José do Buriti', 'Felixlândia', 'R5'),
    ('Ilha do Mangabal', 'Felixlândia', 'R5'),
    ('Campina Grande', 'Felixlândia', 'R5'),
    ('Três Marias', 'Três Marias', 'R5'),
    ('Forquilha do Cabral', 'Três Marias', 'R5'),
    ('Morada dos Peixes', 'São Gonçalo do Abaeté', 'R5'),
    ('Pontal do Abaeté', 'São Gonçalo do Abaeté', 'R5'),
    ('Porto das Melancias (Morada Nova de Minas)', 'Morada Nova de Minas', 'R5'),
    ('Recanto da Lagoa (Grota do Urubu)', 'Felixlândia', 'R5'),
    ('Veredas', 'Abaeté', 'R5'),
    ('Vila Jataí', 'Abaeté', 'R5'),
    ('Quintas do Abaeté', 'Abaeté', 'R5'),
    ('Riacho de Areia', 'Abaeté', 'R5'),
    ('Praia Mar de Minas', 'Três Marias', 'R5'),
    ('Aldeia', 'Abaeté', 'R5'),
    ('Balneário Mangaba', 'Abaeté', 'R5'),
    ('Beira Rio', 'São Gonçalo do Abaeté', 'R5'),
    ('Buritizinho', 'Felixlândia', 'R5'),
    ('Faveira', 'Felixlândia', 'R5'),
    ('São Geraldo do Salto', 'Felixlândia', 'R5'),
    ('Saco fechado / Vovó Arlinda', 'Abaeté', 'R5'),
    ('Paraíso', 'Felixlândia', 'R5'),
    ('Ribeirão das Almas', 'Felixlândia', 'R5'),
    ('Riacho Fundo', 'Felixlândia', 'R5'),
    ('Várzea do Buriti', 'Felixlândia', 'R5'),
    ('Vila Albana', 'São Gonçalo do Abaeté', 'R5'),
    ('Cacimbas', 'Morada Nova de Minas', 'R5'),
    ('Barra do Rio de Janeiro', 'Três Marias', 'R5'),
    ('Silga', 'Três Marias', 'R5'),
    ('Porto do Pontal', 'Três Marias', 'R5'),
    ('Aldeia dos Dourados', 'Três Marias', 'R5'),
    ('Ilha da Merenda', 'Três Marias', 'R5'),
    ('Escadinha', 'Três Marias', 'R5'),
    ('Barra do Espírito Santo', 'Três Marias', 'R5'),
    ('Morrinhos', 'Três Marias', 'R5'),
    ('Frei Orlando', 'Morada Nova de Minas', 'R5'),
    ('Village do Lago', 'Felixlândia', 'R5'),
    ('Riachão', 'Felixlândia', 'R5'),
    ('Escarpas do Indaiá', 'Morada Nova de Minas', 'R5'),
    ('Aldeias', 'Abaeté', 'R5'),
    ('Flores', 'Felixlândia', 'R5'),
    ('Pontal da Capela', 'Abaeté', 'R5'),
    ('Patos do Abaeté', 'Abaeté', 'R5'),
    ('Campo Alegre (Morada Nova de Minas)', 'Morada Nova de Minas', 'R5'),
    ('Sucuriu de cima', 'Morada Nova de Minas', 'R5'),
    ('Sucuriú de Baixo / Cascalheiras', 'Morada Nova de Minas', 'R5'),
    ('Recanto do Tucunaré', 'Felixlândia', 'R5'),
    ('Ilha da Catuaba', 'Três Marias', 'R5'),
    ('Saco da Ponte', 'Felixlândia', 'R5'),
    ('Ilha da Silga', 'Três Marias', 'R5'),
    ('Ilha do Coló', 'Três Marias', 'R5'),
    ('Ilha das Barreiras', 'Três Marias', 'R5'),
    ('Ranchos Ribeirão Extrema/Jatobá', 'Morada Nova de Minas', 'R5'),
    ('Cachoeira grande', 'São Gonçalo do Abaeté', 'R5'),
    ('Lagoa Azul', 'Felixlândia', 'R5'),
    ('Condomínio Chico Roça', 'Felixlândia', 'R5'),
    ('Chácaras do Lago', 'Três Marias', 'R5'),
    ('Porto das Melancias (Três Marias)', 'Três Marias', 'R5'),
    ('Porto Novo (Três Marias)', 'Três Marias', 'R5'),
    ('Porto Novo (Morada Nova de Minas)', 'Morada Nova de Minas', 'R5'),
]


class Command(BaseCommand):
    help = 'Cadastra e liga ao Guaicuy as 110 comunidades da planilha do Guaicuy (25/11/2026).'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true', help='Só lista; não grava nada.')

    def handle(self, *args, **opts):
        seco = opts['dry_run']
        inst = instituicao.objects.filter(nome__iexact=SIGLA).first()
        if inst is None:
            raise CommandError(f'Instituição "{SIGLA}" não encontrada.')
        novas = existentes = ligadas = 0
        with transaction.atomic():
            for nome, municipio, _regiao in COMUNIDADES:
                com = comunidade.objects.filter(nome__iexact=nome, municipio__iexact=municipio).first()
                if com is None:
                    novas += 1
                    if not seco:
                        com = comunidade.objects.create(nome=nome, municipio=municipio, estado='MG')
                else:
                    existentes += 1
                    self.stdout.write(f'  já existe: {com.nome} ({com.municipio})')
                if com is not None and not seco:
                    _, criada = comunidade_instituicao.objects.get_or_create(
                        comunidade=com, instituicao=inst)
                    ligadas += criada
        if seco:
            self.stdout.write(self.style.SUCCESS(
                f'Dry-run: criaria {novas} comunidades; {existentes} já existem. Nada gravado.'))
        else:
            self.stdout.write(self.style.SUCCESS(
                f'Pronto: {novas} comunidades criadas, {existentes} já existiam, '
                f'{ligadas} ligações novas ao Guaicuy.'))
