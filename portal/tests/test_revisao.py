# -*- coding: utf-8 -*-
"""Módulo de Revisão (CAMF), Fase 1 — 08/10/2026 (ver demandas.md).

Cobre: só `is_staff` acessa; a lista só mostra relatório ENVIADO (rascunho fica de fora); a CAMF
visualiza evidência de qualquer ATI; marcar "incompleto" zera `enviado_em` e reabre a edição pra
ATI; marcar "validado" mantém a trava.
"""
from datetime import date, timedelta

from django.urls import reverse

from ati_acomp.models import espaco_participativo
from camf.models import (meta_prazo, registro_entrega, registro_entrega_espaco,
                         registro_entrega_evidencia, registro_entrega_historico)

from .test_relatorio import MonitoramentoBase


class AcessoRevisao(MonitoramentoBase):
    def _registro_enviado(self, **extra):
        from django.utils import timezone
        # Fase 5, item A (15/10/2026): só meta Concluída entra como "Pendente de veredito" — a
        # revisão de nota desta classe de testes pressupõe isso; quem quiser testar o caso "Em
        # andamento"/alerta passa situacao_execucao explicitamente.
        extra.setdefault('situacao_execucao', 'concluida')
        return registro_entrega.objects.create(
            id_externo='rev1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', enviado_em=timezone.now(), **extra)

    def test_ati_recebe_404_na_lista_e_no_detalhe(self):
        reg = self._registro_enviado()
        c = self.entrar(self.user_nacab)
        self.assertEqual(c.get(reverse('portal:revisao')).status_code, 404)
        self.assertEqual(c.get(reverse('portal:revisao_detalhe', args=[reg.pk])).status_code, 404)

    def test_camf_ve_apenas_enviados_na_lista(self):
        enviado = self._registro_enviado()
        rascunho = registro_entrega.objects.create(
            id_externo='rev2', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r4, periodo_avaliatorio='2026-09')  # sem enviado_em
        r = self.entrar(self.user_camf).get(reverse('portal:revisao'))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, enviado.meta_padrao_monitoramento.codigo)
        self.assertEqual(r.context['total_pendentes'], 1)

    def test_camf_ve_detalhe_e_evidencia_de_qualquer_ati(self):
        reg = self._registro_enviado()
        registro_entrega_evidencia.objects.create(
            registro_entrega=reg, tipo='criterio', criterio_qualidade_meta=self.criterio,
            arquivo='atis/monitoramento/teste.pdf', descricao='Lista de presença')
        r = self.entrar(self.user_camf).get(reverse('portal:revisao_detalhe', args=[reg.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Lista de presença')

    def test_marcar_incompleto_so_salva_rascunho_nao_devolve(self):
        """Fase 5, item C (redesenho 15/10/2026): a Avaliação da Meta só salva o veredito como
        sugestão/rascunho — não zera `enviado_em` mais. A devolução de fato é exclusiva do
        Consolidado Trimestral (ver ConsolidadoTrimestral, test_devolver_...)."""
        reg = self._registro_enviado()
        r = self.entrar(self.user_camf).post(reverse('portal:revisao_detalhe', args=[reg.pk]), {
            'status': 'incompleto', 'comentario': 'falta a lista de presença'})
        self.assertRedirects(r, reverse('portal:revisao_detalhe', args=[reg.pk]))
        reg.refresh_from_db()
        self.assertIsNotNone(reg.enviado_em)  # não devolveu — continua travado pra ATI
        self.assertIsNone(reg.complementacao_prazo)
        self.assertEqual(reg.status, 'incompleto')
        self.assertEqual(reg.comentario, 'falta a lista de presença')
        # Fase 5, item F (16/10/2026): salvar na Avaliação da Meta é sempre "rascunho" agora
        # ('revisao_rascunho') — 'revisado' fica reservado pra devolução de fato (Consolidado).
        hist = registro_entrega_historico.objects.get(registro_entrega=reg, tipo_evento='revisao_rascunho')
        self.assertEqual(hist.usuario, self.user_camf)
        self.assertEqual(hist.status_anterior, 'pendente')
        self.assertEqual(hist.status_novo, 'incompleto')
        self.assertEqual(hist.comentario, 'falta a lista de presença')
        # a ATI continua sem poder editar — a trava é só por `enviado_em`, intocado aqui
        r2 = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertNotContains(r2, 'Salvar rascunho')

    def test_marcar_validado_mantem_travado(self):
        reg = self._registro_enviado()
        r = self.entrar(self.user_camf).post(reverse('portal:revisao_detalhe', args=[reg.pk]), {
            'status': 'validado', 'comentario': ''})
        self.assertRedirects(r, reverse('portal:revisao_detalhe', args=[reg.pk]))
        reg.refresh_from_db()
        self.assertIsNotNone(reg.enviado_em)
        self.assertEqual(reg.status, 'validado')

    def test_status_invalido_recusado(self):
        reg = self._registro_enviado()
        r = self.entrar(self.user_camf).post(reverse('portal:revisao_detalhe', args=[reg.pk]), {
            'status': 'cancelado', 'comentario': ''})
        reg.refresh_from_db()
        self.assertEqual(reg.status, 'pendente')  # não mudou — 'cancelado' não é veredito escolhível
        self.assertFalse(registro_entrega_historico.objects.filter(registro_entrega=reg).exists())

    def test_detalhe_mostra_linha_do_tempo(self):
        reg = self._registro_enviado()
        registro_entrega_historico.objects.create(
            registro_entrega=reg, tipo_evento='criado', usuario=self.user_nacab)
        r = self.entrar(self.user_camf).get(reverse('portal:revisao_detalhe', args=[reg.pk]))
        self.assertContains(r, 'Criado')
        self.assertContains(r, 'user.nacab')

    def test_rascunho_nao_envolvido_404_no_detalhe(self):
        """Um registro sem `enviado_em` não aparece nem por URL direta — a revisão é só do que foi
        de fato enviado, não de rascunho em andamento."""
        rascunho = registro_entrega.objects.create(
            id_externo='rev3', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-10')
        r = self.entrar(self.user_camf).get(reverse('portal:revisao_detalhe', args=[rascunho.pk]))
        self.assertEqual(r.status_code, 404)


class EdicaoOtimistaRascunho(MonitoramentoBase):
    """Fase 5, item F (16/10/2026): rascunho colaborativo com edição otimista — qualquer analista
    CAMF edita o rascunho de qualquer outro, mas se dois salvam em sequência, o segundo recebe
    aviso de conflito em vez de sobrescrever silenciosamente. Usa `dt_atualizacao` (já existe,
    auto_now) como token de versão, sem schema novo."""

    def _registro_enviado(self, **extra):
        from django.utils import timezone
        return registro_entrega.objects.create(
            id_externo='otim1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', enviado_em=timezone.now(),
            situacao_execucao='concluida', **extra)

    def test_pagina_traz_token_da_versao_atual(self):
        reg = self._registro_enviado()
        r = self.entrar(self.user_camf).get(reverse('portal:revisao_detalhe', args=[reg.pk]))
        self.assertContains(r, f'value="{reg.dt_atualizacao.isoformat()}"')

    def test_salvar_com_token_correto_funciona(self):
        reg = self._registro_enviado()
        c = self.entrar(self.user_camf)
        r = c.post(reverse('portal:revisao_detalhe', args=[reg.pk]), {
            'status': 'validado', 'comentario': '',
            'dt_atualizacao_esperada': reg.dt_atualizacao.isoformat()})
        reg.refresh_from_db()
        self.assertEqual(reg.status, 'validado')

    def test_salvar_com_token_desatualizado_nao_sobrescreve(self):
        """Simula dois analistas: Maria carrega a página (token antigo), João salva primeiro
        (reg muda), Maria tenta salvar com o token antigo — não deve sobrescrever."""
        reg = self._registro_enviado()
        token_da_maria = reg.dt_atualizacao.isoformat()
        c = self.entrar(self.user_camf)
        # João salva primeiro — reg.dt_atualizacao avança.
        c.post(reverse('portal:revisao_detalhe', args=[reg.pk]), {
            'status': 'validado', 'comentario': 'ok, tudo certo',
            'dt_atualizacao_esperada': token_da_maria})
        reg.refresh_from_db()
        self.assertEqual(reg.comentario, 'ok, tudo certo')

        # Maria tenta salvar com o token antigo (desatualizado).
        r = c.post(reverse('portal:revisao_detalhe', args=[reg.pk]), {
            'status': 'rejeitado', 'comentario': 'na verdade está errado',
            'dt_atualizacao_esperada': token_da_maria})
        self.assertRedirects(r, reverse('portal:revisao_detalhe', args=[reg.pk]))
        reg.refresh_from_db()
        # Não sobrescreveu — continua com o que o João salvou.
        self.assertEqual(reg.status, 'validado')
        self.assertEqual(reg.comentario, 'ok, tudo certo')
        hist_count = registro_entrega_historico.objects.filter(
            registro_entrega=reg, tipo_evento='revisao_rascunho').count()
        self.assertEqual(hist_count, 1)  # só o save do João gerou histórico

    def test_sem_token_no_post_nao_bloqueia(self):
        """Compatibilidade: um POST sem o campo (ex. chamada direta) não é tratado como conflito —
        só bloqueia quando o token enviado DIVERGE do atual."""
        reg = self._registro_enviado()
        r = self.entrar(self.user_camf).post(reverse('portal:revisao_detalhe', args=[reg.pk]), {
            'status': 'validado', 'comentario': ''})
        reg.refresh_from_db()
        self.assertEqual(reg.status, 'validado')


class FilaSeparadaPorSituacao(MonitoramentoBase):
    """Fase 5, item A (redesenho 15/10/2026): só meta Concluída entra como "Pendente de veredito"
    — "Em andamento"/"Não iniciada" cai na aba "Alertas de acompanhamento" (quando marcou o campo),
    que é pedido de apoio, não revisão de nota."""

    def _registro_em_andamento_com_alerta(self, **extra):
        from django.utils import timezone
        return registro_entrega.objects.create(
            id_externo='alerta1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', enviado_em=timezone.now(),
            situacao_execucao='em_andamento', necessita_acomp_camf=True,
            acomp_camf_descricao='precisamos de orientação', **extra)

    def test_em_andamento_nao_entra_em_pendentes_entra_em_alertas(self):
        reg = self._registro_em_andamento_com_alerta()
        c = self.entrar(self.user_camf)
        r_pend = c.get(reverse('portal:revisao'), {'aba': 'pendentes'})
        self.assertEqual(r_pend.context['total_pendentes'], 0)
        r_alert = c.get(reverse('portal:revisao'), {'aba': 'alertas'})
        self.assertEqual(r_alert.context['total_alertas'], 1)
        self.assertContains(r_alert, 'precisamos de orientação')

    def test_detalhe_de_meta_nao_concluida_redireciona_pra_alertas(self):
        reg = self._registro_em_andamento_com_alerta()
        r = self.entrar(self.user_camf).get(reverse('portal:revisao_detalhe', args=[reg.pk]))
        self.assertRedirects(r, reverse('portal:revisao') + '?aba=alertas')

    def test_responder_acompanhamento_grava_e_tira_da_contagem_aberta(self):
        reg = self._registro_em_andamento_com_alerta()
        c = self.entrar(self.user_camf)
        r = c.post(reverse('portal:revisao_responder_acomp', args=[reg.pk]),
                   {'resposta_acomp_camf': 'Vamos conversar na próxima reunião.'})
        self.assertRedirects(r, reverse('portal:revisao') + '?aba=alertas')
        reg.refresh_from_db()
        self.assertEqual(reg.resposta_acomp_camf, 'Vamos conversar na próxima reunião.')
        self.assertEqual(reg.resposta_acomp_por, self.user_camf)
        self.assertIsNotNone(reg.dt_resposta_acomp_camf)
        hist = registro_entrega_historico.objects.get(registro_entrega=reg, tipo_evento='resposta_acomp')
        self.assertEqual(hist.usuario, self.user_camf)
        r_alert = c.get(reverse('portal:revisao'), {'aba': 'alertas'})
        self.assertEqual(r_alert.context['alertas_abertos'], 0)  # respondido não soma mais
        self.assertEqual(r_alert.context['total_alertas'], 1)    # mas continua listado

        # A ATI vê a resposta no painel "Contexto da Entrega" ao abrir o registro.
        r_ati = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertContains(r_ati, 'Vamos conversar na próxima reunião.')

    def test_ati_recebe_404_ao_tentar_responder(self):
        reg = self._registro_em_andamento_com_alerta()
        r = self.entrar(self.user_nacab).post(
            reverse('portal:revisao_responder_acomp', args=[reg.pk]), {'resposta_acomp_camf': 'x'})
        self.assertEqual(r.status_code, 404)


class PaginaSplitRegistroEAvaliacao(MonitoramentoBase):
    """Fase 5, item B (redesenho 15/10/2026): "Avaliação da Meta" (ação da CAMF) e "Registro da
    ATI" (leitura da narrativa) são páginas distintas que se linkam — a primeira não mostra
    narrativa, a segunda não mostra nota/evidência."""

    def _registro_concluido(self, **extra):
        from django.utils import timezone
        return registro_entrega.objects.create(
            id_externo='split1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', enviado_em=timezone.now(),
            situacao_execucao='concluida', dt_entrega='2026-09-29',
            metodologia='Reunião de prestação de contas realizada no prazo.', **extra)

    def test_individual_mostra_narrativa_e_espacos_do_mes_sem_nota(self):
        reg = self._registro_concluido()
        r = self.entrar(self.user_camf).get(reverse('portal:revisao_individual', args=[reg.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Reunião de prestação de contas realizada no prazo.')
        self.assertNotContains(r, 'Nota de prazo')  # nota só na Avaliação da Meta

    def test_avaliacao_nao_mostra_narrativa_direto_so_link(self):
        reg = self._registro_concluido()
        r = self.entrar(self.user_camf).get(reverse('portal:revisao_detalhe', args=[reg.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, 'Reunião de prestação de contas realizada no prazo.')
        self.assertContains(r, 'Registro da ATI')

    def test_individual_mostra_mes_anterior_quando_existe(self):
        from django.utils import timezone
        anterior = registro_entrega.objects.create(
            id_externo='split0', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-08', enviado_em=timezone.now(),
            situacao_execucao='em_andamento', metodologia='Reunião marcada pra 29/08, remarcada.')
        reg = self._registro_concluido()
        r = self.entrar(self.user_camf).get(reverse('portal:revisao_individual', args=[reg.pk]))
        self.assertContains(r, '2026-08')
        self.assertContains(r, 'Reunião marcada pra 29/08')

    def test_avaliacao_soma_espacos_do_trimestre_nao_so_do_mes(self):
        categoria = self.categoria
        esp_set = espaco_participativo.objects.create(
            atividade=self.atv, categoria_espaco_participativo=categoria, modalidade='presencial',
            regiao=self.r3, dt_inicio='2026-09-12 09:00', dt_fim='2026-09-12 12:00',
            num_participantes=9, num_profissionais_ati=2, pauta='1ª tentativa, sem quórum')
        reg = self._registro_concluido()
        registro_entrega_espaco.objects.create(registro_entrega=reg, espaco_participativo=esp_set)
        r = self.entrar(self.user_camf).get(reverse('portal:revisao_detalhe', args=[reg.pk]))
        self.assertContains(r, 'Trimestre de 2026')
        self.assertContains(r, 'Total de participantes somado')
        self.assertContains(r, '<strong>9</strong>')


class ConsolidadoTrimestral(MonitoramentoBase):
    """Fase 5, item G (15/10/2026), primeira etapa — a devolução em lote com prazo de
    complementação, construída ANTES de tirar a devolução direta da Avaliação da Meta (ordem
    pedida pelo João: Consolidado primeiro, trocar depois)."""

    def setUp(self):
        super().setUp()
        # 3º Trimestre de 2026 (padrao) precisa existir no catálogo de datas pra aparecer no
        # seletor de trimestres (`meses_disponiveis` deriva do que existe de fato).
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-09-15')

    def _registro(self, **extra):
        from django.utils import timezone
        defaults = dict(
            id_externo='cons1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', enviado_em=timezone.now(),
            situacao_execucao='concluida')
        defaults.update(extra)
        return registro_entrega.objects.create(**defaults)

    def test_ati_recebe_404(self):
        r = self.entrar(self.user_nacab).get(reverse('portal:revisao_consolidado'))
        self.assertEqual(r.status_code, 404)

    def test_lista_aguardando_devolucao(self):
        self._registro(status='incompleto', nota_item=5)
        r = self.entrar(self.user_camf).get(
            reverse('portal:revisao_consolidado'), {'regiao': self.r3.id, 'periodo': '3º Trimestre de 2026'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.context['aguardando']), 1)

    def test_validado_nao_aparece_em_aguardando(self):
        self._registro(status='validado', nota_item=8)
        r = self.entrar(self.user_camf).get(
            reverse('portal:revisao_consolidado'), {'regiao': self.r3.id, 'periodo': '3º Trimestre de 2026'})
        self.assertEqual(len(r.context['aguardando']), 0)

    def test_devolver_grava_prazo_e_zera_enviado_em(self):
        reg = self._registro(status='incompleto', nota_item=5)
        c = self.entrar(self.user_camf)
        r = c.post(reverse('portal:revisao_consolidado'), {
            'regiao': self.r3.id, 'periodo': '3º Trimestre de 2026',
            'devolver': [str(reg.pk)], f'prazo_{reg.pk}': '10'})
        self.assertRedirects(
            r, f"{reverse('portal:revisao_consolidado')}?regiao={self.r3.id}&periodo=3º Trimestre de 2026")
        reg.refresh_from_db()
        self.assertIsNone(reg.enviado_em)
        self.assertIsNotNone(reg.complementacao_prazo)
        from camf import catalogo_datas as cat
        hoje = timezone_localdate()
        limite = cat.somar_dias_uteis(date(2026, 9, 30), 15)
        self.assertEqual(reg.complementacao_prazo, min(hoje + timedelta(days=10), limite))

    def test_prazo_nunca_passa_do_limite_legal(self):
        """30 dias a partir de hoje passaria do limite de 15 dias úteis após o fim do trimestre
        revisado (30/09/2026) — tem que ficar cortado nesse limite, não nos 30 dias pedidos."""
        reg = self._registro(status='rejeitado', nota_item=3)
        c = self.entrar(self.user_camf)
        c.post(reverse('portal:revisao_consolidado'), {
            'regiao': self.r3.id, 'periodo': '3º Trimestre de 2026',
            'devolver': [str(reg.pk)], f'prazo_{reg.pk}': '30'})
        reg.refresh_from_db()
        from camf import catalogo_datas as cat
        limite = cat.somar_dias_uteis(date(2026, 9, 30), 15)
        self.assertEqual(reg.complementacao_prazo, limite)

    def test_ja_devolvida_nao_aparece_mais_em_aguardando(self):
        reg = self._registro(status='incompleto', nota_item=5, complementacao_prazo='2026-10-20')
        r = self.entrar(self.user_camf).get(
            reverse('portal:revisao_consolidado'), {'regiao': self.r3.id, 'periodo': '3º Trimestre de 2026'})
        self.assertEqual(len(r.context['aguardando']), 0)

    def test_notas_do_trimestre_lista_concluidas_e_calcula_resultado(self):
        self._registro(status='validado', nota_item='8.00')
        r = self.entrar(self.user_camf).get(
            reverse('portal:revisao_consolidado'), {'regiao': self.r3.id, 'periodo': '3º Trimestre de 2026'})
        blocos = {b['rotulo']: b for b in r.context['blocos_view']}
        self.assertEqual(len(blocos['Anexo I.1']['linhas']), 1)
        self.assertEqual(blocos['Anexo I.1']['resultado'], 8)


def timezone_localdate():
    from django.utils import timezone
    return timezone.now().date()


class RelatorioMensal(MonitoramentoBase):
    """Fase 5, item F2 (16/10/2026) — aba "Relatório Mensal" (1ª aba): lista ATI × mês, abre a
    subpágina "Relatório do Mês" reaproveitando a mesma ficha de meta do "Registro da ATI"."""

    def _registro(self, **extra):
        from django.utils import timezone
        defaults = dict(
            id_externo='fm1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', enviado_em=timezone.now(),
            metodologia='Reunião realizada dentro do prazo.')
        defaults.update(extra)
        return registro_entrega.objects.create(**defaults)

    def test_aba_geral_e_padrao_e_lista_ati_mes(self):
        self._registro(situacao_execucao='concluida')
        r = self.entrar(self.user_camf).get(reverse('portal:revisao'))
        self.assertEqual(r.context['aba'], 'geral')
        self.assertEqual(len(r.context['relatorios_mensais']), 1)
        grupo = r.context['relatorios_mensais'][0]
        self.assertEqual(grupo['inst'], self.nacab)
        self.assertEqual(grupo['periodo'], '2026-09')
        self.assertEqual(grupo['qtd'], 1)
        self.assertContains(r, 'NACAB')

    def test_relatorio_mes_mostra_quadro_resumo_e_ficha(self):
        reg = self._registro(situacao_execucao='concluida', status='validado')
        r = self.entrar(self.user_camf).get(
            reverse('portal:revisao_relatorio_mes', args=[self.nacab.id, '2026-09']))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Quadro Resumo')
        self.assertContains(r, 'Reunião realizada dentro do prazo.')  # ficha completa, inline
        self.assertContains(r, 'Validado')

    def test_relatorio_mes_inclui_nao_concluida_como_nao_aplicavel(self):
        self._registro(situacao_execucao='em_andamento', id_externo='fm2')
        r = self.entrar(self.user_camf).get(
            reverse('portal:revisao_relatorio_mes', args=[self.nacab.id, '2026-09']))
        self.assertContains(r, 'Não aplicável')

    def test_relatorio_mes_sem_registros_404(self):
        r = self.entrar(self.user_camf).get(
            reverse('portal:revisao_relatorio_mes', args=[self.nacab.id, '2026-12']))
        self.assertEqual(r.status_code, 404)

    def test_ati_recebe_404_no_relatorio_mes(self):
        self._registro(situacao_execucao='concluida')
        r = self.entrar(self.user_nacab).get(
            reverse('portal:revisao_relatorio_mes', args=[self.nacab.id, '2026-09']))
        self.assertEqual(r.status_code, 404)
