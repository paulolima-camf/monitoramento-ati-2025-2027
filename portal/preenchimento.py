"""Tela "Preenchimento das ATIs" — a CAMF vê o que cada ATI enviou, tabela por tabela.

Decisões do Paulo em 25/09/2026 (registradas em `historico/.../demandas.md`):
- quem vê é qualquer conta `is_staff`; ATI recebe 404, como se a página não existisse;
- a visão geral é **só a lista das 13 tabelas**, sem prévia de linhas;
- a tabela aberta exporta em CSV e em Excel, respeitando os filtros da tela;
- o cartão do bloco conta as linhas fora da faixa de id da ATI.

SÓ LEITURA, e sem nada novo no banco: tudo sai de `portal/tabelas.py`. O dono de cada linha é a
cadeia de FKs (`instituicao_lookup`), não o id — por isso a tela acerta mesmo quando um id cai fora
do bloco, e é exatamente esse caso que o cartão "fora do bloco" existe para acusar.
"""
import csv
import datetime
import decimal
import io

import openpyxl
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import models as djm
from django.db.models import Count, Max, Q
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone

from ati_camf.blocos import BLOCOS, faixa
from ati_camf.models import instituicao, plano

from . import avisos
from .tabelas import GRUPOS, TABELAS, get_tabela_ou_404

POR_PAGINA = 50


def _exigir_staff(request):
    # 404 e não 403: para a conta de ATI, a página simplesmente não existe.
    if not request.user.is_staff:
        raise Http404


def _atis():
    """As instituições que têm bloco — as quatro ATIs —, na ordem do bloco (ADAI 1 … IBGP 5).
    A Entidade Gestora fica de fora: não envia dado por aqui."""
    por_nome = {i.nome.strip().upper(): i for i in instituicao.objects.all()}
    return [por_nome[nome] for nome, _b in sorted(BLOCOS.items(), key=lambda x: x[1]) if nome in por_nome]


def _ati_da_url(atis, sigla):
    for a in atis:
        if a.nome.strip().lower() == sigla.lower():
            return a
    raise Http404('ATI não encontrada.')


def _plano_escolhido(request, ati):
    """O plano do filtro, só se for mesmo da ATI — um `?plano=` de outra ATI é ignorado."""
    valor = request.GET.get('plano', '')
    if not valor.isdigit():
        return None
    return plano.objects.filter(pk=int(valor), instituicao=ati).first()


def _queryset(tabela, ati, plano_sel):
    qs = tabela.model.objects.filter(**{tabela.instituicao_lookup: ati})
    if plano_sel is not None and tabela.plano_lookup:
        qs = qs.filter(**{tabela.plano_lookup: plano_sel})
    return qs


def _fora_do_bloco(limites):
    """`Q` das linhas com id fora da faixa da ATI. Sem bloco, nenhuma linha está fora."""
    if limites is None:
        return Q(pk__in=[])
    return ~Q(pk__range=limites)


def _busca(qs, tabela, termo):
    """Busca simples: id exato quando o termo é número, e trecho de texto nos campos de texto da
    própria tabela. Não procura dentro das FKs — manter a consulta barata importa mais."""
    termo = termo.strip()
    if not termo:
        return qs
    filtro = Q()
    for f in tabela.model._meta.fields:
        if isinstance(f, (djm.CharField, djm.TextField)):
            filtro |= Q(**{f'{f.name}__icontains': termo})
    if termo.isdigit():
        filtro |= Q(pk=int(termo))
    return qs.filter(filtro) if filtro else qs.none()


def _contexto_base(request, atis, ati, plano_sel, tabela=None):
    return {
        'pagina_ativa': 'preenchimento',
        'atis': [{'inst': a, 'bloco': BLOCOS[a.nome.strip().upper()]} for a in atis],
        'ati': ati,
        'bloco': BLOCOS[ati.nome.strip().upper()],
        'faixa': faixa(ati),
        'planos': plano.objects.filter(instituicao=ati).order_by('nome'),
        'plano_sel': plano_sel,
        'tabela_sel': tabela,
        'grupos': GRUPOS,
        'todas_tabelas': list(TABELAS.values()),
    }


@login_required(login_url='portal:login')
def preenchimento_view(request, sigla=None, tabela_slug=None):
    _exigir_staff(request)
    atis = _atis()
    if not atis:
        raise Http404('Nenhuma ATI cadastrada.')
    if sigla is None:
        return redirect('portal:preenchimento_ati', sigla=atis[0].nome.lower())
    ati = _ati_da_url(atis, sigla)
    # O seletor "Tabela" é um <select> num formulário GET: ele manda `?tabela=` e aqui vira URL.
    escolha = request.GET.get('tabela')
    if escolha is not None and tabela_slug is None:
        if escolha in TABELAS:
            destino = reverse('portal:preenchimento_tabela', args=[ati.nome.lower(), escolha])
        else:
            destino = reverse('portal:preenchimento_ati', args=[ati.nome.lower()])
        plano_sel = _plano_escolhido(request, ati)
        if plano_sel is not None:
            destino += f'?plano={plano_sel.pk}'
        return redirect(destino)
    plano_sel = _plano_escolhido(request, ati)
    if tabela_slug:
        return _uma_tabela(request, atis, ati, plano_sel, get_tabela_ou_404(tabela_slug))
    return _visao_geral(request, atis, ati, plano_sel)


def _visao_geral(request, atis, ati, plano_sel):
    limites = faixa(ati)
    avisos.conferir(ati)   # item J: recalcula os avisos que dependem de somar tabelas
    pendentes = list(avisos.pendentes(ati))
    por_tabela = {}
    for a in pendentes:
        por_tabela[a.tabela] = por_tabela.get(a.tabela, 0) + 1
    linhas, total, com_dados, fora_total, ultima = [], 0, 0, 0, None
    for g, rotulo in GRUPOS:
        for t in TABELAS.values():
            if t.grupo != g:
                continue
            r = _queryset(t, ati, plano_sel).aggregate(
                n=Count('pk'), ult=Max('dt_atualizacao'),
                fora=Count('pk', filter=_fora_do_bloco(limites)))
            total += r['n']
            fora_total += r['fora']
            com_dados += 1 if r['n'] else 0
            if r['ult'] and (ultima is None or r['ult'] > ultima):
                ultima = r['ult']
            linhas.append({'tabela': t, 'grupo': rotulo, 'n': r['n'], 'ult': r['ult'], 'fora': r['fora'],
                           'sem_plano': plano_sel is not None and not t.plano_lookup,
                           'avisos': por_tabela.get(t.slug, 0)})
    contexto = _contexto_base(request, atis, ati, plano_sel)
    contexto.update({
        'linhas': linhas, 'total': total, 'com_dados': com_dados, 'num_tabelas': len(linhas),
        'vazias': len(linhas) - com_dados,
        'fora_total': fora_total, 'ultima': ultima,
        'avisos': pendentes, 'nomes_tabela': {t.slug: t.nome for t in TABELAS.values()},
    })
    return render(request, 'portal/preenchimento.html', contexto)


def _valor_tela(obj, campo):
    display = getattr(obj, f'get_{campo}_display', None)
    if display:
        return display()
    valor = getattr(obj, campo)
    return '—' if valor in (None, '') else valor


def _uma_tabela(request, atis, ati, plano_sel, tabela):
    limites = faixa(ati)
    termo = request.GET.get('q', '')
    rels = [c for c in tabela.colunas_lista if tabela.model._meta.get_field(c).is_relation]
    qs = _busca(_queryset(tabela, ati, plano_sel), tabela, termo).select_related(*rels).order_by(*tabela.ordering, 'pk')
    total_ati = _queryset(tabela, ati, plano_sel).count()
    pagina = Paginator(qs, POR_PAGINA).get_page(request.GET.get('page'))
    colunas = [tabela.model._meta.get_field(c) for c in tabela.colunas_lista]
    linhas = []
    for obj in pagina.object_list:
        linhas.append({
            'id': obj.pk,
            'fora': limites is not None and not (limites[0] <= obj.pk <= limites[1]),
            'valores': [{'v': _valor_tela(obj, c.name), 'num': isinstance(c, (djm.DecimalField, djm.IntegerField)) and not c.is_relation}
                        for c in colunas],
            'enviado': obj.dt_criacao,
        })
    abas = []
    for t in TABELAS.values():
        if t.grupo == tabela.grupo:
            abas.append({'tabela': t, 'n': _queryset(t, ati, plano_sel).count()})
    avisos.conferir(ati)
    contexto = _contexto_base(request, atis, ati, plano_sel, tabela)
    contexto.update({
        'avisos': list(avisos.pendentes(ati, tabela.slug)),
        'colunas': [c.verbose_name for c in colunas],
        'colunas_num': [isinstance(c, (djm.DecimalField, djm.IntegerField)) and not c.is_relation for c in colunas],
        'linhas': linhas, 'pagina': pagina, 'termo': termo, 'total_ati': total_ati, 'abas': abas,
        'sem_plano': plano_sel is not None and not tabela.plano_lookup,
    })
    return render(request, 'portal/preenchimento_tabela.html', contexto)


@login_required(login_url='portal:login')
def aviso_visto_view(request, pk):
    """Analista marca o aviso como visto — ele sai da contagem (item J, decisão do Paulo)."""
    _exigir_staff(request)
    from camf.models import aviso_envio
    if request.method == 'POST':
        aviso = aviso_envio.objects.filter(pk=pk, visto_por__isnull=True).first()
        if aviso is not None:
            avisos.marcar_visto(aviso, request.user)
    destino = request.POST.get('volta') or ''
    if not destino.startswith('/'):   # só volta para dentro do próprio sistema
        destino = reverse('portal:preenchimento')
    return redirect(destino)


# --------------------------------------------------------------------------- exportação

def _celula_export(valor):
    """Valor cru para o arquivo: número continua número no Excel, data continua data."""
    if isinstance(valor, datetime.datetime):
        return timezone.localtime(valor).replace(tzinfo=None) if timezone.is_aware(valor) else valor
    return valor


@login_required(login_url='portal:login')
def preenchimento_exportar_view(request, sigla, tabela_slug, formato):
    """Todas as colunas da tabela, com os mesmos filtros da tela (plano e busca), sem paginação.

    Os cabeçalhos são os nomes das colunas no banco (`plano_id`, `meta_id`…) — os mesmos do envio.
    O CSV sai no formato que o próprio portal aceita (vírgula, ponto decimal); quem quer abrir no
    Excel usa o .xlsx, que guarda número como número."""
    _exigir_staff(request)
    if formato not in ('csv', 'xlsx'):
        raise Http404('Formato não reconhecido.')
    atis = _atis()
    ati = _ati_da_url(atis, sigla)
    tabela = get_tabela_ou_404(tabela_slug)
    plano_sel = _plano_escolhido(request, ati)
    qs = _busca(_queryset(tabela, ati, plano_sel), tabela, request.GET.get('q', '')).order_by(*tabela.ordering, 'pk')
    campos = [f for f in tabela.model._meta.fields]
    cabecalho = [f.attname for f in campos]
    nome = f'preenchimento_{ati.nome.lower()}_{tabela.slug}_{datetime.date.today():%Y-%m-%d}.{formato}'

    if formato == 'csv':
        saida = io.StringIO()
        escritor = csv.writer(saida)
        escritor.writerow(cabecalho)
        for obj in qs.iterator():
            escritor.writerow(['' if v is None else v for v in (_celula_export(getattr(obj, a)) for a in cabecalho)])
        # BOM para o Excel reconhecer UTF-8 e não estragar acento
        resposta = HttpResponse('﻿' + saida.getvalue(), content_type='text/csv; charset=utf-8')
    else:
        wb = openpyxl.Workbook(write_only=True)
        ws = wb.create_sheet(tabela.slug[:31])
        ws.append(cabecalho)
        for obj in qs.iterator():
            ws.append([float(v) if isinstance(v, decimal.Decimal) else v
                       for v in (_celula_export(getattr(obj, a)) for a in cabecalho)])
        buf = io.BytesIO()
        wb.save(buf)
        resposta = HttpResponse(buf.getvalue(),
                                content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    resposta['Content-Disposition'] = f'attachment; filename="{nome}"'
    return resposta
