"""Id automático SEMPRE dentro do bloco de milhão da ATI dona da linha.

O defeito que isto corrige (25/09/2026): a validação de envio só conferia o bloco quando a linha
trazia `id`. Sem `id`, o MySQL dava o próximo número da tabela — 1, 2, 3… ou, depois que outra ATI
gravasse 2.000.001 por script, um número **dentro do bloco dela**. Caíam nisso a grade, o
formulário e o CSV/Excel sem a coluna `id`.

Vale só para o PORTAL, por decisão do Paulo (25/09): ninguém cria linha dessas tabelas pelo admin
do Django. Os dois pontos de gravação do portal chamam esta função — `importador.salvar_tudo`
(grade e envio de arquivo) e o formulário de uma linha em `views.crud_form_view`.

`id` informado não é tocado: esse é conferido pelo importador, que recusa o que estiver fora da
faixa. Instituição sem bloco (a Entidade Gestora) segue no auto-increment, como antes.
"""
from ati_camf.blocos import faixa, proximo_id_livre


def atribuir_id_do_bloco(tabela, instancia):
    """Dá à linha nova sem `id` o próximo id livre do bloco do dono. Chamar DENTRO de transação:
    é ela que permite travar a faixa contra um envio simultâneo da mesma ATI."""
    if instancia.pk is not None:
        return
    limites = faixa(tabela.instituicao_de(instancia))
    if limites is not None:
        instancia.pk = proximo_id_livre(type(instancia), limites, travar=True)
