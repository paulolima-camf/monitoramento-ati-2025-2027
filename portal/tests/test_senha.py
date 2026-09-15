# -*- coding: utf-8 -*-
"""A troca de senha no portal.

Dois detalhes que não se veem olhando a tela e que os testes fixam:

1. **Exige a senha ATUAL.** Sem isso, notebook deixado aberto vira troca de senha por quem passar
   na frente.
2. **`update_session_auth_hash`.** Trocar a senha invalida o hash da sessão — sem essa chamada a
   pessoa é deslogada no meio da operação, e a tela de login aparecendo depois de "salvar" parece
   erro quando na verdade deu certo.

NÃO existe "esqueci minha senha" ainda: não há `EMAIL_*` configurado e há contas ativas sem
e-mail. O `PasswordResetView` do Django diz "enviamos um e-mail" mesmo quando o endereço não
existe — de propósito, para não revelar contas —, então anunciar o recurso antes de o envio
funcionar faria a pessoa esperar por um e-mail que nunca chega.
"""
from django.contrib.auth import authenticate
from django.urls import reverse

from .base import SENHA_DE_TESTE, CenarioPortal

ATUAL = SENHA_DE_TESTE
NOVA = 'outra-apenas-para-teste-tambem-nao-e'


class TrocaDeSenha(CenarioPortal):

    def _postar(self, user, atual, nova1, nova2=None):
        c = self.entrar(user)
        return c.post(reverse('portal:alterar_senha'), {
            'old_password': atual,
            'new_password1': nova1,
            'new_password2': nova2 if nova2 is not None else nova1,
        })

    def test_troca_valida_funciona_e_a_senha_nova_vale(self):
        r = self._postar(self.user_nacab, ATUAL, NOVA)
        self.assertEqual(r.status_code, 302, 'a troca válida não redirecionou')
        self.user_nacab.refresh_from_db()
        self.assertIsNotNone(authenticate(username='user.nacab', password=NOVA),
                             'a senha nova não autentica')

    def test_a_senha_antiga_deixa_de_valer(self):
        self._postar(self.user_nacab, ATUAL, NOVA)
        self.assertIsNone(authenticate(username='user.nacab', password=ATUAL),
                          'a senha antiga continua autenticando')

    def test_a_sessao_sobrevive_a_troca(self):
        """O `update_session_auth_hash`. Sem ele, a pessoa cai na tela de login depois de salvar."""
        self._postar(self.user_nacab, ATUAL, NOVA)
        r = self.client.get(reverse('portal:dashboard'))
        self.assertEqual(r.status_code, 200,
                         'a sessão morreu na troca de senha — falta update_session_auth_hash')

    def test_senha_atual_errada_e_recusada(self):
        r = self._postar(self.user_nacab, 'ErradaDeProposito!1', NOVA)
        self.assertEqual(r.status_code, 200, 'deveria reexibir o formulário com erro')
        self.assertIsNone(authenticate(username='user.nacab', password=NOVA),
                          'trocou a senha SEM a senha atual correta')

    def test_confirmacao_divergente_e_recusada(self):
        r = self._postar(self.user_nacab, ATUAL, NOVA, 'OutraCoisa#2027$')
        self.assertEqual(r.status_code, 200)
        self.assertIsNone(authenticate(username='user.nacab', password=NOVA))

    def test_senhas_fracas_sao_recusadas_pelos_validadores(self):
        for fraca in ('123456', 'senha', 'user.nacab', 'abc'):
            with self.subTest(senha=fraca):
                r = self._postar(self.user_nacab, ATUAL, fraca)
                self.assertEqual(r.status_code, 200, f'"{fraca}" foi aceita')
                self.assertIsNone(authenticate(username='user.nacab', password=fraca))

    def test_anonimo_nao_alcanca_a_tela(self):
        self.client.logout()
        r = self.client.get(reverse('portal:alterar_senha'))
        self.assertEqual(r.status_code, 302)
        self.assertIn(reverse('portal:login'), r.url)


class RecuperacaoDeSenhaAindaNaoExiste(CenarioPortal):
    """Guarda deliberada: enquanto não houver SMTP, o fluxo não pode ser anunciado.

    Se alguém criar a rota sem configurar `EMAIL_*`, este teste falha e obriga a decisão a ser
    tomada junto — em vez de o Rodrigo ver "enviamos um e-mail" e nunca receber nada.
    """

    def test_nao_ha_rota_de_recuperacao_sem_email_configurado(self):
        from django.conf import settings
        from django.urls import NoReverseMatch

        tem_smtp = bool(getattr(settings, 'EMAIL_HOST', '')) and \
            settings.EMAIL_BACKEND != 'django.core.mail.backends.locmem.EmailBackend'
        try:
            reverse('portal:recuperar_senha')
            tem_rota = True
        except NoReverseMatch:
            tem_rota = False

        if tem_rota and not tem_smtp:
            self.fail('Existe rota de recuperação de senha e não há EMAIL_* configurado: a pessoa '
                      'veria "enviamos um e-mail" e nunca receberia nada.')
