# -*- coding: utf-8 -*-
"""Frente B — relatório mensal do finalístico: nota, visibilidade, formulário e evidência.

Acrescento ao cenário base o catálogo de monitoramento que a Frente B usa: uma meta padrão
quantitativa do grupo PADRAO (código '7', como no sistema do João), um critério de qualidade, e uma
faixa de quantidade em R3. Os testes cobrem o que mais importa: a nota sair certa das faixas, a
matriz da Irla, a trava de região/grupo, e o controle de acesso da evidência (a ATI baixa a dela; a
outra ATI recebe 404; a CAMF baixa).
"""
import io
import tempfile
import zipfile
from datetime import datetime, timedelta
from unittest import mock
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from ati_orc.models import atividade
from ati_acomp.models import espaco_participativo
from camf import catalogo_datas as cat
from camf import monitoramento_regras as regras
from camf.models import (categoria_espaco_participativo, criterio_qualidade_meta,
                         meta_padrao_monitoramento, meta_padrao_monitoramento_criterio,
                         meta_prazo, meta_regra_quantidade, registro_entrega,
                         registro_entrega_atividade, registro_entrega_espaco,
                         registro_entrega_evidencia, registro_entrega_historico)

from portal.relatorio import _campos_faltando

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
        self.assertEqual(regras.campos_visiveis('nao_iniciada', 'atraso'), {'justificativa', 'acomp_camf'})
        self.assertIn('metodologia', regras.campos_visiveis('em_andamento', 'dentro'))
        concl = regras.campos_visiveis('concluida', 'dentro')
        self.assertIn('data_entrega', concl)
        self.assertNotIn('proximos_passos', concl)  # dentro do prazo fecha próximos passos


    def test_nota_item_composta(self):
        # nota_prazo agora é calculada (dt_entrega × dt_prevista) — "10" aqui vem de entrega no
        # prazo, não mais de um valor digitado direto no campo.
        r = registro_entrega.objects.create(
            id_externo='x1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, qtd_metas_aplicadas=Decimal('280'),
            dt_prevista='2026-09-30', dt_entrega='2026-09-30')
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

    def test_nota_qualidade_por_faixa(self):
        """Por faixa (Dicionário de Metas, "Critérios Gerais", 07/10/2026) — não é mais
        10 × (atendidos/exigidos) contínuo. Com 3 critérios exigidos, as 4 faixas:
        0/3=0%→0; 1/3≈33%→4 (abaixo de 50%); 2/3≈66%→7 (no mínimo 50%); 3/3=100%→10."""
        criterio2 = criterio_qualidade_meta.objects.create(nome='Relatoria e Memória do Processo')
        criterio3 = criterio_qualidade_meta.objects.create(nome='Publicização e Transparência')
        meta_pad2 = meta_padrao_monitoramento.objects.create(
            grupo_plano_trabalho='padrao', codigo='99', descricao='Meta de teste — 3 critérios',
            produto_principal='x', peso=1, indica_quantitativa=False)
        for c in (self.criterio, criterio2, criterio3):
            meta_padrao_monitoramento_criterio.objects.create(
                meta_padrao_monitoramento=meta_pad2, criterio_qualidade=c)
        r = registro_entrega.objects.create(
            id_externo='x2', origem='NACAB-R3', meta_padrao_monitoramento=meta_pad2, regiao=self.r3)

        self.assertEqual(regras.nota_qualidade(r), Decimal('0'))  # 0/3 = 0%

        registro_entrega_evidencia.objects.create(
            registro_entrega=r, tipo='criterio', criterio_qualidade_meta=self.criterio,
            arquivo=SimpleUploadedFile('a.pdf', b'x'))
        self.assertEqual(regras.nota_qualidade(r), Decimal('4'))  # 1/3 ≈ 33% -> 4, não 3.33

        registro_entrega_evidencia.objects.create(
            registro_entrega=r, tipo='criterio', criterio_qualidade_meta=criterio2,
            arquivo=SimpleUploadedFile('b.pdf', b'x'))
        self.assertEqual(regras.nota_qualidade(r), Decimal('7'))  # 2/3 ≈ 66% -> 7, não 6.67

        registro_entrega_evidencia.objects.create(
            registro_entrega=r, tipo='criterio', criterio_qualidade_meta=criterio3,
            arquivo=SimpleUploadedFile('c.pdf', b'x'))
        self.assertEqual(regras.nota_qualidade(r), Decimal('10'))  # 3/3 = 100%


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

    def test_novo_ja_registra_na_trilha_o_que_vem_preenchido(self):
        """Achado do João, 29/10/2026 (dados reais do teste dele): fichas criadas pela tela "Novo
        relatório" com a Seção 2 completa (comum em "Em andamento") não tinham NENHUMA linha em
        "Edições de campo" — a criação não passava pela trilha."""
        from camf.models import registro_entrega_edicao
        self.entrar(self.user_nacab).post(reverse('portal:relatorio_novo'), {
            'regiao': self.r3.id, 'meta_padrao_monitoramento': self.meta_pad.id,
            'periodo_avaliatorio': '2026-09', 'situacao_execucao': 'em_andamento',
            'situacao_prazo': 'dentro', 'metodologia': 'M', 'desafios': 'D', 'estrategias': 'E',
            'proximos_passos': 'P', 'necessita_acomp_camf': 'on', 'acomp_camf_descricao': 'A'})
        reg = registro_entrega.objects.get()
        edicoes = {e.campo: e for e in registro_entrega_edicao.objects.filter(registro_entrega=reg)}
        for campo in ('situacao_execucao', 'metodologia', 'desafios', 'estrategias',
                      'proximos_passos', 'necessita_acomp_camf', 'acomp_camf_descricao'):
            self.assertIn(campo, edicoes)
            self.assertEqual(edicoes[campo].usuario, self.user_nacab)
        self.assertIsNone(edicoes['metodologia'].valor_anterior)
        self.assertNotIn('justificativa', edicoes)   # ficou em branco, não é edição
        self.assertNotIn('sem_demanda_no_mes', edicoes)   # False -> False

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

    def test_salva_comentario_de_entregas_e_evidencias(self):
        """Item 2/9 (27/10/2026): campo novo no fim da Seção 3, mesmo tratamento dos demais
        campos de texto (CAMPOS_TEXTO) — salva no rascunho e volta preenchido na tela."""
        reg = registro_entrega.objects.create(
            id_externo='y-com', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09')
        c = self.entrar(self.user_nacab)
        r = c.post(reverse('portal:relatorio_editar', args=[reg.pk]), {
            'periodo_avaliatorio': '2026-09', 'situacao_execucao': 'concluida',
            'situacao_prazo': 'dentro',
            'comentario_entrega_ati': 'Anexei a ata da reunião como evidência.'})
        self.assertRedirects(r, reverse('portal:relatorio_editar', args=[reg.pk]))
        reg.refresh_from_db()
        self.assertEqual(reg.comentario_entrega_ati, 'Anexei a ata da reunião como evidência.')
        r = c.get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertContains(r, 'Anexei a ata da reunião como evidência.')

    def test_editar_grava_trilha_de_auditoria_por_campo(self):
        """Item 3 (27/10/2026): cada campo que mudou no POST vira uma linha em
        `registro_entrega_edicao`, com `origem='ati'` — campo que não mudou não gera linha."""
        from camf.models import registro_entrega_edicao
        reg = registro_entrega.objects.create(
            id_externo='y-aud', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', justificativa='original')
        c = self.entrar(self.user_nacab)
        c.post(reverse('portal:relatorio_editar', args=[reg.pk]), {
            'periodo_avaliatorio': '2026-09', 'situacao_execucao': 'concluida',
            'situacao_prazo': 'dentro', 'justificativa': 'original'})
        self.assertFalse(registro_entrega_edicao.objects.filter(
            registro_entrega=reg, campo='justificativa').exists())
        c.post(reverse('portal:relatorio_editar', args=[reg.pk]), {
            'periodo_avaliatorio': '2026-09', 'situacao_execucao': 'concluida',
            'situacao_prazo': 'dentro', 'justificativa': 'mudei agora'})
        edicao = registro_entrega_edicao.objects.get(registro_entrega=reg, campo='justificativa')
        self.assertEqual(edicao.origem, 'ati')
        self.assertEqual(edicao.usuario, self.user_nacab)
        self.assertEqual(edicao.valor_anterior, 'original')
        self.assertEqual(edicao.valor_novo, 'mudei agora')

    def test_comentario_de_entregas_nao_e_escondido_pelo_mapa_de_visibilidade(self):
        """Achado do João, 29/10/2026: o bloco tinha `data-bloco="comentario_entrega_ati"`, que não
        existe no mapa da Irla — o JS escondia todo `data-bloco` fora do mapa, então ele nunca
        aparecia. A visibilidade vem do painel da Seção 3 (só em Concluída), não do próprio campo."""
        reg = registro_entrega.objects.create(
            id_externo='y-vis', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertContains(r, 'id="bloco-comentario-entrega"')
        mapa = regras.mapa_visibilidade()
        blocos_conhecidos = {b for lista in mapa.values() for b in lista}
        # Varre o template inteiro (não só o que renderizou aqui) — o quadro de Espaços (acumulado)
        # tinha o mesmo defeito, só que dentro de um {% if %} que este cenário não abre.
        import os
        import re
        from django.conf import settings
        caminho = os.path.join(settings.BASE_DIR, 'portal', 'templates', 'portal', 'relatorio_form.html')
        with open(caminho, encoding='utf-8') as f:
            fonte = f.read()
        for bloco in set(re.findall(r'data-bloco="([a-z_]+)"', fonte)):
            self.assertIn(bloco, blocos_conhecidos, f'data-bloco="{bloco}" fora do mapa — sempre escondido')

    def test_salvar_de_novo_sem_mudar_a_data_nao_gera_nova_edicao(self):
        """Achado do João, 29/10/2026: a data de entrega era comparada como texto ("2026-09-10")
        contra o valor do banco (date) — cada "Salvar" gerava uma linha nova, mesmo sem mudança."""
        from camf.models import registro_entrega_edicao
        reg = registro_entrega.objects.create(
            id_externo='y-dt', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09')
        c = self.entrar(self.user_nacab)
        dados = {'periodo_avaliatorio': '2026-09', 'situacao_execucao': 'concluida',
                 'situacao_prazo': 'dentro', 'dt_entrega': '2026-09-10', 'qtd_metas_aplicadas': '280'}
        for _ in range(3):
            c.post(reverse('portal:relatorio_editar', args=[reg.pk]), dados)
        self.assertEqual(registro_entrega_edicao.objects.filter(registro_entrega=reg, campo='dt_entrega').count(), 1)
        self.assertEqual(registro_entrega_edicao.objects.filter(
            registro_entrega=reg, campo='qtd_metas_aplicadas').count(), 1)

    def test_autosave_registra_edicao_e_agrupa_digitacao(self):
        """Achado do João, 29/10/2026: os textos não apareciam na trilha porque o salvamento
        automático gravava antes do "Salvar" (sem registrar). Agora registra — e várias pausas da
        mesma pessoa no mesmo campo viram UMA linha (do valor original ao último)."""
        from camf.models import registro_entrega_edicao
        reg = registro_entrega.objects.create(
            id_externo='y-auto', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09')
        c = self.entrar(self.user_nacab)
        url = reverse('portal:relatorio_editar', args=[reg.pk])
        for texto in ['Ass', 'Assim', 'Assim mesmo']:
            c.post(url, {'acao': 'autosave', 'metodologia': texto})
        edicoes = registro_entrega_edicao.objects.filter(registro_entrega=reg, campo='metodologia')
        self.assertEqual(edicoes.count(), 1)
        self.assertIsNone(edicoes.first().valor_anterior)
        self.assertEqual(edicoes.first().valor_novo, 'Assim mesmo')

    def test_sequencia_real_do_navegador_registra_todos_os_textos(self):
        """Teste do João, 29/10/2026: metodologia/desafios/estratégias (salvos pelo automático,
        que manda TODOS os textos da tela a cada vez) sumiam da trilha; próximos passos (digitado
        por último, salvo pelo botão) e o acompanhamento (checkbox) apareciam."""
        from camf.models import registro_entrega_edicao
        reg = registro_entrega.objects.create(
            id_externo='y-nav', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida',
            situacao_prazo='atraso')
        c = self.entrar(self.user_nacab)
        url = reverse('portal:relatorio_editar', args=[reg.pk])
        token = c.get(url).context['dt_atualizacao_token']
        textos = dict.fromkeys(['justificativa', 'metodologia', 'desafios', 'estrategias',
                                'proximos_passos', 'acomp_camf_descricao', 'comentario_entrega_ati'], '')
        for campo, valor in [('metodologia', 'M'), ('desafios', 'D'), ('estrategias', 'E')]:
            textos[campo] = valor
            token = c.post(url, {'acao': 'autosave', **textos}).json()['token']
        textos['proximos_passos'] = 'P'
        c.post(url, {'periodo_avaliatorio': '2026-09', 'situacao_execucao': 'concluida',
                     'situacao_prazo': 'atraso', 'necessita_acomp_camf': 'on', **textos,
                     'dt_atualizacao_esperada': token})
        reg.refresh_from_db()
        self.assertEqual((reg.metodologia, reg.desafios, reg.estrategias, reg.proximos_passos),
                         ('M', 'D', 'E', 'P'))
        campos = set(registro_entrega_edicao.objects.filter(registro_entrega=reg).values_list('campo', flat=True))
        self.assertTrue({'metodologia', 'desafios', 'estrategias', 'proximos_passos',
                         'necessita_acomp_camf'} <= campos, campos)
        r = c.get(url)
        for rotulo in ['Metodologia', 'Desafios e dificuldades', 'Estratégias adotadas']:
            self.assertContains(r, f'<td>{rotulo}</td>')

    def test_autosave_devolve_token_e_salvar_depois_nao_e_recusado(self):
        """O autosave muda `dt_atualizacao` (token do aviso de sobrescrita, item 3b) — o JS usa o
        token devolvido; com ele, o "Salvar" da mesma pessoa passa normalmente."""
        reg = registro_entrega.objects.create(
            id_externo='y-tk2', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09')
        c = self.entrar(self.user_nacab)
        url = reverse('portal:relatorio_editar', args=[reg.pk])
        token = c.post(url, {'acao': 'autosave', 'metodologia': 'x'}).json()['token']
        r = c.post(url, {'periodo_avaliatorio': '2026-09', 'situacao_execucao': 'concluida',
                         'situacao_prazo': 'dentro', 'metodologia': 'x', 'desafios': 'y',
                         'dt_atualizacao_esperada': token}, follow=True)
        self.assertNotContains(r, 'Outra pessoa salvou')
        reg.refresh_from_db()
        self.assertEqual(reg.desafios, 'y')

    @override_settings(MEDIA_ROOT=tempfile.mkdtemp())
    def test_anexar_e_remover_evidencia_entra_na_trilha(self):
        """Achado do João, 29/10/2026: "quem anexou qual produto/critério" — sem schema novo, vai
        pra `registro_entrega_edicao` com `campo='evidencia:<id>'`."""
        from camf.models import registro_entrega_edicao
        reg = registro_entrega.objects.create(
            id_externo='y-ev', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida')
        c = self.entrar(self.user_nacab)
        url = reverse('portal:relatorio_editar', args=[reg.pk])
        c.post(url, {'acao': 'evidencia', 'tipo': 'criterio', 'criterio': self.criterio.id,
                     'arquivo': SimpleUploadedFile('lista.pdf', b'x', 'application/pdf')})
        ev = registro_entrega_evidencia.objects.get(registro_entrega=reg)
        anexo = registro_entrega_edicao.objects.get(registro_entrega=reg, campo=f'evidencia:{ev.id}')
        self.assertEqual(anexo.valor_novo, 'Critério "Dados de Participação": lista.pdf')
        r = c.get(url)
        self.assertContains(r, f'anexado por {self.user_nacab.username}')

        c.post(url, {'acao': 'remover_evidencia', 'evidencia_id': ev.id})
        remocao = registro_entrega_edicao.objects.filter(
            registro_entrega=reg, campo=f'evidencia:{ev.id}', valor_novo__isnull=True).get()
        self.assertEqual(remocao.valor_anterior, 'Critério "Dados de Participação": lista.pdf')
        r = c.get(url)
        self.assertContains(r, 'Removeu Critério')

    def test_devolutiva_nao_remove_arquivo_ja_enviado(self):
        """João, 09/11/2026: na devolutiva a ATI complementa, não apaga o que já mandou — senão
        some o "antes x depois" da trilha. O que ela anexou NESTA complementação continua
        removível (anexou o arquivo errado)."""
        from datetime import timedelta
        from django.utils import timezone
        from camf.models import registro_entrega_historico
        reg = registro_entrega.objects.create(
            id_externo='y-dev', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida',
            status='rejeitado', complementacao_prazo='2026-11-20')
        original = registro_entrega_evidencia.objects.create(
            registro_entrega=reg, tipo='produto_principal', arquivo='original.pdf')
        envio = registro_entrega_historico.objects.create(
            registro_entrega=reg, tipo_evento='enviado', usuario=self.user_nacab)
        nova = registro_entrega_evidencia.objects.create(
            registro_entrega=reg, tipo='produto_principal', arquivo='nova.pdf')
        registro_entrega_evidencia.objects.filter(pk=original.pk).update(
            dt_criacao=envio.dt_evento - timedelta(minutes=5))
        registro_entrega_evidencia.objects.filter(pk=nova.pk).update(
            dt_criacao=timezone.now() + timedelta(minutes=5))
        c = self.entrar(self.user_nacab)
        url = reverse('portal:relatorio_editar', args=[reg.pk])

        r = c.get(url)
        self.assertNotContains(r, f'name="evidencia_id" value="{original.id}"')
        self.assertContains(r, f'name="evidencia_id" value="{nova.id}"')

        r = c.post(url, {'acao': 'remover_evidencia', 'evidencia_id': original.id}, follow=True)
        self.assertContains(r, 'não podem ser removidos')
        self.assertTrue(registro_entrega_evidencia.objects.filter(pk=original.pk).exists())

        c.post(url, {'acao': 'remover_evidencia', 'evidencia_id': nova.id})
        self.assertFalse(registro_entrega_evidencia.objects.filter(pk=nova.pk).exists())

    def test_legenda_de_edicao_aparece_no_campo(self):
        """Item 3 (27/10/2026): legenda "Preenchido por Fulano em DD/MM HH:MM" embaixo do campo,
        a partir da última linha de `registro_entrega_edicao` daquele campo."""
        reg = registro_entrega.objects.create(
            id_externo='y-leg', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09')
        c = self.entrar(self.user_nacab)
        c.post(reverse('portal:relatorio_editar', args=[reg.pk]), {
            'periodo_avaliatorio': '2026-09', 'situacao_execucao': 'concluida',
            'situacao_prazo': 'dentro', 'metodologia': 'assim'})
        r = c.get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertIn('metodologia', r.context['legendas_edicao'])
        self.assertContains(r, f'Preenchido por {self.user_nacab.username}')

    def _segundo_usuario_nacab(self):
        from django.contrib.auth.models import Group, User
        from ati_camf.models import usuario_instituicao
        user = User.objects.create_user('outro.nacab', password='apenas-para-teste-nao-e-credencial')
        user.groups.add(Group.objects.get(name='ATI'))
        usuario_instituicao.objects.create(usuario=user, instituicao=self.nacab)
        return user

    def test_banner_em_preenchimento_aparece_so_pra_outra_pessoa(self):
        """Item 3b (27/10/2026): abrir a ficha marca `editando_por`/`editando_desde` — outra
        pessoa que abrir depois vê o banner; a própria pessoa que está editando, não."""
        outro = self._segundo_usuario_nacab()
        reg = registro_entrega.objects.create(
            id_externo='y-pres', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09')
        self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        reg.refresh_from_db()
        self.assertEqual(reg.editando_por, self.user_nacab)

        r_mesma_pessoa = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertIsNone(r_mesma_pessoa.context['quem_esta_editando'])

        r_outra_pessoa = self.entrar(outro).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertIsNotNone(r_outra_pessoa.context['quem_esta_editando'])
        self.assertContains(r_outra_pessoa, 'também está com esta ficha aberta')

    def test_banner_em_preenchimento_nao_aparece_depois_de_expirar(self):
        reg = registro_entrega.objects.create(
            id_externo='y-exp', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09',
            editando_por=self._segundo_usuario_nacab(),
            editando_desde=timezone.now() - timedelta(minutes=11))
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertIsNone(r.context['quem_esta_editando'])

    def test_heartbeat_renova_editando_desde(self):
        reg = registro_entrega.objects.create(
            id_externo='y-hb', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09')
        c = self.entrar(self.user_nacab)
        r = c.post(reverse('portal:relatorio_heartbeat', args=[reg.pk]))
        self.assertEqual(r.status_code, 200)
        reg.refresh_from_db()
        self.assertEqual(reg.editando_por, self.user_nacab)
        self.assertIsNotNone(reg.editando_desde)

    def test_aviso_sobrescrita_nao_salva_com_token_desatualizado(self):
        """Item 3b (27/10/2026): mesmo padrão já usado do lado CAMF — se `dt_atualizacao` mudou
        desde que a página foi carregada, avisa e NÃO sobrescreve."""
        reg = registro_entrega.objects.create(
            id_externo='y-tok', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', justificativa='original')
        c = self.entrar(self.user_nacab)
        # Recua o carimbo uma hora: no Windows o `create` e o `save` abaixo podiam cair no mesmo
        # instante do relógio, o token não mudava e o teste falhava de vez em quando (28/10/2026).
        registro_entrega.objects.filter(pk=reg.pk).update(
            dt_atualizacao=timezone.now() - timedelta(hours=1))
        reg.refresh_from_db()
        token_velho = reg.dt_atualizacao.isoformat()
        reg.justificativa = 'mudou por fora'
        reg.save()   # simula outra pessoa salvando entre o GET e o POST desta
        r = c.post(reverse('portal:relatorio_editar', args=[reg.pk]), {
            'periodo_avaliatorio': '2026-09', 'situacao_execucao': 'concluida',
            'situacao_prazo': 'dentro', 'justificativa': 'eu tentei salvar',
            'dt_atualizacao_esperada': token_velho}, follow=True)
        self.assertContains(r, 'Outra pessoa salvou este relatório')
        reg.refresh_from_db()
        self.assertEqual(reg.justificativa, 'mudou por fora')

    def _abrir_com_carimbo_antigo(self, id_externo):
        """Registro com `dt_atualizacao` de uma hora atrás, aberto pela NACAB: devolve
        (cliente, registro, token que a página entregou). O recuo garante que o próximo
        salvamento mude o carimbo, mesmo com o relógio grosso do Windows."""
        reg = registro_entrega.objects.create(
            id_externo=id_externo, origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09')
        registro_entrega.objects.filter(pk=reg.pk).update(
            dt_atualizacao=timezone.now() - timedelta(hours=1))
        c = self.entrar(self.user_nacab)
        r = c.get(reverse('portal:relatorio_editar', args=[reg.pk]))
        return c, reg, r.context['dt_atualizacao_token']

    def test_autosave_nao_dispara_aviso_de_sobrescrita_contra_a_propria_pessoa(self):
        """Achado de 28/10/2026: o salvamento automático dos textos muda `dt_atualizacao`, e a
        página continuava com o token de quando abriu — quem digitava um texto e depois clicava
        "Salvar rascunho" recebia "Outra pessoa salvou" e PERDIA o salvamento. A resposta do
        autosave agora devolve o token novo, e o navegador troca o do formulário."""
        c, reg, token = self._abrir_com_carimbo_antigo('y-auto-tok')
        r = c.post(reverse('portal:relatorio_editar', args=[reg.pk]),
                   {'acao': 'autosave', 'justificativa': 'digitado'})
        token_novo = r.json()['token']
        self.assertNotEqual(token_novo, token)
        r = c.post(reverse('portal:relatorio_editar', args=[reg.pk]), {
            'periodo_avaliatorio': '2026-09', 'situacao_execucao': 'concluida',
            'situacao_prazo': 'dentro', 'justificativa': 'digitado',
            'dt_atualizacao_esperada': token_novo}, follow=True)
        self.assertNotContains(r, 'Outra pessoa salvou este relatório')
        reg.refresh_from_db()
        self.assertEqual(reg.situacao_execucao, 'concluida')

    def test_autosave_entra_na_trilha_de_auditoria(self):
        """Achado de 28/10/2026: os textos são gravados pelo autosave 2 s depois de a pessoa parar
        de digitar, ANTES do "Salvar rascunho" — que então não via diferença nenhuma e não
        registrava nada. Resultado: justificativa, metodologia etc. nunca apareciam em "Edições de
        campo". Várias rodadas seguidas da mesma pessoa viram UMA linha, não uma por pausa."""
        from camf.models import registro_entrega_edicao
        c, reg, _ = self._abrir_com_carimbo_antigo('y-auto-aud')
        url = reverse('portal:relatorio_editar', args=[reg.pk])
        for texto in ('dig', 'digitan', 'digitando tudo'):
            c.post(url, {'acao': 'autosave', 'justificativa': texto})
        edicoes = registro_entrega_edicao.objects.filter(registro_entrega=reg, campo='justificativa')
        self.assertEqual(edicoes.count(), 1)
        self.assertIsNone(edicoes[0].valor_anterior)
        self.assertEqual(edicoes[0].valor_novo, 'digitando tudo')
        self.assertEqual(edicoes[0].usuario, self.user_nacab)

    def test_edicao_desfeita_nao_deixa_linha(self):
        """Digitou e apagou de volta na mesma rodada: a linha agrupada some, porque no fim nada
        mudou."""
        from camf.models import registro_entrega_edicao
        c, reg, _ = self._abrir_com_carimbo_antigo('y-auto-volta')
        url = reverse('portal:relatorio_editar', args=[reg.pk])
        c.post(url, {'acao': 'autosave', 'metodologia': 'rascunho'})
        c.post(url, {'acao': 'autosave', 'metodologia': ''})
        self.assertFalse(registro_entrega_edicao.objects.filter(
            registro_entrega=reg, campo='metodologia').exists())

    def test_outra_pessoa_abre_linha_propria_na_trilha(self):
        """O agrupamento é só da mesma pessoa: quando outra pessoa mexe no campo, a trilha mostra
        as duas."""
        from camf.models import registro_entrega_edicao
        outro = self._segundo_usuario_nacab()
        c, reg, _ = self._abrir_com_carimbo_antigo('y-auto-dois')
        url = reverse('portal:relatorio_editar', args=[reg.pk])
        c.post(url, {'acao': 'autosave', 'desafios': 'primeiro'})
        self.entrar(outro).post(url, {'acao': 'autosave', 'desafios': 'segundo'})
        quem = list(registro_entrega_edicao.objects.filter(registro_entrega=reg, campo='desafios')
                    .order_by('id').values_list('usuario__username', 'valor_anterior', 'valor_novo'))
        self.assertEqual(quem, [(self.user_nacab.username, None, 'primeiro'),
                                ('outro.nacab', 'primeiro', 'segundo')])

    def test_anexar_evidencia_registra_o_que_veio_junto(self):
        """O mini-formulário de anexo leva junto o que estava na tela (`_autosave_pendente`) — e
        isso também é edição de campo."""
        from camf.models import registro_entrega_edicao
        c, reg, _ = self._abrir_com_carimbo_antigo('y-mini-aud')
        c.post(reverse('portal:relatorio_editar', args=[reg.pk]), {
            'acao': 'remover_evidencia', 'evidencia': '0', 'situacao_execucao': 'em_andamento',
            'estrategias': 'levada pelo anexo'})
        campos = set(registro_entrega_edicao.objects.filter(registro_entrega=reg)
                     .values_list('campo', flat=True))
        self.assertIn('estrategias', campos)
        self.assertIn('situacao_execucao', campos)

    def test_historico_mostra_rotulo_e_nao_o_nome_da_coluna(self):
        """"Edições de campo" mostrava `situacao_execucao` e `concluida` — o nome da coluna e o
        código gravado. A ATI lê o rótulo da tela e o valor por extenso."""
        c, reg, _ = self._abrir_com_carimbo_antigo('y-rotulo')
        c.post(reverse('portal:relatorio_editar', args=[reg.pk]), {
            'periodo_avaliatorio': '2026-09', 'situacao_execucao': 'concluida',
            'situacao_prazo': 'dentro'})
        r = c.get(reverse('portal:relatorio_editar', args=[reg.pk]))
        e = next(e for e in r.context['historico_edicoes'] if e.campo == 'situacao_execucao')
        self.assertEqual(e.valor_novo_exibido, reg.__class__(situacao_execucao='concluida')
                         .get_situacao_execucao_display())
        self.assertNotEqual(e.campo_exibido, 'situacao_execucao')

    def test_editar_aceita_quantidade_com_virgula(self):
        """Bug relatado em 07/10/2026: campo era `type="number"`, que descarta silenciosamente
        valor com vírgula decimal (comum no Brasil) sem mostrar erro nenhum. Virou campo de
        texto comum, e o servidor normaliza vírgula pra ponto antes de gravar."""
        reg = registro_entrega.objects.create(
            id_externo='y2', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09')
        c = self.entrar(self.user_nacab)
        r = c.post(reverse('portal:relatorio_editar', args=[reg.pk]), {
            'periodo_avaliatorio': '2026-09', 'situacao_execucao': 'concluida',
            'situacao_prazo': 'dentro', 'qtd_metas_aplicadas': '150,5'})
        self.assertRedirects(r, reverse('portal:relatorio_editar', args=[reg.pk]))
        reg.refresh_from_db()
        self.assertEqual(reg.qtd_metas_aplicadas, Decimal('150.50'))
        self.assertEqual(reg.nota_quantidade, 6)  # faixa 135–199 (ver setUpTestData)

    def test_sair_de_concluida_apaga_evidencias_entrega_e_quantidade(self):
        """Pedido do João em 07/10/2026: corrigir um "Concluída" marcado por engano — ao mudar
        pra qualquer outra situação, apaga o que só fazia sentido como Concluída. A confirmação
        em si é no navegador (JS); o servidor só executa quando o POST chega."""
        reg = registro_entrega.objects.create(
            id_externo='y6', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida',
            situacao_prazo='dentro', dt_entrega='2026-09-15', qtd_metas_aplicadas=Decimal('280'))
        registro_entrega_evidencia.objects.create(
            registro_entrega=reg, tipo='criterio', criterio_qualidade_meta=self.criterio,
            arquivo=SimpleUploadedFile('a.pdf', b'x'))
        c = self.entrar(self.user_nacab)
        r = c.post(reverse('portal:relatorio_editar', args=[reg.pk]), {
            'periodo_avaliatorio': '2026-09', 'situacao_execucao': 'em_andamento',
            'metodologia': 'corrigindo'}, follow=True)
        reg.refresh_from_db()
        self.assertEqual(reg.situacao_execucao, 'em_andamento')
        self.assertIsNone(reg.dt_entrega)
        self.assertIsNone(reg.qtd_metas_aplicadas)
        # 25/11/2026: "Em andamento" também guarda anexos — as evidências FICAM (relato do Ian).
        self.assertEqual(registro_entrega_evidencia.objects.filter(registro_entrega=reg).count(), 1)
        from django.contrib.messages import get_messages
        avisos = ' | '.join(str(m) for m in get_messages(r.wsgi_request))
        self.assertIn('mantidas', avisos)

    def test_sair_de_concluida_para_nao_iniciada_apaga_evidencias(self):
        reg = registro_entrega.objects.create(
            id_externo='y6b', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida',
            situacao_prazo='dentro', dt_entrega='2026-09-15', qtd_metas_aplicadas=Decimal('280'))
        registro_entrega_evidencia.objects.create(
            registro_entrega=reg, tipo='criterio', criterio_qualidade_meta=self.criterio,
            arquivo=SimpleUploadedFile('a.pdf', b'x'))
        c = self.entrar(self.user_nacab)
        c.post(reverse('portal:relatorio_editar', args=[reg.pk]), {
            'periodo_avaliatorio': '2026-09', 'situacao_execucao': 'nao_iniciada',
            'situacao_prazo': 'atraso', 'justificativa': 'x', 'acomp_camf_descricao': 'x'})
        reg.refresh_from_db()
        self.assertEqual(reg.situacao_execucao, 'nao_iniciada')
        self.assertEqual(registro_entrega_evidencia.objects.filter(registro_entrega=reg).count(), 0)

    def test_manter_concluida_nao_apaga_nada(self):
        """Salvar de novo com a MESMA situação (Concluída -> Concluída) não deve disparar a
        limpeza — só a transição concluída -> outra coisa apaga."""
        reg = registro_entrega.objects.create(
            id_externo='y7', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida',
            situacao_prazo='dentro', dt_entrega='2026-09-15', qtd_metas_aplicadas=Decimal('280'))
        c = self.entrar(self.user_nacab)
        c.post(reverse('portal:relatorio_editar', args=[reg.pk]), {
            'periodo_avaliatorio': '2026-09', 'situacao_execucao': 'concluida',
            'situacao_prazo': 'dentro', 'dt_entrega': '2026-09-15', 'qtd_metas_aplicadas': '280'})
        reg.refresh_from_db()
        self.assertEqual(reg.dt_entrega.isoformat(), '2026-09-15')
        self.assertEqual(reg.qtd_metas_aplicadas, Decimal('280.00'))

    def test_salvar_rascunho_avisa_campos_faltando(self):
        """Pedido do João em 07/10/2026: não trava o salvar (rascunho pode ficar incompleto), mas
        avisa — como mensagem, não como bloco fixo no Resumo."""
        from django.contrib.messages import get_messages
        reg = registro_entrega.objects.create(
            id_externo='y4', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09')
        c = self.entrar(self.user_nacab)
        r = c.post(reverse('portal:relatorio_editar', args=[reg.pk]), {
            'periodo_avaliatorio': '2026-09', 'situacao_execucao': 'concluida',
            'situacao_prazo': 'dentro'}, follow=True)
        avisos = ' | '.join(str(m) for m in get_messages(r.wsgi_request))
        self.assertIn('Data de entrega', avisos)
        self.assertIn('Critério de qualidade', avisos)
        self.assertIn('Produto principal', avisos)

    def test_salvar_rascunho_sem_aviso_quando_completo(self):
        reg = registro_entrega.objects.create(
            id_externo='y5', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09')
        registro_entrega_evidencia.objects.create(
            registro_entrega=reg, tipo='produto_principal', arquivo=SimpleUploadedFile('p.pdf', b'x'))
        registro_entrega_evidencia.objects.create(
            registro_entrega=reg, tipo='criterio', criterio_qualidade_meta=self.criterio,
            arquivo=SimpleUploadedFile('c.pdf', b'x'))
        c = self.entrar(self.user_nacab)
        r = c.post(reverse('portal:relatorio_editar', args=[reg.pk]), {
            'periodo_avaliatorio': '2026-09', 'situacao_execucao': 'concluida',
            'situacao_prazo': 'dentro', 'dt_entrega': '2026-09-15', 'qtd_metas_aplicadas': '280',
            'metodologia': 'x', 'desafios': 'x', 'estrategias': 'x'}, follow=True)
        from django.contrib.messages import get_messages
        tags = [m.tags for m in get_messages(r.wsgi_request)]
        self.assertNotIn('warning', tags)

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
        # Volta com âncora pro critério (07/10/2026): quem anexa o 4º/5º critério não perde a
        # posição de rolagem ao recarregar.
        self.assertRedirects(
            r, f"{reverse('portal:relatorio_editar', args=[reg.pk])}#criterio-{self.criterio.id}")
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
        self.assertContains(r, 'malicioso.exe: o formato .exe não é aceito.')
        self.assertContains(r, 'Nenhum arquivo foi anexado')

    @override_settings(MEDIA_ROOT=tempfile.mkdtemp())
    def test_evidencia_varios_arquivos_de_uma_vez(self):
        """08/10/2026 — seleção múltipla: dois arquivos soltos na mesma submissão viram duas
        evidências, com o mesmo tipo/critério."""
        reg = registro_entrega.objects.create(
            id_externo='zmulti', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09')
        r = self.entrar(self.user_nacab).post(reverse('portal:relatorio_editar', args=[reg.pk]), {
            'acao': 'evidencia', 'tipo': 'produto_principal',
            'arquivo': [SimpleUploadedFile('a.pdf', b'1', 'application/pdf'),
                        SimpleUploadedFile('b.jpg', b'2', 'image/jpeg')]})
        self.assertEqual(registro_entrega_evidencia.objects.filter(registro_entrega=reg).count(), 2)

    def _zip(self, arquivos):
        """`arquivos`: {nome_interno: conteudo_bytes}. Devolve um SimpleUploadedFile .zip pronto."""
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w') as zf:
            for nome, conteudo in arquivos.items():
                zf.writestr(nome, conteudo)
        return SimpleUploadedFile('lote.zip', buffer.getvalue(), 'application/zip')

    @override_settings(MEDIA_ROOT=tempfile.mkdtemp())
    def test_evidencia_zip_expande_em_varias_evidencias(self):
        """08/10/2026 — um .zip solto num slot vira uma evidência por arquivo de dentro, herdando
        o tipo/critério do slot (decisão do Paulo)."""
        reg = registro_entrega.objects.create(
            id_externo='zzip1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09')
        zip_up = self._zip({'a.pdf': b'conteudo a', 'sub/b.jpg': b'conteudo b'})
        r = self.entrar(self.user_nacab).post(reverse('portal:relatorio_editar', args=[reg.pk]), {
            'acao': 'evidencia', 'tipo': 'criterio', 'criterio': self.criterio.id, 'arquivo': zip_up})
        evidencias = registro_entrega_evidencia.objects.filter(registro_entrega=reg)
        self.assertEqual(evidencias.count(), 2)
        self.assertTrue(all(e.criterio_qualidade_meta_id == self.criterio.id for e in evidencias))
        # o nome em disco é um hash (registro_entrega_evidencia_path) — confere pela extensão, que
        # é o que sobrevive do nome original de cada arquivo dentro do zip.
        self.assertEqual(sorted(e.arquivo.name.rsplit('.', 1)[-1] for e in evidencias), ['jpg', 'pdf'])

    @override_settings(MEDIA_ROOT=tempfile.mkdtemp())
    def test_evidencia_zip_extensao_invalida_dentro_rejeita_tudo(self):
        """Tudo ou nada: um .exe escondido dentro do zip barra o lote inteiro — nenhum arquivo do
        zip é gravado, nem o válido."""
        reg = registro_entrega.objects.create(
            id_externo='zzip2', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09')
        zip_up = self._zip({'ok.pdf': b'ok', 'malicioso.exe': b'x'})
        r = self.entrar(self.user_nacab).post(reverse('portal:relatorio_editar', args=[reg.pk]), {
            'acao': 'evidencia', 'tipo': 'produto_principal', 'arquivo': zip_up})
        self.assertEqual(r.status_code, 200)
        # 16/11/2026: diz de qual .zip veio o arquivo recusado e que nem os certos entraram.
        self.assertContains(r, 'malicioso.exe (dentro de lote.zip): o formato .exe não é aceito.')
        self.assertContains(r, 'nada foi salvo, nem os')
        self.assertEqual(registro_entrega_evidencia.objects.filter(registro_entrega=reg).count(), 0)

    @override_settings(MEDIA_ROOT=tempfile.mkdtemp())
    def test_evidencia_zip_slip_rejeitado(self):
        """Caminho tentando escapar do zip (`../`) é rejeitado — não dá pra confiar no nome interno
        do arquivo pra decidir onde ele seria gravado."""
        reg = registro_entrega.objects.create(
            id_externo='zzip3', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09')
        zip_up = self._zip({'../../etc/passwd': b'x'})
        r = self.entrar(self.user_nacab).post(reverse('portal:relatorio_editar', args=[reg.pk]), {
            'acao': 'evidencia', 'tipo': 'produto_principal', 'arquivo': zip_up})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'suspeito')
        self.assertEqual(registro_entrega_evidencia.objects.filter(registro_entrega=reg).count(), 0)

    @override_settings(MEDIA_ROOT=tempfile.mkdtemp())
    def test_evidencia_zip_vazio_rejeitado(self):
        reg = registro_entrega.objects.create(
            id_externo='zzip4', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09')
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w'):
            pass
        zip_up = SimpleUploadedFile('vazio.zip', buffer.getvalue(), 'application/zip')
        r = self.entrar(self.user_nacab).post(reverse('portal:relatorio_editar', args=[reg.pk]), {
            'acao': 'evidencia', 'tipo': 'produto_principal', 'arquivo': zip_up})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'vazio.zip: o .zip está vazio — não há nenhum arquivo dentro dele.')

    # --- 16/11/2026: .pptx, mensagens claras e zip do Windows -----------------------------------
    # Origem: a NACAB tentou anexar dois .zip de mobilização. Um tinha 3 áudios (.mp3/.ogg/.mpeg)
    # e foi recusado com "3 problema(s)" no topo da ficha, longe do botão e sem dizer que os outros
    # 19 arquivos também não tinham entrado. O outro veio vazio (só o cabeçalho do zip, 22 bytes).

    def _registro(self, sufixo):
        return registro_entrega.objects.create(
            id_externo=f'z16nov{sufixo}', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09')

    def _anexar(self, reg, arquivo, tipo='produto_principal', **extra):
        return self.entrar(self.user_nacab).post(reverse('portal:relatorio_editar', args=[reg.pk]), {
            'acao': 'evidencia', 'tipo': tipo, 'arquivo': arquivo, **extra})

    @override_settings(MEDIA_ROOT=tempfile.mkdtemp())
    def test_pptx_aceito(self):
        reg = self._registro('pptx')
        self._anexar(reg, SimpleUploadedFile('apresentacao.pptx', b'pk', 'application/octet-stream'))
        self.assertEqual(registro_entrega_evidencia.objects.filter(registro_entrega=reg).count(), 1)

    @override_settings(MEDIA_ROOT=tempfile.mkdtemp())
    def test_ppt_antigo_recusado_com_dica(self):
        r = self._anexar(self._registro('ppt'), SimpleUploadedFile('velho.ppt', b'x'))
        self.assertContains(r, 'velho.ppt: o formato .ppt não é aceito. Abra no PowerPoint e use')

    @override_settings(MEDIA_ROOT=tempfile.mkdtemp())
    def test_erro_aparece_no_quadro_do_criterio_onde_anexou(self):
        """O erro vai para dentro do quadro do critério (e o form posta para a âncora dele, para o
        navegador voltar rolado até lá) — não para a caixa do topo da ficha."""
        reg = self._registro('slot')
        r = self._anexar(reg, SimpleUploadedFile('audio.mp3', b'x'), tipo='criterio',
                         criterio=self.criterio.id)
        html = r.content.decode()
        quadro = html.index(f'id="criterio-{self.criterio.id}"')
        erro = html.index('Nenhum arquivo foi anexado')
        self.assertGreater(erro, quadro)
        self.assertIn(f'action="#criterio-{self.criterio.id}"', html)
        self.assertNotIn('<div class="erro-box"><h4>', html)  # a caixa do topo não aparece

    @override_settings(MEDIA_ROOT=tempfile.mkdtemp())
    def test_zip_feito_no_windows_mantem_acentos_no_nome(self):
        """"Enviar para → Pasta compactada" do Windows grava o nome em cp850 sem a marca UTF-8; o
        Python lê como cp437 e `Mobilização` virava `Mobilizaç╞o`."""
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w') as zf:
            zf.writestr('MobilizaXYo/Convite_SXYo.pdf', b'conteudo')
        # troca o marcador pelos bytes cp850 de "çã" (nome) e "ã" + 1 byte (mesmo comprimento)
        bruto = buffer.getvalue().replace(b'MobilizaXYo', 'Mobilização'.encode('cp850')) \
                                 .replace(b'Convite_SXYo', 'Convite_Sãoo'.encode('cp850'))
        zip_up = SimpleUploadedFile('lote.zip', bruto, 'application/zip')
        self._anexar(self._registro('cp850'), zip_up)
        ev = registro_entrega_evidencia.objects.get(registro_entrega__id_externo='z16novcp850')
        self.assertEqual(ev.nome_original, 'Convite_Sãoo.pdf')

    @override_settings(MEDIA_ROOT=tempfile.mkdtemp())
    def test_zip_ignora_lixo_do_sistema(self):
        """`Thumbs.db` barrava o lote inteiro ("formato .db") sem a ATI enxergar o arquivo; o
        `__MACOSX/._foto.jpg` do Mac entrava como evidência de lixo."""
        zip_up = self._zip({'foto.jpg': b'1', 'Thumbs.db': b'x', 'desktop.ini': b'x',
                            '__MACOSX/._foto.jpg': b'x', '.DS_Store': b'x', '~$rascunho.docx': b'x'})
        reg = self._registro('lixo')
        self._anexar(reg, zip_up)
        self.assertEqual(
            list(registro_entrega_evidencia.objects.filter(registro_entrega=reg)
                 .values_list('nome_original', flat=True)), ['foto.jpg'])

    @override_settings(MEDIA_ROOT=tempfile.mkdtemp())
    def test_zip_corrompido_explica(self):
        r = self._anexar(self._registro('ruim'), SimpleUploadedFile('ruim.zip', b'nao sou zip'))
        self.assertContains(r, 'ruim.zip: não foi possível abrir este arquivo como .zip')


class ProdutoPrincipalAtendeCriterio(MonitoramentoBase):
    """Achado do João, 16/10/2026: algumas ATIs resolvem mais de um critério dentro do MESMO
    arquivo do produto principal (ex. o produto já traz uma seção de "Dados de Participação" com
    listas de presença/fotos) — a ATI declara isso em vez de reanexar o mesmo arquivo no slot do
    critério. Clona a REFERÊNCIA do arquivo (mesmo caminho em disco), conta pra nota de qualidade
    sem schema novo."""

    @override_settings(MEDIA_ROOT=tempfile.mkdtemp())
    def test_declarar_clona_referencia_e_conta_pra_nota(self):
        reg = registro_entrega.objects.create(
            id_externo='clone1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida')
        c = self.entrar(self.user_nacab)
        c.post(reverse('portal:relatorio_editar', args=[reg.pk]), {
            'acao': 'evidencia', 'tipo': 'produto_principal',
            'arquivo': SimpleUploadedFile('produto.pdf', b'conteudo-unico', 'application/pdf')})
        self.assertEqual(regras.nota_qualidade(reg), Decimal('0'))  # ainda não atendido — só o produto, sem o critério

        r = c.post(reverse('portal:relatorio_editar', args=[reg.pk]), {
            'acao': 'declarar_atendido_por_produto', 'criterio': self.criterio.id})
        self.assertRedirects(
            r, f"{reverse('portal:relatorio_editar', args=[reg.pk])}#criterio-{self.criterio.id}")

        ev_produto = registro_entrega_evidencia.objects.get(tipo='produto_principal')
        ev_criterio = registro_entrega_evidencia.objects.get(tipo='criterio')
        self.assertEqual(ev_criterio.criterio_qualidade_meta_id, self.criterio.id)
        self.assertEqual(ev_criterio.arquivo.name, ev_produto.arquivo.name)  # mesmo arquivo, sem duplicar upload
        self.assertIn('produto principal', ev_criterio.descricao)
        self.assertEqual(regras.nota_qualidade(reg), Decimal('10'))  # agora conta como atendido

        # A CAMF vê a declaração explicitamente na revisão (não é um upload "misterioso").
        from django.utils import timezone
        reg.enviado_em = timezone.now()
        reg.save()
        r2 = self.entrar(self.user_camf).get(reverse('portal:revisao_detalhe', args=[reg.pk]))
        self.assertContains(r2, 'declarado pela ATI')

    @override_settings(MEDIA_ROOT=tempfile.mkdtemp())
    def test_sem_produto_principal_ainda_recusa(self):
        reg = registro_entrega.objects.create(
            id_externo='clone2', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida')
        r = self.entrar(self.user_nacab).post(reverse('portal:relatorio_editar', args=[reg.pk]), {
            'acao': 'declarar_atendido_por_produto', 'criterio': self.criterio.id})
        self.assertFalse(registro_entrega_evidencia.objects.filter(tipo='criterio').exists())
        self.assertRedirects(
            r, f"{reverse('portal:relatorio_editar', args=[reg.pk])}#criterio-{self.criterio.id}")

    @override_settings(MEDIA_ROOT=tempfile.mkdtemp())
    def test_botao_so_aparece_quando_tem_produto_e_falta_o_criterio(self):
        reg = registro_entrega.objects.create(
            id_externo='clone3', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida')
        c = self.entrar(self.user_nacab)
        r1 = c.get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertNotContains(r1, 'declarar_atendido_por_produto')  # sem produto principal ainda

        c.post(reverse('portal:relatorio_editar', args=[reg.pk]), {
            'acao': 'evidencia', 'tipo': 'produto_principal',
            'arquivo': SimpleUploadedFile('produto.pdf', b'x', 'application/pdf')})
        r2 = c.get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertContains(r2, 'declarar_atendido_por_produto')  # agora pode declarar

        c.post(reverse('portal:relatorio_editar', args=[reg.pk]), {
            'acao': 'declarar_atendido_por_produto', 'criterio': self.criterio.id})
        r3 = c.get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertNotContains(r3, 'declarar_atendido_por_produto')  # já atendido, some o botão


class EnvioRelatorio(MonitoramentoBase):
    """"Enviar" (08/10/2026, ajustado 13/10): o Paulo implementou a trava `enviado_em` + trilha de
    auditoria dentro do formulário individual; o João pediu pra mover a ação pro panorama (decisão
    já tomada antes — "o Enviar não mora no formulário, mora na lista"), então a view mudou de
    `relatorio_editar_view` (acao=enviar) para `relatorio_enviar_view` (rota própria), mas a lógica
    de trava + `registro_entrega_historico` é a mesma que o Paulo escreveu. Ver também
    `portal/tests/test_revisao.py`, que cobre o lado da CAMF, e `AcaoEnviar`/`IndicadorPanorama`
    abaixo, que cobrem o resto do panorama (estado da linha, botão)."""

    def test_enviar_trava_edicao(self):
        reg = registro_entrega.objects.create(
            id_externo='env1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09',
            situacao_execucao='nao_iniciada', situacao_prazo='dentro')  # nada obrigatório nesta combinação
        c = self.entrar(self.user_nacab)
        r = c.post(reverse('portal:relatorio_enviar', args=[reg.pk]), follow=True)
        self.assertEqual(r.status_code, 200)
        reg.refresh_from_db()
        self.assertIsNotNone(reg.enviado_em)
        # Quem enviou fica no histórico; `preenchido_por` é de quem escreveu (02/11/2026, gestor).
        self.assertTrue(registro_entrega_historico.objects.filter(
            registro_entrega=reg, tipo_evento='enviado', usuario=self.user_nacab).exists())
        # depois de travado, nem "salvar rascunho" nem "anexar evidência" fazem efeito
        c.post(reverse('portal:relatorio_editar', args=[reg.pk]), {'situacao_execucao': 'em_andamento'})
        reg.refresh_from_db()
        self.assertEqual(reg.situacao_execucao, 'nao_iniciada')
        hist = registro_entrega_historico.objects.get(registro_entrega=reg, tipo_evento='enviado')
        self.assertEqual(hist.usuario, self.user_nacab)

    def test_enviar_incompleto_e_permitido_com_aviso(self):
        """Fase 1c, item I (15/10/2026): enviar incompleto deixou de ser bloqueado — vira aviso,
        igual ao "Salvar rascunho" (achado do João: travar só forçava completar artificialmente
        ou represava o relatório)."""
        reg = registro_entrega.objects.create(
            id_externo='env2', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09',
            situacao_execucao='nao_iniciada', situacao_prazo='atraso')  # exige justificativa
        r = self.entrar(self.user_nacab).post(
            reverse('portal:relatorio_enviar', args=[reg.pk]), follow=True)
        self.assertContains(r, 'Enviado como incompleto')
        self.assertContains(r, 'Justificativa')
        reg.refresh_from_db()
        self.assertIsNotNone(reg.enviado_em)
        self.assertTrue(registro_entrega_historico.objects.filter(
            registro_entrega=reg, tipo_evento='enviado').exists())

    def test_enviar_de_outra_ati_recebe_404(self):
        reg = registro_entrega.objects.create(
            id_externo='env3', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09')
        r = self.entrar(self.user_guaicuy).post(reverse('portal:relatorio_enviar', args=[reg.pk]))
        self.assertEqual(r.status_code, 404)
        reg.refresh_from_db()
        self.assertIsNone(reg.enviado_em)

    def test_botao_enviar_nao_aparece_mais_no_formulario(self):
        """Confirma a mudança de lugar: o formulário não oferece mais a ação (o Paulo tinha
        colocado lá); quem envia agora é a linha do panorama."""
        reg = registro_entrega.objects.create(
            id_externo='env4', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09',
            situacao_execucao='nao_iniciada', situacao_prazo='dentro')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertNotContains(r, 'Enviar relatório')
        self.assertContains(r, 'é feito no panorama')

    def test_criar_relatorio_grava_historico(self):
        r = self.entrar(self.user_nacab).post(reverse('portal:relatorio_novo'), {
            'regiao': self.r3.id, 'meta_padrao_monitoramento': self.meta_pad.id,
            'periodo_avaliatorio': '2026-09', 'situacao_execucao': 'nao_iniciada',
            'situacao_prazo': 'dentro'})
        reg = registro_entrega.objects.get(meta_padrao_monitoramento=self.meta_pad,
                                           periodo_avaliatorio='2026-09')
        hist = registro_entrega_historico.objects.get(registro_entrega=reg, tipo_evento='criado')
        self.assertEqual(hist.usuario, self.user_nacab)


class NotaSoQuandoConcluida(MonitoramentoBase):
    """Fase 1c, item H (15/10/2026): nota só é calculada/gravada quando a situação é "Concluída" —
    "Não iniciada"/"Em andamento" não abrem os campos de prazo/qualidade/quantidade
    (campos_visiveis), então não há nada real a avaliar; antes disso as notas eram forçadas a 0
    silenciosamente e a mensagem sempre dizia "Nota recalculada.", mesmo sem nada pra recalcular."""

    def test_em_andamento_grava_notas_none_sem_mencionar_nota(self):
        reg = registro_entrega.objects.create(
            id_externo='notah1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09')
        r = self.entrar(self.user_nacab).post(reverse('portal:relatorio_editar', args=[reg.pk]), {
            'situacao_execucao': 'em_andamento', 'situacao_prazo': 'dentro'}, follow=True)
        self.assertContains(r, 'Relatório salvo.')
        self.assertNotContains(r, 'Nota recalculada')
        reg.refresh_from_db()
        self.assertIsNone(reg.nota_item)
        self.assertIsNone(reg.nota_prazo)
        self.assertIsNone(reg.nota_qualidade)
        self.assertIsNone(reg.nota_quantidade)

    def test_concluida_continua_gravando_nota_e_mensagem_normal(self):
        reg = registro_entrega.objects.create(
            id_externo='notah2', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09')
        r = self.entrar(self.user_nacab).post(reverse('portal:relatorio_editar', args=[reg.pk]), {
            'situacao_execucao': 'concluida', 'situacao_prazo': 'dentro',
            'dt_entrega': '2026-09-15', 'qtd_metas_aplicadas': '150'}, follow=True)
        self.assertContains(r, 'Relatório salvo. Nota recalculada.')
        reg.refresh_from_db()
        self.assertIsNotNone(reg.nota_item)
        self.assertEqual(reg.nota_quantidade, Decimal('6'))

    def test_sai_de_concluida_zera_notas_tambem(self):
        reg = registro_entrega.objects.create(
            id_externo='notah3', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida',
            situacao_prazo='dentro', dt_entrega='2026-09-15', qtd_metas_aplicadas=150,
            nota_item=Decimal('5'), nota_quantidade=Decimal('4'))
        self.entrar(self.user_nacab).post(reverse('portal:relatorio_editar', args=[reg.pk]), {
            'situacao_execucao': 'em_andamento', 'situacao_prazo': 'dentro'})
        reg.refresh_from_db()
        self.assertIsNone(reg.nota_item)
        self.assertIsNone(reg.nota_quantidade)


class DestaqueCamposFaltando(MonitoramentoBase):
    """Fase 1c, item G (15/10/2026): `_campos_faltando` devolve chaves estruturadas (não só texto),
    e a tela de edição recebe `campos_faltando_chaves` pra destacar visualmente cada campo."""

    def test_chaves_estruturadas_com_rotulo(self):
        reg = registro_entrega.objects.create(
            id_externo='faltg1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09',
            situacao_execucao='em_andamento', situacao_prazo='dentro')
        faltando = _campos_faltando(reg)
        chaves = {f['chave'] for f in faltando}
        self.assertIn('metodologia', chaves)
        rotulos = {f['rotulo'] for f in faltando}
        self.assertIn('Metodologia', rotulos)

    def test_contexto_traz_chaves_pendentes_na_edicao(self):
        reg = registro_entrega.objects.create(
            id_externo='faltg2', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09',
            situacao_execucao='concluida', situacao_prazo='dentro')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertContains(r, 'produto-principal')
        self.assertContains(r, 'campos-faltando-chaves')


class MetasSemData(MonitoramentoBase):
    """Fase 1b (08/10/2026) — metas 100% sem data fixa (catalogo_datas.metas_sem_data): a ATI
    registra em qualquer mês por padrão ('livre'); periodicidade especial
    ('ultimo_mes_trimestre') só libera no mês que fecha o trimestre; entregas rotuladas (vários
    processos decisórios não intercambiáveis, como a meta 7 real) exigem escolha explícita."""

    def test_livre_qualquer_mes(self):
        meta = meta_padrao_monitoramento.objects.create(
            grupo_plano_trabalho='padrao', codigo='11', descricao='Sob demanda',
            produto_principal='x', peso=1)
        meta_prazo.objects.create(meta_padrao_monitoramento=meta, n_entrega=1, data_prevista=None)
        r = self.entrar(self.user_nacab).post(reverse('portal:relatorio_novo'), {
            'regiao': self.r3.id, 'meta_padrao_monitoramento': meta.id,
            'periodo_avaliatorio': '2026-11', 'situacao_execucao': 'nao_iniciada',
            'situacao_prazo': 'dentro'})
        reg = registro_entrega.objects.get(meta_padrao_monitoramento=meta)
        self.assertRedirects(r, reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertEqual(reg.periodo_avaliatorio, '2026-11')
        self.assertIsNone(reg.n_entrega)
        self.assertIsNone(reg.dt_prevista)

    def test_entregas_rotuladas_exige_selecao_do_processo(self):
        meta = meta_padrao_monitoramento.objects.create(
            grupo_plano_trabalho='padrao', codigo='7b', descricao='Processos decisórios',
            produto_principal='x', peso=1)
        meta_prazo.objects.create(
            meta_padrao_monitoramento=meta, n_entrega=1, rotulo='(1) Priorização de danos')
        meta_prazo.objects.create(
            meta_padrao_monitoramento=meta, n_entrega=2, rotulo='(2) 1ª Onda/Crédito e Microcrédito')
        c = self.entrar(self.user_nacab)
        dados_base = {
            'regiao': self.r3.id, 'meta_padrao_monitoramento': meta.id,
            'periodo_avaliatorio': '2026-11', 'situacao_execucao': 'nao_iniciada',
            'situacao_prazo': 'dentro'}

        r = c.post(reverse('portal:relatorio_novo'), dados_base)
        self.assertContains(r, 'processo decisório')
        self.assertEqual(registro_entrega.objects.filter(meta_padrao_monitoramento=meta).count(), 0)

        r2 = c.post(reverse('portal:relatorio_novo'), dict(dados_base, entrega_rotulo='2'))
        reg = registro_entrega.objects.get(meta_padrao_monitoramento=meta)
        self.assertRedirects(r2, reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertEqual(reg.n_entrega, 2)
        self.assertIsNone(reg.dt_prevista)

    def test_periodicidade_ultimo_mes_trimestre(self):
        meta = meta_padrao_monitoramento.objects.create(
            grupo_plano_trabalho='padrao', codigo='16b', descricao='Editais',
            produto_principal='x', peso=1, periodicidade_sem_data='ultimo_mes_trimestre')
        meta_prazo.objects.create(meta_padrao_monitoramento=meta, n_entrega=1, data_prevista=None)
        c = self.entrar(self.user_nacab)
        dados_base = {
            'regiao': self.r3.id, 'meta_padrao_monitoramento': meta.id,
            'situacao_execucao': 'nao_iniciada', 'situacao_prazo': 'dentro'}

        # Agosto está no 3º trimestre (jul-set, grupo padrao), mas não é o último mês dele.
        r = c.post(reverse('portal:relatorio_novo'), dict(dados_base, periodo_avaliatorio='2026-08'))
        self.assertContains(r, 'último mês do trimestre')
        self.assertEqual(registro_entrega.objects.filter(meta_padrao_monitoramento=meta).count(), 0)

        # Setembro fecha o 3º trimestre -> liberada.
        r2 = c.post(reverse('portal:relatorio_novo'), dict(dados_base, periodo_avaliatorio='2026-09'))
        reg = registro_entrega.objects.get(meta_padrao_monitoramento=meta)
        self.assertRedirects(r2, reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertEqual(registro_entrega_evidencia.objects.count(), 0)


class FiltroPlanoDeTrabalhoPanorama(MonitoramentoBase):
    """Achado do João, 23/10/2026, comparando com o mockup "Panorama (ATI)": faltava o filtro de
    Plano de Trabalho (Anexo I.1 × Participação Informada) — antes o panorama sempre mostrava as
    duas tabelas juntas, sem opção de olhar só uma."""

    def _com_entrega_datada(self):
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-09-15')

    def test_sem_filtro_mostra_os_dois_planos(self):
        self._com_entrega_datada()
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertContains(r, 'Anexo I.1')

    def test_filtro_participacao_informada_esconde_anexo_i1(self):
        """Não há meta de Participação Informada cadastrada neste cenário — filtrar por ela deve
        esvaziar o bloco de Anexo I.1 (a tabela some, só o placeholder "Nenhuma meta" aparece)."""
        self._com_entrega_datada()
        r = self.entrar(self.user_nacab).get(
            reverse('portal:relatorio'), {'mes': '2026-09', 'plano': 'pi'})
        self.assertEqual(r.context['blocos'], [])
        self.assertEqual(r.context['plano_sel'], 'pi')
        self.assertContains(r, 'Nenhuma meta para este mês')

    def test_valor_invalido_de_plano_e_ignorado(self):
        self._com_entrega_datada()
        r = self.entrar(self.user_nacab).get(
            reverse('portal:relatorio'), {'mes': '2026-09', 'plano': 'lixo'})
        self.assertEqual(len(r.context['blocos']), 1)
        self.assertEqual(r.context['blocos'][0]['nome'], 'Anexo I.1')
        self.assertEqual(r.context['plano_sel'], '')


class IndicadorPanorama(MonitoramentoBase):
    """Coluna "Envio" do panorama (13/10/2026) — deixa de ser ✓/— binário e passa a refletir
    completude do rascunho + veredito da CAMF (`registro_entrega.status`, módulo de revisão do
    Paulo), não só se existe `registro_entrega`."""

    def _com_entrega_datada(self):
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-09-15')

    def test_sem_registro_mostra_traco(self):
        self._com_entrega_datada()
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertContains(r, 'pill-muted')

    def test_pilula_em_preenchimento_no_panorama(self):
        """Item 3b (27/10/2026): pílula "Em preenchimento por Fulano" ao lado do status do envio,
        quando outra pessoa tem a ficha aberta agora."""
        from django.contrib.auth.models import Group, User
        from ati_camf.models import usuario_instituicao
        self._com_entrega_datada()
        outro = User.objects.create_user('outro.nacab2', password='apenas-para-teste-nao-e-credencial')
        outro.groups.add(Group.objects.get(name='ATI'))
        usuario_instituicao.objects.create(usuario=outro, instituicao=self.nacab)
        reg = registro_entrega.objects.create(
            id_externo='y-pan', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09')
        self.entrar(outro).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertContains(r, 'Em preenchimento por outro.nacab2')

    def test_prazo_limite_trimestre_destacado(self):
        """Fase 6, item B (16-17/10/2026) — setembro/2026 (grupo padrao) cai no 3º Trimestre de
        2026 (jul-set), cujo prazo-limite da ATI (Cláusula 3.4, com feriado) é 22/10/2026."""
        self._com_entrega_datada()
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertContains(r, '22/10/2026')
        self.assertContains(r, 'prazo-tri')  # linha do tempo do prazo (04/11/2026)

    def test_ver_nota_do_trimestre_mostra_meta_concluida(self):
        """Fase 6, item H (19/10/2026) — a própria ATI vê a síntese do trimestre corrente, mesmo
        motor que a CAMF usa no Consolidado."""
        self._com_entrega_datada()
        registro_entrega.objects.create(
            id_externo='tri1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida',
            dt_entrega='2026-09-10', nota_item=Decimal('9.00'), nota_item_sem_pesquisa=Decimal('9.00'))
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertContains(r, 'Ver nota do trimestre')
        blocos = {b['rotulo']: b for b in r.context['blocos_trimestre_view']}
        self.assertEqual(len(blocos['Anexo I.1']['linhas']), 1)
        self.assertEqual(blocos['Anexo I.1']['resultado_sem_pesquisa'], Decimal('9.00'))

    def test_ver_nota_do_trimestre_pendente_colorido_so_apos_envio(self):
        """Pedido do João, 22/10/2026: a pílula "Pendente" fica cinza enquanto a ficha não foi
        enviada; colorida (mesma cor de "Enviado" no panorama) assim que enviada, mesmo sem a CAMF
        ter devolvido ainda — isso não adianta o veredito real, só diferencia "nada aconteceu" de
        "está na fila da CAMF"."""
        self._com_entrega_datada()
        nao_enviada = registro_entrega.objects.create(
            id_externo='tri7', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida',
            dt_entrega='2026-09-10', nota_item=Decimal('9.00'), nota_item_sem_pesquisa=Decimal('9.00'))
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertContains(r, '<span class="pill pill-muted" title="Ainda não enviado.">Pendente</span>')

        nao_enviada.enviado_em = timezone.now()
        nao_enviada.save()
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertContains(
            r, '<span class="pill pill-accent" title="Enviado — aguardando revisão da CAMF.">Pendente</span>')

    def test_coluna_id_meta_sem_descricao_inline(self):
        """Pedido do João, 22/10/2026: a célula da meta no quadro mostra só o código (ID Meta),
        não mais código + descrição — a descrição fica só no `title` (hover), e o cabeçalho da
        coluna passa a se chamar "ID Meta" (não mais "Meta")."""
        self._com_entrega_datada()
        registro_entrega.objects.create(
            id_externo='tri8', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida',
            dt_entrega='2026-09-10', nota_item=Decimal('9.00'), nota_item_sem_pesquisa=Decimal('9.00'))
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertContains(r, '<th>ID Meta</th>')
        self.assertNotContains(r, f'{self.meta_pad.codigo} — {self.meta_pad.descricao}')
        self.assertContains(r, f'title="{self.meta_pad.descricao}">{self.meta_pad.codigo}</td>')

    def test_tabela_unica_sem_caixa_separada_para_nao_entregues(self):
        """Pedido do João, 22/10/2026: reverte a separação visual — uma meta 'registro' (com nota)
        e uma 'não entregue' do mesmo plano de trabalho ficam na MESMA `<table>`, não em duas."""
        self._com_entrega_datada()
        registro_entrega.objects.create(
            id_externo='tri9', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida',
            dt_entrega='2026-09-10', nota_item=Decimal('9.00'), nota_item_sem_pesquisa=Decimal('9.00'))
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=2, data_prevista='2026-10-15')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-10'})
        quadro = r.content.decode().split('Ver nota do trimestre', 1)[1].split('</details>', 1)[0]
        self.assertEqual(quadro.count('<table class="data">'), 1)
        self.assertIn('Em branco/Sem Registro', quadro)

    def test_entrega_do_mes_corrente_ainda_nao_vencida_fica_clicavel(self):
        """Corrigido 23/10/2026 (achado do João): dentro do MÊS corrente, a ficha já é preenchível
        desde o dia 1 (mesma régua de `cat.meses_disponiveis`) — mesmo que o dia exato do prazo
        (ex. 31/10) ainda não tenha chegado. Antes isso ficava marcado como "Disponível a partir
        de", impedindo o clique à toa."""
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=2, data_prevista='2026-10-31')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-10'})
        quadro = r.content.decode().split('Ver nota do trimestre', 1)[1].split('</details>', 1)[0]
        self.assertIn('linha-clicavel', quadro)
        self.assertIn('Em branco/Sem Registro', quadro)
        self.assertNotIn('Disponível a partir de', quadro)

    def test_entrega_de_mes_futuro_fica_nao_clicavel(self):
        """Um mês que ainda nem começou, com a JANELA da entrega ainda fechada, continua
        indisponível — "Disponível a partir de <mês>" (o mês, não a data do vencimento, desde
        03/11/2026), sem link, com destaque visual de linha desabilitada (pedido do João,
        23/10/2026). Duas entregas no trimestre: a de 15/12 só abre depois do mês da de 31/10.
        Data fixada em outubro: com a data real, o teste quebrou em 01/11/2026."""
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=2, data_prevista='2026-10-31')
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=3, data_prevista='2026-12-15')
        with mock.patch('django.utils.timezone.now', return_value=datetime(2026, 10, 20, 12, 0)):
            r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-10'})
        quadro = r.content.decode().split('Ver nota do trimestre', 1)[1].split('</details>', 1)[0]
        self.assertIn('Disponível a partir de Dezembro de 2026', quadro)
        self.assertIn('linha-indisponivel', quadro)
        self.assertNotIn('linha-alerta', quadro)  # provisório, não é alerta vermelho

    def test_entrega_futura_com_janela_aberta_ja_pode_registrar(self):
        """Achado do João, 03/11/2026: a tabela de fichas já deixa registrar (janela aberta, "Vence
        em 15/11") — o quadro não pode dizer "Disponível a partir de"; a linha abre a ficha do mês
        corrente e não entra na média."""
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=2, data_prevista='2026-11-15')
        with mock.patch('django.utils.timezone.now', return_value=datetime(2026, 10, 20, 12, 0)):
            r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-10'})
        quadro = r.content.decode().split('Ver nota do trimestre', 1)[1].split('</details>', 1)[0]
        self.assertIn('Vence em 15/11 · já pode registrar o andamento', quadro)
        self.assertNotIn('Disponível a partir de', quadro)
        self.assertNotIn('linha-indisponivel', quadro)
        self.assertIn(f'mes=2026-10&meta={self.meta_pad.id}', quadro)

    def test_entrega_futura_mostra_ficha_aberta_antes(self):
        """Ficha "Em andamento" registrada em outubro para a entrega de 15/11 aparece na linha."""
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=2, data_prevista='2026-11-15')
        registro_entrega.objects.create(
            id_externo='jan1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-10', dt_prevista='2026-11-15', n_entrega=2,
            situacao_execucao='em_andamento')
        with mock.patch('django.utils.timezone.now', return_value=datetime(2026, 10, 20, 12, 0)):
            r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-10'})
        quadro = r.content.decode().split('Ver nota do trimestre', 1)[1].split('</details>', 1)[0]
        self.assertIn('Vence em 15/11 · registrada em Outubro de 2026', quadro)
        self.assertIn('Em andamento/', quadro)

    def test_sem_registro_nao_usa_cor_de_alerta(self):
        """Achado do João, 23/10/2026: "Em branco/Sem Registro" (provisório) estava usando a mesma
        cor vermelha de "Não entregue" (definitivo) — feio e enganoso. Só "Não entregue" deveria
        ficar com `linha-alerta`."""
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=2, data_prevista='2026-10-10')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-10'})
        quadro = r.content.decode().split('Ver nota do trimestre', 1)[1].split('</details>', 1)[0]
        self.assertIn('Em branco/Sem Registro', quadro)
        self.assertNotIn('linha-alerta', quadro)

    def test_label_combina_execucao_real_com_situacao(self):
        """Pedido do João, 22/10/2026: "Não entregue" vem prefixado com a Execução REAL do
        registro, quando existe uma (ex. "Em andamento/Não entregue")."""
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=2, data_prevista='2026-10-15')
        registro_entrega.objects.create(
            id_externo='lab1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-10', situacao_execucao='em_andamento')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-10'})
        self.assertContains(r, 'Em andamento/')

    def test_em_andamento_rascunho_vira_nao_entregue_cinza_com_nota_zero(self):
        """Cenário relatado pelo João, 23/10/2026: meta com entrega prevista este mês, salva como
        "Em Andamento" (não concluída, nem enviada) — o quadro mostra "Não entregue" (não mais
        "Pendente"), nota 0 (não mais "—"), pílula CINZA (trimestre ainda aberto)."""
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=2, data_prevista='2026-10-15')
        registro_entrega.objects.create(
            id_externo='bugja1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-10', situacao_execucao='em_andamento')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-10'})
        quadro = r.content.decode().split('Ver nota do trimestre', 1)[1].split('</details>', 1)[0]
        self.assertIn('Em andamento/', quadro)
        self.assertIn('pill pill-muted', quadro)
        self.assertIn('Não entregue', quadro)
        self.assertNotIn('Pendente', quadro)
        # Achado real via este teste: `|default:"—"` trata Decimal('0') como "vazio" (0 é falsy
        # no Django template), mostrando "—" em vez de "0" — trocado por `default_if_none`.
        self.assertIn('<td>0</td>\n            <td>0</td>', quadro)

    def test_salvar_meta_datada_avisa_mudanca_no_quadro_do_trimestre(self):
        """Pedido do João, 22/10/2026 ("acho válido essa informação constar")."""
        from datetime import date
        self._com_entrega_datada()
        reg = registro_entrega.objects.create(
            id_externo='av1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', dt_prevista=date(2026, 9, 10))
        url = reverse('portal:relatorio_editar', args=[reg.pk])
        r = self.entrar(self.user_nacab).post(url, {
            'situacao_execucao': 'concluida', 'situacao_prazo': 'dentro',
            'dt_entrega': '2026-09-10', 'qtd_metas_aplicadas': '280'}, follow=True)
        self.assertContains(r, 'no panorama já reflete a nova situação desta meta')

    def test_ver_nota_do_trimestre_mostra_janela_de_complementacao(self):
        """Fase 5, item E (confirmado 17/10/2026): meta devolvida com complementacao_prazo
        precisa aparecer marcada aqui, pra ATI ver de relance sem abrir a meta."""
        from datetime import date
        self._com_entrega_datada()
        reg = registro_entrega.objects.create(
            id_externo='tri5', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida',
            dt_entrega='2026-09-10', nota_item=Decimal('6.00'), nota_item_sem_pesquisa=Decimal('6.00'),
            status='incompleto', complementacao_prazo='2026-11-05')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        linha = r.context['blocos_trimestre_view'][0]['linhas'][0]
        self.assertEqual(linha['complementacao_prazo'], date(2026, 11, 5))
        self.assertFalse(linha['oculta_status'])  # já devolvida -> status real aparece
        self.assertContains(r, 'Processo em aberto — complementar até 05/11')

    def test_ver_nota_do_trimestre_linha_e_clicavel(self):
        self._com_entrega_datada()
        reg = registro_entrega.objects.create(
            id_externo='tri6', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida',
            dt_entrega='2026-09-10', nota_item=Decimal('9.00'), nota_item_sem_pesquisa=Decimal('9.00'))
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertContains(r, f'data-href="{reverse("portal:relatorio_editar", args=[reg.pk])}"')

    def test_ver_nota_do_trimestre_mostra_quadro_participacao_informada(self):
        """Achado 19/10/2026: só existia quadro pro Anexo I.1 — uma meta PI sem registro, com
        prazo vencido dentro do trimestre em curso, precisa aparecer no bloco PI também.
        Datas atualizadas 23/10/2026 (Q3/2026 fechou 22/10 — Q4/2026 é o trimestre em curso agora)."""
        meta_pi = meta_padrao_monitoramento.objects.create(
            grupo_plano_trabalho='padrao', codigo='PI-1', descricao='Formação dos conselheiros',
            produto_principal='Lista de presença', peso=1)
        meta_prazo.objects.create(meta_padrao_monitoramento=meta_pi, n_entrega=1, data_prevista='2026-10-05')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-10'})
        blocos = {b['rotulo']: b for b in r.context['blocos_trimestre_view']}
        nao_entregues_pi = [l for l in blocos['Participação Informada']['linhas'] if l['tipo'] == 'nao_entregue']
        self.assertEqual(len(nao_entregues_pi), 1)
        self.assertEqual(nao_entregues_pi[0]['situacao'], 'sem_registro')
        self.assertContains(r, 'Participação Informada')
        self.assertContains(r, 'Em branco/Sem Registro')

    def test_ver_nota_do_trimestre_mascara_status_de_rascunho_nao_devolvido(self):
        """Achado 19/10/2026: "Incompleto" salvo como rascunho pela CAMF (sem devolver ainda,
        enviado_em continua preenchido) não pode aparecer pra ATI — ela tem que ver "Pendente",
        mesma régua que o panorama principal já usa (`estado_de`/`_relatorio_estado_pill.html`)."""
        from datetime import datetime
        self._com_entrega_datada()
        registro_entrega.objects.create(
            id_externo='tri2', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida',
            dt_entrega='2026-09-10', nota_item=Decimal('9.00'), nota_item_sem_pesquisa=Decimal('9.00'),
            enviado_em=datetime(2026, 10, 1), status='incompleto')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        linha = r.context['blocos_trimestre_view'][0]['linhas'][0]
        self.assertTrue(linha['oculta_status'])
        self.assertContains(r, 'Pendente')
        self.assertNotContains(r, 'pill-warn">Incompleto')

    def test_ver_nota_do_trimestre_mascara_validado_antes_de_devolver(self):
        """Achado do João, 24/10/2026: "Validado" vazava pro panorama da ATI assim que a CAMF
        salvava o rascunho do veredito — tinha que ficar "Pendente" igual Incompleto/Rejeitado
        até a devolução de fato (ver `_oculta_status_da_ati`/`_validado_devolvido`)."""
        from datetime import datetime
        self._com_entrega_datada()
        reg = registro_entrega.objects.create(
            id_externo='tri4', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida',
            dt_entrega='2026-09-10', nota_item=Decimal('9.00'), nota_item_sem_pesquisa=Decimal('9.00'),
            enviado_em=datetime(2026, 10, 1), status='validado')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        linha = r.context['blocos_trimestre_view'][0]['linhas'][0]
        self.assertTrue(linha['oculta_status'])
        self.assertContains(r, 'Pendente')
        self.assertNotContains(r, 'pill-good">Validado')

        from camf.models import registro_entrega_historico
        registro_entrega_historico.objects.create(
            registro_entrega=reg, tipo_evento='revisado', usuario=self.user_camf,
            status_anterior='validado', status_novo='validado')
        r2 = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        linha2 = r2.context['blocos_trimestre_view'][0]['linhas'][0]
        self.assertFalse(linha2['oculta_status'])

    def test_ver_nota_do_trimestre_usa_snapshot_pre_rejeicao_antes_de_devolver(self):
        """Achado 19/10/2026: "Rejeitado" não devolvido ainda zera nota_item de verdade no banco,
        mas a ATI não pode ver esse 0 (nem na linha, nem na soma do trimestre) antes da CAMF
        devolver — usa o snapshot de antes da rejeição."""
        from datetime import datetime
        self._com_entrega_datada()
        reg = registro_entrega.objects.create(
            id_externo='tri3', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida',
            dt_entrega='2026-09-10', enviado_em=datetime(2026, 10, 1), status='rejeitado',
            nota_item=Decimal('0.00'), nota_item_sem_pesquisa=Decimal('0.00'),
            nota_item_pre_rejeicao=Decimal('9.00'), nota_item_sem_pesquisa_pre_rejeicao=Decimal('9.00'))
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        linha = r.context['blocos_trimestre_view'][0]['linhas'][0]
        self.assertTrue(linha['oculta_status'])
        self.assertEqual(linha['nota_contribuicao'], Decimal('9.00'))  # snapshot, não o 0 real
        self.assertEqual(r.context['blocos_trimestre_view'][0]['resultado'], Decimal('9.00'))

    def test_ver_nota_do_trimestre_mostra_nao_entregue_apos_prazo_vencido(self):
        """Mesmo cenário de `MetasNaoEntreguesFase6` (test_revisao.py), mas pelo motor exposto do
        lado da ATI (`_nota_trimestre_ati`) — trimestre já com prazo contratual vencido (1º
        Trimestre de 2026, bem antes de "hoje") e sem nenhum registro."""
        from portal.relatorio import _nota_trimestre_ati
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=2, data_prevista='2026-02-15')
        blocos, resultados, _, _atrasadas, _com_pesquisa = _nota_trimestre_ati(
            [self.r3], '1º Trimestre de 2026', 'padrao', ['2026-01', '2026-02', '2026-03'])
        # 23/10/2026: "Não Entregue" volta a conviver na MESMA lista que os 'registro' (Fase 8b,
        # item E — ordenação única), só que aqui não há nenhum 'registro' mesmo, então a lista
        # inteira é só a linha sintética.
        self.assertEqual(len(blocos['anexo_i1']), 1)
        self.assertEqual(blocos['anexo_i1'][0]['tipo'], 'nao_entregue')
        self.assertEqual(resultados['anexo_i1'], 0)  # a média continua somando o 0

    def test_ver_nota_do_trimestre_mostra_com_pesquisa_depois_que_a_camf_lanca(self):
        """Item 11 (27/10/2026): o lado ATI só mostra a Nota Final com Pesquisa de Satisfação
        depois que a CAMF lança a nota manual (Consolidado Trimestral) pra esta região/trimestre —
        antes disso, fica pendente (None), mesmo com `resultado` (sem pesquisa) já calculado."""
        from camf.models import nota_pesquisa_satisfacao
        from portal.relatorio import _nota_trimestre_ati
        registro_entrega.objects.create(
            id_externo='cp1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida',
            status='validado', nota_item=Decimal('8.00'), enviado_em=timezone.now())
        _blocos, resultados, _sem, _atrasadas, com_pesquisa = _nota_trimestre_ati(
            [self.r3], '3º Trimestre de 2026', 'padrao', ['2026-07', '2026-08', '2026-09'])
        self.assertEqual(resultados['anexo_i1'], Decimal('8.00'))
        self.assertIsNone(com_pesquisa['anexo_i1'])

        nota_pesquisa_satisfacao.objects.create(
            regiao=self.r3, tipo_plano='anexo_i1', mes='2026-08',
            nota=Decimal('6.00'), usuario=self.user_camf)
        _blocos, resultados, _sem, _atrasadas, com_pesquisa = _nota_trimestre_ati(
            [self.r3], '3º Trimestre de 2026', 'padrao', ['2026-07', '2026-08', '2026-09'])
        # 8,00 + 6,00 × 0,15 = 8,90
        self.assertEqual(com_pesquisa['anexo_i1'], Decimal('8.900'))

    def test_rascunho_incompleto_vs_completo(self):
        self._com_entrega_datada()
        registro_entrega.objects.create(
            id_externo='ip1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida',
            situacao_prazo='dentro')  # Concluída sem dt_entrega/evidência/quantidade: incompleto.
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertContains(r, 'Em aberto')
        self.assertNotContains(r, '>Completo<')

    def test_devolvido_pela_camf_nao_confunde_com_incompleto_de_rascunho(self):
        """`status='incompleto'` é o veredito da CAMF (zera `enviado_em`, reabre a edição) — rótulo
        tem que ser diferente do "Incompleto" de rascunho ainda não terminado pela ATI, senão a ATI
        não distingue "nunca enviei" de "a CAMF devolveu"."""
        self._com_entrega_datada()
        registro_entrega.objects.create(
            id_externo='ip2', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='nao_iniciada',
            situacao_prazo='dentro', status='incompleto', comentario='Falta foto do produto.')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertContains(r, 'Devolvido pela CAMF')
        self.assertNotContains(r, '>Incompleto<')

    def test_veredito_incompleto_como_rascunho_nao_mostra_devolvido_ainda(self):
        """Fase 5, item C/G (16/10/2026): depois que a Avaliação da Meta parou de zerar
        `enviado_em` direto, um veredito 'incompleto' salvo como rascunho (ainda represado, sem
        passar pelo Consolidado) NÃO pode aparecer como "Devolvido pela CAMF" — a ATI continua
        travada e sem aviso nenhum até a CAMF de fato devolver."""
        self._com_entrega_datada()
        from django.utils import timezone
        registro_entrega.objects.create(
            id_externo='ip3', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida',
            situacao_prazo='dentro', status='incompleto', enviado_em=timezone.now())
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertNotContains(r, 'Devolvido pela CAMF')
        self.assertContains(r, 'Enviado em')

    def test_enviado_pendente_sem_botao_enviar(self):
        self._com_entrega_datada()
        registro_entrega.objects.create(
            id_externo='ip3', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='nao_iniciada',
            situacao_prazo='dentro', enviado_em=timezone.now())
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertContains(r, 'Enviado em')
        self.assertNotContains(r, '>Enviar<')

    def test_registro_sem_situacao_escolhida_mostra_traco_nao_incompleto(self):
        """Achado do João, 13/10: registro existe mas a ATI ainda não escolheu nada (situação em
        "—escolha—") — não é "Incompleto" (isso é pra quando já tem alguma escolha feita mas falta
        outro campo exigido por ela), é o mesmo "—" de quando nem existe registro."""
        self._com_entrega_datada()
        reg = registro_entrega.objects.create(
            id_externo='ip4', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09')  # situacao_execucao/prazo nulos
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertContains(r, 'pill-muted')
        self.assertNotContains(r, '>Incompleto<')
        # mas a linha continua clicável, porque o registro já existe (só falta preencher)
        self.assertContains(r, f'class="link-meta" href="{reverse("portal:relatorio_editar", args=[reg.pk])}"')

    def test_enviado_incompleto_mostra_pilula_propria(self):
        """Fase 1c, item I (15/10/2026): enviado mesmo faltando campo — pílula própria, distinta
        de "Enviado em dd/mm" (completo) e de "Em aberto" (rascunho, nunca enviado)."""
        self._com_entrega_datada()
        registro_entrega.objects.create(
            id_externo='ip5', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida',
            situacao_prazo='dentro', enviado_em=timezone.now())  # concluída sem evidência: falta campo
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertContains(r, 'incompleto')
        self.assertContains(r, 'Enviado em')

    def test_badge_status_da_revisao_rascunho_cinza(self):
        """Item 13 (27/10/2026) — painel "Notas (prévia)" ganha a etiqueta "Status da Revisão":
        cinza/"Pendente" enquanto nada foi enviado."""
        reg = registro_entrega.objects.create(
            id_externo='sr1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertContains(r, '<span class="pill pill-muted">Pendente</span>')

    def test_badge_status_da_revisao_enviado_laranja(self):
        """Enviado mas ainda sem devolutiva: continua "Pendente" pra ATI, mas destacado (laranja)
        — já saiu da mão dela."""
        from django.utils import timezone
        reg = registro_entrega.objects.create(
            id_externo='sr2', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida',
            enviado_em=timezone.now())
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertContains(r, '<span class="pill pill-warn">Pendente</span>')

    def test_badge_status_da_revisao_devolvida_mostra_status_real(self):
        """Devolvida (Incompleto) — a etiqueta mostra o status real da CAMF, não mais "Pendente"."""
        reg = registro_entrega.objects.create(
            id_externo='sr3', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida',
            status='incompleto', complementacao_prazo='2026-11-05')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertContains(r, '<span class="pill pill-warn">Incompleto</span>')

    def test_filtros_vem_antes_de_ver_nota_do_trimestre(self):
        """Achado do João, 27/10/2026, comparando com o mockup do artefato: a ordem real estava
        invertida (nota do trimestre antes dos filtros) — o mockup já tinha a ordem certa."""
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        html = r.content.decode()
        self.assertLess(html.index('name="mes"'), html.index('Ver nota do trimestre'))

    def test_colunas_renomeadas_e_prazo_destacado(self):
        """Fase 1c, item J (15/10/2026): "Status"/"Envio"/"Entrega prevista" viram "Execução"/
        "Status do envio"/"Prazo" — "Status do envio" virou "Preenchimento" em 27/10/2026 (o nome
        já descrevia completude do preenchimento, não só se foi enviado). Achado do João,
        16/10/2026: a coluna Prazo destaca "Vence este mês" (sem repetir a data — a tela já filtra
        por mês) pra entrega dentro do mês selecionado; o dia exato fica só no tooltip."""
        self._com_entrega_datada()
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertContains(r, '<th>Execução</th>')
        self.assertContains(r, '<th>Preenchimento</th>')
        self.assertContains(r, '<th>Prazo</th>')
        self.assertNotContains(r, '<th>Status</th>')
        self.assertNotContains(r, '<th>Envio</th>')
        self.assertNotContains(r, '<th>Entrega prevista</th>')
        self.assertNotContains(r, '<th>Status do envio</th>')
        self.assertContains(r, 'Vence este mês')
        self.assertContains(r, 'title="15/09/2026"')

    def test_botao_enviar_avisa_quando_vai_gerar_atraso(self):
        """Fase 8b, item D (23/10/2026): a meta vence este mês e Execução não está Concluída — o
        botão "Enviar" carrega `data-gera-atraso="1"` pro JS mostrar o aviso extra."""
        self._com_entrega_datada()
        registro_entrega.objects.create(
            id_externo='ga1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='em_andamento',
            situacao_prazo='dentro')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertContains(r, 'data-gera-atraso="1"')

    def test_botao_enviar_nao_avisa_quando_ja_concluida(self):
        self._com_entrega_datada()
        registro_entrega.objects.create(
            id_externo='ga2', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida',
            situacao_prazo='dentro', dt_entrega='2026-09-10', qtd_metas_aplicadas=Decimal('280'))
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertContains(r, 'data-gera-atraso=""')

    def test_execucao_vira_pilula_colorida(self):
        """Achado do João, 16/10/2026: a coluna "Execução" era texto puro — ganha pílula
        colorida igual às outras colunas ("Preenchimento"/"Prazo")."""
        self._com_entrega_datada()
        registro_entrega.objects.create(
            id_externo='exec1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='em_andamento')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertContains(r, '<span class="pill pill-accent">Em andamento</span>')

    def test_preview_de_janela_antecipada_nao_mostra_vence_este_mes(self):
        """Bug real reportado pelo João, 16/10/2026: a meta 5/R1 (prazo real 31/12) aparecia como
        "Vence este mês" no relatório de outubro, só porque a janela dela (ciclo longo,
        `_janelas_todas_entregas`) abre com antecedência — a entrega real só é em dezembro. A
        janela ficar "ativa" com antecedência é intencional (preview); dizer "Vence este mês"
        fora do mês real da entrega não é — deve mostrar a data literal, sem destaque forte."""
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-06-30')
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=2, data_prevista='2026-12-31')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-10'})
        self.assertNotContains(r, 'Vence este mês')
        self.assertContains(r, 'Vence em 31/12')


class RodapeSuporte(MonitoramentoBase):
    """29/10/2026: o e-mail de suporte é o canal das ATIs para sugestões e erros no lançamento —
    aparece no rodapé de todas as telas do portal, dos dois lados."""

    def test_rodape_mostra_o_email_de_suporte_para_ati_e_camf(self):
        from django.conf import settings
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'))
        self.assertContains(r, 'class="rodape-suporte"')
        self.assertContains(r, f'mailto:{settings.EMAIL_SUPORTE}')
        r = self.entrar(self.user_camf).get(reverse('portal:revisao'))
        self.assertContains(r, f'mailto:{settings.EMAIL_SUPORTE}')


class PrimeiroMesAbertoNoSistema(MonitoramentoBase):
    """Decisão do João, 29/10/2026: o que vem antes do lançamento foi avaliado pelo sistema
    legado. A janela móvel de 3 meses deixava setembro aberto em novembro; agora cada grupo tem um
    primeiro mês fixo (`cat.PRIMEIRO_MES_SISTEMA`: outubro/2026 nos dois — na R1/R2, só como teste)."""

    CORTE_DE_MESES = True

    def test_seletor_nao_mostra_mes_do_legado(self):
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-08-31')
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=2, data_prevista='2027-03-31')
        valores = [m['valor'] for m in cat.meses_disponiveis('padrao')]
        self.assertTrue(valores)
        self.assertTrue(all(v >= '2026-10' for v in valores), valores)
        with mock.patch.dict(cat.PRIMEIRO_MES_SISTEMA, clear=True):
            sem_corte = [m['valor'] for m in cat.meses_disponiveis('padrao')]
        self.assertGreaterEqual(len(sem_corte), len(valores))

    def test_mes_seguinte_so_abre_com_a_configuracao_de_desenvolvimento(self):
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-10-30')
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=2, data_prevista='2027-03-31')
        hoje = timezone.now().date()
        corrente = cat.mes_valor(hoje.year, hoje.month)
        self.assertEqual(cat.meses_disponiveis('padrao')[0]['valor'], corrente)
        with override_settings(MESES_FUTUROS_NO_SELETOR=1):
            self.assertGreater(cat.meses_disponiveis('padrao')[0]['valor'], corrente)

    def test_novo_recusa_mes_do_legado_mesmo_pelo_link_de_atrasada(self):
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-09-15')
        r = self.entrar(self.user_nacab).post(reverse('portal:relatorio_novo'), {
            'regiao': self.r3.id, 'meta_padrao_monitoramento': self.meta_pad.id,
            'periodo_avaliatorio': '2026-09', 'atrasada': '1', 'situacao_execucao': 'nao_iniciada'})
        self.assertContains(r, 'avaliado pelo sistema legado')
        self.assertEqual(registro_entrega.objects.count(), 0)

    def test_atrasada_so_conta_a_partir_do_trimestre_que_vale_no_sistema(self):
        """Corte das atrasadas (`cat.INICIO_CARRYOVER`): padrão a partir de 01/10/2026, R1/R2 a
        partir de 01/11/2026 — o teste de outubro da R1/R2 nunca vira pendência em novembro."""
        meta_r1r2 = meta_padrao_monitoramento.objects.create(
            grupo_plano_trabalho='r1r2', codigo='4', descricao='Transporte', produto_principal='Lista',
            peso=1)
        for meta, data in ((self.meta_pad, '2026-09-30'), (self.meta_pad, '2026-10-30'),
                           (meta_r1r2, '2026-10-31'), (meta_r1r2, '2026-11-30')):
            meta_prazo.objects.create(meta_padrao_monitoramento=meta, n_entrega=meta_prazo.objects.filter(
                meta_padrao_monitoramento=meta).count() + 1, data_prevista=data)
        padrao = [str(p.data_prevista) for p in cat.prazos_vencidos(2026, 12, 'padrao')]
        self.assertEqual(padrao, ['2026-10-30'])
        r1r2 = [str(p.data_prevista) for p in cat.prazos_vencidos(2026, 12, 'r1r2')]
        self.assertEqual(r1r2, ['2026-11-30'])

    def test_novo_aceita_o_primeiro_mes_aberto(self):
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-10-30')
        self.entrar(self.user_nacab).post(reverse('portal:relatorio_novo'), {
            'regiao': self.r3.id, 'meta_padrao_monitoramento': self.meta_pad.id,
            'periodo_avaliatorio': '2026-10'})
        self.assertEqual(registro_entrega.objects.get().periodo_avaliatorio, '2026-10')


class ValidacaoPeriodoMetaComData(MonitoramentoBase):
    """Bug achado pelo João, 27/10/2026 (caso real: Meta 3 do IBGP, prazo 31/12, registrada em
    setembro passou a compor a nota de setembro depois de salva) — meta com prazo fixo não tinha a
    mesma trava que já existia pra meta sem data (`metas_sem_data_liberada_no_mes`): nada impedia
    escolher, pro `periodo_avaliatorio`, um mês sem nenhum prazo dela."""

    def test_recusa_mes_sem_nenhum_prazo_da_meta(self):
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-12-31')
        r = self.entrar(self.user_nacab).post(reverse('portal:relatorio_novo'), {
            'regiao': self.r3.id, 'meta_padrao_monitoramento': self.meta_pad.id,
            'periodo_avaliatorio': '2026-09'})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'não tem entrega prevista neste mês')
        self.assertEqual(registro_entrega.objects.count(), 0)

    def test_aceita_o_mes_certo_do_prazo(self):
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-12-31')
        r = self.entrar(self.user_nacab).post(reverse('portal:relatorio_novo'), {
            'regiao': self.r3.id, 'meta_padrao_monitoramento': self.meta_pad.id,
            'periodo_avaliatorio': '2026-12'})
        reg = registro_entrega.objects.get()
        self.assertEqual(reg.periodo_avaliatorio, '2026-12')

    def test_carry_over_atrasada_continua_permitido(self):
        """Resolução tardia (Fase 4) sempre grava no período ORIGINAL do vencimento (ver
        `CarryOverAtrasada.test_registrar_atrasada_mostra_mes_fixo_e_grava_no_original`), então a
        trava nova nem chega a barrar — confirma que `atrasada=1` não regride."""
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-09-15')
        r = self.entrar(self.user_nacab).post(reverse('portal:relatorio_novo'), {
            'regiao': self.r3.id, 'meta_padrao_monitoramento': self.meta_pad.id,
            'periodo_avaliatorio': '2026-09', 'atrasada': '1', 'situacao_execucao': 'nao_iniciada'})
        reg = registro_entrega.objects.get()
        self.assertEqual(reg.periodo_avaliatorio, '2026-09')

    def test_meta_rotulada_nao_e_afetada(self):
        """Metas com entregas rotuladas (processos decisórios, ex. meta 17) não têm uma data por
        entrega — a trava de rótulo já existente cobre essas, a nova não deve interferir."""
        meta17 = meta_padrao_monitoramento.objects.create(
            grupo_plano_trabalho='padrao', codigo='17', descricao='Processos decisórios',
            produto_principal='Material', peso=1)
        meta_prazo.objects.create(meta_padrao_monitoramento=meta17, n_entrega=1, rotulo='(1) x')
        r = self.entrar(self.user_nacab).post(reverse('portal:relatorio_novo'), {
            'regiao': self.r3.id, 'meta_padrao_monitoramento': meta17.id,
            'periodo_avaliatorio': '2026-09', 'entrega_rotulo': '1'})
        self.assertEqual(registro_entrega.objects.count(), 1)  # passou sem cair no erro de prazo


class CarryOverAtrasada(MonitoramentoBase):
    """Fase 4 (redesenhado 14/10/2026, caso real ADAI): entrega vencida sem registro concluído
    reaparece como "Atrasada desde <mês>" em todo mês seguinte — "o sumiço é o bug"."""

    def test_corte_16_10_ignora_vencidas_do_legado_antes_de_setembro_2026(self):
        """Achado do João, 16/10/2026: sem dado migrado do GAS legado, tudo vencido antes do corte
        (`cat.INICIO_CARRYOVER`) seria marcado como "nunca entregue" mesmo já tendo sido entregue
        por lá — confirmado na planilha real (toda linha até o 3º Trimestre de 2026 já tem
        Data_de_Entrega). Corte único global por ora (01/09/2026), ajustável depois."""
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2025-10-31')
        self.assertFalse(any(p.meta_padrao_monitoramento_id == self.meta_pad.id
                             for p in cat.prazos_vencidos(2026, 10, 'padrao')))

    def test_prazos_vencidos_so_depois_do_proprio_mes(self):
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-09-15')
        self.assertFalse(any(p.meta_padrao_monitoramento_id == self.meta_pad.id
                             for p in cat.prazos_vencidos(2026, 9, 'padrao')))
        self.assertTrue(any(p.meta_padrao_monitoramento_id == self.meta_pad.id
                            for p in cat.prazos_vencidos(2026, 10, 'padrao')))

    def test_nunca_tocada_nao_aparece_como_atrasada_no_painel(self):
        """Fase 8b, item C (23/10/2026, exemplo da meta 15/ADAI) — correção em relação ao
        comportamento anterior: uma meta NUNCA tocada (nenhum registro, nenhum envio) não aparece
        mais como "Atrasada desde" no painel mensal. Não é "sumiço": o próximo teste confirma que
        ela continua aparecendo no quadro "Ver nota do trimestre" como "Em Branco/Sem Registro"."""
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-09-15')
        # Decoy só pra "outubro" entrar no catálogo de meses disponíveis (meses_disponiveis deriva
        # o intervalo das datas que existem no catálogo — em produção, dezenas de outras metas já
        # fazem isso naturalmente; aqui o cenário tem só uma meta, precisa de uma segunda data.
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=2, data_prevista='2026-10-20')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-10'})
        self.assertNotContains(r, 'Atrasada desde Setembro')

    def test_nunca_tocada_continua_visivel_no_quadro_do_trimestre(self):
        """Contrapartida do teste acima — a meta nunca tocada não vira "sumiço" de verdade: segue
        aparecendo no quadro "Ver nota do trimestre" como "Em Branco/Sem Registro" (Fase 6)."""
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-09-15')
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=2, data_prevista='2026-10-20')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-10'})
        self.assertContains(r, 'Em branco/Sem Registro')

    def test_enviada_em_andamento_gera_atrasada(self):
        """Fase 8b, item C: o gatilho real é o ENVIO com Execução reconhecendo que não terminou
        (Em Andamento ou Não Iniciada, as duas contam — confirmado 23/10/2026)."""
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-09-15')
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=2, data_prevista='2026-10-20')
        registro_entrega.objects.create(
            id_externo='env1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='em_andamento',
            enviado_em=timezone.now())
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-10'})
        self.assertContains(r, 'Atrasada desde Setembro')
        self.assertContains(r, 'pill-bad')

    def test_rascunho_em_andamento_nao_enviado_nao_gera_atrasada(self):
        """Salvar como rascunho (sem enviar) ainda não é o gatilho — só o envio é."""
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-09-15')
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=2, data_prevista='2026-10-20')
        registro_entrega.objects.create(
            id_externo='env2', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='em_andamento')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-10'})
        self.assertNotContains(r, 'Atrasada desde Setembro')

    def test_enviada_nao_iniciada_tambem_gera_atrasada(self):
        """Confirmado 23/10/2026: "Não Iniciada" enviada conta igual a "Em Andamento"."""
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-09-15')
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=2, data_prevista='2026-10-20')
        registro_entrega.objects.create(
            id_externo='env3', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='nao_iniciada',
            enviado_em=timezone.now())
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-10'})
        self.assertContains(r, 'Atrasada desde Setembro')

    def test_resolvida_continua_visivel_como_concluida_nao_desaparece(self):
        """Correção do João, 24/10/2026: resolver (Ficha B concluída) NÃO faz a linha desaparecer
        do painel — "o sumiço é o bug" vale aqui também, não só no quadro "Ver nota do
        trimestre" (que já atualiza a nota/situação certo). Só muda o rótulo/cor, de "Atrasada"
        (vermelho) pra "Concluída (atrasada desde <mês>)" (verde) — continua visível e clicável."""
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-09-15')
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=2, data_prevista='2026-10-20')
        registro_entrega.objects.create(
            id_externo='nativo_co', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='em_andamento',
            enviado_em=timezone.now())
        registro_entrega.objects.create(
            id_externo='tardia_co', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida',
            situacao_prazo='atraso', dt_prevista='2026-09-15',
            dt_entrega='2026-11-14')  # resolvida tarde, no período original
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-10'})
        self.assertNotContains(r, 'pill-bad')  # não é mais "atrasada" (vermelho)
        self.assertContains(r, 'Concluída (atrasada desde Setembro de 2026)')
        self.assertContains(r, 'pill-good')
        reg = registro_entrega.objects.get(id_externo='tardia_co')
        self.assertEqual(reg.periodo_avaliatorio, '2026-09')
        self.assertEqual(regras.nota_prazo(reg), Decimal('0'))  # bem fora do período avaliatório

    def test_concluida_no_proprio_mes_e_enviada_depois_nao_vira_atrasada(self):
        """Achado do João, 03/11/2026 (NACAB, meta 5 mensal e PI-3): ficha de setembro Concluída no
        prazo e enviada só no mês seguinte não é carry-over — não aparece em outubro."""
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-09-30')
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=2, data_prevista='2026-10-31')
        registro_entrega.objects.create(
            id_externo='nativo_ok', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida',
            dt_prevista='2026-09-30', dt_entrega='2026-09-25', enviado_em=timezone.now())
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-10'})
        self.assertNotContains(r, 'atrasada desde Setembro')
        self.assertNotContains(r, 'Atrasada desde Setembro')

    def test_registrar_atrasada_mostra_mes_fixo_e_grava_no_original(self):
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-09-15')
        cliente = self.entrar(self.user_nacab)
        url = (reverse('portal:relatorio_novo')
               + f'?regiao={self.r3.id}&mes=2026-09&meta={self.meta_pad.id}&atrasada=1')
        r = cliente.get(url)
        self.assertContains(r, 'Referente a')
        self.assertContains(r, 'Setembro de 2026')
        self.assertNotContains(r, '<select id="periodo_avaliatorio"')  # mês não é mais escolhível

        r = cliente.post(reverse('portal:relatorio_novo'), {
            'regiao': self.r3.id, 'meta_padrao_monitoramento': self.meta_pad.id,
            'periodo_avaliatorio': '2026-09', 'atrasada': '1', 'situacao_execucao': 'nao_iniciada'})
        reg = registro_entrega.objects.get(
            meta_padrao_monitoramento=self.meta_pad, regiao=self.r3, periodo_avaliatorio='2026-09')
        self.assertEqual(reg.periodo_avaliatorio, '2026-09')


class CarryOverRegistroSeparado(MonitoramentoBase):
    """Fase 4 redesenhada 22/10/2026 — pedido do João: resolver uma pendência atrasada cria um
    registro NOVO e separado (a "resolução tardia"), nunca reabre/sobrescreve o rascunho nativo do
    mês original. A distinção é por `dt_criacao` × mês do `periodo_avaliatorio` — como
    `auto_now_add` ignora valor explícito no `.create()`, fixamos via `.update()` depois, truque
    padrão de teste pra esse tipo de campo."""

    def _fixar_dt_criacao(self, registro, quando):
        registro_entrega.objects.filter(pk=registro.pk).update(dt_criacao=quando)
        registro.refresh_from_db()

    def _nativo(self, **extra):
        from datetime import date, datetime
        dados = dict(id_externo='nat1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
                     regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='em_andamento',
                     dt_prevista=date(2026, 9, 15))
        dados.update(extra)
        reg = registro_entrega.objects.create(**dados)
        self._fixar_dt_criacao(reg, datetime(2026, 9, 16, 10, 0))
        return reg

    def test_registrar_cria_registro_novo_sem_tocar_no_nativo(self):
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-09-15')
        nativo = self._nativo()
        cliente = self.entrar(self.user_nacab)
        cliente.post(reverse('portal:relatorio_novo'), {
            'regiao': self.r3.id, 'meta_padrao_monitoramento': self.meta_pad.id,
            'periodo_avaliatorio': '2026-09', 'atrasada': '1', 'situacao_execucao': 'em_andamento'})
        self.assertEqual(
            registro_entrega.objects.filter(meta_padrao_monitoramento=self.meta_pad,
                                            regiao=self.r3, periodo_avaliatorio='2026-09').count(), 2)
        nativo.refresh_from_db()
        self.assertEqual(nativo.situacao_execucao, 'em_andamento')  # intocado

    def test_registrar_segunda_vez_reusa_o_mesmo_registro_novo(self):
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-09-15')
        self._nativo()
        cliente = self.entrar(self.user_nacab)
        url = reverse('portal:relatorio_novo')
        cliente.post(url, {'regiao': self.r3.id, 'meta_padrao_monitoramento': self.meta_pad.id,
                           'periodo_avaliatorio': '2026-09', 'atrasada': '1',
                           'situacao_execucao': 'em_andamento'})
        self.assertEqual(
            registro_entrega.objects.filter(meta_padrao_monitoramento=self.meta_pad,
                                            regiao=self.r3, periodo_avaliatorio='2026-09').count(), 2)
        # Reabrir "Registrar" de novo (ex. voltando pelo link do panorama) não cria um terceiro.
        cliente.post(url, {'regiao': self.r3.id, 'meta_padrao_monitoramento': self.meta_pad.id,
                           'periodo_avaliatorio': '2026-09', 'atrasada': '1'})
        self.assertEqual(
            registro_entrega.objects.filter(meta_padrao_monitoramento=self.meta_pad,
                                            regiao=self.r3, periodo_avaliatorio='2026-09').count(), 2)

    def test_painel_do_mes_nativo_mostra_a_nativa_mesmo_com_ficha_b_concluida(self):
        """Achado do João, 24/10/2026, testando o IBGP: ao marcar a Ficha B (resolução tardia)
        como Concluída, a tabela principal do mês NATIVO (ex. setembro) passava a mostrar a Ficha
        B em vez da nativa — como se a meta tivesse sido cumprida em dia, mascarando o atraso.
        Causa: o dicionário `feitos` guardava "o último registro iterado" pro mesmo (região,
        meta), sem nenhuma regra — e a Ficha B, criada depois, vencia por acidente de ordem.
        Corrigido pra sempre preferir a NATIVA (mais antiga) nessa tabela — a Ficha B concluída
        só deve aparecer no quadro "Ver nota do trimestre", não substituir a nativa aqui."""
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-09-15')
        nativo = self._nativo()
        registro_entrega.objects.create(
            id_externo='tar_concl', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        linha = r.context['blocos'][0]['linhas'][0]
        self.assertEqual(linha['registro'].pk, nativo.pk)
        self.assertEqual(linha['registro'].situacao_execucao, 'em_andamento')

    def test_link_atrasada_aponta_pro_registro_de_carryover_nao_pro_nativo(self):
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-09-15')
        self._nativo()
        tardio = registro_entrega.objects.create(
            id_externo='tar1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='em_andamento',
            enviado_em=timezone.now())  # Fase 8b item C: carry-over no painel exige envio
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-10'})
        destino = reverse('portal:relatorio_editar', args=[tardio.pk])
        self.assertContains(r, f'data-href="{destino}"')

    def test_unico_registro_criado_no_mes_seguinte_nao_e_confundido_com_carryover(self):
        """Achado real do João, 23/10/2026, testando o IBGP: a 1ª versão de `_registro_carryover`
        comparava o MÊS de `dt_criacao` contra o mês do `periodo_avaliatorio` — mas o fluxo normal
        é preencher no mês SEGUINTE ao período (setembro é preenchido em outubro), então o único
        registro existente (o nativo de verdade, sem nenhuma Ficha B ainda) tinha `dt_criacao`
        sempre depois do mês do período e era confundido com "resolução tardia" — ao clicar
        "Registrar" na linha "Atrasada desde Setembro", reabria essa MESMA ficha em vez de criar
        uma Ficha B separada. Este teste NÃO fixa `dt_criacao` manualmente (como
        `_nativo()`/`_fixar_dt_criacao` acima fazem pra simular o caso velho) — deixa o
        `auto_now_add` gravar a data real do `.create()`, reproduzindo a condição de produção."""
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-09-15')
        # Sem isto, `cat.meses_disponiveis` (limitada à entrega mais recente do catálogo pra este
        # grupo) nunca chega a outubro, e o `?mes=2026-10` do GET abaixo seria silenciosamente
        # clampado de volta pra setembro — não é o que este teste quer exercitar.
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=2, data_prevista='2026-10-15')
        unico = registro_entrega.objects.create(
            id_externo='unico1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='em_andamento',
            enviado_em=timezone.now())
        from portal.relatorio import _registro_carryover
        self.assertIsNone(_registro_carryover([unico]))

        cliente = self.entrar(self.user_nacab)
        r = cliente.get(reverse('portal:relatorio'), {'mes': '2026-10'})
        destino_novo = (reverse('portal:relatorio_novo')
                        + f'?regiao={self.r3.id}&mes=2026-09&meta={self.meta_pad.id}&atrasada=1')
        self.assertContains(r, f'class="link-meta" href="{destino_novo}"')

        cliente.post(reverse('portal:relatorio_novo'), {
            'regiao': self.r3.id, 'meta_padrao_monitoramento': self.meta_pad.id,
            'periodo_avaliatorio': '2026-09', 'atrasada': '1', 'situacao_execucao': 'em_andamento'})
        self.assertEqual(
            registro_entrega.objects.filter(meta_padrao_monitoramento=self.meta_pad,
                                            regiao=self.r3, periodo_avaliatorio='2026-09').count(), 2)
        unico.refresh_from_db()
        self.assertEqual(unico.situacao_execucao, 'em_andamento')  # intocado


class CarryOverApagaResolucaoTardia(MonitoramentoBase):
    """Esvaziar o rascunho NATIVO (Execução de volta a "— escolha —") apaga de verdade a resolução
    tardia associada — mas só enquanto ela não tiver sido enviada (botão "Enviar" como gatilho de
    "confirmado", até o envio em lote do coordenador existir — Fase 7)."""

    def _fixar_dt_criacao(self, registro, quando):
        registro_entrega.objects.filter(pk=registro.pk).update(dt_criacao=quando)
        registro.refresh_from_db()

    def _nativo(self):
        from datetime import date, datetime
        reg = registro_entrega.objects.create(
            id_externo='nat1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='em_andamento',
            dt_prevista=date(2026, 9, 15))
        self._fixar_dt_criacao(reg, datetime(2026, 9, 16, 10, 0))
        return reg

    def test_esvaziar_nativo_apaga_resolucao_tardia_nao_enviada(self):
        nativo = self._nativo()
        tardio = registro_entrega.objects.create(
            id_externo='tar1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='em_andamento')
        url = reverse('portal:relatorio_editar', args=[nativo.pk])
        r = self.entrar(self.user_nacab).post(
            url, {'situacao_execucao': '', 'situacao_prazo': ''}, follow=True)
        self.assertFalse(registro_entrega.objects.filter(pk=tardio.pk).exists())
        self.assertContains(r, 'registro criado pra resolver a pendência')
        nativo.refresh_from_db()
        self.assertIsNone(nativo.situacao_execucao)  # esvaziado, não apagado

    def test_esvaziar_nativo_nao_apaga_resolucao_tardia_ja_enviada(self):
        nativo = self._nativo()
        tardio = registro_entrega.objects.create(
            id_externo='tar2', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='em_andamento',
            enviado_em=timezone.now())
        url = reverse('portal:relatorio_editar', args=[nativo.pk])
        self.entrar(self.user_nacab).post(url, {'situacao_execucao': '', 'situacao_prazo': ''})
        self.assertTrue(registro_entrega.objects.filter(pk=tardio.pk).exists())

    def test_esvaziar_a_propria_resolucao_tardia_nao_apaga_nativo(self):
        nativo = self._nativo()
        tardio = registro_entrega.objects.create(
            id_externo='tar3', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='em_andamento')
        url = reverse('portal:relatorio_editar', args=[tardio.pk])
        self.entrar(self.user_nacab).post(url, {'situacao_execucao': '', 'situacao_prazo': ''})
        self.assertTrue(registro_entrega.objects.filter(pk=nativo.pk).exists())
        nativo.refresh_from_db()
        self.assertEqual(nativo.situacao_execucao, 'em_andamento')


class LinhaClicavelPanorama(MonitoramentoBase):
    """A linha inteira abre o relatório (achado do João, 13/10) — inclusive quando ainda não existe
    `registro_entrega`, indo pra tela de "Registrar" (mesmo destino do botão)."""

    def test_sem_registro_tambem_fica_clicavel(self):
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-09-15')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        destino = (reverse('portal:relatorio_novo')
                   + f'?regiao={self.r3.id}&mes=2026-09&meta={self.meta_pad.id}')
        self.assertContains(r, f'class="link-meta" href="{destino}"')

    def test_sem_data_nao_liberada_nao_fica_clicavel(self):
        meta = meta_padrao_monitoramento.objects.create(
            grupo_plano_trabalho='padrao', codigo='16c', descricao='Editais',
            produto_principal='x', peso=1, periodicidade_sem_data='ultimo_mes_trimestre')
        meta_prazo.objects.create(meta_padrao_monitoramento=meta, n_entrega=1, data_prevista=None)
        # Agosto não é o último mês do 3º trimestre -> não liberada, não deveria ter data-href.
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-08'})
        self.assertNotContains(r, 'class="linha-clicavel"')
        self.assertNotContains(r, 'class="link-meta"')


class ReorganizacaoSemData(MonitoramentoBase):
    """13/10/2026 — metas sem data com tratamento próprio (rótulo/periodicidade/nota de
    redundância) saem do destaque "Sob Demanda" e passam a aparecer na tabela normal do mês;
    "Sob Demanda" passa a incluir também metas "mistas" (uma entrega datada + uma sob demanda)."""

    def test_meta_com_rotulo_aparece_na_tabela_normal_nao_em_sob_demanda(self):
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, rotulo='(1) Processo A')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        # observação na tabela normal — texto real do Dicionário de Metas pra meta 7 (13/10/2026),
        # não mais o genérico "Sob demanda".
        self.assertContains(r, '10 dias após o ciclo do espaço decisório')
        self.assertNotContains(r, 'Sob Demanda —')  # não existe mais o destaque (nenhuma meta nele)

    def test_meta_com_periodicidade_so_aparece_clicavel_no_ultimo_mes(self):
        # Código '16t' (não '7'/'16'/'17') de propósito: evita colidir com o texto fixo do
        # Dicionário de Metas (_OBSERVACAO_META_ESPECIAL), que é por código real, não por
        # periodicidade — aqui testamos só o mecanismo de liberação, com o texto genérico.
        meta = meta_padrao_monitoramento.objects.create(
            grupo_plano_trabalho='padrao', codigo='16t', descricao='Editais (teste)',
            produto_principal='x', peso=1, periodicidade_sem_data='ultimo_mes_trimestre')
        meta_prazo.objects.create(meta_padrao_monitoramento=meta, n_entrega=1, data_prevista=None)
        r_fora = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-08'})
        self.assertNotContains(r_fora, 'class="linha-clicavel"')
        self.assertNotContains(r_fora, 'class="link-meta"')
        self.assertContains(r_fora, 'Disponível a partir de Setembro de 2026')
        r_dentro = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertContains(r_dentro, 'Sob demanda')

    def test_meta_datada_fora_da_janela_aparece_so_informativa(self):
        """13/10/2026, pedido do João: a ATI (e a Irla, em reunião) precisa ver TODO o catálogo,
        mesmo fora da janela — só não pode clicar nem enviar."""
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-12-31')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertContains(r, 'Disponível a partir de')
        self.assertNotContains(r, 'class="linha-clicavel"')
        self.assertNotContains(r, 'class="link-meta"')
        # e não conta no "X de Y preenchidas" do cabeçalho — só é prevista, não está na janela.
        self.assertNotContains(r, 'Preenchimento do mês')  # sem meta ativa, o cartão não aparece (04/11/2026)

    def test_meta_mista_aparece_em_sob_demanda_pela_entrega_sem_data(self):
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2025-11-30')
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=2, data_prevista=None)
        self._estender_catalogo()
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertContains(r, 'Sob Demanda —')
        self.assertContains(r, self.meta_pad.codigo)

    def _meta_mista_ate_outubro(self):
        """Mesmo formato da meta 10 do padrão (11/11/2026): 3 entregas datadas, a última em
        30/10/2026, + uma sem data."""
        meta = meta_padrao_monitoramento.objects.create(
            grupo_plano_trabalho='padrao', codigo='10t', descricao='Formações de microcrédito (teste)',
            produto_principal='x', peso=1)
        for n, d in [(1, '2025-11-30'), (2, '2026-03-31'), (3, '2026-10-30'), (4, None)]:
            meta_prazo.objects.create(meta_padrao_monitoramento=meta, n_entrega=n, data_prevista=d)
        self._estender_catalogo()
        return meta

    def _estender_catalogo(self):
        """O catálogo real vai até 2027; sem uma entrega mais adiante o seletor de mês para no
        último mês do catálogo de teste (`meses_disponiveis`) e o `?mes=` pedido é ignorado."""
        meta_prazo.objects.create(
            meta_padrao_monitoramento=meta_padrao_monitoramento.objects.create(
                grupo_plano_trabalho='padrao', codigo='99t', descricao='Outra (teste)',
                produto_principal='x', peso=1),
            n_entrega=1, data_prevista='2027-06-30')

    def test_meta_mista_so_entra_em_sob_demanda_depois_da_ultima_entrega_datada(self):
        meta = self._meta_mista_ate_outubro()
        self.assertFalse(cat.sob_demanda_no_mes(meta, 2026, 10))
        self.assertTrue(cat.sob_demanda_no_mes(meta, 2026, 11))
        # meta 100% sem data: sempre
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista=None)
        self.assertTrue(cat.sob_demanda_no_mes(self.meta_pad, 2026, 10))

    def test_meta_mista_no_painel_outubro_na_tabela_novembro_em_sob_demanda(self):
        self._meta_mista_ate_outubro()
        r_out = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-10'})
        self.assertContains(r_out, 'Formações de microcrédito (teste)')  # tabela do mês (entrega 3)
        self.assertNotContains(r_out, 'Sob Demanda —')
        r_nov = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-11'})
        self.assertContains(r_nov, 'Sob Demanda —')
        self.assertContains(r_nov, 'Formações de microcrédito (teste)')

    def test_meta_sem_marcador_fica_em_sob_demanda(self):
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista=None)
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertContains(r, 'Sob Demanda —')


class MetaEspelho(MonitoramentoBase):
    """Meta "espelho" (13/10/2026) — não é preenchida pela ATI; o registro é sincronizado
    automaticamente a partir do registro da meta de origem (mesma região/mês/entrega)."""

    def setUp(self):
        self.espelho = meta_padrao_monitoramento.objects.create(
            grupo_plano_trabalho='padrao', codigo='12t', descricao='Espelho da meta de teste',
            produto_principal='x', peso=1, espelha_meta=self.meta_pad, espelha_n_entrega=4)

    def test_nao_aparece_sem_a_entrega_de_origem(self):
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertNotContains(r, self.espelho.codigo)

    def test_sincroniza_dados_e_evidencias_quando_origem_existe(self):
        origem = registro_entrega.objects.create(
            id_externo='esp1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', n_entrega=4,
            situacao_execucao='concluida', situacao_prazo='dentro', dt_entrega='2026-09-20')
        registro_entrega_evidencia.objects.create(
            registro_entrega=origem, tipo='criterio', criterio_qualidade_meta=self.criterio,
            arquivo=SimpleUploadedFile('prova.pdf', b'x'))

        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertContains(r, self.espelho.codigo)
        origem.refresh_from_db()
        espelhado = registro_entrega.objects.get(meta_padrao_monitoramento=self.espelho)
        self.assertEqual(espelhado.situacao_execucao, 'concluida')
        self.assertEqual(espelhado.dt_entrega, origem.dt_entrega)
        self.assertEqual(registro_entrega_evidencia.objects.filter(registro_entrega=espelhado).count(), 1)

        # Atualiza a origem -> a próxima vez que o panorama é montado, o espelho acompanha.
        origem.situacao_execucao = 'em_andamento'
        origem.save()
        self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        espelhado.refresh_from_db()
        self.assertEqual(espelhado.situacao_execucao, 'em_andamento')


class OrdenacaoNumericaPanorama(MonitoramentoBase):
    """13/10/2026 — o código da meta ordena numericamente ('7' antes de '10'), não como texto, e
    isso vale pra tabela TODA junta — metas datadas e as "especiais sem data" (rótulo/
    periodicidade/redundância), que entram por um laço separado, não podem ficar soltas no fim."""

    def test_meta_especial_intercalada_numericamente_com_as_datadas(self):
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, rotulo='(1) Processo A')  # cod '7'
        meta10 = meta_padrao_monitoramento.objects.create(
            grupo_plano_trabalho='padrao', codigo='10', descricao='Meta dez (teste)',
            produto_principal='x', peso=1)
        meta_prazo.objects.create(meta_padrao_monitoramento=meta10, n_entrega=1, data_prevista='2026-09-15')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        # Só a tabela do panorama mensal (depois do quadro "Ver nota do trimestre", que também
        # pode citar os mesmos códigos de meta — 22/10/2026, achado ao mudar a célula "ID Meta"
        # pra só o código, sem a descrição junto, o que passou a bater `>10<` de lá também).
        html = r.content.decode().split('Ver nota do trimestre', 1)[1].split('</details>', 1)[1]
        self.assertLess(html.index('>7<'), html.index('>10<'))   # "7" vem ANTES de "10"


class MetaMensal(MonitoramentoBase):
    """Periodicidade 'mensal' (13/10/2026, achado do João — meta PI-3): aparece todo mês na tabela
    normal, mesmo sem nenhuma entrega sem data no catálogo (a PI-3 do r1r2 é 100% datada) e mesmo
    em meses sem nenhuma entrega datada cobrindo (a PI-3 do padrão só tinha datas até set/2026)."""

    def test_aparece_mesmo_sem_entrega_sem_data_no_catalogo(self):
        """100% datada (sem nenhuma entrega sem data) — como a PI-3 do r1r2."""
        meta = meta_padrao_monitoramento.objects.create(
            grupo_plano_trabalho='padrao', codigo='PI-3t', descricao='Reuniões (teste)',
            produto_principal='x', peso=1, periodicidade_sem_data='mensal')
        meta_prazo.objects.create(meta_padrao_monitoramento=meta, n_entrega=1, data_prevista='2026-05-31')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertContains(r, 'Mensal')

    def test_aparece_em_mes_sem_nenhuma_entrega_datada_cobrindo(self):
        """A regra de janela normal (prazos_do_mes) pararia de mostrar a meta depois da última
        entrega datada — a periodicidade 'mensal' ignora isso e mantém aparecendo."""
        meta = meta_padrao_monitoramento.objects.create(
            grupo_plano_trabalho='padrao', codigo='PI-3u', descricao='Reuniões (teste)',
            produto_principal='x', peso=1, periodicidade_sem_data='mensal')
        meta_prazo.objects.create(meta_padrao_monitoramento=meta, n_entrega=1, data_prevista='2025-11-30')
        meta_prazo.objects.create(meta_padrao_monitoramento=meta, n_entrega=2, data_prevista=None)
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-10'})
        self.assertContains(r, 'Mensal')
        self.assertNotContains(r, 'Disponível a partir de')


class SugestaoProcessoDecisorio(MonitoramentoBase):
    """Meta 17/14 (14/10/2026) — "forte correlação" com os 3 primeiros processos da meta 7: ganha
    o mesmo seletor, e vem com o mesmo processo pré-selecionado quando a meta 7 (mesma região) já
    tem um registro com um desses processos escolhido — só o seletor, não o conteúdo (diferente
    da meta 12, que espelha tudo)."""

    def setUp(self):
        self.meta17 = meta_padrao_monitoramento.objects.create(
            grupo_plano_trabalho='padrao', codigo='17t', descricao='Material de apoio (teste)',
            produto_principal='x', peso=1, sugere_processo_de=self.meta_pad)
        for n, rotulo in [(1, '(1) Processo A'), (2, '(2) Processo B'), (3, '(3) Processo C')]:
            meta_prazo.objects.create(meta_padrao_monitoramento=self.meta17, n_entrega=n, rotulo=rotulo)

    def _extra_info(self, meta_id):
        r = self.entrar(self.user_nacab).get(
            reverse('portal:relatorio_novo'), {'regiao': self.r3.id, 'mes': '2026-10', 'meta': meta_id})
        import json
        html = r.content.decode()
        idx = html.index('id="metas-extra-info"')
        start = html.index('>', idx) + 1
        end = html.index('</script>', start)
        return json.loads(html[start:end]).get(str(meta_id))

    def test_sem_registro_de_origem_nao_sugere_nada(self):
        info = self._extra_info(self.meta17.id)
        self.assertIsNone(info['sugestao'])

    def test_sugere_o_mesmo_processo_ja_escolhido_na_meta_de_origem(self):
        registro_entrega.objects.create(
            id_externo='sug1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', n_entrega=2)
        info = self._extra_info(self.meta17.id)
        self.assertEqual(info['sugestao'], 2)

    def test_registro_de_outra_regiao_nao_sugere(self):
        registro_entrega.objects.create(
            id_externo='sug2', origem='GUAICUY-R4', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r4, periodo_avaliatorio='2026-09', n_entrega=3)
        info = self._extra_info(self.meta17.id)
        self.assertIsNone(info['sugestao'])


class ProcessoDecisorioEditavel(MonitoramentoBase):
    """14/10/2026, achado do João: diferente de meta/região/mês, o processo decisório (meta 7)
    continua editável depois do registro criado — antes aparecia como texto fixo (`valor-fixo`),
    sem jeito de corrigir uma escolha errada."""

    def setUp(self):
        for n, rotulo in [(1, '(1) Processo A'), (2, '(2) Processo B'), (3, '(3) Processo C'),
                          (4, '(4) Processo D')]:
            meta_prazo.objects.create(meta_padrao_monitoramento=self.meta_pad, n_entrega=n, rotulo=rotulo)

    def test_tela_de_edicao_mostra_select_nao_texto_fixo(self):
        reg = registro_entrega.objects.create(
            id_externo='pd1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', n_entrega=4)
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertContains(r, '<select name="entrega_rotulo"', html=False)
        self.assertNotContains(r, 'Processo decisório: (4) Processo D')

    def test_salvar_com_outro_processo_atualiza_n_entrega(self):
        reg = registro_entrega.objects.create(
            id_externo='pd2', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', n_entrega=4,
            situacao_execucao='em_andamento', situacao_prazo='dentro')
        self.entrar(self.user_nacab).post(reverse('portal:relatorio_editar', args=[reg.pk]), {
            'periodo_avaliatorio': '2026-09', 'situacao_execucao': 'em_andamento',
            'situacao_prazo': 'dentro', 'entrega_rotulo': '2'})
        reg.refresh_from_db()
        self.assertEqual(reg.n_entrega, 2)


    def test_processo_atividades_e_espacos_entram_na_trilha(self):
        """João, 05/11/2026: Outras atividades, espaços participativos e processo decisório não
        apareciam em "Edições de campo"."""
        from camf.models import registro_entrega_edicao
        reg = registro_entrega.objects.create(
            id_externo='pd3', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', n_entrega=4,
            situacao_execucao='em_andamento', situacao_prazo='dentro')
        c = self.entrar(self.user_nacab)
        url = reverse('portal:relatorio_editar', args=[reg.pk])
        c.post(url, {'periodo_avaliatorio': '2026-09', 'situacao_execucao': 'em_andamento',
                     'situacao_prazo': 'dentro', 'entrega_rotulo': '2',
                     'atividades': [self.atv.id], 'espacos': [self.esp.id]})
        trilha = {e.campo: e for e in registro_entrega_edicao.objects.filter(registro_entrega=reg)}
        self.assertEqual(trilha['processo_decisorio'].valor_anterior, '(4) Processo D')
        self.assertEqual(trilha['processo_decisorio'].valor_novo, '(2) Processo B')
        self.assertIsNone(trilha['espacos_participativos'].valor_anterior)
        self.assertTrue(trilha['espacos_participativos'].valor_novo)
        secundaria = registro_entrega_atividade.objects.filter(
            registro_entrega=reg, principal=False).exists()
        self.assertEqual('outras_atividades' in trilha, secundaria)
        r = c.get(url)
        self.assertContains(r, 'Processo decisório')
        self.assertContains(r, 'Espaços participativos')

        # Salvar de novo sem mudar nada não gera linha nova.
        antes = registro_entrega_edicao.objects.filter(registro_entrega=reg).count()
        c.post(url, {'periodo_avaliatorio': '2026-09', 'situacao_execucao': 'em_andamento',
                     'situacao_prazo': 'dentro', 'entrega_rotulo': '2',
                     'atividades': [self.atv.id], 'espacos': [self.esp.id]})
        self.assertEqual(registro_entrega_edicao.objects.filter(registro_entrega=reg).count(), antes)


class AvisoSimetricoEDescricaoDinamica(MonitoramentoBase):
    """14/10/2026, achado do João: (a) escolher processo 1-3 na meta 7 avisa que o seletor da meta
    correlacionada (17/14) vem pré-selecionado; (b) a "Descrição da meta" fica curta e dinâmica,
    focada só no processo escolhido, em vez do texto oficial completo com os 5 processos."""

    def setUp(self):
        for n, rotulo in [(1, '(1) Priorização de danos (Inauguração dos Conselhos)'),
                          (2, '(2) 1ª Onda/Crédito e Microcrédito'),
                          (4, '(4) Monitoramento/Plano Participativo')]:
            meta_prazo.objects.create(meta_padrao_monitoramento=self.meta_pad, n_entrega=n, rotulo=rotulo)
        self.meta17 = meta_padrao_monitoramento.objects.create(
            grupo_plano_trabalho='padrao', codigo='17t', descricao='Material de apoio (teste)',
            produto_principal='x', peso=1, sugere_processo_de=self.meta_pad)
        meta_prazo.objects.create(meta_padrao_monitoramento=self.meta17, n_entrega=1, rotulo='(1) x')
        meta_prazo.objects.create(meta_padrao_monitoramento=self.meta17, n_entrega=2, rotulo='(2) y')

    def _extra_info(self):
        import json
        r = self.entrar(self.user_nacab).get(
            reverse('portal:relatorio_novo'), {'regiao': self.r3.id, 'mes': '2026-10', 'meta': self.meta_pad.id})
        html = r.content.decode()
        idx = html.index('id="metas-extra-info"')
        start = html.index('>', idx) + 1
        end = html.index('</script>', start)
        return json.loads(html[start:end])[str(self.meta_pad.id)]

    def test_processo_1a3_avisa_sobre_a_meta_correlacionada(self):
        info = self._extra_info()
        self.assertIn('17t', info['avisos_espelho']['1'])
        self.assertIn('17t', info['avisos_espelho']['2'])
        self.assertNotIn('4', info['avisos_espelho'])  # a 17t só rotula 1 e 2, não o 4

    def test_processo_4_continua_avisando_sobre_meta_12_espelho(self):
        self.meta12 = meta_padrao_monitoramento.objects.create(
            grupo_plano_trabalho='padrao', codigo='12t2', descricao='Espelho (teste)',
            produto_principal='x', peso=1, espelha_meta=self.meta_pad, espelha_n_entrega=4)
        info = self._extra_info()
        self.assertIn('12t2', info['avisos_espelho']['4'])

    def test_descricao_curta_e_dinamica_por_processo(self):
        info = self._extra_info()
        self.assertEqual(
            info['descricoes_dinamicas']['2'],
            'Envolvimento das pessoas atingidas, incluída fase preparatória e devolutiva, no '
            'processo decisório (2) 1ª Onda/Crédito e Microcrédito.')


class PrazoComplementacaoVisivel(MonitoramentoBase):
    """Fase 5, item E (fechamento 16/10/2026): a ATI precisa ver o prazo pra complementar, não só
    que foi devolvida — tanto no Panorama (pílula) quanto no Contexto da Entrega (painel)."""

    def _registro_devolvido(self, **extra):
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-09-15')
        defaults = dict(
            id_externo='prazo1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida',
            situacao_prazo='dentro', status='incompleto', complementacao_prazo='2026-10-26')
        defaults.update(extra)
        reg = registro_entrega.objects.create(**defaults)
        registro_entrega_historico.objects.create(
            registro_entrega=reg, tipo_evento='revisado', usuario=self.user_camf,
            status_anterior='pendente', status_novo='incompleto', comentario='falta uma foto')
        return reg

    def test_panorama_mostra_prazo_na_pilula(self):
        reg = self._registro_devolvido()
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertContains(r, 'Devolvido pela CAMF')
        self.assertContains(r, 'complementar até 26/10')

    def test_contexto_da_entrega_mostra_prazo(self):
        reg = self._registro_devolvido()
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertContains(r, 'Devolvido pela CAMF em')
        self.assertContains(r, 'falta uma foto')
        self.assertContains(r, 'Prazo pra complementar: até 26/10/2026')

    def test_secao_3_tambem_mostra_o_prazo_perto_de_onde_a_ati_vai_agir(self):
        """Achado 19/10/2026, conferindo o plano (item E, "três lugares, não um só"): o prazo de
        complementação precisa aparecer de novo dentro da Seção 3 (perto de reanexar/editar), não
        só no topo da página em "Contexto da Entrega"."""
        reg = self._registro_devolvido(enviado_em=None)  # reaberta de fato, não só com o prazo gravado
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertContains(r, 'reanexe/corrija o que')
        self.assertContains(r, 'até <strong>26/10/2026</strong>')

    def test_sem_prazo_nao_mostra_nada_a_mais(self):
        """Sem `complementacao_prazo` (ex. veredito ainda não devolvido pelo Consolidado, cenário
        hoje impossível de chegar aqui já que `enviado_em` continuaria preenchido — teste de
        robustez), o aviso de prazo simplesmente não aparece."""
        reg = self._registro_devolvido(complementacao_prazo=None)
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertNotContains(r, 'Prazo pra complementar')


class SemDemandaNoMes(MonitoramentoBase):
    """Fase 5, item D (redesenho 16/10/2026): a declaração deixou de ser um valor de
    `situacao_execucao` (que contaminava o campo da Irla, renomeado "Execução") — agora é uma
    declaração independente (`registro_entrega.sem_demanda_no_mes`), marcada na Seção 3 (Entrega e
    Evidências). Execução continua obrigatória com os 3 valores normais, mesmo quando a declaração
    está marcada. Escopo restrito por `meta_padrao_monitoramento.permite_sem_demanda` (hoje: 5
    padrão/4 r1r2, PI-3; aqui simulado com uma meta dedicada, já que esses códigos não são seedados
    em migração — só existem no banco de produção)."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.meta_elegivel = meta_padrao_monitoramento.objects.create(
            grupo_plano_trabalho='padrao', codigo='5t', descricao='80% dos conselheiros (teste)',
            produto_principal='x', peso=1, permite_sem_demanda=True)

    def _registro_sem_demanda(self, **extra):
        defaults = dict(
            id_externo='sd1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_elegivel,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='nao_iniciada',
            situacao_prazo='dentro', sem_demanda_no_mes=True)
        defaults.update(extra)
        return registro_entrega.objects.create(**defaults)

    def test_bloco_so_aparece_na_edicao_se_meta_elegivel(self):
        reg_elegivel = self._registro_sem_demanda()
        r1 = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg_elegivel.pk]))
        self.assertContains(r1, 'name="sem_demanda_no_mes"')
        self.assertTrue(r1.context['permite_sem_demanda'])

        reg_nao_elegivel = registro_entrega.objects.create(
            id_externo='sd2', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09')
        r2 = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg_nao_elegivel.pk]))
        self.assertFalse(r2.context['permite_sem_demanda'])
        self.assertNotContains(r2, 'name="sem_demanda_no_mes"')

    def test_execucao_nunca_tem_mais_a_opcao_sem_demanda(self):
        """O select de Execução volta a ter só os 3 valores normais — a declaração mora só na
        Seção 3, não contamina mais este campo."""
        reg = self._registro_sem_demanda()
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertNotContains(r, 'value="sem_demanda"')

    def test_declaracao_obrigatoria_falta_e_depois_completa(self):
        reg = self._registro_sem_demanda()
        faltando = _campos_faltando(reg)
        chaves = [f['chave'] for f in faltando]
        self.assertIn('outros-documentos', chaves)

        registro_entrega_evidencia.objects.create(
            registro_entrega=reg, tipo='declaracao_sem_demanda', arquivo='atis/monitoramento/d.pdf')
        self.assertNotIn('outros-documentos',
                         [f['chave'] for f in _campos_faltando(reg)])

    def test_declaracao_marcada_dispensa_produto_criterio_e_quantidade(self):
        """Pedido do João, 16/10/2026: marcar a declaração dispensa produto principal, critério
        de qualidade e quantidade — só exige o anexo da declaração em si."""
        self.meta_elegivel.indica_quantitativa = True
        self.meta_elegivel.save()
        meta_padrao_monitoramento_criterio.objects.create(
            meta_padrao_monitoramento=self.meta_elegivel, criterio_qualidade=self.criterio)
        reg = self._registro_sem_demanda(
            situacao_execucao='concluida', dt_entrega='2026-09-20',
            metodologia='x', desafios='x', estrategias='x')
        registro_entrega_evidencia.objects.create(
            registro_entrega=reg, tipo='declaracao_sem_demanda', arquivo='atis/monitoramento/d.pdf')
        self.assertEqual(_campos_faltando(reg), [])

    def test_declaracao_nao_exigida_quando_checkbox_desmarcado(self):
        """Meta elegível, mas a ATI não marcou a declaração neste mês — não exige o anexo."""
        reg = self._registro_sem_demanda(sem_demanda_no_mes=False)
        self.assertNotIn('outros-documentos', [f['chave'] for f in _campos_faltando(reg)])

    def test_placeholder_aparece_sem_modelo_e_texto_real_quando_preenchido(self):
        reg = self._registro_sem_demanda()
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        # Sem modelo cadastrado, nada de placeholder (João, 11/11/2026).
        self.assertNotContains(r, 'Modelo a definir')

        self.meta_elegivel.modelo_declaracao_sem_demanda = 'Anexe a ata da reunião de conselho.'
        self.meta_elegivel.save()
        r2 = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertContains(r2, 'Anexe a ata da reunião de conselho.')
        self.assertNotContains(r2, 'Modelo a definir')

    def test_execucao_continua_obrigatoria_mesmo_com_declaracao(self):
        """Confirmado com o João (16/10/2026): marcar a declaração NÃO dispensa a Execução —
        continua exigindo os 3 valores normais (Não iniciada/Em andamento/Concluída)."""
        reg = self._registro_sem_demanda(situacao_execucao=None, situacao_prazo=None)
        faltando = _campos_faltando(reg)
        self.assertEqual(faltando, [{'chave': 'situacao_execucao', 'rotulo': 'Situação de execução/prazo'}])

    def test_nota_fica_none_quando_nao_concluida_ao_salvar_pela_view(self):
        """Gate de nota (item H, Fase 1c — só calcula quando Concluída) continua valendo igual,
        independente da declaração de sem demanda."""
        reg = self._registro_sem_demanda(nota_item=Decimal('5.00'))  # nota "velha" de outra situação
        self.entrar(self.user_nacab).post(reverse('portal:relatorio_editar', args=[reg.pk]), {
            'regiao': self.r3.id, 'periodo_avaliatorio': '2026-09',
            'situacao_execucao': 'nao_iniciada', 'sem_demanda_no_mes': '1'})
        reg.refresh_from_db()
        self.assertIsNone(reg.nota_item)
        self.assertIsNone(reg.nota_prazo)
        self.assertTrue(reg.sem_demanda_no_mes)

    def test_nota_fica_none_mesmo_concluida_com_declaracao_marcada(self):
        """Bug real reportado pelo João, 16/10/2026: marcar Execução "Concluída" + a declaração de
        sem demanda ainda calculava e mostrava a nota prévia, como se fosse uma entrega normal.
        Salvando como Concluída com a declaração marcada, a nota tem que ficar None — ver
        `_vale_nota`."""
        reg = self._registro_sem_demanda(nota_item=Decimal('5.00'))
        r = self.entrar(self.user_nacab).post(reverse('portal:relatorio_editar', args=[reg.pk]), {
            'regiao': self.r3.id, 'periodo_avaliatorio': '2026-09',
            'situacao_execucao': 'concluida', 'situacao_prazo': 'dentro', 'sem_demanda_no_mes': '1'})
        reg.refresh_from_db()
        self.assertIsNone(reg.nota_item)
        self.assertIsNone(reg.nota_prazo)

        r2 = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertContains(r2, 'Sem cálculo de nota')
        self.assertNotContains(r2, 'Nota do item (com pesquisa)')

    def test_pilula_panorama_em_aberto_depois_completo(self):
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_elegivel, n_entrega=1, data_prevista='2026-09-15')
        reg = self._registro_sem_demanda()
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertContains(r, 'Em aberto')

        registro_entrega_evidencia.objects.create(
            registro_entrega=reg, tipo='declaracao_sem_demanda', arquivo='atis/monitoramento/d.pdf')
        r2 = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertContains(r2, '>Completo<')


class ComentarioPorItemGating(MonitoramentoBase):
    """Fase 5, item B (comentário por item, 19/10/2026) — a CAMF comenta um item específico
    (produto principal ou um critério) na Avaliação da Meta; a ATI só vê esse comentário depois
    que a meta for de fato devolvida (mesma régua de `_oculta_status_da_ati`)."""

    def _registro_enviado(self, **extra):
        from django.utils import timezone
        defaults = dict(
            id_externo='cmi1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida',
            enviado_em=timezone.now())
        defaults.update(extra)
        return registro_entrega.objects.create(**defaults)

    def test_comentario_nao_aparece_antes_de_devolver(self):
        from camf.models import registro_entrega_comentario_item
        reg = self._registro_enviado(status='incompleto')  # ainda com enviado_em preenchido
        registro_entrega_comentario_item.objects.create(
            registro_entrega=reg, tipo='criterio', criterio_qualidade_meta=self.criterio,
            comentario='Falta a lista de presença assinada.', usuario=self.user_camf)
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertNotContains(r, 'Falta a lista de presença assinada')

    def test_retorno_camf_geral_nao_aparece_antes_de_devolver(self):
        """Achado 19/10/2026: o template só checava `status == 'incompleto'`, sem olhar
        `enviado_em` — o comentário geral do veredito vazava assim que a CAMF salvava QUALQUER
        rascunho (inclusive o status automático de "revisar_dados"), antes de qualquer devolução."""
        reg = self._registro_enviado(status='incompleto', comentario='Falta foto do produto.')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertNotContains(r, 'Falta foto do produto')
        self.assertNotContains(r, 'Retorno da CAMF')

    def test_retorno_camf_geral_aparece_depois_de_devolvido(self):
        reg = self._registro_enviado(status='incompleto', comentario='Falta foto do produto.', enviado_em=None)
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertContains(r, 'Falta foto do produto')

    def test_comentario_aparece_depois_de_devolver(self):
        from camf.models import registro_entrega_comentario_item
        reg = self._registro_enviado(status='incompleto', enviado_em=None)  # já devolvida
        registro_entrega_comentario_item.objects.create(
            registro_entrega=reg, tipo='criterio', criterio_qualidade_meta=self.criterio,
            comentario='Falta a lista de presença assinada.', usuario=self.user_camf)
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertContains(r, 'Falta a lista de presença assinada')


class EspacosParticipativosFiltroEQuadro(MonitoramentoBase):
    """Fase 5, item B (Frente A, achado 16/10/2026, corrigido 19/10/2026) — a lista de espaços
    selecionáveis só mostra os do mês de referência do relatório; o quadro "Espaços Participativos
    (acumulado)" aparece no final da Seção 3 só quando Concluída, mesmo quadro que a CAMF vê."""

    def _novo_espaco(self, dt_inicio, **extra):
        defaults = dict(
            atividade=self.atv, categoria_espaco_participativo=self.categoria, modalidade='presencial',
            regiao=self.r3, dt_inicio=dt_inicio, dt_fim=dt_inicio, num_participantes=20, num_profissionais_ati=1,
            pauta='Reunião')
        defaults.update(extra)
        return espaco_participativo.objects.create(**defaults)

    def test_checklist_mostra_espacos_de_qualquer_mes(self):
        """Pedido das ATIs (24/11/2026): relatório de agosto pode precisar de espaço de setembro."""
        esp_setembro = self._novo_espaco('2026-09-10 09:00')
        reg = registro_entrega.objects.create(
            id_externo='esp1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-08')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        ids_mostrados = {e.id for e in r.context['espacos']}
        self.assertIn(esp_setembro.id, ids_mostrados)
        self.assertIn(self.esp.id, ids_mostrados)  # self.esp é de maio/2026

    def test_espaco_ja_vinculado_de_outro_mes_continua_aparecendo(self):
        """Segurança: um espaço já vinculado antes do filtro entrar (ou de um mês diferente, por
        qualquer motivo) não pode sumir silenciosamente do checklist."""
        reg = registro_entrega.objects.create(
            id_externo='esp2', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09')
        registro_entrega_espaco.objects.create(registro_entrega=reg, espaco_participativo=self.esp)
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        ids_mostrados = {e.id for e in r.context['espacos']}
        self.assertIn(self.esp.id, ids_mostrados)

    def test_quadro_acumulado_so_aparece_quando_concluida(self):
        reg = registro_entrega.objects.create(
            id_externo='esp3', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='em_andamento')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertNotContains(r, 'Espaços Participativos (acumulado)')

    def test_quadro_acumulado_soma_o_trimestre_quando_concluida(self):
        esp_agosto = self._novo_espaco('2026-08-05 09:00', num_participantes=15)
        esp_setembro = self._novo_espaco('2026-09-10 09:00', num_participantes=25)
        reg = registro_entrega.objects.create(
            id_externo='esp4', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida',
            dt_entrega='2026-09-15')
        registro_entrega_espaco.objects.create(registro_entrega=reg, espaco_participativo=esp_agosto)
        registro_entrega_espaco.objects.create(registro_entrega=reg, espaco_participativo=esp_setembro)
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertContains(r, 'Espaços Participativos (acumulado)')
        self.assertEqual(r.context['espacos_trimestre_total'], 40)
        self.assertContains(r, 'Total de participantes somado: <strong>40</strong>')

    def test_quadro_acumulado_fica_na_secao_4_depois_das_evidencias(self):
        """Item 16 do Plano (decidido 27/10/2026, apontado pelo João em 29/10): o quadro sai da
        Seção 3 e vai pra "4. Resumo do preenchimento", logo depois de "Evidências anexadas"."""
        reg = registro_entrega.objects.create(
            id_externo='esp5', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida',
            dt_entrega='2026-09-15')
        html = self.entrar(self.user_nacab).get(
            reverse('portal:relatorio_editar', args=[reg.pk])).content.decode()
        posicoes = [html.index(t) for t in ('4. Resumo do preenchimento', 'Evidências anexadas',
                                             'Espaços Participativos (acumulado)')]
        self.assertEqual(posicoes, sorted(posicoes))
        self.assertLess(html.index('3. Entrega e evidências'), html.index('4. Resumo do preenchimento'))


class AnexoEmAndamentoEReaproveitamento(MonitoramentoBase):
    """25/11/2026 (Paulo, demanda do IBGP/ADAI): "Em andamento" também mostra os quadros de anexo,
    e a ficha lista os arquivos das outras fichas da MESMA entrega (meta + região + nº) com "Usar
    este arquivo" — copia só a referência, sem novo upload."""

    def _ficha(self, periodo, execucao='em_andamento', regiao=None, n_entrega=1, origem='NACAB-R3', **kw):
        return registro_entrega.objects.create(
            id_externo=f'ra-{periodo}-{origem}-{n_entrega}', origem=origem,
            meta_padrao_monitoramento=self.meta_pad, regiao=regiao or self.r3, n_entrega=n_entrega,
            periodo_avaliatorio=periodo, situacao_execucao=execucao, situacao_prazo='dentro', **kw)

    def _ev(self, reg, nome='lista.pdf', tipo='outro'):
        return registro_entrega_evidencia.objects.create(
            registro_entrega=reg, tipo=tipo, arquivo=SimpleUploadedFile(nome, b'x'), nome_original=nome)

    def test_regra_em_andamento_abre_anexos_mas_nao_exige(self):
        em_and = regras.campos_visiveis('em_andamento', 'dentro')
        self.assertIn('anexos', em_and)
        self.assertNotIn('documentacao', em_and)      # o que torna o produto principal EXIGIDO
        self.assertNotIn('data_entrega', em_and)
        self.assertNotIn('avaliacao', em_and)
        self.assertIn('anexos', regras.campos_visiveis('concluida', 'dentro'))
        self.assertNotIn('anexos', regras.campos_visiveis('nao_iniciada', 'dentro'))

    @override_settings(MEDIA_ROOT=tempfile.mkdtemp())
    def test_em_andamento_anexa_sem_exigir_e_sem_nota(self):
        reg = self._ficha('2026-10')
        c = self.entrar(self.user_nacab)
        c.post(reverse('portal:relatorio_editar', args=[reg.pk]), {
            'acao': 'evidencia', 'tipo': 'produto_principal',
            'arquivo': SimpleUploadedFile('parcial.pdf', b'x', 'application/pdf')})
        self.assertEqual(registro_entrega_evidencia.objects.filter(registro_entrega=reg).count(), 1)
        reg.refresh_from_db()
        self.assertIsNone(reg.nota_qualidade)
        from portal.relatorio import _campos_faltando
        self.assertNotIn('produto-principal', [f['chave'] for f in _campos_faltando(reg)])

    @override_settings(MEDIA_ROOT=tempfile.mkdtemp())
    def test_lista_so_a_mesma_entrega(self):
        out = self._ficha('2026-10'); self._ev(out, 'outubro.pdf')
        outra_entrega = self._ficha('2026-10', n_entrega=2); self._ev(outra_entrega, 'entrega2.pdf')
        outra_ati = self._ficha('2026-10', regiao=self.r4, origem='GUAICUY-R4'); self._ev(outra_ati, 'guaicuy.pdf')
        dez = self._ficha('2026-12', execucao='concluida')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[dez.pk]))
        self.assertContains(r, 'id="arquivos-anteriores"')
        self.assertContains(r, 'outubro.pdf')
        self.assertNotContains(r, 'entrega2.pdf')
        self.assertNotContains(r, 'guaicuy.pdf')

    @override_settings(MEDIA_ROOT=tempfile.mkdtemp())
    def test_usar_cria_referencia_sem_novo_arquivo_e_some_da_lista(self):
        out = self._ficha('2026-10', enviado_em=timezone.now())   # ficha antiga já enviada: vale igual
        ev = self._ev(out, 'outubro.pdf')
        dez = self._ficha('2026-12', execucao='concluida')
        url = reverse('portal:relatorio_editar', args=[dez.pk])
        c = self.entrar(self.user_nacab)
        r = c.post(url, {'acao': 'usar_evidencia_anterior', 'evidencia_id': ev.id,
                         'destino': f'criterio:{self.criterio.id}'})
        self.assertRedirects(r, f'{url}#criterio-{self.criterio.id}')
        nova = registro_entrega_evidencia.objects.get(registro_entrega=dez)
        self.assertEqual(nova.arquivo.name, ev.arquivo.name)        # mesmo arquivo em disco
        self.assertEqual(nova.tipo, 'criterio')
        self.assertEqual(nova.criterio_qualidade_meta_id, self.criterio.id)
        self.assertEqual(registro_entrega_evidencia.objects.filter(registro_entrega=out).count(), 1)
        self.assertNotContains(c.get(url), 'id="arquivos-anteriores"')

    @override_settings(MEDIA_ROOT=tempfile.mkdtemp())
    def test_recusa_arquivo_de_outra_ati(self):
        alheio = self._ev(self._ficha('2026-10', regiao=self.r4, origem='GUAICUY-R4'), 'guaicuy.pdf')
        dez = self._ficha('2026-12', execucao='concluida')
        self.entrar(self.user_nacab).post(reverse('portal:relatorio_editar', args=[dez.pk]), {
            'acao': 'usar_evidencia_anterior', 'evidencia_id': alheio.id, 'destino': 'produto_principal'})
        self.assertFalse(registro_entrega_evidencia.objects.filter(registro_entrega=dez).exists())

    @override_settings(MEDIA_ROOT=tempfile.mkdtemp())
    def test_devolucao_restrita_recusa_destino_nao_recusado(self):
        from portal.relatorio import _bloqueio_na_devolucao
        post = {'acao': 'usar_evidencia_anterior', 'destino': 'produto_principal'}
        self.assertIsNotNone(_bloqueio_na_devolucao(None, post, {self.criterio.id}))
        post = {'acao': 'usar_evidencia_anterior', 'destino': f'criterio:{self.criterio.id}'}
        self.assertIsNone(_bloqueio_na_devolucao(None, post, {self.criterio.id}))
