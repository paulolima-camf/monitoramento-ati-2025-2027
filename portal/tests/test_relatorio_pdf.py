# -*- coding: utf-8 -*-
"""PDF do "Relatório do Mês" — visão ATI (30/10/2026), `portal/relatorio_pdf.py`.

O que cada teste segura: o PDF ter TODAS as metas do mês (inclusive as não preenchidas), nunca
levar veredito/comentário da CAMF, a CAMF não ver rascunho da ATI, uma ATI não gerar o PDF da
outra, e o texto digitado pela ATI nunca virar comando do Typst.

Os testes de conteúdo capturam os dados que vão para o Typst (`compilar_pdf` substituído) — é o
que o PDF imprime, e não depende de extrair texto. Os que leem o PDF de verdade usam `pypdf`, que
não é dependência do sistema: sem ele, são pulados.
"""
import json
from datetime import date
from unittest import mock, skipUnless

from django.urls import reverse
from django.utils import timezone

from camf.models import meta_padrao_monitoramento, meta_prazo, registro_entrega

from .test_relatorio import MonitoramentoBase

try:
    import pypdf
except ImportError:      # pragma: no cover
    pypdf = None


class RelatorioPdf(MonitoramentoBase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        # Meta 7 vence em outubro (preenchida pelo teste); meta 9 também vence em outubro e fica em
        # branco — tem de aparecer como "Não preenchida", não sumir.
        meta_prazo.objects.create(meta_padrao_monitoramento=cls.meta_pad, n_entrega=1,
                                  data_prevista=date(2026, 10, 30))
        cls.meta_vazia = meta_padrao_monitoramento.objects.create(
            grupo_plano_trabalho='padrao', codigo='9', descricao='Reuniões com atores externos',
            produto_principal='Relatório de espaços', peso=1, indica_quantitativa=False)
        meta_prazo.objects.create(meta_padrao_monitoramento=cls.meta_vazia, n_entrega=1,
                                  data_prevista=date(2026, 10, 31))

    def _registro(self, **extra):
        campos = dict(id_externo='pdf-1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
                      regiao=self.r3, periodo_avaliatorio='2026-10', n_entrega=1,
                      dt_prevista=date(2026, 10, 30), situacao_execucao='em_andamento',
                      situacao_prazo='dentro', metodologia='Rodas de conversa nos territórios')
        campos.update(extra)
        return registro_entrega.objects.create(**campos)

    def _dados(self, user, **params):
        """GET na view com o compilador substituído — devolve (resposta, dados enviados ao Typst)."""
        capturado = {}

        def falso(dados):
            capturado.update(dados)
            return b'%PDF-falso'
        with mock.patch('portal.relatorio_pdf.compilar_pdf', side_effect=falso):
            r = self.entrar(user).get(reverse('portal:relatorio_pdf'), {'mes': '2026-10', **params})
        return r, capturado

    def _ficha(self, dados, codigo):
        return next(f for f in dados['fichas'] if f['codigo'] == codigo)

    # ------------------------------------------------------------------ conteúdo
    def test_todas_as_metas_do_mes_inclusive_em_branco(self):
        self._registro()
        r, dados = self._dados(self.user_nacab)
        self.assertEqual(r.status_code, 200)
        self.assertEqual([m['codigo'] for m in dados['metas']], ['7', '9'])
        self.assertEqual([f['codigo'] for f in dados['fichas']], ['7', '9'])
        vazia = self._ficha(dados, '9')
        self.assertEqual(vazia['estado'], 'nao_preenchida')
        self.assertEqual(vazia['etiqueta'], 'Não preenchida')
        self.assertEqual(dados['metas'][1]['execucao'], 'Não preenchida')

    def test_cabecalho_e_nome_do_arquivo(self):
        r, dados = self._dados(self.user_nacab)
        self.assertEqual(dados['titulo'], 'Relatório Parcial Mensal — NACAB · Região 3 · Outubro/2026')
        self.assertEqual(dados['rodape'], 'NACAB · Região 3 · Outubro/2026 — Relatório Parcial Mensal')
        self.assertEqual(dados['autor'], 'NACAB')
        self.assertIn('Relatorio_Mes_NACAB_R3_2026-10.pdf', r['Content-Disposition'])
        self.assertEqual(r['Content-Type'], 'application/pdf')

    def test_sem_veredito_nem_comentario_da_camf(self):
        self._registro(status='validado', comentario='COMENTARIO-INTERNO-DA-CAMF',
                       enviado_em=timezone.now())
        _r, dados = self._dados(self.user_nacab)
        texto = json.dumps(dados, ensure_ascii=False)
        self.assertNotIn('COMENTARIO-INTERNO-DA-CAMF', texto)
        self.assertNotIn('Validado', texto)
        self.assertNotIn('Status Revisão', texto)
        # nenhuma nota calculada (nota_prazo, nota_item...); `nota_redundancia` é texto do catálogo
        self.assertEqual([k for k in dados['fichas'][0] if k.startswith('nota') and k != 'nota_redundancia'], [])

    def test_outras_atividades_so_quando_marcadas(self):
        self._registro()
        _r, dados = self._dados(self.user_nacab)
        self.assertEqual(self._ficha(dados, '7')['outras_atividades'], [])

    def test_em_andamento_nao_mostra_campos_de_conclusao(self):
        self._registro(dt_entrega=date(2026, 10, 20), qtd_metas_aplicadas=50)
        _r, dados = self._dados(self.user_nacab)
        ficha = self._ficha(dados, '7')
        self.assertEqual((ficha['produto'], ficha['dt_entrega'], ficha['quantidade'], ficha['criterios']),
                         ('', '', '', []))

    def test_concluida_mostra_criterio_so_pelo_nome(self):
        self._registro(situacao_execucao='concluida', dt_entrega=date(2026, 10, 20),
                       qtd_metas_aplicadas=120, enviado_em=timezone.now())
        _r, dados = self._dados(self.user_nacab)
        ficha = self._ficha(dados, '7')
        self.assertEqual(ficha['dt_entrega'], '20/10/2026')
        self.assertEqual(ficha['quantidade'], '120')
        self.assertEqual(ficha['criterios'], [{'nome': 'Dados de Participação', 'arquivos': []}])

    def test_sem_data_prevista_leva_a_regra_do_prazo(self):
        from portal.relatorio_pdf import _data_prevista
        self.assertEqual(_data_prevista({'meta': self.meta_pad, 'entregas': []}, None),
                         'Sem data prevista — 10 dias após o ciclo do espaço decisório')
        # meta sem regra cadastrada em _OBSERVACAO_META_ESPECIAL: só o aviso
        self.assertEqual(_data_prevista({'meta': self.meta_vazia, 'entregas': []}, None),
                         'Sem data prevista')

    def test_logo_da_camf(self):
        _r, dados = self._dados(self.user_nacab)
        self.assertEqual(dados['logo'], '/portal/static/portal/camf-logo.png')

    # ------------------------------------------------------------------ quem vê o quê
    def test_camf_nao_ve_rascunho_da_ati(self):
        self._registro(metodologia='TEXTO-DO-RASCUNHO')
        _r, dados_ati = self._dados(self.user_nacab)
        self.assertTrue(self._ficha(dados_ati, '7')['mostrar_conteudo'])
        self.assertIn('TEXTO-DO-RASCUNHO', json.dumps(dados_ati, ensure_ascii=False))

        _r, dados_camf = self._dados(self.user_camf, regiao=self.r3.id)
        ficha = self._ficha(dados_camf, '7')
        self.assertFalse(ficha['mostrar_conteudo'])
        self.assertEqual(ficha['estado'], 'rascunho')
        self.assertNotIn('TEXTO-DO-RASCUNHO', json.dumps(dados_camf, ensure_ascii=False))

    def test_camf_ve_ficha_enviada(self):
        self._registro(metodologia='TEXTO-ENVIADO', enviado_em=timezone.now())
        _r, dados = self._dados(self.user_camf, regiao=self.r3.id)
        self.assertIn('TEXTO-ENVIADO', json.dumps(dados, ensure_ascii=False))

    def test_outra_ati_recebe_404(self):
        r, _dados = self._dados(self.user_guaicuy, regiao=self.r3.id)
        self.assertEqual(r.status_code, 404)

    def test_varias_regioes_sem_escolher_volta_para_a_lista(self):
        r, _dados = self._dados(self.user_camf)
        self.assertRedirects(r, reverse('portal:relatorio'), fetch_redirect_response=False)

    def test_botao_na_lista(self):
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio'), {'mes': '2026-10'})
        self.assertContains(r, 'Gerar PDF do mês')
        r = self.entrar(self.user_guaicuy).get(reverse('portal:relatorio'), {'mes': '2026-10'})
        self.assertContains(r, 'PDF do mês — R4')
        self.assertContains(r, 'PDF do mês — R5')

    # ------------------------------------------------------------------ o PDF de verdade
    def test_pdf_com_tags_e_texto_da_ati_literal(self):
        self._registro(metodologia='#set page(paper: "a5") *negrito* $x$')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_pdf'), {'mes': '2026-10'})
        pdf = r.content
        self.assertTrue(pdf.startswith(b'%PDF'))
        self.assertIn(b'StructTreeRoot', pdf)      # PDF com tags (acessível)
        if pypdf is not None:
            import io
            leitor = pypdf.PdfReader(io.BytesIO(pdf))
            texto = ' '.join(p.extract_text() for p in leitor.pages)
            self.assertIn('Meta 7', texto)
            self.assertIn('#set page(paper: "a5") *negrito* $x$', texto)
            self.assertEqual(leitor.metadata.title, 'Relatório Parcial Mensal — NACAB · Região 3 · Outubro/2026')
            self.assertEqual(leitor.metadata.author, 'NACAB')

    @skipUnless(pypdf, 'pypdf não instalado')
    def test_muitas_metas_numeracao_de_paginas(self):
        for i in range(30):
            m = meta_padrao_monitoramento.objects.create(
                grupo_plano_trabalho='padrao', codigo=str(100 + i), descricao=f'Meta extra {i}',
                produto_principal='Produto', peso=1, indica_quantitativa=False)
            meta_prazo.objects.create(meta_padrao_monitoramento=m, n_entrega=1, data_prevista=date(2026, 10, 31))
        import io
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_pdf'), {'mes': '2026-10'})
        leitor = pypdf.PdfReader(io.BytesIO(r.content))
        n = len(leitor.pages)
        self.assertGreater(n, 2)
        self.assertIn(f'Página 1 de {n}', leitor.pages[0].extract_text())
        self.assertIn(f'Página {n} de {n}', leitor.pages[-1].extract_text())
        # cabeçalho do Quadro Resumo repetido na 2ª página (a tabela de 32 linhas quebra); "ID Meta"
        # quebra em duas linhas na célula, então confere pelos rótulos de uma linha só
        segunda = leitor.pages[1].extract_text()
        self.assertIn('Participativos', segunda)
        self.assertIn('Data prevista', segunda)
