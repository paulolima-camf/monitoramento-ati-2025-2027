# -*- coding: utf-8 -*-
"""Toda tela do portal sobe, e nenhuma entrega sintaxe de template como texto.

ESTE É O TESTE QUE FALTAVA
--------------------------
Em 14/09/2026 três comentários `{# ... #}` multi-linha estavam sendo **renderizados como texto** na
tela da ATI. Corrigi e escrevi a lição no commit: o `{# #}` do Django é comentário de UMA LINHA;
em bloco multi-linha ele não fecha e o conteúdo aparece.

**Em 15/09 o mesmo erro voltou em oito lugares novos**, um deles no parcial que TODAS as telas de
tabela usam — e quem descobriu foi o Paulo, olhando produção. Duas vezes o mesmo defeito significa
que revisar com o olho não funciona.

O teste equivalente também existe como comando (`manage.py verificar_telas`), para rodar contra o
banco local sem levantar a suíte inteira. Aqui ele roda com dado de teste e entra no `manage.py
test`, que é o que trava o deploy.
"""
from django.test import override_settings
from django.urls import reverse

from portal.tabelas import TABELAS

from .base import CenarioPortal

# O que nunca pode aparecer no HTML entregue. `{#` é o caso que aconteceu; `{%` e `{{` pegam tag e
# variável não processadas — erro de digitação em `{% if %}` ou `{{ variavel` sem fechar, que
# apareceriam como texto do mesmo jeito.
PROIBIDOS = ('{#', '{%', '{{')

TELAS_FIXAS = ['dashboard', 'atividades', 'conferencia', 'orcamento', 'acompanhamento', 'rh',
               'enviar', 'alterar_senha']


def enderecos_do_portal():
    """Toda tela do portal, pelo NOME da rota.

    Nunca por URL escrita à mão: URL literal continua "passando" quando a rota muda de caminho, e
    aí o teste deixa de testar sem acusar nada.
    """
    saida = [(nome, reverse(f'portal:{nome}')) for nome in TELAS_FIXAS]
    for slug, tabela in TABELAS.items():
        # `rota_lista` JÁ vem com o namespace ("portal:orcamento_tabela"). Prefixar de novo
        # gera "portal:portal:orcamento_tabela" e o reverse levanta NoReverseMatch — foi o que
        # quebrou 5 testes na primeira execução desta suíte.
        saida.append((f'{slug}·lista', reverse(tabela.rota_lista,
                                               kwargs={'tabela_slug': slug})))
        saida.append((f'{slug}·novo', reverse('portal:crud_novo', kwargs={'tabela_slug': slug})))
        saida.append((f'{slug}·enviar', reverse('portal:upload', kwargs={'tabela_slug': slug})))
        if tabela.tem_grade:
            saida.append((f'{slug}·grade', reverse('portal:grade', kwargs={'tabela_slug': slug})))
    return saida


class TodasAsTelasSobem(CenarioPortal):

    def test_nenhuma_tela_quebra_para_a_ati(self):
        c = self.entrar(self.user_guaicuy)
        for rotulo, url in enderecos_do_portal():
            with self.subTest(tela=rotulo):
                self.assertEqual(c.get(url).status_code, 200, f'{rotulo} não respondeu 200')

    def test_nenhuma_tela_quebra_para_a_camf(self):
        c = self.entrar(self.user_camf)
        for rotulo, url in enderecos_do_portal():
            with self.subTest(tela=rotulo):
                self.assertEqual(c.get(url).status_code, 200, f'{rotulo} não respondeu 200')


class SintaxeDeTemplateNaoVazaParaATela(CenarioPortal):
    """O defeito de 14 e 15/09. Roda nos dois perfis, porque os templates têm ramos por perfil."""

    def _varrer(self, user):
        c = self.entrar(user)
        for rotulo, url in enderecos_do_portal():
            with self.subTest(tela=rotulo):
                html = c.get(url).content.decode('utf-8')
                for proibido in PROIBIDOS:
                    if proibido in html:
                        i = html.index(proibido)
                        self.fail(
                            f'{rotulo} está entregando "{proibido}" como texto na tela.\n'
                            f'Trecho: {html[i:i + 160]!r}\n\n'
                            f'Se for comentário: o {{# #}} do Django é de UMA LINHA. Neste projeto '
                            f'não se usa {{# #}} em template — a explicação vai para o CSS ou '
                            f'para a documentação em historico/.')

    def test_para_a_ati(self):
        self._varrer(self.user_guaicuy)

    def test_para_a_camf(self):
        self._varrer(self.user_camf)


class FaixaDeDesenvolvimento(CenarioPortal):
    """A faixa "ambiente de desenvolvimento" não pode aparecer com DEBUG desligado.

    Ela ficou visível em produção entre 10 e 14/09/2026, chumbada no template. Hoje vem do
    `ambiente_dev` do context processor, que lê `settings.DEBUG`.
    """

    @override_settings(DEBUG=False)
    def test_ausente_com_debug_desligado(self):
        html = self.entrar(self.user_guaicuy).get(reverse('portal:dashboard')).content.decode('utf-8')
        self.assertNotIn('ambiente de desenvolvimento', html)

    @override_settings(DEBUG=True)
    def test_presente_com_debug_ligado(self):
        """O outro lado: se isto falhar, o aviso sumiu e o desenvolvimento perde a sinalização."""
        html = self.entrar(self.user_guaicuy).get(reverse('portal:dashboard')).content.decode('utf-8')
        self.assertIn('ambiente de desenvolvimento', html)


class ArquivosDeExemplo(CenarioPortal):
    """Os três formatos de exemplo continuam sendo gerados para as 13 tabelas.

    É o primeiro contato da ATI com cada tabela: se o exemplo não baixa, ela não tem como começar.
    """

    def test_csv_xlsx_e_sql_de_todas_as_tabelas(self):
        c = self.entrar(self.user_guaicuy)
        for slug in TABELAS:
            for formato in ('csv', 'xlsx', 'sql'):
                with self.subTest(tabela=slug, formato=formato):
                    url = reverse('portal:exemplo',
                                  kwargs={'tabela_slug': slug, 'formato': formato})
                    r = c.get(url)
                    self.assertEqual(r.status_code, 200)
                    conteudo = b''.join(r.streaming_content) if r.streaming else r.content
                    self.assertGreater(len(conteudo), 0, 'exemplo veio vazio')
