# -*- coding: utf-8 -*-
"""Exportação da folha de pagamento para o financeiro (Banco -> Excel), 09/10/2026.

Valida o mapeamento de `funcionario_pagamento` + `funcionario` + `funcionario_cargo` para as
38 colunas da aba `folha_pagamento_funcionario`, principalmente o formato AAAA-NN de
semestre/trimestre/mes (que o analista usava) e o join do cargo por (funcionario, ano, mes).
"""
from decimal import Decimal

from ati_camf.models import cargo_padrao, tipo_demissao
from ati_orc.models import funcionario
from ati_acomp.models import funcionario_cargo, funcionario_pagamento
from ati_camf.management.commands.exportar_folha_pagamento import (
    COLUNAS, _periodo, linhas_folha_pagamento)

from .base import CenarioPortal


class ExportarFolha(CenarioPortal):

    def test_periodo_formato_aaaa_nn(self):
        self.assertEqual(_periodo(2024, 1), ('2024-01', '2024-01', '2024-01'))
        self.assertEqual(_periodo(2024, 6), ('2024-01', '2024-02', '2024-06'))
        self.assertEqual(_periodo(2024, 7), ('2024-02', '2024-03', '2024-07'))
        self.assertEqual(_periodo(2024, 12), ('2024-02', '2024-04', '2024-12'))

    def test_linha_mapeia_todos_os_campos(self):
        from ati_camf.models import cbo, classificacao_rh
        cp = cargo_padrao.objects.create(nome='Técnico')
        f = funcionario.objects.create(id=2000901, instituicao=self.nacab, identificador='F-901',
                                       dt_contratacao='2022-05-02')
        funcionario_cargo.objects.create(
            funcionario=f, ano=2024, mes=6, carga_horaria=220, cargo='Analista Pleno',
            cargo_padrao=cp, cbo=cbo.objects.create(cbo='111105', nome='Analista'),
            perc_atuacao_acordo=Decimal('100'),
            classificacao_rh=classificacao_rh.objects.create(nome='Fim'))
        funcionario_pagamento.objects.create(
            funcionario=f, ano=2024, mes=6, indica_apropriacao_atividade=True,
            total_proventos_bruto=Decimal('7672.75'), total_custo_rh=Decimal('12070.35'))

        colunas, linhas = linhas_folha_pagamento()
        self.assertEqual(colunas, COLUNAS)
        self.assertEqual(len(linhas), 1)
        linha = dict(zip(colunas, linhas[0]))
        self.assertEqual(linha['ati_id'], self.nacab.id)
        self.assertEqual(linha['ati'], 'NACAB')
        self.assertEqual(linha['funcionario'], 'F-901')
        self.assertEqual(linha['cargo_ati'], 'Analista Pleno')
        self.assertEqual(linha['cargo_camf'], 'Técnico')
        self.assertEqual(linha['carga_horaria'], 220)
        self.assertEqual(linha['semestre'], '2024-01')
        self.assertEqual(linha['trimestre'], '2024-02')
        self.assertEqual(linha['mes'], '2024-06')
        self.assertEqual(linha['indica_apropriacao_atividade'], True)
        self.assertEqual(linha['total_proventos_bruto'], Decimal('7672.75'))
        # as 3 dif_ saem em branco (fórmula ainda não definida)
        self.assertIsNone(linha['dif_rescisao'])
        self.assertIsNone(linha['dif_total_custo_rh'])
        self.assertIsNone(linha['dif_total_pago'])

    def test_sem_cargo_no_mes_deixa_cargo_em_branco(self):
        """Pagamento num mês sem linha de cargo correspondente não quebra — cargo vem vazio."""
        f = funcionario.objects.create(id=2000902, instituicao=self.nacab, identificador='F-902')
        funcionario_pagamento.objects.create(funcionario=f, ano=2024, mes=9,
                                             indica_apropriacao_atividade=False)
        colunas, linhas = linhas_folha_pagamento()
        linha = dict(zip(colunas, linhas[0]))
        self.assertIsNone(linha['cargo_ati'])
        self.assertIsNone(linha['cargo_camf'])
        self.assertIsNone(linha['carga_horaria'])
        self.assertEqual(linha['mes'], '2024-09')
