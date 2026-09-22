# -*- coding: utf-8 -*-
"""Cada um vê e grava o que é seu — e a CAMF não se disfarça de ATI.

Os dois defeitos que estes testes travam aconteceram de verdade:

1. **A CAMF aparecendo como "ADAI"** (15/09/2026, visto pelo Paulo em produção). `instituicao_atual`
   era `insts.first()`, e para superusuário `instituicoes_do_usuario` devolve TODAS — `.first()`
   dava a primeira em ordem alfabética. O rodapé da barra lateral escrevia
   "ADAI · Termo de Compromisso 2025–2027" para quem é da CAMF.
2. **A importação atribuindo tudo à primeira ATI** (mesmo dia, mais grave e ninguém tinha visto):
   `inst_padrao = str(insts.first().id)` fazia a planilha de um usuário da CAMF nascer atribuída
   à ADAI, em silêncio.

O segundo é o padrão que mais se repetiu neste projeto: **dado errado gravado sem aviso**. Por isso
os testes aqui verificam tanto o que a tela MOSTRA quanto o que o sistema GRAVA.
"""
from decimal import Decimal

from django.urls import reverse

from ati_acomp.models import fornecedor, lancamento
from ati_orc.models import atividade
from portal.tabelas import TABELAS
from portal.views import escopo_do_usuario, instituicoes_do_usuario

from .base import BLOCO_GUAICUY, CenarioPortal


class QuemVeOQue(CenarioPortal):

    def test_ati_enxerga_apenas_a_propria_instituicao(self):
        self.assertEqual(
            list(instituicoes_do_usuario(self.user_nacab).values_list('nome', flat=True)),
            ['NACAB'])
        self.assertEqual(
            list(instituicoes_do_usuario(self.user_guaicuy).values_list('nome', flat=True)),
            ['Guaicuy'])

    def test_camf_enxerga_todas(self):
        self.assertEqual(instituicoes_do_usuario(self.user_camf).count(), 2)


class RotuloDaInstituicao(CenarioPortal):
    """O bug do "ADAI": a tela não pode dar à CAMF o nome da primeira ATI da lista."""

    def test_ati_ve_o_nome_da_propria_instituicao(self):
        escopo = escopo_do_usuario(self.user_nacab, instituicoes_do_usuario(self.user_nacab))
        self.assertEqual(escopo.nome, 'NACAB')

    def test_camf_nao_recebe_instituicao_nenhuma(self):
        escopo = escopo_do_usuario(self.user_camf, instituicoes_do_usuario(self.user_camf))
        self.assertIsNone(
            escopo,
            'Quem é is_staff não tem instituição. Se isto voltar a devolver um registro, a tela '
            'passa a exibir o nome da primeira ATI em ordem alfabética para o pessoal da CAMF.')

    def test_o_nome_da_primeira_ati_nao_aparece_na_tela_da_camf(self):
        """O teste que reproduz exatamente o que o Paulo viu."""
        r = self.entrar(self.user_camf).get(reverse('portal:dashboard'))
        html = r.content.decode('utf-8')
        # Confere as DUAS, em vez da que por acaso é a primeira em ordem alfabética. A versão
        # anterior deste teste checava só uma, e como "Guaicuy" vem antes de "NACAB", a checagem
        # apontava para o nome errado: o bug passaria.
        #
        # E a topbar é onde ele aparecia — por isso o recorte, e não a página inteira: a tabela de
        # planos do dashboard lista os planos da ATI legitimamente quando quem olha é a CAMF.
        topbar = html[html.index('<header class="topbar">'):html.index('</header>')]
        for nome_ati in ('NACAB', 'Guaicuy'):
            self.assertNotIn(
                nome_ati, topbar,
                f'A topbar da CAMF está exibindo "{nome_ati}" — é o bug de 15/09/2026, em que '
                f'aparecia "ADAI" para quem é da CAMF.')
        self.assertIn('user.camf', topbar,
                      'sem instituição, quem identifica é o nome de usuário')

    def test_a_ati_continua_vendo_o_proprio_nome_na_topbar(self):
        r = self.entrar(self.user_nacab).get(reverse('portal:dashboard'))
        html = r.content.decode('utf-8')
        topbar = html[html.index('<header class="topbar">'):html.index('</header>')]
        self.assertIn('NACAB', topbar, 'a ATI deixou de ver a própria instituição na topbar')

    def test_subtitulo_nao_deixa_travessao_solto(self):
        """Sem instituição, o subtítulo do dashboard não pode começar com "— "."""
        html = self.entrar(self.user_camf).get(reverse('portal:dashboard')).content.decode('utf-8')
        self.assertNotIn('>— ', html)
        self.assertNotIn('> — ', html)


class DadoDeOutraAti(CenarioPortal):
    """Uma ATI não lista nem alcança o dado da outra."""

    def test_a_listagem_de_uma_ati_nao_traz_plano_da_outra(self):
        html = self.entrar(self.user_nacab).get(reverse('portal:dashboard')).content.decode('utf-8')
        self.assertIn('Anexo I.1 - NACAB (R3) 2025-2027', html)
        self.assertNotIn('Guaicuy', html,
                         'o dashboard da NACAB trouxe algo do Guaicuy')

    def test_contagem_de_metas_e_por_instituicao(self):
        """A NACAB tem 1 meta e a Guaicuy tem 2. Nenhuma pode ver o total das duas."""
        r = self.entrar(self.user_nacab).get(reverse('portal:dashboard'))
        self.assertEqual(r.context['num_metas'], 1)
        r = self.entrar(self.user_guaicuy).get(reverse('portal:dashboard'))
        self.assertEqual(r.context['num_metas'], 2)


class PrecisaEstarLogado(CenarioPortal):
    """Nenhuma tela do portal responde a quem não entrou."""

    def test_todas_as_telas_redirecionam_o_anonimo_para_o_login(self):
        self.client.logout()
        telas = ['dashboard', 'atividades', 'conferencia', 'orcamento', 'acompanhamento', 'rh',
                 'enviar', 'alterar_senha']
        for nome in telas:
            with self.subTest(tela=nome):
                r = self.client.get(reverse(f'portal:{nome}'))
                self.assertEqual(r.status_code, 302, f'{nome} respondeu sem login')
                self.assertIn(reverse('portal:login'), r.url)


class LancamentoSemContaBancariaContinuaVisivel(CenarioPortal):
    """O terceiro caso do mesmo padrão: dado gravado com sucesso e invisível depois.

    `lancamento.conta_bancaria` virou opcional em 14/09/2026 para destravar as ATIs, mas o escopo
    da tabela continuou apontando para `conta_bancaria__plano__instituicao`. Esse filtro é um
    INNER JOIN: com a conta nula a linha não sobrevive ao join. O lançamento gravava, a tela dizia
    que deu certo, e ele não aparecia em lugar nenhum — nem na listagem, nem no editar, nem no
    apagar (`views.py` 242, 385 e 405 passam todos pelo mesmo queryset), nem para a ATI nem para a
    CAMF. Corrigido em 22/09/2026 para `atividade__plano__instituicao`, que é obrigatória.
    """

    def _lancamento(self, conta=None):
        ativ = atividade.objects.create(
            id=BLOCO_GUAICUY * 1000000 + 93, plano=self.plano_guaicuy_r4,
            meta=self.meta_guaicuy_r4, regiao=self.r4, descricao='para o escopo',
            dt_inicio='2026-05-01', dt_fim='2027-08-31', situacao_atividade=self.situacao,
            classificacao_atividade=self.classificacao)
        forn = fornecedor.objects.create(
            id=BLOCO_GUAICUY * 1000000 + 2, instituicao=self.guaicuy, cnpj='12345678000199',
            nome='Fornecedor do escopo', cidade='Belo Horizonte', sigla_estado='MG', cep='30110001')
        return lancamento.objects.create(
            id=BLOCO_GUAICUY * 1000000 + 2, conta_bancaria=conta, fornecedor=forn,
            descricao='Despesa sem conta', dt_lancamento='2026-06-10', competencia='202606',
            num_documento='NF-2', valor_lancamento=Decimal('100.00'),
            valor_atividade=Decimal('100.00'), indica_dispendio=1, rubrica_ati='RH',
            atividade=ativ)

    def _visiveis(self, user):
        return TABELAS['lancamento'].queryset_da_instituicao(instituicoes_do_usuario(user))

    def test_a_ati_que_enviou_enxerga_o_proprio_lancamento(self):
        l = self._lancamento()
        self.assertIn(l, self._visiveis(self.user_guaicuy),
                      'lançamento sem conta bancária gravou e sumiu da tela de quem o enviou')

    def test_a_camf_tambem_enxerga(self):
        l = self._lancamento()
        self.assertIn(l, self._visiveis(self.user_camf))

    def test_a_outra_ati_continua_sem_ver(self):
        """A correção não pode ter alargado o escopo: o dono agora vem da atividade, mas é o mesmo."""
        l = self._lancamento()
        self.assertNotIn(l, self._visiveis(self.user_nacab))
