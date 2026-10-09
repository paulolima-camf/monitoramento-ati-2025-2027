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
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse

from ati_orc.models import atividade
from ati_acomp.models import espaco_participativo
from camf import monitoramento_regras as regras
from camf.models import (categoria_espaco_participativo, criterio_qualidade_meta,
                         meta_padrao_monitoramento, meta_padrao_monitoramento_criterio,
                         meta_prazo, meta_regra_quantidade, registro_entrega,
                         registro_entrega_atividade, registro_entrega_espaco,
                         registro_entrega_evidencia, registro_entrega_historico)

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
        self.assertEqual(registro_entrega_evidencia.objects.filter(registro_entrega=reg).count(), 0)
        from django.contrib.messages import get_messages
        avisos = ' | '.join(str(m) for m in get_messages(r.wsgi_request))
        self.assertIn('apagadas', avisos)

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
        self.assertContains(r, 'não aceita')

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
        self.assertContains(r, 'não aceita')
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
        self.assertContains(r, 'vazio')


class EnvioRelatorio(MonitoramentoBase):
    """"Enviar" (08/10/2026) — a trava que o campo `enviado_em` já previa, mas que nenhuma tela
    acionava até aqui (achado registrado em demandas.md, Módulo de Revisão). Ver também
    `portal/tests/test_revisao.py`, que cobre o lado da CAMF."""

    def test_enviar_trava_edicao(self):
        reg = registro_entrega.objects.create(
            id_externo='env1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09',
            situacao_execucao='nao_iniciada', situacao_prazo='dentro')  # nada obrigatório nesta combinação
        c = self.entrar(self.user_nacab)
        r = c.post(reverse('portal:relatorio_editar', args=[reg.pk]), {'acao': 'enviar'}, follow=True)
        self.assertEqual(r.status_code, 200)
        reg.refresh_from_db()
        self.assertIsNotNone(reg.enviado_em)
        self.assertFalse(r.context['pode_editar'])
        # depois de travado, nem "salvar rascunho" nem "anexar evidência" fazem efeito
        c.post(reverse('portal:relatorio_editar', args=[reg.pk]), {'situacao_execucao': 'em_andamento'})
        reg.refresh_from_db()
        self.assertEqual(reg.situacao_execucao, 'nao_iniciada')
        hist = registro_entrega_historico.objects.get(registro_entrega=reg, tipo_evento='enviado')
        self.assertEqual(hist.usuario, self.user_nacab)

    def test_enviar_recusado_com_campo_obrigatorio_faltando(self):
        reg = registro_entrega.objects.create(
            id_externo='env2', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09',
            situacao_execucao='nao_iniciada', situacao_prazo='atencao')  # exige justificativa
        r = self.entrar(self.user_nacab).post(
            reverse('portal:relatorio_editar', args=[reg.pk]), {'acao': 'enviar'}, follow=True)
        self.assertContains(r, 'Não dá para enviar')
        reg.refresh_from_db()
        self.assertIsNone(reg.enviado_em)
        self.assertFalse(registro_entrega_historico.objects.filter(registro_entrega=reg).exists())

    def test_criar_relatorio_grava_historico(self):
        r = self.entrar(self.user_nacab).post(reverse('portal:relatorio_novo'), {
            'regiao': self.r3.id, 'meta_padrao_monitoramento': self.meta_pad.id,
            'periodo_avaliatorio': '2026-09', 'situacao_execucao': 'nao_iniciada',
            'situacao_prazo': 'dentro'})
        reg = registro_entrega.objects.get(meta_padrao_monitoramento=self.meta_pad,
                                           periodo_avaliatorio='2026-09')
        hist = registro_entrega_historico.objects.get(registro_entrega=reg, tipo_evento='criado')
        self.assertEqual(hist.usuario, self.user_nacab)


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
