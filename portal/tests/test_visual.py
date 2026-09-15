# -*- coding: utf-8 -*-
"""As decisões visuais que o Paulo tomou, e o contraste dos dois temas.

Tudo aqui lê ARQUIVO, não banco — por isso `SimpleTestCase`, e por isso roda em milissegundos.

POR QUE TESTAR CSS
------------------
Decisão de design sem teste volta na próxima geração de tela. Em 15/09/2026 o Paulo olhou o portal
no ar e pediu: tirar o "sombreado de outra cor", tirar os cantos arredondados, e reduzir a "cara de
IA". A pesquisa confirmou o que ele apontou sozinho — uma das fontes diz que faixa colorida na
lateral de cartão é "quase tão confiável como sinal de design gerado por IA quanto travessão em
texto de IA", e era exatamente o `.stat-card::before` de 3px que eu havia escrito no dia anterior.

Sem este arquivo, a próxima vez que eu mexer no CSS o gradiente volta.
"""
import os
import re

from django.test import SimpleTestCase

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CSS = os.path.join(RAIZ, 'portal', 'static', 'portal', 'style.css')
TEMPLATES = os.path.join(RAIZ, 'portal', 'templates', 'portal')


def ler_css():
    with open(CSS, encoding='utf-8') as f:
        return f.read()


class SemCaraDeIa(SimpleTestCase):

    def setUp(self):
        self.css = ler_css()

    def test_sem_gradiente(self):
        """Gradiente decorativo é o item mais citado nas listas de "tela gerada por IA".

        Havia três: o da barra lateral, o radial da tela de login e o da barra de proporção.
        """
        achados = re.findall(r'^[^/*\n]*\b(?:linear|radial|conic)-gradient\(', self.css, re.M)
        self.assertEqual(achados, [], f'gradiente voltou ao CSS: {achados}')

    def test_sem_faixa_colorida_na_lateral_do_cartao(self):
        self.assertNotIn('.stat-card::before', self.css,
                         'a faixa colorida de 3px voltou — é o sinal mais característico de tela '
                         'gerada por IA, e não informava nada: a cor era igual nos 4 cartões')

    def test_canto_pequeno(self):
        """16px/10px era o canto de "cartão de landing page". O portal usa 2px."""
        for token in ('--radius', '--radius-sm'):
            m = re.search(rf'{token}:\s*(\d+)px', self.css)
            self.assertIsNotNone(m, f'{token} não encontrado')
            self.assertLessEqual(int(m.group(1)), 4,
                                 f'{token} voltou a ser grande ({m.group(1)}px)')

    def test_sem_capsula_de_999px(self):
        self.assertNotIn('border-radius: 999px', self.css,
                         'cápsula voltou (pílula, avatar ou trilha)')

    def test_sem_sombra_difusa(self):
        """Halo de dezenas de pixels. O que delimita cartão aqui é a borda, não a sombra."""
        for m in re.finditer(r'--shadow:\s*([^;]+);', self.css):
            for valor in re.findall(r'(\d+)px', m.group(1)):
                self.assertLessEqual(int(valor), 4,
                                     f'sombra difusa voltou: {m.group(1).strip()}')

    def test_fonte_de_titulo_com_serifa_continua(self):
        """Fica de propósito: é a única escolha tipográfica que não é o padrão do sistema.

        As fontes que a pesquisa aponta como marca de IA são as genéricas sem serifa (Inter,
        Roboto). Se isto cair para uma delas, a tela perde o que tem de decisão humana.
        """
        m = re.search(r'--font-display:\s*([^;]+);', self.css)
        self.assertIsNotNone(m)
        self.assertIn('serif', m.group(1),
                      'a fonte de título deixou de ter fallback com serifa')


class ContrasteWcag(SimpleTestCase):
    """Razão de contraste CALCULADA, nos dois temas.

    O achado que motivou isto: o tema CLARO — que era o padrão até 15/09/2026 — falhava em CINCO
    pares (4,07 a 4,35:1, mínimo 4,5). Estava assim desde que o portal subiu, em 10/09: as ATIs
    liam texto apagado abaixo do mínimo de acessibilidade. Ninguém teria visto sem medir.
    """

    MINIMO = 4.5

    # (rótulo, token do texto, token do fundo) — só pares que existem de verdade nas telas
    PARES = [
        ('texto principal sobre a página', 'ink', 'paper'),
        ('texto principal sobre cartão', 'ink', 'surface'),
        ('texto secundário sobre cartão', 'ink-soft', 'surface'),
        ('texto apagado sobre a página', 'muted', 'paper'),
        ('texto apagado sobre cartão', 'muted', 'surface'),
        ('cabeçalho de tabela', 'muted', 'surface-2'),
        ('botão primário', 'on-accent', 'accent-strong'),
        ('botão de perigo', 'on-bad', 'bad'),
        ('link sobre cartão', 'accent-strong', 'surface'),
        ('pílula verde', 'good', 'good-soft'),
        ('pílula amarela', 'warn', 'warn-soft'),
        ('pílula de acento', 'accent-strong', 'accent-soft'),
        ('mensagem de erro', 'bad', 'bad-soft'),
        ('diferença que não bate', 'warn', 'surface'),
        ('item de navegação', 'sidebar-ink-soft', 'sidebar-b'),
    ]

    @staticmethod
    def _tokens(css, seletor):
        i = css.index(seletor)
        j = css.index('{', i)
        k = css.index('}', j)
        achados = dict(re.findall(r'--([\w-]+):\s*([^;]+);', css[j:k]))
        tokens = {n: v.strip() for n, v in achados.items()}
        # guarda contra o erro que a versão em script deste teste já cometeu: chave com `--`
        # fazia TODO par cair no ramo de "pula", e o relatório dizia "nenhuma falha"
        assert 'ink' in tokens and 'paper' in tokens, f'bloco {seletor!r} não foi lido'
        return tokens

    @staticmethod
    def _rgb(valor):
        valor = valor.strip()
        if valor.startswith('#'):
            v = valor[1:]
            if len(v) == 3:
                v = ''.join(c * 2 for c in v)
            return tuple(int(v[i:i + 2], 16) for i in (0, 2, 4))
        m = re.match(r'rgba?\(([^)]+)\)', valor)
        if m:
            partes = [p.strip() for p in m.group(1).split(',')]
            return tuple(int(float(p)) for p in partes[:3])
        return None

    @staticmethod
    def _luminancia(cor):
        def canal(x):
            x /= 255
            return x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4
        r, g, b = (canal(v) for v in cor)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    def _razao(self, fg, bg):
        a, b = self._luminancia(fg), self._luminancia(bg)
        return (max(a, b) + 0.05) / (min(a, b) + 0.05)

    def _conferir_tema(self, seletor, rotulo_tema):
        css = ler_css()
        tokens = self._tokens(css, seletor)
        for rotulo, fg, bg in self.PARES:
            vfg, vbg = tokens.get(fg), tokens.get(bg)
            if not vfg or not vbg or 'color-mix' in vfg or 'color-mix' in vbg:
                continue
            cfg, cbg = self._rgb(vfg), self._rgb(vbg)
            if cfg is None or cbg is None:
                continue
            # token com alfa é achatado contra o fundo antes de medir
            m = re.match(r'rgba\([^)]*,\s*([\d.]+)\s*\)', vfg)
            if m:
                alfa = float(m.group(1))
                cfg = tuple(round(cfg[i] * alfa + cbg[i] * (1 - alfa)) for i in range(3))
            with self.subTest(tema=rotulo_tema, par=rotulo):
                razao = self._razao(cfg, cbg)
                self.assertGreaterEqual(
                    razao, self.MINIMO,
                    f'{rotulo_tema} · {rotulo}: {razao:.2f}:1 (mínimo {self.MINIMO})')

    def test_tema_escuro_o_padrao(self):
        self._conferir_tema(':root {', 'ESCURO (padrão)')

    def test_tema_claro_a_alternativa(self):
        self._conferir_tema(':root[data-theme="light"]', 'CLARO')


class CssBemFormado(SimpleTestCase):

    def test_chaves_balanceadas(self):
        css = ler_css()
        self.assertEqual(css.count('{'), css.count('}'),
                         'chaves desbalanceadas — o CSS depois do erro deixa de valer')

    def test_toda_classe_usada_no_html_tem_regra(self):
        """Classe sem regra cai no padrão do navegador — é o "aspecto de rascunho".

        As três exceções são âncoras de JS e de formulário, não alvos de estilo.
        """
        excecoes = {'gnum', 'grade-form', 'gcol-aviso'}
        css = ler_css()
        usadas = set()
        for nome in os.listdir(TEMPLATES):
            if not nome.endswith('.html'):
                continue
            with open(os.path.join(TEMPLATES, nome), encoding='utf-8') as f:
                fonte = f.read()
            # As tags e variáveis do Django saem ANTES de procurar `class="..."`. Sem isso, um
            # `class="nav-item {% if pagina_ativa == 'dashboard' %}active{% endif %}"` entrega
            # `if`, `==`, `'dashboard'` e `endif` como se fossem nomes de classe — foi o que a
            # primeira versão deste teste fez, e ele falhou acusando 29 "classes" inexistentes.
            fonte = re.sub(r'\{%.*?%\}', ' ', fonte, flags=re.S)
            fonte = re.sub(r'\{\{.*?\}\}', ' ', fonte, flags=re.S)
            for valor in re.findall(r'class="([^"]*)"', fonte):
                for classe in valor.split():
                    if re.fullmatch(r'[a-zA-Z][\w-]*', classe):
                        usadas.add(classe)
        sem_regra = sorted(c for c in usadas - excecoes if f'.{c}' not in css)
        self.assertEqual(sem_regra, [],
                         f'classes usadas no HTML e sem regra no CSS: {sem_regra}')


class SemComentarioDeTemplate(SimpleTestCase):
    """Nenhum `{# #}` nos templates — a regra deste projeto desde 15/09/2026.

    O teste de renderização (`test_telas.py`) pega o que VAZA. Este pega a fonte, e portanto
    também as de uma linha, que tecnicamente funcionam mas são o degrau para a multi-linha que
    vaza. Já aconteceu duas vezes.
    """

    def test_nenhum_template_usa_comentario_curto(self):
        achados = []
        for nome in sorted(os.listdir(TEMPLATES)):
            if not nome.endswith('.html'):
                continue
            with open(os.path.join(TEMPLATES, nome), encoding='utf-8') as f:
                if '{#' in f.read():
                    achados.append(nome)
        self.assertEqual(achados, [],
                         f'templates com {{# #}}: {achados}. Neste projeto a explicação vai para o '
                         f'CSS ou para a documentação em historico/ — o {{# #}} do Django é de UMA '
                         f'linha e em bloco multi-linha o texto aparece na tela.')
