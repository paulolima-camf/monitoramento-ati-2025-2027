# -*- coding: utf-8 -*-
"""Catálogo POR ATI + Visualizar/Editar/Liberar + trava por prazo do espaço participativo (24/11/2026).

Cada teste corresponde a uma decisão do Paulo registrada no demandas.md da raiz (24/11, noite):
comunidade/categoria só valem se ligadas à ATI (fora disso, pendente); `id_externo` obrigatório;
espaço em ficha enviada ou com prazo vencido trava e só a CAMF libera, para UMA gravação.
"""
import datetime
from io import StringIO

from django.core.management import call_command
from django.urls import reverse

from ati_acomp.models import espaco_participativo, espaco_participativo_comunidade
from ati_camf.models import categoria_espaco_participativo, categoria_espaco_participativo_instituicao
from ati_orc.models import atividade
from camf.models import (comunidade, comunidade_instituicao, meta_padrao_monitoramento, meta_prazo,
                         registro_entrega, registro_entrega_espaco)
from portal import catalogo_ati
from portal import espaco_servico as servico

from .base import CenarioPortal


class CatalogoPorAti(CenarioPortal):

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.atv = atividade.objects.create(
            plano=cls.plano_nacab, meta=cls.meta_nacab, regiao=cls.r3, codigo='MA04',
            descricao='Assessoria às comissões', dt_inicio='2026-05-01', dt_fim='2027-08-31',
            situacao_atividade=cls.situacao, classificacao_atividade=cls.classificacao)
        cls.cat_nacab = categoria_espaco_participativo.objects.create(nome='Comissão')
        cls.cat_outra_ati = categoria_espaco_participativo.objects.create(nome='Troca de Saberes')
        categoria_espaco_participativo_instituicao.objects.create(
            categoria_espaco_participativo=cls.cat_nacab, instituicao=cls.nacab)
        categoria_espaco_participativo_instituicao.objects.create(
            categoria_espaco_participativo=cls.cat_outra_ati, instituicao=cls.guaicuy)
        cls.com_nacab = comunidade.objects.create(nome='Lagoinha', municipio='Paraopeba')
        cls.com_guaicuy = comunidade.objects.create(nome='Beira Rio', municipio='Pompéu')
        cls.outra = comunidade.objects.create(nome='Outra', municipio='Várias regiões')
        for c, i in ((cls.com_nacab, cls.nacab), (cls.com_guaicuy, cls.guaicuy),
                     (cls.outra, cls.nacab), (cls.outra, cls.guaicuy)):
            comunidade_instituicao.objects.create(comunidade=c, instituicao=i)
        cls.meta_pad = meta_padrao_monitoramento.objects.create(
            grupo_plano_trabalho='padrao', codigo='9', descricao='Meta teste', produto_principal='x', peso=1)

    def _dados(self, **extra):
        d = {'id_externo': '500', 'regiao': 'R3', 'plano': 'Anexo I.1', 'atividade': 'MA04',
             'categoria_atividade': 'Comissão', 'modalidade_atividade': 'presencial',
             'inicio': '2026-09-04T09:00', 'fim': '2026-09-04T12:00', 'n_participantes': '10',
             'pautas': 'Escuta', 'comunidade': 'Lagoinha (6), Outra (4)'}
        d.update(extra)
        return d

    def _criar(self, **extra):
        reg, erros = servico.preparar(self._dados(**extra), self.nacab)
        self.assertEqual(erros, [])
        return servico.criar(self.nacab, reg)

    def _ficha(self, esp, **campos):
        reg = registro_entrega.objects.create(
            id_externo=f'f{esp.pk}', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', **campos)
        registro_entrega_espaco.objects.create(registro_entrega=reg, espaco_participativo=esp)
        return reg

    # ------------------------------------------------------------------ catálogo por ATI
    def test_comunidade_e_categoria_de_outra_ati_ficam_pendentes(self):
        reg, erros = servico.preparar(self._dados(categoria_atividade='Troca de Saberes',
                                                  comunidade='Beira Rio (3)'), self.nacab)
        self.assertEqual(erros, [])
        self.assertIsNone(reg.categoria)
        self.assertEqual(reg.categoria_informada, 'Troca de Saberes')
        self.assertEqual(reg.comunidades, [(None, 'Beira Rio', 3)])
        esp = servico.criar(self.nacab, reg)
        self.assertEqual(esp.categoria_exibicao, 'Troca de Saberes (pendente)')

    def test_comunidade_compartilhada_outra_vale_para_todas(self):
        esp = self._criar()
        nomes = sorted(c.comunidade.nome for c in espaco_participativo_comunidade.objects.filter(espaco_participativo=esp))
        self.assertEqual(nomes, ['Lagoinha', 'Outra'])

    def test_na_com_numero_vira_outra(self):
        reg, _ = servico.preparar(self._dados(comunidade='Lagoinha (6), N/A (4)'), self.nacab)
        self.assertEqual([(c.nome, q) for c, _n, q in reg.comunidades], [('Lagoinha', 6), ('Outra', 4)])

    def test_nome_ambiguo_na_mesma_ati_fica_pendente(self):
        c2 = comunidade.objects.create(nome='Lagoinha', municipio='Pequi')
        comunidade_instituicao.objects.create(comunidade=c2, instituicao=self.nacab)
        reg, _ = servico.preparar(self._dados(comunidade='Lagoinha (6)'), self.nacab)
        self.assertEqual(reg.comunidades, [(None, 'Lagoinha', 6)])

    def test_formulario_lista_so_categorias_da_ati(self):
        r = self.entrar(self.user_nacab).get(reverse('portal:espaco_novo'))
        self.assertContains(r, '>Comissão<')
        self.assertNotContains(r, 'Troca de Saberes')

    # ------------------------------------------------------------------ id_externo
    def test_sem_id_externo_recusado(self):
        _reg, erros = servico.preparar(self._dados(id_externo=''), self.nacab)
        self.assertTrue(any('id_externo' in e for e in erros))

    # ------------------------------------------------------------------ visualizar / editar
    def test_visualizar_mostra_o_espaco_completo(self):
        esp = self._criar(pautas='Pauta especial de teste')
        r = self.entrar(self.user_nacab).get(reverse('portal:espaco_ver', args=[esp.pk]))
        self.assertContains(r, 'Pauta especial de teste')
        self.assertContains(r, 'Lagoinha')

    def test_outra_ati_nao_ve_o_espaco(self):
        esp = self._criar()
        r = self.entrar(self.user_guaicuy).get(reverse('portal:espaco_ver', args=[esp.pk]))
        self.assertEqual(r.status_code, 404)

    def test_editar_grava_no_mesmo_espaco_sem_mudar_atividade(self):
        esp = self._criar()
        r = self.entrar(self.user_nacab).post(reverse('portal:espaco_editar', args=[esp.pk]),
                                              self._dados(pautas='Pauta corrigida', atividade='MA99'))
        self.assertRedirects(r, reverse('portal:espaco_ver', args=[esp.pk]))
        esp.refresh_from_db()
        self.assertEqual(esp.pauta, 'Pauta corrigida')
        self.assertEqual(esp.atividade, self.atv)
        self.assertEqual(espaco_participativo.objects.count(), 1)

    def test_editar_abre_preenchido(self):
        esp = self._criar()
        r = self.entrar(self.user_nacab).get(reverse('portal:espaco_editar', args=[esp.pk]))
        self.assertContains(r, 'value="500"')
        self.assertContains(r, 'Lagoinha (6), Outra (4)')

    # ------------------------------------------------------------------ trava
    def test_ficha_enviada_trava_edicao_e_reenvio(self):
        esp = self._criar()
        self._ficha(esp, enviado_em=datetime.datetime(2026, 10, 5, 10, 0))
        r = self.entrar(self.user_nacab).get(reverse('portal:espaco_editar', args=[esp.pk]), follow=True)
        self.assertContains(r, 'já foi enviado como evidência para a CAMF')
        _reg, erros = servico.preparar(self._dados(pautas='mudou'), self.nacab)
        self.assertTrue(any('chame a CAMF' in e for e in erros))

    def test_prazo_vencido_trava_mesmo_sem_envio(self):
        esp = self._criar()
        meta_prazo.objects.create(meta_padrao_monitoramento=self.meta_pad, n_entrega=1,
                                  data_prevista=datetime.date(2026, 10, 1))
        self._ficha(esp, n_entrega=1)
        self.assertEqual(catalogo_ati.motivo_trava(esp, hoje=datetime.date(2026, 10, 2)), catalogo_ati.MENSAGEM_TRAVA)
        self.assertIsNone(catalogo_ati.motivo_trava(esp, hoje=datetime.date(2026, 9, 30)))

    def test_espaco_sem_vinculo_nunca_trava(self):
        self.assertIsNone(catalogo_ati.motivo_trava(self._criar()))

    def test_camf_libera_e_a_liberacao_vale_uma_gravacao(self):
        esp = self._criar()
        self._ficha(esp, enviado_em=datetime.datetime(2026, 10, 5, 10, 0))
        r = self.entrar(self.user_nacab).post(reverse('portal:espaco_liberar', args=[esp.pk]))
        self.assertEqual(r.status_code, 404)                      # ATI não libera
        self.entrar(self.user_camf).post(reverse('portal:espaco_liberar', args=[esp.pk]))
        esp.refresh_from_db()
        self.assertIsNotNone(esp.edicao_liberada_em)
        r = self.entrar(self.user_nacab).post(reverse('portal:espaco_editar', args=[esp.pk]),
                                              self._dados(pautas='Corrigida com liberação'))
        self.assertRedirects(r, reverse('portal:espaco_ver', args=[esp.pk]))
        esp.refresh_from_db()
        self.assertEqual(esp.pauta, 'Corrigida com liberação')
        self.assertIsNone(esp.edicao_liberada_em)                 # consumida: volta a travar
        self.assertIsNotNone(catalogo_ati.motivo_trava(esp))

    def test_lista_mostra_botoes_e_travado(self):
        livre, preso = self._criar(), self._criar(id_externo='501')
        self._ficha(preso, enviado_em=datetime.datetime(2026, 10, 5, 10, 0))
        r = self.entrar(self.user_nacab).get(reverse('portal:espaco'))
        self.assertContains(r, reverse('portal:espaco_editar', args=[livre.pk]))
        self.assertNotContains(r, reverse('portal:espaco_editar', args=[preso.pk]))
        self.assertContains(r, 'Travado')
        self.assertNotContains(r, 'Liberar edição')
        r = self.entrar(self.user_camf).get(reverse('portal:espaco'))
        self.assertContains(r, reverse('portal:espaco_liberar', args=[preso.pk]))

    # ------------------------------------------------------------------ pendentes
    def test_resolver_pendente_liga_todos_e_o_catalogo(self):
        esp = self._criar(comunidade='Lagoinha (2), Nome Novo (5)')
        self._criar(id_externo='502', comunidade='Nome Novo (1)')
        alvo = comunidade.objects.create(nome='Nome Novo Oficial', municipio='Paraopeba')
        r = self.entrar(self.user_camf).post(reverse('portal:espaco_pendentes'), {
            'tipo': 'comunidade', 'inst': self.nacab.pk, 'nome': 'Nome Novo', 'alvo': alvo.pk})
        self.assertEqual(r.status_code, 302)
        self.assertFalse(espaco_participativo_comunidade.objects.filter(comunidade__isnull=True).exists())
        self.assertEqual(espaco_participativo_comunidade.objects.filter(comunidade=alvo).count(), 2)
        self.assertTrue(comunidade_instituicao.objects.filter(comunidade=alvo, instituicao=self.nacab).exists())
        # próximos envios casam sozinhos
        reg, _ = servico.preparar(self._dados(comunidade='Nome Novo Oficial (1)'), self.nacab)
        self.assertEqual(reg.comunidades[0][0], alvo)

    def test_pendentes_so_superusuario(self):
        r = self.entrar(self.user_nacab).get(reverse('portal:espaco_pendentes'))
        self.assertEqual(r.status_code, 404)
        r = self.entrar(self.user_camf).get(reverse('portal:espaco_pendentes'))
        self.assertEqual(r.status_code, 200)

    # ------------------------------------------------------------------ comando de carga
    def test_ligar_catalogo_relata_uso_cruzado_e_so_grava_com_flag(self):
        # Simula o estado ANTES da carga: espaço da NACAB usando a comunidade do Guaicuy (gravado
        # direto, como poderia ter acontecido quando o catálogo era único).
        esp = self._criar()
        espaco_participativo_comunidade.objects.create(espaco_participativo=esp, comunidade=self.com_guaicuy, num_pessoas=2)
        antes = comunidade_instituicao.objects.count()
        out = StringIO()
        call_command('ligar_catalogo_por_ati', stdout=out)
        texto = out.getvalue()
        self.assertIn('USO CRUZADO', texto)
        self.assertIn('Beira Rio (Pompéu)', texto)
        self.assertIn('nada foi gravado', texto)
        self.assertEqual(comunidade_instituicao.objects.count(), antes)
        call_command('ligar_catalogo_por_ati', '--gravar', stdout=StringIO())
        self.assertTrue(comunidade_instituicao.objects.filter(comunidade=self.outra, instituicao=self.nacab).exists())


class NomesComDiferencaDeDigitacao(CatalogoPorAti):
    """24/11/2026: a ADAI escreve travessão (–) e apóstrofo curvo (’); o catálogo tem - e '."""

    def setUp(self):
        for nome in ('Bervely - Seção 1', "N'zo Kissaba Kilembe Netos do Bate-Folhinha"):
            c = comunidade.objects.create(nome=nome, municipio='Igarapé')
            comunidade_instituicao.objects.create(comunidade=c, instituicao=self.nacab)

    def test_travessao_apostrofo_e_sem_traco_casam(self):
        for escrito in ('Bervely – Seção 1', 'Bervely Seção 1', 'bervely - seção 1',
                        'N’zo Kissaba Kilembe Netos do Bate–Folhinha',
                        "N'zo Kissaba Kilembe Netos do Bate Folhinha",
                        'Bervely Seção 1', 'Bervely Seção​ 1'):
            reg, _ = servico.preparar(self._dados(comunidade=f'{escrito} (2)'), self.nacab)
            self.assertIsNotNone(reg.comunidades[0][0], escrito)

    def test_acento_diferente_continua_pendente(self):
        reg, _ = servico.preparar(self._dados(comunidade='Bervely - Secao 1 (2)'), self.nacab)
        self.assertIsNone(reg.comunidades[0][0])

    def test_reconciliar_liga_pendente_antigo(self):
        esp = self._criar(comunidade='Lagoinha (1)')
        espaco_participativo_comunidade.objects.create(espaco_participativo=esp, comunidade=None,
                                                       nome_informado='Bervely – Seção 1', num_pessoas=3)
        out = StringIO()
        call_command('reconciliar_pendentes', stdout=out)
        self.assertIn('resolveria', out.getvalue())
        self.assertTrue(espaco_participativo_comunidade.objects.filter(comunidade__isnull=True).exists())
        call_command('reconciliar_pendentes', '--gravar', stdout=StringIO())
        self.assertFalse(espaco_participativo_comunidade.objects.filter(comunidade__isnull=True).exists())
