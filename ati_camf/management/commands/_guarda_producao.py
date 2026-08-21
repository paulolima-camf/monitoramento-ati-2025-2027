# -*- coding: utf-8 -*-
"""Trava para comandos que APAGAM dado.

POR QUE ISTO EXISTE
-------------------
O `seed_igual_ao_dump` se protegia checando se o host do banco era `localhost`. Isso funcionava
enquanto só existia a máquina do Paulo — mas na VM de produção o Django e o MySQL rodam na MESMA
máquina, então `HOST=localhost` também é verdade lá. A trava não protegeria nada justamente onde
mais importa.

`DEBUG` é o discriminador certo: em desenvolvimento vem `True` do `.env`; em produção é `False`
(o padrão do `settings.py` desde 19/08). Um comando destrutivo simplesmente não roda com
`DEBUG=False`, a menos que alguém passe `--forcar-em-producao` de propósito — e aí é decisão
consciente de quem digitou, não acidente.

USO
---
    from ati_camf.management.commands._guarda_producao import (
        exigir_ambiente_de_desenvolvimento, argumento_forcar,
    )

    def add_arguments(self, parser):
        argumento_forcar(parser)

    def handle(self, *args, **opts):
        exigir_ambiente_de_desenvolvimento(self, opts, 'apaga e recria o cadastro base')
"""

from django.conf import settings
from django.core.management.base import CommandError

FLAG = "forcar_em_producao"


def argumento_forcar(parser):
    """Acrescenta o --forcar-em-producao ao comando."""
    parser.add_argument(
        "--forcar-em-producao",
        action="store_true",
        help="Roda mesmo com DEBUG=False. Use só se souber exatamente o que vai ser apagado.",
    )


def exigir_ambiente_de_desenvolvimento(comando, opts, o_que_faz):
    """Levanta CommandError se estiver em produção e a flag não tiver sido passada."""
    if settings.DEBUG or opts.get(FLAG):
        if opts.get(FLAG) and not settings.DEBUG:
            comando.stderr.write(comando.style.WARNING(
                f"\n⚠️  RODANDO EM PRODUÇÃO por --forcar-em-producao. Este comando {o_que_faz}.\n"
                f"   Tenha um backup recente antes de continuar.\n"
            ))
        return

    banco = settings.DATABASES["default"]
    raise CommandError(
        f"Recusando: este comando APAGA DADO ({o_que_faz}) e o ambiente é de PRODUÇÃO "
        f"(DEBUG=False, banco '{banco['NAME']}' em '{banco['HOST'] or 'localhost'}').\n"
        f"Em desenvolvimento ele roda normalmente. Se for mesmo para rodar aqui, faça backup e "
        f"passe --forcar-em-producao."
    )
