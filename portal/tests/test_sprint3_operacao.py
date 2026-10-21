# -*- coding: utf-8 -*-
"""Sprint 3 do backlog de 20/10/2026 — operação (demandas.md da raiz).

US-6.1 (ZIP das evidências para o Drive) e US-6.2 (tela de "sistema fora do ar").
"""
import io
import tempfile
import zipfile
from datetime import date
from pathlib import Path

from django.core.files.base import ContentFile
from django.core.management import call_command
from django.template.loader import render_to_string
from django.test import override_settings
from django.urls import reverse

from ati_camf.models import instituicao_regiao
from camf.models import registro_entrega, registro_entrega_evidencia

from .test_relatorio import MonitoramentoBase

MEDIA = tempfile.mkdtemp()


@override_settings(MEDIA_ROOT=MEDIA)
class BackupDasEvidencias(MonitoramentoBase):
    def setUp(self):
        instituicao_regiao.objects.get_or_create(instituicao=self.nacab, regiao=self.r3,
                                                 defaults={'dt_inicio': date(2025, 7, 16)})
        self.reg = registro_entrega.objects.create(
            id_externo='b1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09')
        for tipo, crit, nome, dado in [('produto_principal', None, 'produto.pdf', b'%PDF-produto'),
                                       ('criterio', self.criterio, 'lista.pdf', b'%PDF-lista')]:
            ev = registro_entrega_evidencia(registro_entrega=self.reg, tipo=tipo,
                                            criterio_qualidade_meta=crit)
            ev.arquivo.save(nome, ContentFile(dado), save=True)
        self.url = reverse('portal:backup_evidencias')

    def _zip(self, **params):
        r = self.entrar(self.user_camf).get(self.url, {'mes': '2026-09', 'baixar': '1', **params})
        self.assertEqual(r['Content-Type'], 'application/zip')
        return zipfile.ZipFile(io.BytesIO(b''.join(r.streaming_content)))

    def _pasta(self, nomes):
        # o arquivo vai com o nome que tem no disco (o `upload_to` troca o nome original por um hash)
        return sorted(n.rsplit('/', 1)[0] for n in nomes)

    def test_zip_vem_dividido_em_pastas(self):
        self.assertEqual(self._pasta(self._zip().namelist()), [
            'NACAB/2026-09/Meta 7 (R3)/Critério - Dados de Participação',
            'NACAB/2026-09/Meta 7 (R3)/Produto principal',
        ])

    def test_conteudo_integro(self):
        z = self._zip()
        produto = next(n for n in z.namelist() if '/Produto principal/' in n)
        self.assertEqual(z.read(produto), b'%PDF-produto')
        self.assertIsNone(z.testzip())

    def test_filtro_por_ati(self):
        self.assertEqual(self._zip(ati=self.guaicuy.id).namelist(), [])
        self.assertEqual(len(self._zip(ati=self.nacab.id).namelist()), 2)

    def test_arquivo_sumido_vira_lista_dentro_do_zip(self):
        ev = registro_entrega_evidencia.objects.get(tipo='produto_principal')
        Path(ev.arquivo.path).unlink()
        z = self._zip()
        self.assertIn('_ARQUIVOS_NAO_ENCONTRADOS.txt', z.namelist())
        self.assertIn(ev.arquivo.name, z.read('_ARQUIVOS_NAO_ENCONTRADOS.txt').decode('utf-8'))

    def test_zip_usa_o_nome_original_e_nao_colide(self):
        """21/10/2026: o ZIP leva o nome que a ATI deu; dois "lista.pdf" diferentes não se apagam."""
        for dado in (b'%PDF-a', b'%PDF-b'):
            ev = registro_entrega_evidencia(registro_entrega=self.reg, tipo='produto_principal',
                                            nome_original='lista.pdf')
            ev.arquivo.save('x.pdf', ContentFile(dado), save=True)
        nomes = [n.rsplit('/', 1)[-1] for n in self._zip().namelist() if '/Produto principal/' in n]
        self.assertIn('lista.pdf', nomes)
        self.assertIn('lista (2).pdf', nomes)

    def test_so_superusuario(self):
        self.assertEqual(self.entrar(self.user_nacab).get(self.url).status_code, 404)

    def test_tela_mostra_resumo(self):
        r = self.entrar(self.user_camf).get(self.url, {'mes': '2026-09'})
        self.assertEqual(r.context['resumo']['arquivos'], 2)
        self.assertContains(r, 'Baixar ZIP')


class SistemaForaDoAr(MonitoramentoBase):
    TEXTO = 'suporte@camf.org.br'

    def test_500_traz_o_email_da_ti(self):
        html = render_to_string('500.html')
        self.assertIn(self.TEXTO, html)
        self.assertIn('Envie os documentos e o relatório', html)

    def test_pagina_estatica_para_o_nginx(self):
        destino = tempfile.mkdtemp()
        with override_settings(STATIC_ROOT=destino):
            call_command('gerar_pagina_fora_do_ar', stdout=io.StringIO())
        html = (Path(destino) / 'fora_do_ar.html').read_text(encoding='utf-8')
        self.assertIn(self.TEXTO, html)
        self.assertIn('fora do ar', html)
        self.assertNotIn('{%', html)          # nada de template vazando
        # autocontida: nenhum CSS/imagem/script externo (o `/static/` do comentário de CSS não conta)
        self.assertNotRegex(html, r'(src|href)="/')
