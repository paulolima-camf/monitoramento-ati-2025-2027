# -*- coding: utf-8 -*-
"""A troca de senha no portal.

Dois detalhes que não se veem olhando a tela e que os testes fixam:

1. **Exige a senha ATUAL.** Sem isso, notebook deixado aberto vira troca de senha por quem passar
   na frente.
2. **`update_session_auth_hash`.** Trocar a senha invalida o hash da sessão — sem essa chamada a
   pessoa é deslogada no meio da operação, e a tela de login aparecendo depois de "salvar" parece
   erro quando na verdade deu certo.

O "esqueci minha senha" existe desde a Sprint 2 (20/10/2026) — testes em
`test_sprint2_email.py`. A trava que morava aqui (nenhuma rota sem e-mail configurado) virou
comportamento: sem `EMAIL_CONFIGURADO`, a tela diz que o recurso está indisponível em vez de
anunciar "enviamos um e-mail" que nunca chegaria.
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
