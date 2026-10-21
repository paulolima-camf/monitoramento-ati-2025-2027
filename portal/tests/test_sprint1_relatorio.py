# -*- coding: utf-8 -*-
"""Sprint 1 do backlog de 20/10/2026 ("Comunicação e Relatório Mensal v2", demandas.md da raiz).

Cobre: US-4.1 (texto apagado ao anexar → salvamento automático), US-4.2 (prévia de PDF), US-4.4
(prazo sugerido, "Atenção" fora), US-5.1 ("Avaliação da CAMF"), US-5.2/5.3 (a nota que volta para
a ATI é a da CAMF), US-5.4 (na devolução, só o critério recusado é editável) e US-5.5 (botões na
devolução).
"""
import tempfile
from datetime import date, timedelta
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from camf import monitoramento_regras as regras
from camf.models import registro_entrega, registro_entrega_evidencia

from .test_relatorio import MonitoramentoBase


class CenarioDevolucao(MonitoramentoBase):
    """Uma meta concluída, enviada, com nota cheia do lado da ATI: no prazo (10), quantidade 280
    (faixa 10) e o único critério com evidência (10) → nota do item 8,50."""

    def _enviado(self, **extra):
        dados = dict(id_externo=extra.pop('id_externo', 's1'), origem='NACAB-R3',
                     meta_padrao_monitoramento=self.meta_pad, regiao=self.r3,
                     periodo_avaliatorio='2026-09', situacao_execucao='concluida',
                     situacao_prazo='dentro', dt_prevista=date(2026, 9, 10),
                     dt_entrega=date(2026, 9, 10), qtd_metas_aplicadas=Decimal('280'),
                     justificativa='texto da ATI', enviado_em=timezone.now())
        dados.update(extra)
        reg = registro_entrega.objects.create(**dados)
        registro_entrega_evidencia.objects.create(
            registro_entrega=reg, tipo='criterio', criterio_qualidade_meta=self.criterio,
            arquivo='atis/monitoramento/lista.pdf')
        for campo, valor in regras.calcular_notas(reg).items():
            setattr(reg, campo, valor)
        reg.save()
        return reg

    def _recusar_criterio_e_devolver(self, reg):
        c = self.entrar(self.user_camf)
        c.post(reverse('portal:revisao_detalhe', args=[reg.pk]), {
            'acao': 'revisar_dados', f'recusar_criterio_{self.criterio.id}': '1'})
        c.post(reverse('portal:revisao_devolver'), {
            'periodo': '2026-09', 'devolver': [str(reg.pk)], 'prazo_dias': '10'})
        reg.refresh_from_db()
        return reg


class NotaDaCamfVoltaParaAti(CenarioDevolucao):
    """US-5.2/5.3 — o bug relatado: avaliou, devolveu, e a ATI seguia vendo a nota dela."""

    def test_recusa_e_so_previa_ate_devolver(self):
        reg = self._enviado()
        self.entrar(self.user_camf).post(reverse('portal:revisao_detalhe', args=[reg.pk]), {
            'acao': 'revisar_dados', f'recusar_criterio_{self.criterio.id}': '1'})
        reg.refresh_from_db()
        self.assertEqual(reg.status, 'incompleto')
        self.assertEqual(reg.nota_item, Decimal('8.50'))   # rascunho da CAMF não vaza

    def test_devolucao_grava_a_nota_revisada(self):
        reg = self._recusar_criterio_e_devolver(self._enviado())
        self.assertIsNone(reg.enviado_em)
        self.assertEqual(reg.nota_qualidade, Decimal('0'))
        self.assertEqual(reg.nota_item, Decimal('7.00'))   # 10×35% + 10×35% + 0×15%

    def test_ati_ve_a_nota_previa_da_camf_e_o_motivo(self):
        reg = self._recusar_criterio_e_devolver(self._enviado())
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertEqual(r.context['notas']['nota_item'], Decimal('7.00'))
        self.assertContains(r, 'Nota prévia da CAMF')
        self.assertContains(r, 'Critério recusado: Dados de Participação')

    def test_data_revisada_pela_camf_entra_na_nota_devolvida(self):
        reg = self._enviado()
        c = self.entrar(self.user_camf)
        c.post(reverse('portal:revisao_detalhe', args=[reg.pk]), {
            'acao': 'revisar_dados', 'dt_entrega_revisada': '2026-09-25'})   # 15 dias → prazo 8
        c.post(reverse('portal:revisao_devolver'), {
            'periodo': '2026-09', 'devolver': [str(reg.pk)], 'prazo_dias': '10'})
        reg.refresh_from_db()
        self.assertEqual(reg.nota_prazo, Decimal('8'))
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertContains(r, 'Data de entrega considerada pela CAMF: 25/09/2026')

    def test_validar_grava_a_nota(self):
        reg = self._enviado()
        reg.nota_item = Decimal('1.00'); reg.save()   # valor velho qualquer
        self.entrar(self.user_camf).post(reverse('portal:revisao_detalhe', args=[reg.pk]),
                                         {'acao': 'revisar_dados'})
        reg.refresh_from_db()
        self.assertEqual(reg.status, 'validado')
        self.assertEqual(reg.nota_item, Decimal('8.50'))

    def test_texto_avaliacao_da_camf(self):
        """US-5.1."""
        reg = self._enviado()
        r = self.entrar(self.user_camf).get(reverse('portal:revisao_detalhe', args=[reg.pk]))
        self.assertContains(r, 'Avaliação da CAMF')
        self.assertNotContains(r, 'Veredito')


class SoOCriterioRecusadoNaDevolucao(CenarioDevolucao):
    """US-5.4 — a trava é do servidor, não só da tela."""

    def setUp(self):
        self.reg = self._recusar_criterio_e_devolver(self._enviado())
        self.c = self.entrar(self.user_nacab)
        self.url = reverse('portal:relatorio_editar', args=[self.reg.pk])

    def test_salvar_rascunho_nao_altera_campo_aceito(self):
        r = self.c.post(self.url, {'justificativa': 'mudei', 'situacao_execucao': 'em_andamento'},
                        follow=True)
        self.assertContains(r, 'Rascunho salvo')
        self.reg.refresh_from_db()
        self.assertEqual(self.reg.justificativa, 'texto da ATI')
        self.assertEqual(self.reg.situacao_execucao, 'concluida')

    @override_settings(MEDIA_ROOT=tempfile.mkdtemp())
    def test_produto_principal_recusado_criterio_recusado_aceito(self):
        self.c.post(self.url, {'acao': 'evidencia', 'tipo': 'produto_principal',
                               'arquivo': SimpleUploadedFile('p.pdf', b'x', 'application/pdf')})
        self.assertFalse(registro_entrega_evidencia.objects.filter(
            registro_entrega=self.reg, tipo='produto_principal').exists())
        self.c.post(self.url, {'acao': 'evidencia', 'tipo': 'criterio', 'criterio': self.criterio.id,
                               'arquivo': SimpleUploadedFile('nova.pdf', b'x', 'application/pdf')})
        self.assertEqual(registro_entrega_evidencia.objects.filter(
            registro_entrega=self.reg, tipo='criterio').count(), 2)

    def test_tela_trava_campos_e_destaca_o_recusado(self):
        r = self.c.get(self.url)
        self.assertTrue(r.context['devolucao_restrita'])
        self.assertContains(r, '<fieldset class="fieldset-limpo" disabled>', html=False)
        self.assertContains(r, 'Recusado pela CAMF')

    def test_autosave_recusado_na_devolucao_restrita(self):
        r = self.c.post(self.url, {'acao': 'autosave', 'justificativa': 'x'})
        self.assertEqual(r.status_code, 403)

    def test_botoes_salvar_e_enviar_devolutiva(self):
        """US-5.5."""
        r = self.c.get(self.url)
        self.assertContains(r, 'Salvar rascunho')
        self.assertContains(r, 'Enviar devolutiva')
        self.c.post(reverse('portal:relatorio_enviar', args=[self.reg.pk]))
        self.reg.refresh_from_db()
        self.assertIsNotNone(self.reg.enviado_em)

    def test_rejeitado_libera_o_relatorio_inteiro(self):
        reg = self._enviado(id_externo='s2', periodo_avaliatorio='2026-08')
        reg.status = 'rejeitado'; reg.enviado_em = None; reg.complementacao_prazo = date(2026, 11, 5)
        reg.save()
        url = reverse('portal:relatorio_editar', args=[reg.pk])
        self.assertFalse(self.c.get(url).context['devolucao_restrita'])
        self.c.post(url, {'justificativa': 'refeito', 'situacao_execucao': 'concluida',
                          'situacao_prazo': 'dentro'})
        reg.refresh_from_db()
        self.assertEqual(reg.justificativa, 'refeito')


class SalvamentoAutomatico(MonitoramentoBase):
    """US-4.1 — texto digitado não pode sumir ao anexar arquivo."""

    def setUp(self):
        self.reg = registro_entrega.objects.create(
            id_externo='a1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida',
            situacao_prazo='dentro')
        self.c = self.entrar(self.user_nacab)
        self.url = reverse('portal:relatorio_editar', args=[self.reg.pk])

    def test_autosave_grava_so_os_textos(self):
        r = self.c.post(self.url, {'acao': 'autosave', 'metodologia': 'escuta ativa',
                                   'desafios': 'chuva'})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()['ok'])
        self.reg.refresh_from_db()
        self.assertEqual(self.reg.metodologia, 'escuta ativa')
        self.assertEqual(self.reg.desafios, 'chuva')
        self.assertEqual(self.reg.situacao_execucao, 'concluida')

    def test_autosave_recusado_depois_de_enviado(self):
        self.reg.enviado_em = timezone.now(); self.reg.save()
        self.assertEqual(self.c.post(self.url, {'acao': 'autosave', 'metodologia': 'x'}).status_code, 403)
        self.reg.refresh_from_db()
        self.assertIsNone(self.reg.metodologia)

    @override_settings(MEDIA_ROOT=tempfile.mkdtemp())
    def test_anexar_leva_os_textos_da_tela(self):
        """O bug relatado: digitar os textos, anexar uma imagem, e os textos sumirem."""
        self.c.post(self.url, {'acao': 'evidencia', 'tipo': 'produto_principal',
                               'arquivo': SimpleUploadedFile('foto.png', b'x', 'image/png'),
                               'situacao_execucao': 'concluida', 'situacao_prazo': 'dentro',
                               'metodologia': 'digitado antes de anexar', 'estrategias': 'idem',
                               'dt_entrega': '2026-09-05'})
        self.reg.refresh_from_db()
        self.assertEqual(self.reg.metodologia, 'digitado antes de anexar')
        self.assertEqual(self.reg.estrategias, 'idem')
        self.assertEqual(self.reg.dt_entrega, date(2026, 9, 5))

    @override_settings(MEDIA_ROOT=tempfile.mkdtemp())
    def test_anexar_nao_desmarca_sem_demanda(self):
        """Defeito vizinho achado no mesmo código: a ausência do campo era lida como 'desmarcado'."""
        self.reg.sem_demanda_no_mes = True; self.reg.save()
        self.c.post(self.url, {'acao': 'evidencia', 'tipo': 'outro',
                               'arquivo': SimpleUploadedFile('d.pdf', b'x', 'application/pdf'),
                               'situacao_execucao': 'concluida', 'situacao_prazo': 'dentro'})
        self.reg.refresh_from_db()
        self.assertTrue(self.reg.sem_demanda_no_mes)


class PrazoSugerido(MonitoramentoBase):
    """US-4.4."""

    def test_regra(self):
        hoje = date(2026, 10, 20)
        self.assertEqual(regras.sugerir_situacao_prazo(hoje, hoje), 'dentro')
        self.assertEqual(regras.sugerir_situacao_prazo(hoje - timedelta(days=1), hoje), 'atraso')
        self.assertIsNone(regras.sugerir_situacao_prazo(None, hoje))

    def test_atencao_saiu_das_opcoes(self):
        valores = [v for v, _ in registro_entrega._meta.get_field('situacao_prazo').choices]
        self.assertEqual(valores, ['dentro', 'atraso'])
        self.assertNotIn('concluida|atencao', regras.mapa_visibilidade())

    def _tela(self, dt_prevista, **extra):
        reg = registro_entrega.objects.create(
            id_externo=f'p{dt_prevista}', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='em_andamento',
            dt_prevista=dt_prevista, **extra)
        return self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))

    def test_tela_sugere_dentro_e_atraso(self):
        hoje = timezone.now().date()
        r = self._tela(hoje + timedelta(days=5))
        self.assertEqual(r.context['dados']['situacao_prazo'], 'dentro')
        self.assertTrue(r.context['prazo_sugerido'])
        self.assertEqual(self._tela(hoje - timedelta(days=5)).context['dados']['situacao_prazo'], 'atraso')

    def test_nao_sobrescreve_escolha_salva_nem_inventa_sem_data(self):
        hoje = timezone.now().date()
        r = self._tela(hoje - timedelta(days=5), situacao_prazo='dentro')
        self.assertEqual(r.context['dados']['situacao_prazo'], 'dentro')
        self.assertFalse(r.context['prazo_sugerido'])
        self.assertEqual(self._tela(None).context['dados']['situacao_prazo'], '')


class PreviaDePdf(MonitoramentoBase):
    """US-4.2 — o `<iframe>` do PDF era bloqueado pelo X-Frame-Options DENY global."""

    @override_settings(MEDIA_ROOT=tempfile.mkdtemp())
    def test_arquivo_pode_ser_embutido_pela_propria_origem(self):
        reg = registro_entrega.objects.create(
            id_externo='f1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida',
            situacao_prazo='dentro')
        c = self.entrar(self.user_nacab)
        c.post(reverse('portal:relatorio_editar', args=[reg.pk]), {
            'acao': 'evidencia', 'tipo': 'produto_principal',
            'arquivo': SimpleUploadedFile('relatorio.pdf', b'%PDF-1.4', 'application/pdf')})
        ev = registro_entrega_evidencia.objects.get(registro_entrega=reg)
        self.assertEqual(c.get(ev.arquivo.url)['X-Frame-Options'], 'SAMEORIGIN')
        # a tela da ATI também mostra a prévia (antes era só link de baixar)
        r = c.get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertContains(r, 'class="revisao-evidencia-pdf"')

    def test_resto_do_sistema_continua_deny(self):
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'))
        self.assertEqual(r['X-Frame-Options'], 'DENY')
