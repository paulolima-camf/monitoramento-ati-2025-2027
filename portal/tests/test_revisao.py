# -*- coding: utf-8 -*-
"""Módulo de Revisão (CAMF), Fase 1 — 08/10/2026 (ver demandas.md).

Cobre: só `is_staff` acessa; a lista só mostra relatório ENVIADO (rascunho fica de fora); a CAMF
visualiza evidência de qualquer ATI; marcar "incompleto" zera `enviado_em` e reabre a edição pra
ATI; marcar "validado" mantém a trava.
"""
from django.urls import reverse

from camf.models import registro_entrega, registro_entrega_evidencia, registro_entrega_historico

from .test_relatorio import MonitoramentoBase


class AcessoRevisao(MonitoramentoBase):
    def _registro_enviado(self, **extra):
        from django.utils import timezone
        # Fase 5, item A (15/10/2026): só meta Concluída entra como "Pendente de veredito" — a
        # revisão de nota desta classe de testes pressupõe isso; quem quiser testar o caso "Em
        # andamento"/alerta passa situacao_execucao explicitamente.
        extra.setdefault('situacao_execucao', 'concluida')
        return registro_entrega.objects.create(
            id_externo='rev1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', enviado_em=timezone.now(), **extra)

    def test_ati_recebe_404_na_lista_e_no_detalhe(self):
        reg = self._registro_enviado()
        c = self.entrar(self.user_nacab)
        self.assertEqual(c.get(reverse('portal:revisao')).status_code, 404)
        self.assertEqual(c.get(reverse('portal:revisao_detalhe', args=[reg.pk])).status_code, 404)

    def test_camf_ve_apenas_enviados_na_lista(self):
        enviado = self._registro_enviado()
        rascunho = registro_entrega.objects.create(
            id_externo='rev2', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r4, periodo_avaliatorio='2026-09')  # sem enviado_em
        r = self.entrar(self.user_camf).get(reverse('portal:revisao'))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, enviado.meta_padrao_monitoramento.codigo)
        self.assertEqual(r.context['total_pendentes'], 1)

    def test_camf_ve_detalhe_e_evidencia_de_qualquer_ati(self):
        reg = self._registro_enviado()
        registro_entrega_evidencia.objects.create(
            registro_entrega=reg, tipo='criterio', criterio_qualidade_meta=self.criterio,
            arquivo='atis/monitoramento/teste.pdf', descricao='Lista de presença')
        r = self.entrar(self.user_camf).get(reverse('portal:revisao_detalhe', args=[reg.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Lista de presença')

    def test_marcar_incompleto_zera_enviado_em_e_reabre_para_ati(self):
        reg = self._registro_enviado()
        r = self.entrar(self.user_camf).post(reverse('portal:revisao_detalhe', args=[reg.pk]), {
            'status': 'incompleto', 'comentario': 'falta a lista de presença'})
        self.assertRedirects(r, reverse('portal:revisao'))
        reg.refresh_from_db()
        self.assertIsNone(reg.enviado_em)
        self.assertEqual(reg.status, 'incompleto')
        self.assertEqual(reg.comentario, 'falta a lista de presença')
        hist = registro_entrega_historico.objects.get(registro_entrega=reg, tipo_evento='revisado')
        self.assertEqual(hist.usuario, self.user_camf)
        self.assertEqual(hist.status_anterior, 'pendente')
        self.assertEqual(hist.status_novo, 'incompleto')
        self.assertEqual(hist.comentario, 'falta a lista de presença')
        # a ATI volta a enxergar o botão de salvar/enviar (pode_editar) e o retorno da CAMF
        r2 = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertContains(r2, 'falta a lista de presença')

    def test_marcar_validado_mantem_travado(self):
        reg = self._registro_enviado()
        r = self.entrar(self.user_camf).post(reverse('portal:revisao_detalhe', args=[reg.pk]), {
            'status': 'validado', 'comentario': ''})
        self.assertRedirects(r, reverse('portal:revisao_detalhe', args=[reg.pk]))
        reg.refresh_from_db()
        self.assertIsNotNone(reg.enviado_em)
        self.assertEqual(reg.status, 'validado')

    def test_status_invalido_recusado(self):
        reg = self._registro_enviado()
        r = self.entrar(self.user_camf).post(reverse('portal:revisao_detalhe', args=[reg.pk]), {
            'status': 'cancelado', 'comentario': ''})
        reg.refresh_from_db()
        self.assertEqual(reg.status, 'pendente')  # não mudou — 'cancelado' não é veredito escolhível
        self.assertFalse(registro_entrega_historico.objects.filter(registro_entrega=reg).exists())

    def test_detalhe_mostra_linha_do_tempo(self):
        reg = self._registro_enviado()
        registro_entrega_historico.objects.create(
            registro_entrega=reg, tipo_evento='criado', usuario=self.user_nacab)
        r = self.entrar(self.user_camf).get(reverse('portal:revisao_detalhe', args=[reg.pk]))
        self.assertContains(r, 'Criado')
        self.assertContains(r, 'user.nacab')

    def test_rascunho_nao_envolvido_404_no_detalhe(self):
        """Um registro sem `enviado_em` não aparece nem por URL direta — a revisão é só do que foi
        de fato enviado, não de rascunho em andamento."""
        rascunho = registro_entrega.objects.create(
            id_externo='rev3', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-10')
        r = self.entrar(self.user_camf).get(reverse('portal:revisao_detalhe', args=[rascunho.pk]))
        self.assertEqual(r.status_code, 404)


class FilaSeparadaPorSituacao(MonitoramentoBase):
    """Fase 5, item A (redesenho 15/10/2026): só meta Concluída entra como "Pendente de veredito"
    — "Em andamento"/"Não iniciada" cai na aba "Alertas de acompanhamento" (quando marcou o campo),
    que é pedido de apoio, não revisão de nota."""

    def _registro_em_andamento_com_alerta(self, **extra):
        from django.utils import timezone
        return registro_entrega.objects.create(
            id_externo='alerta1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', enviado_em=timezone.now(),
            situacao_execucao='em_andamento', necessita_acomp_camf=True,
            acomp_camf_descricao='precisamos de orientação', **extra)

    def test_em_andamento_nao_entra_em_pendentes_entra_em_alertas(self):
        reg = self._registro_em_andamento_com_alerta()
        c = self.entrar(self.user_camf)
        r_pend = c.get(reverse('portal:revisao'), {'aba': 'pendentes'})
        self.assertEqual(r_pend.context['total_pendentes'], 0)
        r_alert = c.get(reverse('portal:revisao'), {'aba': 'alertas'})
        self.assertEqual(r_alert.context['total_alertas'], 1)
        self.assertContains(r_alert, 'precisamos de orientação')

    def test_detalhe_de_meta_nao_concluida_redireciona_pra_alertas(self):
        reg = self._registro_em_andamento_com_alerta()
        r = self.entrar(self.user_camf).get(reverse('portal:revisao_detalhe', args=[reg.pk]))
        self.assertRedirects(r, reverse('portal:revisao') + '?aba=alertas')

    def test_responder_acompanhamento_grava_e_tira_da_contagem_aberta(self):
        reg = self._registro_em_andamento_com_alerta()
        c = self.entrar(self.user_camf)
        r = c.post(reverse('portal:revisao_responder_acomp', args=[reg.pk]),
                   {'resposta_acomp_camf': 'Vamos conversar na próxima reunião.'})
        self.assertRedirects(r, reverse('portal:revisao') + '?aba=alertas')
        reg.refresh_from_db()
        self.assertEqual(reg.resposta_acomp_camf, 'Vamos conversar na próxima reunião.')
        self.assertEqual(reg.resposta_acomp_por, self.user_camf)
        self.assertIsNotNone(reg.dt_resposta_acomp_camf)
        hist = registro_entrega_historico.objects.get(registro_entrega=reg, tipo_evento='resposta_acomp')
        self.assertEqual(hist.usuario, self.user_camf)
        r_alert = c.get(reverse('portal:revisao'), {'aba': 'alertas'})
        self.assertEqual(r_alert.context['alertas_abertos'], 0)  # respondido não soma mais
        self.assertEqual(r_alert.context['total_alertas'], 1)    # mas continua listado

        # A ATI vê a resposta no painel "Contexto da Entrega" ao abrir o registro.
        r_ati = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertContains(r_ati, 'Vamos conversar na próxima reunião.')

    def test_ati_recebe_404_ao_tentar_responder(self):
        reg = self._registro_em_andamento_com_alerta()
        r = self.entrar(self.user_nacab).post(
            reverse('portal:revisao_responder_acomp', args=[reg.pk]), {'resposta_acomp_camf': 'x'})
        self.assertEqual(r.status_code, 404)
