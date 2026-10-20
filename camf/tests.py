# -*- coding: utf-8 -*-
from datetime import date

from django.test import TestCase

from camf import catalogo_datas as cat
from camf.models import meta_padrao_monitoramento, meta_prazo


class JanelaCicloLongo(TestCase):
    """prazos_do_mes (13/10/2026) — quando o intervalo até a entrega anterior é maior que um
    trimestre (GAP_CICLO_LONGO), a janela abre logo depois da entrega anterior, sem esperar o
    início do trimestre da nova entrega (achado do João: meta 4/PI-6 tinham um "buraco" de meses
    sem aparecer em lugar nenhum). Cadência trimestral normal não muda."""

    @classmethod
    def setUpTestData(cls):
        cls.meta = meta_padrao_monitoramento.objects.create(
            grupo_plano_trabalho='padrao', codigo='4t', descricao='Ciclo longo (teste)',
            produto_principal='x', peso=1)
        meta_prazo.objects.create(meta_padrao_monitoramento=cls.meta, n_entrega=1, data_prevista='2026-06-30')
        meta_prazo.objects.create(meta_padrao_monitoramento=cls.meta, n_entrega=2, data_prevista='2026-12-31')

    def _meses_com_a_meta(self):
        return {(a, m) for a in (2025, 2026, 2027) for m in range(1, 13)
                if any(p.meta_padrao_monitoramento_id == self.meta.id
                      for p in cat.prazos_do_mes(a, m, 'padrao'))}

    def test_buraco_fechado_ate_mes_seguinte_a_entrega_anterior(self):
        meses = self._meses_com_a_meta()
        # entrega 1 (30/06, 1ª da meta): janela é o trimestre inteiro, abr-jun (comportamento já
        # existente, sem entrega anterior pra ancorar).
        self.assertIn((2026, 4), meses)
        self.assertIn((2026, 6), meses)
        # entrega 2 (31/12): o buraco jul-set, que ANTES ficava fora (janela só abriria em
        # out/26), agora é coberto a partir do mês seguinte à entrega anterior (julho).
        self.assertIn((2026, 7), meses)    # fechado pelo ajuste — antes ficava fora
        self.assertIn((2026, 8), meses)
        self.assertIn((2026, 9), meses)
        self.assertIn((2026, 10), meses)
        self.assertIn((2026, 12), meses)   # mês da própria entrega
        self.assertNotIn((2026, 3), meses)   # antes da janela de qualquer entrega
        self.assertNotIn((2027, 1), meses)   # depois da última entrega, fora

    def test_cadencia_trimestral_normal_nao_muda(self):
        meta2 = meta_padrao_monitoramento.objects.create(
            grupo_plano_trabalho='padrao', codigo='4u', descricao='Cadência normal (teste)',
            produto_principal='x', peso=1)
        meta_prazo.objects.create(meta_padrao_monitoramento=meta2, n_entrega=1, data_prevista='2026-03-31')
        meta_prazo.objects.create(meta_padrao_monitoramento=meta2, n_entrega=2, data_prevista='2026-06-30')
        meses = {(a, m) for a in (2026,) for m in range(1, 13)
                if any(p.meta_padrao_monitoramento_id == meta2.id
                      for p in cat.prazos_do_mes(a, m, 'padrao'))}
        # cadência trimestral normal: cada entrega cobre só o próprio trimestre (jan-mar e
        # abr-jun), sem buraco e sem extensão — igual já era antes do ajuste de 13/10.
        self.assertEqual(meses, {(2026, 1), (2026, 2), (2026, 3), (2026, 4), (2026, 5), (2026, 6)})


class PrazoLimiteAtiComFeriado(TestCase):
    """Fase 6, item A (16/10/2026) — `somar_dias_uteis`/`prazo_limite_ati` precisam descontar os
    feriados nacionais, não só sábado/domingo. Valores conferidos célula a célula contra
    `ref_finalistico/Cronograma_Prazos_ATIs_Auditoria_CAMF_2026_2027.xlsx` (abas "Cronograma - R1
    R2" e "Cronograma - R3 R4 R5", coluna "Data-limite para apresentação do relatório completo..."
    — Cláusula 3.4), as 13 linhas batem exatamente com estes valores."""

    def test_feriado_de_12_10_e_descontado_padrao_3o_trimestre_2026(self):
        # Achado original (16/10/2026): sem feriado, a conta dava 21/10 (um dia a menos) porque
        # 12/10 (Nª Sª Aparecida) caía dentro da janela sem ser descontado.
        self.assertEqual(cat.prazo_limite_ati(date(2026, 9, 1), 'padrao'), date(2026, 10, 22))

    def test_sem_feriado_no_meio_r1r2_nao_muda(self):
        # 1º período R1R2 de 2026 (fim 31/07) não tem feriado no meio — confirma que o ajuste não
        # quebrou o caso que já batia antes.
        self.assertEqual(cat.prazo_limite_ati(date(2026, 5, 1), 'r1r2'), date(2026, 8, 21))

    def test_todas_as_datas_limite_do_cronograma_oficial(self):
        # As 13 linhas das duas abas do Cronograma (R3R4R5 e R1R2): "Término" do período (coluna D)
        # + 15 dias úteis (Cláusula 3.4) -> "Data-limite ATI" (coluna E). Testa `somar_dias_uteis`
        # direto com as datas exatas da planilha (não `prazo_limite_ati`, que re-deriva o fim do
        # trimestre a partir de QUALQUER data dentro dele pela regra de calendário — a própria
        # planilha tem uma inconsistência de 1 dia só no ciclo 2 do R3R4R5 (Término 30/03 em vez
        # de 31/03, o verdadeiro fim do 1º trimestre de 2026; os outros 6 ciclos do grupo batem
        # exatos com o fim de trimestre calendário) que não faz sentido reproduzir em
        # `fim_do_trimestre` — ver `PrazoLimiteAtiComFeriado` acima para a cobertura via
        # `prazo_limite_ati` nos casos em que a data bate com o calendário).
        casos_padrao = [
            (date(2025, 12, 31), date(2026, 1, 21)),
            (date(2026, 3, 30), date(2026, 4, 22)),
            (date(2026, 6, 30), date(2026, 7, 21)),
            (date(2026, 9, 30), date(2026, 10, 22)),
            (date(2026, 12, 31), date(2027, 1, 22)),
            (date(2027, 3, 31), date(2027, 4, 22)),
            (date(2027, 5, 31), date(2027, 6, 21)),
        ]
        casos_r1r2 = [
            (date(2026, 7, 31), date(2026, 8, 21)),
            (date(2026, 10, 31), date(2026, 11, 24)),
            (date(2027, 1, 31), date(2027, 2, 19)),
            (date(2027, 4, 30), date(2027, 5, 21)),
            (date(2027, 7, 31), date(2027, 8, 20)),
            (date(2027, 9, 30), date(2027, 10, 21)),
        ]
        for fim, esperado in casos_padrao + casos_r1r2:
            self.assertEqual(cat.somar_dias_uteis(fim, cat.PRAZO_ATI_DIAS_UTEIS), esperado, msg=f'{fim}')
