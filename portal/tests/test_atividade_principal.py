# -*- coding: utf-8 -*-
"""Atividade principal × secundárias no relatório mensal.

Cobre o helper que DERIVA a principal do orçamento — incluindo a ponte de código que tolera a meta
local gravada como '2' (ADAI/Guaicuy) ou como 'PI-2' (IBGP/NACAB) — e o salvamento, que grava a
principal com `principal=True` (derivada, não vinda do formulário) e as secundárias com
`principal=False`, sem deixar a principal virar secundária.
"""
from decimal import Decimal

from django.urls import reverse

from ati_camf.models import classificacao_atividade, plano
from ati_orc.models import atividade, meta
from camf.catalogo_atividades import atividade_principal, principais_para
from camf.models import (meta_padrao_monitoramento, registro_entrega,
                         registro_entrega_atividade)
from portal.relatorio import _secundarias_do_plano

from .base import BLOCO_GUAICUY, BLOCO_NACAB, CenarioPortal


class AtividadePrincipal(CenarioPortal):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()

        def meta_padrao(codigo, descricao):
            return meta_padrao_monitoramento.objects.create(
                grupo_plano_trabalho='padrao', codigo=codigo, descricao=descricao,
                produto_principal='x', peso=1)

        def ativ(plano_obj, meta_obj, regiao, codigo, descricao):
            return atividade.objects.create(
                plano=plano_obj, meta=meta_obj, regiao=regiao, codigo=codigo, descricao=descricao,
                dt_inicio='2026-05-01', dt_fim='2027-08-31',
                situacao_atividade=cls.situacao, classificacao_atividade=cls.classificacao)

        cls.mp_anexo = meta_padrao('1', 'Formações (anexo)')
        cls.mp_pi = meta_padrao('PI-2', 'Espaços participativos')
        cls.mp_sem = meta_padrao('99', 'Meta sem atividade no plano')

        # Anexo em R3 (NACAB): a meta local '1' (meta_nacab) já existe no cenário base.
        cls.atv_anexo = ativ(cls.plano_nacab, cls.meta_nacab, cls.r3, 'A-PRINC', 'Principal do anexo')

        # PI em R4 (Guaicuy): meta local gravada como NÚMERO ('2').
        cls.plano_pi_r4 = plano.objects.create(
            instituicao=cls.guaicuy, nome='Participação Informada - Guaicuy (R4) 2025-2027',
            tipo_plano='participacao_informada', valor_contratado=Decimal('0'), regiao=cls.r4)
        cls.meta_pi_num = meta.objects.create(
            id=BLOCO_GUAICUY * 1000000 + 50, plano=cls.plano_pi_r4, codigo_local='2',
            descricao='PI meta 2 (local numérico)')
        cls.atv_pi_num = ativ(cls.plano_pi_r4, cls.meta_pi_num, cls.r4, 'PI-A2', 'Realização de espaços')

        # PI em R3 (NACAB): meta local gravada COM PREFIXO ('PI-2').
        cls.plano_pi_r3 = plano.objects.create(
            instituicao=cls.nacab, nome='Participação Informada - NACAB (R3) 2025-2027',
            tipo_plano='participacao_informada', valor_contratado=Decimal('0'), regiao=cls.r3)
        cls.meta_pi_pref = meta.objects.create(
            id=BLOCO_NACAB * 1000000 + 50, plano=cls.plano_pi_r3, codigo_local='PI-2',
            descricao='PI meta 2 (local com prefixo)')
        cls.atv_pi_pref = ativ(cls.plano_pi_r3, cls.meta_pi_pref, cls.r3, 'MR02', 'Reunião regional')

        # Uma secundária válida no MESMO plano da meta (PI de R3), para o teste de salvamento.
        cls.meta_pi_sec = meta.objects.create(
            id=BLOCO_NACAB * 1000000 + 51, plano=cls.plano_pi_r3, codigo_local='PI-3',
            descricao='PI meta 3')
        cls.atv_sec = ativ(cls.plano_pi_r3, cls.meta_pi_sec, cls.r3, 'MR03', 'Outra atividade do plano')

        # Cenário para o filtro das secundárias (dedup por código + exclusão de gestão/apoio):
        # no plano Anexo de R4, duas atividades FIM com o mesmo código e uma de GESTÃO.
        cls.cl_fim = classificacao_atividade.objects.create(nome='Fim')
        cls.cl_gestao = classificacao_atividade.objects.create(nome='Gestão')
        ativ_cl = lambda cod, desc, cl: atividade.objects.create(
            plano=cls.plano_guaicuy_r4, meta=cls.meta_guaicuy_r4, regiao=cls.r4, codigo=cod,
            descricao=desc, dt_inicio='2026-05-01', dt_fim='2027-08-31',
            situacao_atividade=cls.situacao, classificacao_atividade=cl)
        cls.atv_fim = ativ_cl('X1', 'Finalística', cls.cl_fim)
        ativ_cl('X1', 'Finalística (linha repetida)', cls.cl_fim)   # mesmo código -> dedup
        ativ_cl('G1', 'Gestão do projeto', cls.cl_gestao)           # gestão -> fora

    # ------------------------------------------------------------------ helper
    def test_anexo_resolve_pela_meta_local(self):
        self.assertEqual(atividade_principal(self.mp_anexo, self.r3), self.atv_anexo)

    def test_pi_com_meta_local_numerica(self):
        self.assertEqual(atividade_principal(self.mp_pi, self.r4), self.atv_pi_num)

    def test_pi_com_meta_local_prefixada(self):
        """A ponte tolera a ATI que gravou a meta local como 'PI-2' em vez de '2'."""
        self.assertEqual(atividade_principal(self.mp_pi, self.r3), self.atv_pi_pref)

    def test_meta_sem_atividade_retorna_none(self):
        self.assertIsNone(atividade_principal(self.mp_sem, self.r4))

    def test_mapa_em_lote(self):
        mapa = principais_para([self.r4], [self.mp_anexo, self.mp_pi, self.mp_sem])
        self.assertEqual(mapa.get((self.mp_pi.id, self.r4.id)), self.atv_pi_num)
        # Não há meta local '1' no plano PI de R4 -> mp_anexo não entra no mapa dessa região.
        self.assertNotIn((self.mp_anexo.id, self.r4.id), mapa)

    # ------------------------------------------------------------------ filtro das secundárias
    def test_secundarias_dedup_e_sem_gestao(self):
        opcoes = _secundarias_do_plano(self.plano_guaicuy_r4)
        codigos = [a.codigo for a in opcoes]
        self.assertEqual(codigos, ['X1'])           # dedup por código; gestão fora
        self.assertEqual(opcoes[0].id, self.atv_fim.id)  # fica a primeira linha do código

    def test_secundarias_excluem_a_principal(self):
        opcoes = _secundarias_do_plano(self.plano_guaicuy_r4, excluir_codigo='X1')
        self.assertEqual(opcoes, [])

    # ------------------------------------------------------------------ salvamento
    def test_salvar_grava_principal_e_secundarias(self):
        # A principal (atv_pi_pref) é mandada TAMBÉM, para provar que não vira secundária duplicada.
        self.entrar(self.user_nacab).post(reverse('portal:relatorio_novo'), {
            'regiao': self.r3.id, 'meta_padrao_monitoramento': self.mp_pi.id,
            'periodo_avaliatorio': '2026-09',
            'atividades': [self.atv_pi_pref.id, self.atv_sec.id],
        })
        reg = registro_entrega.objects.get()
        vinc = registro_entrega_atividade.objects.filter(registro_entrega=reg)
        principais = vinc.filter(principal=True)
        self.assertEqual(principais.count(), 1)
        self.assertEqual(principais.first().atividade_id, self.atv_pi_pref.id)
        secundarias = set(vinc.filter(principal=False).values_list('atividade_id', flat=True))
        self.assertEqual(secundarias, {self.atv_sec.id})

    def test_salvar_recusa_secundaria_de_outro_plano(self):
        # atv_anexo é do plano Anexo de R3 (outro plano) — não pode entrar como secundária da meta PI.
        self.entrar(self.user_nacab).post(reverse('portal:relatorio_novo'), {
            'regiao': self.r3.id, 'meta_padrao_monitoramento': self.mp_pi.id,
            'periodo_avaliatorio': '2026-09',
            'atividades': [self.atv_anexo.id],
        })
        reg = registro_entrega.objects.get()
        secundarias = registro_entrega_atividade.objects.filter(registro_entrega=reg, principal=False)
        self.assertEqual(secundarias.count(), 0)
