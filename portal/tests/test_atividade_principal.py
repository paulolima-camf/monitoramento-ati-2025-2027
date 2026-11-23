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
from portal.relatorio import _outro_plano, _secundarias_do_plano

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

    # ------------------------------------------------------------------ pré-marca de espaços (16/11)
    def test_novo_relatorio_pre_marca_espacos_reconhecidos_da_meta(self):
        """Na primeira abertura da ficha (fluxo "Novo"), os espaços da MESMA meta vêm pré-marcados;
        os de outra meta, não. Decisão do Paulo, 16/11/2026."""
        from ati_acomp.models import espaco_participativo
        from ati_camf.models import categoria_espaco_participativo
        catg = categoria_espaco_participativo.objects.create(nome='Reunião Regional X')
        comum = dict(categoria_espaco_participativo=catg, modalidade='presencial', regiao=self.r3,
                     num_participantes=5, num_profissionais_ati=2, pauta='x')
        # atv_pi_pref (MR02) é a principal da meta mp_pi; atv_sec (MR03) é de OUTRA meta.
        e_reco = espaco_participativo.objects.create(
            atividade=self.atv_pi_pref, dt_inicio='2026-09-10 09:00', dt_fim='2026-09-10 12:00', **comum)
        e_outro = espaco_participativo.objects.create(
            atividade=self.atv_sec, dt_inicio='2026-09-11 09:00', dt_fim='2026-09-11 12:00', **comum)
        r = self.entrar(self.user_nacab).get(
            reverse('portal:relatorio_novo'),
            {'regiao': self.r3.id, 'meta': self.mp_pi.id, 'mes': '2026-09'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context['sel_espacos'], {e_reco.id})
        self.assertNotIn(e_outro.id, r.context['espacos_reconhecidos'])

    # ------------------------------------------------------------------ ID da ATI + sugestão (19/11)
    def _espaco(self, ativ, dia, id_externo=None):
        from ati_acomp.models import espaco_participativo
        from ati_camf.models import categoria_espaco_participativo
        catg, _ = categoria_espaco_participativo.objects.get_or_create(nome='Reunião Regional X')
        return espaco_participativo.objects.create(
            atividade=ativ, id_externo=id_externo, categoria_espaco_participativo=catg,
            modalidade='presencial', regiao=self.r3, num_participantes=5, num_profissionais_ati=2,
            pauta='x', dt_inicio=f'2026-09-{dia:02d} 09:00', dt_fim=f'2026-09-{dia:02d} 12:00')

    def _abrir_novo(self):
        return self.entrar(self.user_nacab).get(
            reverse('portal:relatorio_novo'),
            {'regiao': self.r3.id, 'meta': self.mp_pi.id, 'mes': '2026-09'})

    def test_ficha_mostra_id_externo_e_nao_o_id_interno(self):
        """Defeito de 19/11/2026: a ficha mostrava a PK (bloco de milhão) e a ATI não achava o
        espaço pelo número que ela conhece."""
        e = self._espaco(self.atv_pi_pref, 10, id_externo='6328')
        r = self._abrir_novo()
        self.assertContains(r, '<strong>6328</strong>')
        self.assertNotContains(r, f'<strong>{e.id}</strong>')
        self.assertEqual(r.context['espacos_info'][e.id]['id_externo'], '6328')

    def test_espaco_sem_id_externo_aparece_como_sem_id(self):
        e = self._espaco(self.atv_pi_pref, 10)
        r = self._abrir_novo()
        self.assertContains(r, '<strong>sem ID</strong>')
        self.assertEqual(r.context['espacos_info'][e.id]['id_externo'], 'sem ID')

    def test_lista_ordenada_pelo_id_externo_numerico(self):
        e10 = self._espaco(self.atv_pi_pref, 10, id_externo='10')
        e9 = self._espaco(self.atv_pi_pref, 11, id_externo='9')
        sem = self._espaco(self.atv_pi_pref, 12)
        r = self._abrir_novo()
        self.assertEqual([e.id for e in r.context['espacos']], [e9.id, e10.id, sem.id])

    def test_novo_pre_marca_espaco_pela_atividade_secundaria(self):
        """Regra ampliada em 19/11: principal de OUTRA meta, mas uma secundária é desta meta."""
        from ati_acomp.models import espaco_participativo_atividade
        e_sec = self._espaco(self.atv_sec, 10, id_externo='77')
        espaco_participativo_atividade.objects.create(espaco_participativo=e_sec, atividade=self.atv_pi_pref)
        e_fora = self._espaco(self.atv_sec, 11, id_externo='78')
        r = self._abrir_novo()
        self.assertIn(e_sec.id, r.context['sel_espacos'])
        self.assertIn(e_sec.id, r.context['espacos_reconhecidos'])
        self.assertNotIn(e_fora.id, r.context['sel_espacos'])

    def test_edicao_so_sugere_sem_marcar(self):
        """Na ficha já salva a escolha manda: o espaço da meta vem com 'sugerido', não marcado."""
        e = self._espaco(self.atv_pi_pref, 10, id_externo='55')
        reg = registro_entrega.objects.create(
            id_externo='sug1', origem='NACAB-R3', meta_padrao_monitoramento=self.mp_pi,
            regiao=self.r3, periodo_avaliatorio='2026-09')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertNotIn(e.id, r.context['sel_espacos'])
        self.assertIn(e.id, r.context['espacos_sugeridos'])
        self.assertContains(r, 'Marcar os sugeridos (1)')

    def test_espaco_com_id_do_bloco_e_gravado_pelo_salvar(self):
        """Defeito de 23/11/2026 (Daniela, NACAB): com USE_THOUSAND_SEPARATOR o checkbox saía com
        value="2.000.900"; o servidor descartava (não é só dígito) e a marcação sumia ao salvar.
        Id do bloco de milhão de propósito — em banco de teste com id 1, 2, 3 o defeito não aparece."""
        from camf.models import registro_entrega_espaco
        e = self._espaco(self.atv_pi_pref, 10, id_externo='6470')
        e.delete()
        e.id = BLOCO_NACAB * 1000000 + 900
        e.save(force_insert=True)
        reg = registro_entrega.objects.create(
            id_externo='blk1', origem='NACAB-R3', meta_padrao_monitoramento=self.mp_pi,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='em_andamento')
        url = reverse('portal:relatorio_editar', args=[reg.pk])
        c = self.entrar(self.user_nacab)
        r = c.get(url)
        self.assertContains(r, f'name="espacos" value="{e.id}"')
        self.assertNotContains(r, 'value="2.000.900"')
        c.post(url, {'situacao_execucao': 'em_andamento', 'periodo_avaliatorio': '2026-09',
                     'espacos': [str(e.id)]})
        self.assertTrue(registro_entrega_espaco.objects.filter(
            registro_entrega=reg, espaco_participativo=e).exists())

    # ------------------------------------------------------------------ filtro das secundárias
    def test_secundarias_dedup_e_sem_gestao(self):
        opcoes = _secundarias_do_plano(self.plano_guaicuy_r4)
        codigos = [a.codigo for a in opcoes]
        self.assertEqual(codigos, ['X1'])           # dedup por código; gestão fora
        self.assertEqual(opcoes[0].id, self.atv_fim.id)  # fica a primeira linha do código

    def test_secundarias_excluem_a_principal(self):
        opcoes = _secundarias_do_plano(self.plano_guaicuy_r4, excluir_codigo='X1')
        self.assertEqual(opcoes, [])

    # ------------------------------------------------------------------ outro plano (27/10/2026)
    def test_outro_plano_mesma_regiao(self):
        self.assertEqual(_outro_plano(self.plano_pi_r3), self.plano_nacab)
        self.assertEqual(_outro_plano(self.plano_nacab), self.plano_pi_r3)

    def test_outro_plano_none_sem_regiao_diferente(self):
        # plano_pi_r4 (Guaicuy) não tem relação de "outro plano" com plano_pi_r3 (NACAB) — regiões
        # diferentes não contam como "a mesma região, outro tipo de plano".
        self.assertNotEqual(_outro_plano(self.plano_pi_r4), self.plano_pi_r3)

    def test_ficha_mostra_secao_do_outro_plano_no_dropdown(self):
        # atv_anexo é classificada como "Meio" (não entra no dropdown, que só lista finalísticas) —
        # precisa de uma atividade FIM de verdade no outro plano (Anexo/R3) pra este teste.
        atv_anexo_fim = atividade.objects.create(
            plano=self.plano_nacab, meta=self.meta_nacab, regiao=self.r3, codigo='A-FIM',
            descricao='Atividade finalística do Anexo', dt_inicio='2026-05-01', dt_fim='2027-08-31',
            situacao_atividade=self.situacao, classificacao_atividade=self.cl_fim)
        reg = registro_entrega.objects.create(
            id_externo='op1', origem='NACAB-R3', meta_padrao_monitoramento=self.mp_pi,
            regiao=self.r3, periodo_avaliatorio='2026-09')
        registro_entrega_atividade.objects.create(
            registro_entrega=reg, atividade=atv_anexo_fim, principal=False)
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertContains(r, 'dd-grupo-titulo')
        self.assertContains(r, self.plano_nacab.get_tipo_plano_display())
        # A atividade do outro plano, já vinculada, vem marcada — por id, não por código.
        self.assertContains(
            r, f'<input type="checkbox" name="atividades" value="{atv_anexo_fim.id}" checked>')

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

    def test_salvar_aceita_secundaria_do_outro_plano_da_mesma_regiao(self):
        """Secundária de plano distinto (27/10/2026, decisão do João — sem esperar alinhamento com
        o financeiro): atv_anexo é do plano Anexo de R3/NACAB, "o outro plano" da meta PI (também
        R3/NACAB) — agora ENTRA como secundária, não é mais recusada."""
        self.entrar(self.user_nacab).post(reverse('portal:relatorio_novo'), {
            'regiao': self.r3.id, 'meta_padrao_monitoramento': self.mp_pi.id,
            'periodo_avaliatorio': '2026-09',
            'atividades': [self.atv_anexo.id],
        })
        reg = registro_entrega.objects.get()
        secundarias = set(registro_entrega_atividade.objects
                          .filter(registro_entrega=reg, principal=False)
                          .values_list('atividade_id', flat=True))
        self.assertEqual(secundarias, {self.atv_anexo.id})

    def test_salvar_recusa_secundaria_de_regiao_diferente(self):
        """A trava continua existindo pra região/instituição diferente — só o OUTRO plano da MESMA
        região é aceito. atv_pi_num é do plano PI de R4/Guaicuy, sem relação com a meta PI de R3."""
        self.entrar(self.user_nacab).post(reverse('portal:relatorio_novo'), {
            'regiao': self.r3.id, 'meta_padrao_monitoramento': self.mp_pi.id,
            'periodo_avaliatorio': '2026-09',
            'atividades': [self.atv_pi_num.id],
        })
        reg = registro_entrega.objects.get()
        secundarias = registro_entrega_atividade.objects.filter(registro_entrega=reg, principal=False)
        self.assertEqual(secundarias.count(), 0)
