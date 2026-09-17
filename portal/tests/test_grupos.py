# -*- coding: utf-8 -*-
"""Os grupos de permissão, e por que eles envelhecem em silêncio.

O DEFEITO QUE ISTO PEGA
-----------------------
Em 17/09/2026 o grupo "CAMF" estava com **312 de 332** permissões. O comando que o semeia sempre
fez `permissions.set(Permission.objects.all())` — ou seja, sempre deu todas. O problema é outro:
ele dá as permissões que existem NO MOMENTO em que roda, e ninguém o rodou desde que os modelos
`espaco_participativo_*` e `classificacao_indicador` entraram, em agosto.

É uma falta que não aparece: o grupo continua funcionando, só vai ficando incompleto. Quem estiver
nele simplesmente não vê as telas dos modelos novos, e ninguém liga uma coisa à outra.

Diferente de superusuário, que tem tudo **por definição**, inclusive de modelo que ainda não
existe. Por isso o grupo precisa ser re-semeado depois de toda migration que crie modelo — e por
isso existe o `--check`, para o checklist de deploy.
"""
import io

from django.contrib.auth.models import Group, Permission
from django.core.management import call_command
from django.test import TestCase


def semear(*args):
    """Roda o comando com a saída desviada.

    `verbosity` não silencia `self.stdout.write` de management command — o relatório do comando
    (que existe de propósito, para quem o roda na mão) poluiria a saída da suíte com 300 linhas.
    """
    call_command('seed_grupos_permissoes', *args, stdout=io.StringIO(), stderr=io.StringIO())


class SeedDeGrupos(TestCase):
    """Roda o comando num banco de teste e confere o resultado.

    Isto verifica a INTENÇÃO do comando. O estado real de produção é outra coisa, e quem confere
    é `manage.py seed_grupos_permissoes --check`, rodado contra o banco de verdade.
    """

    def test_o_grupo_camf_fica_com_TODAS_as_permissoes(self):
        semear()
        g = Group.objects.get(name='CAMF')
        total = Permission.objects.count()
        self.assertEqual(
            g.permissions.count(), total,
            f'o grupo CAMF ficou com {g.permissions.count()} de {total} permissões. '
            f'Decisão do Paulo em 17/09: quem é da CAMF tem todas as que ele tem.')

    def test_inclui_as_permissoes_dos_modelos_mais_novos(self):
        """Os que faltavam em 17/09, e que motivaram este teste."""
        semear()
        g = Group.objects.get(name='CAMF')
        codenames = set(g.permissions.values_list('codename', flat=True))
        for esperado in ('add_espaco_participativo_atividade',
                         'view_espaco_participativo_comunidade',
                         'change_classificacao_indicador',
                         'delete_situacao_evento'):
            self.assertIn(esperado, codenames)

    def test_o_grupo_ati_NAO_tem_delete(self):
        """A ATI corrige o que envia editando, não apagando — e sem delete o histórico fica."""
        semear()
        g = Group.objects.get(name='ATI')
        deletes = [c for c in g.permissions.values_list('codename', flat=True)
                   if c.startswith('delete_')]
        self.assertEqual(deletes, [], f'o grupo ATI ganhou permissão de apagar: {deletes}')

    def test_o_grupo_ati_nao_alcanca_catalogo_da_camf(self):
        """Catálogo é da CAMF: se a ATI pudesse editar rubrica ou região, cada uma teria a sua."""
        semear()
        g = Group.objects.get(name='ATI')
        codenames = set(g.permissions.values_list('codename', flat=True))
        for proibido in ('change_rubrica_padrao', 'change_regiao', 'change_instituicao',
                         'change_plano', 'add_cbo'):
            self.assertNotIn(proibido, codenames,
                             f'o grupo ATI alcança o catálogo da CAMF ({proibido})')

    def test_o_check_acusa_quando_falta_permissao(self):
        """O `--check` existe para o checklist de deploy: tem de FALHAR quando o grupo está velho.

        Teste que nunca falha não prova nada — então aqui o grupo é esvaziado de propósito.
        """
        semear()
        g = Group.objects.get(name='CAMF')
        g.permissions.remove(g.permissions.first())
        with self.assertRaises(SystemExit) as ctx:
            semear('--check')
        self.assertEqual(ctx.exception.code, 1)

    def test_o_check_nao_grava_nada(self):
        semear()
        g = Group.objects.get(name='CAMF')
        alvo = g.permissions.first()
        g.permissions.remove(alvo)
        quantas = g.permissions.count()
        try:
            semear('--check')
        except SystemExit:
            pass
        g.refresh_from_db()
        self.assertEqual(g.permissions.count(), quantas,
                         'o --check gravou alguma coisa — ele é só conferência')
