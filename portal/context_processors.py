from .tabelas import GRUPOS, TABELAS, tabelas_do_grupo


def tabelas_portal(request):
    """Deixa as tabelas do portal disponíveis em todo template, pra sidebar não precisar ser
    passada view por view. As views que sabem de qual grupo estão tratando sobrescrevem
    `tabelas_menu` com só as tabelas daquele grupo.

    `grupos_portal` traz TODAS as tabelas, agrupadas — é o que a tela de envio usa: a ATI escolhe
    qualquer tabela que seja responsabilidade dela, de orçamento, acompanhamento ou RH.
    """
    return {
        'grupos_portal': [
            {'chave': chave, 'rotulo': rotulo, 'tabelas': tabelas_do_grupo(chave)}
            for chave, rotulo in GRUPOS
        ],
        # Fallback para telas sem grupo definido. Antes apontava só para `acomp`, o que fazia a
        # tela de envio listar 2 tabelas em vez das 13.
        'tabelas_menu': list(TABELAS.values()),
    }
