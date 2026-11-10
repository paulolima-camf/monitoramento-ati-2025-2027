# -*- coding: utf-8 -*-
"""PDF do "Relatório do Mês" — visão ATI (30/10/2026, pedido do Paulo).

Um "print" do relatório mensal de uma ATI × região × mês no momento da geração: Quadro Resumo de
TODAS as metas do mês (as mesmas linhas, na mesma ordem, do panorama "Relatório mensal" —
`portal.relatorio._painel_do_mes`) e uma ficha completa por meta, inclusive as não preenchidas.

Decisões do Paulo (30/10/2026), registradas no `demandas.md` da raiz:
- gera a qualquer momento; a ATI gera o da própria instituição, a CAMF gera de qualquer ATI;
- sem veredito da CAMF (status de revisão, critério aceito/recusado, comentários internos) e
  sem nota — critério de qualidade aparece só pelo nome, com o nome dos arquivos anexados;
- meta sem data prevista mostra "Sem data prevista — <regra do prazo>", com o texto que já existe em
  `portal.relatorio._OBSERVACAO_META_ESPECIAL` (sem campo novo no banco);
- logo da CAMF no cabeçalho;
- PDF com tags (acessível), por isso Typst e não ReportLab: o Typst gera PDF/UA-1 com estrutura
  de títulos e tabelas, embute as fontes e instala só com `pip` — sem biblioteca de sistema.

Rascunho: a ATI vê o conteúdo do próprio rascunho no PDF. Para a CAMF, ficha não enviada aparece
só com o estado, sem o conteúdo — mesma régua da Revisão, que nunca mostra rascunho da ATI.

O texto preenchido pela ATI vai para o Typst como JSON (`sys.inputs`), nunca como código: `#`,
`*`, `$` digitados pela ATI saem literais, não viram comando de formatação.
"""
import json
from datetime import date
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import redirect
from django.utils import timezone

from ati_camf.models import instituicao, instituicao_regiao, regiao
from camf import catalogo_atividades as cat_ativ
from camf import catalogo_datas as cat
from camf.models import (meta_padrao_monitoramento_criterio, meta_prazo, registro_entrega_atividade,
                         registro_entrega_evidencia, registro_entrega_historico)

from .relatorio import (_OBSERVACAO_META_ESPECIAL, ORDEM_PLANOS, _chave_codigo, _descricao_dinamica,
                        _painel_do_mes, _sigla)
from .views import instituicoes_do_usuario

MODELO_TYPST = Path(__file__).resolve().parent / 'pdf' / 'relatorio_mes.typ'
# Logo da CAMF (decisão do Paulo, 30/10/2026) — o mesmo da barra lateral do portal. Entra no
# cabeçalho só se o arquivo existir. Caminho relativo à raiz do projeto (o `root` do Typst).
LOGO_CAMF = 'portal/static/portal/camf-logo.png'

PLANO_MAP = {'anexo_i1': 'Anexo I.1', 'pi': 'Participação Informada'}
MESES = ['Janeiro', 'Fevereiro', 'Março', 'Abril', 'Maio', 'Junho', 'Julho', 'Agosto', 'Setembro',
         'Outubro', 'Novembro', 'Dezembro']


def _d(valor):
    return valor.strftime('%d/%m/%Y') if valor else ''


def _agora():
    # O projeto roda com USE_TZ=False (hora local ingênua); `localtime()` só vale com USE_TZ=True.
    return timezone.localtime() if settings.USE_TZ else timezone.now()


def _curto(texto, limite):
    # Não é o `Truncator` do Django: nesta versão ele devolve o texto com um espaço na frente, que
    # aparecia como recuo na coluna "Meta" do Quadro Resumo.
    return texto if len(texto) <= limite else texto[:limite - 1].rstrip() + '…'


def _numero(valor):
    """Decimal sem zeros à direita e com vírgula: 120 → "120", 12.50 → "12,5"."""
    texto = f'{valor:f}'
    if '.' in texto:
        texto = texto.rstrip('0').rstrip('.')
    return texto.replace('.', ',')


def _ve_tudo(user):
    """Mesma regra de `instituicoes_do_usuario`: superusuário e grupo CAMF enxergam todas as ATIs."""
    return user.is_superuser or user.groups.filter(name='CAMF').exists()


def _estado(linha, registro):
    """Estado do envio, escrito por extenso — o PDF tem de ser legível em preto e branco, então a
    cor nunca é a única pista. Mesma régua do panorama (`estado` calculado em `_painel_do_mes`)."""
    estado = linha.get('estado')
    if registro is None or estado == 'vazio':
        return 'nao_preenchida', 'Não preenchida'
    if registro.enviado_em:
        return 'enviado', f'Enviado em {_d(registro.enviado_em)}'
    if estado == 'devolvido':
        return 'devolvido', 'Devolvido pela CAMF — em complementação'
    return 'rascunho', 'Rascunho — ainda não enviado'


def _data_prevista(linha, registro):
    if linha.get('atrasada') or linha.get('resolvida'):
        return linha.get('observacao') or 'Sem data prevista'
    if registro is not None and registro.dt_prevista:
        return _d(registro.dt_prevista)
    datas = [_d(e['data_prevista']) for e in linha.get('entregas') or [] if e.get('data_prevista')]
    if datas:
        return ' · '.join(datas)
    # Redação do prazo relativo (decisão do Paulo, 30/10/2026): o mesmo texto que o panorama já
    # mostra para essas metas, tirado do Dicionário de Metas — ex.: meta 7, "10 dias após o ciclo
    # do espaço decisório". Meta sem texto cadastrado fica só com "Sem data prevista".
    meta = linha['meta']
    regra = _OBSERVACAO_META_ESPECIAL.get((meta.grupo_plano_trabalho, meta.codigo))
    return f'Sem data prevista — {regra}' if regra else 'Sem data prevista'


def _origem(registro):
    """A linha "Criado em … por … · Enviado em …" do Contexto da Entrega, igual à da ficha
    (`relatorio_editar_view`), MENOS o motivo da devolução — é comentário da CAMF."""
    partes = []
    criado = (registro_entrega_historico.objects
              .filter(registro_entrega=registro, tipo_evento='criado')
              .select_related('usuario').order_by('dt_evento').first())
    if criado:
        quem = criado.usuario.get_full_name() or criado.usuario.username
        partes.append(f'Criado em {criado.dt_evento:%d/%m/%Y} por {quem}')
    if registro.enviado_em:
        partes.append(f'Enviado em {registro.enviado_em:%d/%m/%Y}')
    if registro.status in ('incompleto', 'rejeitado'):
        revisado = (registro_entrega_historico.objects
                    .filter(registro_entrega=registro, tipo_evento='revisado')
                    .order_by('-dt_evento').first())
        if revisado:
            partes.append(f'Devolvido pela CAMF em {revisado.dt_evento:%d/%m/%Y}')
            if registro.enviado_em is None and registro.complementacao_prazo:
                partes.append(f'Prazo para complementar: até {registro.complementacao_prazo:%d/%m/%Y}')
    return ' · '.join(partes)


def _espacos(espacos):
    return [{'id': str(e.id), 'data': _d(e.dt_inicio), 'local': e.municipio or '',
             'participantes': str(e.num_participantes or 0)} for e in espacos]


def _ficha(linha, registro, mostrar_conteudo):
    """Uma ficha: o que a ATI preencheu, na ordem do formulário. Campo vazio vem como '' e o
    modelo Typst não o imprime."""
    from portal.revisao import _espacos_do_mes, _espacos_trimestre

    meta = linha['meta']
    reg_obj = linha['regiao']
    principal = cat_ativ.atividade_principal(meta, reg_obj)
    estado_chave, estado_texto = _estado(linha, registro)
    ficha = {
        'codigo': meta.codigo,
        'descricao': (meta.descricao or '').strip(),
        'atividade_codigo': principal.codigo if principal else '',
        'atividade_descricao': (principal.descricao or '').strip() if principal else '',
        'outras_atividades': [],
        'data_prevista': _data_prevista(linha, registro),
        'estado': estado_chave, 'estado_texto': estado_texto,
        'mostrar_conteudo': bool(registro is not None and estado_chave != 'nao_preenchida'
                                 and mostrar_conteudo(registro)),
        'execucao': '', 'etiqueta': '',
    }
    if estado_chave == 'nao_preenchida':
        ficha['etiqueta'] = 'Não preenchida'
    if not ficha['mostrar_conteudo']:
        return ficha

    if registro.situacao_execucao in ('em_andamento', 'nao_iniciada'):
        ficha['etiqueta'] = registro.get_situacao_execucao_display()
    secundarias = (registro_entrega_atividade.objects
                   .filter(registro_entrega=registro, principal=False)
                   .select_related('atividade').order_by('atividade__codigo'))
    ficha['outras_atividades'] = [f'{v.atividade.codigo} — {v.atividade.descricao}' for v in secundarias]

    rotulo = ''
    if registro.n_entrega:
        prazo = meta_prazo.objects.filter(meta_padrao_monitoramento=meta, n_entrega=registro.n_entrega,
                                          rotulo__isnull=False).first()
        rotulo = prazo.rotulo if prazo else ''
    if rotulo:
        ficha['descricao'] = _descricao_dinamica(meta, meta.grupo_plano_trabalho, rotulo) or ficha['descricao']

    concluida = registro.situacao_execucao == 'concluida'
    espacos_mes = _espacos_do_mes(registro)
    trimestre = {}
    if concluida:
        lista, total, label = _espacos_trimestre(registro)
        if len(lista) > 1:
            trimestre = {'label': label or '', 'quantidade': str(len(lista)), 'participantes': str(total)}

    evidencias = list(registro_entrega_evidencia.objects.filter(registro_entrega=registro)
                      .select_related('criterio_qualidade_meta').order_by('dt_criacao'))
    criterios = []
    if concluida:
        for mc in (meta_padrao_monitoramento_criterio.objects.filter(meta_padrao_monitoramento=meta)
                   .select_related('criterio_qualidade').order_by('criterio_qualidade__nome')):
            arquivos = [e.nome_exibicao for e in evidencias
                        if e.tipo == 'criterio' and e.criterio_qualidade_meta_id == mc.criterio_qualidade_id]
            criterios.append({'nome': mc.criterio_qualidade.nome, 'arquivos': arquivos})

    ficha.update({
        'processo': rotulo,
        'nota_redundancia': meta.nota_redundancia or '',
        'origem': _origem(registro),
        'execucao': registro.get_situacao_execucao_display() or '',
        'situacao_prazo': registro.get_situacao_prazo_display() or '',
        'justificativa': registro.justificativa or '',
        'metodologia': registro.metodologia or '',
        'desafios': registro.desafios or '',
        'estrategias': registro.estrategias or '',
        'proximos_passos': registro.proximos_passos or '',
        'acompanhamento': (f'Sim — {registro.acomp_camf_descricao or "(sem descrição)"}'
                           if registro.necessita_acomp_camf else 'Não'),
        'sem_demanda': bool(registro.sem_demanda_no_mes),
        'espacos': _espacos(espacos_mes),
        'espacos_trimestre': trimestre,
        'concluida': concluida,
        'produto': (meta.produto_principal or '') if concluida else '',
        'arquivos_produto': [e.nome_exibicao for e in evidencias if e.tipo == 'produto_principal'] if concluida else [],
        'criterios': criterios,
        'dt_entrega': _d(registro.dt_entrega) if concluida else '',
        'quantidade': (_numero(registro.qtd_metas_aplicadas)
                       + (f' — {meta.rotulo_quantidade}' if meta.rotulo_quantidade else '')
                       if concluida and meta.indica_quantitativa and registro.qtd_metas_aplicadas is not None
                       else ''),
        'comentario_entrega': registro.comentario_entrega_ati or '',
        'outros_arquivos': [e.nome_exibicao for e in evidencias
                            if e.tipo in ('relatorio', 'outro', 'declaracao_sem_demanda')],
    })
    return ficha


def dados_relatorio_mes(inst, reg_obj, ano, mes, plano_sel, mostrar_conteudo, agora=None):
    """Tudo o que o modelo Typst precisa, já em texto. Separado da view para os testes conferirem
    o conteúdo sem precisar abrir o PDF."""
    agora = agora or _agora()
    grupo = reg_obj.grupo_plano_trabalho
    painel = _painel_do_mes(instituicao.objects.filter(pk=inst.pk), [reg_obj], ano, mes)

    # Só o que é DO MÊS: as linhas ativas da tabela (inclusive "Atrasada desde…"), mais as
    # sob demanda que a ATI de fato preencheu neste mês. As linhas de prévia ("Disponível a partir
    # de…") ficam de fora — ainda não são obrigação deste mês.
    ordem = [PLANO_MAP[plano_sel]] if plano_sel in PLANO_MAP else ORDEM_PLANOS
    linhas = []
    for nome in ordem:
        do_plano = [l for l in painel['planos'][nome] if l.get('disponivel') or l.get('registro')]
        do_plano += [l for l in painel['sem_planos'][nome] if l.get('registro')]
        do_plano.sort(key=lambda l: _chave_codigo(l['meta'].codigo))
        linhas += do_plano

    metas, fichas = [], []
    for linha in linhas:
        registro = linha.get('registro')
        ficha = _ficha(linha, registro, mostrar_conteudo)
        fichas.append(ficha)
        n_ev = (registro_entrega_evidencia.objects.filter(registro_entrega=registro).count()
                if ficha['mostrar_conteudo'] else 0)
        metas.append({
            'codigo': ficha['codigo'],
            'descricao': ficha['descricao'],
            'descricao_curta': _curto(ficha['descricao'], 90),
            'produto': (linha['meta'].produto_principal or '').strip(),
            'data_prevista': ficha['data_prevista'],
            'execucao': ficha['execucao'] or ('Não preenchida' if ficha['estado'] == 'nao_preenchida' else '—'),
            'estado': ficha['estado'], 'estado_texto': ficha['estado_texto'],
            'espacos': '; '.join(e['id'] for e in ficha.get('espacos', [])) or '—',
            'evidencias': ('—' if not n_ev else f'{n_ev} arquivo' if n_ev == 1 else f'{n_ev} arquivos'),
        })

    trimestre_label = cat._rotulo_do_periodo(date(ano, mes, 1), grupo)
    _inicio, tri_fim = cat.intervalo_do_periodo(trimestre_label, grupo)
    prazo_limite = cat.prazo_limite_ati(tri_fim, grupo)
    dias = (prazo_limite - agora.date()).days
    if dias < 0:
        prazo_texto = f'Prazo encerrado em {_d(prazo_limite)}'
    elif dias == 0:
        prazo_texto = 'O prazo termina hoje'
    else:
        prazo_texto = f'Faltam {dias} dia{"s" if dias != 1 else ""} na data da geração'

    sigla = _sigla(inst)
    numero_regiao = reg_obj.codigo.upper().lstrip('R')
    mes_ano = f'{MESES[mes - 1]}/{ano}'
    logo = LOGO_CAMF if (Path(settings.BASE_DIR) / LOGO_CAMF).exists() else ''
    return {
        'titulo': f'Relatório Parcial Mensal — {sigla} · Região {numero_regiao} · {mes_ano}',
        'autor': sigla,
        'plano': PLANO_MAP.get(plano_sel) or 'Anexo I.1 e Participação Informada',
        'gerado_em': agora.strftime('%d/%m/%Y às %H:%M'),
        'rodape': f'{sigla} · Região {numero_regiao} · {mes_ano} — Relatório Parcial Mensal',
        'trimestre': trimestre_label,
        'trimestre_fim': _d(tri_fim),
        'prazo_limite': _d(prazo_limite),
        'prazo_texto': prazo_texto,
        'trimestre_de_teste': bool(cat.trimestre_de_teste(grupo, trimestre_label)),
        'logo': ('/' + logo) if logo else '',
        'metas': metas,
        'fichas': fichas,
        'nome_arquivo': f'Relatorio_Mes_{sigla}_{reg_obj.codigo.upper()}_{cat.mes_valor(ano, mes)}.pdf',
    }


def compilar_pdf(dados):
    import typst
    return typst.compile(
        str(MODELO_TYPST), root=str(settings.BASE_DIR),
        sys_inputs={'dados': json.dumps(dados, ensure_ascii=False)},
        # Só as fontes que vêm dentro do Typst: o PDF sai igual no Windows e na VM, e as fontes
        # vão embutidas no arquivo — não depende de quem abre ter a fonte instalada.
        ignore_system_fonts=True,
        pdf_standards=['ua-1'],
    )


@login_required(login_url='portal:login')
def relatorio_pdf_view(request):
    insts = instituicoes_do_usuario(request.user)
    regioes = list(regiao.objects.filter(instituicao_regiao__instituicao__in=insts,
                                         instituicao_regiao__dt_fim__isnull=True)
                   .distinct().order_by('codigo'))
    regiao_param = request.GET.get('regiao') or ''
    if regiao_param.isdigit():
        reg_obj = next((r for r in regioes if r.id == int(regiao_param)), None)
        if reg_obj is None:
            raise Http404
    elif len(regioes) == 1:
        reg_obj = regioes[0]
    else:
        messages.warning(request, 'Escolha a região para gerar o PDF do Relatório do Mês.')
        return redirect('portal:relatorio')

    vinculo = (instituicao_regiao.objects.filter(regiao=reg_obj, dt_fim__isnull=True, instituicao__in=insts)
               .select_related('instituicao').first())
    if vinculo is None:
        raise Http404
    inst = vinculo.instituicao

    grupo = reg_obj.grupo_plano_trabalho
    valores = [m['valor'] for m in cat.meses_disponiveis(grupo)]
    hoje = _agora().date()
    ano, mes = cat.parse_mes(request.GET.get('mes')) or (hoje.year, hoje.month)
    if valores and cat.mes_valor(ano, mes) not in valores:   # mesma regra do panorama
        ano, mes = cat.parse_mes(valores[0])

    if _ve_tudo(request.user):
        def mostrar_conteudo(registro):
            return registro.enviado_em is not None
    else:
        def mostrar_conteudo(registro):
            return True

    dados = dados_relatorio_mes(inst, reg_obj, ano, mes, request.GET.get('plano') or '', mostrar_conteudo)
    pdf = compilar_pdf(dados)
    resposta = HttpResponse(pdf, content_type='application/pdf')
    resposta['Content-Disposition'] = f'inline; filename="{dados["nome_arquivo"]}"'
    return resposta
