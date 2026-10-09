# -*- coding: utf-8 -*-
"""Revisão de vínculo do espaço participativo (CAMF) — 08/10/2026 (ver demandas.md).

Cobre: só `is_staff` acessa; a lista só mostra pendente (`atividade=None`); "vincular
automaticamente" resolve quando o texto bate e não falha quando não bate; vínculo manual funciona
mesmo quando a automática não resolve nada.
"""
from django.urls import reverse

from ati_camf.models import categoria_espaco_participativo
from ati_acomp.models import espaco_participativo, espaco_participativo_atividade
from ati_orc.models import atividade

from .base import CenarioPortal
from portal import espaco_servico as servico


class RevisaoEspaco(CenarioPortal):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.atv_nacab = atividade.objects.create(
            plano=cls.plano_nacab, meta=cls.meta_nacab, regiao=cls.r3, codigo='MA04',
            descricao='Assessoria às comissões', dt_inicio='2026-05-01', dt_fim='2027-08-31',
            situacao_atividade=cls.situacao, classificacao_atividade=cls.classificacao)
        cls.categoria = categoria_espaco_participativo.objects.create(nome='Comissão')

    def _pendente(self, **extra):
        dados = {
            'regiao': 'R3', 'plano_bruto': 'Anexo I.1', 'atividade_bruta': 'MA04 - Assessoria',
            'categoria_atividade': 'Comissão', 'modalidade_atividade': 'presencial',
            'inicio': '2026-05-04T09:00', 'fim': '2026-05-04T12:00',
            'n_participantes': '18', 'total_profissionais': '3', 'pautas': 'Escuta',
        }
        dados.update(extra)
        registro, erros = servico.preparar(dados, self.nacab)
        self.assertEqual(erros, [])
        return servico.criar(self.nacab, registro)

    def test_ati_recebe_404(self):
        esp = self._pendente()
        c = self.entrar(self.user_nacab)
        self.assertEqual(c.get(reverse('portal:revisao_espaco')).status_code, 404)
        self.assertEqual(c.get(reverse('portal:revisao_espaco_detalhe', args=[esp.pk])).status_code, 404)

    def test_lista_so_mostra_pendente(self):
        pendente = self._pendente()
        vinculado = self._pendente(atividade_bruta='')
        vinculado.atividade = self.atv_nacab
        vinculado.save()
        r = self.entrar(self.user_camf).get(reverse('portal:revisao_espaco'))
        self.assertEqual(r.context['total'], 1)
        self.assertContains(r, 'Anexo I.1')

    def test_vincular_automaticamente_resolve(self):
        esp = self._pendente()
        r = self.entrar(self.user_camf).post(
            reverse('portal:revisao_espaco_detalhe', args=[esp.pk]), {'acao': 'auto'})
        self.assertRedirects(r, reverse('portal:revisao_espaco_detalhe', args=[esp.pk]))
        esp.refresh_from_db()
        self.assertEqual(esp.atividade_id, self.atv_nacab.id)

    def test_vincular_automaticamente_nao_falha_quando_nao_resolve(self):
        esp = self._pendente(atividade_bruta='MA99 - Não existe')
        r = self.entrar(self.user_camf).post(
            reverse('portal:revisao_espaco_detalhe', args=[esp.pk]), {'acao': 'auto'})
        self.assertEqual(r.status_code, 302)
        esp.refresh_from_db()
        self.assertIsNone(esp.atividade)

    def test_vinculo_manual(self):
        esp = self._pendente(atividade_bruta='texto que não casa com nada')
        r = self.entrar(self.user_camf).post(
            reverse('portal:revisao_espaco_detalhe', args=[esp.pk]),
            {'acao': 'manual', 'atividade': self.atv_nacab.id})
        self.assertRedirects(r, reverse('portal:revisao_espaco'))
        esp.refresh_from_db()
        self.assertEqual(esp.atividade_id, self.atv_nacab.id)
        self.assertIsNone(esp.atividade_bruta)

    def test_vinculo_manual_de_outra_instituicao_e_ignorado(self):
        """Uma atividade da NACAB não pode ser vinculada a um espaço do Guaicuy por essa tela."""
        esp_guaicuy = servico.criar(self.guaicuy, servico.preparar({
            'regiao': 'R4', 'categoria_atividade': 'Comissão', 'modalidade_atividade': 'presencial',
            'inicio': '2026-05-04T09:00', 'fim': '2026-05-04T12:00',
            'n_participantes': '5', 'total_profissionais': '1', 'pautas': 'x',
        }, self.guaicuy)[0])
        r = self.entrar(self.user_camf).post(
            reverse('portal:revisao_espaco_detalhe', args=[esp_guaicuy.pk]),
            {'acao': 'manual', 'atividade': self.atv_nacab.id})
        esp_guaicuy.refresh_from_db()
        self.assertIsNone(esp_guaicuy.atividade)
