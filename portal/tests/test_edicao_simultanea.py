# -*- coding: utf-8 -*-
"""Duas pessoas na mesma ficha do relatório mensal (decisão do Paulo, 05/11/2026).

Os três primeiros cenários são os que perdiam dado antes desta versão (reproduzidos em 05/11):
textos em campos diferentes, "Salvar rascunho" de uma tela velha e o aviso de sobrescrita
desligado pelo salvamento automático. Ver `portal/edicao_campo.py`.

No cenário, `user_nacab` é gestor e `analista_nacab` não (ver `base.py`) — aqui eles são "X" e "Y".
"""
from datetime import timedelta

from django.test import Client
from django.urls import reverse
from django.utils import timezone

from camf.models import (meta_prazo, registro_entrega, registro_entrega_campo_em_edicao,
                         registro_entrega_edicao)
from portal import edicao_campo

from .test_sprint1_relatorio import CenarioDevolucao

TEXTOS_VAZIOS = {c: '' for c in edicao_campo.CAMPOS_TRAVAVEIS}


class Base(CenarioDevolucao):

    def setUp(self):
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-09-15')
        self.reg = registro_entrega.objects.create(
            id_externo='es1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09',
            situacao_execucao='em_andamento', situacao_prazo='dentro')
        self.url = reverse('portal:relatorio_editar', args=[self.reg.pk])
        self.url_campo = reverse('portal:relatorio_campo', args=[self.reg.pk])
        self.url_estado = reverse('portal:relatorio_estado', args=[self.reg.pk])
        # Dois navegadores de verdade: `self.entrar` reaproveita o mesmo `self.client`.
        self.x, self.y = Client(), Client()
        self.x.force_login(self.user_nacab)
        self.y.force_login(self.analista_nacab)

    def campo(self, cliente, acao, campo, **extra):
        return cliente.post(self.url_campo, {'acao': acao, 'campo': campo, **extra}).json()

    def salvar(self, cliente, campo, valor, base=''):
        return self.campo(cliente, 'salvar', campo, valor=valor, base=base)

    def base_da_tela(self, cliente):
        """O que a tela recebe ao carregar (e manda de volta como `base_*`)."""
        return cliente.get(self.url).context['edicao_config']['base']

    def post_formulario(self, cliente, base, **mudancas):
        """Simula o "Salvar rascunho" da tela nova: o formulário inteiro, como estava na tela
        (= a base), com as `mudancas` por cima, mais `mesclar=1` e os `base_*`."""
        dados = {k: v for k, v in base.items() if not isinstance(v, list)}
        dados.update(mudancas)
        for chk in edicao_campo.CHECKBOXES:
            if not dados.get(chk):
                dados.pop(chk, None)
        dados['mesclar'] = '1'
        for k, v in base.items():
            if isinstance(v, list):
                dados['base_' + k] = v
                dados['base_' + k + '_veio'] = '1'
                dados.setdefault(k, v)
            else:
                dados['base_' + k] = v
        return cliente.post(self.url, dados, follow=True)


class CamposDeTextoDiferentes(Base):

    def test_cada_um_salva_o_seu_campo_e_nenhum_apaga_o_outro(self):
        """O bug: o salvamento automático mandava os 7 textos e a tela velha de Y apagava a
        Metodologia de X."""
        self.assertTrue(self.salvar(self.x, 'metodologia', 'TEXTO DE X')['ok'])
        self.assertTrue(self.salvar(self.y, 'desafios', 'TEXTO DE Y')['ok'])
        self.reg.refresh_from_db()
        self.assertEqual(self.reg.metodologia, 'TEXTO DE X')
        self.assertEqual(self.reg.desafios, 'TEXTO DE Y')

    def test_salvar_um_campo_entra_na_trilha_de_auditoria(self):
        self.salvar(self.x, 'metodologia', 'TEXTO DE X')
        e = registro_entrega_edicao.objects.get(registro_entrega=self.reg, campo='metodologia')
        self.assertEqual((e.usuario, e.valor_novo, e.origem), (self.user_nacab, 'TEXTO DE X', 'ati'))


class BloqueioDoCampo(Base):

    def test_quem_clica_fica_com_o_campo_e_o_outro_ve_a_frase(self):
        self.assertTrue(self.campo(self.x, 'pegar', 'metodologia')['ok'])
        r = self.campo(self.y, 'pegar', 'metodologia')
        self.assertFalse(r['ok'])
        self.assertEqual(r['frase'], f'Usuário {self.user_nacab.username} está editando esse campo')

    def test_quem_nao_tem_o_campo_nao_salva_nele(self):
        self.campo(self.x, 'pegar', 'metodologia')
        r = self.salvar(self.y, 'metodologia', 'Y por cima')
        self.assertEqual(r['motivo'], 'travado')
        self.reg.refresh_from_db()
        self.assertIsNone(self.reg.metodologia)

    def test_campos_diferentes_nao_se_bloqueiam(self):
        self.campo(self.x, 'pegar', 'metodologia')
        self.assertTrue(self.campo(self.y, 'pegar', 'desafios')['ok'])

    def test_bloqueio_sem_renovacao_vence_e_outro_pode_pegar(self):
        self.campo(self.x, 'pegar', 'metodologia')
        registro_entrega_campo_em_edicao.objects.update(
            renovado_em=timezone.now() - timedelta(seconds=edicao_campo.SEGUNDOS_TRAVA + 5))
        self.assertTrue(self.campo(self.y, 'pegar', 'metodologia')['ok'])
        self.assertEqual(registro_entrega_campo_em_edicao.objects.get().usuario, self.analista_nacab)

    def test_soltar_libera_e_so_solta_o_proprio(self):
        self.campo(self.x, 'pegar', 'metodologia')
        self.campo(self.y, 'soltar', 'metodologia')          # Y não solta o de X
        self.assertFalse(self.campo(self.y, 'pegar', 'metodologia')['ok'])
        self.campo(self.x, 'soltar', 'metodologia')
        self.assertTrue(self.campo(self.y, 'pegar', 'metodologia')['ok'])

    def test_soltar_sem_campo_solta_todos_da_pessoa(self):
        """Ao fechar a aba a tela manda `soltar` sem campo."""
        self.campo(self.x, 'pegar', 'metodologia')
        self.campo(self.x, 'pegar', 'desafios')
        self.campo(self.x, 'soltar', '')
        self.assertFalse(registro_entrega_campo_em_edicao.objects.exists())

    def test_campo_fora_da_lista_e_recusado(self):
        r = self.x.post(self.url_campo, {'acao': 'pegar', 'campo': 'nota_item'})
        self.assertEqual(r.status_code, 400)


class ConferenciaPorValor(Base):

    def test_se_o_banco_mudou_desde_que_a_pessoa_comecou_nao_grava(self):
        """Bloqueio de X venceu, Y editou no meio: o salvamento atrasado de X não apaga o de Y."""
        self.salvar(self.y, 'metodologia', 'Y salvou')
        self.campo(self.y, 'soltar', 'metodologia')
        r = self.salvar(self.x, 'metodologia', 'X atrasado', base='')
        self.assertEqual((r['ok'], r['motivo'], r['valor_atual']), (False, 'mudou', 'Y salvou'))
        self.reg.refresh_from_db()
        self.assertEqual(self.reg.metodologia, 'Y salvou')

    def test_com_a_base_certa_grava(self):
        self.salvar(self.y, 'metodologia', 'Y salvou')
        self.campo(self.y, 'soltar', 'metodologia')
        self.assertTrue(self.salvar(self.x, 'metodologia', 'X continuou', base='Y salvou')['ok'])


class SalvarRascunhoMesclado(Base):

    def test_tela_velha_nao_desfaz_a_execucao_de_outra_pessoa(self):
        """O bug: X mudou a Execução; Y, com a tela antiga, salvou um texto e a Execução voltou."""
        base_y = self.base_da_tela(self.y)
        base_x = self.base_da_tela(self.x)
        self.post_formulario(self.x, base_x, situacao_execucao='nao_iniciada')
        self.reg.refresh_from_db()
        self.assertEqual(self.reg.situacao_execucao, 'nao_iniciada')
        self.post_formulario(self.y, base_y, desafios='Y escreveu')
        self.reg.refresh_from_db()
        self.assertEqual(self.reg.situacao_execucao, 'nao_iniciada')
        self.assertEqual(self.reg.desafios, 'Y escreveu')

    def test_tela_velha_nao_apaga_texto_salvo_por_outra_pessoa(self):
        base_y = self.base_da_tela(self.y)
        self.salvar(self.x, 'metodologia', 'TEXTO DE X')
        self.campo(self.x, 'soltar', 'metodologia')
        self.post_formulario(self.y, base_y, situacao_prazo='fora')
        self.reg.refresh_from_db()
        self.assertEqual(self.reg.metodologia, 'TEXTO DE X')
        self.assertEqual(self.reg.situacao_prazo, 'fora')

    def test_campo_bloqueado_por_outra_pessoa_fica_com_o_valor_do_banco(self):
        base_y = self.base_da_tela(self.y)
        self.campo(self.x, 'pegar', 'metodologia')
        self.post_formulario(self.y, base_y, metodologia='Y tentou por cima')
        self.reg.refresh_from_db()
        self.assertIsNone(self.reg.metodologia)

    def test_quem_salva_e_avisado_de_quem_esta_editando(self):
        base_y = self.base_da_tela(self.y)
        self.campo(self.x, 'pegar', 'desafios')
        r = self.post_formulario(self.y, base_y, situacao_prazo='fora')
        self.assertContains(r, f'usuário {self.user_nacab.username} está editando o campo '
                               f'&quot;Desafios e dificuldades&quot;')

    def test_checkbox_que_a_pessoa_nao_mexeu_nao_desmarca(self):
        registro_entrega.objects.filter(pk=self.reg.pk).update(necessita_acomp_camf=False)
        base_y = self.base_da_tela(self.y)
        registro_entrega.objects.filter(pk=self.reg.pk).update(necessita_acomp_camf=True)
        self.post_formulario(self.y, base_y, desafios='Y')
        self.reg.refresh_from_db()
        self.assertTrue(self.reg.necessita_acomp_camf)

    def test_tela_antiga_sem_mesclar_continua_com_o_aviso_de_sobrescrita(self):
        """Aba aberta antes desta versão: sem `mesclar`, vale o token de versão de 27/10."""
        token = self.y.get(self.url).context['dt_atualizacao_token']
        self.salvar(self.x, 'metodologia', 'X')
        r = self.y.post(self.url, {'dt_atualizacao_esperada': token, 'situacao_execucao': 'concluida'},
                        follow=True)
        self.assertContains(r, 'Outra pessoa salvou este relatório')


class EnviarEsperaQuemEstaDigitando(Base):

    def test_envio_barrado_enquanto_outra_pessoa_digita(self):
        self.campo(self.y, 'pegar', 'desafios')
        r = self.x.post(reverse('portal:relatorio_enviar', args=[self.reg.pk]), follow=True)
        self.assertContains(r, 'Ainda não dá para enviar')
        self.reg.refresh_from_db()
        self.assertIsNone(self.reg.enviado_em)

    def test_bloqueio_vencido_nao_barra(self):
        self.campo(self.y, 'pegar', 'desafios')
        registro_entrega_campo_em_edicao.objects.update(renovado_em=timezone.now() - timedelta(minutes=5))
        self.x.post(reverse('portal:relatorio_enviar', args=[self.reg.pk]))
        self.reg.refresh_from_db()
        self.assertIsNotNone(self.reg.enviado_em)

    def test_campo_aberto_pelo_proprio_gestor_nao_barra(self):
        self.campo(self.x, 'pegar', 'desafios')
        self.x.post(reverse('portal:relatorio_enviar', args=[self.reg.pk]))
        self.reg.refresh_from_db()
        self.assertIsNotNone(self.reg.enviado_em)

    def test_lote_deixa_de_fora_a_ficha_em_edicao(self):
        self.campo(self.y, 'pegar', 'desafios')
        r = self.x.post(reverse('portal:relatorio_enviar_lote'),
                        {'mes': '2026-09', 'registros': [str(self.reg.pk)]}, follow=True)
        self.assertContains(r, 'alguém ainda está digitando')
        self.reg.refresh_from_db()
        self.assertIsNone(self.reg.enviado_em)


class ConsultaDeEstado(Base):

    def test_mostra_o_campo_dos_outros_e_o_texto_salvo(self):
        self.campo(self.x, 'pegar', 'metodologia')
        self.salvar(self.x, 'metodologia', 'TEXTO DE X')
        j = self.y.post(self.url_estado).json()
        self.assertEqual(j['travas'], {'metodologia': f'Usuário {self.user_nacab.username} está editando esse campo'})
        self.assertEqual(j['valores']['metodologia'], 'TEXTO DE X')
        self.assertEqual(j['ultimos']['metodologia']['usuario'], self.user_nacab.username)

    def test_nao_lista_o_proprio_campo(self):
        self.campo(self.x, 'pegar', 'metodologia')
        self.assertEqual(self.x.post(self.url_estado).json()['travas'], {})

    def test_ativo_renova_o_bloqueio(self):
        self.campo(self.x, 'pegar', 'metodologia')
        antigo = timezone.now() - timedelta(seconds=10)
        registro_entrega_campo_em_edicao.objects.update(renovado_em=antigo)
        j = self.x.post(self.url_estado, {'campo': 'metodologia', 'ativo': '1'}).json()
        self.assertEqual(j['minha'], 'metodologia')
        self.assertGreater(registro_entrega_campo_em_edicao.objects.get().renovado_em, antigo)

    def test_parado_nao_renova(self):
        """Decisão 2: depois de 1 minuto sem digitar a tela manda `ativo` vazio — e o bloqueio
        deixa de ser renovado."""
        self.campo(self.x, 'pegar', 'metodologia')
        antigo = timezone.now() - timedelta(seconds=10)
        registro_entrega_campo_em_edicao.objects.update(renovado_em=antigo)
        self.x.post(self.url_estado, {'campo': 'metodologia', 'ativo': ''})
        self.assertEqual(registro_entrega_campo_em_edicao.objects.get().renovado_em, antigo)

    def test_ficha_enviada_avisa_a_tela(self):
        registro_entrega.objects.filter(pk=self.reg.pk).update(enviado_em=timezone.now())
        r = self.y.post(self.url_estado)
        self.assertEqual(r.status_code, 409)
        self.assertTrue(r.json()['enviado'])

    def test_so_post(self):
        self.assertEqual(self.y.get(self.url_estado).status_code, 405)


class TelaDaFicha(Base):

    def test_campo_ja_bloqueado_vem_na_configuracao_da_tela(self):
        self.campo(self.x, 'pegar', 'metodologia')
        cfg = self.y.get(self.url).context['edicao_config']
        self.assertEqual(cfg['travas'], {'metodologia': f'Usuário {self.user_nacab.username} está editando esse campo'})
        self.assertEqual(cfg['segundos_parado'], 60)

    def test_ficha_enviada_nao_tem_edicao_por_campo(self):
        registro_entrega.objects.filter(pk=self.reg.pk).update(enviado_em=timezone.now())
        r = self.y.get(self.url)
        self.assertIsNone(r.context['edicao_config'])
        self.assertNotContains(r, 'id="edicao-config"')


class AnexoNaoApagaTextoDosOutros(Base):

    def test_mini_formulario_com_mesclar_nao_sobrescreve(self):
        """Anexar arquivo leva junto os textos da tela: com a tela velha de Y, isso apagaria o que
        X salvou."""
        self.salvar(self.x, 'metodologia', 'TEXTO DE X')
        self.campo(self.x, 'soltar', 'metodologia')
        dados = {'acao': 'remover_evidencia', 'evidencia_id': '0', 'mesclar': '1',
                 'situacao_execucao': 'em_andamento', 'base_situacao_execucao': 'em_andamento',
                 **TEXTOS_VAZIOS, **{'base_' + c: '' for c in TEXTOS_VAZIOS}}
        self.y.post(self.url, dados)
        self.reg.refresh_from_db()
        self.assertEqual(self.reg.metodologia, 'TEXTO DE X')


class DevolucaoRestrita(Base):

    def setUp(self):
        super().setUp()
        self.reg = self._recusar_criterio_e_devolver(self._enviado(id_externo='dev-es'))
        self.url_campo = reverse('portal:relatorio_campo', args=[self.reg.pk])

    def test_so_o_comentario_da_entrega_e_editavel(self):
        self.assertEqual(self.x.post(self.url_campo, {'acao': 'pegar', 'campo': 'metodologia'}).status_code, 403)
        self.assertTrue(self.campo(self.x, 'pegar', 'comentario_entrega_ati')['ok'])
