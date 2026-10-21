# -*- coding: utf-8 -*-
"""Avisos do envio na tela "Preenchimento das ATIs" (item J, 21/10/2026 — `portal/avisos.py`).

Pedido do Paulo: todo aviso que deixamos passar no envio chega ao analista da CAMF, que marca
como visto e o aviso sai da contagem.
"""
import datetime
from decimal import Decimal

from django.urls import reverse

from ati_acomp.models import timesheet
from ati_orc.models import orcamento_atividade, orcamento_rubrica
from camf.models import aviso_envio
from portal import avisos
from portal.importador import itens_de_alerta
from portal.tabelas import TABELAS

from .test_regras_tabelas import Base

D = Decimal


class ConferenciaEntreTabelas(Base):
    def _rubrica(self, valor='100', nao_alocado='0'):
        return orcamento_rubrica.objects.create(plano=self.plano_nacab, ano=2026, mes=3, nivel_3='R',
                                                rubrica_padrao=self.rubrica, valor=D(valor),
                                                valor_nao_alocado_atividades=D(nao_alocado))

    def test_passou_da_rubrica_vira_aviso_e_some_quando_corrige(self):
        self._rubrica('100')
        excesso = orcamento_atividade.objects.create(atividade=self.ativ, rubrica_padrao=self.rubrica,
                                                     ano=2026, mes=3, valor=D('150'))
        avisos.conferir(self.nacab)
        self.assertEqual(list(avisos.pendentes(self.nacab).values_list('chave', flat=True)), ['orc_atividade_passa'])
        excesso.valor = D('100'); excesso.save()          # a ATI corrigiu
        avisos.conferir(self.nacab)
        self.assertFalse(aviso_envio.objects.filter(instituicao=self.nacab).exists())

    def test_rubricas_sem_detalhe_viram_um_aviso_so_por_plano(self):
        for mes in (1, 2, 3):
            orcamento_rubrica.objects.create(plano=self.plano_nacab, ano=2026, mes=mes, nivel_3='R',
                                             rubrica_padrao=self.rubrica, valor=D('10'), valor_nao_alocado_atividades=D('0'))
        avisos.conferir(self.nacab)
        pend = list(avisos.pendentes(self.nacab))
        self.assertEqual([a.chave for a in pend], ['orc_atividade_sem_detalhe'])
        self.assertIn('3 combinação', pend[0].mensagem)

    def test_conferir_duas_vezes_nao_duplica(self):
        self._rubrica('100')
        orcamento_atividade.objects.create(atividade=self.ativ, rubrica_padrao=self.rubrica, ano=2026, mes=3, valor=D('150'))
        avisos.conferir(self.nacab)
        avisos.conferir(self.nacab)
        self.assertEqual(aviso_envio.objects.filter(instituicao=self.nacab).count(), 1)


class AvisoDoEnvio(Base):
    def test_envio_com_aviso_registra_para_a_camf(self):
        t = timesheet(funcionario=self.func, atividade=self.ativ, dt_timesheet=datetime.date(2025, 3, 1),
                      horas_realizadas=D('8'))   # fora do período da atividade e do contrato: aviso
        itens = itens_de_alerta(TABELAS['timesheet'], [t])
        t.save()
        avisos.registrar_do_envio(TABELAS['timesheet'], [t], itens, self.user_nacab)
        chaves = set(aviso_envio.objects.filter(instituicao=self.nacab, origem='envio').values_list('chave', flat=True))
        self.assertEqual(chaves, {'timesheet_fora_atividade', 'timesheet_fora_contrato'})
        self.assertEqual(aviso_envio.objects.filter(origem='envio').first().enviado_por, self.user_nacab)


class TelaEVisto(Base):
    def setUp(self):
        self.aviso = aviso_envio.objects.create(instituicao=self.nacab, tabela='timesheet', origem='envio',
                                                chave='timesheet_futuro', mensagem='dt_timesheet no futuro')

    def test_aparece_na_tela_e_some_ao_marcar_visto(self):
        c = self.entrar(self.user_camf)
        url = reverse('portal:preenchimento_ati', args=['nacab'])
        r = c.get(url)
        self.assertContains(r, 'Avisos para conferir')
        self.assertContains(r, 'dt_timesheet no futuro')
        c.post(reverse('portal:aviso_visto', args=[self.aviso.pk]), {'volta': url})
        self.aviso.refresh_from_db()
        self.assertEqual(self.aviso.visto_por, self.user_camf)
        self.assertNotContains(c.get(url), 'dt_timesheet no futuro')

    def test_aparece_ao_abrir_a_tabela(self):
        r = self.entrar(self.user_camf).get(reverse('portal:preenchimento_tabela', args=['nacab', 'timesheet']))
        self.assertContains(r, 'dt_timesheet no futuro')

    def test_ati_nao_ve_nem_marca(self):
        c = self.entrar(self.user_nacab)
        self.assertEqual(c.post(reverse('portal:aviso_visto', args=[self.aviso.pk])).status_code, 404)
        self.aviso.refresh_from_db()
        self.assertIsNone(self.aviso.visto_por)
