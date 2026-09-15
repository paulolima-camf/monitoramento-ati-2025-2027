# -*- coding: utf-8 -*-
"""Garante que os planos de trabalho estejam cadastrados como devem, com os ids certos.

POR QUE ISTO EXISTE
-------------------
O **id do plano vai IMPRESSO** no documento que cada ATI recebe. Se o id divergir entre o banco
local (de onde o pacote é gerado) e a produção (onde a ATI vai carregar), ela monta o script
inteiro apontando para o plano errado — e, se o plano errado for da mesma instituição, o
carregamento é ACEITO.

Em 15/09/2026 o Guaicuy passou de 2 para 4 planos, e os dois novos foram criados à mão no admin de
produção. Este comando existe para que isso não precise ser feito à mão outra vez: ele é
idempotente e pode ser rodado em qualquer ambiente para deixar os planos iguais aos que a
documentação das ATIs declara.

O QUE ELE FAZ, E O QUE NÃO FAZ
------------------------------
FAZ:
  · cria os 4 planos do Guaicuy com id fixo, se faltarem;
  · corrige nome, tipo e região deles, se estiverem diferentes;
  · preenche `regiao` de QUALQUER plano que esteja com ela nula, pelas mesmas duas regras da
    migration `ati_camf.0005`: ATI de região única sai de `instituicao_regiao`; ATI de mais de uma
    região sai do código entre parênteses no nome (`(R4)`).

NÃO FAZ, de propósito:
  · **não toca em `valor_contratado` de plano que já existe.** Quando os valores por região do
    Termo forem preenchidos, rodar este comando de novo não pode apagá-los. Plano criado agora
    nasce com 0,00, que é visivelmente "falta preencher" — diferente de um valor somado, que
    parece correto e ninguém volta para conferir;
  · não apaga plano nenhum;
  · não mexe nos planos das outras três ATIs além da coluna `regiao`. O nome delas é o que a
    CAMF cadastrou, e não cabe a este comando reescrever.

USO
---
    manage.py seed_planos --dry-run    # mostra o que faria, sem escrever
    manage.py seed_planos
"""
import re

from django.core.management.base import BaseCommand
from django.db import transaction

from ati_camf.models import instituicao, instituicao_regiao, plano, regiao

# (id, instituição, tipo_plano, nome, código da região)
#
# Os ids são FIXOS e foram confirmados no admin de produção em 15/09/2026. Os 6 e 7 já existiam
# como "(R4/R5)" e passaram a ser os de R4; 12 e 13 nasceram para R5.
PLANOS_GUAICUY = [
    (6,  'Guaicuy', 'anexo_i1',               'Anexo I.1 - Guaicuy (R4) 2025-2027',              'R4'),
    (7,  'Guaicuy', 'participacao_informada', 'Participação Informada - Guaicuy (R4) 2025-2027', 'R4'),
    (12, 'Guaicuy', 'anexo_i1',               'Anexo I.1 - Guaicuy (R5) 2025-2027',              'R5'),
    (13, 'Guaicuy', 'participacao_informada', 'Participação Informada - Guaicuy (R5) 2025-2027', 'R5'),
]

PADRAO_CODIGO = re.compile(r'\((R\d)\)')


class Command(BaseCommand):
    help = 'Garante os planos do Guaicuy com os ids certos e preenche plano.regiao onde faltar.'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true',
                            help='Mostra o que seria feito, sem gravar nada.')

    def handle(self, *args, **opts):
        seco = opts['dry_run']
        if seco:
            self.stdout.write(self.style.WARNING('--dry-run: nada será gravado\n'))

        por_codigo = {r.codigo: r for r in regiao.objects.all()}
        acoes = []

        with transaction.atomic():
            # ---------------------------------------------- 1. os 4 planos do Guaicuy
            for pid, inst_nome, tipo, nome, cod_regiao in PLANOS_GUAICUY:
                inst = instituicao.objects.filter(nome__iexact=inst_nome).first()
                if inst is None:
                    self.stderr.write(f'instituição "{inst_nome}" não existe — nada a fazer')
                    continue
                reg = por_codigo.get(cod_regiao)
                if reg is None:
                    self.stderr.write(f'região "{cod_regiao}" não existe no catálogo')
                    continue

                p = plano.objects.filter(id=pid).first()
                if p is None:
                    acoes.append(f'CRIA   plano {pid}: {nome}  [{cod_regiao}]  valor 0,00')
                    if not seco:
                        plano.objects.create(id=pid, instituicao=inst, tipo_plano=tipo,
                                             nome=nome, regiao=reg, valor_contratado=0)
                    continue

                # já existe: confere que é de quem se espera antes de editar
                if p.instituicao_id != inst.id:
                    self.stderr.write(
                        f'⚠️  plano {pid} é da instituição "{p.instituicao}", não de "{inst_nome}". '
                        f'NÃO alterado — confira antes de rodar de novo.')
                    continue

                mudancas = {}
                if p.nome != nome:
                    mudancas['nome'] = f'"{p.nome}" -> "{nome}"'
                    p.nome = nome
                if p.tipo_plano != tipo:
                    mudancas['tipo_plano'] = f'{p.tipo_plano} -> {tipo}'
                    p.tipo_plano = tipo
                if p.regiao_id != reg.id:
                    mudancas['regiao'] = f'{p.regiao.codigo if p.regiao else "nula"} -> {cod_regiao}'
                    p.regiao = reg

                if mudancas:
                    detalhe = ' · '.join(f'{k}: {v}' for k, v in mudancas.items())
                    acoes.append(f'AJUSTA plano {pid}: {detalhe}')
                    if not seco:
                        # `valor_contratado` fica FORA do update_fields de propósito
                        p.save(update_fields=list(mudancas) + ['dt_atualizacao'])
                else:
                    self.stdout.write(f'  ok     plano {pid}: {nome}')

            # ---------------------------------------------- 2. regiao nula em qualquer plano
            for p in plano.objects.filter(regiao__isnull=True):
                regioes = list(instituicao_regiao.objects
                               .filter(instituicao_id=p.instituicao_id, dt_fim__isnull=True)
                               .values_list('regiao_id', flat=True).distinct())
                escolhida = None
                if len(regioes) == 1:
                    escolhida = regioes[0]
                else:
                    achado = PADRAO_CODIGO.search(p.nome or '')
                    cand = por_codigo.get(achado.group(1)).id if achado and achado.group(1) in por_codigo else None
                    escolhida = cand if cand in regioes else None

                if escolhida is None:
                    self.stderr.write(
                        f'⚠️  plano {p.id} ("{p.nome}") ficou SEM região: a instituição atende '
                        f'{len(regioes)} regiões e o nome não traz "(R4)"/"(R5)". Preencha no admin '
                        f'— sem região, a trava que recusa atividade na região errada não vale '
                        f'para este plano.')
                    continue
                cod = next((c for c, r in por_codigo.items() if r.id == escolhida), escolhida)
                acoes.append(f'REGIÃO plano {p.id} ("{p.nome}") -> {cod}')
                if not seco:
                    p.regiao_id = escolhida
                    p.save(update_fields=['regiao', 'dt_atualizacao'])

            if seco:
                transaction.set_rollback(True)

        self.stdout.write('')
        if acoes:
            for a in acoes:
                self.stdout.write('  ' + a)
        else:
            self.stdout.write('  nada a fazer — os planos já estão como devem')

        # ---------------------------------------------- o retrato final, que é o que interessa
        self.stdout.write('')
        self.stdout.write('=== planos no banco')
        sem_regiao = 0
        for p in plano.objects.select_related('instituicao', 'regiao').order_by('id'):
            cod = p.regiao.codigo if p.regiao else 'NULA'
            if not p.regiao:
                sem_regiao += 1
            self.stdout.write(f'  id={p.id:<3} {p.instituicao.nome:<9} {cod:<5} '
                              f'{p.valor_contratado:>15,.2f}  {p.nome}')
        if sem_regiao:
            self.stderr.write(f'\n{sem_regiao} plano(s) sem região — ver os avisos acima.')
        else:
            self.stdout.write(self.style.SUCCESS('\nTodos os planos têm região.'))
