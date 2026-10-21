# -*- coding: utf-8 -*-
"""Regras de conteúdo do envio (21/10/2026 — `portal/regras_tabelas.py`, demandas.md itens H e I).

A auditoria atacou o upload de script SQL com 28 tentativas: só-INSERT e FK real já estavam
protegidos; passavam mês 13, ano 1900, valor negativo, percentual 250%, data final antes da
inicial e meta de outro plano (item H). O item I acrescentou as contas que têm que fechar, as
somas entre linhas e o CNPJ alfanumérico, e separou ERRO (bloqueia) de ALERTA (sobe e avisa).
"""
import datetime
from decimal import Decimal
from io import StringIO

from django.core.management import call_command

from ati_acomp.models import fornecedor, lancamento, timesheet
from ati_camf.models import instituicao, plano
from ati_orc.models import (atividade, funcionario, funcionario_custo, meta, orcamento_rubrica,
                            orcamento_atividade, rateio_planejado)
from portal import seguranca
from portal.importador import alertas_do_envio, validar_e_preparar
from portal.regras_tabelas import ALERTA, ERRO, achados_da_linha, achados_do_lote, cnpj_valido, normalizar, violacoes
from portal.tabelas import TABELAS

from .base import BLOCO_NACAB, CenarioPortal

D = Decimal


def _sql(tabela_sql, linha):
    vals = ', '.join('NULL' if v is None else (str(v) if isinstance(v, (int, Decimal)) else f"'{v}'")
                     for v in linha.values())
    return f"INSERT INTO {tabela_sql} ({', '.join(linha)}) VALUES ({vals});"


def _chaves(slug, obj, nivel=ERRO):
    return [a.chave for a in achados_da_linha(slug, obj) if a.nivel == nivel]


class Base(CenarioPortal):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.func = funcionario.objects.create(id=BLOCO_NACAB * 1000000 + 500, instituicao=cls.nacab,
                                              identificador='F-1', dt_contratacao=datetime.date(2025, 8, 1))
        cls.ativ = atividade.objects.create(
            id=BLOCO_NACAB * 1000000 + 600, plano=cls.plano_nacab, meta=cls.meta_nacab, regiao=cls.r3,
            codigo='MA01', descricao='Atividade base', dt_inicio=datetime.date(2026, 1, 1),
            dt_fim=datetime.date(2026, 12, 31), situacao_atividade=cls.situacao,
            classificacao_atividade=cls.classificacao)

    def insts_nacab(self):
        return instituicao.objects.filter(pk=self.nacab.pk)

    def _enviar(self, slug, linha):
        t = TABELAS[slug]
        linhas, erros = seguranca.extrair_linhas_insert(_sql(t.tabela_sql, linha), t.tabela_sql)
        self.assertEqual(erros, [])
        return validar_e_preparar(t, linhas, self.insts_nacab())


class RegrasNoEnvio(Base):
    """Pelo caminho real do upload (H)."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.plano_pi = plano.objects.create(instituicao=cls.nacab, nome='PI NACAB', tipo_plano='participacao_informada',
                                            valor_contratado=D('0'), regiao=cls.r3)
        cls.meta_pi = meta.objects.create(id=BLOCO_NACAB * 1000000 + 50, plano=cls.plano_pi,
                                          codigo_local='PI-1', descricao='Meta da PI')

    def _atividade(self, **extra):
        linha = dict(plano_id=self.plano_nacab.id, meta_id=self.meta_nacab.id, regiao_id=self.r3.id,
                     codigo='T1', descricao='Atividade de teste', dt_inicio='2026-05-01',
                     dt_fim='2026-12-31', situacao_atividade_id=self.situacao.id,
                     classificacao_atividade_id=self.classificacao.id)
        linha.update(extra)
        return self._enviar('atividade', linha)[1]

    def _orcamento(self, **extra):
        linha = dict(plano_id=self.plano_nacab.id, ano=2026, mes=6, nivel_3='Teste',
                     rubrica_padrao_id=self.rubrica.id, valor=100, valor_nao_alocado_atividades=0)
        linha.update(extra)
        return self._enviar('orcamento_rubrica', linha)[1]

    def test_linhas_corretas_passam(self):
        self.assertEqual(self._atividade(), [])
        self.assertEqual(self._orcamento(), [])

    def test_meta_de_outro_plano_da_mesma_ati(self):
        self.assertIn('outro plano de trabalho', self._atividade(meta_id=self.meta_pi.id)[0])

    def test_data_final_antes_da_inicial(self):
        self.assertIn('anterior a dt_inicio', self._atividade(dt_inicio='2026-12-31', dt_fim='2026-01-01')[0])

    def test_data_fora_do_ciclo(self):
        self.assertIn('fora do ciclo', self._atividade(dt_inicio='2019-01-01')[0])

    def test_atividade_sem_codigo(self):
        self.assertIn('sem código', self._atividade(codigo='')[0])

    def test_mensagem_diz_onde_o_que_e_como_corrigir(self):
        erro = self._orcamento(mes=13)[0]
        self.assertEqual(erro, 'Linha 1, coluna mes: o valor 13 não é um mês. Use um número de 1 a 12.')
        self.assertIn('fora do ciclo', self._orcamento(ano=1900)[0])
        self.assertIn('negativo', self._orcamento(valor=-5000)[0])

    def test_mesmo_erro_em_varias_linhas_vira_um_item(self):
        t = TABELAS['orcamento_rubrica']
        sql = ' '.join(_sql(t.tabela_sql, dict(plano_id=self.plano_nacab.id, ano=2026, mes=13, nivel_3=f'L{i}',
                                               rubrica_padrao_id=self.rubrica.id, valor=1,
                                               valor_nao_alocado_atividades=0)) for i in range(12))
        linhas, _ = seguranca.extrair_linhas_insert(sql, t.tabela_sql)
        erros = validar_e_preparar(t, linhas, self.insts_nacab())[1]
        self.assertEqual(len(erros), 1)
        self.assertTrue(erros[0].startswith('12 linhas (1, 2, 3, 4, 5, 6, 7, 8 e mais 4), coluna mes'))


class RegrasDaLinha(Base):
    """`achados_da_linha` direto (I.2 e I.4)."""

    def test_percentual(self):
        self.assertEqual(_chaves('rateio_planejado', rateio_planejado(percentual=D('250'))), ['percentual_acima_100'])
        self.assertEqual(_chaves('rateio_planejado', rateio_planejado(percentual=D('-1'))), ['percentual_negativo'])
        self.assertEqual(_chaves('rateio_planejado', rateio_planejado(percentual=D('62'))), [])

    def test_lancamento_negativo_zero_e_parte_maior_que_o_todo(self):
        """Nada negativo, nem estorno (decisão do Paulo, 21/10)."""
        base = dict(dt_lancamento=datetime.date(2026, 5, 1), descricao='x', num_documento='1', rubrica_ati='x')
        self.assertIn('valor_lancamento_negativo',
                      _chaves('lancamento', lancamento(valor_lancamento=D('-10'), valor_atividade=D('0'), **base)))
        self.assertIn('lancamento_zero', _chaves('lancamento', lancamento(valor_lancamento=D('0'), valor_atividade=D('0'), **base)))
        self.assertEqual(_chaves('lancamento', lancamento(valor_lancamento=D('100'), valor_atividade=D('150'), **base)),
                         ['lancamento_atividade_maior'])

    def test_contas_do_rh(self):
        ok = dict(salario_base_bruto=D('1000'), gratificacao_comissao_bruto=D('200'), outros_proventos_bruto=D('0'),
                  total_proventos_bruto=D('1200'), total_proventos_liquido=D('0'))
        # ALERTA, não erro: a fórmula das ATIs ainda não está confirmada (ver regras_tabelas.py)
        self.assertNotIn('custo_bruto', _chaves('funcionario_custo', funcionario_custo(**ok), ALERTA))
        errado = funcionario_custo(**{**ok, 'total_proventos_bruto': D('999')})
        self.assertIn('custo_bruto', _chaves('funcionario_custo', errado, ALERTA))
        self.assertNotIn('custo_bruto', _chaves('funcionario_custo', errado, ERRO))
        # líquido 0 = a ATI não calcula (medido em 21/10) — nem alerta
        self.assertNotIn('custo_liquido', _chaves('funcionario_custo', funcionario_custo(**ok), ALERTA))
        self.assertIn('custo_liquido', _chaves('funcionario_custo', funcionario_custo(**{**ok, 'total_proventos_liquido': D('5')}), ALERTA))

    def test_funcionario_saldos_e_demissao(self):
        self.assertEqual(violacoes('funcionario', funcionario(dt_contratacao=datetime.date(2019, 3, 1))), [])
        self.assertIn('funcionario_saldo_total', _chaves('funcionario', funcionario(saldo_anterior_13=D('10'), saldo_anterior_total=D('0'))))
        self.assertIn('funcionario_demissao_par', _chaves('funcionario', funcionario(dt_demissao=datetime.date(2026, 1, 1))))
        self.assertIn('funcionario_datas', _chaves('funcionario', funcionario(
            dt_contratacao=datetime.date(2026, 3, 1), dt_demissao=datetime.date(2026, 1, 1))))

    def test_rubrica_nao_alocado_maior_que_o_valor(self):
        self.assertIn('rubrica_nao_alocado', _chaves('orcamento_rubrica', orcamento_rubrica(
            ano=2026, mes=1, valor=D('10'), valor_nao_alocado_atividades=D('11'))))

    def test_cnpj_alfanumerico_mascara_uf_e_cep(self):
        self.assertTrue(cnpj_valido('12ABC34501DE35'))     # exemplo da Receita (alfanumérico)
        self.assertTrue(cnpj_valido('00000000000191'))     # numérico antigo continua valendo
        self.assertFalse(cnpj_valido('12ABC34501DE36'))
        f = fornecedor(cnpj='12.abc.345/01de-35', cep='30130-000', sigla_estado='mg', nome='X', cidade='BH')
        normalizar('fornecedor', f)
        self.assertEqual((f.cnpj, f.cep, f.sigla_estado), ('12ABC34501DE35', '30130000', 'MG'))
        self.assertEqual(_chaves('fornecedor', f), [])
        self.assertEqual(_chaves('fornecedor', fornecedor(cnpj='12ABC34501DE36', sigla_estado='XX', cep='123', nome='X', cidade='Y')),
                         ['fornecedor_cnpj', 'fornecedor_uf', 'fornecedor_cep'])

    def test_fora_de_epoca_e_alerta_nao_erro(self):
        """Decisão do Paulo (21/10): dado fora de época sobe, com aviso."""
        t = timesheet(funcionario=self.func, atividade=self.ativ, dt_timesheet=datetime.date(2025, 3, 1),
                      horas_realizadas=D('8'))
        self.assertEqual(_chaves('timesheet', t, ERRO), [])
        self.assertEqual(set(_chaves('timesheet', t, ALERTA)), {'timesheet_fora_atividade', 'timesheet_fora_contrato'})


class RegrasDoLote(Base):
    """Somas entre linhas do envio e o que já está no banco (I.3)."""

    def _lote(self, slug, objs, nivel=ERRO):
        return [a.chave for _i, a in achados_do_lote(slug, objs) if a.nivel == nivel]

    def test_24_horas_por_dia_somando_o_banco(self):
        dia = datetime.date(2026, 5, 4)
        timesheet.objects.create(funcionario=self.func, atividade=self.ativ, dt_timesheet=dia, horas_realizadas=D('20'))
        novo = timesheet(funcionario=self.func, atividade=self.ativ, dt_timesheet=dia, horas_realizadas=D('5'))
        self.assertEqual(self._lote('timesheet', [novo]), ['timesheet_24h'])
        novo.horas_realizadas = D('4')
        self.assertEqual(self._lote('timesheet', [novo]), [])

    def test_rateio_ate_100_somando_o_banco(self):
        rateio_planejado.objects.create(funcionario=self.func, plano=self.plano_nacab, percentual=D('70'))
        self.assertEqual(self._lote('rateio_planejado', [rateio_planejado(funcionario=self.func, plano=self.plano_nacab,
                                                                          percentual=D('40'))]), ['rateio_100'])

    def test_orcamento_nao_passa_do_contrato(self):
        acima = self.plano_nacab.valor_contratado + 1
        self.assertEqual(self._lote('orcamento_rubrica', [orcamento_rubrica(plano=self.plano_nacab, ano=2026, mes=1,
                                                                            valor=acima, rubrica_padrao=self.rubrica)]),
                         ['orcamento_contratado'])

    def test_atividades_fecham_com_a_rubrica(self):
        orcamento_rubrica.objects.create(plano=self.plano_nacab, ano=2026, mes=3, nivel_3='R', rubrica_padrao=self.rubrica,
                                         valor=D('100'), valor_nao_alocado_atividades=D('20'))
        linha = lambda v: orcamento_atividade(atividade=self.ativ, rubrica_padrao=self.rubrica, ano=2026, mes=3, valor=D(v))
        self.assertEqual(self._lote('orcamento_atividade', [linha('90')]), ['orc_atividade_passa'])          # 90 > 100-20
        self.assertEqual(self._lote('orcamento_atividade', [linha('50')], ALERTA), ['orc_atividade_falta'])  # ainda falta
        self.assertEqual(self._lote('orcamento_atividade', [linha('80')]) + self._lote('orcamento_atividade', [linha('80')], ALERTA), [])

    def test_alertas_aparecem_no_envio(self):
        t = timesheet(funcionario=self.func, atividade=self.ativ, dt_timesheet=datetime.date(2025, 3, 1), horas_realizadas=D('8'))
        alertas = alertas_do_envio(TABELAS['timesheet'], [t])
        self.assertTrue(any('fora do período da atividade' in a for a in alertas))


class LimpezaDoQueJaEstaNoBanco(CenarioPortal):
    """`manage.py limpar_dados_fora_das_regras`: acha pelo MESMO critério do envio; só apaga com
    --aplicar; não toca no que está correto."""

    def test_lista_sem_apagar_e_apaga_com_aplicar(self):
        base = dict(plano=self.plano_nacab, ano=2026, rubrica_padrao=self.rubrica, valor=D('10'),
                    valor_nao_alocado_atividades=D('0'))
        certa = orcamento_rubrica.objects.create(mes=6, nivel_3='Certa', **base)
        errada = orcamento_rubrica.objects.create(mes=13, nivel_3='Errada', **base)   # entrou por fora do envio

        saida = StringIO()
        call_command('limpar_dados_fora_das_regras', stdout=saida)
        self.assertIn(f'id={errada.pk}', saida.getvalue())
        self.assertEqual(orcamento_rubrica.objects.count(), 2)   # só listou

        call_command('limpar_dados_fora_das_regras', '--aplicar', stdout=StringIO())
        self.assertEqual(list(orcamento_rubrica.objects.values_list('pk', flat=True)), [certa.pk])
