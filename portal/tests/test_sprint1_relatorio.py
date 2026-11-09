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
from camf.models import (registro_entrega, registro_entrega_atividade, registro_entrega_espaco,
                         registro_entrega_evidencia, meta_prazo)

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
        # Item 7 (27/10/2026, botão único): status é sempre obrigatório no POST agora — aqui
        # 'incompleto' simula a sugestão automática que o JS pré-marcaria (há um ajuste: o
        # critério recusado), já que o analista não escolheu nada manualmente.
        c = self.entrar(self.user_camf)
        c.post(reverse('portal:revisao_detalhe', args=[reg.pk]), {
            'status': 'incompleto', f'recusar_criterio_{self.criterio.id}': '1'})
        c.post(reverse('portal:revisao_devolver'), {
            'periodo': '2026-09', 'devolver': [str(reg.pk)], 'prazo_dias': '10'})
        reg.refresh_from_db()
        return reg


class NotaDaCamfVoltaParaAti(CenarioDevolucao):
    """US-5.2/5.3 — o bug relatado: avaliou, devolveu, e a ATI seguia vendo a nota dela."""

    def test_recusa_e_so_previa_ate_devolver(self):
        reg = self._enviado()
        self.entrar(self.user_camf).post(reverse('portal:revisao_detalhe', args=[reg.pk]), {
            'status': 'incompleto', f'recusar_criterio_{self.criterio.id}': '1'})
        reg.refresh_from_db()
        self.assertEqual(reg.status, 'incompleto')
        self.assertEqual(reg.nota_item, Decimal('8.50'))   # rascunho da CAMF não vaza

    def test_devolucao_grava_a_nota_revisada(self):
        reg = self._recusar_criterio_e_devolver(self._enviado())
        self.assertIsNone(reg.enviado_em)
        self.assertEqual(reg.nota_qualidade, Decimal('0'))
        self.assertEqual(reg.nota_item, Decimal('7.00'))   # 10×35% + 10×35% + 0×15%

    def test_historico_de_edicoes_oculta_camf_antes_de_devolver_e_mostra_depois(self):
        """Item 3 (27/10/2026): regra de visibilidade assimétrica — a ATI não pode ver edições
        `origem='camf'` enquanto a revisão daquele ciclo ainda for rascunho (mesma régua de
        `_oculta_status_da_ati`); depois da devolução, aparecem."""
        reg = self._enviado()
        self.entrar(self.user_camf).post(reverse('portal:revisao_detalhe', args=[reg.pk]), {
            'status': 'incompleto', f'recusar_criterio_{self.criterio.id}': '1'})
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertEqual(list(r.context['historico_edicoes']), [])

        self.entrar(self.user_camf).post(reverse('portal:revisao_devolver'), {
            'periodo': '2026-09', 'devolver': [str(reg.pk)], 'prazo_dias': '10'})
        r2 = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        campos = [e.campo for e in r2.context['historico_edicoes']]
        self.assertIn('status', campos)

    def test_ati_ve_a_nota_previa_da_camf_e_o_motivo(self):
        reg = self._recusar_criterio_e_devolver(self._enviado())
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertEqual(r.context['notas']['nota_item'], Decimal('7.00'))
        self.assertContains(r, 'Nota prévia da CAMF')
        self.assertContains(r, 'Critério recusado: Dados de Participação')

    def test_comentario_da_camf_fica_em_bloco_dedicado_nao_inline(self):
        """Item 2/9 (27/10/2026): comentário da CAMF por item (produto principal, critério, prazo,
        quantidade) deixa de ficar espremido na mesma linha do anexo — vira bloco próprio
        (desde 04/11/2026, dentro do próprio cartão do item, `.camf-no-cartao`)."""
        from camf.models import registro_entrega_comentario_item
        reg = self._recusar_criterio_e_devolver(self._enviado())
        registro_entrega_comentario_item.objects.create(
            registro_entrega=reg, tipo='produto_principal',
            comentario='Material ok, mas falta a assinatura na última página.',
            usuario=self.user_camf)
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertContains(r, '<div class="camf-no-cartao"><span class="rotulo-mini">Comentário da CAMF — '
                               'produto principal</span><div>Material ok, mas falta a assinatura '
                               'na última página.</div></div>')

    def test_data_revisada_pela_camf_entra_na_nota_devolvida(self):
        reg = self._enviado()
        c = self.entrar(self.user_camf)
        c.post(reverse('portal:revisao_detalhe', args=[reg.pk]), {
            'status': 'incompleto', 'dt_entrega_revisada': '2026-09-25'})   # 15 dias → prazo 8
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
                                         {'status': 'validado'})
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

    def test_contestacao_e_a_unica_exceção_na_devolucao_restrita(self):
        """Item 8 (27/10/2026): `comentario_entrega_ati` continua editável mesmo com os demais
        campos travados — é a contestação por escrito da ATI, sem poder sobrescrever o que a
        CAMF já revisou."""
        r = self.c.post(self.url, {'justificativa': 'mudei',
                                   'comentario_entrega_ati': 'Já corrigi o anexo faltante.'},
                        follow=True)
        self.assertContains(r, 'Rascunho salvo')
        self.reg.refresh_from_db()
        self.assertEqual(self.reg.justificativa, 'texto da ATI')
        self.assertEqual(self.reg.comentario_entrega_ati, 'Já corrigi o anexo faltante.')

    def test_autosave_da_contestacao_na_devolucao_restrita(self):
        r = self.c.post(self.url, {'acao': 'autosave', 'justificativa': 'x',
                                   'comentario_entrega_ati': 'contesto a data revisada'})
        self.assertEqual(r.status_code, 200)
        self.reg.refresh_from_db()
        self.assertEqual(self.reg.comentario_entrega_ati, 'contesto a data revisada')
        self.assertEqual(self.reg.justificativa, 'texto da ATI')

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


class ExecucaoSugerida(MonitoramentoBase):
    """Pedido do João, 22/10/2026: a Execução também abre sugerida (nunca travada), pelo MÊS de
    vencimento da entrega × mês do relatório — não pelo dia de hoje, diferente do prazo acima."""

    def test_regra(self):
        self.assertEqual(regras.sugerir_situacao_execucao(date(2026, 9, 15), (2026, 9)), 'concluida')
        self.assertEqual(regras.sugerir_situacao_execucao(date(2026, 10, 3), (2026, 9)), 'em_andamento')
        self.assertIsNone(regras.sugerir_situacao_execucao(date(2026, 8, 20), (2026, 9)))
        self.assertIsNone(regras.sugerir_situacao_execucao(None, (2026, 9)))

    def _tela(self, periodo, dt_prevista, **extra):
        reg = registro_entrega.objects.create(
            id_externo=f'e{periodo}-{dt_prevista}', origem='NACAB-R3',
            meta_padrao_monitoramento=self.meta_pad, regiao=self.r3,
            periodo_avaliatorio=periodo, dt_prevista=dt_prevista, **extra)
        return self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))

    def test_tela_sugere_concluida_no_mes_de_vencimento(self):
        r = self._tela('2026-09', date(2026, 9, 10))
        self.assertEqual(r.context['dados']['situacao_execucao'], 'concluida')
        self.assertTrue(r.context['exec_sugerido'])
        self.assertTrue(r.context['vence_neste_mes'])

    def test_tela_sugere_em_andamento_em_mes_futuro(self):
        r = self._tela('2026-08', date(2026, 9, 10))
        self.assertEqual(r.context['dados']['situacao_execucao'], 'em_andamento')
        self.assertTrue(r.context['exec_sugerido'])
        self.assertFalse(r.context['vence_neste_mes'])

    def test_nao_sugere_mes_passado_nem_sem_data(self):
        r = self._tela('2026-10', date(2026, 9, 10))
        self.assertEqual(r.context['dados']['situacao_execucao'], '')
        self.assertFalse(r.context['exec_sugerido'])
        r2 = self._tela('2026-09', None)
        self.assertEqual(r2.context['dados']['situacao_execucao'], '')
        self.assertFalse(r2.context['exec_sugerido'])

    def test_nao_sobrescreve_escolha_salva(self):
        r = self._tela('2026-09', date(2026, 9, 10), situacao_execucao='em_andamento')
        self.assertEqual(r.context['dados']['situacao_execucao'], 'em_andamento')
        self.assertFalse(r.context['exec_sugerido'])
        self.assertTrue(r.context['vence_neste_mes'])   # independe de ter sido sugerida ou não


class PrazoAutomaticoPelaEntregaReal(MonitoramentoBase):
    """Pedido do João, 22/10/2026: a "Situação em relação ao prazo" é recalculada no SERVIDOR (não
    só no JS do formulário) a partir da data de entrega real, sempre que ela muda — fonte única de
    verdade, pra não depender do JS ter rodado certo."""

    def test_regra(self):
        self.assertEqual(
            regras.situacao_prazo_de_entrega(date(2026, 9, 15), date(2026, 9, 10)), 'atraso')
        self.assertEqual(
            regras.situacao_prazo_de_entrega(date(2026, 9, 5), date(2026, 9, 10)), 'dentro')
        self.assertEqual(
            regras.situacao_prazo_de_entrega(date(2026, 9, 10), date(2026, 9, 10)), 'dentro')
        self.assertIsNone(regras.situacao_prazo_de_entrega(None, date(2026, 9, 10)))
        self.assertIsNone(regras.situacao_prazo_de_entrega(date(2026, 9, 15), None))
        # Aceita string ISO também (mesmo padrão defensivo de `nota_prazo`).
        self.assertEqual(regras.situacao_prazo_de_entrega('2026-09-15', '2026-09-10'), 'atraso')

    def _reg(self, **extra):
        dados = dict(id_externo='pa1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
                     regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida',
                     dt_prevista=date(2026, 9, 10))
        dados.update(extra)
        return registro_entrega.objects.create(**dados)

    def test_salvar_rascunho_sobrescreve_o_valor_submetido_errado(self):
        """O POST manda 'dentro' (valor antigo/errado da tela), mas a entrega real já é tardia —
        o servidor tem que prevalecer, não o que veio no formulário."""
        reg = self._reg()
        url = reverse('portal:relatorio_editar', args=[reg.pk])
        self.entrar(self.user_nacab).post(url, {
            'situacao_execucao': 'concluida', 'situacao_prazo': 'dentro',
            'dt_entrega': '2026-09-20', 'qtd_metas_aplicadas': '280',
        })
        reg.refresh_from_db()
        self.assertEqual(reg.situacao_prazo, 'atraso')

    def test_salvar_rascunho_dentro_do_prazo(self):
        reg = self._reg()
        url = reverse('portal:relatorio_editar', args=[reg.pk])
        self.entrar(self.user_nacab).post(url, {
            'situacao_execucao': 'concluida', 'situacao_prazo': 'atraso',
            'dt_entrega': '2026-09-05', 'qtd_metas_aplicadas': '280',
        })
        reg.refresh_from_db()
        self.assertEqual(reg.situacao_prazo, 'dentro')

    def test_sem_data_de_entrega_mantem_o_que_veio_do_form(self):
        """Sem entrega real ainda, não há o que derivar — o valor escolhido na tela (ou a sugestão
        por "hoje", US-4.4) continua valendo."""
        reg = self._reg(situacao_execucao='em_andamento')
        url = reverse('portal:relatorio_editar', args=[reg.pk])
        self.entrar(self.user_nacab).post(url, {
            'situacao_execucao': 'em_andamento', 'situacao_prazo': 'dentro',
        })
        reg.refresh_from_db()
        self.assertEqual(reg.situacao_prazo, 'dentro')

    def test_criar_registro_novo_ja_aplica_a_regra(self):
        """`relatorio_novo_view` passa pelo mesmo caminho (`_aplicar_campos` + a fonte única) — o
        `dt_prevista` aqui vem do catálogo real (`meta_prazo`), igual no fluxo de produção."""
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista=date(2026, 9, 10))
        url = reverse('portal:relatorio_novo')
        self.entrar(self.user_nacab).post(url, {
            'regiao': self.r3.id, 'meta_padrao_monitoramento': self.meta_pad.id,
            'periodo_avaliatorio': '2026-09', 'situacao_execucao': 'concluida',
            'situacao_prazo': 'dentro', 'dt_entrega': '2026-09-20',
            'qtd_metas_aplicadas': '280',
        })
        reg = registro_entrega.objects.get(
            meta_padrao_monitoramento=self.meta_pad, regiao=self.r3, periodo_avaliatorio='2026-09')
        self.assertEqual(reg.situacao_prazo, 'atraso')

    @override_settings(MEDIA_ROOT=tempfile.mkdtemp())
    def test_autosave_do_mini_formulario_tambem_aplica_a_regra(self):
        """O "leva junto" da Seção 3 (anexar evidência) passa pelo mesmo caminho
        (`_autosave_pendente`) — não só o "Salvar rascunho" principal."""
        reg = self._reg()
        url = reverse('portal:relatorio_editar', args=[reg.pk])
        self.entrar(self.user_nacab).post(url, {
            'acao': 'evidencia', 'tipo': 'produto_principal',
            'arquivo': SimpleUploadedFile('foto.png', b'x', 'image/png'),
            'situacao_execucao': 'concluida', 'situacao_prazo': 'dentro',
            'dt_entrega': '2026-09-20',
        })
        reg.refresh_from_db()
        self.assertEqual(reg.situacao_prazo, 'atraso')


class LimpezaAoVoltarParaBranco(MonitoramentoBase):
    """Pedido do João, 22/10/2026, achado real: os blocos escondidos (só `display:none` via JS)
    continuam sendo submetidos com o valor antigo — voltar Execução/Prazo pra "— escolha —" e
    salvar não limpava nada, e reabrir a ficha mostrava tudo "de volta". Agora é tratado como
    "apagar a ficha inteira": textos, entrega, quantidade, evidências e vínculos."""

    def _reg(self, **extra):
        dados = dict(id_externo='lb1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
                     regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='em_andamento',
                     situacao_prazo='dentro', justificativa='j', metodologia='m', desafios='d',
                     estrategias='e', proximos_passos='p', acomp_camf_descricao='a',
                     necessita_acomp_camf=True)
        dados.update(extra)
        return registro_entrega.objects.create(**dados)

    def test_voltar_pra_branco_apaga_os_textos(self):
        reg = self._reg()
        url = reverse('portal:relatorio_editar', args=[reg.pk])
        self.entrar(self.user_nacab).post(url, {'situacao_execucao': '', 'situacao_prazo': ''})
        reg.refresh_from_db()
        for campo in ('justificativa', 'metodologia', 'desafios', 'estrategias',
                     'proximos_passos', 'acomp_camf_descricao'):
            self.assertIsNone(getattr(reg, campo), campo)
        self.assertIsNone(reg.situacao_prazo)
        self.assertFalse(reg.necessita_acomp_camf)

    @override_settings(MEDIA_ROOT=tempfile.mkdtemp())
    def test_voltar_pra_branco_apaga_entrega_evidencias_e_vinculos(self):
        reg = self._reg(situacao_execucao='concluida', dt_prevista=date(2026, 9, 10),
                        dt_entrega=date(2026, 9, 10), qtd_metas_aplicadas=Decimal('280'))
        registro_entrega_evidencia.objects.create(
            registro_entrega=reg, tipo='criterio', criterio_qualidade_meta=self.criterio,
            arquivo='atis/monitoramento/lista.pdf')
        registro_entrega_atividade.objects.create(
            registro_entrega=reg, atividade=self.atv, principal=True)
        registro_entrega_espaco.objects.create(registro_entrega=reg, espaco_participativo=self.esp)

        url = reverse('portal:relatorio_editar', args=[reg.pk])
        self.entrar(self.user_nacab).post(url, {'situacao_execucao': '', 'situacao_prazo': ''})
        reg.refresh_from_db()
        self.assertIsNone(reg.dt_entrega)
        self.assertIsNone(reg.qtd_metas_aplicadas)
        self.assertEqual(registro_entrega_evidencia.objects.filter(registro_entrega=reg).count(), 0)
        self.assertEqual(registro_entrega_atividade.objects.filter(registro_entrega=reg).count(), 0)
        self.assertEqual(registro_entrega_espaco.objects.filter(registro_entrega=reg).count(), 0)

    def test_nao_mexe_no_lado_da_camf(self):
        """Status da revisão, comentário geral e envio são do workflow da CAMF, não "preenchimento
        da ATI" — sobrevivem à ficha ser esvaziada."""
        reg = self._reg(status='incompleto', comentario='ajuste isso')
        url = reverse('portal:relatorio_editar', args=[reg.pk])
        self.entrar(self.user_nacab).post(url, {'situacao_execucao': '', 'situacao_prazo': ''})
        reg.refresh_from_db()
        self.assertEqual(reg.status, 'incompleto')
        self.assertEqual(reg.comentario, 'ajuste isso')

    def test_sem_nada_salvo_antes_nao_limpa_nada_nem_avisa(self):
        """Uma ficha que JÁ estava em branco (nunca teve Execução escolhida) não passa pelo
        caminho de limpeza — não há o que apagar."""
        reg = self._reg(situacao_execucao=None, situacao_prazo=None, justificativa=None,
                        metodologia=None, desafios=None, estrategias=None, proximos_passos=None,
                        acomp_camf_descricao=None, necessita_acomp_camf=False)
        url = reverse('portal:relatorio_editar', args=[reg.pk])
        r = self.entrar(self.user_nacab).post(url, {'situacao_execucao': '', 'situacao_prazo': ''},
                                             follow=True)
        self.assertNotContains(r, 'a ficha foi esvaziada')

    def test_desfazer_concluida_nao_enviada_nao_gera_atrasada(self):
        """O carry-over (Fase 4) é recalculado do zero a cada carregamento, sem nenhum flag
        gravado à parte (`cat.prazos_vencidos` + `relatorio_lista_view`) — mesmo cenário de
        `test_relatorio.CarryOverAtrasada`, só que a meta tinha sido resolvida e volta a ficar sem
        resposta. Atualizado 23/10/2026 (Fase 8b, item C): como o registro nunca foi ENVIADO, o
        painel não mostra "Atrasada" nem antes nem depois de esvaziar — o gatilho agora é o envio
        com Execução não concluída, não qualquer `situacao_execucao` diferente de 'concluida'."""
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-09-15')
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=2, data_prevista='2026-10-20')
        reg = registro_entrega.objects.create(
            id_externo='co-desfaz', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida',
            situacao_prazo='atraso', dt_prevista=date(2026, 9, 15), dt_entrega=date(2026, 9, 20))
        cliente = self.entrar(self.user_nacab)
        r = cliente.get(reverse('portal:relatorio'), {'mes': '2026-10'})
        self.assertNotContains(r, 'Atrasada desde Setembro')   # resolvida, ainda não desfeita

        url = reverse('portal:relatorio_editar', args=[reg.pk])
        cliente.post(url, {'situacao_execucao': '', 'situacao_prazo': ''})
        r = cliente.get(reverse('portal:relatorio'), {'mes': '2026-10'})
        self.assertNotContains(r, 'Atrasada desde Setembro')  # nunca foi enviada — sem gatilho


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


class SegundaRodadaDaComplementacao(CenarioDevolucao):
    """Achados do João no teste de 03/11/2026: depois da complementação a ficha não voltava para
    uma nova devolutiva, nada mostrava o que a ATI mudou, a evidência nova no critério recusado
    não mexia na nota e o comentário sobre a entrega vinha com o texto da rodada anterior."""

    def _reenviar(self, reg):
        self.entrar(self.user_nacab).post(reverse('portal:relatorio_enviar', args=[reg.pk]))
        reg.refresh_from_db()
        return reg

    def test_reenvio_abre_nova_revisao_e_permite_segunda_devolutiva(self):
        from camf.models import registro_entrega_historico
        reg = self._recusar_criterio_e_devolver(self._enviado())
        self.assertIsNotNone(reg.complementacao_prazo)
        reg = self._reenviar(reg)
        self.assertIsNotNone(reg.enviado_em)
        self.assertIsNone(reg.complementacao_prazo)
        self.assertEqual(reg.status, 'pendente')
        c = self.entrar(self.user_camf)
        c.post(reverse('portal:revisao_detalhe', args=[reg.pk]), {'status': 'validado'})
        c.post(reverse('portal:revisao_devolver'), {
            'periodo': '2026-09', 'devolver': [str(reg.pk)], 'prazo_dias': '10'})
        self.assertEqual(registro_entrega_historico.objects.filter(
            registro_entrega=reg, tipo_evento='revisado').count(), 2)

    def test_devolutiva_arquiva_o_comentario_e_o_campo_volta_limpo(self):
        reg = self._recusar_criterio_e_devolver(self._enviado(comentario_entrega_ati='Primeira versão.'))
        self.assertIsNone(reg.comentario_entrega_ati)
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertContains(r, '(referência):</span> Primeira versão.')
        reg.comentario_entrega_ati = 'Anexei a lista que faltava.'
        reg.save()
        reg = self._reenviar(reg)
        r = self.entrar(self.user_camf).get(reverse('portal:revisao_detalhe', args=[reg.pk]))
        self.assertContains(r, 'Anexei a lista que faltava.')
        self.assertContains(r, 'Comentário anterior, até a devolutiva de')

    def test_evidencia_nova_no_criterio_recusado_volta_a_contar(self):
        from camf.models import registro_entrega_criterio_revisao, registro_entrega_historico
        from portal.revisao import notas_vigentes
        reg = self._recusar_criterio_e_devolver(self._enviado())
        self.assertEqual(notas_vigentes(reg)['nota_qualidade'], Decimal('0'))
        registro_entrega_criterio_revisao.objects.filter(registro_entrega=reg).update(
            dt_atualizacao=timezone.now() - timedelta(minutes=5))
        # A pílula "novo" exige evidência ESTRITAMENTE posterior à devolutiva; criadas em
        # sequência, o relógio do Windows às vezes dá o mesmo instante às duas (05/11/2026).
        registro_entrega_historico.objects.filter(registro_entrega=reg, tipo_evento='revisado').update(
            dt_evento=timezone.now() - timedelta(minutes=5))
        registro_entrega_evidencia.objects.create(
            registro_entrega=reg, tipo='criterio', criterio_qualidade_meta=self.criterio,
            arquivo='atis/monitoramento/nova.pdf')
        self.assertEqual(notas_vigentes(reg)['nota_qualidade'], Decimal('10'))
        reg = self._reenviar(reg)
        self.assertEqual(reg.nota_qualidade, Decimal('10'))
        r = self.entrar(self.user_camf).get(reverse('portal:revisao_detalhe', args=[reg.pk]))
        self.assertContains(r, 'evidência nova depois da recusa')
        self.assertContains(r, '<span class="pill pill-accent">novo</span> nova.pdf')

    def test_painel_do_que_a_ati_alterou_desde_a_devolutiva(self):
        from camf.models import registro_entrega_edicao, registro_entrega_historico
        reg = self._recusar_criterio_e_devolver(self._enviado())
        # O painel só lista edição com dt_edicao ESTRITAMENTE maior que a devolutiva. As duas são
        # auto_now_add e, criadas em sequência, o relógio do Windows pode dar o mesmo instante às
        # duas — o painel some e o teste falha de vez em quando. Recua a devolutiva.
        registro_entrega_historico.objects.filter(
            registro_entrega=reg, tipo_evento='revisado').update(
            dt_evento=timezone.now() - timedelta(minutes=5))
        registro_entrega_edicao.objects.create(
            registro_entrega=reg, usuario=self.user_nacab, campo='metodologia', origem='ati',
            valor_anterior='antes', valor_novo='depois da complementação')
        reg = self._reenviar(reg)
        r = self.entrar(self.user_camf).get(reverse('portal:revisao_detalhe', args=[reg.pk]))
        self.assertContains(r, 'O que a ATI alterou desde a devolutiva de')
        self.assertContains(r, 'depois da complementação')

    def test_ficha_mostra_quantidade_considerada_pela_camf(self):
        """João, 03/11/2026: devolvida, a ficha mostrava a quantidade da ATI (280) e não a
        considerada pela CAMF — agora o campo mostra a da CAMF, com a declarada ao lado; o valor da
        ATI continua gravado (trilha)."""
        reg = self._enviado()
        c = self.entrar(self.user_camf)
        c.post(reverse('portal:revisao_detalhe', args=[reg.pk]), {
            'status': 'incompleto', 'qtd_metas_aplicadas_revisada': '300'})
        c.post(reverse('portal:revisao_devolver'), {
            'periodo': '2026-09', 'devolver': [str(reg.pk)], 'prazo_dias': '10'})
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertContains(r, 'value="300" disabled')
        self.assertContains(r, 'Considerada pela CAMF · declarada pela ATI: 280')
        reg.refresh_from_db()
        self.assertEqual(reg.qtd_metas_aplicadas, Decimal('280'))


class AvaliacaoConcluida(CenarioDevolucao):
    """04/11/2026 (opção 1 aprovada): devolver com 0 dias conclui a avaliação sem complementação; a ATI
    vê a faixa "Avaliação concluída" (também na validação, com o comentário geral da CAMF)."""

    def _devolver(self, reg, status, dias, **extra):
        c = self.entrar(self.user_camf)
        c.post(reverse('portal:revisao_detalhe', args=[reg.pk]), {'status': status, **extra})
        c.post(reverse('portal:revisao_devolver'), {
            'periodo': '2026-09', 'devolver': [str(reg.pk)], 'prazo_dias': dias})
        reg.refresh_from_db()
        return reg

    def test_zero_dias_conclui_incompleto_sem_reabrir(self):
        from camf.models import registro_entrega_historico
        reg = self._devolver(self._enviado(), 'incompleto', '0', qtd_metas_aplicadas_revisada='120',
                             comentario='As listas somam 120 participantes.')
        self.assertIsNotNone(reg.enviado_em)
        self.assertIsNone(reg.complementacao_prazo)
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertContains(r, 'Avaliação concluída · Incompleto, sem complementação')
        self.assertContains(r, 'As listas somam 120 participantes.')
        self.assertContains(r, 'Quantidade considerada pela CAMF: 120')
        # não volta para a fila de devolução
        self.entrar(self.user_camf).post(reverse('portal:revisao_devolver'), {
            'periodo': '2026-09', 'devolver': [str(reg.pk)], 'prazo_dias': '10'})
        self.assertEqual(registro_entrega_historico.objects.filter(
            registro_entrega=reg, tipo_evento='revisado').count(), 1)

    def test_validada_mostra_faixa_e_comentario_geral(self):
        reg = self._devolver(self._enviado(), 'validado', '10', comentario='Tudo confere.')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertContains(r, 'Avaliação concluída · Validada pela CAMF')
        self.assertContains(r, 'Tudo confere.')

    def test_com_prazo_continua_reabrindo(self):
        reg = self._devolver(self._enviado(), 'incompleto', '10', qtd_metas_aplicadas_revisada='120')
        self.assertIsNone(reg.enviado_em)
        self.assertIsNotNone(reg.complementacao_prazo)


class TopoNaCriacaoPelaLinha(MonitoramentoBase):
    """Achado do João, 04/11/2026: ao clicar numa meta sem ficha, a criação abria com o layout antigo."""

    def test_link_da_linha_abre_com_o_topo_novo(self):
        meta_prazo.objects.create(meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-09-15')
        url = reverse('portal:relatorio_novo') + f'?regiao={self.r3.id}&mes=2026-09&meta={self.meta_pad.id}'
        r = self.entrar(self.user_nacab).get(url)
        self.assertContains(r, 'id="topo-pre-criacao"')
        self.assertContains(r, '15/09/2026')

    def test_sem_os_tres_dados_fica_a_busca_com_seletores(self):
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_novo'))
        self.assertNotContains(r, 'id="topo-pre-criacao"')
        self.assertContains(r, 'id="plano-tipo"')

    def test_busca_so_escolhe_a_meta_e_leva_ao_topo_novo(self):
        """05/11/2026: na busca, o resto da ficha fica escondido até escolher região, mês e meta;
        o JS então vai pro link da linha (topo novo)."""
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_novo'))
        self.assertContains(r, 'Escolha a região, o mês e a meta para abrir a ficha')
        self.assertContains(r, 'id="url-relatorio-novo"')
        self.assertContains(r, 'id="botao-salvar-novo" hidden')
        h = r.content.decode()
        self.assertIn('<div class="panel" hidden>', h[:h.index('2. Execução e acompanhamento')][-80:])

    def test_topo_novo_traz_o_processo_decisorio(self):
        """05/11/2026 (achado do João): pela linha da Meta 7, o topo novo não mostrava o seletor do
        processo decisório — faltava a área que o script preenche."""
        meta_prazo.objects.create(meta_padrao_monitoramento=self.meta_pad, n_entrega=1, rotulo='(1) Priorização de danos')
        url = reverse('portal:relatorio_novo') + f'?regiao={self.r3.id}&mes=2026-09&meta={self.meta_pad.id}'
        r = self.entrar(self.user_nacab).get(url)
        h = r.content.decode()
        topo = h[h.index('id="topo-pre-criacao"'):h.index('<div hidden>')]
        self.assertIn('id="entrega-extra" data-sem-data-prevista="1"', topo)
        self.assertIn('id="meta-desc"', topo)
        self.assertEqual(h.count('id="meta-desc"'), 1)
        self.assertContains(r, '(1) Prioriza')   # vai no JSON que monta o seletor (acento escapado)

    def test_link_da_linha_e_post_com_erro_mostram_a_ficha_inteira(self):
        url = reverse('portal:relatorio_novo') + f'?regiao={self.r3.id}&mes=2026-09&meta={self.meta_pad.id}'
        r = self.entrar(self.user_nacab).get(url)
        self.assertNotContains(r, 'id="url-relatorio-novo"')
        self.assertNotContains(r, 'id="botao-salvar-novo" hidden')
        r = self.entrar(self.user_nacab).post(reverse('portal:relatorio_novo'), {'regiao': self.r3.id})
        self.assertNotContains(r, 'id="url-relatorio-novo"')
        self.assertNotContains(r, 'id="botao-salvar-novo" hidden')
