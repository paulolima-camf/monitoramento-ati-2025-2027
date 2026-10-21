# -*- coding: utf-8 -*-
"""Sprint 2 do backlog de 20/10/2026 — e-mail (demandas.md da raiz).

US-1.1 (envio sem quebrar a ação), US-2.1 (aviso de devolução), US-3.1 (esqueci minha senha) e
US-3.2 (verificação em duas etapas por e-mail, com "lembrar este navegador por 30 dias").

Os e-mails vão para a caixa em memória do Django (`mail.outbox`) — nenhum sai de verdade.
"""
import re
import time
from datetime import date
from io import StringIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.management import call_command
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from ati_camf.models import instituicao_regiao
from camf.models import registro_entrega
from portal import acesso, emails

from .base import SENHA_DE_TESTE, CenarioPortal
from .test_relatorio import MonitoramentoBase


def _codigo_do_ultimo_email():
    return re.search(r'\b(\d{6})\b', mail.outbox[-1].body).group(1)


class EnvioNaoQuebraAAcao(CenarioPortal):
    """US-1.1."""

    def test_falha_de_smtp_vira_zero_enviados_nao_excecao(self):
        with mock.patch('django.core.mail.backends.locmem.EmailBackend.send_messages',
                        side_effect=OSError('smtp fora')):
            self.assertEqual(emails.enviar('x', ['a@b.org'], 'portal/email/codigo_acesso.txt',
                                           {'codigo': '1', 'minutos': 10}), 0)

    def test_um_email_por_destinatario(self):
        n = emails.enviar('x', ['a@b.org', 'c@d.org'], 'portal/email/codigo_acesso.txt',
                          {'codigo': '1', 'minutos': 10})
        self.assertEqual(n, 2)
        self.assertEqual([m.to for m in mail.outbox], [['a@b.org'], ['c@d.org']])


class AvisoDeDevolucao(MonitoramentoBase):
    """US-2.1."""

    def setUp(self):
        # a NACAB atende R3 (vínculo vigente — é por ele que se acha a ATI do registro)
        instituicao_regiao.objects.get_or_create(instituicao=self.nacab, regiao=self.r3,
                                                 defaults={'dt_inicio': date(2025, 7, 16)})
        self.user_nacab.email = 'rodrigo@nacab.org'; self.user_nacab.save()
        self.reg = registro_entrega.objects.create(
            id_externo='d1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida',
            situacao_prazo='dentro', status='incompleto', enviado_em=timezone.now())

    def _devolver(self):
        return self.entrar(self.user_camf).post(reverse('portal:revisao_devolver'), {
            'periodo': '2026-09', 'devolver': [str(self.reg.pk)], 'prazo_dias': '10'}, follow=True)

    def test_usuario_da_ati_recebe_email_sem_nota(self):
        self._devolver()
        self.assertEqual(len(mail.outbox), 1)
        m = mail.outbox[0]
        self.assertEqual(m.to, ['rodrigo@nacab.org'])
        self.assertIn('Meta 7', m.body)
        self.assertIn('/portal/relatorio/?mes=2026-09', m.body)
        self.assertNotIn('nota', m.body.lower())

    def test_usuario_sem_email_vira_aviso_para_a_camf(self):
        self.user_nacab.email = ''; self.user_nacab.save()
        r = self._devolver()
        self.assertEqual(len(mail.outbox), 0)
        self.assertContains(r, 'sem e-mail cadastrado')
        self.assertContains(r, 'user.nacab')

    def test_falha_de_envio_nao_desfaz_a_devolucao(self):
        with mock.patch('django.core.mail.backends.locmem.EmailBackend.send_messages',
                        side_effect=OSError('smtp fora')):
            r = self._devolver()
        self.reg.refresh_from_db()
        self.assertIsNone(self.reg.enviado_em)   # devolvida mesmo assim
        self.assertContains(r, 'não pôde ser enviado')

    def test_outra_ati_nao_recebe(self):
        self.user_guaicuy.email = 'x@guaicuy.org'; self.user_guaicuy.save()
        self._devolver()
        self.assertEqual([m.to for m in mail.outbox], [['rodrigo@nacab.org']])


class EsqueciMinhaSenha(CenarioPortal):
    """US-3.1."""

    def setUp(self):
        self.user_nacab.email = 'rodrigo@nacab.org'; self.user_nacab.save()

    def test_fluxo_completo_e_link_de_uso_unico(self):
        r = self.client.post(reverse('portal:recuperar_senha'), {'email': 'rodrigo@nacab.org'})
        self.assertRedirects(r, reverse('portal:recuperar_senha_enviado'))
        link = re.search(r'https?://\S+', mail.outbox[0].body).group(0)
        caminho = link.split('testserver', 1)[1]
        r = self.client.get(caminho, follow=True)   # o Django troca o token por um marcador na sessão
        nova = 'Outra-Senha-de-Teste#2027'
        r = self.client.post(r.redirect_chain[-1][0], {'new_password1': nova, 'new_password2': nova})
        self.assertRedirects(r, reverse('portal:redefinir_senha_ok'))
        self.user_nacab.refresh_from_db()
        self.assertTrue(self.user_nacab.check_password(nova))
        # o mesmo link não serve de novo
        self.client.logout()
        r = self.client.get(caminho, follow=True)
        self.assertFalse(r.context['validlink'])

    def test_resposta_igual_para_email_inexistente(self):
        r = self.client.post(reverse('portal:recuperar_senha'), {'email': 'ninguem@x.org'})
        self.assertRedirects(r, reverse('portal:recuperar_senha_enviado'))
        self.assertEqual(len(mail.outbox), 0)

    def test_login_mostra_o_link(self):
        self.assertContains(self.client.get(reverse('portal:login')), 'Esqueci minha senha')

    @override_settings(EMAIL_CONFIGURADO=False)
    def test_sem_email_configurado_nao_anuncia_o_recurso(self):
        """A antiga trava de test_senha.py: sem e-mail, ninguém pode ver "enviamos um e-mail"."""
        self.assertNotContains(self.client.get(reverse('portal:login')), 'Esqueci minha senha')
        r = self.client.post(reverse('portal:recuperar_senha'), {'email': 'rodrigo@nacab.org'})
        self.assertContains(r, 'ainda não está ativa')
        self.assertEqual(len(mail.outbox), 0)


@override_settings(DOIS_FATORES_ATIVO=True)
class VerificacaoEmDuasEtapas(CenarioPortal):
    """US-3.2."""

    def setUp(self):
        self.user_nacab.email = 'rodrigo@nacab.org'; self.user_nacab.save()

    def _senha(self, user='user.nacab', **extra):
        return self.client.post(reverse('portal:login'),
                                {'username': user, 'password': SENHA_DE_TESTE, **extra})

    def _logado(self):
        return '_auth_user_id' in self.client.session

    def test_senha_certa_nao_loga_ate_o_codigo(self):
        r = self._senha()
        self.assertRedirects(r, reverse('portal:verificar_codigo'))
        self.assertFalse(self._logado())
        self.assertEqual(mail.outbox[0].to, ['rodrigo@nacab.org'])
        r = self.client.post(reverse('portal:verificar_codigo'), {'codigo': _codigo_do_ultimo_email()})
        self.assertRedirects(r, reverse('portal:dashboard'))
        self.assertTrue(self._logado())

    def test_cinco_tentativas_e_acabou(self):
        self._senha()
        certo = _codigo_do_ultimo_email()
        errado = '000000' if certo != '000000' else '111111'
        for _ in range(acesso.MAX_TENTATIVAS):
            self.client.post(reverse('portal:verificar_codigo'), {'codigo': errado})
        r = self.client.post(reverse('portal:verificar_codigo'), {'codigo': certo})
        self.assertContains(r, 'Tentativas esgotadas')
        self.assertFalse(self._logado())

    def test_codigo_expira(self):
        self._senha()
        codigo = _codigo_do_ultimo_email()
        with mock.patch('portal.acesso.time.time', return_value=time.time() + acesso.VALIDADE_CODIGO_S + 1):
            r = self.client.post(reverse('portal:verificar_codigo'), {'codigo': codigo})
        self.assertContains(r, 'expirou')
        self.assertFalse(self._logado())

    def test_lembrar_navegador_pula_o_codigo_ate_trocar_a_senha(self):
        self._senha()
        self.client.post(reverse('portal:verificar_codigo'),
                         {'codigo': _codigo_do_ultimo_email(), 'lembrar': '1'})
        self.assertIn(acesso.COOKIE_LEMBRAR, self.client.cookies)
        self.client.get(reverse('portal:logout'))   # o cookie do navegador sobrevive ao logout
        # (não `client.logout()`: o do cliente de teste apaga TODOS os cookies, o navegador não)
        mail.outbox.clear()
        self._senha()
        self.assertTrue(self._logado())
        self.assertEqual(len(mail.outbox), 0)
        # trocou a senha → o navegador lembrado deixa de valer
        self.client.get(reverse('portal:logout'))
        u = get_user_model().objects.get(username='user.nacab')
        u.set_password(SENHA_DE_TESTE); u.save()   # mesmo texto, hash novo (sal novo)
        r = self._senha()
        self.assertRedirects(r, reverse('portal:verificar_codigo'))

    def test_cookie_de_um_usuario_nao_vale_para_outro(self):
        self._senha()
        self.client.post(reverse('portal:verificar_codigo'),
                         {'codigo': _codigo_do_ultimo_email(), 'lembrar': '1'})
        self.client.logout()
        self.user_guaicuy.email = 'g@guaicuy.org'; self.user_guaicuy.save()
        r = self._senha('user.guaicuy')
        self.assertRedirects(r, reverse('portal:verificar_codigo'))

    def test_conta_sem_email_recebe_explicacao(self):
        self.user_nacab.email = ''; self.user_nacab.save()
        r = self._senha()
        self.assertContains(r, 'não tem e-mail cadastrado')
        self.assertFalse(self._logado())

    def test_codigo_nao_fica_em_claro_na_sessao(self):
        self._senha()
        codigo = _codigo_do_ultimo_email()
        self.assertNotIn(codigo, str(dict(self.client.session)))

    def test_admin_passa_pelo_login_do_portal(self):
        r = self.client.get('/admin/')
        r = self.client.get(r.url)   # /admin/login/?next=/admin/
        self.assertTrue(r.url.startswith(reverse('portal:login')))
        r = self.client.post(r.url, {'username': 'user.camf', 'password': SENHA_DE_TESTE})
        # user.camf não tem e-mail → explicação, não admin
        self.assertContains(r, 'não tem e-mail cadastrado')

    def test_next_de_fora_do_site_e_ignorado(self):
        self._senha(next='https://site-falso.example/')
        r = self.client.post(reverse('portal:verificar_codigo'), {'codigo': _codigo_do_ultimo_email()})
        self.assertRedirects(r, reverse('portal:dashboard'))

    @override_settings(DOIS_FATORES_ATIVO=False)
    def test_desligada_loga_direto(self):
        self._senha()
        self.assertTrue(self._logado())
        self.assertEqual(len(mail.outbox), 0)


class AuditoriaDeContas(CenarioPortal):
    def test_aponta_conta_ativa_sem_email_e_sai_com_erro(self):
        saida = StringIO()
        with self.assertRaises(SystemExit):
            call_command('auditar_contas_email', stdout=saida)
        self.assertIn('user.nacab', saida.getvalue())

    def test_sai_limpo_quando_todos_tem_email(self):
        for u in get_user_model().objects.all():
            u.email = f'{u.username}@x.org'; u.save()
        saida = StringIO()
        call_command('auditar_contas_email', stdout=saida)
        self.assertIn('Toda conta ativa tem e-mail', saida.getvalue())
