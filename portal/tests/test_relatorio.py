# -*- coding: utf-8 -*-
"""Frente B — relatório mensal do finalístico: nota, visibilidade, formulário e evidência.

Acrescento ao cenário base o catálogo de monitoramento que a Frente B usa: uma meta padrão
quantitativa do grupo PADRAO (código '7', como no sistema do João), um critério de qualidade, e uma
faixa de quantidade em R3. Os testes cobrem o que mais importa: a nota sair certa das faixas, a
matriz da Irla, a trava de região/grupo, e o controle de acesso da evidência (a ATI baixa a dela; a
outra ATI recebe 404; a CAMF baixa).
"""
import tempfile
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse

from ati_orc.models import atividade
from ati_acomp.models import espaco_participativo
from camf import monitoramento_regras as regras
from camf.models import (categoria_espaco_participativo, criterio_qualidade_meta,
                         meta_padrao_monitoramento, meta_padrao_monitoramento_criterio,
                         meta_regra_quantidade, registro_entrega, registro_entrega_atividade,
                         registro_entrega_espaco, registro_entrega_evidencia)

from .base import CenarioPortal


class MonitoramentoBase(CenarioPortal):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.r3.grupo_plano_trabalho = 'padrao'; cls.r3.save()
        cls.r4.grupo_plano_trabalho = 'padrao'; cls.r4.save()
        cls.criterio = criterio_qualidade_meta.objects.create(nome='Dados de Participação')
        cls.meta_pad = meta_padrao_monitoramento.objects.create(
            grupo_plano_trabalho='padrao', codigo='7', descricao='Envolvimento das pessoas atingidas',
            produto_principal='Listas de presença', peso=2, indica_quantitativa=True,
            tipo_valor_quantidade='numero')
        meta_padrao_monitoramento_criterio.objects.create(
            meta_padrao_monitoramento=cls.meta_pad, criterio_qualidade=cls.criterio)
        cls.meta_r1r2 = meta_padrao_monitoramento.objects.create(
            grupo_plano_trabalho='r1r2', codigo='1', descricao='Formações', produto_principal='Listas',
            peso=1, indica_quantitativa=False)
        # Faixa de R3 para a meta 7: 270+ = 10; 100-134 = 4; ≤99 = 0.
        for vmin, vmax, nota in [(270, None, 10), (135, 199, 6), (100, 134, 4), (None, 99, 0)]:
            meta_regra_quantidade.objects.create(meta_padrao_monitoramento=cls.meta_pad,
                                                 regiao=cls.r3, valor_min=vmin, valor_max=vmax, nota=nota)
        cls.atv = atividade.objects.create(
            plano=cls.plano_nacab, meta=cls.meta_nacab, regiao=cls.r3, codigo='MA04',
            descricao='Assessoria', dt_inicio='2026-05-01', dt_fim='2027-08-31',
            situacao_atividade=cls.situacao, classificacao_atividade=cls.classificacao)
        cls.categoria = categoria_espaco_participativo.objects.create(nome='Comissão')
        cls.esp = espaco_participativo.objects.create(
            atividade=cls.atv, categoria_espaco_participativo=cls.categoria, modalidade='presencial',
            regiao=cls.r3, dt_inicio='2026-05-04 09:00', dt_fim='2026-05-04 12:00',
            num_participantes=10, num_profissionais_ati=2, pauta='Escuta')


class NotaEVisibilidade(MonitoramentoBase):
    def test_faixa_de_quantidade(self):
        self.assertEqual(regras.nota_quantidade(self.meta_pad, self.r3, 280), 10)
        self.assertEqual(regras.nota_quantidade(self.meta_pad, self.r3, 120), 4)
        self.assertEqual(regras.nota_quantidade(self.meta_pad, self.r3, 10), 0)

    def test_visibilidade_matriz(self):
        self.assertEqual(regras.campos_visiveis('nao_iniciada', 'dentro'), set())
        self.assertEqual(regras.campos_visiveis('nao_iniciada', 'atencao'), {'justificativa', 'acomp_camf'})
        self.assertIn('metodologia', regras.campos_visiveis('em_andamento', 'dentro'))
        concl = regras.campos_visiveis('concluida', 'dentro')
        self.assertIn('data_entrega', concl)
        self.assertNotIn('proximos_passos', concl)  # dentro do prazo fecha próximos passos

    def test_nota_item_composta(self):
        r = registro_entrega.objects.create(
            id_externo='x1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, qtd_metas_aplicadas=Decimal('280'), nota_prazo=Decimal('10'))
        registro_entrega_evidencia.objects.create(
            registro_entrega=r, tipo='criterio', criterio_qualidade_meta=self.criterio,
            arquivo=SimpleUploadedFile('e.pdf', b'x'))
        notas = regras.calcular_notas(r)
        self.assertEqual(notas['nota_quantidade'], 10)
        self.assertEqual(notas['nota_qualidade'], Decimal('10.00'))  # 1 de 1 critério
        # com pesquisa quantitativa: 10*.35 + 10*.35 + 10*.15 = 8.5 (teto)
        self.assertEqual(notas['nota_item'], Decimal('8.50'))
        # sem pesquisa: 10*.35+10*.35+10*.30 = 10
        self.assertEqual(notas['nota_item_sem_pesquisa'], Decimal('10.00'))


class TelasRelatorio(MonitoramentoBase):
    def test_lista_abre(self):
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Relatório mensal')

    def test_novo_cria_registro_e_vinculos(self):
        r = self.entrar(self.user_nacab).post(reverse('portal:relatorio_novo'), {
            'regiao': self.r3.id, 'meta_padrao_monitoramento': self.meta_pad.id,
            'periodo_avaliatorio': '2026-09', 'situacao_execucao': 'concluida',
            'situacao_prazo': 'dentro', 'dt_entrega': '2026-09-20',
            'qtd_metas_aplicadas': '280', 'atividades': [self.atv.id], 'espacos': [self.esp.id],
        })
        reg = registro_entrega.objects.get()
        self.assertRedirects(r, reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertEqual(reg.origem, 'NACAB-R3')
        self.assertTrue(reg.id_externo)
        self.assertEqual(registro_entrega_atividade.objects.filter(registro_entrega=reg).count(), 1)
        self.assertEqual(registro_entrega_espaco.objects.filter(registro_entrega=reg).count(), 1)

    def test_regiao_de_outra_ati_recusada(self):
        r = self.entrar(self.user_guaicuy).post(reverse('portal:relatorio_novo'), {
            'regiao': self.r3.id, 'meta_padrao_monitoramento': self.meta_pad.id,
            'periodo_avaliatorio': '2026-09'})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'região da sua instituição')
        self.assertEqual(registro_entrega.objects.count(), 0)

    def test_meta_de_outro_grupo_recusada(self):
        r = self.entrar(self.user_nacab).post(reverse('portal:relatorio_novo'), {
            'regiao': self.r3.id, 'meta_padrao_monitoramento': self.meta_r1r2.id,
            'periodo_avaliatorio': '2026-09'})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'grupo de plano de trabalho')
        self.assertEqual(registro_entrega.objects.count(), 0)

    def test_editar_salva_e_recalcula(self):
        reg = registro_entrega.objects.create(
            id_externo='y1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09')
        c = self.entrar(self.user_nacab)
        r = c.post(reverse('portal:relatorio_editar', args=[reg.pk]), {
            'periodo_avaliatorio': '2026-09', 'situacao_execucao': 'concluida',
            'situacao_prazo': 'dentro', 'qtd_metas_aplicadas': '280', 'nota_prazo': '10',
            'metodologia': 'assim', 'atividades': [self.atv.id]})
        self.assertRedirects(r, reverse('portal:relatorio_editar', args=[reg.pk]))
        reg.refresh_from_db()
        self.assertEqual(reg.metodologia, 'assim')
        self.assertEqual(reg.nota_quantidade, 10)

    def test_camf_e_redirecionada(self):
        r = self.entrar(self.user_camf).get(reverse('portal:relatorio_novo'))
        self.assertRedirects(r, reverse('portal:relatorio'))


class AcessoEvidencia(MonitoramentoBase):
    @override_settings(MEDIA_ROOT=tempfile.mkdtemp())
    def test_evidencia_upload_e_acesso(self):
        reg = registro_entrega.objects.create(
            id_externo='z1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09')
        c = self.entrar(self.user_nacab)
        r = c.post(reverse('portal:relatorio_editar', args=[reg.pk]), {
            'acao': 'evidencia', 'tipo': 'criterio', 'criterio': self.criterio.id,
            'arquivo': SimpleUploadedFile('prova.pdf', b'conteudo', 'application/pdf')})
        self.assertRedirects(r, reverse('portal:relatorio_editar', args=[reg.pk]))
        ev = registro_entrega_evidencia.objects.get()
        url = ev.arquivo.url
        # a NACAB baixa a dela; a Guaicuy recebe 404; a CAMF baixa
        self.assertEqual(self.entrar(self.user_nacab).get(url).status_code, 200)
        self.assertEqual(self.entrar(self.user_guaicuy).get(url).status_code, 404)
        self.assertEqual(self.entrar(self.user_camf).get(url).status_code, 200)

    @override_settings(MEDIA_ROOT=tempfile.mkdtemp())
    def test_evidencia_extensao_recusada(self):
        reg = registro_entrega.objects.create(
            id_externo='z2', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09')
        r = self.entrar(self.user_nacab).post(reverse('portal:relatorio_editar', args=[reg.pk]), {
            'acao': 'evidencia', 'tipo': 'produto_principal',
            'arquivo': SimpleUploadedFile('malicioso.exe', b'x', 'application/octet-stream')})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'não aceita')
        self.assertEqual(registro_entrega_evidencia.objects.count(), 0)
