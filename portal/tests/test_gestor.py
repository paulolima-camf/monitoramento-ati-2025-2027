# -*- coding: utf-8 -*-
"""Gestor da ATI (decisão do Paulo, 02/11/2026).

O gestor tem tudo o que o usuário de ATI tem e, só ele na ATI: vê a Conferência e envia o
relatório mensal — inclusive a "Enviar devolutiva". O analista escreve e salva rascunho; a
responsabilidade do envio é do gestor. Pode haver mais de um por ATI.

No cenário, `user_nacab` é gestor e `analista_nacab` não (ver `base.py`). Esconder botão não
basta: cada recusa é testada também no POST/GET direto, como quem digita a URL.
"""
from io import StringIO

from django.contrib.auth.models import Group
from django.core.management import call_command
from django.urls import reverse

from camf.models import registro_entrega, registro_entrega_historico, meta_prazo
from portal.views import GRUPO_GESTOR_ATI

from .test_sprint1_relatorio import CenarioDevolucao

URL_CONFERENCIA = reverse('portal:conferencia')


class ConferenciaSoDoGestor(CenarioDevolucao):

    def test_analista_e_recusado_mesmo_digitando_a_url(self):
        r = self.entrar(self.analista_nacab).get(URL_CONFERENCIA)
        self.assertRedirects(r, reverse('portal:dashboard'))

    def test_analista_nao_ve_o_link_na_barra_lateral(self):
        r = self.entrar(self.analista_nacab).get(reverse('portal:dashboard'))
        self.assertNotContains(r, f'href="{URL_CONFERENCIA}"')

    def test_gestor_ve_a_tela_e_o_link(self):
        c = self.entrar(self.user_nacab)
        self.assertEqual(c.get(URL_CONFERENCIA).status_code, 200)
        self.assertContains(c.get(reverse('portal:dashboard')), f'href="{URL_CONFERENCIA}"')

    def test_camf_continua_vendo(self):
        self.assertEqual(self.entrar(self.user_camf).get(URL_CONFERENCIA).status_code, 200)


class EnvioSoDoGestor(CenarioDevolucao):

    def _rascunho(self):
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-09-15')
        return registro_entrega.objects.create(
            id_externo='g1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09',
            situacao_execucao='nao_iniciada', situacao_prazo='dentro')

    def test_analista_nao_envia_pelo_post_direto(self):
        reg = self._rascunho()
        r = self.entrar(self.analista_nacab).post(
            reverse('portal:relatorio_enviar', args=[reg.pk]), follow=True)
        self.assertContains(r, 'gestor da ATI')
        reg.refresh_from_db()
        self.assertIsNone(reg.enviado_em)
        self.assertFalse(registro_entrega_historico.objects.filter(
            registro_entrega=reg, tipo_evento='enviado').exists())

    def test_panorama_do_analista_mostra_aguardando_no_lugar_do_botao(self):
        self._rascunho()
        r = self.entrar(self.analista_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertContains(r, 'Aguardando o gestor enviar')
        self.assertNotContains(r, 'class="inline-form form-enviar"')

    def test_panorama_do_gestor_tem_o_botao(self):
        self._rascunho()
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertContains(r, 'class="inline-form form-enviar"')
        self.assertNotContains(r, 'Aguardando o gestor enviar')

    def test_analista_escreve_gestor_envia_e_o_nome_do_analista_fica(self):
        """Antes de 02/11 o envio gravava `preenchido_por = quem clicou`: com o gestor enviando,
        o nome de quem escreveu seria trocado pelo do gestor."""
        reg = self._rascunho()
        self.entrar(self.analista_nacab).post(
            reverse('portal:relatorio_editar', args=[reg.pk]), {'situacao_execucao': 'em_andamento'})
        reg.refresh_from_db()
        self.assertEqual(reg.situacao_execucao, 'em_andamento')
        self.assertEqual(reg.preenchido_por, self.analista_nacab)

        self.entrar(self.user_nacab).post(reverse('portal:relatorio_enviar', args=[reg.pk]))
        reg.refresh_from_db()
        self.assertIsNotNone(reg.enviado_em)
        self.assertEqual(reg.preenchido_por, self.analista_nacab)
        self.assertTrue(registro_entrega_historico.objects.filter(
            registro_entrega=reg, tipo_evento='enviado', usuario=self.user_nacab).exists())


class DevolutivaSoDoGestor(CenarioDevolucao):

    def setUp(self):
        self.reg = self._recusar_criterio_e_devolver(self._enviado())
        self.url = reverse('portal:relatorio_editar', args=[self.reg.pk])

    def test_analista_salva_rascunho_mas_nao_ve_enviar_devolutiva(self):
        r = self.entrar(self.analista_nacab).get(self.url)
        self.assertContains(r, 'Salvar rascunho')
        self.assertNotContains(r, 'Enviar devolutiva')
        self.assertContains(r, 'o gestor da ATI envia a devolutiva')

    def test_analista_nao_envia_devolutiva_pelo_post_direto(self):
        self.entrar(self.analista_nacab).post(reverse('portal:relatorio_enviar', args=[self.reg.pk]))
        self.reg.refresh_from_db()
        self.assertIsNone(self.reg.enviado_em)

    def test_gestor_envia_devolutiva(self):
        c = self.entrar(self.user_nacab)
        self.assertContains(c.get(self.url), 'Enviar devolutiva')
        c.post(reverse('portal:relatorio_enviar', args=[self.reg.pk]))
        self.reg.refresh_from_db()
        self.assertIsNotNone(self.reg.enviado_em)


class GrupoCriadoPeloSeed(CenarioDevolucao):

    def test_seed_cria_o_grupo_sem_permissoes(self):
        Group.objects.filter(name=GRUPO_GESTOR_ATI).delete()
        call_command('seed_grupos_permissoes', stdout=StringIO())
        grupo = Group.objects.get(name=GRUPO_GESTOR_ATI)
        self.assertFalse(grupo.permissions.exists())

    def test_check_acusa_quando_o_grupo_falta(self):
        call_command('seed_grupos_permissoes', stdout=StringIO())
        Group.objects.filter(name=GRUPO_GESTOR_ATI).delete()
        with self.assertRaises(SystemExit):
            call_command('seed_grupos_permissoes', '--check', stdout=StringIO(), stderr=StringIO())
        self.assertFalse(Group.objects.filter(name=GRUPO_GESTOR_ATI).exists())


class EnvioEmLote(CenarioDevolucao):
    """04/11/2026 (mockup aprovado): o gestor envia várias fichas de uma vez pela tela Relatório
    mensal — mesma regra do envio de uma ficha."""

    def _rascunhos(self):
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-09-15')
        return [registro_entrega.objects.create(
            id_externo=f'lote{i}', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio=f'2026-0{i}',
            situacao_execucao='nao_iniciada', situacao_prazo='dentro') for i in (8, 9)]

    def test_gestor_envia_varias_de_uma_vez(self):
        regs = self._rascunhos()
        r = self.entrar(self.user_nacab).post(reverse('portal:relatorio_enviar_lote'), {
            'mes': '2026-09', 'registros': [str(x.pk) for x in regs]}, follow=True)
        self.assertContains(r, '2 ficha(s) enviada(s)')
        for x in regs:
            x.refresh_from_db()
            self.assertIsNotNone(x.enviado_em)
            self.assertTrue(registro_entrega_historico.objects.filter(
                registro_entrega=x, tipo_evento='enviado', usuario=self.user_nacab).exists())

    def test_analista_nao_envia_em_lote(self):
        regs = self._rascunhos()
        r = self.entrar(self.analista_nacab).post(reverse('portal:relatorio_enviar_lote'), {
            'mes': '2026-09', 'registros': [str(x.pk) for x in regs]}, follow=True)
        self.assertContains(r, 'gestor da ATI')
        self.assertFalse(registro_entrega.objects.filter(pk__in=[x.pk for x in regs], enviado_em__isnull=False).exists())

    def test_lote_ignora_ficha_ja_enviada_e_de_outra_ati(self):
        regs = self._rascunhos()
        enviada = self._enviado(id_externo='ja')
        momento = enviada.enviado_em
        self.entrar(self.user_nacab).post(reverse('portal:relatorio_enviar_lote'), {
            'registros': [str(regs[0].pk), str(enviada.pk), '999999']})
        enviada.refresh_from_db()
        self.assertEqual(enviada.enviado_em, momento)
        regs[0].refresh_from_db()
        self.assertIsNotNone(regs[0].enviado_em)


class CaixaDoLoteNaTela(CenarioDevolucao):
    """Paulo, 05/11/2026: num mês sem nada preenchido a coluna da caixinha ficava vazia, e o envio
    em lote parecia ter sumido. Agora toda linha tem caixa para o gestor — desabilitada, com o
    motivo, quando a ficha não entra no lote — e só a descrição abre a ficha."""

    def _prazo(self):
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-09-15')

    def test_meta_sem_ficha_tem_caixa_desabilitada_com_motivo(self):
        self._prazo()
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertContains(r, 'class="sel-lote-off" disabled title="Preencha a ficha antes de enviar"')
        self.assertNotContains(r, 'class="sel-lote" name="registros"')

    def test_rascunho_tem_caixa_habilitada(self):
        self._prazo()
        reg = registro_entrega.objects.create(
            id_externo='cx1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09',
            situacao_execucao='nao_iniciada', situacao_prazo='dentro')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertContains(r, f'class="sel-lote" name="registros" value="{reg.pk}"')

    def test_analista_nao_ve_caixa_nenhuma(self):
        self._prazo()
        r = self.entrar(self.analista_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertNotContains(r, '<input type="checkbox" class="sel-lote')

    def test_barra_comeca_escondida_e_a_linha_nao_e_link(self):
        self._prazo()
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertContains(r, 'id="barra-lote" role="region" aria-label="Envio em lote" hidden>')
        tabela_mensal = r.content.decode().split('id="dlg-lote"', 1)[1]
        self.assertNotIn('data-href=', tabela_mensal)
        self.assertIn('class="link-meta" href="', tabela_mensal)
