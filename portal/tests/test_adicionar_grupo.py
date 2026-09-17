# -*- coding: utf-8 -*-
"""As guardas do `adicionar_ao_grupo_camf`.

O erro caro aqui não é esquecer alguém — isso se vê. É **pôr no grupo quem não devia**: quem entra
no grupo CAMF passa a ver o dado das quatro ATIs e ganha permissão de criar e editar usuário, ou
seja, de se tornar superusuário.

Por isso as duas recusas são testadas com o caso que elas existem para impedir, e não só com o
caminho felz.
"""
import io

from django.contrib.auth.models import Group, User
from django.core.management import call_command
from django.test import TestCase

from .base import CenarioPortal


def rodar(*args):
    """Saída desviada: `verbosity` não silencia `self.stdout.write` de management command."""
    call_command('adicionar_ao_grupo_camf', *args,
                 stdout=io.StringIO(), stderr=io.StringIO())


class Guardas(CenarioPortal):
    """O cenário já traz os grupos "CAMF" e "ATI" e os três perfis de usuário."""

    def setUp(self):
        super().setUp()
        call_command('seed_grupos_permissoes', stdout=io.StringIO(), stderr=io.StringIO())
        self.pessoa_camf = User.objects.create_user('pessoa.camf', is_staff=True)

    def test_poe_quem_e_staff_no_grupo(self):
        rodar('--usuario', 'pessoa.camf')
        self.assertTrue(self.pessoa_camf.groups.filter(name='CAMF').exists())

    def test_RECUSA_quem_nao_e_staff(self):
        """É a guarda que impede um usuário de ATI de ver o dado das outras assessorias."""
        comum = User.objects.create_user('alguem.comum', is_staff=False)
        with self.assertRaises(SystemExit):
            rodar('--usuario', 'alguem.comum')
        comum.refresh_from_db()
        self.assertFalse(comum.groups.filter(name='CAMF').exists(),
                         'entrou no grupo CAMF sem ser is_staff')

    def test_RECUSA_quem_esta_no_grupo_ATI(self):
        """Os dois grupos são excludentes: um restringe à instituição, o outro dá todas.

        `self.user_guaicuy` está no grupo ATI pelo cenário. Mesmo se alguém o marcasse como
        `is_staff`, ele não pode entrar no CAMF sem sair do ATI antes.
        """
        self.user_guaicuy.is_staff = True
        self.user_guaicuy.save(update_fields=['is_staff'])
        with self.assertRaises(SystemExit):
            rodar('--usuario', 'user.guaicuy')
        self.assertFalse(self.user_guaicuy.groups.filter(name='CAMF').exists())
        self.assertTrue(self.user_guaicuy.groups.filter(name='ATI').exists(),
                        'tirou do grupo ATI, o que o comando não deve fazer')

    def test_usuario_inexistente_falha_em_voz_alta(self):
        """Erro de grafia no nome não pode passar em silêncio: a pessoa ficaria sem acesso."""
        with self.assertRaises(SystemExit):
            rodar('--usuario', 'nao.existe')

    def test_e_idempotente(self):
        rodar('--usuario', 'pessoa.camf')
        rodar('--usuario', 'pessoa.camf')
        self.assertEqual(
            self.pessoa_camf.groups.filter(name='CAMF').count(), 1,
            'rodar duas vezes duplicou o vínculo')

    def test_dry_run_nao_grava(self):
        rodar('--dry-run', '--usuario', 'pessoa.camf')
        self.pessoa_camf.refresh_from_db()
        self.assertFalse(self.pessoa_camf.groups.filter(name='CAMF').exists(),
                         'o --dry-run gravou')

    def test_falha_se_o_grupo_nao_existir(self):
        """Sem o grupo, o comando tem de mandar rodar o seed — não criar um grupo vazio.

        Um grupo "CAMF" sem permissão nenhuma daria a impressão de acesso concedido, e as pessoas
        veriam um admin vazio sem entender por quê.
        """
        from django.core.management.base import CommandError
        Group.objects.filter(name='CAMF').delete()
        with self.assertRaises(CommandError) as ctx:
            rodar('--usuario', 'pessoa.camf')
        self.assertIn('seed_grupos_permissoes', str(ctx.exception))


class QuemEntraVeTudo(CenarioPortal):
    """O efeito de entrar no grupo, verificado pelo comportamento e não pela permissão."""

    def test_no_grupo_CAMF_a_pessoa_passa_a_ver_as_duas_ATIs(self):
        from portal.views import escopo_do_usuario, instituicoes_do_usuario
        pessoa = User.objects.create_user('pessoa.camf2', is_staff=True)
        self.assertEqual(instituicoes_do_usuario(pessoa).count(), 0)

        pessoa.groups.add(Group.objects.get(name='CAMF'))
        self.assertEqual(instituicoes_do_usuario(pessoa).count(), 2,
                         'no grupo CAMF a pessoa tem de ver todas as instituições')
        # e a tela continua sem exibir nome de ATI, porque ela é is_staff
        self.assertIsNone(escopo_do_usuario(pessoa, instituicoes_do_usuario(pessoa)))
