# -*- coding: utf-8 -*-
"""O bloco de milhão reservado a cada ATI — fonte única.

Cada ATI usa uma faixa de 1.000.000 de ids, consistente em toda tabela que ela popula por script:
`atividade`, `fornecedor`, `funcionario`, `lancamento`, `timesheet`. É o que permite separar o
dado de cada assessoria dentro do mesmo banco.

    ADAI 1 · NACAB 2 · Guaicuy 4 · IBGP 5

Confirmado pelo Paulo em 18/08/2026. Até essa data, IBGP e ADAI apareciam **trocados** em parte da
documentação, porque a tabela estava escrita à mão em vários lugares. Este módulo existe para que
haja **um** lugar: quem precisar do bloco importa daqui.

> Nunca deixar o banco atribuir id por auto-increment nessas tabelas. Se duas ATIs deixarem, os
> blocos se misturam e não há como separar depois.
"""

BLOCOS = {
    "ADAI": 1,
    "NACAB": 2,
    "GUAICUY": 4,
    "IBGP": 5,
}

TAMANHO = 1_000_000


def bloco_da(inst):
    """Bloco da instituição, ou None se ela não tiver um (a Entidade Gestora, por exemplo)."""
    if inst is None:
        return None
    return BLOCOS.get(inst.nome.strip().upper())


def primeiro_id(inst):
    """O primeiro id livre do bloco — 2000001 para a NACAB. None se não houver bloco."""
    bloco = bloco_da(inst)
    return bloco * TAMANHO + 1 if bloco else None


def faixa(inst):
    """(inicio, fim) do bloco, para mensagem e validação."""
    bloco = bloco_da(inst)
    if not bloco:
        return None
    return bloco * TAMANHO + 1, (bloco + 1) * TAMANHO - 1


def proximo_id_livre(model, limites, travar=False):
    """O seguinte ao maior id que `model` já tem dentro da faixa `limites` — ou o começo dela.

    `travar=True` só dentro de transação: o `SELECT ... FOR UPDATE` do InnoDB trava o último
    registro da faixa e o intervalo acima dele, e um segundo envio simultâneo da mesma ATI espera
    este terminar em vez de calcular o mesmo número.
    """
    inicio, fim = limites
    qs = model.objects.filter(pk__gte=inicio, pk__lte=fim).order_by('-pk')
    if travar:
        qs = qs.select_for_update()
    ultimo = qs.values_list('pk', flat=True).first()
    proximo = ultimo + 1 if ultimo is not None else inicio
    if proximo > fim:
        raise ValueError(f'O bloco de ids {inicio}–{fim} de {model._meta.db_table} está cheio.')
    return proximo
