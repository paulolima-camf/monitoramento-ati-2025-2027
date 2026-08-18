from .tabelas import tabelas_do_grupo


def tabelas_portal(request):
    """Deixa a lista de tabelas do portal disponível em todo template, pra sidebar não precisar
    ser passada view por view. As views que sabem de qual grupo estão tratando sobrescrevem
    `tabelas_menu` com só as tabelas daquele grupo."""
    return {
        'tabelas_orc': tabelas_do_grupo('orc'),
        'tabelas_acomp': tabelas_do_grupo('acomp'),
        'tabelas_menu': tabelas_do_grupo('acomp'),
    }
