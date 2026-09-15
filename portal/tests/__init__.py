# -*- coding: utf-8 -*-
"""Suíte de regressão do portal.

Rode antes de todo deploy:

    manage.py test

Ou, mais rápido, reaproveitando o banco de teste entre execuções:

    manage.py test --keepdb

POR QUE ESTA SUÍTE EXISTE
-------------------------
Até 15/09/2026 a verificação deste projeto vivia em scripts soltos fora do repositório. Eles
funcionavam, mas ninguém além de mim os rodava, e nenhum sobrevivia à sessão em que foi escrito.
Resultado prático: **o mesmo defeito de comentário de template vazando para a tela aconteceu em
dois dias seguidos**, e quem achou foi o Paulo, olhando produção.

Cada teste aqui corresponde a um defeito REAL que este sistema teve, ou a uma regra que, se
quebrar, corrompe dado em silêncio — que é a classe de erro que mais apareceu neste projeto:

  test_telas.py       · sintaxe de template renderizada na tela (aconteceu 2x)
  test_escopo.py      · uma ATI vendo ou gravando dado de outra; a CAMF aparecendo como "ADAI"
  test_importacao.py  · FK de outra instituição aceita em silêncio; região contradizendo o plano
  test_seguranca.py   · injeção de SQL; arquivo entregue sem login
  test_senha.py       · troca de senha sem a senha atual; sessão perdida no meio
  test_regras.py      · as regras de integridade que o banco tem de garantir
  test_visual.py      · as decisões visuais que o Paulo pediu (sem gradiente, canto pequeno) e o
                        contraste WCAG dos dois temas

Os arquivos `tests.py` dos 4 apps de modelo ficam vazios de propósito: o que há para testar são as
REGRAS, e elas se exercitam melhor pelo caminho que a ATI usa de verdade — o portal. Regra de
modelo sem caminho de entrada é teste de ORM, não de sistema.
"""
