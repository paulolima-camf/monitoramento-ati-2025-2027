# -*- coding: utf-8 -*-
"""Avisos dos envios das ATIs na tela "Preenchimento das ATIs" (item J, 21/10/2026).

Pedido do Paulo: todo aviso que deixamos passar no envio tem que chegar ao analista da CAMF, que
marca como visto e o aviso sai da contagem. Dois caminhos, na mesma tabela (`camf.aviso_envio`):

- `registrar_do_envio` — chamado quando um envio GRAVOU com aviso (fora de época, data futura...).
  Um aviso por regra e por ATI, com as linhas do envio e quem enviou.
- `conferir(ati)` — recalculado quando a tela abre, para o que depende de SOMAR tabelas:
  orçamento das atividades × rubrica e horas planejadas × carga. Esses o envio também avisa, mas
  só a conferência enxerga o que já estava no banco antes e percebe quando a ATI corrigiu — por
  isso os do envio com essas regras não são registrados (sairiam em dobro).
"""
from collections import defaultdict
from decimal import Decimal

from django.db.models import Sum
from django.utils import timezone

from camf.models import aviso_envio

TOLERANCIA = Decimal('0.01')

# Regras cobertas pela conferência ao vivo — não se registram do envio.
CHAVES_DA_CONFERENCIA = {'orc_atividade_passa', 'orc_atividade_falta', 'orc_atividade_sem_rubrica',
                         'planejamento_carga'}


def _linhas_txt(indices):
    ns = sorted({i + 1 for i in indices})
    txt = ', '.join(str(n) for n in ns[:40])
    return txt + (f' e mais {len(ns) - 40}' if len(ns) > 40 else '')


def registrar_do_envio(tabela, instancias, itens, usuario):
    """`itens` = [(indice, campo, mensagem, chave)] de `importador.itens_de_alerta` — calculados
    ANTES de gravar; isto aqui roda DEPOIS, só quando o envio de fato entrou."""
    grupos = defaultdict(list)
    for indice, _campo, mensagem, chave in itens:
        if chave in CHAVES_DA_CONFERENCIA:
            continue
        dono = tabela.instituicao_de(instancias[indice])
        if dono is not None:
            grupos[(dono.pk, chave)].append((indice, mensagem))
    for (inst_id, chave), ocorrencias in grupos.items():
        n = len({i for i, _m in ocorrencias})
        exemplo = ocorrencias[0][1]
        aviso_envio.objects.create(
            instituicao_id=inst_id, tabela=tabela.slug, origem='envio', chave=chave,
            mensagem=exemplo if n == 1 else f'{n} linhas — ex.: {exemplo}',
            linhas=_linhas_txt(i for i, _m in ocorrencias), enviado_por=usuario)


def _calcular_conferencia(ati):
    """[(tabela, chave, referencia, mensagem)] do estado ATUAL do banco para a ATI."""
    from ati_orc.models import funcionario_custo, orcamento_atividade, orcamento_rubrica, planejamento_atividade
    achados = []

    rubricas = {}
    for r in (orcamento_rubrica.objects.filter(plano__instituicao=ati)
              .values('plano_id', 'plano__nome', 'rubrica_padrao_id', 'rubrica_padrao__nome', 'ano', 'mes')
              .annotate(v=Sum('valor'), na=Sum('valor_nao_alocado_atividades'))):
        rubricas[(r['plano_id'], r['rubrica_padrao_id'], r['ano'], r['mes'])] = r
    atividades = {}
    for r in (orcamento_atividade.objects.filter(atividade__plano__instituicao=ati)
              .values('atividade__plano_id', 'rubrica_padrao_id', 'rubrica_padrao__nome', 'ano', 'mes')
              .annotate(s=Sum('valor'))):
        atividades[(r['atividade__plano_id'], r['rubrica_padrao_id'], r['ano'], r['mes'])] = r

    sem_atividade = defaultdict(int)   # plano -> quantas rubrica×mês não têm orçamento por atividade
    nome_plano = {}
    for chave, r in rubricas.items():
        nome_plano[r['plano_id']] = r['plano__nome']
        disponivel = (r['v'] or 0) - (r['na'] or 0)
        soma = (atividades.get(chave) or {}).get('s') or 0
        ref = '|'.join(str(x) for x in chave)
        quando = f"{r['mes']:02d}/{r['ano']}"
        if chave not in atividades:
            if disponivel > TOLERANCIA:
                sem_atividade[r['plano_id']] += 1
        elif soma > disponivel + TOLERANCIA:
            achados.append(('orcamento_atividade', 'orc_atividade_passa', ref,
                            f"{r['plano__nome']} · {r['rubrica_padrao__nome']} · {quando}: as atividades somam "
                            f"{soma}, mas a rubrica tem {r['v']} ({r['na']} não alocados) — passam {soma - disponivel}."))
        elif soma < disponivel - TOLERANCIA:
            achados.append(('orcamento_atividade', 'orc_atividade_falta', ref,
                            f"{r['plano__nome']} · {r['rubrica_padrao__nome']} · {quando}: as atividades somam "
                            f"{soma}; faltam {disponivel - soma} para fechar com a rubrica ({r['v']})."))
    # Rubrica que ainda não tem NENHUM orçamento por atividade: um aviso por plano, não um por
    # mês — no banco local eram 109, e 109 itens afogariam a tela.
    for pl, n in sem_atividade.items():
        achados.append(('orcamento_atividade', 'orc_atividade_sem_detalhe', f'sem_detalhe|{pl}',
                        f'{nome_plano[pl]}: {n} combinação(ões) de rubrica × mês ainda sem orçamento por atividade.'))
    for chave, r in atividades.items():
        if chave not in rubricas:
            achados.append(('orcamento_atividade', 'orc_atividade_sem_rubrica', '|'.join(str(x) for x in chave),
                            f"rubrica {r['rubrica_padrao__nome']} · {r['mes']:02d}/{r['ano']}: há orçamento por "
                            f"atividade, mas não há orçamento da rubrica nesse mês."))

    carga = {(c['funcionario_id'], c['ano'], c['mes']): c['carga_horaria']
             for c in funcionario_custo.objects.filter(funcionario__instituicao=ati)
             .values('funcionario_id', 'ano', 'mes', 'carga_horaria')}
    for p in (planejamento_atividade.objects.filter(funcionario__instituicao=ati)
              .values('funcionario_id', 'funcionario__identificador', 'ano', 'mes')
              .annotate(s=Sum('carga_horaria'))):
        limite = carga.get((p['funcionario_id'], p['ano'], p['mes']))
        if limite is not None and p['s'] > limite + TOLERANCIA:
            achados.append(('planejamento_atividade', 'planejamento_carga',
                            f"{p['funcionario_id']}|{p['ano']}|{p['mes']}",
                            f"funcionário {p['funcionario__identificador']} · {p['mes']:02d}/{p['ano']}: {p['s']} h "
                            f"planejadas, carga do mês {limite} h."))
    return achados


def conferir(ati):
    """Sincroniza os avisos de conferência da ATI com o estado atual: cria os novos, atualiza o
    texto dos que continuam, apaga os que deixaram de existir (a ATI corrigiu). O "visto" de um
    aviso que continua de pé é preservado."""
    atuais = {(chave, ref): (tabela, msg) for tabela, chave, ref, msg in _calcular_conferencia(ati)}
    existentes = {(a.chave, a.referencia): a for a in aviso_envio.objects.filter(instituicao=ati, origem='conferencia')}
    for k, aviso in existentes.items():
        if k not in atuais:
            aviso.delete()
        elif aviso.mensagem != atuais[k][1]:
            aviso.mensagem = atuais[k][1]
            aviso.save(update_fields=['mensagem', 'dt_atualizacao'])
    for (chave, ref), (tabela, msg) in atuais.items():
        if (chave, ref) not in existentes:
            aviso_envio.objects.create(instituicao=ati, tabela=tabela, origem='conferencia',
                                       chave=chave, referencia=ref, mensagem=msg)


def pendentes(ati, tabela=None):
    qs = aviso_envio.objects.filter(instituicao=ati, visto_por__isnull=True).select_related('enviado_por')
    return qs.filter(tabela=tabela) if tabela else qs


def marcar_visto(aviso, usuario):
    aviso.visto_por = usuario
    aviso.dt_visto = timezone.now()
    aviso.save(update_fields=['visto_por', 'dt_visto', 'dt_atualizacao'])
