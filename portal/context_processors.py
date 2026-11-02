from django.conf import settings

from .tabelas import GRUPOS, TABELAS, tabelas_do_grupo
from .views import e_gestor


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
        # A faixa de "ambiente de desenvolvimento" do portal depende disto.
        #
        # NÃO use o `django.template.context_processors.debug` do Django para isso: ele só define
        # `debug` quando o IP do request está em `INTERNAL_IPS`, que este projeto não configura —
        # ou seja, seria sempre falso, até em desenvolvimento.
        #
        # Até 10/09/2026 a faixa estava chumbada no template e aparecia **em produção**, dizendo à
        # ATI que o sistema era ambiente de desenvolvimento.
        'ambiente_dev': settings.DEBUG,
        # Gestor da ATI (02/11/2026): decide o link da Conferência na barra lateral e os botões de
        # envio do relatório mensal. Esconder é só conforto — as views recusam no servidor.
        'e_gestor': request.user.is_authenticated and e_gestor(request.user),
    }
