# -*- coding: utf-8 -*-
"""Frente A do finalístico — as telas de espaço participativo da ATI.

Reescrito em 08/10/2026: a planilha nova do João é a referência correta (decisão do Paulo) —
`plano`/`atividade` deixaram de ser exigidos no envio (viram texto livre, `plano_bruto`/
`atividade_bruta`) e só são vinculados depois, na Revisão da CAMF (automático por heurística ou
manual). A única coisa que ainda precisa bater com o catálogo pra saber de quem é o espaço é a
REGIÃO. Os testes cobrem: envio sem atividade cria pendente; região travada e checada contra a
instituição; "tudo ou nada" do upload; id no bloco da ATI; e `vincular_automaticamente()`.
"""
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from ati_camf.blocos import BLOCOS
from ati_camf.models import categoria_espaco_participativo
from ati_orc.models import atividade
from ati_acomp.models import (espaco_participativo, espaco_participativo_atividade,
                              espaco_participativo_comunidade,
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
            'regiao': 'R3', 'plano_bruto': 'Anexo I.1', 'atividade_bruta': 'MA04 - Assessoria',
            'categoria_atividade': 'Comissão', 'modalidade_atividade': 'presencial',
            'inicio': '2026-05-04T09:00', 'fim': '2026-05-04T12:00', 'municipio': 'Paraopeba',
            'n_participantes': '18', 'total_profissionais': '3',
            'pautas': 'Escuta das demandas',
            'encaminhamento_demandas': 'Agendar visita. Demanda de acesso à água.',
            'origem_demanda': 'Demanda de Atingidos',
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
        servico.criar(self.nacab, servico.preparar(self._dados_validos(), self.nacab)[0])
        r = self.entrar(self.user_guaicuy).get(reverse('portal:espaco'))
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, 'Paraopeba')

    def test_lista_mostra_pendente_de_vinculo(self):
        servico.criar(self.nacab, servico.preparar(
            self._dados_validos(atividade_bruta=''), self.nacab)[0])
        r = self.entrar(self.user_nacab).get(reverse('portal:espaco'))
        self.assertContains(r, 'Pendente de vínculo')

    # ------------------------------------------------------------------ manual
    def test_registro_manual_nasce_pendente_de_vinculo(self):
        """Desde 08/10/2026: a atividade NÃO é mais resolvida no envio — fica como texto bruto,
        pendente pra Revisão vincular depois (automático ou manual)."""
        r = self.entrar(self.user_nacab).post(reverse('portal:espaco_novo'), self._dados_validos())
        self.assertRedirects(r, reverse('portal:espaco'))
        esp = espaco_participativo.objects.get()
        self.assertIsNone(esp.atividade)
        self.assertEqual(esp.plano_bruto, 'Anexo I.1')
        self.assertEqual(esp.atividade_bruta, 'MA04 - Assessoria')
        self.assertEqual(esp.regiao_id, self.r3.id)
        self.assertEqual(esp.num_participantes, 18)
        self.assertEqual(espaco_participativo_comunidade.objects.filter(espaco_participativo=esp).count(), 2)
        self.assertEqual(espaco_participativo_profissional.objects.filter(espaco_participativo=esp).count(), 2)
        self.assertEqual(espaco_participativo_participante.objects.filter(espaco_participativo=esp).count(), 3)
        self.assertEqual(participante.objects.filter(instituicao=self.nacab).count(), 3)

    def test_registro_sem_plano_nem_atividade_tambem_grava(self):
        """O pedido explícito do Paulo: dá pra enviar SEM plano e SEM atividade nenhuma."""
        r = self.entrar(self.user_nacab).post(reverse('portal:espaco_novo'),
            self._dados_validos(plano_bruto='', atividade_bruta=''))
        self.assertRedirects(r, reverse('portal:espaco'))
        esp = espaco_participativo.objects.get()
        self.assertIsNone(esp.atividade)
        self.assertIsNone(esp.plano_bruto)
        self.assertIsNone(esp.atividade_bruta)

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

    def test_sem_regiao_recusado(self):
        r = self.entrar(self.user_nacab).post(reverse('portal:espaco_novo'),
                                              self._dados_validos(regiao=''))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Falta a região')
        self.assertEqual(espaco_participativo.objects.count(), 0)

    def test_regiao_de_outra_ati_recusada(self):
        """O Guaicuy não opera a R3 — mandar R3 é recusado mesmo a região existindo no catálogo."""
        r = self.entrar(self.user_guaicuy).post(reverse('portal:espaco_novo'),
                                                 self._dados_validos(regiao='R3'))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'não é vigente para a sua instituição')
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
        ruim = self._dados_validos(inicio='2026-05-05 09:00', fim='2026-05-05 12:00', regiao='NAO_EXISTE')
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

    # ------------------------------------------------------------------ "Novo Modelo Planilha
    # Espaços Participativos" (08/10/2026) — decisão do Paulo: a planilha do João é a referência
    # correta, o sistema é quem tinha divergências (ver demandas.md). Os ajustes abaixo não mudam
    # schema — só normalização em `espaco_servico.py`.

    def test_id_participantes_aceita_virgula(self):
        r = self.entrar(self.user_nacab).post(reverse('portal:espaco_novo'),
            self._dados_validos(id_participantes='15378,15359,14184'))
        self.assertRedirects(r, reverse('portal:espaco'))
        esp = espaco_participativo.objects.get()
        self.assertEqual(espaco_participativo_participante.objects.filter(espaco_participativo=esp).count(), 3)

    def test_id_participantes_ainda_aceita_ponto_e_virgula(self):
        r = self.entrar(self.user_nacab).post(reverse('portal:espaco_novo'),
            self._dados_validos(id_participantes='15378;15359;14184'))
        self.assertRedirects(r, reverse('portal:espaco'))
        esp = espaco_participativo.objects.get()
        self.assertEqual(espaco_participativo_participante.objects.filter(espaco_participativo=esp).count(), 3)

    def test_total_profissionais_derivado_da_equipe_quando_coluna_ausente(self):
        dados = self._dados_validos()
        del dados['total_profissionais']
        r = self.entrar(self.user_nacab).post(reverse('portal:espaco_novo'), dados)
        self.assertRedirects(r, reverse('portal:espaco'))
        esp = espaco_participativo.objects.get()
        self.assertEqual(esp.num_profissionais_ati, 3)  # Facilitador: 2 + Relatoria: 1

    def test_total_profissionais_informado_prevalece_sobre_a_soma(self):
        r = self.entrar(self.user_nacab).post(reverse('portal:espaco_novo'),
            self._dados_validos(total_profissionais='9'))
        self.assertRedirects(r, reverse('portal:espaco'))
        esp = espaco_participativo.objects.get()
        self.assertEqual(esp.num_profissionais_ati, 9)

    def test_data_com_fuso_horario_offset(self):
        r = self.entrar(self.user_nacab).post(reverse('portal:espaco_novo'), self._dados_validos(
            inicio='2026-05-04T09:00:00-03:00', fim='2026-05-04T12:00:00-03:00'))
        self.assertRedirects(r, reverse('portal:espaco'))
        esp = espaco_participativo.objects.get()
        self.assertEqual(esp.dt_inicio.hour, 9)

    def test_data_com_fuso_horario_utc_z_converte_para_horario_local(self):
        r = self.entrar(self.user_nacab).post(reverse('portal:espaco_novo'), self._dados_validos(
            inicio='2026-05-04T12:00:00Z', fim='2026-05-04T15:00:00Z'))
        self.assertRedirects(r, reverse('portal:espaco'))
        esp = espaco_participativo.objects.get()
        self.assertEqual(esp.dt_inicio.hour, 9)

    def test_data_sem_fuso_continua_funcionando(self):
        r = self.entrar(self.user_nacab).post(reverse('portal:espaco_novo'), self._dados_validos(
            inicio='2026-05-04 09:00', fim='2026-05-04 12:00'))
        self.assertRedirects(r, reverse('portal:espaco'))

    # ------------------------------------------------------------------ exemplos
    def test_exemplo_download(self):
        c = self.entrar(self.user_nacab)
        for formato in ('csv', 'xlsx'):
            r = c.get(reverse('portal:espaco_exemplo', args=[formato]))
            self.assertEqual(r.status_code, 200)
            self.assertIn('attachment', r['Content-Disposition'])


class VinculoAutomatico(CenarioPortal):
    """`espaco_servico.vincular_automaticamente()` — a heurística que a tela de Revisão aciona.
    Nunca roda sozinha no upload (decisão do Paulo, 08/10/2026)."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        from decimal import Decimal
        from ati_camf.models import plano
        # Dois planos na mesma região (Anexo I.1 + Participação Informada) — igual à maioria das
        # ATIs reais — pra testar de verdade a adivinhação do tipo pelo texto de `plano_bruto`.
        cls.plano_nacab_pi = plano.objects.create(
            instituicao=cls.nacab, nome='PI NACAB', tipo_plano='participacao_informada',
            valor_contratado=Decimal('0'), regiao=cls.r3)
        cls.atv_nacab = atividade.objects.create(
            plano=cls.plano_nacab, meta=cls.meta_nacab, regiao=cls.r3, codigo='MA04',
            descricao='Assessoria às comissões', dt_inicio='2026-05-01', dt_fim='2027-08-31',
            situacao_atividade=cls.situacao, classificacao_atividade=cls.classificacao)
        cls.atv2_nacab = atividade.objects.create(
            plano=cls.plano_nacab, meta=cls.meta_nacab, regiao=cls.r3, codigo='MA05',
            descricao='Comunicação', dt_inicio='2026-05-01', dt_fim='2027-08-31',
            situacao_atividade=cls.situacao, classificacao_atividade=cls.classificacao)
        cls.categoria = categoria_espaco_participativo.objects.create(nome='Comissão')

    def _dados(self, **extra):
        dados = {
            'regiao': 'R3', 'plano_bruto': 'Anexo I.1', 'atividade_bruta': 'MA04 - Assessoria',
            'categoria_atividade': 'Comissão', 'modalidade_atividade': 'presencial',
            'inicio': '2026-05-04T09:00', 'fim': '2026-05-04T12:00',
            'n_participantes': '18', 'total_profissionais': '3', 'pautas': 'Escuta',
        }
        dados.update(extra)
        return dados

    def _criar_pendente(self, **extra):
        registro, erros = servico.preparar(self._dados(**extra), self.nacab)
        self.assertEqual(erros, [])
        return servico.criar(self.nacab, registro)

    def test_vincula_pelo_codigo_e_tipo_de_plano(self):
        esp = self._criar_pendente()
        resultado = servico.vincular_automaticamente(esp)
        esp.refresh_from_db()
        self.assertTrue(resultado['atividade_vinculada'])
        self.assertEqual(esp.atividade_id, self.atv_nacab.id)
        self.assertIsNone(esp.plano_bruto)
        self.assertIsNone(esp.atividade_bruta)

    def test_plano_unico_na_regiao_nao_precisa_de_texto(self):
        """Se só houver UM plano na região (depois de tirar o PI que o setUp criou), o texto de
        `plano_bruto` nem precisa bater pra resolver — não tem ambiguidade a desfazer."""
        self.plano_nacab_pi.delete()
        esp = self._criar_pendente(plano_bruto='texto qualquer sem relação nenhuma')
        resultado = servico.vincular_automaticamente(esp)
        esp.refresh_from_db()
        self.assertTrue(resultado['atividade_vinculada'])
        self.assertEqual(esp.atividade_id, self.atv_nacab.id)

    def test_codigo_nao_encontrado_fica_pendente(self):
        esp = self._criar_pendente(atividade_bruta='MA99 - Não existe')
        resultado = servico.vincular_automaticamente(esp)
        esp.refresh_from_db()
        self.assertFalse(resultado['atividade_vinculada'])
        self.assertIsNone(esp.atividade)
        self.assertEqual(esp.atividade_bruta, 'MA99 - Não existe')  # preservado pra tentar de novo

    def test_sem_atividade_bruta_fica_pendente_sem_erro(self):
        esp = self._criar_pendente(atividade_bruta='')
        resultado = servico.vincular_automaticamente(esp)
        self.assertFalse(resultado['atividade_vinculada'])
        self.assertEqual(espaco_participativo.objects.filter(pk=esp.pk, atividade__isnull=True).count(), 1)

    def test_secundarias_vinculadas_junto(self):
        esp = self._criar_pendente(atividades_secundarias='MA05 - Comunicação')
        resultado = servico.vincular_automaticamente(esp)
        esp.refresh_from_db()
        self.assertEqual(resultado['secundarias_resolvidas'], 1)
        self.assertEqual(resultado['secundarias_total'], 1)
        self.assertIsNone(esp.atividades_secundarias_bruto)
        self.assertEqual(
            espaco_participativo_atividade.objects.filter(espaco_participativo=esp, atividade=self.atv2_nacab).count(), 1)

    def test_secundaria_nao_encontrada_permanece_no_bruto(self):
        esp = self._criar_pendente(atividades_secundarias='MA05 - Comunicação;MA77 - Inexistente')
        resultado = servico.vincular_automaticamente(esp)
        esp.refresh_from_db()
        self.assertEqual(resultado['secundarias_resolvidas'], 1)
        self.assertEqual(resultado['secundarias_total'], 2)
        self.assertIn('MA77', esp.atividades_secundarias_bruto)
        self.assertNotIn('MA05', esp.atividades_secundarias_bruto)
