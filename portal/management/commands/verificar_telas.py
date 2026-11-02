# -*- coding: utf-8 -*-
"""Renderiza TODAS as telas do portal e recusa sintaxe de template vazando para a tela.

POR QUE ISTO EXISTE
-------------------
Em 14/09/2026 três comentários `{# ... #}` multi-linha estavam sendo **renderizados como texto**
nas telas de Orçamento e de Envio: a ATI lia nota interna minha no lugar do conteúdo. Corrigi, e
escrevi no commit que `{# #}` é comentário de UMA LINHA, que em bloco multi-linha não fecha.

Em 15/09 eu repeti o mesmo erro, em oito lugares novos — um deles no parcial usado por TODAS as
telas de tabela. Quem descobriu foi o Paulo, olhando produção.

Duas vezes o mesmo defeito significa que revisar com o olho não funciona. Este comando é a trava:
sobe cada tela, olha o HTML que sai e falha se encontrar `{#`, `{%` ou `{{` no corpo. Roda em
segundos, contra o banco local, sem gravar nada.

RODE ANTES DE TODO DEPLOY. É mais rápido que abrir o navegador e pega justamente o erro que o
navegador mostra e a leitura do código não.

    manage.py verificar_telas
"""
from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.template.loader import render_to_string
from django.test import Client
from django.urls import reverse

from portal.tabelas import TABELAS
from portal.views import GRUPO_GESTOR_ATI, e_gestor

# O que NUNCA pode aparecer no HTML entregue. `{#` é o caso real que aconteceu duas vezes; os
# outros dois pegam tag e variável que não foram processadas (erro de digitação em `{% if %}`,
# `{{ variavel` sem fechar), que apareceriam como texto do mesmo jeito.
PROIBIDOS = ('{#', '{%', '{{')

# Telas fixas, pelo NOME da rota — nunca por URL escrita à mão, que silenciosamente deixa de
# existir quando a rota muda e o teste passa a não testar nada.
TELAS_FIXAS = ['dashboard', 'atividades', 'conferencia', 'orcamento', 'acompanhamento', 'rh',
               'enviar', 'alterar_senha', 'espaco', 'relatorio']

# Telas que só a conta de ATI (uma instituição) abre com 200 — a CAMF, que enxerga as cinco, é
# redirecionada para a lista (registro por ATI). Ver portal/espaco.py e portal/relatorio.py.
TELAS_SO_ATI = ['espaco_novo', 'espaco_upload', 'relatorio_novo']

# Telas de erro, renderizadas pelo template (ver o fim de `handle`). `403_csrf` é a que o Django
# usa sozinho quando a verificação de CSRF falha.
ERROS = ['400.html', '403.html', '403_csrf.html', '404.html', '500.html', 'fora_do_ar.html']

# E, por tabela, as três telas parametrizadas. `rota_lista` é propriedade da própria `Tabela`,
# porque cada grupo tem a sua (orcamento_tabela / acompanhamento_tabela / rh_tabela).
ROTAS_POR_TABELA = ['grade', 'crud_novo', 'upload']


class Command(BaseCommand):
    help = 'Renderiza todas as telas do portal e falha se houver sintaxe de template na tela.'

    def add_arguments(self, parser):
        parser.add_argument('--usuario', default=None,
                            help='Usuário de ATI a usar. Padrão: o primeiro do grupo "ATI".')

    def handle(self, *args, **opts):
        settings.ALLOWED_HOSTS = list(settings.ALLOWED_HOSTS) + ['testserver']

        # De preferência um GESTOR: só ele abre a Conferência (02/11/2026). Sem gestor no banco,
        # qualquer conta de ATI — e a Conferência é pulada abaixo, não contada como falha.
        contas_ati = User.objects.filter(groups__name='ATI').order_by('username')
        ati = (User.objects.filter(username=opts['usuario']).first() if opts['usuario']
               else contas_ati.filter(groups__name=GRUPO_GESTOR_ATI).first() or contas_ati.first())
        if ati is None:
            self.stderr.write('Nenhum usuário do grupo "ATI" no banco — não há como renderizar '
                              'as telas como uma ATI vê.')
            raise SystemExit(1)
        staff = User.objects.filter(is_staff=True).order_by('username').first()

        falhas = []
        total = 0

        for rotulo_perfil, user in (('ATI', ati), ('CAMF (is_staff)', staff)):
            if user is None:
                continue
            self.stdout.write(f'\n=== como {rotulo_perfil}: {user.username}')
            c = Client()
            c.force_login(user)

            enderecos = [(nome, reverse(f'portal:{nome}')) for nome in TELAS_FIXAS]
            if not e_gestor(user):
                enderecos = [e for e in enderecos if e[0] != 'conferencia']
                self.stdout.write(f'  (conferencia pulada: {user.username} não é gestor da ATI)')
            if not user.is_staff:
                enderecos += [(nome, reverse(f'portal:{nome}')) for nome in TELAS_SO_ATI]
            for slug, tabela in TABELAS.items():
                enderecos.append((f'{slug} · lista',
                                  reverse(f'portal:{tabela.rota_lista}'.replace('portal:portal:', 'portal:'),
                                          kwargs={'tabela_slug': slug})))
                for rota in ROTAS_POR_TABELA:
                    if rota == 'grade' and not tabela.tem_grade:
                        continue
                    enderecos.append((f'{slug} · {rota}',
                                      reverse(f'portal:{rota}', kwargs={'tabela_slug': slug})))

            # "Preenchimento das ATIs" é só da CAMF — para a ATI é 404 de propósito, e isso
            # está nos testes, não aqui. Uma visão geral por ATI e cada tabela de uma delas.
            if user.is_staff:
                from ati_camf.blocos import BLOCOS
                for sigla in BLOCOS:
                    enderecos.append((f'preenchimento · {sigla}',
                                      reverse('portal:preenchimento_ati', args=[sigla.lower()])))
                primeira = min(BLOCOS, key=BLOCOS.get).lower()
                for slug in TABELAS:
                    enderecos.append((f'preenchimento · {slug}',
                                      reverse('portal:preenchimento_tabela', args=[primeira, slug])))

            for rotulo, url in enderecos:
                total += 1
                try:
                    r = c.get(url)
                except Exception as e:  # noqa: BLE001 — qualquer erro de render é falha de tela
                    falhas.append(f'{rotulo_perfil} · {rotulo}: exceção {type(e).__name__}: {e}')
                    self.stdout.write(f'  [ERRO ] {rotulo:<28} {type(e).__name__}')
                    continue

                if r.status_code != 200:
                    falhas.append(f'{rotulo_perfil} · {rotulo}: HTTP {r.status_code}')
                    self.stdout.write(f'  [{r.status_code}  ] {rotulo}')
                    continue

                html = r.content.decode('utf-8', 'replace')
                achados = [p for p in PROIBIDOS if p in html]
                if achados:
                    for p in achados:
                        i = html.index(p)
                        trecho = html[i:i + 110].replace('\n', ' ')
                        falhas.append(f'{rotulo_perfil} · {rotulo}: contém "{p}" -> {trecho}')
                    self.stdout.write(f'  [VAZOU] {rotulo:<28} {", ".join(achados)}')
                    continue

                if not settings.DEBUG and 'ambiente de desenvolvimento' in html:
                    falhas.append(f'{rotulo_perfil} · {rotulo}: faixa de desenvolvimento com '
                                  f'DEBUG=False')
                    self.stdout.write(f'  [FAIXA] {rotulo}')
                    continue

                self.stdout.write(f'  [ok   ] {rotulo}')

        # Telas de erro. Ficaram de fora até 28/09/2026, e foi por esse buraco que o comentário
        # multi-linha de `_erro.html` chegou à produção. Renderizadas direto pelo template, sem
        # rota: com DEBUG=True o Django mostraria a página técnica dele, não a nossa.
        self.stdout.write('\n=== telas de erro')
        for nome in ERROS:
            total += 1
            try:
                html = render_to_string(nome)
            except Exception as e:  # noqa: BLE001
                falhas.append(f'erro · {nome}: exceção {type(e).__name__}: {e}')
                self.stdout.write(f'  [ERRO ] {nome:<28} {type(e).__name__}')
                continue
            achados = [p for p in PROIBIDOS if p in html]
            if achados:
                for p in achados:
                    i = html.index(p)
                    falhas.append(f'erro · {nome}: contém "{p}" -> {html[i:i + 110]!r}')
                self.stdout.write(f'  [VAZOU] {nome:<28} {", ".join(achados)}')
                continue
            self.stdout.write(f'  [ok   ] {nome}')

        self.stdout.write('')
        self.stdout.write(f'{total} tela(s) renderizada(s)')
        if falhas:
            self.stderr.write('')
            self.stderr.write('FALHAS:')
            for f in falhas:
                self.stderr.write(f'  - {f}')
            raise SystemExit(1)
        self.stdout.write(self.style.SUCCESS('Nenhuma sintaxe de template vazando para a tela.'))
