# -*- coding: utf-8 -*-
"""Trava de editar/excluir das tabelas financeiras (ati_orc + ati_acomp) pela ATI — 09/10/2026.

Decisão do Paulo: a ATI vê e envia (Novo/planilha/grade), mas não edita nem exclui registro
financeiro pelo portal; para isso solicita à CAMF por e-mail. A CAMF não é afetada. Reversível
pela flag `ATI_PODE_EDITAR_FINANCEIRO` em portal/views.py.

Os testes garantem que esconder o botão ANDA JUNTO com o bloqueio no servidor — senão bastaria
digitar a URL de editar/excluir.
"""
from django.urls import reverse

from ati_orc.models import atividade

from .base import CenarioPortal


class BloqueioEdicaoFinanceiro(CenarioPortal):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.atv = atividade.objects.create(
            plano=cls.plano_nacab, meta=cls.meta_nacab, regiao=cls.r3, codigo='MA04',
            descricao='Assessoria', dt_inicio='2026-05-01', dt_fim='2027-08-31',
            situacao_atividade=cls.situacao, classificacao_atividade=cls.classificacao)
        cls.url_editar = reverse('portal:crud_editar', args=['atividade', cls.atv.pk])
        cls.url_excluir = reverse('portal:crud_excluir', args=['atividade', cls.atv.pk])
        cls.url_lista = reverse('portal:orcamento_tabela', args=['atividade'])

    # -------------------------------------------------------------- ATI bloqueada
    def test_ati_nao_ve_botoes_editar_excluir_na_lista(self):
        r = self.entrar(self.user_nacab).get(self.url_lista)
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, self.url_editar)
        self.assertNotContains(r, self.url_excluir)
        self.assertContains(r, 'solicite à CAMF')

    def test_ati_editar_por_url_direta_e_bloqueado(self):
        r = self.entrar(self.user_nacab).get(self.url_editar, follow=True)
        self.assertContains(r, 'desabilitado para as ATIs')
        # POST direto também não altera nada
        self.entrar(self.user_nacab).post(self.url_editar, {'descricao': 'HACKEADO'})
        self.atv.refresh_from_db()
        self.assertEqual(self.atv.descricao, 'Assessoria')

    def test_ati_excluir_por_url_direta_e_bloqueado(self):
        self.entrar(self.user_nacab).post(self.url_excluir)
        self.assertTrue(atividade.objects.filter(pk=self.atv.pk).exists())

    def test_ati_ainda_pode_criar(self):
        """A trava é só sobre editar/excluir — criar (Novo) segue liberado."""
        r = self.entrar(self.user_nacab).get(reverse('portal:crud_novo', args=['atividade']))
        self.assertEqual(r.status_code, 200)

    # -------------------------------------------------------------- CAMF livre
    def test_camf_ve_e_acessa_editar(self):
        c = self.entrar(self.user_camf)
        r = c.get(self.url_lista)
        self.assertContains(r, self.url_editar)
        self.assertEqual(c.get(self.url_editar).status_code, 200)
