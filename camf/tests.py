# -*- coding: utf-8 -*-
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
