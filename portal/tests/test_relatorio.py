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
        self.assertEqual(reg.preenchido_por, self.user_nacab)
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
            situacao_execucao='nao_iniciada', situacao_prazo='atencao')  # exige justificativa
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

    def test_prazo_limite_trimestre_destacado(self):
        """Fase 6, item B (16-17/10/2026) — setembro/2026 (grupo padrao) cai no 3º Trimestre de
        2026 (jul-set), cujo prazo-limite da ATI (Cláusula 3.4, com feriado) é 22/10/2026."""
        self._com_entrega_datada()
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertContains(r, '22/10/2026')
        self.assertContains(r, 'prazo-trimestre')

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
        prazo vencido dentro do trimestre em curso, precisa aparecer no bloco PI também."""
        meta_pi = meta_padrao_monitoramento.objects.create(
            grupo_plano_trabalho='padrao', codigo='PI-1', descricao='Formação dos conselheiros',
            produto_principal='Lista de presença', peso=1)
        meta_prazo.objects.create(meta_padrao_monitoramento=meta_pi, n_entrega=1, data_prevista='2026-09-05')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        blocos = {b['rotulo']: b for b in r.context['blocos_trimestre_view']}
        self.assertEqual(len(blocos['Participação Informada']['linhas_nao_entregues']), 1)
        self.assertEqual(blocos['Participação Informada']['linhas_nao_entregues'][0]['situacao'], 'sem_registro')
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
        blocos, resultados, _, nao_entregues, _atrasadas = _nota_trimestre_ati(
            [self.r3], '1º Trimestre de 2026', 'padrao', ['2026-01', '2026-02', '2026-03'])
        # "Não Entregue" fica numa lista PRÓPRIA (refinamento 17/10/2026), nunca na tabela principal.
        self.assertEqual(blocos['anexo_i1'], [])
        self.assertEqual(len(nao_entregues['anexo_i1']), 1)
        self.assertEqual(nao_entregues['anexo_i1'][0]['tipo'], 'nao_entregue')
        self.assertEqual(resultados['anexo_i1'], 0)  # a média continua somando o 0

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
        self.assertContains(r, f'data-href="{reverse("portal:relatorio_editar", args=[reg.pk])}"')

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

    def test_colunas_renomeadas_e_prazo_destacado(self):
        """Fase 1c, item J (15/10/2026): "Status"/"Envio"/"Entrega prevista" viram "Execução"/
        "Status do envio"/"Prazo". Achado do João, 16/10/2026: a coluna Prazo destaca "Vence
        este mês" (sem repetir a data — a tela já filtra por mês) pra entrega dentro do mês
        selecionado; o dia exato fica só no tooltip."""
        self._com_entrega_datada()
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertContains(r, '<th>Execução</th>')
        self.assertContains(r, '<th>Status do envio</th>')
        self.assertContains(r, '<th>Prazo</th>')
        self.assertNotContains(r, '<th>Status</th>')
        self.assertNotContains(r, '<th>Envio</th>')
        self.assertNotContains(r, '<th>Entrega prevista</th>')
        self.assertContains(r, 'Vence este mês')
        self.assertContains(r, 'title="15/09/2026"')

    def test_execucao_vira_pilula_colorida(self):
        """Achado do João, 16/10/2026: a coluna "Execução" era texto puro — ganha pílula
        colorida igual às outras colunas ("Status do envio"/"Prazo")."""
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

    def test_reaparece_como_atrasada_sem_registro(self):
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-09-15')
        # Decoy só pra "outubro" entrar no catálogo de meses disponíveis (meses_disponiveis deriva
        # o intervalo das datas que existem no catálogo — em produção, dezenas de outras metas já
        # fazem isso naturalmente; aqui o cenário tem só uma meta, precisa de uma segunda data.
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=2, data_prevista='2026-10-20')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-10'})
        self.assertContains(r, 'Atrasada desde Setembro')
        self.assertContains(r, 'pill-bad')

    def test_resolvida_grava_no_periodo_original_e_some_da_lista(self):
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-09-15')
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=2, data_prevista='2026-10-20')
        registro_entrega.objects.create(
            id_externo='co1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', situacao_execucao='concluida',
            situacao_prazo='atraso', dt_prevista='2026-09-15',
            dt_entrega='2026-11-14')  # resolvida tarde, no período original
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-10'})
        self.assertNotContains(r, 'Atrasada desde Setembro')
        reg = registro_entrega.objects.get(id_externo='co1')
        self.assertEqual(reg.periodo_avaliatorio, '2026-09')
        self.assertEqual(regras.nota_prazo(reg), Decimal('0'))  # bem fora do período avaliatório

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


class LinhaClicavelPanorama(MonitoramentoBase):
    """A linha inteira abre o relatório (achado do João, 13/10) — inclusive quando ainda não existe
    `registro_entrega`, indo pra tela de "Registrar" (mesmo destino do botão)."""

    def test_sem_registro_tambem_fica_clicavel(self):
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-09-15')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        destino = (reverse('portal:relatorio_novo')
                   + f'?regiao={self.r3.id}&mes=2026-09&meta={self.meta_pad.id}')
        self.assertContains(r, f'data-href="{destino}"')

    def test_sem_data_nao_liberada_nao_fica_clicavel(self):
        meta = meta_padrao_monitoramento.objects.create(
            grupo_plano_trabalho='padrao', codigo='16c', descricao='Editais',
            produto_principal='x', peso=1, periodicidade_sem_data='ultimo_mes_trimestre')
        meta_prazo.objects.create(meta_padrao_monitoramento=meta, n_entrega=1, data_prevista=None)
        # Agosto não é o último mês do 3º trimestre -> não liberada, não deveria ter data-href.
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-08'})
        self.assertNotContains(r, 'class="linha-clicavel"')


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
        # e não conta no "X de Y preenchidas" do cabeçalho — só é prevista, não está na janela.
        self.assertContains(r, '<strong>0 de 0</strong> preenchidas')

    def test_meta_mista_aparece_em_sob_demanda_pela_entrega_sem_data(self):
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2025-11-30')
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=2, data_prevista=None)
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-09'})
        self.assertContains(r, 'Sob Demanda —')
        self.assertContains(r, self.meta_pad.codigo)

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
        html = r.content.decode()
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
        self.assertContains(r, 'Modelo a definir — a CAMF vai enviar.')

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

    def test_checklist_so_mostra_espacos_do_mes_de_referencia(self):
        esp_setembro = self._novo_espaco('2026-09-10 09:00')
        reg = registro_entrega.objects.create(
            id_externo='esp1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        ids_mostrados = {e.id for e in r.context['espacos']}
        self.assertIn(esp_setembro.id, ids_mostrados)
        self.assertNotIn(self.esp.id, ids_mostrados)  # self.esp é de maio/2026, fora do mês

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
