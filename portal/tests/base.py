# -*- coding: utf-8 -*-
"""O cenário mínimo da suíte: duas ATIs reais, e uma delas com DUAS regiões.

POR QUE ESTE CENÁRIO, E NÃO UM MAIS SIMPLES
-------------------------------------------
Os defeitos que este sistema teve de verdade só aparecem com **mais de uma** instituição, e o pior
deles só com uma instituição de **duas regiões**:

  · uma ATI aceitando FK de outra                -> precisa de 2 ATIs
  · a CAMF aparecendo com o nome da primeira ATI -> precisa de 2 ATIs e ordem alfabética
  · atividade na região errada do próprio plano  -> precisa de 1 ATI com 2 regiões (o Guaicuy)

POR QUE OS NOMES SÃO OS REAIS (NACAB e Guaicuy), E NÃO FICTÍCIOS
----------------------------------------------------------------
Porque o **bloco de milhão é resolvido pelo NOME** da instituição (`ati_camf/blocos.py`:
`BLOCOS[inst.nome.upper()]`). Com nomes inventados, `faixa()` devolve `None`, o importador não tem
bloco a exigir e **a validação de bloco é silenciosamente pulada** — os dois testes de bloco
passavam a não testar nada. Foi exatamente o que aconteceu na primeira versão deste arquivo, que
usava "Alfa ATI" e "Zeta ATI": os testes falharam acusando que o id de outra ATI era aceito,
quando na verdade a checagem nem rodava.

Efeito colateral desejado: como os blocos são fatos (ADAI 1 · NACAB 2 · Guaicuy 4 · IBGP 5), se
alguém mudá-los sem decisão, estes testes acusam.

E a ordem alfabética continua servindo ao teste do bug da CAMF: "Guaicuy" vem antes de "NACAB",
então `.first()` devolve o Guaicuy — é o nome que não pode aparecer na tela de quem é da CAMF.
"""
from decimal import Decimal

from django.contrib.auth.models import Group, User
from django.test import TestCase

from ati_camf.blocos import BLOCOS
from ati_camf.models import (classificacao_atividade, instituicao, instituicao_regiao, plano,
                             regiao, rubrica_padrao, situacao_atividade, usuario_instituicao)
from ati_orc.models import meta

# Senha dos usuários do cenário. O valor é deliberadamente auto-descritivo: estes usuários vivem
# num SQLite em memória, destruído ao fim do processo, e não abrem nada. Escrito assim para que
# nem a varredura de pré-push nem quem estiver lendo confunda com credencial de verdade.
SENHA_DE_TESTE = 'apenas-para-teste-nao-e-credencial'

# Lidos da fonte única, não redigitados — é a regra do próprio projeto.
BLOCO_NACAB = BLOCOS['NACAB']
BLOCO_GUAICUY = BLOCOS['GUAICUY']


class CenarioPortal(TestCase):
    """Base das classes de teste. Monta o cenário uma vez por classe (`setUpTestData`)."""

    # Os cenários usam meses de 2026 anteriores ao lançamento (setembro, agosto…) para testar
    # outras regras. Os cortes do lançamento (29/10/2026) ficam desligados por padrão: sem primeiro
    # mês aberto (`cat.PRIMEIRO_MES_SISTEMA`) e com o corte de atrasadas de antes
    # (`cat.INICIO_CARRYOVER`). Quem testa os cortes liga com `CORTE_DE_MESES = True`.
    CORTE_DE_MESES = False

    def setUp(self):
        super().setUp()
        if not self.CORTE_DE_MESES:
            from datetime import date
            from unittest import mock
            from camf import catalogo_datas as cat
            for patcher in (mock.patch.dict(cat.PRIMEIRO_MES_SISTEMA, clear=True),
                            mock.patch.dict(cat.INICIO_CARRYOVER,
                                            {'padrao': date(2026, 9, 1), 'r1r2': date(2026, 8, 1)})):
                patcher.start()
                self.addCleanup(patcher.stop)

    @classmethod
    def setUpTestData(cls):
        # ---------------------------------------------------------------- catálogo
        cls.r3 = regiao.objects.create(codigo='R3', nome='Região 3')
        cls.r4 = regiao.objects.create(codigo='R4', nome='Região 4')
        cls.r5 = regiao.objects.create(codigo='R5', nome='Região 5')
        cls.situacao = situacao_atividade.objects.create(nome='Planejada')
        cls.classificacao = classificacao_atividade.objects.create(nome='Meio')
        cls.rubrica = rubrica_padrao.objects.create(nome='Recursos humanos', tipo='custeio')

        # ---------------------------------------------------------------- instituições
        cls.nacab = instituicao.objects.create(nome='NACAB',
                                               perc_inss_terceiros=Decimal('5.8'))
        cls.guaicuy = instituicao.objects.create(nome='Guaicuy',
                                                 perc_inss_terceiros=Decimal('5.8'))

        instituicao_regiao.objects.create(instituicao=cls.nacab, regiao=cls.r3,
                                          dt_inicio='2025-08-01')
        # o Guaicuy é o caso de duas regiões — o que motivou os 4 planos em 15/09/2026
        instituicao_regiao.objects.create(instituicao=cls.guaicuy, regiao=cls.r4,
                                          dt_inicio='2025-08-01')
        instituicao_regiao.objects.create(instituicao=cls.guaicuy, regiao=cls.r5,
                                          dt_inicio='2025-08-01')

        # ---------------------------------------------------------------- planos
        cls.plano_nacab = plano.objects.create(
            instituicao=cls.nacab, nome='Anexo I.1 - NACAB (R3) 2025-2027',
            tipo_plano='anexo_i1', valor_contratado=Decimal('13918612.41'), regiao=cls.r3)
        cls.plano_guaicuy_r4 = plano.objects.create(
            instituicao=cls.guaicuy, nome='Anexo I.1 - Guaicuy (R4) 2025-2027',
            tipo_plano='anexo_i1', valor_contratado=Decimal('0.00'), regiao=cls.r4)
        cls.plano_guaicuy_r5 = plano.objects.create(
            instituicao=cls.guaicuy, nome='Anexo I.1 - Guaicuy (R5) 2025-2027',
            tipo_plano='anexo_i1', valor_contratado=Decimal('0.00'), regiao=cls.r5)

        # ---------------------------------------------------------------- metas
        cls.meta_nacab = meta.objects.create(
            id=BLOCO_NACAB * 1000000 + 1, plano=cls.plano_nacab, codigo_local='1',
            descricao='Meta 1 da NACAB')
        # A MESMA numeração local nos dois planos do Guaicuy — é assim nos documentos reais de R4 e
        # R5, e é o que tornava os 2 planos impossíveis: colisão de (plano, codigo_local).
        cls.meta_guaicuy_r4 = meta.objects.create(
            id=BLOCO_GUAICUY * 1000000 + 1, plano=cls.plano_guaicuy_r4, codigo_local='7',
            descricao='Meta 7 do Guaicuy, em R4')
        cls.meta_guaicuy_r5 = meta.objects.create(
            id=BLOCO_GUAICUY * 1000000 + 2, plano=cls.plano_guaicuy_r5, codigo_local='7',
            descricao='Meta 7 do Guaicuy, em R5')

        # ---------------------------------------------------------------- usuários
        grupo_ati = Group.objects.create(name='ATI')
        Group.objects.create(name='CAMF')

        # `user_nacab` e `user_guaicuy` são GESTORES (desde 02/11/2026): a suíte inteira foi escrita
        # com eles fazendo tudo o que a ATI faz, inclusive enviar o relatório e abrir a
        # Conferência — que passaram a ser só do gestor. O que o analista NÃO pode é testado com
        # `analista_nacab`, só no grupo ATI (ver test_gestor.py).
        grupo_gestor = Group.objects.create(name='Gestor ATI')
        cls.user_nacab = User.objects.create_user('user.nacab', password=SENHA_DE_TESTE)
        cls.user_nacab.groups.add(grupo_ati, grupo_gestor)
        usuario_instituicao.objects.create(usuario=cls.user_nacab, instituicao=cls.nacab)

        cls.user_guaicuy = User.objects.create_user('user.guaicuy', password=SENHA_DE_TESTE)
        cls.user_guaicuy.groups.add(grupo_ati, grupo_gestor)
        usuario_instituicao.objects.create(usuario=cls.user_guaicuy, instituicao=cls.guaicuy)

        cls.analista_nacab = User.objects.create_user('analista.nacab', password=SENHA_DE_TESTE)
        cls.analista_nacab.groups.add(grupo_ati)
        usuario_instituicao.objects.create(usuario=cls.analista_nacab, instituicao=cls.nacab)

        # a CAMF: `is_staff` e sem vínculo de instituição, como as contas reais da equipe
        cls.user_camf = User.objects.create_user('user.camf', password=SENHA_DE_TESTE,
                                                 is_staff=True, is_superuser=True)

    # ------------------------------------------------------------------ atalhos
    def entrar(self, user):
        """Cliente autenticado. `force_login` para não depender da tela de login."""
        self.client.force_login(user)
        return self.client

    def dados_atividade(self, bloco, plano_obj, meta_obj, **extra):
        """Uma linha de atividade válida, do jeito que a ATI manda na importação."""
        dados = {
            'id': bloco * 1000000 + 1,
            'plano_id': plano_obj.id,
            'meta_id': meta_obj.id,
            'codigo': 'A1',
            'descricao': 'Atividade de teste',
            'dt_inicio': '2026-05-01',
            'dt_fim': '2027-08-31',
            'situacao_atividade_id': self.situacao.id,
            'classificacao_atividade_id': self.classificacao.id,
            'indica_ausencia_produto': 0,
            'indica_ausencia_indicador': 0,
        }
        dados.update(extra)
        return dados
