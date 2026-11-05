# -*- coding: utf-8 -*-
"""Filtros do portal.

Existe por dois motivos concretos, achados na auditoria dos templates em 10/09/2026:

1. `R$ {{ x|floatformat:2 }}` aparecia em **15 lugares**, escrito à mão em cada um. Além da
   repetição, com valor nulo aquilo renderizava `R$ ` sozinho — um "R$" pendurado sem número.

2. A situação da atividade era pintada com `pill pill-good` **fixo**, então os quatro estados
   (Planejada, Em execução, Finalizada, Outro) saíam todos verdes. Uma atividade apenas planejada
   parecia concluída, e a cor deixava de informar qualquer coisa.
"""
from decimal import Decimal, InvalidOperation

from django import template
from django.utils.formats import number_format
from unidecode import unidecode

register = template.Library()


@register.filter
def dinheiro(valor):
    """`R$ 7.496.024,58`, no formato brasileiro, com travessão quando não há valor.

    A formatação vem do `number_format` do Django, que respeita o `LANGUAGE_CODE='pt-br'` — não
    há separador escrito à mão aqui.
    """
    if valor is None or valor == '':
        return '—'
    try:
        valor = Decimal(valor)
    except (InvalidOperation, TypeError, ValueError):
        return valor
    return 'R$ ' + number_format(valor, decimal_pos=2, force_grouping=True)


@register.filter
def numero(valor, casas=2):
    """Como o `dinheiro`, sem o `R$` — para hora, percentual e quantidade."""
    if valor is None or valor == '':
        return '—'
    try:
        valor = Decimal(valor)
    except (InvalidOperation, TypeError, ValueError):
        return valor
    return number_format(valor, decimal_pos=casas, force_grouping=True)


# O mapa é por NOME, não por id, de propósito: id chumbado em código é a armadilha que este
# projeto já tem em `camf/admin.py` (a lista `[3, 4, 6]` de quem vê os relatos). Nome sobrevive a
# recadastro do catálogo, e um estado novo cai no fallback em vez de mentir.
_CORES_SITUACAO = {
    'planejada': 'pill-muted',
    'em execucao': 'pill-accent',
    'finalizada': 'pill-good',
    'outro': 'pill-warn',
}


@register.filter
def classe_situacao(situacao):
    """A classe de cor da etiqueta, a partir do nome da situação.

    Fallback em `pill-muted`: um estado desconhecido fica cinza, e não verde. Preferir "não sei"
    a "está tudo certo" quando o sistema não sabe.
    """
    nome = unidecode(str(situacao or '')).strip().lower()
    return _CORES_SITUACAO.get(nome, 'pill-muted')


# Achado do João, 16/10/2026: a coluna "Execução" do panorama era só texto puro, sem destaque
# visual nenhum (diferente de "Preenchimento"/"Prazo", que já são pílulas coloridas — "Status do
# envio" virou "Preenchimento" em 27/10/2026, o nome já descrevia completude, não só envio) — por
# CÓDIGO (`situacao_execucao`, estável), não por nome exibido, já que o filtro é usado direto
# sobre o campo do model, não sobre o texto traduzido.
_CORES_EXECUCAO = {
    'nao_iniciada': 'pill-muted',
    'em_andamento': 'pill-accent',
    'concluida': 'pill-good',
    'sem_demanda': 'pill-warn',
}


@register.filter
def classe_execucao(situacao_execucao):
    """A classe de cor da pílula de "Execução" (panorama), a partir do CÓDIGO de
    `situacao_execucao` (não do texto exibido — ver `classe_situacao` para esse caso)."""
    return _CORES_EXECUCAO.get(situacao_execucao or '', 'pill-muted')


_EXTENSOES_IMAGEM = {'jpg', 'jpeg', 'png', 'webp', 'gif'}


def _extensao(nome):
    nome = str(nome or '')
    return nome.rsplit('.', 1)[-1].lower() if '.' in nome else ''


@register.filter
def e_imagem(nome):
    """Usado pelo Módulo de Revisão (08/10/2026) para decidir se mostra `<img>` inline."""
    return _extensao(nome) in _EXTENSOES_IMAGEM


@register.filter
def e_pdf(nome):
    """Idem, para decidir `<iframe>` inline."""
    return _extensao(nome) == 'pdf'


@register.simple_tag
def email_suporte():
    """O e-mail de contato da TI (`settings.EMAIL_SUPORTE`). Tag e não context processor de
    propósito: a tela de erro 500, a página estática de "fora do ar" e os e-mails são renderizados
    SEM request, e context processor só roda com request."""
    from django.conf import settings
    return settings.EMAIL_SUPORTE


@register.filter
def mes_extenso(data):
    """`{{ d|mes_extenso }}` -> 'Janeiro de 2027' (mesmo rótulo do seletor de mês). Usado em
    "Disponível a partir de": a entrega libera no início do mês, não no dia do vencimento
    (pedido do João, 03/11/2026)."""
    from camf.catalogo_datas import mes_display
    return mes_display(data.year, data.month) if data else ''


@register.filter
def mes_valor_extenso(valor):
    """`{{ '2026-11'|mes_valor_extenso }}` -> 'Novembro de 2026' (`periodo_avaliatorio` da ficha)."""
    from camf.catalogo_datas import mes_display, parse_mes
    ano_mes = parse_mes(valor)
    return mes_display(*ano_mes) if ano_mes else (valor or '')


@register.filter
def get_item(dicionario, chave):
    """`{{ d|get_item:k }}` — o template do Django não indexa dicionário por variável."""
    return dicionario.get(chave) if hasattr(dicionario, 'get') else None
