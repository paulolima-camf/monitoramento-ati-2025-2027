# -*- coding: utf-8 -*-
"""Apaga o planejamento (`ati_orc`) que as ATIs enviaram — menos meta e atividade — para que elas
reenviem do zero.

Pedido do Paulo (27/10/2026): os dados de orçamento de NACAB, Guaicuy, ADAI e IBGP em produção
estão errados; tirar do banco o `ati_orc` das ATIs, apagando só as LINHAS (as tabelas ficam).
*"As únicas tabelas de ORC que não devem cair são Planos, Metas e Atividades."*

    python manage.py limpar_dados_atis                       # simula: apaga e desfaz, mostra a contagem
    python manage.py limpar_dados_atis --ati NACAB           # só uma ATI
    python manage.py limpar_dados_atis --aplicar             # apaga de verdade

O QUE SAI (só das ATIs com bloco de ID — ver `ati_camf/blocos.py`)
------------------------------------------------------------------
- `ati_orc`: funcionario, funcionario_custo, rateio_planejado, planejamento_atividade,
  orcamento_rubrica, orcamento_atividade, detalhe_atividade (+ _rubrica e, em CASCADE,
  _comunidade e _grupo_social), indicador_atividade, produto_atividade.
- Do `ati_acomp`, o que aponta por PROTECT para `funcionario` e não sobrevive sem ele:
  timesheet, funcionario_pagamento, funcionario_pagamento_detalhe, funcionario_cargo.

O QUE FICA
----------
plano, meta, atividade — e, por pendurarem só nelas, lancamento, espaco_participativo e os
vínculos da CAMF (evento, avaliação, relatório de entrega). Também ficam plano_parcela,
conta_bancaria, fornecedor, indicador e produto (catálogos globais, o Paulo popula à mão) e
todos os catálogos.

COMO A SIMULAÇÃO FUNCIONA
-------------------------
Sem --aplicar o comando executa os DELETEs de verdade dentro de uma transação e a desfaz no fim.
Assim a simulação prova que nenhuma FK PROTECT trava a limpeza — se travar, falha igual falharia
com --aplicar, e nada é gravado. Com --aplicar em produção (DEBUG=False) também é preciso
--forcar-em-producao (ver `_guarda_producao.py`). Faça backup antes.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from ati_camf.blocos import BLOCOS, bloco_da
from ati_camf.management.commands._guarda_producao import (
    argumento_forcar, exigir_ambiente_de_desenvolvimento,
)
from ati_camf.models import instituicao
from ati_orc.models import (
    atividade, detalhe_atividade, detalhe_atividade_rubrica, funcionario, funcionario_custo,
    indicador_atividade, meta, orcamento_atividade, orcamento_rubrica, planejamento_atividade,
    produto_atividade, rateio_planejado,
)
from ati_acomp.models import (
    funcionario_cargo, funcionario_pagamento, funcionario_pagamento_detalhe, timesheet,
)


class _Desfazer(Exception):
    """Levantada no fim da simulação para o transaction.atomic desfazer tudo."""


class Command(BaseCommand):
    help = "Apaga o ati_orc das ATIs, menos plano, meta e atividade. Sem --aplicar, só simula."

    def add_arguments(self, parser):
        argumento_forcar(parser)
        parser.add_argument('--aplicar', action='store_true', help='Apaga de verdade. Sem isto, simula e desfaz.')
        parser.add_argument('--ati', choices=sorted(BLOCOS), help='Limita a uma ATI. Padrão: as quatro.')

    def handle(self, *args, **opts):
        aplicar = opts['aplicar']
        if aplicar:
            exigir_ambiente_de_desenvolvimento(self, opts, 'apaga o orçamento e o RH planejado das ATIs')

        atis = [i for i in instituicao.objects.all() if bloco_da(i)]
        if opts['ati']:
            atis = [i for i in atis if i.nome.strip().upper() == opts['ati']]
        if not atis:
            raise CommandError('Nenhuma instituição com bloco de ID encontrada.')

        banco = connection.settings_dict
        self.stdout.write(f"Banco: {banco['NAME']} @ {banco['HOST'] or 'localhost'}:{banco['PORT']} — "
                          f"{'APAGANDO' if aplicar else 'SIMULANDO (nada será gravado)'}")
        self.stdout.write('ATIs: ' + ', '.join(i.nome for i in atis) + '\n')

        antes = self._preservadas(atis)
        try:
            with transaction.atomic():
                for inst in atis:
                    self._limpar(inst)
                depois = self._preservadas(atis)
                if depois != antes:
                    raise CommandError(f'plano/meta/atividade mudaram ({antes} → {depois}). Nada foi gravado.')
                if not aplicar:
                    raise _Desfazer
        except _Desfazer:
            self.stdout.write(f'plano/meta/atividade intactos: {antes}')
            self.stdout.write(self.style.WARNING('\nSimulação: tudo desfeito. Para apagar, repita com --aplicar.'))
            return
        self.stdout.write(f'plano/meta/atividade intactos: {antes}')
        self.stdout.write(self.style.SUCCESS('\nApagado e gravado.'))

    @staticmethod
    def _preservadas(atis):
        return {
            'meta': meta.objects.filter(plano__instituicao__in=atis).count(),
            'atividade': atividade.objects.filter(plano__instituicao__in=atis).count(),
        }

    def _limpar(self, inst):
        # IDs fixados antes de qualquer delete: filtro por travessia (atividade__in=...) é
        # reavaliado a cada uso e devolve vazio depois que o alvo do meio some — a linha ficaria
        # órfã em vez de sair (aprendido no limpar_seed_demo).
        ativs = list(atividade.objects.filter(plano__instituicao=inst).values_list('id', flat=True))
        funcs = list(funcionario.objects.filter(instituicao=inst).values_list('id', flat=True))
        detalhes = list(detalhe_atividade.objects.filter(atividade__in=ativs).values_list('id', flat=True))

        # Das folhas para a raiz, respeitando as FKs PROTECT.
        etapas = [
            ('timesheet', timesheet.objects.filter(funcionario__in=funcs)),
            ('funcionario_pagamento_detalhe', funcionario_pagamento_detalhe.objects.filter(funcionario__in=funcs)),
            ('funcionario_pagamento', funcionario_pagamento.objects.filter(funcionario__in=funcs)),
            ('funcionario_cargo', funcionario_cargo.objects.filter(funcionario__in=funcs)),
            ('planejamento_atividade', planejamento_atividade.objects.filter(atividade__in=ativs)),
            ('planejamento_atividade (por funcionário)', planejamento_atividade.objects.filter(funcionario__in=funcs)),
            ('orcamento_atividade', orcamento_atividade.objects.filter(atividade__in=ativs)),
            ('orcamento_rubrica', orcamento_rubrica.objects.filter(plano__instituicao=inst)),
            ('rateio_planejado', rateio_planejado.objects.filter(funcionario__in=funcs)),
            ('rateio_planejado (por plano)', rateio_planejado.objects.filter(plano__instituicao=inst)),
            ('funcionario_custo', funcionario_custo.objects.filter(funcionario__in=funcs)),
            ('detalhe_atividade_rubrica', detalhe_atividade_rubrica.objects.filter(detalhe_atividade__in=detalhes)),
            ('detalhe_atividade', detalhe_atividade.objects.filter(id__in=detalhes)),
            ('indicador_atividade', indicador_atividade.objects.filter(atividade__in=ativs)),
            ('produto_atividade', produto_atividade.objects.filter(atividade__in=ativs)),
            ('funcionario', funcionario.objects.filter(id__in=funcs)),
        ]

        self.stdout.write(self.style.MIGRATE_HEADING(inst.nome))
        total = 0
        for nome, qs in etapas:
            n, por_model = qs.delete()
            if not n:
                continue
            total += n
            # `delete()` devolve também o que caiu em CASCADE — mostrado para não sumir calado.
            proprio = nome.split(' ')[0]
            extras = {k.split('.')[-1]: v for k, v in por_model.items() if v and k.split('.')[-1] != proprio}
            self.stdout.write(f'  {nome:42s} {n - sum(extras.values()):7d}')
            for k, v in extras.items():
                self.stdout.write(f'    + cascata {k:32s} {v:7d}')
        self.stdout.write(f'  {"total":42s} {total:7d}\n')
