# -*- coding: utf-8 -*-
"""A importação recusa em VOZ ALTA o que antes era aceito em silêncio.

Este arquivo é o mais importante da suíte, porque cobre o padrão de defeito que mais se repetiu
neste projeto: **dado errado gravado sem aviso**. Três instâncias reais dele:

1. **FK de outra instituição** — um script da NACAB com `regiao_id=5` (do Guaicuy) era aceito, e a
   atividade nascia na região de outra assessoria. Corrigido em 14/09 com o `fk_restritas`.
2. **Região contradizendo o plano** — com o Guaicuy em 4 planos (15/09), mandar a atividade no
   plano errado não é pego pela validação por instituição, porque o plano errado é da MESMA
   instituição. A atividade nasceria na região errada.
3. **Instituição adivinhada** — `insts.first()` fazia a planilha de um usuário da CAMF nascer
   atribuída à primeira ATI em ordem alfabética.

Nos três casos o sistema não quebrava: ele gravava, e a conta fechava errado meses depois.
"""
from portal.importador import validar_e_preparar
from portal.tabelas import TABELAS
from portal.views import instituicoes_do_usuario

from .base import BLOCO_NACAB, BLOCO_GUAICUY, CenarioPortal


class FkDeOutraInstituicao(CenarioPortal):
    """O `fk_restritas` vale para a TELA e para a IMPORTAÇÃO — é o mesmo mecanismo."""

    def test_a_ati_pode_usar_o_proprio_plano(self):
        insts = instituicoes_do_usuario(self.user_guaicuy)
        linha = self.dados_atividade(BLOCO_GUAICUY, self.plano_guaicuy_r4, self.meta_guaicuy_r4,
                                     regiao_id=self.r4.id)
        _inst, erros = validar_e_preparar(TABELAS['atividade'], [linha], insts)
        self.assertEqual(erros, [], f'a própria ATI foi recusada: {erros}')

    def test_plano_de_outra_instituicao_e_recusado(self):
        insts = instituicoes_do_usuario(self.user_guaicuy)
        linha = self.dados_atividade(BLOCO_GUAICUY, self.plano_nacab, self.meta_guaicuy_r4,
                                     regiao_id=self.r4.id)
        _inst, erros = validar_e_preparar(TABELAS['atividade'], [linha], insts)
        self.assertTrue(erros, 'plano da NACAB aceito num envio da Guaicuy')

    def test_meta_de_outra_instituicao_e_recusada(self):
        insts = instituicoes_do_usuario(self.user_guaicuy)
        linha = self.dados_atividade(BLOCO_GUAICUY, self.plano_guaicuy_r4, self.meta_nacab,
                                     regiao_id=self.r4.id)
        _inst, erros = validar_e_preparar(TABELAS['atividade'], [linha], insts)
        self.assertTrue(erros, 'meta da NACAB aceita num envio da Guaicuy')

    def test_regiao_de_outra_instituicao_e_recusada(self):
        """O caso real da NACAB com `regiao_id` do Guaicuy."""
        insts = instituicoes_do_usuario(self.user_nacab)
        linha = self.dados_atividade(BLOCO_NACAB, self.plano_nacab, self.meta_nacab,
                                     regiao_id=self.r4.id)
        _inst, erros = validar_e_preparar(TABELAS['atividade'], [linha], insts)
        self.assertTrue(erros, 'região de outra ATI aceita — era o defeito de antes de 14/09')
        self.assertIn('regiao', ' '.join(erros).lower())


class RegiaoContradizendoOPlano(CenarioPortal):
    """Com uma ATI de duas regiões, a validação por instituição não basta.

    A Guaicuy tem plano em R4 e plano em R5. Mandar atividade de R5 no plano de R4 passa por toda
    checagem de instituição — os dois planos são dela. Sem a trava do `clean()`, a atividade
    nasceria na região errada em silêncio, corrompendo exatamente a separação por região que
    motivou os 4 planos do Guaicuy.
    """

    def test_regiao_igual_a_do_plano_e_aceita(self):
        insts = instituicoes_do_usuario(self.user_guaicuy)
        for plano_obj, meta_obj, reg in ((self.plano_guaicuy_r4, self.meta_guaicuy_r4, self.r4),
                                         (self.plano_guaicuy_r5, self.meta_guaicuy_r5, self.r5)):
            with self.subTest(plano=plano_obj.nome):
                linha = self.dados_atividade(BLOCO_GUAICUY, plano_obj, meta_obj, regiao_id=reg.id)
                _inst, erros = validar_e_preparar(TABELAS['atividade'], [linha], insts)
                self.assertEqual(erros, [], f'combinação correta recusada: {erros}')

    def test_regiao_diferente_da_do_plano_e_recusada(self):
        insts = instituicoes_do_usuario(self.user_guaicuy)
        casos = [
            ('plano R4 com região R5', self.plano_guaicuy_r4, self.meta_guaicuy_r4, self.r5),
            ('plano R5 com região R4', self.plano_guaicuy_r5, self.meta_guaicuy_r5, self.r4),
        ]
        for rotulo, plano_obj, meta_obj, reg in casos:
            with self.subTest(caso=rotulo):
                linha = self.dados_atividade(BLOCO_GUAICUY, plano_obj, meta_obj, regiao_id=reg.id)
                _inst, erros = validar_e_preparar(TABELAS['atividade'], [linha], insts)
                self.assertTrue(erros, f'{rotulo} foi ACEITO — a atividade nasce na região errada')
                self.assertIn('região', ' '.join(erros).lower())

    def test_regiao_vazia_e_permitida(self):
        """Sem região na atividade não há contradição: ela é derivável do plano."""
        insts = instituicoes_do_usuario(self.user_guaicuy)
        linha = self.dados_atividade(BLOCO_GUAICUY, self.plano_guaicuy_r4, self.meta_guaicuy_r4)
        linha.pop('regiao_id', None)
        _inst, erros = validar_e_preparar(TABELAS['atividade'], [linha], insts)
        self.assertEqual(erros, [], f'atividade sem região recusada: {erros}')


class BlocoDeIds(CenarioPortal):
    """Cada ATI grava na própria faixa de milhão. Id fora da faixa colide com o de outra."""

    def test_id_dentro_do_bloco_e_aceito(self):
        insts = instituicoes_do_usuario(self.user_guaicuy)
        linha = self.dados_atividade(BLOCO_GUAICUY, self.plano_guaicuy_r4, self.meta_guaicuy_r4,
                                     regiao_id=self.r4.id)
        _inst, erros = validar_e_preparar(TABELAS['atividade'], [linha], insts)
        self.assertEqual(erros, [])

    def test_id_do_bloco_de_outra_ati_e_recusado(self):
        insts = instituicoes_do_usuario(self.user_guaicuy)
        linha = self.dados_atividade(BLOCO_GUAICUY, self.plano_guaicuy_r4, self.meta_guaicuy_r4,
                                     regiao_id=self.r4.id)
        linha['id'] = BLOCO_NACAB * 1000000 + 1   # a faixa da NACAB
        _inst, erros = validar_e_preparar(TABELAS['atividade'], [linha], insts)
        self.assertTrue(erros, 'id da faixa de outra ATI foi aceito')

    def test_id_exatamente_no_limite_inferior_e_recusado(self):
        """O off-by-one que estava no `exemplo_orc_modelo.sql` até 04/09/2026.

        A consulta de conferência usava `id < N000000` em vez de `< N000001`, então um id de
        exatamente N.000.000 — que é da faixa ANTERIOR — passava pela verificação da própria ATI.
        """
        insts = instituicoes_do_usuario(self.user_guaicuy)
        linha = self.dados_atividade(BLOCO_GUAICUY, self.plano_guaicuy_r4, self.meta_guaicuy_r4,
                                     regiao_id=self.r4.id)
        linha['id'] = BLOCO_GUAICUY * 1000000       # exatamente 4.000.000, fora da faixa
        _inst, erros = validar_e_preparar(TABELAS['atividade'], [linha], insts)
        self.assertTrue(erros, 'id no limite exato aceito — é o off-by-one de 04/09')
