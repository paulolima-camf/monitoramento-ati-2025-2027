# -*- coding: utf-8 -*-
"""A tela "Preenchimento das ATIs" e o id sempre dentro do bloco (25/09/2026).

Dois assuntos no mesmo arquivo porque um sustenta o outro: a tela conta as linhas FORA do bloco,
e a correção do id é o que garante que, pelo portal, esse número fique em zero.
"""
import io

import openpyxl
from django.urls import reverse

from ati_orc.models import atividade, meta
from portal.importador import salvar_tudo, validar_e_preparar
from portal.tabelas import TABELAS
from portal.views import instituicoes_do_usuario

from .base import BLOCO_GUAICUY, BLOCO_NACAB, CenarioPortal


class IdSempreNoBloco(CenarioPortal):
    """O furo: linha sem `id` gravava com o próximo número da tabela (1, 2, 3…)."""

    def _enviar(self, user, linhas):
        insts = instituicoes_do_usuario(user)
        instancias, erros = validar_e_preparar(TABELAS['atividade'], linhas, insts)
        self.assertEqual(erros, [])
        salvar_tudo(instancias, TABELAS['atividade'])
        return instancias

    def test_linha_sem_id_recebe_o_proximo_livre_do_bloco(self):
        linha = self.dados_atividade(BLOCO_GUAICUY, self.plano_guaicuy_r4, self.meta_guaicuy_r4,
                                     regiao_id=self.r4.id)
        linha.pop('id')
        [criada] = self._enviar(self.user_guaicuy, [linha])
        self.assertEqual(criada.pk, BLOCO_GUAICUY * 1000000 + 1)

    def test_varias_linhas_sem_id_saem_em_sequencia_depois_do_maior(self):
        atividade.objects.create(id=BLOCO_GUAICUY * 1000000 + 40, plano=self.plano_guaicuy_r4,
                                 meta=self.meta_guaicuy_r4, codigo='A0', descricao='já existia',
                                 dt_inicio='2026-05-01', dt_fim='2027-08-31',
                                 situacao_atividade=self.situacao,
                                 classificacao_atividade=self.classificacao)
        linhas = []
        for i in range(3):
            linha = self.dados_atividade(BLOCO_GUAICUY, self.plano_guaicuy_r4, self.meta_guaicuy_r4,
                                         codigo=f'A{i + 1}', descricao=f'Atividade {i + 1}')
            linha.pop('id')
            linhas.append(linha)
        criadas = self._enviar(self.user_guaicuy, linhas)
        base = BLOCO_GUAICUY * 1000000
        self.assertEqual([c.pk for c in criadas], [base + 41, base + 42, base + 43])

    def test_o_bloco_de_outra_ati_nao_empurra_o_numero(self):
        """O cenário que tornava o furo grave: a NACAB grava 2.000.001 e o auto-increment da
        tabela passa para 2.000.002. A linha do Guaicuy tem que continuar no bloco 4."""
        self._enviar(self.user_nacab, [self.dados_atividade(BLOCO_NACAB, self.plano_nacab, self.meta_nacab)])
        linha = self.dados_atividade(BLOCO_GUAICUY, self.plano_guaicuy_r4, self.meta_guaicuy_r4)
        linha.pop('id')
        [criada] = self._enviar(self.user_guaicuy, [linha])
        self.assertEqual(criada.pk, BLOCO_GUAICUY * 1000000 + 1)

    def test_conta_da_camf_tambem_e_conferida_pelo_bloco_do_dono(self):
        """Até 25/09 a conta da CAMF não tinha bloco a exigir e aceitava `id=77`."""
        insts = instituicoes_do_usuario(self.user_camf)
        linha = self.dados_atividade(BLOCO_GUAICUY, self.plano_guaicuy_r4, self.meta_guaicuy_r4, id=77)
        _inst, erros = validar_e_preparar(TABELAS['atividade'], [linha], insts)
        self.assertTrue(erros)
        self.assertIn('fora do bloco de Guaicuy', erros[0])

    def test_formulario_do_portal_grava_no_bloco(self):
        c = self.entrar(self.user_guaicuy)
        r = c.post(reverse('portal:crud_novo', args=['meta']), {
            'plano': self.plano_guaicuy_r4.pk, 'codigo_local': '9', 'descricao': 'Meta nova',
            'observacao': ''})
        self.assertEqual(r.status_code, 302)
        nova = meta.objects.get(plano=self.plano_guaicuy_r4, codigo_local='9')
        # as metas do cenário já ocupam 4000001 e 4000002
        self.assertEqual(nova.pk, BLOCO_GUAICUY * 1000000 + 3)

    def test_editar_pelo_formulario_nao_troca_o_id(self):
        # Desde 09/10/2026 editar tabela financeira é só da CAMF (a ATI é bloqueada — ver
        # test_bloqueio_edicao). O invariante aqui — editar não troca o id — continua valendo
        # para quem pode editar, então o teste roda com a conta da CAMF.
        c = self.entrar(self.user_camf)
        r = c.post(reverse('portal:crud_editar', args=['meta', self.meta_nacab.pk]), {
            'plano': self.plano_nacab.pk, 'codigo_local': '1', 'descricao': 'Meta 1 revista',
            'observacao': ''})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(meta.objects.get(pk=self.meta_nacab.pk).descricao, 'Meta 1 revista')
        self.assertEqual(meta.objects.filter(plano=self.plano_nacab).count(), 1)


class TelaPreenchimento(CenarioPortal):

    def test_ati_nao_ve_a_tela(self):
        c = self.entrar(self.user_nacab)
        for url in (reverse('portal:preenchimento'),
                    reverse('portal:preenchimento_ati', args=['nacab']),
                    reverse('portal:preenchimento_tabela', args=['nacab', 'meta']),
                    reverse('portal:preenchimento_exportar', args=['nacab', 'meta', 'csv'])):
            self.assertEqual(c.get(url).status_code, 404, url)

    def test_ati_nao_ve_o_item_no_menu(self):
        r = self.entrar(self.user_nacab).get(reverse('portal:dashboard'))
        self.assertNotContains(r, 'Preenchimento das ATIs')

    def test_camf_ve_so_as_linhas_da_ati_escolhida(self):
        c = self.entrar(self.user_camf)
        r = c.get(reverse('portal:preenchimento_tabela', args=['guaicuy', 'meta']))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Meta 7 do Guaicuy, em R4')
        self.assertNotContains(r, 'Meta 1 da NACAB')

    def test_filtro_de_plano(self):
        c = self.entrar(self.user_camf)
        r = c.get(reverse('portal:preenchimento_tabela', args=['guaicuy', 'meta']),
                  {'plano': self.plano_guaicuy_r5.pk})
        self.assertContains(r, 'Meta 7 do Guaicuy, em R5')
        self.assertNotContains(r, 'Meta 7 do Guaicuy, em R4')

    def test_plano_de_outra_ati_no_filtro_e_ignorado(self):
        c = self.entrar(self.user_camf)
        r = c.get(reverse('portal:preenchimento_tabela', args=['guaicuy', 'meta']),
                  {'plano': self.plano_nacab.pk})
        self.assertContains(r, 'Meta 7 do Guaicuy, em R4')
        self.assertContains(r, 'Meta 7 do Guaicuy, em R5')

    def test_visao_geral_conta_linhas_e_linha_fora_do_bloco(self):
        meta.objects.create(id=7, plano=self.plano_nacab, codigo_local='2', descricao='fora do bloco')
        r = self.entrar(self.user_camf).get(reverse('portal:preenchimento_ati', args=['nacab']))
        self.assertEqual(r.status_code, 200)
        linha_meta = next(l for l in r.context['linhas'] if l['tabela'].slug == 'meta')
        self.assertEqual((linha_meta['n'], linha_meta['fora']), (2, 1))
        self.assertEqual(r.context['fora_total'], 1)
        self.assertEqual(len(r.context['linhas']), 13)

    def test_seletor_de_tabela_vira_url(self):
        r = self.entrar(self.user_camf).get(reverse('portal:preenchimento_ati', args=['guaicuy']),
                                            {'tabela': 'meta', 'plano': self.plano_guaicuy_r4.pk})
        self.assertRedirects(r, reverse('portal:preenchimento_tabela', args=['guaicuy', 'meta'])
                             + f'?plano={self.plano_guaicuy_r4.pk}', fetch_redirect_response=False)

    def test_exporta_csv_so_da_ati(self):
        r = self.entrar(self.user_camf).get(
            reverse('portal:preenchimento_exportar', args=['guaicuy', 'meta', 'csv']))
        self.assertEqual(r.status_code, 200)
        texto = r.content.decode('utf-8-sig')
        self.assertTrue(texto.startswith('id,'))
        self.assertIn('Meta 7 do Guaicuy, em R4', texto)
        self.assertNotIn('NACAB', texto)

    def test_exporta_excel_que_abre(self):
        r = self.entrar(self.user_camf).get(
            reverse('portal:preenchimento_exportar', args=['guaicuy', 'meta', 'xlsx']),
            {'plano': self.plano_guaicuy_r5.pk})
        self.assertEqual(r.status_code, 200)
        ws = openpyxl.load_workbook(io.BytesIO(r.content)).active
        linhas = list(ws.iter_rows(values_only=True))
        self.assertEqual(linhas[0][0], 'id')
        self.assertEqual([l[0] for l in linhas[1:]], [BLOCO_GUAICUY * 1000000 + 2])
