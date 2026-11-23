# -*- coding: utf-8 -*-
"""Módulo de Revisão (CAMF), Fase 1 — 08/10/2026 (ver demandas.md).

Cobre: só `is_staff` acessa; a lista só mostra relatório ENVIADO (rascunho fica de fora); a CAMF
visualiza evidência de qualquer ATI; marcar "incompleto" zera `enviado_em` e reabre a edição pra
ATI; marcar "validado" mantém a trava.
"""
from datetime import date, datetime, timedelta
from decimal import Decimal
from unittest import mock

from django.urls import reverse
from django.utils import timezone

from ati_acomp.models import espaco_participativo
from camf import catalogo_datas as cat
from camf import monitoramento_regras as regras
from camf.models import (meta_nao_entregue_desconsiderada, meta_prazo, registro_entrega,
                         registro_entrega_criterio_revisao, registro_entrega_espaco,
                         registro_entrega_evidencia, registro_entrega_historico)
from portal.revisao import (_entregas_atrasadas_fora_do_trimestre, _metas_nao_entregues,
                            _notas_do_trimestre, _periodos_do_label)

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


class PerCriterioEVereditoRejeitado(MonitoramentoBase):
    """Fase 5, item B (19/10/2026): a recusa de critério e a revisão de data/quantidade NUNCA
    gravam de verdade em nota_qualidade/nota_prazo/nota_quantidade — ficam só prévia pra CAMF, até
    a meta ser devolvida (exceto Rejeitado, que zera de verdade na hora). Item 7 (27/10/2026,
    botão único): não existe mais ação separada — critérios/data/quantidade e o veredito (status)
    salvam sempre juntos; o analista não precisa ESCOLHER o status manualmente (a sugestão
    automática do JS cobre isso), mas o POST sempre carrega um valor de status, pré-marcado ou
    não — `_revisar()` abaixo simula essa sugestão."""

    def _registro_com_evidencia(self):
        # Mimetiza o que `portal/relatorio.py` já teria calculado e gravado ao a ATI salvar como
        # Concluída — sem isso, os campos de nota ficam None.
        from django.utils import timezone
        reg = registro_entrega.objects.create(
            id_externo='pc1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', enviado_em=timezone.now(),
            situacao_execucao='concluida', dt_prevista='2026-09-15', dt_entrega='2026-09-10',
            qtd_metas_aplicadas=Decimal('280'))
        registro_entrega_evidencia.objects.create(
            registro_entrega=reg, tipo='criterio', criterio_qualidade_meta=self.criterio,
            arquivo='atis/monitoramento/teste.pdf')
        for campo, valor in regras.calcular_notas(reg).items():
            setattr(reg, campo, valor)
        reg.save()
        return reg

    def _revisar(self, c, reg, status=None, **campos):
        # Item 7 (27/10/2026): não existe mais ação separada sem status — o status é sempre
        # obrigatório no POST (vem pré-marcado pela sugestão automática via JS, no form real).
        # Aqui infere a mesma sugestão (sem ajuste -> validado, com ajuste -> incompleto), pra não
        # precisar passar `status=` em toda chamada — só quando o teste quer um valor diferente
        # do que a sugestão daria (ex. manter "rejeitado" mesmo com um ajuste novo).
        if status is None:
            tem_ajuste = (any(k.startswith('recusar_criterio_') for k in campos)
                         or campos.get('dt_entrega_revisada') or campos.get('qtd_metas_aplicadas_revisada'))
            status = 'incompleto' if tem_ajuste else 'validado'
        return c.post(reverse('portal:revisao_detalhe', args=[reg.pk]),
                      {'status': status, **campos})

    def test_historico_de_revisao_unico_so_com_o_que_a_camf_revisou(self):
        """Pedido do João, 29/10/2026: "Histórico de revisão" e "Edições de campo" viram uma
        tabela só na Avaliação da Meta, com os marcos e as revisões da CAMF — inclusive critérios
        recusados e comentários por item, que não tinham histórico. O preenchimento da ATI sai
        dali e fica no "Registro da ATI"."""
        from camf.models import registro_entrega_edicao
        reg = self._registro_com_evidencia()
        registro_entrega_edicao.objects.create(
            registro_entrega=reg, usuario=self.user_nacab, campo='dt_entrega', origem='ati',
            valor_anterior=None, valor_novo='2026-09-10')
        c = self.entrar(self.user_camf)
        self._revisar(c, reg, comentario='Falta o comprovante', comentario_quantidade='Conferir a lista',
                      qtd_metas_aplicadas_revisada='250', **{f'recusar_criterio_{self.criterio.id}': '1'})

        r = c.get(reverse('portal:revisao_detalhe', args=[reg.pk]))
        linhas = [(h['evento'], h['detalhe']) for h in r.context['historico']]
        self.assertIn(('Critério "Dados de Participação"', 'Aceito → Recusado'), linhas)
        self.assertIn(('Comentário — quantidade', '— → Conferir a lista'), linhas)
        self.assertTrue(any('250' in detalhe for _evento, detalhe in linhas), linhas)
        rotulo_status = registro_entrega._meta.get_field('status').verbose_name
        rotulo_dt_ati = registro_entrega._meta.get_field('dt_entrega').verbose_name
        self.assertFalse(any(evento in (rotulo_status, rotulo_dt_ati) for evento, _d in linhas), linhas)
        marco = next(h for h in r.context['historico'] if h['evento'] == 'Rascunho de revisão salvo')
        self.assertEqual(marco['comentario'], 'Falta o comprovante')
        self.assertNotContains(r, 'Edições de campo')

        r = c.get(reverse('portal:revisao_individual', args=[reg.pk]))
        self.assertContains(r, 'Preenchimento da ATI, campo a campo')
        self.assertEqual([e.campo for e in r.context['edicoes_ati']], ['dt_entrega'])

    def test_legendas_data_prevista_e_escalas_na_avaliacao(self):
        """Pedido do João, 29/10/2026: na Avaliação da Meta, "Última edição por…" embaixo de cada
        campo (como na ficha da ATI), a data prevista da entrega e a escala de prazo/quantidade."""
        from camf.models import meta_regra_quantidade
        reg = self._registro_com_evidencia()
        c = self.entrar(self.user_camf)
        self._revisar(c, reg, comentario_prazo='Conferir a lista de presença',
                      **{f'recusar_criterio_{self.criterio.id}': '1'})
        r = c.get(reverse('portal:revisao_detalhe', args=[reg.pk]))
        self.assertTrue(r.context['legendas_revisao']['com_prazo'].startswith('Última edição por'))
        self.assertTrue(r.context['legendas_revisao']['status'].startswith('Última edição por'))
        self.assertTrue(r.context['criterios_info'][0].legenda_recusa.startswith('Última edição por'))
        self.assertEqual(r.context['legendas_revisao']['qtd'], '')   # nunca editada
        self.assertContains(r, 'Data prevista da entrega')
        self.assertContains(r, 'até 15/09/2026 (no prazo)')
        self.assertContains(r, 'até 25/09/2026 (até 10 dias de atraso)')
        self.assertContains(r, 'depois de 30/09/2026 (fora do trimestre)')
        faixas = list(meta_regra_quantidade.objects.filter(
            meta_padrao_monitoramento=self.meta_pad, regiao=self.r3).order_by('valor_min'))
        self.assertTrue(faixas)
        self.assertEqual(len(r.context['escala_quantidade']), len(faixas))
        self.assertContains(r, 'Escala da nota de quantidade')
        self.assertTrue(r.context['escala_quantidade'][0]['faixa'].startswith('até '))

    def test_recusar_criterio_nao_exige_veredito_e_fica_so_na_previa(self):
        """Confirmado 19/10/2026: recusar critério NÃO grava em nota_qualidade — fica só prévia
        pra CAMF (a ATI continua vendo a nota que ela mesma declarou até a meta ser devolvida).
        O bug real era só o form estar preso ao veredito obrigatório — isso já está corrigido
        (dá pra salvar sem escolher status)."""
        reg = self._registro_com_evidencia()
        nota_qualidade_original = reg.nota_qualidade
        r = self.entrar(self.user_camf).get(reverse('portal:revisao_detalhe', args=[reg.pk]))
        self.assertFalse(r.context['criterios_info'][0].recusado)
        self.assertEqual(reg.status, 'pendente')  # nenhum veredito escolhido ainda

        c = self.entrar(self.user_camf)
        self._revisar(c, reg, **{f'recusar_criterio_{self.criterio.id}': '1'})
        reg.refresh_from_db()
        self.assertEqual(reg.nota_qualidade, nota_qualidade_original)  # intocado no registro
        self.assertEqual(reg.status, 'incompleto')  # veredito automático (achado 19/10/2026)

        r2 = self.entrar(self.user_camf).get(reverse('portal:revisao_detalhe', args=[reg.pk]))
        self.assertTrue(r2.context['criterios_info'][0].recusado)
        self.assertEqual(r2.context['notas']['nota_qualidade'], 0)  # prévia reflete a recusa

    def test_botao_unico_salva_criterios_e_veredito_juntos(self):
        """Item 7 (27/10/2026): não existe mais "Salvar revisão de critérios e dados" separado de
        "Salvar rascunho da revisão" — um clique só salva critério recusado + comentário geral +
        status, e grava só UM evento no histórico (antes, salvar os dois botões em sequência
        gerava dois)."""
        reg = self._registro_com_evidencia()
        c = self.entrar(self.user_camf)
        r = c.post(reverse('portal:revisao_detalhe', args=[reg.pk]), {
            'status': 'incompleto', 'comentario': 'Falta o comprovante',
            f'recusar_criterio_{self.criterio.id}': '1'})
        self.assertRedirects(r, reverse('portal:revisao_detalhe', args=[reg.pk]))
        reg.refresh_from_db()
        self.assertEqual(reg.status, 'incompleto')
        self.assertEqual(reg.comentario, 'Falta o comprovante')
        self.assertTrue(registro_entrega_criterio_revisao.objects.filter(
            registro_entrega=reg, criterio_qualidade_meta=self.criterio, aceito=False).exists())
        self.assertEqual(
            registro_entrega_historico.objects.filter(registro_entrega=reg).count(), 1)

    def test_comentario_geral_vazio_nao_vira_texto_none(self):
        """Achado em 29/10/2026 nos dados de teste do João: a caixa do comentário geral mostrava
        "None" quando vazio, e salvar gravava a palavra "None" — que a ATI veria na devolução."""
        reg = self._registro_com_evidencia()
        r = self.entrar(self.user_camf).get(reverse('portal:revisao_detalhe', args=[reg.pk]))
        self.assertNotContains(r, '>None</textarea>')

    def test_salvar_veredito_grava_trilha_de_auditoria_por_campo(self):
        """Item 3 (27/10/2026): status/comentário mudados no veredito viram linhas em
        `registro_entrega_edicao`, com `origem='camf'`."""
        from camf.models import registro_entrega_edicao
        reg = self._registro_com_evidencia()
        c = self.entrar(self.user_camf)
        c.post(reverse('portal:revisao_detalhe', args=[reg.pk]),
               {'status': 'incompleto', 'comentario': 'Falta o comprovante'})
        edicao_status = registro_entrega_edicao.objects.get(registro_entrega=reg, campo='status')
        self.assertEqual(edicao_status.origem, 'camf')
        self.assertEqual(edicao_status.usuario, self.user_camf)
        self.assertEqual(edicao_status.valor_anterior, 'pendente')
        self.assertEqual(edicao_status.valor_novo, 'incompleto')
        edicao_comentario = registro_entrega_edicao.objects.get(registro_entrega=reg, campo='comentario')
        self.assertIsNone(edicao_comentario.valor_anterior)
        self.assertEqual(edicao_comentario.valor_novo, 'Falta o comprovante')

    def test_status_automatico_validado_sem_ajuste_incompleto_com_ajuste(self):
        """Fase 5, item C (regra já estava no plano, nunca tinha sido codificada — achado
        19/10/2026): salvar "revisar_dados" sem nenhum ajuste sugere Validado automaticamente;
        qualquer ajuste (recusa/revisão) sugere Incompleto. Nunca mexe em Rejeitado."""
        reg = self._registro_com_evidencia()
        c = self.entrar(self.user_camf)
        self._revisar(c, reg)  # nada marcado
        reg.refresh_from_db()
        self.assertEqual(reg.status, 'validado')

        self._revisar(c, reg, **{f'recusar_criterio_{self.criterio.id}': '1'})
        reg.refresh_from_db()
        self.assertEqual(reg.status, 'incompleto')

        self._revisar(c, reg)  # desmarca de novo
        reg.refresh_from_db()
        self.assertEqual(reg.status, 'validado')

    def test_status_automatico_nunca_mexe_em_rejeitado(self):
        """Hoje a sugestão é só do lado do JS (nunca sobrescreve o <select> depois que o analista
        mexe nele manualmente — `__statusTocadoManualmente`) — aqui simula esse "já mexi" mantendo
        status='rejeitado' explícito no POST, mesmo ajustando um critério."""
        reg = self._registro_com_evidencia()
        c = self.entrar(self.user_camf)
        c.post(reverse('portal:revisao_detalhe', args=[reg.pk]), {'status': 'rejeitado'})
        self._revisar(c, reg, status='rejeitado', **{f'recusar_criterio_{self.criterio.id}': '1'})
        reg.refresh_from_db()
        self.assertEqual(reg.status, 'rejeitado')  # continua Rejeitado, não virou Incompleto

    def test_desmarcar_recusa_mantem_previa_consistente(self):
        reg = self._registro_com_evidencia()
        nota_qualidade_original = reg.nota_qualidade
        c = self.entrar(self.user_camf)
        self._revisar(c, reg, **{f'recusar_criterio_{self.criterio.id}': '1'})
        self.assertTrue(registro_entrega_criterio_revisao.objects.filter(
            registro_entrega=reg, criterio_qualidade_meta=self.criterio, aceito=False).exists())
        reg.refresh_from_db()
        self.assertEqual(reg.nota_qualidade, nota_qualidade_original)  # registro nunca muda

        self._revisar(c, reg)  # sem o checkbox marcado -> volta a aceitar
        self.assertFalse(registro_entrega_criterio_revisao.objects.filter(
            registro_entrega=reg, criterio_qualidade_meta=self.criterio).exists())

    def test_revisar_data_so_aparece_na_previa_nao_no_registro(self):
        reg = self._registro_com_evidencia()
        self.assertEqual(reg.nota_prazo, Decimal('10.00'))  # entregue antes do prazo (10/09 < 15/09)
        c = self.entrar(self.user_camf)
        # Revisão da CAMF: data real foi bem depois do previsto (mais de 30 dias de atraso).
        self._revisar(c, reg, dt_entrega_revisada='2026-11-01')
        reg.refresh_from_db()
        self.assertEqual(reg.dt_entrega_revisada, date(2026, 11, 1))
        self.assertEqual(reg.nota_prazo, Decimal('10.00'))  # registro intocado
        self.assertEqual(reg.dt_entrega, date(2026, 9, 10))  # valor declarado pela ATI intocado

        r = self.entrar(self.user_camf).get(reverse('portal:revisao_detalhe', args=[reg.pk]))
        self.assertLess(r.context['notas']['nota_prazo'], Decimal('10.00'))  # prévia reflete a revisão

    def test_previa_ao_vivo_recusa_criterio_sem_gravar_nada(self):
        """Item 6 (27/10/2026) — endpoint AJAX pra recalcular sem reload nem salvar. Mesma régua
        do `revisar_dados` (não grava em `nota_qualidade` do registro), só que sem precisar de
        POST no form inteiro nem redirect."""
        reg = self._registro_com_evidencia()
        nota_qualidade_original = reg.nota_qualidade
        c = self.entrar(self.user_camf)
        r = c.post(reverse('portal:revisao_previa_notas', args=[reg.pk]),
                  {f'recusar_criterio_{self.criterio.id}': '1'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['nota_qualidade'], '0')
        reg.refresh_from_db()
        self.assertEqual(reg.nota_qualidade, nota_qualidade_original)  # intocado no banco

    def test_previa_ao_vivo_revisa_data_sem_gravar_nada(self):
        reg = self._registro_com_evidencia()
        c = self.entrar(self.user_camf)
        r = c.post(reverse('portal:revisao_previa_notas', args=[reg.pk]),
                  {'dt_entrega_revisada': '2026-11-01'})
        self.assertEqual(r.status_code, 200)
        self.assertLess(Decimal(r.json()['nota_prazo']), Decimal('10.00'))
        reg.refresh_from_db()
        self.assertIsNone(reg.dt_entrega_revisada)  # intocado no banco
        self.assertEqual(reg.nota_prazo, Decimal('10.00'))

    def test_previa_ao_vivo_exige_staff(self):
        reg = self._registro_com_evidencia()
        r = self.entrar(self.user_nacab).post(
            reverse('portal:revisao_previa_notas', args=[reg.pk]), {})
        self.assertEqual(r.status_code, 404)

    def test_comentario_prazo_e_quantidade_salvos_e_recuperados(self):
        """Achado 19/10/2026: o artefato original já previa comentário por item também pra prazo e
        quantidade, não só pra critério/produto principal."""
        reg = self._registro_com_evidencia()
        c = self.entrar(self.user_camf)
        self._revisar(c, reg, comentario_prazo='Atrasou sem justificativa.',
                     comentario_quantidade='Número parece inflado — conferir.')
        from camf.models import registro_entrega_comentario_item
        self.assertEqual(registro_entrega_comentario_item.objects.get(
            registro_entrega=reg, tipo='prazo').comentario, 'Atrasou sem justificativa.')
        self.assertEqual(registro_entrega_comentario_item.objects.get(
            registro_entrega=reg, tipo='quantidade').comentario, 'Número parece inflado — conferir.')

        r = c.get(reverse('portal:revisao_detalhe', args=[reg.pk]))
        self.assertEqual(r.context['comentario_prazo'], 'Atrasou sem justificativa.')
        self.assertEqual(r.context['comentario_quantidade'], 'Número parece inflado — conferir.')

    def test_revisar_quantidade_so_aparece_na_previa_nao_no_registro(self):
        reg = self._registro_com_evidencia()
        self.assertEqual(reg.nota_quantidade, 10)  # 280 cai na faixa 270+ = 10
        c = self.entrar(self.user_camf)
        self._revisar(c, reg, qtd_metas_aplicadas_revisada='120')  # faixa 100-134 = 4
        reg.refresh_from_db()
        self.assertEqual(reg.qtd_metas_aplicadas_revisada, Decimal('120.00'))
        self.assertEqual(reg.nota_quantidade, 10)  # registro intocado
        self.assertEqual(reg.qtd_metas_aplicadas, Decimal('280.00'))  # declarado intocado

        r = self.entrar(self.user_camf).get(reverse('portal:revisao_detalhe', args=[reg.pk]))
        self.assertEqual(r.context['notas']['nota_quantidade'], 4)  # prévia reflete a revisão

    def test_rejeitado_zera_todas_as_notas(self):
        reg = self._registro_com_evidencia()
        self.assertGreater(reg.nota_item, 0)
        c = self.entrar(self.user_camf)
        c.post(reverse('portal:revisao_detalhe', args=[reg.pk]), {
            'acao': 'veredito', 'status': 'rejeitado', 'comentario': 'registro incoerente'})
        reg.refresh_from_db()
        self.assertEqual(reg.status, 'rejeitado')
        for campo in ('nota_prazo', 'nota_qualidade', 'nota_quantidade', 'nota_item', 'nota_item_sem_pesquisa'):
            self.assertEqual(getattr(reg, campo), 0, msg=campo)

    def test_rejeitado_guarda_snapshot_pre_rejeicao(self):
        """Achado 19/10/2026: o 0 é gravado de verdade, mas o valor de ANTES da rejeição precisa
        sobreviver em campo próprio — é o que "Ver nota do trimestre" usa pra não vazar o 0 à ATI
        antes da devolução (ver test_relatorio.py)."""
        reg = self._registro_com_evidencia()
        nota_item_original = reg.nota_item
        nota_item_sp_original = reg.nota_item_sem_pesquisa
        c = self.entrar(self.user_camf)
        c.post(reverse('portal:revisao_detalhe', args=[reg.pk]), {'acao': 'veredito', 'status': 'rejeitado'})
        reg.refresh_from_db()
        self.assertEqual(reg.nota_item_pre_rejeicao, nota_item_original)
        self.assertEqual(reg.nota_item_sem_pesquisa_pre_rejeicao, nota_item_sp_original)

        # Reentrar em Rejeitado (ex. salvar de novo) não deve sobrescrever o snapshot com 0.
        c.post(reverse('portal:revisao_detalhe', args=[reg.pk]), {'acao': 'veredito', 'status': 'rejeitado'})
        reg.refresh_from_db()
        self.assertEqual(reg.nota_item_pre_rejeicao, nota_item_original)

        # Sair de Rejeitado limpa o snapshot (não serve mais pra nada).
        c.post(reverse('portal:revisao_detalhe', args=[reg.pk]), {'acao': 'veredito', 'status': 'validado'})
        reg.refresh_from_db()
        self.assertIsNone(reg.nota_item_pre_rejeicao)
        self.assertIsNone(reg.nota_item_sem_pesquisa_pre_rejeicao)

    def test_revisar_dados_nao_sobrescreve_zero_enquanto_rejeitado(self):
        reg = self._registro_com_evidencia()
        c = self.entrar(self.user_camf)
        c.post(reverse('portal:revisao_detalhe', args=[reg.pk]), {'status': 'rejeitado'})
        self._revisar(c, reg, status='rejeitado', **{f'recusar_criterio_{self.criterio.id}': '1'})
        reg.refresh_from_db()
        self.assertEqual(reg.status, 'rejeitado')
        self.assertEqual(reg.nota_qualidade, 0)  # continua travado em 0, não recalculou

    def test_painel_notas_mostra_zero_de_verdade_quando_rejeitado(self):
        """Achado 19/10/2026: o painel "Notas (calculadas)" sempre recalculava ao vivo (ignorando
        o veredito Rejeitado) — mostrava o valor original/ajustado em vez de 0 em tudo."""
        reg = self._registro_com_evidencia()
        c = self.entrar(self.user_camf)
        c.post(reverse('portal:revisao_detalhe', args=[reg.pk]), {'acao': 'veredito', 'status': 'rejeitado'})
        r = c.get(reverse('portal:revisao_detalhe', args=[reg.pk]))
        for campo in ('nota_prazo', 'nota_qualidade', 'nota_quantidade', 'nota_item', 'nota_item_sem_pesquisa'):
            self.assertEqual(r.context['notas'][campo], 0, msg=campo)

    def test_sair_de_rejeitado_restaura_notas_reais(self):
        reg = self._registro_com_evidencia()
        nota_item_original = reg.nota_item
        c = self.entrar(self.user_camf)
        c.post(reverse('portal:revisao_detalhe', args=[reg.pk]), {'acao': 'veredito', 'status': 'rejeitado'})
        reg.refresh_from_db()
        self.assertEqual(reg.nota_item, 0)
        c.post(reverse('portal:revisao_detalhe', args=[reg.pk]), {'acao': 'veredito', 'status': 'validado'})
        reg.refresh_from_db()
        self.assertEqual(reg.status, 'validado')
        self.assertEqual(reg.nota_item, nota_item_original)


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
        # Recua o carimbo: no Windows a criação e o salvamento do João podiam cair no mesmo
        # instante do relógio, o token não mudava e o teste falhava de vez em quando (28/10/2026).
        registro_entrega.objects.filter(pk=reg.pk).update(
            dt_atualizacao=timezone.now() - timedelta(hours=1))
        reg.refresh_from_db()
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


class IndicadorDePresenca(MonitoramentoBase):
    """Item 3b (27/10/2026) — "Em preenchimento", mesma mecânica dos dois lados (ATI em
    `relatorio.py`, aqui o lado CAMF)."""

    def _registro_enviado(self, **extra):
        from django.utils import timezone
        return registro_entrega.objects.create(
            id_externo='pres1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', enviado_em=timezone.now(),
            situacao_execucao='concluida', **extra)

    def _segundo_analista_camf(self):
        from django.contrib.auth.models import User
        return User.objects.create_user('outro.camf', password='apenas-para-teste-nao-e-credencial',
                                        is_staff=True)

    def test_banner_em_preenchimento_aparece_so_pra_outra_pessoa(self):
        outro = self._segundo_analista_camf()
        reg = self._registro_enviado()
        self.entrar(self.user_camf).get(reverse('portal:revisao_detalhe', args=[reg.pk]))
        reg.refresh_from_db()
        self.assertEqual(reg.editando_por, self.user_camf)

        r_mesma_pessoa = self.entrar(self.user_camf).get(reverse('portal:revisao_detalhe', args=[reg.pk]))
        self.assertIsNone(r_mesma_pessoa.context['quem_esta_editando'])

        r_outra_pessoa = self.entrar(outro).get(reverse('portal:revisao_detalhe', args=[reg.pk]))
        self.assertIsNotNone(r_outra_pessoa.context['quem_esta_editando'])
        self.assertContains(r_outra_pessoa, 'já está com esta avaliação aberta')

    def test_heartbeat_renova_editando_desde(self):
        reg = self._registro_enviado()
        r = self.entrar(self.user_camf).post(reverse('portal:revisao_heartbeat', args=[reg.pk]))
        self.assertEqual(r.status_code, 200)
        reg.refresh_from_db()
        self.assertEqual(reg.editando_por, self.user_camf)
        self.assertIsNotNone(reg.editando_desde)

    def test_sem_token_no_post_nao_bloqueia(self):
        """Compatibilidade: um POST sem o campo (ex. chamada direta) não é tratado como conflito —
        só bloqueia quando o token enviado DIVERGE do atual."""
        reg = self._registro_enviado()
        r = self.entrar(self.user_camf).post(reverse('portal:revisao_detalhe', args=[reg.pk]), {
            'status': 'validado', 'comentario': ''})
        reg.refresh_from_db()
        self.assertEqual(reg.status, 'validado')


class FiltroPlanoDeTrabalhoRevisao(MonitoramentoBase):
    """Achado do João, 23/10/2026, comparando com o mockup "Monitoramento Metas": faltava o
    filtro de Plano de Trabalho (Anexo I.1 × Participação Informada), previsto desde 17/10."""

    def _pendente_anexo_i1(self):
        from django.utils import timezone
        return registro_entrega.objects.create(
            id_externo='pend1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-09', enviado_em=timezone.now(),
            situacao_execucao='concluida', dt_entrega='2026-09-10')

    def test_filtro_pi_esconde_pendente_de_anexo_i1(self):
        self._pendente_anexo_i1()
        c = self.entrar(self.user_camf)
        r = c.get(reverse('portal:revisao'), {'aba': 'pendentes', 'plano': 'pi'})
        self.assertEqual(r.context['total_pendentes'], 0)
        self.assertEqual(r.context['plano_sel'], 'pi')

    def test_filtro_anexo_i1_mostra_pendente(self):
        self._pendente_anexo_i1()
        c = self.entrar(self.user_camf)
        r = c.get(reverse('portal:revisao'), {'aba': 'pendentes', 'plano': 'anexo_i1'})
        self.assertEqual(r.context['total_pendentes'], 1)

    def test_valor_invalido_de_plano_e_ignorado(self):
        self._pendente_anexo_i1()
        c = self.entrar(self.user_camf)
        r = c.get(reverse('portal:revisao'), {'aba': 'pendentes', 'plano': 'lixo'})
        self.assertEqual(r.context['total_pendentes'], 1)
        self.assertEqual(r.context['plano_sel'], '')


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


class DevolucaoNaAbaRevisao(MonitoramentoBase):
    """Fase 5, "Atualização de implementação — 17/10/2026": a devolução em lote com prazo de
    complementação saiu do Consolidado Trimestral e passou pra aba "Revisão" (ex-"Pendentes de
    veredito") — mesma lógica, lugar novo (`revisao_devolver_view`)."""

    def setUp(self):
        super().setUp()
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

    def _pks_aguardando(self, periodo='2026-09'):
        r = self.entrar(self.user_camf).get(
            reverse('portal:revisao'), {'aba': 'pendentes', 'periodo': periodo})
        self.assertEqual(r.status_code, 200)
        return r.context['pks_aguardando_devolucao']

    def test_lista_aguardando_devolucao(self):
        reg = self._registro(status='incompleto', nota_item=5)
        self.assertEqual(self._pks_aguardando(), {reg.pk})

    def test_validado_tambem_aguarda_devolucao(self):
        """Achado do João, 24/10/2026: "Validado" vazava pra ATI antes de qualquer devolutiva —
        passou a exigir devolução explícita igual Incompleto/Rejeitado (sem reabrir edição)."""
        reg = self._registro(status='validado', nota_item=8)
        self.assertEqual(self._pks_aguardando(), {reg.pk})

    def test_validado_ja_devolvido_nao_aparece_mais_em_aguardando(self):
        from camf.models import registro_entrega_historico
        reg = self._registro(status='validado', nota_item=8)
        registro_entrega_historico.objects.create(
            registro_entrega=reg, tipo_evento='revisado', usuario=self.user_camf,
            status_anterior='validado', status_novo='validado')
        self.assertEqual(self._pks_aguardando(), set())

    def test_ja_devolvida_nao_aparece_mais_em_aguardando(self):
        self._registro(status='incompleto', nota_item=5, complementacao_prazo='2026-10-20')
        self.assertEqual(self._pks_aguardando(), set())

    def test_devolver_selecionadas_grava_prazo_e_zera_enviado_em(self):
        reg = self._registro(status='incompleto', nota_item=5)
        c = self.entrar(self.user_camf)
        r = c.post(reverse('portal:revisao_devolver'), {
            'periodo': '2026-09', 'devolver': [str(reg.pk)], 'prazo_dias': '10'})
        self.assertRedirects(r, f"{reverse('portal:revisao')}?aba=pendentes&periodo=2026-09")
        reg.refresh_from_db()
        self.assertIsNone(reg.enviado_em)
        self.assertIsNotNone(reg.complementacao_prazo)
        from camf import catalogo_datas as cat
        hoje = timezone_localdate()
        limite = cat.prazo_limite_ati(date(2026, 9, 1), 'padrao')
        self.assertEqual(reg.complementacao_prazo, min(hoje + timedelta(days=10), limite))

    def test_devolver_validado_nao_toca_enviado_em_nem_complementacao_prazo(self):
        """"Validado" não tem o que a ATI corrigir — devolver aqui só libera a visão da ATI
        (histórico), nunca reabre edição nem grava prazo de complementação."""
        reg = self._registro(status='validado', nota_item=8)
        c = self.entrar(self.user_camf)
        r = c.post(reverse('portal:revisao_devolver'), {
            'periodo': '2026-09', 'devolver': [str(reg.pk)]})
        self.assertRedirects(r, f"{reverse('portal:revisao')}?aba=pendentes&periodo=2026-09")
        reg.refresh_from_db()
        self.assertIsNotNone(reg.enviado_em)
        self.assertIsNone(reg.complementacao_prazo)
        self.assertEqual(self._pks_aguardando(), set())

    def test_devolver_todas_respeita_filtro_aplicado(self):
        """"Devolver todas" só pega as linhas dentro do filtro (período) já aplicado em cima —
        uma meta de outro mês/período não entra, mesmo estando igualmente aguardando devolução."""
        reg_set = self._registro(status='incompleto', nota_item=5)
        reg_outro_mes = self._registro(id_externo='cons2', periodo_avaliatorio='2026-07',
                                        status='rejeitado', nota_item=2)
        c = self.entrar(self.user_camf)
        c.post(reverse('portal:revisao_devolver'), {
            'periodo': '2026-09', 'devolver_todas': '1', 'prazo_dias': '10'})
        reg_set.refresh_from_db()
        reg_outro_mes.refresh_from_db()
        self.assertIsNotNone(reg_set.complementacao_prazo)
        self.assertIsNone(reg_outro_mes.complementacao_prazo)

    def test_contador_de_devolutivas_na_ficha(self):
        """Achado do João, 27/10/2026: a tela de Avaliação da Meta tratava toda avaliação como se
        fosse a primeira — sem indicar reincidência. Reaproveita `registro_entrega_historico`.
        Um 2º ciclo real de devolução de Incompleto ainda não é possível por
        `revisao_devolver_view` (complementacao_prazo trava a candidatura depois da 1ª vez —
        ponto já registrado em "Pontos em aberto", workflow de reabertura genérica) — por isso a
        1ª devolutiva aqui é semeada direto no histórico, e só a 2ª passa pela view de verdade."""
        from django.utils import timezone
        from camf.models import registro_entrega_historico
        reg = self._registro(status='incompleto', nota_item=5)
        registro_entrega_historico.objects.create(
            registro_entrega=reg, tipo_evento='revisado', usuario=self.user_camf,
            status_anterior='incompleto', status_novo='incompleto',
            comentario='1ª devolutiva (semeada pelo teste)')
        # ...e o reenvio da ATI depois dela (sem isso, a devolução semeada seria a última palavra e a
        # ficha contaria como avaliação concluída sem complementação — 04/11/2026).
        registro_entrega_historico.objects.create(
            registro_entrega=reg, tipo_evento='enviado', usuario=self.user_nacab)
        c = self.entrar(self.user_camf)
        c.post(reverse('portal:revisao_devolver'), {
            'periodo': '2026-09', 'devolver': [str(reg.pk)], 'prazo_dias': '10'})
        # Devolver zera enviado_em (ficha some da revisão até a ATI reenviar) — simula o reenvio
        # pra poder ver a ficha de novo, só pra conferir o contador.
        reg.refresh_from_db()
        reg.enviado_em = timezone.now()
        reg.save()
        r = c.get(reverse('portal:revisao_detalhe', args=[reg.pk]))
        self.assertContains(r, 'Já devolvida 2×')

    def test_pilula_de_reincidencia_na_lista_pendentes(self):
        from camf.models import registro_entrega_historico
        reg = self._registro(status='incompleto', nota_item=5)
        registro_entrega_historico.objects.create(
            registro_entrega=reg, tipo_evento='revisado', usuario=self.user_camf,
            status_anterior='incompleto', status_novo='incompleto',
            comentario='1ª devolutiva (semeada pelo teste)')
        r = self.entrar(self.user_camf).get(
            reverse('portal:revisao'), {'aba': 'pendentes', 'periodo': '2026-09'})
        self.assertContains(r, 'devolvida 1×')

    def test_pilula_em_preenchimento_na_lista_pendentes(self):
        """Item 3b (27/10/2026): pílula "Em preenchimento por Fulano" na lista, quando outro
        analista CAMF está com a ficha aberta agora."""
        from django.contrib.auth.models import User
        outro = User.objects.create_user('outro.camf2', password='apenas-para-teste-nao-e-credencial',
                                         is_staff=True)
        reg = self._registro(status='pendente')
        self.entrar(outro).get(reverse('portal:revisao_detalhe', args=[reg.pk]))
        r = self.entrar(self.user_camf).get(
            reverse('portal:revisao'), {'aba': 'pendentes', 'periodo': '2026-09'})
        self.assertContains(r, 'Em preenchimento por outro.camf2')

    def test_prazo_nunca_passa_do_limite_legal(self):
        """30 dias a partir de hoje passaria do limite de 15 dias úteis após o fim do trimestre
        (30/09/2026) — tem que ficar cortado nesse limite, não nos 30 dias pedidos."""
        reg = self._registro(status='rejeitado', nota_item=3)
        c = self.entrar(self.user_camf)
        c.post(reverse('portal:revisao_devolver'), {
            'periodo': '2026-09', 'devolver': [str(reg.pk)], 'prazo_dias': '30'})
        reg.refresh_from_db()
        from camf import catalogo_datas as cat
        limite = cat.prazo_limite_ati(date(2026, 9, 1), 'padrao')
        self.assertEqual(reg.complementacao_prazo, limite)


class ConsolidadoTrimestral(MonitoramentoBase):
    """Fase 5, item G — agregação/leitura do trimestre (devolução saiu daqui, ver
    DevolucaoNaAbaRevisao)."""

    def setUp(self):
        super().setUp()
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

    def test_notas_do_trimestre_lista_concluidas_e_calcula_resultado(self):
        self._registro(status='validado', nota_item='8.00')
        r = self.entrar(self.user_camf).get(
            reverse('portal:revisao_consolidado'), {'regiao': self.r3.id, 'periodo': '3º Trimestre de 2026'})
        blocos = {b['rotulo']: b for b in r.context['blocos_view']}
        self.assertEqual(len(blocos['Anexo I.1']['linhas']), 1)
        self.assertEqual(blocos['Anexo I.1']['resultado'], 8)

    def test_nao_entregue_provisorio_fica_cinza_sem_desconsiderar(self):
        """Achado do João, 23/10/2026: "Não Entregue" provisório (trimestre ainda aberto) é
        pílula CINZA, sem a ação "Desconsiderar" — essa fica exclusiva do estado definitivo.
        Q4/2026 (out-dez) é o trimestre ainda em curso (hoje 23/10) — Q3 já fechou 22/10."""
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=2, data_prevista='2026-10-10')
        registro_entrega.objects.create(
            id_externo='prov1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-10', situacao_execucao='em_andamento')
        r = self.entrar(self.user_camf).get(
            reverse('portal:revisao_consolidado'), {'regiao': self.r3.id, 'periodo': '4º Trimestre de 2026'})
        self.assertContains(r, '<span class="pill pill-muted" title="Rascunho da ATI existe')
        self.assertNotContains(r, 'Tirar do cálculo deste trimestre')

    def test_pendente_colorido_so_apos_envio(self):
        """Pedido do João, 22/10/2026 — mesma distinção do lado da ATI, espelhada aqui: "Pendente"
        cinza antes de enviar, colorida depois (mesmo sem veredito ainda)."""
        self._registro(enviado_em=None)
        r = self.entrar(self.user_camf).get(
            reverse('portal:revisao_consolidado'), {'regiao': self.r3.id, 'periodo': '3º Trimestre de 2026'})
        self.assertContains(r, '<span class="pill pill-muted" title="Ainda não enviado.">Pendente</span>')

        self._registro(id_externo='cons2')  # enviado_em=timezone.now() (default do helper)
        r = self.entrar(self.user_camf).get(
            reverse('portal:revisao_consolidado'), {'regiao': self.r3.id, 'periodo': '3º Trimestre de 2026'})
        self.assertContains(
            r, '<span class="pill pill-accent" title="Enviado — aguardando revisão da CAMF.">Pendente</span>')

    def test_sem_nota_de_pesquisa_mostra_pendente(self):
        """Item 11 (27/10/2026): sem a nota manual da Pesquisa de Satisfação cadastrada, a Nota
        Final com Pesquisa fica "—" (pendente) — "sem pesquisa" já aparece normalmente."""
        self._registro(status='validado', nota_item='8.00', nota_item_sem_pesquisa='8.80')
        r = self.entrar(self.user_camf).get(
            reverse('portal:revisao_consolidado'), {'regiao': self.r3.id, 'periodo': '3º Trimestre de 2026'})
        blocos = {b['rotulo']: b for b in r.context['blocos_view']}
        self.assertIsNone(blocos['Anexo I.1']['resultado_com_pesquisa'])
        self.assertEqual(blocos['Anexo I.1']['resultado_sem_pesquisa'], Decimal('8.80'))

    def test_salvar_nota_de_pesquisa_completa_a_nota_final(self):
        """Item 11 (27/10/2026): nota manual (0-10) por Plano de Trabalho × trimestre, peso 0,15
        — "Nota Final com Pesquisa de Satisfação" = resultado (nota_item, teto 8,5) + nota×0,15."""
        self._registro(status='validado', nota_item='8.00')
        c = self.entrar(self.user_camf)
        # 29/10/2026: uma nota por mês do trimestre (como no mockup); agosto sem respostas fica
        # fora da média — média = (7,36 + 8,33) / 2 = 7,845.
        r = c.post(reverse('portal:revisao_consolidado'), {
            'regiao': self.r3.id, 'periodo': '3º Trimestre de 2026', 'tipo_plano': 'anexo_i1',
            'nota_2026-07': '7,36', 'respostas_2026-07': '14', 'nota_2026-08': '', 'respostas_2026-08': '0',
            'nota_2026-09': '8,33', 'respostas_2026-09': '9'}, follow=True)
        self.assertContains(r, 'Notas da Pesquisa de Satisfação salvas')
        blocos = {b['rotulo']: b for b in r.context['blocos_view']}
        self.assertEqual(blocos['Anexo I.1']['pesquisa_nota'], Decimal('7.845'))
        self.assertEqual([m['respostas'] for m in blocos['Anexo I.1']['pesquisa_meses']], [14, 0, 9])
        # 8,00 (resultado) + 7,845 × 0,15 = 9,17675
        self.assertEqual(blocos['Anexo I.1']['resultado_com_pesquisa'], Decimal('9.17675'))

        from camf.models import nota_pesquisa_satisfacao
        self.assertEqual(nota_pesquisa_satisfacao.objects.count(), 3)   # agosto guarda só as respostas
        # Salvar de novo atualiza, não duplica; mês todo vazio apaga.
        c.post(reverse('portal:revisao_consolidado'), {
            'regiao': self.r3.id, 'periodo': '3º Trimestre de 2026', 'tipo_plano': 'anexo_i1',
            'nota_2026-07': '10', 'nota_2026-08': '', 'nota_2026-09': ''})
        self.assertEqual(nota_pesquisa_satisfacao.objects.count(), 1)
        self.assertEqual(nota_pesquisa_satisfacao.objects.get().nota, Decimal('10'))

    def test_nota_de_pesquisa_fora_da_faixa_e_recusada(self):
        r = self.entrar(self.user_camf).post(reverse('portal:revisao_consolidado'), {
            'regiao': self.r3.id, 'periodo': '3º Trimestre de 2026', 'tipo_plano': 'anexo_i1',
            'nota_2026-07': '10.5'}, follow=True)
        self.assertContains(r, 'deve estar entre 0 e 10')
        from camf.models import nota_pesquisa_satisfacao
        self.assertEqual(nota_pesquisa_satisfacao.objects.count(), 0)


class MetasNaoEntreguesFase6(MonitoramentoBase):
    """Fase 6, itens C/E/F (16-17/10/2026) — linha sintética "Metas Não Entregues" (nota 0) na
    agregação do trimestre, só depois do prazo contratual (`cat.prazo_limite_ati`) vencido; trava
    definitiva (entrega tardia nunca "sobe" a nota do trimestre original); desconsiderar manual.
    "Hoje" neste ambiente é 17/10/2026 — Q1/2026 (jan-mar) já tem prazo vencido, Q3/2026 (jul-set)
    ainda não (vence 22/10/2026)."""

    PERIODOS_Q1 = ['2026-01', '2026-02', '2026-03']
    PERIODOS_Q3 = ['2026-07', '2026-08', '2026-09']
    PERIODOS_Q4 = ['2026-10', '2026-11', '2026-12']

    def setUp(self):
        super().setUp()
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-02-15')

    def test_nao_aparece_antes_do_prazo_vencer(self):
        # Mesma meta, mesma ausência de registro, mas no 3º Trimestre de 2026 — prazo ainda não
        # venceu (22/10/2026, depois de hoje) -> não deveria haver "Não Entregue" ainda.
        nao_entregues = _metas_nao_entregues(self.r3, '3º Trimestre de 2026', 'padrao', self.PERIODOS_Q3)
        self.assertEqual(nao_entregues, [])

    def test_aparece_depois_do_prazo_vencido_sem_registro(self):
        nao_entregues = _metas_nao_entregues(self.r3, '1º Trimestre de 2026', 'padrao', self.PERIODOS_Q1)
        self.assertEqual(len(nao_entregues), 1)
        self.assertEqual(nao_entregues[0]['meta'], self.meta_pad)
        self.assertEqual(nao_entregues[0]['periodo'], '2026-02')

    def test_nao_aparece_se_ja_tem_registro_concluido_no_periodo(self):
        registro_entrega.objects.create(
            id_externo='ne1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-02', situacao_execucao='concluida',
            dt_entrega='2026-02-20', nota_item=Decimal('9.00'))
        self.assertEqual(_metas_nao_entregues(self.r3, '1º Trimestre de 2026', 'padrao', self.PERIODOS_Q1), [])

    def _desconsiderar(self, confirmada=True, periodo='2026-02'):
        return meta_nao_entregue_desconsiderada.objects.create(
            meta_padrao_monitoramento=self.meta_pad, regiao=self.r3, periodo_avaliatorio=periodo,
            justificativa='Reunião externa adiada por força maior.', usuario=self.user_camf,
            confirmada_em=timezone.now() if confirmada else None,
            confirmada_por=self.user_camf if confirmada else None)

    def test_desconsiderada_fica_visivel_e_sai_da_media(self):
        """03/11/2026: a linha continua no quadro, marcada, e sai da média (nota e peso)."""
        self._desconsiderar()
        blocos, resultados, resultados_sem = _notas_do_trimestre(
            self.r3, '1º Trimestre de 2026', 'padrao', self.PERIODOS_Q1)
        linha = blocos['anexo_i1'][0]
        self.assertTrue(linha['desconsiderada'])
        self.assertIsNone(linha['nota_contribuicao'])
        self.assertIsNone(resultados['anexo_i1'])
        self.assertIsNone(resultados_sem['anexo_i1'])

    def test_rascunho_de_desconsiderar_ainda_conta(self):
        self._desconsiderar(confirmada=False)
        blocos, resultados, _ = _notas_do_trimestre(self.r3, '1º Trimestre de 2026', 'padrao', self.PERIODOS_Q1)
        self.assertFalse(blocos['anexo_i1'][0]['desconsiderada'])
        self.assertIsNotNone(blocos['anexo_i1'][0]['desconsideracao'])
        self.assertEqual(resultados['anexo_i1'], 0)

    def test_ficha_concluida_desconsiderada_sai_da_media(self):
        """Vale também para ficha concluída (03/11/2026): a ficha fica, a nota sai."""
        registro_entrega.objects.create(
            id_externo='ne-desc', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-02', dt_prevista='2026-02-15',
            situacao_execucao='concluida', dt_entrega='2026-02-10', nota_item=Decimal('9.00'))
        _, resultados, _ = _notas_do_trimestre(self.r3, '1º Trimestre de 2026', 'padrao', self.PERIODOS_Q1)
        self.assertEqual(resultados['anexo_i1'], Decimal('9.00'))
        self._desconsiderar()
        blocos, resultados, _ = _notas_do_trimestre(self.r3, '1º Trimestre de 2026', 'padrao', self.PERIODOS_Q1)
        self.assertEqual([l['tipo'] for l in blocos['anexo_i1']], ['registro'])
        self.assertIsNone(resultados['anexo_i1'])

    def test_meta_mensal_desconsidera_so_a_entrega_do_mes(self):
        """Decisão do João (03/11/2026): numa meta mensal, vale só para a entrega daquele mês."""
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=2, data_prevista='2026-03-15')
        self._desconsiderar(periodo='2026-02')
        blocos, _, _ = _notas_do_trimestre(self.r3, '1º Trimestre de 2026', 'padrao', self.PERIODOS_Q1)
        self.assertEqual([(l['periodo'], l['desconsiderada']) for l in blocos['anexo_i1']],
                         [('2026-02', True), ('2026-03', False)])

    def test_nao_entregue_entra_na_agregacao_com_nota_zero(self):
        blocos, resultados, _ = _notas_do_trimestre(self.r3, '1º Trimestre de 2026', 'padrao', self.PERIODOS_Q1)
        self.assertEqual(len(blocos['anexo_i1']), 1)
        self.assertEqual(blocos['anexo_i1'][0]['tipo'], 'nao_entregue')
        self.assertTrue(blocos['anexo_i1'][0]['definitivo'])  # prazo contratual do Q1/2026 já passou
        self.assertEqual(resultados['anexo_i1'], 0)

    def test_entrega_depois_do_prazo_contribui_zero_mesmo_concluida(self):
        """Item E: a ATI finalmente entrega (carry-over), bem depois do prazo contratual do
        trimestre ORIGINAL — a nota real calculada (9.00) não deve "subir" a agregação desse
        trimestre; a contribuição fica travada em 0, mesmo com nota_item real alta."""
        limite = cat.prazo_limite_ati(date(2026, 3, 1), 'padrao')
        registro_entrega.objects.create(
            id_externo='ne2', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-02', situacao_execucao='concluida',
            dt_entrega=limite + timedelta(days=5), nota_item=Decimal('9.00'))
        blocos, resultados, _ = _notas_do_trimestre(self.r3, '1º Trimestre de 2026', 'padrao', self.PERIODOS_Q1)
        self.assertEqual(len(blocos['anexo_i1']), 1)
        linha = blocos['anexo_i1'][0]
        self.assertEqual(linha['tipo'], 'registro')
        self.assertTrue(linha['atrasada_demais'])
        self.assertEqual(linha['nota_contribuicao'], Decimal('0'))
        self.assertEqual(resultados['anexo_i1'], 0)

    def test_entrega_dentro_do_prazo_contribui_com_nota_real(self):
        registro_entrega.objects.create(
            id_externo='ne3', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-02', situacao_execucao='concluida',
            dt_entrega='2026-02-20', nota_item=Decimal('9.00'))
        blocos, resultados, _ = _notas_do_trimestre(self.r3, '1º Trimestre de 2026', 'padrao', self.PERIODOS_Q1)
        linha = blocos['anexo_i1'][0]
        self.assertFalse(linha['atrasada_demais'])
        self.assertEqual(linha['nota_contribuicao'], Decimal('9.00'))
        self.assertEqual(resultados['anexo_i1'], Decimal('9.00'))

    def test_sem_registro_antes_do_prazo_fechar(self):
        """Achado 19/10/2026, datas atualizadas 23/10/2026 (Q3/2026 fechou 22/10 — Q4/2026 é o
        trimestre em curso agora): dentro de um trimestre AINDA EM CURSO, um mês já vencido sem
        NENHUM registro já aparece como aviso provisório "sem_registro" — não espera o trimestre
        inteiro fechar pra aparecer."""
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=2, data_prevista='2026-10-15')
        nao_entregues = _metas_nao_entregues(self.r3, '4º Trimestre de 2026', 'padrao', self.PERIODOS_Q4)
        self.assertEqual(len(nao_entregues), 1)
        self.assertEqual(nao_entregues[0]['situacao'], 'sem_registro')
        self.assertEqual(nao_entregues[0]['periodo'], '2026-10')
        self.assertIsNone(nao_entregues[0]['registro'])

    def test_sem_registro_mostra_traco_nao_nota_zero(self):
        """Achado do João, 23/10/2026: 'sem_registro' (mês já disponível, nenhum registro ainda)
        precisa mostrar "-" (nota_contribuicao None) no quadro — nota 0 é reservada só pra
        'nao_entregue'. Corrigido depois de um bug onde as duas situações contavam 0 igual."""
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=2, data_prevista='2026-10-15')
        blocos, resultados, resultados_sem = _notas_do_trimestre(
            self.r3, '4º Trimestre de 2026', 'padrao', self.PERIODOS_Q4)
        linha = blocos['anexo_i1'][0]
        self.assertEqual(linha['situacao'], 'sem_registro')
        self.assertIsNone(linha['nota_contribuicao'])
        self.assertIsNone(linha['nota_contribuicao_sem_pesquisa'])
        # sem nenhuma outra meta concluída no período, a média fica None (nada válido pra somar)
        self.assertIsNone(resultados['anexo_i1'])
        self.assertIsNone(resultados_sem['anexo_i1'])

    def test_nao_entregue_provisorio_quando_existe_rascunho_nao_concluido(self):
        """Achado do João, 23/10/2026: "Pendente" deixou de existir como situação de entrega — um
        rascunho existente mas não concluído vira "Não Entregue" PROVISÓRIO (não `definitivo`),
        já com nota 0 (a palavra "Pendente" ficou reservada só pro status de revisão da CAMF)."""
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=2, data_prevista='2026-10-15')
        reg = registro_entrega.objects.create(
            id_externo='ne4', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-10', situacao_execucao='em_andamento')
        nao_entregues = _metas_nao_entregues(self.r3, '4º Trimestre de 2026', 'padrao', self.PERIODOS_Q4)
        self.assertEqual(nao_entregues[0]['situacao'], 'nao_entregue')
        self.assertFalse(nao_entregues[0]['definitivo'])
        self.assertEqual(nao_entregues[0]['registro'], reg)

        blocos, resultados, _ = _notas_do_trimestre(self.r3, '4º Trimestre de 2026', 'padrao', self.PERIODOS_Q4)
        self.assertEqual(blocos['anexo_i1'][0]['nota_contribuicao'], Decimal('0'))
        self.assertEqual(resultados['anexo_i1'], 0)

    def test_ficha_esvaziada_volta_a_sem_registro_nao_fica_pendente(self):
        """Achado do João, 22/10/2026: esvaziar a ficha (`_limpar_conteudo_preenchido`) mantém a
        linha no banco, só com os campos em branco — isso não é "ainda em andamento", é "sem
        registro de novo". Antes do ajuste, caía em 'pendente' só por existir a linha."""
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=2, data_prevista='2026-10-15')
        registro_entrega.objects.create(
            id_externo='ne5', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-10', situacao_execucao=None,
            situacao_prazo=None)
        nao_entregues = _metas_nao_entregues(self.r3, '4º Trimestre de 2026', 'padrao', self.PERIODOS_Q4)
        self.assertEqual(nao_entregues[0]['situacao'], 'sem_registro')

    def test_entregas_atrasadas_aparecem_nos_dois_trimestres(self):
        """Precisão 17/10/2026: a mesma entrega tardia aparece na lista destacada dos DOIS
        trimestres — no original (resolvida tardiamente) e no de chegada (não conta aqui)."""
        registro_entrega.objects.create(
            id_externo='ne5', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-02', situacao_execucao='concluida',
            dt_entrega='2026-08-05', nota_item=Decimal('9.00'))

        atrasadas_q1 = _entregas_atrasadas_fora_do_trimestre(self.r3, 'padrao', self.PERIODOS_Q1)
        self.assertEqual(len(atrasadas_q1['anexo_i1']), 1)
        self.assertEqual(atrasadas_q1['anexo_i1'][0]['motivo'], 'entregue_tarde')
        self.assertEqual(atrasadas_q1['anexo_i1'][0]['mes_entrega_real'], '2026-08')

        atrasadas_q3 = _entregas_atrasadas_fora_do_trimestre(self.r3, 'padrao', self.PERIODOS_Q3)
        self.assertEqual(len(atrasadas_q3['anexo_i1']), 1)
        self.assertEqual(atrasadas_q3['anexo_i1'][0]['motivo'], 'de_trimestre_anterior')

    def test_consolidado_rascunho_confirmar_e_reconsiderar(self):
        """03/11/2026: rascunho (ainda conta) -> Confirmar (sai da nota) -> Reconsiderar (volta)."""
        c = self.entrar(self.user_camf)
        url = reverse('portal:revisao_consolidado')
        filtro = {'regiao': self.r3.id, 'periodo': '1º Trimestre de 2026'}
        r = c.get(url, filtro)
        self.assertContains(r, 'Não entregue')
        self.assertContains(r, 'Desconsiderar')

        base = {**filtro, 'meta_id': self.meta_pad.id, 'periodo_meta': '2026-02'}
        r2 = c.post(reverse('portal:revisao_desconsiderar'),
                    {**base, 'acao': 'rascunho', 'justificativa': 'Reunião externa adiada por força maior.'})
        self.assertRedirects(r2, f"{url}?regiao={self.r3.id}&periodo=1º Trimestre de 2026")
        d = meta_nao_entregue_desconsiderada.objects.get(
            meta_padrao_monitoramento=self.meta_pad, regiao=self.r3, periodo_avaliatorio='2026-02')
        self.assertIsNone(d.confirmada_em)
        r3 = c.get(url, filtro)
        self.assertContains(r3, 'Desconsiderar · rascunho')
        self.assertEqual({b['rotulo']: b for b in r3.context['blocos_view']}['Anexo I.1']['resultado'], 0)

        c.post(reverse('portal:revisao_desconsiderar'), {**base, 'acao': 'confirmar'})
        d.refresh_from_db()
        self.assertEqual(d.confirmada_por, self.user_camf)
        r4 = c.get(url, filtro)
        blocos = {b['rotulo']: b for b in r4.context['blocos_view']}
        self.assertEqual(len(blocos['Anexo I.1']['linhas']), 1)   # continua visível
        self.assertIsNone(blocos['Anexo I.1']['resultado'])
        self.assertContains(r4, 'Reconsiderar')

        c.post(reverse('portal:revisao_desconsiderar'), {**base, 'acao': 'reconsiderar'})
        self.assertFalse(meta_nao_entregue_desconsiderada.objects.exists())

    def test_desconsiderar_sem_justificativa_e_recusado(self):
        r = self.entrar(self.user_camf).post(reverse('portal:revisao_desconsiderar'), {
            'regiao': self.r3.id, 'periodo': '1º Trimestre de 2026', 'meta_id': self.meta_pad.id,
            'periodo_meta': '2026-02', 'acao': 'rascunho', 'justificativa': '  '}, follow=True)
        self.assertContains(r, 'Escreva uma justificativa')
        self.assertFalse(meta_nao_entregue_desconsiderada.objects.exists())


class ComentarioDaAtiNaRevisao(MonitoramentoBase):
    """Achado do João, 03/11/2026: o comentário da ATI sobre entregas e evidências (e contestação
    da data/quantidade revisada) não aparecia em nenhuma tela da CAMF."""

    def setUp(self):
        super().setUp()
        self.reg = registro_entrega.objects.create(
            id_externo='com1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-10', dt_prevista='2026-10-10', n_entrega=1,
            situacao_execucao='concluida', dt_entrega='2026-10-05', enviado_em=timezone.now(),
            comentario_entrega_ati='Anexei a ata assinada da reunião.')

    def test_avaliacao_da_meta_mostra_o_comentario(self):
        r = self.entrar(self.user_camf).get(reverse('portal:revisao_detalhe', args=[self.reg.pk]))
        self.assertContains(r, 'Comentário da ATI sobre a entrega')
        self.assertContains(r, 'Anexei a ata assinada da reunião.')

    def test_nome_unico_mesmo_com_data_revisada(self):
        """Pedido do João, 03/11/2026: sempre "Comentário da ATI sobre a entrega" — sem
        "Contestação"; o destaque vem de ser comentário novo depois de uma devolutiva."""
        self.reg.dt_entrega_revisada = '2026-10-20'
        self.reg.save()
        r = self.entrar(self.user_camf).get(reverse('portal:revisao_detalhe', args=[self.reg.pk]))
        self.assertContains(r, 'Comentário da ATI sobre a entrega')
        self.assertNotContains(r, 'Contestação da ATI')

    def test_registro_da_ati_mostra_o_comentario(self):
        r = self.entrar(self.user_camf).get(reverse('portal:revisao_individual', args=[self.reg.pk]))
        self.assertContains(r, 'Comentário da ATI sobre a entrega')
        self.assertContains(r, 'Anexei a ata assinada da reunião.')


class DesconsiderarNaAvaliacaoDaMeta(MonitoramentoBase):
    """03/11/2026: na Avaliação da Meta, o desconsiderar nasce como rascunho junto da revisão e
    passa a valer na devolução à ATI; a ATI só vê depois de confirmado."""

    def setUp(self):
        super().setUp()
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-10-10')
        self.reg = registro_entrega.objects.create(
            id_externo='desc1', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-10', dt_prevista='2026-10-10', n_entrega=1,
            situacao_execucao='concluida', dt_entrega='2026-10-05', nota_item=Decimal('8.00'),
            enviado_em=timezone.now())

    def _salvar_revisao(self, **extra):
        return self.entrar(self.user_camf).post(
            reverse('portal:revisao_detalhe', args=[self.reg.pk]),
            {'status': 'validado', 'comentario': '', **extra}, follow=True)

    def test_rascunho_na_revisao_e_confirmado_na_devolucao(self):
        self._salvar_revisao(desconsiderar='1', justificativa_desconsiderar='Ficha de teste da ATI.')
        d = meta_nao_entregue_desconsiderada.objects.get()
        self.assertEqual((d.registro_entrega, d.periodo_avaliatorio, d.confirmada_em),
                         (self.reg, '2026-10', None))
        self.entrar(self.user_camf).post(reverse('portal:revisao_devolver'), {
            'periodo': '2026-10', 'devolver': [str(self.reg.pk)]})
        d.refresh_from_db()
        self.assertIsNotNone(d.confirmada_em)
        self.assertEqual(d.confirmada_por, self.user_camf)

    def test_desmarcar_apaga_o_rascunho(self):
        self._salvar_revisao(desconsiderar='1', justificativa_desconsiderar='Ficha de teste da ATI.')
        self._salvar_revisao()
        self.assertFalse(meta_nao_entregue_desconsiderada.objects.exists())

    def test_sem_justificativa_nao_salva_nada(self):
        r = self._salvar_revisao(desconsiderar='1', justificativa_desconsiderar='')
        self.assertContains(r, 'Escreva a justificativa para desconsiderar')
        self.assertFalse(meta_nao_entregue_desconsiderada.objects.exists())
        self.reg.refresh_from_db()
        self.assertEqual(self.reg.status, 'pendente')

    def test_ati_so_ve_depois_de_confirmada(self):
        d = meta_nao_entregue_desconsiderada.objects.create(
            meta_padrao_monitoramento=self.meta_pad, regiao=self.r3, periodo_avaliatorio='2026-10',
            justificativa='Ficha de teste da ATI.', usuario=self.user_camf, registro_entrega=self.reg)
        c = self.entrar(self.user_nacab)
        r = c.get(reverse('portal:relatorio'), {'mes': '2026-10'})
        self.assertNotContains(r, 'Desconsiderada pela CAMF')
        d.confirmada_em, d.confirmada_por = timezone.now(), self.user_camf
        d.save()
        r = c.get(reverse('portal:relatorio'), {'mes': '2026-10'})
        self.assertContains(r, 'Desconsiderada pela CAMF')
        self.assertContains(r, 'Ficha de teste da ATI.')


class EntregaConcluidaAntesDoVencimento(MonitoramentoBase):
    """Achado do João, 29/10/2026 (contagem dupla): a janela deixa concluir uma entrega datada
    antes do mês do vencimento (ex. meta 4 do padrão, vence 31/12, janela desde setembro). A
    ficha concluída contava pelo mês do relatório e o vencimento, sem ficha no próprio mês, virava
    "Não entregue" com nota 0 — a mesma entrega duas vezes. Agora a entrega com data conta pelo
    vencimento (`dt_prevista`), em qualquer mês da janela."""

    PERIODOS_Q3 = ['2026-07', '2026-08', '2026-09']
    PERIODOS_Q4 = ['2026-10', '2026-11', '2026-12']
    DEPOIS_DO_PRAZO_Q4 = datetime(2027, 2, 10, 12, 0)   # prazo-limite do 4º tri: 22/01/2027

    def setUp(self):
        super().setUp()
        meta_prazo.objects.create(
            meta_padrao_monitoramento=self.meta_pad, n_entrega=1, data_prevista='2026-12-31')

    def _concluida(self, periodo, dt_entrega, **extra):
        return registro_entrega.objects.create(
            id_externo=f'ant-{periodo}', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio=periodo, dt_prevista=date(2026, 12, 31), n_entrega=1,
            situacao_execucao='concluida', dt_entrega=dt_entrega, nota_item=Decimal('8.00'),
            nota_item_sem_pesquisa=Decimal('9.00'), **extra)

    def test_concluida_antes_no_mesmo_trimestre_conta_uma_vez(self):
        self._concluida('2026-10', '2026-10-20')
        with mock.patch('django.utils.timezone.now', return_value=self.DEPOIS_DO_PRAZO_Q4):
            self.assertEqual(_metas_nao_entregues(self.r3, '4º Trimestre de 2026', 'padrao', self.PERIODOS_Q4), [])
            blocos, resultados, _ = _notas_do_trimestre(self.r3, '4º Trimestre de 2026', 'padrao', self.PERIODOS_Q4)
        self.assertEqual([l['tipo'] for l in blocos['anexo_i1']], ['registro'])
        self.assertEqual(resultados['anexo_i1'], Decimal('8.00'))

    def test_concluida_no_trimestre_anterior_conta_no_do_vencimento(self):
        self._concluida('2026-09', '2026-09-20')
        blocos_q3, resultados_q3, _ = _notas_do_trimestre(self.r3, '3º Trimestre de 2026', 'padrao', self.PERIODOS_Q3)
        self.assertEqual(blocos_q3['anexo_i1'], [])
        self.assertIsNone(resultados_q3['anexo_i1'])
        with mock.patch('django.utils.timezone.now', return_value=self.DEPOIS_DO_PRAZO_Q4):
            blocos_q4, resultados_q4, _ = _notas_do_trimestre(self.r3, '4º Trimestre de 2026', 'padrao', self.PERIODOS_Q4)
        self.assertEqual([l['tipo'] for l in blocos_q4['anexo_i1']], ['registro'])
        self.assertEqual(resultados_q4['anexo_i1'], Decimal('8.00'))

    def test_antecipada_aparece_so_como_informacao_no_trimestre_da_entrega(self):
        self._concluida('2026-09', '2026-09-20')
        fora_q3 = _entregas_atrasadas_fora_do_trimestre(self.r3, 'padrao', self.PERIODOS_Q3)
        self.assertEqual([l['motivo'] for l in fora_q3['anexo_i1']], ['antecipada'])
        fora_q4 = _entregas_atrasadas_fora_do_trimestre(self.r3, 'padrao', self.PERIODOS_Q4)
        self.assertEqual(fora_q4['anexo_i1'], [])

        c = self.entrar(self.user_camf)
        r = c.get(reverse('portal:revisao_consolidado'), {'regiao': self.r3.id, 'periodo': '3º Trimestre de 2026'})
        self.assertContains(r, 'concluída antes do prazo, conta na nota do trimestre do vencimento')

    def test_concluida_no_mes_do_vencimento_segue_igual(self):
        self._concluida('2026-12', '2026-12-15')
        with mock.patch('django.utils.timezone.now', return_value=self.DEPOIS_DO_PRAZO_Q4):
            self.assertEqual(_metas_nao_entregues(self.r3, '4º Trimestre de 2026', 'padrao', self.PERIODOS_Q4), [])
            _blocos, resultados, _ = _notas_do_trimestre(self.r3, '4º Trimestre de 2026', 'padrao', self.PERIODOS_Q4)
        self.assertEqual(resultados['anexo_i1'], Decimal('8.00'))

    def test_marca_de_antecipada_so_quando_concluida_antes_do_mes_do_vencimento(self):
        self.assertTrue(self._concluida('2026-10', '2026-10-20').entrega_antecipada)
        reg = registro_entrega.objects.get(periodo_avaliatorio='2026-10')
        reg.situacao_execucao = 'em_andamento'
        self.assertFalse(reg.entrega_antecipada)
        self.assertFalse(self._concluida('2026-12', '2026-12-15').entrega_antecipada)

    def test_revisao_da_camf_mostra_que_a_entrega_e_antecipada(self):
        reg = self._concluida('2026-09', '2026-09-20', enviado_em=timezone.now())
        c = self.entrar(self.user_camf)
        r = c.get(reverse('portal:revisao_detalhe', args=[reg.pk]))
        self.assertContains(r, 'Entrega antecipada')
        self.assertContains(r, 'Esta ficha não entra na nota do 3º Trimestre de 2026')
        r = c.get(reverse('portal:revisao'), {'aba': 'pendentes'})
        self.assertContains(r, 'Antecipada · vence em 31/12/2026')

    def test_ficha_da_ati_leva_os_dados_do_aviso_de_antecipada(self):
        reg = self._concluida('2026-10', '2026-10-20')
        c = self.entrar(self.user_nacab)
        r = c.get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertContains(r, 'id="aviso-antecipada-exec"')
        self.assertContains(r, 'data-vencimento="2026-12-31"')
        self.assertContains(r, 'data-mes-relatorio="2026-10"')
        self.assertContains(r, 'data-grupo="padrao"')

    def test_sem_conclusao_continua_nao_entregue_definitivo(self):
        registro_entrega.objects.create(
            id_externo='ant-and', origem='NACAB-R3', meta_padrao_monitoramento=self.meta_pad,
            regiao=self.r3, periodo_avaliatorio='2026-10', dt_prevista=date(2026, 12, 31), n_entrega=1,
            situacao_execucao='em_andamento')
        with mock.patch('django.utils.timezone.now', return_value=self.DEPOIS_DO_PRAZO_Q4):
            nao_entregues = _metas_nao_entregues(self.r3, '4º Trimestre de 2026', 'padrao', self.PERIODOS_Q4)
        self.assertEqual(len(nao_entregues), 1)
        self.assertTrue(nao_entregues[0]['definitivo'])


class PeriodoDeTesteR1R2(MonitoramentoBase):
    """29/10/2026: o 3º trimestre de 2026 da R1/R2 (ago–out) é avaliado pelo sistema legado;
    outubro fica aberto no sistema novo só para a ATI testar. A nota que aparecer não vale."""

    def test_regra_do_trimestre_de_teste(self):
        self.assertTrue(cat.trimestre_de_teste('r1r2', '3º Trimestre de 2026'))
        self.assertFalse(cat.trimestre_de_teste('r1r2', '4º Trimestre de 2026'))
        self.assertFalse(cat.trimestre_de_teste('padrao', '3º Trimestre de 2026'))

    def test_meses_do_legado_nao_entram_no_quadro_do_trimestre(self):
        """Agosto e setembro do trimestre de teste da R1/R2 não têm como ser registrados no
        sistema novo: não aparecem nem como "Em branco", nem como "Não entregue" depois do prazo."""
        from camf.models import meta_padrao_monitoramento
        from ati_camf.models import regiao
        r2 = regiao.objects.create(codigo='R2', nome='Região 2', grupo_plano_trabalho='r1r2')
        meta4 = meta_padrao_monitoramento.objects.create(
            grupo_plano_trabalho='r1r2', codigo='4', descricao='Transporte', produto_principal='Lista', peso=1)
        for n, data in enumerate(('2026-08-31', '2026-09-30', '2026-10-31'), start=1):
            meta_prazo.objects.create(meta_padrao_monitoramento=meta4, n_entrega=n, data_prevista=data)
        periodos = ['2026-08', '2026-09', '2026-10']
        with mock.patch.dict(cat.PRIMEIRO_MES_SISTEMA, {'r1r2': (2026, 10)}),                 mock.patch('django.utils.timezone.now', return_value=datetime(2026, 12, 10, 12, 0)):
            linhas = _metas_nao_entregues(r2, '3º Trimestre de 2026', 'r1r2', periodos)
        self.assertEqual([l['periodo'] for l in linhas], ['2026-10'])

    def test_consolidado_avisa_so_no_trimestre_de_teste_da_r1r2(self):
        from ati_camf.models import instituicao, instituicao_regiao, regiao
        r2 = regiao.objects.create(codigo='R2', nome='Região 2', grupo_plano_trabalho='r1r2')
        adai = instituicao.objects.create(nome='ADAI', perc_inss_terceiros=Decimal('0.2'))
        instituicao_regiao.objects.create(instituicao=adai, regiao=r2, dt_inicio=date(2025, 8, 1))
        c = self.entrar(self.user_camf)
        url = reverse('portal:revisao_consolidado')
        self.assertContains(c.get(url, {'regiao': r2.id, 'periodo': '3º Trimestre de 2026'}), 'Período de teste')
        self.assertNotContains(c.get(url, {'regiao': r2.id, 'periodo': '4º Trimestre de 2026'}), 'Período de teste')
        self.assertNotContains(c.get(url, {'regiao': self.r3.id, 'periodo': '3º Trimestre de 2026'}), 'Período de teste')


class ParMeta7Complementar(MonitoramentoBase):
    """Decisão do João, 29/10/2026: a meta 7 e a 17 (padrão) / 14 (R1/R2) são complementares nos
    processos decisórios 1 a 3. Uma concluída no trimestre, a outra do mesmo processo passa a ser
    cobrada no mesmo trimestre — nos dois sentidos. Plano Participativo e Assembleia Final fora."""

    Q4 = ['2026-10', '2026-11', '2026-12']

    def setUp(self):
        super().setUp()
        from camf.models import meta_padrao_monitoramento
        for n in range(1, 6):
            meta_prazo.objects.create(meta_padrao_monitoramento=self.meta_pad, n_entrega=n,
                                      data_prevista=None, rotulo=f'({n}) Processo {n}')
        self.meta17 = meta_padrao_monitoramento.objects.create(
            grupo_plano_trabalho='padrao', codigo='17', descricao='Material para a decisão',
            produto_principal='Material', peso=1, sugere_processo_de=self.meta_pad)
        for n in range(1, 4):
            meta_prazo.objects.create(meta_padrao_monitoramento=self.meta17, n_entrega=n,
                                      data_prevista=None, rotulo=f'({n}) Processo {n}')

    def _ficha(self, meta, n, execucao='concluida', periodo='2026-10'):
        return registro_entrega.objects.create(
            id_externo=f'par-{meta.codigo}-{n}-{execucao}', origem='NACAB-R3', meta_padrao_monitoramento=meta,
            regiao=self.r3, periodo_avaliatorio=periodo, n_entrega=n, situacao_execucao=execucao,
            dt_entrega='2026-10-20', nota_item=Decimal('8.00'))

    def _pendentes(self):
        return [l for l in _metas_nao_entregues(self.r3, '4º Trimestre de 2026', 'padrao', self.Q4)
                if l.get('observacao')]

    def test_meta_7_concluida_cobra_a_17_do_mesmo_processo(self):
        self._ficha(self.meta_pad, 2)
        linhas = self._pendentes()
        self.assertEqual([(l['meta'].codigo, l['situacao']) for l in linhas], [('17', 'sem_registro')])
        self.assertIn('Complementar à meta 7', linhas[0]['observacao'])

    def test_caminho_inverso_17_concluida_cobra_a_7(self):
        self._ficha(self.meta17, 1)
        self.assertEqual([l['meta'].codigo for l in self._pendentes()], ['7'])

    def test_meta_7_desconsiderada_nao_cobra_a_17(self):
        """Decisão do João (03/11/2026): concluída e desconsiderada, a meta deixa de cobrar a outra
        do par; enquanto for rascunho, ainda cobra."""
        self._ficha(self.meta_pad, 2)
        d = meta_nao_entregue_desconsiderada.objects.create(
            meta_padrao_monitoramento=self.meta_pad, regiao=self.r3, periodo_avaliatorio='2026-10',
            justificativa='Processo de teste.', usuario=self.user_camf)
        self.assertEqual([l['meta'].codigo for l in self._pendentes()], ['17'])
        d.confirmada_em = timezone.now()
        d.save()
        self.assertEqual(self._pendentes(), [])

    def test_17_em_andamento_vira_nao_entregue_provisorio(self):
        self._ficha(self.meta_pad, 2)
        self._ficha(self.meta17, 2, execucao='em_andamento')
        linha = self._pendentes()[0]
        self.assertEqual((linha['situacao'], linha['definitivo']), ('nao_entregue', False))

    def test_as_duas_concluidas_nao_cobram_nada(self):
        self._ficha(self.meta_pad, 3)
        self._ficha(self.meta17, 3)
        self.assertEqual(self._pendentes(), [])

    def test_plano_participativo_e_assembleia_ficam_fora(self):
        self._ficha(self.meta_pad, 4)
        self._ficha(self.meta_pad, 5)
        self.assertEqual(self._pendentes(), [])

    def test_depois_do_prazo_vira_zero_definitivo_na_nota(self):
        self._ficha(self.meta_pad, 2)
        with mock.patch('django.utils.timezone.now', return_value=datetime(2027, 2, 10, 12, 0)):
            blocos, _r, _s = _notas_do_trimestre(self.r3, '4º Trimestre de 2026', 'padrao', self.Q4)
        linha = next(l for l in blocos['anexo_i1'] if l['tipo'] == 'nao_entregue')
        self.assertEqual(linha['meta'], self.meta17)
        self.assertTrue(linha['definitivo'])
        self.assertEqual(linha['nota_contribuicao'], Decimal('0'))

    def test_ficha_leva_os_dados_do_aviso_do_par(self):
        from portal.relatorio import _avisos_sem_data
        avisos = _avisos_sem_data('padrao')
        self.assertEqual(avisos[self.meta_pad.id], {'par': '17', 'processos': [1, 2, 3]})
        self.assertEqual(avisos[self.meta17.id], {'par': '7', 'processos': [1, 2, 3]})
        reg = self._ficha(self.meta_pad, 2, execucao='em_andamento')
        r = self.entrar(self.user_nacab).get(reverse('portal:relatorio_editar', args=[reg.pk]))
        self.assertContains(r, 'data-sem-data="1"')
        self.assertContains(r, 'data-par="17"')
        self.assertContains(r, 'data-par-processos="1,2,3"')


class EntregaCumpridaNoLegado(MonitoramentoBase):
    """Decisão do João, 29/10/2026: a meta 14 do padrão (reuniões para a manifestação técnica da
    EG, 30/11/2026) já foi entregue no sistema legado — não aparece no sistema novo, nem gera
    "Não entregue". A mesma reunião na R1/R2 (meta 16) continua valendo.
    23/11/2026 (Paulo): a trava passou a ser por REGIÃO — vale para R4/R5 (Guaicuy); a NACAB (R3)
    registra a meta 14 pelo sistema."""

    def setUp(self):
        super().setUp()
        from camf.models import meta_padrao_monitoramento
        self.meta14 = meta_padrao_monitoramento.objects.create(
            grupo_plano_trabalho='padrao', codigo='14', descricao='Reuniões EG', produto_principal='Ata', peso=1)
        meta_prazo.objects.create(meta_padrao_monitoramento=self.meta14, n_entrega=1, data_prevista='2026-11-30')
        self.meta16_r1r2 = meta_padrao_monitoramento.objects.create(
            grupo_plano_trabalho='r1r2', codigo='16', descricao='Reuniões EG', produto_principal='Ata', peso=1)
        meta_prazo.objects.create(meta_padrao_monitoramento=self.meta16_r1r2, n_entrega=1, data_prevista='2026-11-30')

    def test_meta_14_do_padrao_nao_aparece_nem_vira_nao_entregue_na_r4(self):
        self.assertNotIn(self.meta14, cat.metas_do_mes_com_preview(2026, 11, self.r4))
        with mock.patch('django.utils.timezone.now', return_value=datetime(2027, 2, 10, 12, 0)):
            linhas = _metas_nao_entregues(self.r4, '4º Trimestre de 2026', 'padrao',
                                          ['2026-10', '2026-11', '2026-12'])
        self.assertNotIn(self.meta14, [l['meta'] for l in linhas])

    def test_meta_14_abre_para_a_nacab_r3(self):
        self.assertIn(self.meta14, cat.metas_do_mes_com_preview(2026, 11, self.r3))
        self.assertIn(self.meta14, [p.meta_padrao_monitoramento
                                    for p in cat.prazos_do_mes(2026, 11, 'padrao', self.r3)])

    def test_sem_regiao_mantem_a_trava(self):
        self.assertNotIn(self.meta14, [p.meta_padrao_monitoramento
                                       for p in cat.prazos_do_mes(2026, 11, 'padrao')])

    def test_meta_16_da_r1r2_continua_valendo(self):
        self.assertIn(self.meta16_r1r2,
                      [p.meta_padrao_monitoramento for p in cat.prazos_do_mes(2026, 11, 'r1r2')])

    def test_metas_1_2_e_16_da_r1r2_abrem_em_outubro(self):
        """Decisão do João, 29/10/2026 (`cat.ABERTURA_ANTECIPADA`): pela regra, abririam só em
        novembro, início do trimestre da R1/R2."""
        from camf.models import meta_padrao_monitoramento
        meta1, _ = meta_padrao_monitoramento.objects.get_or_create(
            grupo_plano_trabalho='r1r2', codigo='1',
            defaults={'descricao': 'Formação', 'produto_principal': 'Lista', 'peso': 2})
        meta_prazo.objects.filter(meta_padrao_monitoramento=meta1).delete()
        meta_prazo.objects.create(meta_padrao_monitoramento=meta1, n_entrega=1, data_prevista='2026-08-31')
        meta_prazo.objects.create(meta_padrao_monitoramento=meta1, n_entrega=2, data_prevista='2026-12-30')
        abertas_outubro = {p.meta_padrao_monitoramento for p in cat.prazos_do_mes(2026, 10, 'r1r2')}
        self.assertIn(self.meta16_r1r2, abertas_outubro)
        self.assertIn(meta1, abertas_outubro)
        self.assertNotIn(meta1, {p.meta_padrao_monitoramento for p in cat.prazos_do_mes(2026, 9, 'r1r2')})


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
