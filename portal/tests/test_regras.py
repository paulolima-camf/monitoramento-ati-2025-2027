# -*- coding: utf-8 -*-
"""As regras de integridade que o banco tem de garantir.

Cada uma destas é uma DECISÃO registrada, não uma preferência de modelagem. Estão aqui porque o
custo de quebrá-las é conta errada meses depois, não erro na tela.
"""
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from ati_acomp.models import conta_bancaria, fornecedor, lancamento, timesheet
from ati_camf.models import plano
from ati_orc.models import atividade, funcionario, meta

from .base import BLOCO_GUAICUY, CenarioPortal


class UmaAtividadePertenceAUmaMeta(CenarioPortal):
    """A regra de ouro do modelo (regra da Josi, 06/08/2026): `atividade.meta` é NOT NULL.

    Existe para o rollup de custo por meta. Se virar opcional algum dia, será por decisão
    registrada — e este teste é o que obriga a decisão a ser explícita.
    """

    def test_atividade_sem_meta_nao_grava(self):
        with self.assertRaises((IntegrityError, ValidationError)):
            with transaction.atomic():
                atividade.objects.create(
                    id=BLOCO_GUAICUY * 1000000 + 90, plano=self.plano_guaicuy_r4, meta=None,
                    regiao=self.r4, descricao='sem meta', dt_inicio='2026-05-01',
                    dt_fim='2027-08-31', situacao_atividade=self.situacao,
                    classificacao_atividade=self.classificacao)


class RegiaoDaAtividadeBateComOPlano(CenarioPortal):
    """A trava de 15/09/2026, no `clean()` do modelo.

    Vale também no admin e no shell, não só na importação — por isso é testada no modelo.
    """

    def _atividade(self, plano_obj, meta_obj, reg):
        return atividade(id=BLOCO_GUAICUY * 1000000 + 91, plano=plano_obj, meta=meta_obj,
                         regiao=reg, descricao='teste', dt_inicio='2026-05-01',
                         dt_fim='2027-08-31', situacao_atividade=self.situacao,
                         classificacao_atividade=self.classificacao)

    def test_coerente_passa(self):
        self._atividade(self.plano_guaicuy_r4, self.meta_guaicuy_r4, self.r4).clean()

    def test_contraditoria_levanta(self):
        with self.assertRaises(ValidationError) as ctx:
            self._atividade(self.plano_guaicuy_r4, self.meta_guaicuy_r4, self.r5).clean()
        self.assertIn('regiao', ctx.exception.message_dict)

    def test_sem_regiao_passa(self):
        self._atividade(self.plano_guaicuy_r4, self.meta_guaicuy_r4, None).clean()


class ContaBancariaEOpcionalNoLancamento(CenarioPortal):
    """Decisão do Paulo em 14/09/2026 (migration `ati_acomp` 0003).

    Era NOT NULL, e isso travava o uso do sistema: nenhuma ATI conseguia enviar um lançamento
    enquanto a CAMF não cadastrasse contas — e não havia nenhuma cadastrada.
    """

    def test_lancamento_sem_conta_bancaria_grava(self):
        # `fornecedor` continua OBRIGATÓRIO — foi só a CONTA que virou opcional em 14/09. A
        # primeira versão deste teste omitia o fornecedor e quebrava com
        # "NOT NULL constraint failed: ati_acomp_lancamento.fornecedor_id": era falta no cenário
        # do teste, não defeito no sistema.
        forn = fornecedor.objects.create(
            id=BLOCO_GUAICUY * 1000000 + 1, instituicao=self.guaicuy, cnpj='12345678000199',
            nome='Fornecedor de teste', cidade='Belo Horizonte', sigla_estado='MG',
            cep='30110001')
        l = lancamento.objects.create(
            id=BLOCO_GUAICUY * 1000000 + 1, conta_bancaria=None, fornecedor=forn,
            descricao='Despesa sem conta', dt_lancamento='2026-06-10', competencia='202606',
            num_documento='NF-1', valor_lancamento=Decimal('100.00'),
            valor_atividade=Decimal('100.00'), indica_dispendio=1, rubrica_ati='RH',
            atividade=self._atividade())
        self.assertIsNone(
            l.conta_bancaria_id,
            'o lançamento sem conta bancária não gravou — era o que travava as ATIs antes de 14/09')

    def _atividade(self):
        return atividade.objects.create(
            id=BLOCO_GUAICUY * 1000000 + 92, plano=self.plano_guaicuy_r4, meta=self.meta_guaicuy_r4,
            regiao=self.r4, descricao='para o lançamento', dt_inicio='2026-05-01',
            dt_fim='2027-08-31', situacao_atividade=self.situacao,
            classificacao_atividade=self.classificacao)

    def test_a_tabela_conta_bancaria_continua_existindo(self):
        """Ela FICA de propósito: é o vínculo de quem preenche. Saiu a maquinaria de extrato."""
        c = conta_bancaria.objects.create(
            plano=self.plano_guaicuy_r4, saldo_inicial_extrato=Decimal('0.00'),
            nome='Conta operacional', nome_diretorio='conta-op')
        self.assertEqual(c.plano_id, self.plano_guaicuy_r4.id)


class TabelasRemovidasNaoVoltam(CenarioPortal):
    """`conta_bancaria_documento`, `conta_bancaria_extrato` e `timesheet.indica_rateio_padrao`
    saíram em 15/09/2026. Se voltarem sem decisão, é regressão de schema.

    Elas tiveram uso no ciclo ANTERIOR (94 e 2.586 linhas até outubro/2023; e 36% das linhas de
    timesheet com o rateio marcado). Saíram por decisão, não por desuso absoluto — e é por isso
    que a volta delas precisa ser decisão também, não efeito colateral de um merge.
    """

    def test_os_dois_modelos_de_extrato_nao_existem(self):
        import ati_acomp.models as m
        for nome in ('conta_bancaria_documento', 'conta_bancaria_extrato'):
            self.assertFalse(hasattr(m, nome),
                             f'{nome} voltou ao schema sem decisão registrada')

    def test_o_catalogo_de_tipo_de_documento_nao_existe(self):
        """`tipo_documento_conta_bancaria` saiu em 15/09/2026, junto do seu único consumidor.

        Era o único CATÁLOGO SEM CONSUMIDOR do banco: sem FK de entrada e sem FK de saída. Não
        confundir com "sem FK de entrada", que é normal — `lancamento` e `timesheet` também não
        têm, porque são o fim da cadeia.
        """
        import ati_camf.models as m
        self.assertFalse(hasattr(m, 'tipo_documento_conta_bancaria'),
                         'o catálogo voltou, e não há nada que o referencie')

    def test_timesheet_nao_tem_indica_rateio_padrao(self):
        campos = {f.name for f in timesheet._meta.fields}
        self.assertNotIn('indica_rateio_padrao', campos,
                         'a coluna voltou. O rateio padrão vive em ati_orc.rateio_planejado, que é '
                         'por funcionário × plano, não por linha de apontamento')


class ChaveUnicaDoTimesheet(CenarioPortal):
    """Uma linha por funcionário / dia / atividade (decisão P4, 14/08/2026).

    O `produto_padrao` saiu da chave nessa data: o produto deixou de qualificar o apontamento de
    horas.
    """

    def test_duas_linhas_iguais_colidem(self):
        ativ = atividade.objects.create(
            id=BLOCO_GUAICUY * 1000000 + 93, plano=self.plano_guaicuy_r4, meta=self.meta_guaicuy_r4,
            regiao=self.r4, descricao='com horas', dt_inicio='2026-05-01', dt_fim='2027-08-31',
            situacao_atividade=self.situacao, classificacao_atividade=self.classificacao)
        func = funcionario.objects.create(
            id=BLOCO_GUAICUY * 1000000 + 1, instituicao=self.guaicuy, identificador='FUNC-1',
            dt_contratacao='2026-05-04')
        timesheet.objects.create(id=BLOCO_GUAICUY * 1000000 + 1, funcionario=func, atividade=ativ,
                                 dt_timesheet='2026-06-15', horas_realizadas=Decimal('4.00'))
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                timesheet.objects.create(id=BLOCO_GUAICUY * 1000000 + 2, funcionario=func,
                                         atividade=ativ, dt_timesheet='2026-06-15',
                                         horas_realizadas=Decimal('2.00'))


class MetaENumeradaLocalmentePorPlano(CenarioPortal):
    """A numeração de meta é LOCAL a cada plano — a meta 1 de uma ATI não é a de outra.

    E é isso que tornava os 2 planos do Guaicuy impossíveis: os documentos de R4 e R5 usam a MESMA
    numeração, então duas "Meta 7" no mesmo plano colidem em `(plano, codigo_local)`.
    """

    def test_o_mesmo_codigo_local_convive_em_planos_diferentes(self):
        self.assertEqual(self.meta_guaicuy_r4.codigo_local, self.meta_guaicuy_r5.codigo_local)
        self.assertNotEqual(self.meta_guaicuy_r4.plano_id, self.meta_guaicuy_r5.plano_id)

    def test_o_mesmo_codigo_local_no_mesmo_plano_colide(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                meta.objects.create(id=BLOCO_GUAICUY * 1000000 + 95, plano=self.plano_guaicuy_r4,
                                    codigo_local='7', descricao='Meta 7 repetida')


class PlanoTemRegiao(CenarioPortal):
    """`plano.regiao` existe desde 15/09/2026, e é o que permite agrupar o orçamento-rubrica por
    região — `orcamento_rubrica` se prende a plano, não a atividade.
    """

    def test_o_campo_existe(self):
        self.assertIn('regiao', {f.name for f in plano._meta.fields})

    def test_os_planos_do_cenario_tem_regiao(self):
        for p in (self.plano_nacab, self.plano_guaicuy_r4, self.plano_guaicuy_r5):
            with self.subTest(plano=p.nome):
                self.assertIsNotNone(p.regiao_id)
