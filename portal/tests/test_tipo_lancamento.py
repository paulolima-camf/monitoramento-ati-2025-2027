# -*- coding: utf-8 -*-
"""Os três tipos de lançamento, e o que cada um exige.

O DEFEITO QUE ISTO MATA
-----------------------
No ciclo anterior a folha de pagamento era lançada com uma ATIVIDADE FALSA chamada "RH", e a
rubrica `4.999.999`, para os relatórios filtrarem depois. A gambiarra existia porque
`lancamento.atividade` era NOT NULL: uma folha é paga agregada (um pagamento de R$ 500-600 mil) e
o detalhe por pessoa vive em `funcionario_pagamento` — somar os dois conta duas vezes.

Desde 17/09/2026 o tipo diz o que o lançamento é, e a regra de relatório é explícita:

    custo total = Σ lançamentos de tipo "despesa"  +  Σ funcionario_pagamento

em vez de "filtrar fora a rubrica 4.999.999", que era conhecimento na cabeça de quem saiu da CAMF.

A validação vale no admin, no shell e na IMPORTAÇÃO — o importador roda `full_clean`, e é por isso
que os casos são exercitados pelos dois caminhos.
"""
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction

from ati_acomp.models import conta_bancaria, fornecedor, lancamento
from ati_orc.models import atividade

from .base import BLOCO_GUAICUY, CenarioPortal


class CenarioLancamento(CenarioPortal):
    """Acrescenta ao cenário o que um lançamento precisa: duas contas, fornecedor e atividade."""

    def setUp(self):
        super().setUp()
        self.conta_a = conta_bancaria.objects.create(
            plano=self.plano_guaicuy_r4, saldo_inicial_extrato=Decimal('0.00'),
            nome='Conta R4', nome_diretorio='conta-r4')
        self.conta_b = conta_bancaria.objects.create(
            plano=self.plano_guaicuy_r5, saldo_inicial_extrato=Decimal('0.00'),
            nome='Conta centralizadora', nome_diretorio='conta-central')
        self.forn = fornecedor.objects.create(
            id=BLOCO_GUAICUY * 1000000 + 700, instituicao=self.guaicuy, cnpj='12345678000199',
            nome='Papelaria', cidade='Belo Horizonte', sigla_estado='MG', cep='30110001')
        self.ativ = atividade.objects.create(
            id=BLOCO_GUAICUY * 1000000 + 700, plano=self.plano_guaicuy_r4,
            meta=self.meta_guaicuy_r4, regiao=self.r4, descricao='atividade do lançamento',
            dt_inicio='2026-05-01', dt_fim='2027-08-31', situacao_atividade=self.situacao,
            classificacao_atividade=self.classificacao)

    def _lanc(self, **extra):
        dados = dict(
            id=BLOCO_GUAICUY * 1000000 + 701, conta_bancaria=self.conta_a,
            descricao='lançamento de teste', dt_lancamento='2026-06-10', competencia='202606',
            num_documento='NF-1', valor_lancamento=Decimal('1000.00'), indica_dispendio=1,
            rubrica_ati='1.2 - Material')
        dados.update(extra)
        return lancamento(**dados)


class Despesa(CenarioLancamento):
    """O tipo padrão, e o único que exige atividade e fornecedor."""

    def test_completa_passa(self):
        self._lanc(tipo='despesa', fornecedor=self.forn, atividade=self.ativ,
                   valor_atividade=Decimal('1000.00')).clean()

    def test_sem_atividade_e_recusada(self):
        with self.assertRaises(ValidationError) as ctx:
            self._lanc(tipo='despesa', fornecedor=self.forn,
                       valor_atividade=Decimal('1000.00')).clean()
        self.assertIn('atividade', ctx.exception.message_dict)

    def test_sem_fornecedor_e_recusada(self):
        with self.assertRaises(ValidationError) as ctx:
            self._lanc(tipo='despesa', atividade=self.ativ,
                       valor_atividade=Decimal('1000.00')).clean()
        self.assertIn('fornecedor', ctx.exception.message_dict)

    def test_sem_valor_atividade_e_recusada(self):
        with self.assertRaises(ValidationError) as ctx:
            self._lanc(tipo='despesa', fornecedor=self.forn, atividade=self.ativ).clean()
        self.assertIn('valor_atividade', ctx.exception.message_dict)

    def test_e_o_tipo_padrao(self):
        """Script que não manda a coluna continua funcionando, e grava Despesa.

        É o que o `db_default` garante, e é o que permite a mudança não quebrar nenhum script já
        escrito pelas ATIs.
        """
        l = lancamento.objects.create(
            id=BLOCO_GUAICUY * 1000000 + 702, conta_bancaria=self.conta_a,
            descricao='sem informar tipo', dt_lancamento='2026-06-11', competencia='202606',
            num_documento='NF-2', valor_lancamento=Decimal('50.00'), indica_dispendio=1,
            rubrica_ati='x', fornecedor=self.forn, atividade=self.ativ,
            valor_atividade=Decimal('50.00'))
        self.assertEqual(l.tipo, 'despesa')


class FolhaDePagamento(CenarioLancamento):
    """Sem atividade — é o que dispensa a atividade falsa "RH" do ciclo anterior."""

    def test_sem_atividade_passa(self):
        self._lanc(tipo='folha', descricao='Folha de junho/2026').clean()

    def test_sem_fornecedor_passa(self):
        """Folha não tem fornecedor: o pagamento é agregado, e o detalhe está em
        `funcionario_pagamento`, ligado pela competência."""
        self._lanc(tipo='folha', fornecedor=None).clean()

    def test_COM_atividade_e_RECUSADA(self):
        """Mais forte que "não é obrigatório", e de propósito.

        Se a folha pudesse carregar atividade, alguém preencheria, e o realizado daquela atividade
        passaria a incluir a folha inteira. O total global ficaria certo (a regra soma só
        `despesa`), mas o valor POR ATIVIDADE ficaria errado — exatamente a duplicação que o campo
        `tipo` existe para matar.
        """
        with self.assertRaises(ValidationError) as ctx:
            self._lanc(tipo='folha', atividade=self.ativ).clean()
        self.assertIn('atividade', ctx.exception.message_dict)
        self.assertIn('funcionario_pagamento', str(ctx.exception.message_dict['atividade']))

    def test_grava_de_verdade_sem_atividade(self):
        l = self._lanc(tipo='folha', descricao='Folha de junho/2026')
        l.full_clean()
        l.save()
        l.refresh_from_db()
        self.assertIsNone(l.atividade_id)
        self.assertIsNone(l.fornecedor_id)


class TransferenciaEntreContas(CenarioLancamento):
    """O caso do Higor: move o dinheiro para uma conta centralizadora e paga de lá."""

    def test_com_destino_passa(self):
        self._lanc(tipo='transferencia', conta_bancaria_destino=self.conta_b,
                   rubrica_ati='').clean()

    def test_sem_destino_e_recusada(self):
        with self.assertRaises(ValidationError) as ctx:
            self._lanc(tipo='transferencia').clean()
        self.assertIn('conta_bancaria_destino', ctx.exception.message_dict)

    def test_destino_igual_a_origem_e_recusada(self):
        with self.assertRaises(ValidationError) as ctx:
            self._lanc(tipo='transferencia', conta_bancaria_destino=self.conta_a).clean()
        self.assertIn('conta_bancaria_destino', ctx.exception.message_dict)

    def test_com_atividade_e_recusada(self):
        with self.assertRaises(ValidationError) as ctx:
            self._lanc(tipo='transferencia', conta_bancaria_destino=self.conta_b,
                       atividade=self.ativ).clean()
        self.assertIn('atividade', ctx.exception.message_dict)

    def test_com_fornecedor_e_recusada(self):
        with self.assertRaises(ValidationError) as ctx:
            self._lanc(tipo='transferencia', conta_bancaria_destino=self.conta_b,
                       fornecedor=self.forn).clean()
        self.assertIn('fornecedor', ctx.exception.message_dict)

    def test_uma_linha_com_origem_e_destino(self):
        """UMA linha, não duas (débito numa conta e crédito na outra).

        Duas linhas deixariam a transferência pela metade se alguém lançasse só um lado, e nada no
        sistema perceberia. Uma linha torna isso impossível.
        """
        l = self._lanc(tipo='transferencia', conta_bancaria_destino=self.conta_b, rubrica_ati='')
        l.full_clean()
        l.save()
        l.refresh_from_db()
        self.assertEqual(l.conta_bancaria_id, self.conta_a.id)
        self.assertEqual(l.conta_bancaria_destino_id, self.conta_b.id)


class ContaDeDestinoSoEmTransferencia(CenarioLancamento):

    def test_despesa_com_conta_de_destino_e_recusada(self):
        with self.assertRaises(ValidationError) as ctx:
            self._lanc(tipo='despesa', fornecedor=self.forn, atividade=self.ativ,
                       valor_atividade=Decimal('1000.00'),
                       conta_bancaria_destino=self.conta_b).clean()
        self.assertIn('conta_bancaria_destino', ctx.exception.message_dict)

    def test_folha_com_conta_de_destino_e_recusada(self):
        with self.assertRaises(ValidationError) as ctx:
            self._lanc(tipo='folha', conta_bancaria_destino=self.conta_b).clean()
        self.assertIn('conta_bancaria_destino', ctx.exception.message_dict)


class PelaImportacao(CenarioLancamento):
    """As mesmas regras valem no caminho que a ATI usa de verdade.

    O `validar_e_preparar` roda `full_clean(validate_unique=True)`, então o `clean()` do modelo
    vale na importação — não só no admin.
    """

    def _linha(self, **extra):
        dados = {
            'id': BLOCO_GUAICUY * 1000000 + 710,
            'conta_bancaria_id': self.conta_a.id,
            'descricao': 'importado',
            'dt_lancamento': '2026-06-12',
            'competencia': '202606',
            'num_documento': 'NF-9',
            'valor_lancamento': '1000.00',
            'indica_dispendio': 0 if extra.get('tipo') == 'transferencia' else 1,
            'rubrica_ati': '',
        }
        dados.update(extra)
        return dados

    def _validar(self, linha):
        from ati_camf.models import instituicao
        from portal.importador import validar_e_preparar
        from portal.tabelas import TABELAS
        insts = instituicao.objects.filter(id=self.guaicuy.id)
        return validar_e_preparar(TABELAS['lancamento'], [linha], insts)

    def test_folha_sem_atividade_e_aceita_na_importacao(self):
        _i, erros = self._validar(self._linha(tipo='folha'))
        self.assertEqual(erros, [], f'folha sem atividade recusada na importação: {erros}')

    def test_despesa_sem_atividade_e_recusada_na_importacao(self):
        _i, erros = self._validar(self._linha(
            tipo='despesa', fornecedor_id=self.forn.id, valor_atividade='1000.00'))
        self.assertTrue(erros, 'despesa sem atividade foi ACEITA na importação')
        self.assertIn('atividade', ' '.join(erros).lower())

    def test_transferencia_sem_destino_e_recusada_na_importacao(self):
        _i, erros = self._validar(self._linha(tipo='transferencia'))
        self.assertTrue(erros, 'transferência sem conta de destino foi ACEITA')

    def test_transferencia_para_conta_de_outra_ati_e_recusada(self):
        """A conta de destino segue o `fk_restritas`: transferência é entre contas da própria ATI."""
        outra = conta_bancaria.objects.create(
            plano=self.plano_nacab, saldo_inicial_extrato=Decimal('0.00'),
            nome='Conta da NACAB', nome_diretorio='conta-nacab')
        _i, erros = self._validar(self._linha(
            tipo='transferencia', conta_bancaria_destino_id=outra.id))
        self.assertTrue(erros, 'aceitou transferir para conta de outra assessoria')
