# -*- coding: utf-8 -*-
"""Frente A do finalístico — as telas de espaço participativo da ATI.

O cenário base (CenarioPortal) tem NACAB (bloco 2, região R3) e Guaicuy. Aqui acrescento o que o
espaço participativo precisa: uma atividade com código, o catálogo de categoria e duas comunidades.
Os testes cobrem a regra que mais importa — região travada pela conta, id no bloco da ATI, e o
"tudo ou nada" do upload — e que a mesma normalização do comando serve à tela.
"""
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from ati_camf.blocos import BLOCOS
from ati_camf.models import categoria_espaco_participativo
from ati_orc.models import atividade
from ati_acomp.models import (espaco_participativo, espaco_participativo_comunidade,
                              espaco_participativo_participante, espaco_participativo_profissional,
                              participante)
from camf.models import comunidade

from .base import CenarioPortal
from portal import espaco_servico as servico

BLOCO_NACAB = BLOCOS['NACAB']


class EspacoParticipativo(CenarioPortal):

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.atv_nacab = atividade.objects.create(
            plano=cls.plano_nacab, meta=cls.meta_nacab, regiao=cls.r3, codigo='MA04',
            descricao='Assessoria às comissões', dt_inicio='2026-05-01', dt_fim='2027-08-31',
            situacao_atividade=cls.situacao, classificacao_atividade=cls.classificacao)
        cls.categoria = categoria_espaco_participativo.objects.create(nome='Comissão')
        cls.com1 = comunidade.objects.create(nome='Shopping da Minhoca')
        cls.com2 = comunidade.objects.create(nome='Lagoinha e Adjacências')

    def _dados_validos(self, **extra):
        dados = {
            'codigo_atividade': 'MA04', 'categoria_atividade': 'Comissão',
            'modalidade_atividade': 'presencial', 'inicio': '2026-05-04T09:00',
            'fim': '2026-05-04T12:00', 'municipio': 'Paraopeba',
            'n_participantes': '18', 'total_profissionais': '3',
            'pautas': 'Escuta das demandas', 'encaminhamentos': 'Agendar visita',
            'demandas': 'Acesso à água', 'origem_demanda': 'Demanda de Atingidos',
            'comunidade': 'Shopping da Minhoca: 12;Lagoinha e Adjacências: 6',
            'equipe_executora': 'Facilitador: 2;Relatoria: 1',
            'id_participantes': '15378;15359;14184',
            'atividades_secundarias': '', 'observacao': '',
        }
        dados.update(extra)
        return dados

    # ------------------------------------------------------------------ lista
    def test_lista_abre_para_ati(self):
        r = self.entrar(self.user_nacab).get(reverse('portal:espaco'))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Espaços participativos')

    def test_lista_so_mostra_da_propria_ati(self):
        servico.criar(self.nacab, servico.preparar(
            self._dados_validos(), self.nacab, *servico.indice_atividades(self.nacab))[0])
        r = self.entrar(self.user_guaicuy).get(reverse('portal:espaco'))
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, 'MA04')

    # ------------------------------------------------------------------ manual
    def test_registro_manual_cria_pai_e_filhas(self):
        r = self.entrar(self.user_nacab).post(reverse('portal:espaco_novo'), self._dados_validos())
        self.assertRedirects(r, reverse('portal:espaco'))
        esp = espaco_participativo.objects.get()
        self.assertEqual(esp.atividade_id, self.atv_nacab.id)
        self.assertEqual(esp.regiao_id, self.r3.id)  # região travada pela atividade
        self.assertEqual(esp.num_participantes, 18)
        self.assertEqual(espaco_participativo_comunidade.objects.filter(espaco_participativo=esp).count(), 2)
        self.assertEqual(espaco_participativo_profissional.objects.filter(espaco_participativo=esp).count(), 2)
        self.assertEqual(espaco_participativo_participante.objects.filter(espaco_participativo=esp).count(), 3)
        self.assertEqual(participante.objects.filter(instituicao=self.nacab).count(), 3)

    def test_id_do_espaco_sai_no_bloco_da_ati(self):
        self.entrar(self.user_nacab).post(reverse('portal:espaco_novo'), self._dados_validos())
        esp = espaco_participativo.objects.get()
        self.assertTrue(BLOCO_NACAB * 1_000_000 < esp.pk < (BLOCO_NACAB + 1) * 1_000_000)

    def test_manual_sem_pauta_nao_grava(self):
        r = self.entrar(self.user_nacab).post(reverse('portal:espaco_novo'),
                                              self._dados_validos(pautas=''))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'pauta é obrigatória')
        self.assertEqual(espaco_participativo.objects.count(), 0)

    def test_atividade_de_outra_ati_recusada(self):
        # o Guaicuy não tem a atividade MA04; o código não casa com nenhuma atividade dele
        r = self.entrar(self.user_guaicuy).post(reverse('portal:espaco_novo'), self._dados_validos())
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'não corresponde a nenhuma atividade')
        self.assertEqual(espaco_participativo.objects.count(), 0)

    def test_comunidade_fora_do_catalogo_recusada(self):
        r = self.entrar(self.user_nacab).post(
            reverse('portal:espaco_novo'),
            self._dados_validos(comunidade='Comunidade Inexistente: 3'))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'fora do catálogo')
        self.assertEqual(espaco_participativo.objects.count(), 0)

    # ------------------------------------------------------------------ upload
    def _csv(self, linhas):
        cab = ','.join(servico.COLUNAS)
        corpo = '\n'.join(
            ','.join('"' + str(l.get(c, '')).replace('"', '""') + '"' for c in servico.COLUNAS)
            for l in linhas)
        return SimpleUploadedFile('espacos.csv', (cab + '\n' + corpo).encode('utf-8'), 'text/csv')

    def test_upload_csv_cria(self):
        linha = self._dados_validos(inicio='2026-05-04 09:00', fim='2026-05-04 12:00')
        r = self.entrar(self.user_nacab).post(reverse('portal:espaco_upload'),
                                              {'arquivo': self._csv([linha])})
        self.assertRedirects(r, reverse('portal:espaco'))
        self.assertEqual(espaco_participativo.objects.count(), 1)

    def test_upload_tudo_ou_nada(self):
        boa = self._dados_validos(inicio='2026-05-04 09:00', fim='2026-05-04 12:00')
        ruim = self._dados_validos(inicio='2026-05-05 09:00', fim='2026-05-05 12:00',
                                   codigo_atividade='NAO_EXISTE')
        r = self.entrar(self.user_nacab).post(reverse('portal:espaco_upload'),
                                              {'arquivo': self._csv([boa, ruim])})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Linha 2')
        self.assertEqual(espaco_participativo.objects.count(), 0)  # nem a linha boa entrou

    # ------------------------------------------------------------------ CAMF
    def test_camf_nao_registra_mas_ve_a_lista(self):
        c = self.entrar(self.user_camf)
        self.assertEqual(c.get(reverse('portal:espaco')).status_code, 200)
        self.assertRedirects(c.post(reverse('portal:espaco_novo'), self._dados_validos()),
                             reverse('portal:espaco'))
        self.assertEqual(espaco_participativo.objects.count(), 0)

    # ------------------------------------------------------------------ exemplos
    def test_exemplo_download(self):
        c = self.entrar(self.user_nacab)
        for formato in ('csv', 'xlsx'):
            r = c.get(reverse('portal:espaco_exemplo', args=[formato]))
            self.assertEqual(r.status_code, 200)
            self.assertIn('attachment', r['Content-Disposition'])
