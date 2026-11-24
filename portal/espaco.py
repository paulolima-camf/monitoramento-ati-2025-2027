# -*- coding: utf-8 -*-
"""Telas do espaço participativo para a ATI (Frente A do finalístico, 30/09/2026).

A entrada principal é o **upload de CSV/planilha**; o **formulário manual** é a reserva (uma linha
lógica por vez). As duas passam pela MESMA regra — `portal/espaco_servico.py` —, a mesma que o
comando `importar_espaco_participativo` da CAMF usa.

Região travada pela conta. Desde 21/10/2026 plano e código da atividade são obrigatórios e
resolvidos no envio (ver `espaco_servico.py`) — não existe mais espaço "pendente de vínculo".
Registrar é permitido só a quem tem UMA instituição — a conta de ATI. A CAMF (`is_staff`, vê as cinco) pode consultar a
lista, mas registra pelo comando ou por uma conta de ATI, para o dado não nascer atribuído à
instituição errada (mesma lição de `_salvar_grade`).
"""

import datetime

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from ati_camf.models import regiao as m_regiao
from camf.models import registro_entrega_espaco

from . import catalogo_ati
from . import espaco_servico as servico
from . import seguranca
from .views import (_decodificar, _e_da_camf, _formato_do_envio, escopo_do_usuario,
                    instituicoes_do_usuario)

# Nomes de campo do formulário/planilha que a view repassa ao serviço — são as chaves de COLUNAS.
CAMPOS = servico.COLUNAS


def _inst_unica(insts):
    """A instituição da conta quando ela vê exatamente uma (a ATI). `None` para a CAMF, que vê as
    cinco — aí não há uma instituição a quem atribuir o registro."""
    return insts.first() if insts.count() == 1 else None


def _contexto_base(request, insts, extra=None):
    contexto = {
        'instituicao_atual': escopo_do_usuario(request.user, insts),
        'pagina_ativa': 'espaco',
    }
    contexto.update(extra or {})
    return contexto


def _regioes_da_conta(inst):
    return m_regiao.objects.filter(instituicao_regiao__instituicao=inst,
                                   instituicao_regiao__dt_fim__isnull=True).distinct().order_by('codigo')


@login_required(login_url='portal:login')
def espaco_lista_view(request):
    insts = instituicoes_do_usuario(request.user)
    regioes = m_regiao.objects.filter(instituicao_regiao__instituicao__in=insts,
                                      instituicao_regiao__dt_fim__isnull=True).distinct()
    espacos = list(
        servico.espaco_participativo.objects
        .filter(regiao__in=regioes, atividade__plano__instituicao__in=insts)
        .select_related('atividade', 'categoria_espaco_participativo', 'regiao')
        [:500]
    )
    travados = catalogo_ati.travados_em_lote(espacos)
    for e in espacos:
        e.travado = travados.get(e.id, False)
    return render(request, 'portal/espaco_lista.html', _contexto_base(request, insts, {
        'espacos': espacos,
        'pode_registrar': _inst_unica(insts) is not None,
        'e_camf': _e_da_camf(request.user),
    }))


def _espaco_da_conta(request, pk):
    """O espaço, se a conta enxerga a instituição dele; 404 caso contrário (não revela que existe)."""
    insts = instituicoes_do_usuario(request.user)
    esp = (servico.espaco_participativo.objects
           .filter(pk=pk, atividade__plano__instituicao__in=insts)
           .select_related('atividade__plano__instituicao', 'categoria_espaco_participativo', 'regiao',
                           'edicao_liberada_por')
           .first())
    if esp is None:
        raise Http404('Espaço participativo não encontrado.')
    return insts, esp


@login_required(login_url='portal:login')
def espaco_ver_view(request, pk):
    """Visualizar (24/11/2026): o espaço completo, só leitura — sempre disponível."""
    insts, esp = _espaco_da_conta(request, pk)
    from ati_acomp.models import (espaco_participativo_atividade, espaco_participativo_comunidade,
                                  espaco_participativo_participante, espaco_participativo_profissional)
    inst = _inst_unica(insts)
    motivo = catalogo_ati.motivo_trava(esp)
    return render(request, 'portal/espaco_ver.html', _contexto_base(request, insts, {
        'e': esp,
        'comunidades': espaco_participativo_comunidade.objects.filter(
            espaco_participativo=esp).select_related('comunidade'),
        'secundarias': espaco_participativo_atividade.objects.filter(
            espaco_participativo=esp).select_related('atividade'),
        'equipe': espaco_participativo_profissional.objects.filter(espaco_participativo=esp),
        'n_ids_participantes': espaco_participativo_participante.objects.filter(
            espaco_participativo=esp).count(),
        'fichas': registro_entrega_espaco.objects.filter(espaco_participativo=esp)
                  .select_related('registro_entrega__meta_padrao_monitoramento'),
        'motivo_trava': motivo,
        'pode_editar': inst is not None and motivo is None,
        'e_camf': _e_da_camf(request.user),
    }))


@login_required(login_url='portal:login')
def espaco_editar_view(request, pk):
    """Editar (24/11/2026): mesmas validações do envio, grava no MESMO registro. A atividade
    principal (e com ela plano e região) não muda. Espaço travado (prazo do relatório vencido ou
    ficha enviada) só mostra a mensagem — a CAMF libera."""
    insts, esp = _espaco_da_conta(request, pk)
    inst = _inst_unica(insts)
    if inst is None:
        messages.info(request, 'A edição de espaço participativo é feita pela conta da ATI.')
        return redirect('portal:espaco_ver', pk=esp.pk)
    motivo = catalogo_ati.motivo_trava(esp)
    if motivo:
        messages.error(request, motivo)
        return redirect('portal:espaco_ver', pk=esp.pk)

    fixos = servico.dados_do_espaco(esp)
    erros = []
    if request.method == 'POST':
        dados = {c: request.POST.get(c) for c in CAMPOS}
        for c in ('regiao', 'plano', 'atividade'):      # não mudam na edição
            dados[c] = fixos[c]
        novo_id = servico._norm(dados.get('id_externo'))
        if novo_id and novo_id != (esp.id_externo or '') and servico.espaco_participativo.objects.filter(
                id_externo=novo_id, atividade=esp.atividade).exclude(pk=esp.pk).exists():
            erros = [f'Já existe outro espaço com o ID {novo_id} nesta atividade ({esp.atividade.codigo}).']
        if not erros:
            registro, erros = servico.preparar(dados, inst)
        if not erros:
            servico.atualizar(inst, esp, registro)
            _avisar_pendentes(request, [registro])
            messages.success(request, 'Espaço participativo atualizado.')
            return redirect('portal:espaco_ver', pk=esp.pk)
    else:
        dados = fixos

    contexto = _contexto_base(request, insts, {'erros': erros, 'dados': dados, 'editando': esp})
    contexto.update(_opcoes_form(inst))
    return render(request, 'portal/espaco_form.html', contexto)


@login_required(login_url='portal:login')
@require_POST
def espaco_liberar_view(request, pk):
    """Liberar edição (24/11/2026) — só a CAMF, na listagem. Vale para UMA gravação da ATI."""
    if not _e_da_camf(request.user):
        raise Http404()
    _insts, esp = _espaco_da_conta(request, pk)
    esp.edicao_liberada_em = datetime.datetime.now()
    esp.edicao_liberada_por = request.user
    esp.save(update_fields=['edicao_liberada_em', 'edicao_liberada_por', 'dt_atualizacao'])
    messages.success(request, f'Edição liberada para o espaço {esp.id_externo or esp.pk}. A ATI pode '
                              f'alterá-lo uma vez; ao salvar, ele volta a travar.')
    return redirect('portal:espaco')


def _avisar_pendentes(request, registros):
    """Mensagem para a ATI quando algum nome ficou pendente (fora do catálogo dela)."""
    nomes = sorted({p for r in registros for p in r.pendentes})
    if nomes:
        messages.warning(request, f'Gravado. {len(nomes)} nome(s) não estão no catálogo da sua ATI e '
                                  f'ficaram pendentes para a CAMF conferir: ' + '; '.join(nomes[:15]) +
                                  (' ...' if len(nomes) > 15 else '') + '.')


def _opcoes_form(inst):
    """Região, plano, categoria e as listas fixas da UI. Os códigos de atividade dos planos da ATI
    vão como sugestão (datalist) — a pessoa digita o código como está no plano de trabalho."""
    from ati_camf.models import TIPO_PLANO_CHOICES, plano
    planos = plano.objects.filter(instituicao=inst).select_related('regiao').order_by('regiao__codigo', 'tipo_plano')
    rotulo = dict(TIPO_PLANO_CHOICES)
    atividades = []
    for pl in planos:
        vistos = set()
        for a in servico.m_atividade.objects.filter(plano=pl).order_by('codigo', 'id'):
            if a.codigo and a.codigo not in vistos:
                vistos.add(a.codigo)
                atividades.append({'codigo': a.codigo, 'descricao': a.descricao,
                                   'plano': rotulo.get(pl.tipo_plano, pl.tipo_plano),
                                   'regiao': pl.regiao.codigo if pl.regiao_id else ''})
    tipos = [t for t, _ in TIPO_PLANO_CHOICES if planos.filter(tipo_plano=t).exists()]
    return {
        'planos_opcoes': [rotulo[t] for t in tipos],
        'atividades_sugeridas': atividades,
        'regioes': _regioes_da_conta(inst),
        'categorias': catalogo_ati.categorias_da(inst),
        'comunidades_da_ati': catalogo_ati.comunidades_da(inst).order_by('nome'),
        'modalidades': servico.espaco_participativo._meta.get_field('modalidade').choices,
        'funcoes_sugeridas': servico.FUNCOES_SUGERIDAS,
        'origens_sugeridas': servico.ORIGENS_DEMANDA_SUGERIDAS,
    }


@login_required(login_url='portal:login')
def espaco_novo_view(request):
    insts = instituicoes_do_usuario(request.user)
    inst = _inst_unica(insts)
    if inst is None:
        messages.info(request, 'O registro de espaço participativo é por ATI. Entre com uma conta '
                               'de ATI, ou use a importação da CAMF para carregar em lote.')
        return redirect('portal:espaco')

    erros, dados = [], {}
    if request.method == 'POST':
        dados = {c: request.POST.get(c) for c in CAMPOS}
        registro, erros = servico.preparar(dados, inst)
        if not erros:
            servico.criar(inst, registro)
            _avisar_pendentes(request, [registro])
            messages.success(request, 'Espaço participativo registrado.')
            return redirect('portal:espaco')

    contexto = _contexto_base(request, insts, {'erros': erros, 'dados': dados})
    contexto.update(_opcoes_form(inst))
    return render(request, 'portal/espaco_form.html', contexto)


@login_required(login_url='portal:login')
def espaco_upload_view(request):
    insts = instituicoes_do_usuario(request.user)
    inst = _inst_unica(insts)
    if inst is None:
        messages.info(request, 'O envio de espaço participativo é por ATI. Entre com uma conta de '
                               'ATI, ou use a importação da CAMF para carregar em lote.')
        return redirect('portal:espaco')

    erros = []
    resultado = None
    if request.method == 'POST':
        arquivo = request.FILES.get('arquivo')
        if arquivo is None:
            erros = ['Selecione um arquivo antes de enviar.']
        else:
            bruto = arquivo.read()
            formato = _formato_do_envio(arquivo.name, 'csv')
            if (arquivo.name or '').lower().endswith('.xls'):
                erros = ['O formato .xls (Excel antigo) não é aceito — salve como .xlsx ou .csv.']
            elif formato == 'sql':
                erros = ['Espaço participativo é enviado por planilha (CSV ou Excel), não por script SQL.']
            elif formato == 'xlsx':
                linhas, erros = seguranca.extrair_linhas_xlsx(bruto)
            else:
                try:
                    texto = _decodificar(bruto)
                except UnicodeDecodeError:
                    texto, erros = None, ['Não consegui ler o arquivo (encoding) — salve como UTF-8.']
                if not erros:
                    linhas, erros = seguranca.extrair_linhas_csv(texto)

            if not erros:
                # Cabeçalho reconhecido? Se NENHUMA coluna casa (nem apelido do modelo do João),
                # uma mensagem só, em vez de um erro por linha (16/11/2026).
                colunas_orig = list(linhas[0].keys()) if linhas else []
                if linhas and not any(servico._coluna_canonica(c) for c in colunas_orig):
                    erros = ['Nenhuma coluna da planilha foi reconhecida. Baixe o modelo de exemplo '
                             '(botão acima) ou use o "Novo Modelo Planilha Espaços Participativos".']
                else:
                    # Etapa 1 (16/11): grava as válidas, lista as recusadas — fim do "tudo ou nada".
                    registros, recusadas = [], []
                    pulando_descricao = True
                    for i0, linha in enumerate(linhas):
                        excel = i0 + 2  # linha 1 do Excel é o cabeçalho
                        # Pula as linhas de descrição do modelo do João (linhas 2 e 3), sem recusá-las.
                        if pulando_descricao and servico.e_linha_descricao(linha):
                            continue
                        pulando_descricao = False
                        registro, erros_linha = servico.preparar(linha, inst)
                        if erros_linha:
                            recusadas.append((linha, excel, erros_linha))
                        else:
                            registros.append(registro)

                    if registros:
                        servico.criar_muitos(inst, registros)
                        _avisar_pendentes(request, registros)

                    if recusadas:
                        # Guarda as recusadas na sessão para o botão "baixar só as recusadas".
                        request.session['espaco_recusadas'] = {
                            'colunas': colunas_orig,
                            'linhas': [
                                {'_linha': ex, '_motivo': ' | '.join(m),
                                 **{c: str(linha.get(c, '') or '') for c in colunas_orig}}
                                for (linha, ex, m) in recusadas
                            ],
                        }
                    else:
                        request.session.pop('espaco_recusadas', None)

                    if not recusadas:
                        messages.success(request, f'{len(registros)} espaço(s) participativo(s) '
                                                  f'importado(s).')
                        return redirect('portal:espaco')
                    resultado = {
                        'importados': len(registros),
                        'recusados': len(recusadas),
                        'linhas': [{'linha': ex, 'motivo': ' | '.join(m)}
                                   for (linha, ex, m) in recusadas],
                    }

    return render(request, 'portal/espaco_upload.html', _contexto_base(request, insts, {
        'erros': erros,
        'resultado': resultado,
        'colunas': servico.COLUNAS,
        'exemplo_csv': servico.gerar_exemplo_csv(),
    }))


@login_required(login_url='portal:login')
def espaco_recusadas_view(request):
    """Baixa a planilha só com as linhas recusadas no último envio (coluna `motivo`), para a ATI
    corrigir e reenviar só essas — o que evita duplicar quando a planilha não tem id_externo."""
    dados = request.session.get('espaco_recusadas')
    if not dados:
        messages.info(request, 'Não há linhas recusadas para baixar.')
        return redirect('portal:espaco_upload')
    conteudo = servico.gerar_recusadas_xlsx(dados['colunas'], dados['linhas'])
    resposta = HttpResponse(
        conteudo,
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    resposta['Content-Disposition'] = 'attachment; filename="espacos_recusados.xlsx"'
    return resposta


@login_required(login_url='portal:login')
def espaco_exemplo_view(request, formato):
    if formato == 'csv':
        conteudo = servico.gerar_exemplo_csv()
        content_type = 'text/csv; charset=utf-8'
    elif formato == 'xlsx':
        conteudo = servico.gerar_exemplo_xlsx()
        content_type = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    else:
        from django.http import Http404
        raise Http404('Formato de exemplo não reconhecido.')
    resposta = HttpResponse(conteudo, content_type=content_type)
    resposta['Content-Disposition'] = f'attachment; filename="exemplo_espaco_participativo.{formato}"'
    return resposta
