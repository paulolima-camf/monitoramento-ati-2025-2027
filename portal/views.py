from decimal import Decimal

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.db import transaction
from django.db.models import Sum
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from ati_acomp.models import espaco_participativo
from ati_camf.models import instituicao, instituicao_regiao, plano, usuario_instituicao
from ati_orc.models import atividade, meta, orcamento_atividade, orcamento_rubrica
from camf.models import registro_entrega

from . import exemplos, seguranca
from . import grade as grade_mod
from .forms import form_class_para
from .ids_bloco import atribuir_id_do_bloco
from . import avisos
from .importador import itens_de_alerta, resumir_itens, salvar_tudo, validar_e_preparar, validar_grade
from .tabelas import TABELAS, get_tabela_ou_404, tabelas_do_grupo

CENTAVO = Decimal('0.01')
# Tolerância da Conferência (01/10/2026): com o arredondamento por célula do importador, os dois
# eixos do orçamento (rubrica × atividade) somam milhares de valores já arredondados e derivam
# alguns centavos entre si. R$1,00 absorve esse ruído e ainda acusa divergência real (que é de
# milhares). Antes era R$0,01, e marcava "não bate" por causa do arredondamento.
TOLERANCIA_CONFERENCIA = Decimal('1.00')
PAGINA_DO_GRUPO = {'orc': 'orcamento', 'acomp': 'acompanhamento', 'rh': 'rh'}


def escopo_do_usuario(user, insts):
    """Qual instituição a tela mostra como "a sua" — ou `None` quando não há uma.

    Quem é `is_staff` (a equipe da CAMF e os superusuários) **não tem instituição**, e a tela não
    mostra nenhuma. Antes de 15/09/2026 isto era `insts.first()`, e como `instituicoes_do_usuario`
    devolve TODAS as cinco para superusuário, a tela escrevia **ADAI** para o pessoal da CAMF —
    inclusive no rodapé da barra lateral ("ADAI · Termo de Compromisso 2025–2027"). Quem abrisse o
    portal acreditaria estar vendo a visão de uma ATI específica.

    Não existe linha "CAMF" na tabela `instituicao` (as cinco são ADAI, Cáritas, Guaicuy, IBGP e
    NACAB). Decisão do Paulo: em vez de inventar um rótulo, não mostrar nenhum.

    POR QUE `is_staff`, medido nas 30 contas: os 4 superusuários e as 9 pessoas da equipe CAMF têm
    `is_staff`; os 4 usuários de ATI não têm. Zero exceção.

    ⚠️ Isto decide só o RÓTULO. O escopo de DADO continua em `instituicoes_do_usuario` e na
    checagem de `portal/arquivos.py`, que seguem a regra "superusuário ou grupo CAMF" — não se
    mexe nela por causa de um rótulo de tela.
    """
    return None if user.is_staff else insts.first()


def instituicoes_do_usuario(user):
    """Mesma regra do InstituicaoScopedAdminMixin (ver ati_camf/admin.py e system_design.md):
    superusuário e grupo "CAMF" enxergam tudo; qualquer outro usuário só as instituições
    vinculadas a ele em usuario_instituicao."""
    if user.is_superuser or user.groups.filter(name='CAMF').exists():
        return instituicao.objects.all()
    ids = usuario_instituicao.objects.filter(usuario=user).values_list('instituicao_id', flat=True)
    return instituicao.objects.filter(id__in=ids)


def _id_inst(insts):
    """Id da instituição do usuário, para os exemplos saírem com o número real da ATI em vez de um
    placeholder que ela teria que trocar à mão. None quando o usuário enxerga várias (CAMF)."""
    primeira = insts.first()
    return primeira.id if primeira is not None and insts.count() == 1 else None


# ---------------------------------------------------------------------------------------------
# Trava de edição/exclusão das tabelas FINANCEIRAS (ati_orc + ati_acomp) pela própria ATI.
#
# Decisão do Paulo (09/10/2026): a ATI continua VENDO e ENVIANDO (Novo/planilha/grade), mas NÃO
# pode mais EDITAR nem EXCLUIR registro financeiro pelo portal — para alterar ou remover, solicita
# à CAMF por e-mail, que avalia com o time. Reversível por design: basta voltar a flag para True.
#
# Escopo: todo o CRUD genérico do portal (registro `TABELAS` = grupos orc/acomp/rh). NÃO afeta o
# finalístico (espaço participativo e relatório mensal têm telas próprias, fora de `TABELAS`) nem
# a CAMF, que mantém editar/excluir. Esconder o botão não basta — os endpoints de editar/excluir
# também recusam a ATI no servidor (senão bastaria digitar a URL).
ATI_PODE_EDITAR_FINANCEIRO = False
# E-mail mostrado à ATI na mensagem de bloqueio. Deixe '' para a mensagem sair sem endereço.
EMAIL_CONTATO_CAMF = settings.EMAIL_SUPORTE   # 21/10/2026: a caixa da TI


def _e_da_camf(user):
    return user.is_superuser or user.groups.filter(name='CAMF').exists()


# Gestor da ATI (decisão do Paulo, 02/11/2026). Tem tudo o que o usuário de ATI tem e, só ele na
# ATI, vê a Conferência e ENVIA o relatório mensal (inclusive a devolutiva) — os analistas
# escrevem, a responsabilidade do envio é do gestor. Pode haver mais de um por ATI.
#
# É um grupo do Django, não coluna: o gestor fica em `ATI` + `Gestor ATI`, marcado no /admin/.
# Cada conta de ATI tem uma instituição só, então o grupo não precisa dizer de qual ATI — o
# vínculo `usuario_instituicao` já diz. O grupo é criado pelo `seed_grupos_permissoes`.
GRUPO_GESTOR_ATI = 'Gestor ATI'


def e_gestor(user):
    """True = pode ver a Conferência e enviar relatório mensal. A CAMF sempre pode."""
    return _e_da_camf(user) or user.groups.filter(name=GRUPO_GESTOR_ATI).exists()


def msg_so_gestor(frase):
    return f'{frase} Se você deveria ser gestor, peça à TI da CAMF ({settings.EMAIL_SUPORTE}).'


def pode_editar_financeiro(user):
    """True = este usuário pode editar/excluir as tabelas financeiras pelo portal. A CAMF sempre
    pode; a ATI só quando a trava está liberada (`ATI_PODE_EDITAR_FINANCEIRO`)."""
    return ATI_PODE_EDITAR_FINANCEIRO or _e_da_camf(user)


def _msg_edicao_bloqueada():
    alvo = f' ({EMAIL_CONTATO_CAMF})' if EMAIL_CONTATO_CAMF else ''
    return ('Editar e excluir dados financeiros pelo portal está desabilitado para as ATIs. '
            f'Para alterar ou remover um registro, solicite à CAMF por e-mail{alvo} — o time avalia '
            'e faz a alteração.')


def _contexto_tabela(user, insts, tabela, extra=None):
    """Contexto comum das telas de uma tabela: o menu lateral marca o grupo certo e a barra de
    abas só mostra as tabelas do mesmo grupo (as 7 de orçamento OU as 6 de RH/financeiro) — com
    as 13 juntas a barra viraria uma parede."""
    contexto = {
        'instituicao_atual': escopo_do_usuario(user, insts),
        'tabela': tabela,
        'tabelas_menu': tabelas_do_grupo(tabela.grupo),
        'pagina_ativa': PAGINA_DO_GRUPO.get(tabela.grupo, 'rh'),
        # Controla se os botões Editar/Excluir aparecem na listagem (trava de 09/10/2026).
        'pode_editar': pode_editar_financeiro(user),
    }
    contexto.update(extra or {})
    return contexto


def login_view(request):
    """Senha confere → `acesso.iniciar_login` decide se entra direto ou se pede o código por
    e-mail (verificação em duas etapas, Sprint 2). `next` é respeitado só se for deste site —
    é por ele que o Django admin volta para onde estava (ver `acesso.admin_login_redirect`)."""
    from . import acesso
    proximo = request.POST.get('next') or request.GET.get('next') or ''
    if request.user.is_authenticated:
        return redirect(acesso.destino_seguro(request, proximo))
    erro = None
    if request.method == 'POST':
        usuario = authenticate(
            request,
            username=request.POST.get('username', '').strip(),
            password=request.POST.get('password', ''),
        )
        if usuario is not None:
            resposta = acesso.iniciar_login(request, usuario, proximo)
            if resposta is not None:
                return resposta
            login(request, usuario)
            return redirect(acesso.destino_seguro(request, proximo))
        erro = 'Usuário ou senha inválidos.'
    return render(request, 'portal/login.html', {
        'erro': erro, 'proximo': proximo, 'recuperacao_ativa': settings.EMAIL_CONFIGURADO})


def logout_view(request):
    logout(request)
    return redirect('portal:login')


@login_required(login_url='portal:login')
def alterar_senha_view(request):
    """Troca da própria senha, para quem já está autenticado.

    Usa o `PasswordChangeForm` do Django de propósito, por três motivos que não são óbvios:

    1. Ele **exige a senha atual**. Sem isso, um notebook deixado aberto numa mesa vira troca de
       senha por quem passar na frente — e aí a pessoa perde a conta para outra.
    2. Ele roda os 4 validadores de `AUTH_PASSWORD_VALIDATORS`, que já estão configurados
       (comprimento mínimo, senha comum, só-números, e semelhança com o nome de usuário).
    3. `update_session_auth_hash` abaixo: trocar a senha invalida o hash da sessão. **Sem essa
       chamada a pessoa é deslogada no meio da operação**, e a tela de login aparecendo depois de
       "salvar" parece que deu erro — quando na verdade deu certo.
    """
    if request.method == 'POST':
        form = PasswordChangeForm(request.user, request.POST)
        if form.is_valid():
            update_session_auth_hash(request, form.save())
            messages.success(request, 'Senha alterada. Ela já vale para o próximo acesso.')
            return redirect('portal:dashboard')
    else:
        form = PasswordChangeForm(request.user)
    return render(request, 'portal/alterar_senha.html', {'form': form})


@login_required(login_url='portal:login')
def dashboard_view(request):
    insts = instituicoes_do_usuario(request.user)
    # `regiao` no select_related por causa da coluna de região na tabela de planos: sem ele,
    # uma consulta extra por linha.
    planos = plano.objects.filter(instituicao__in=insts).select_related('regiao').order_by('nome')
    ativs = atividade.objects.filter(plano__in=planos)
    metas_qs = meta.objects.filter(plano__in=planos)
    orcamento_total = orcamento_rubrica.objects.filter(plano__in=planos).aggregate(s=Sum('valor'))['s'] or 0
    contexto = {
        'instituicao_atual': escopo_do_usuario(request.user, insts),
        'planos': planos,
        'num_atividades': ativs.count(),
        'num_metas': metas_qs.count(),
        'orcamento_total': orcamento_total,
        'pagina_ativa': 'dashboard',
    }
    return render(request, 'portal/dashboard.html', contexto)


@login_required(login_url='portal:login')
def atividades_view(request):
    insts = instituicoes_do_usuario(request.user)
    ativs = (
        atividade.objects.filter(plano__instituicao__in=insts)
        .select_related('plano', 'meta', 'classificacao_atividade', 'situacao_atividade', 'regiao')
        .order_by('plano__nome', 'codigo')
    )
    planos_qs = plano.objects.filter(instituicao__in=insts).order_by('nome')
    linhas_orcamento = (
        orcamento_rubrica.objects.filter(plano__in=planos_qs)
        .values('plano__id', 'plano__nome', 'rubrica_padrao__nome')
        .annotate(total=Sum('valor'))
        .order_by('plano__nome', '-total')
    )
    contexto = {
        'instituicao_atual': escopo_do_usuario(request.user, insts),
        'atividades': ativs,
        'linhas_orcamento': linhas_orcamento,
        'pagina_ativa': 'atividades',
    }
    return render(request, 'portal/atividades.html', contexto)


@login_required(login_url='portal:login')
def conferencia_view(request):
    """Tela de conferência: as somas do orçamento contra o valor contratado, os dois eixos
    (`orcamento_rubrica` × `orcamento_atividade`) um contra o outro, e — desde 08/10/2026, pedido
    do Paulo — o que a equipe da ATI está construindo no relatório mensal e no espaço
    participativo, pro supervisor acompanhar sem abrir tela por tela.

    Os dois eixos do orçamento descrevem o MESMO dinheiro (ver `system_design.md`) — não se somam,
    se conferem. Por isso a coluna de diferença entre eles existe: se der diferente de zero, alguma
    das duas faces do orçamento está incompleta.

    As duas seções novas (relatório mensal, espaço participativo) usam só campos que já existiam —
    `dt_criacao`/`dt_atualizacao` (todo model do projeto já tem) e `preenchido_por` do relatório
    mensal. **Nenhuma tabela mudou**: decisão do Paulo em 08/10/2026 de não acrescentar coluna de
    usuário em `espaco_participativo` (ela está no dump de produção) nem nas tabelas de orçamento
    (contrato das 4 ATIs) — "quem" fica de fora, "o quê" e "quando" já respondem a pergunta.

    Desde 02/11/2026 só o gestor da ATI (e a CAMF) entra aqui — ver `e_gestor`."""
    if not e_gestor(request.user):
        messages.error(request, msg_so_gestor('A Conferência é só do gestor da ATI.'))
        return redirect('portal:dashboard')
    insts = instituicoes_do_usuario(request.user)
    planos_qs = plano.objects.filter(instituicao__in=insts).order_by('nome')

    linhas, meses_map = [], {}
    for p in planos_qs:
        rub_qs = orcamento_rubrica.objects.filter(plano=p)
        ativ_qs = orcamento_atividade.objects.filter(atividade__plano=p)
        total_rub = rub_qs.aggregate(s=Sum('valor'))['s'] or Decimal('0')
        total_ativ = ativ_qs.aggregate(s=Sum('valor'))['s'] or Decimal('0')
        contratado = p.valor_contratado or Decimal('0')
        linhas.append({
            'plano': p,
            'contratado': contratado,
            'total_rubrica': total_rub,
            'total_atividade': total_ativ,
            'num_rubrica': rub_qs.count(),
            'num_atividade': ativ_qs.count(),
            'num_metas': meta.objects.filter(plano=p).count(),
            'num_atividades_cad': atividade.objects.filter(plano=p).count(),
            'dif_contratado': total_rub - contratado,
            'dif_eixos': total_rub - total_ativ,
            'bate_contratado': abs(total_rub - contratado) < TOLERANCIA_CONFERENCIA,
            'bate_eixos': abs(total_rub - total_ativ) < TOLERANCIA_CONFERENCIA,
        })
        for origem, qs in (('rubrica', rub_qs), ('atividade', ativ_qs)):
            for reg in qs.values('ano', 'mes').annotate(total=Sum('valor')).order_by('ano', 'mes'):
                chave = (p.id, reg['ano'], reg['mes'])
                alvo = meses_map.setdefault(chave, {
                    'plano': p.nome, 'ano': reg['ano'], 'mes': reg['mes'],
                    'rubrica': Decimal('0'), 'atividade': Decimal('0'),
                })
                alvo[origem] = reg['total'] or Decimal('0')

    # Um bloco por plano (02/11/2026). Antes era uma lista corrida: com 2 planos, os meses
    # apareciam duas vezes seguidas sem dizer de qual plano era cada sequência.
    meses_por_plano = {}
    for chave in sorted(meses_map):
        registro = meses_map[chave]
        registro['dif'] = registro['rubrica'] - registro['atividade']
        registro['bate'] = abs(registro['dif']) < TOLERANCIA_CONFERENCIA
        meses_por_plano.setdefault(chave[0], []).append(registro)

    # Largura da barra de proporção, relativa ao maior mês DO PRÓPRIO PLANO. Serve para enxergar a
    # distribuição do orçamento ao longo do ciclo sem ler 12 (ou 16) números em coluna. Com o teto
    # comum, o plano menor (PI) virava um risco de 5% e a distribuição dele sumia.
    blocos_mes = []
    for meses in meses_por_plano.values():
        teto = max((l['rubrica'] for l in meses), default=Decimal('0'))
        for l in meses:
            l['pct'] = int(l['rubrica'] / teto * 100) if teto > 0 else 0
        blocos_mes.append({'plano': meses[0]['plano'], 'meses': meses})
    num_meses = len({(l['ano'], l['mes']) for b in blocos_mes for l in b['meses']})

    # ---- Produção da equipe: relatório mensal + espaço participativo (08/10/2026) ----
    # Região é o elo até a instituição — mesma regra de `portal/arquivos.py:_inst_da_evidencia` e
    # `relatorio.py:_regioes_da_conta`. `dt_fim__isnull=True` pega só o vínculo vigente.
    regioes_ids = list(instituicao_regiao.objects.filter(
        instituicao__in=insts, dt_fim__isnull=True).values_list('regiao_id', flat=True))

    from datetime import date as _date
    mes_atual = f'{_date.today().year}-{_date.today().month:02d}'

    relatorios_mes = registro_entrega.objects.filter(regiao_id__in=regioes_ids)
    relatorios_recentes = (relatorios_mes.select_related('meta_padrao_monitoramento', 'regiao',
                                                          'preenchido_por')
                           .order_by('-dt_atualizacao')[:20])
    relatorio_stats = {
        'total_mes': relatorios_mes.filter(periodo_avaliatorio=mes_atual).count(),
        'enviados_mes': relatorios_mes.filter(periodo_avaliatorio=mes_atual,
                                              enviado_em__isnull=False).count(),
        'incompletos': relatorios_mes.filter(status='incompleto').count(),
    }

    espacos_recentes = (espaco_participativo.objects.filter(atividade__plano__instituicao__in=insts)
                        .select_related('atividade', 'categoria_espaco_participativo', 'regiao')
                        .order_by('-dt_atualizacao')[:20])
    espaco_stats = {
        'total_mes': espaco_participativo.objects.filter(
            atividade__plano__instituicao__in=insts, dt_criacao__year=_date.today().year,
            dt_criacao__month=_date.today().month).count(),
    }

    contexto = {
        'instituicao_atual': escopo_do_usuario(request.user, insts),
        'linhas': linhas,
        'blocos_mes': blocos_mes,
        'num_meses': num_meses,
        'total_geral_rubrica': sum((l['total_rubrica'] for l in linhas), Decimal('0')),
        'total_geral_atividade': sum((l['total_atividade'] for l in linhas), Decimal('0')),
        'pagina_ativa': 'conferencia',
        'mes_atual': mes_atual,
        'relatorios_recentes': relatorios_recentes,
        'relatorio_stats': relatorio_stats,
        'espacos_recentes': espacos_recentes,
        'espaco_stats': espaco_stats,
    }
    return render(request, 'portal/conferencia.html', contexto)


def _valor_exibicao(obj, campo):
    display_fn = getattr(obj, f'get_{campo}_display', None)
    if display_fn:
        return display_fn()
    valor = getattr(obj, campo)
    return valor if valor not in (None, '') else '—'


def _linhas_lista(tabela, insts):
    objetos = tabela.queryset_da_instituicao(insts)
    colunas = [tabela.model._meta.get_field(c).verbose_name for c in tabela.colunas_lista]
    linhas = [{'obj': obj, 'valores': [_valor_exibicao(obj, c) for c in tabela.colunas_lista]} for obj in objetos]
    return colunas, linhas


def _listagem(request, tabela_slug, grupo, padrao, template):
    """Mecânica comum das duas listagens. O que muda entre elas é só o grupo, a tabela padrão e o
    template — o resto (escopo por instituição, colunas, linhas) é idêntico."""
    tabela = get_tabela_ou_404(tabela_slug or padrao)
    # Entrar por `/orcamento/timesheet/` (ou o inverso) mostraria a tabela sob o cabeçalho errado
    # e com a barra de abas de outro grupo. Manda para a URL que é dela.
    if tabela.grupo != grupo:
        return redirect(tabela.rota_lista, tabela_slug=tabela.slug)
    insts = instituicoes_do_usuario(request.user)
    colunas, linhas = _linhas_lista(tabela, insts)
    return render(request, template, _contexto_tabela(request.user, insts, tabela, {
        'colunas': colunas,
        'linhas': linhas,
    }))


@login_required(login_url='portal:login')
def acompanhamento_view(request, tabela_slug=None):
    """Listagem do grupo `acomp` — o EXECUTADO no dinheiro: fornecedor e lançamento."""
    return _listagem(request, tabela_slug, 'acomp', 'fornecedor', 'portal/acompanhamento.html')


@login_required(login_url='portal:login')
def rh_view(request, tabela_slug=None):
    """Listagem do grupo `rh` — as pessoas: funcionário, cargo, folha, custo, rateio, timesheet.
    Junta tabelas de `ati_orc` e de `ati_acomp`: o agrupamento é por assunto, não por app."""
    return _listagem(request, tabela_slug, 'rh', 'funcionario', 'portal/rh.html')


@login_required(login_url='portal:login')
def orcamento_view(request, tabela_slug=None):
    """Listagem do grupo `orc` — o PLANEJADO: metas, atividades, orçamento mês a mês."""
    return _listagem(request, tabela_slug, 'orc', 'meta', 'portal/orcamento.html')


# --------------------------------------------------------------------------- grade


def _salvar_grade(request, tabela, insts, linhas, origens):
    """Injeta a instituição do usuário quando a tabela tem esse campo direto, valida e grava tudo
    numa transação. Retorna (qtd_salva, erros_por_linha)."""
    # SÓ preenche sozinho quando o usuário tem UMA instituição. Para superusuário, `insts` são
    # todas as cinco e `insts.first()` devolvia ADAI por ordem alfabética — as linhas nasciam
    # atribuídas à ADAI em silêncio. Sem o padrão, `instituicao_id` passa a ser exigida no
    # arquivo, e a validação recusa em voz alta em vez de gravar na instituição errada.
    if tabela.tem_instituicao_direta and insts.count() == 1:
        inst_padrao = str(insts.first().id)
        for linha in linhas:
            linha.setdefault('instituicao_id', inst_padrao)
    instancias, erros = validar_grade(tabela, linhas, insts, origens)
    if erros:
        return 0, erros
    itens = itens_de_alerta(tabela, instancias)   # antes de gravar — ver a docstring dela
    qtd = salvar_tudo(instancias, tabela)
    avisos.registrar_do_envio(tabela, instancias, itens, request.user)   # para a CAMF (item J)
    for alerta in resumir_itens(itens):
        messages.warning(request, f'Atenção (foi gravado): {alerta}')
    return qtd, {}


@login_required(login_url='portal:login')
def grade_view(request, tabela_slug):
    tabela = get_tabela_ou_404(tabela_slug)
    insts = instituicoes_do_usuario(request.user)
    if not tabela.tem_grade:
        messages.info(
            request,
            f'{tabela.nome} não tem grade — são colunas demais pra caber numa planilha legível. '
            f'Use o envio de planilha (XLSX/CSV) ou o formulário.')
        return redirect('portal:upload', tabela_slug=tabela.slug)
    if tabela.grade == 'meses':
        return _grade_meses(request, tabela, insts)
    return _grade_generica(request, tabela, insts)


def _grade_generica(request, tabela, insts):
    colunas = grade_mod.colunas_grade(tabela, insts)
    brutos, erros = [], {}
    if request.method == 'POST':
        brutos, linhas, origens, erros = grade_mod.ler_grade_generica(request.POST, colunas)
        if not erros:
            if not linhas:
                erros = {0: {'__linha__': ['Nenhuma linha preenchida — nada foi salvo.']}}
            else:
                qtd, erros = _salvar_grade(request, tabela, insts, linhas, origens)
                if not erros:
                    messages.success(request, f'{qtd} linha(s) de {tabela.nome} salva(s).')
                    return redirect(tabela.rota_lista, tabela_slug=tabela.slug)
    linhas_render = grade_mod.render_generica(colunas, brutos, erros)
    return render(request, 'portal/grade.html', _contexto_tabela(request.user, insts, tabela, {
        'colunas': colunas,
        'linhas_grade': linhas_render,
        'num_linhas': len(linhas_render),
        'total_erros': grade_mod.contar_erros(erros),
    }))


def _grade_meses(request, tabela, insts):
    config = tabela.grade_meses
    colunas_chave = grade_mod.colunas_grade(tabela, insts, campos=config.campos_chave)
    fonte = request.POST if request.method == 'POST' else request.GET
    mes_inicio = fonte.get('mes_inicio') or grade_mod.MES_INICIO_PADRAO
    mes_fim = fonte.get('mes_fim') or grade_mod.MES_FIM_PADRAO
    meses = grade_mod.intervalo_de_meses(mes_inicio, mes_fim)

    brutos, erros = [], {}
    if request.method == 'POST':
        brutos, linhas, origens, erros = grade_mod.ler_grade_meses(request.POST, tabela, colunas_chave, meses)
        if not erros:
            if not linhas:
                erros = {0: {'__linha__': ['Nenhuma linha preenchida — nada foi salvo.']}}
            else:
                qtd, erros = _salvar_grade(request, tabela, insts, linhas, origens)
                if not erros:
                    messages.success(
                        request,
                        f'{qtd} linha(s) de {tabela.nome} salva(s) — '
                        f'{len(set(o[0] for o in origens))} linha(s) da tela × os meses preenchidos.')
                    return redirect(tabela.rota_lista, tabela_slug=tabela.slug)
    linhas_render = grade_mod.render_meses(colunas_chave, meses, brutos, erros)
    return render(request, 'portal/grade_meses.html', _contexto_tabela(request.user, insts, tabela, {
        'colunas': colunas_chave,
        'meses': meses,
        'linhas_grade': linhas_render,
        'num_linhas': len(linhas_render),
        'mes_inicio': f'{meses[0]["ano"]}-{meses[0]["mes"]:02d}',
        'mes_fim': f'{meses[-1]["ano"]}-{meses[-1]["mes"]:02d}',
        'rotulo_intervalo': grade_mod.rotulo_intervalo(meses),
        'rotulo_valor': config.rotulo_valor,
        'total_erros': grade_mod.contar_erros(erros),
    }))


# --------------------------------------------------------------------------- CRUD de 1 linha


@login_required(login_url='portal:login')
def crud_form_view(request, tabela_slug, pk=None):
    tabela = get_tabela_ou_404(tabela_slug)
    insts = instituicoes_do_usuario(request.user)
    # Editar registro existente está desabilitado para a ATI (trava de 09/10/2026). Criar (pk=None)
    # segue liberado — a trava é só sobre alterar/excluir o que já existe.
    if pk is not None and not pode_editar_financeiro(request.user):
        messages.error(request, _msg_edicao_bloqueada())
        return redirect(tabela.rota_lista, tabela_slug=tabela_slug)
    instancia = None
    if pk is not None:
        instancia = get_object_or_404(tabela.queryset_da_instituicao(insts), pk=pk)
    FormClass = form_class_para(tabela, insts)
    if request.method == 'POST':
        form = FormClass(request.POST, instance=instancia)
        if form.is_valid():
            # Linha nova sai com id do bloco da ATI (`portal/ids_bloco.py`). Em transação porque é
            # dentro dela que o cálculo do próximo id livre trava a faixa contra envio simultâneo.
            with transaction.atomic():
                obj = form.save(commit=False)
                if instancia is None:
                    atribuir_id_do_bloco(tabela, obj)
                    obj.save(force_insert=True)
                else:
                    obj.save()
                form.save_m2m()
            messages.success(request, f'{tabela.nome} salvo com sucesso.')
            return redirect(tabela.rota_lista, tabela_slug=tabela_slug)
    else:
        form = FormClass(instance=instancia)
    return render(request, 'portal/crud_form.html', _contexto_tabela(request.user, insts, tabela, {
        'form': form,
        'editando': instancia is not None,
    }))


@login_required(login_url='portal:login')
def crud_delete_view(request, tabela_slug, pk):
    tabela = get_tabela_ou_404(tabela_slug)
    insts = instituicoes_do_usuario(request.user)
    # Excluir está desabilitado para a ATI (trava de 09/10/2026) — só a CAMF remove.
    if not pode_editar_financeiro(request.user):
        messages.error(request, _msg_edicao_bloqueada())
        return redirect(tabela.rota_lista, tabela_slug=tabela_slug)
    instancia = get_object_or_404(tabela.queryset_da_instituicao(insts), pk=pk)
    if request.method == 'POST':
        instancia.delete()
        messages.success(request, f'{tabela.nome} excluído.')
        return redirect(tabela.rota_lista, tabela_slug=tabela_slug)
    return render(request, 'portal/crud_confirmar_exclusao.html', _contexto_tabela(request.user, insts, tabela, {
        'objeto': instancia,
    }))


# --------------------------------------------------------------------------- envio de arquivo


def _decodificar(bruto):
    for encoding in ('utf-8-sig', 'utf-8', 'latin-1'):
        try:
            return bruto.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise UnicodeDecodeError('utf-8', bruto, 0, 1, 'não foi possível decodificar o arquivo')


def _formato_do_envio(nome_arquivo, aba):
    """A extensão manda, a aba é só o palpite inicial — mandar o .xlsx pela aba de CSV é o erro
    mais provável de quem vive em Excel, e não faz sentido rejeitar por isso."""
    nome = (nome_arquivo or '').lower()
    if nome.endswith('.xlsx') or nome.endswith('.xlsm'):
        return 'xlsx'
    if nome.endswith('.sql'):
        return 'sql'
    if nome.endswith('.csv') or nome.endswith('.txt'):
        return 'csv'
    return aba if aba in ('csv', 'sql', 'xlsx') else 'csv'


@login_required(login_url='portal:login')
def enviar_view(request):
    tabela_slug = request.GET.get('tabela')
    if tabela_slug:
        get_tabela_ou_404(tabela_slug)  # 404 se o slug não existir, antes de redirecionar
        return redirect('portal:upload', tabela_slug=tabela_slug)
    # Sem lista própria: `grupos_portal` (context processor) já traz TODAS as tabelas do portal
    # agrupadas. A ATI escolhe qualquer uma que seja responsabilidade dela.
    #
    # O que a protege não é esta tela e sim o registro `TABELAS`: ele É a lista do que a ATI pode
    # preencher. Catálogo da CAMF, `camf.*` e qualquer tabela fora dele não estão registrados, e
    # `get_tabela_ou_404` recusa o slug antes de qualquer coisa. O escopo por instituição continua
    # valendo linha a linha depois disso.
    contexto = {
        'instituicao_atual': escopo_do_usuario(request.user, instituicoes_do_usuario(request.user)),
        'pagina_ativa': 'enviar',
    }
    return render(request, 'portal/enviar.html', contexto)


@login_required(login_url='portal:login')
def upload_view(request, tabela_slug):
    tabela = get_tabela_ou_404(tabela_slug)
    insts = instituicoes_do_usuario(request.user)
    erros = []
    aba_ativa = request.POST.get('aba') or request.GET.get('aba', 'planilha')

    if request.method == 'POST':
        arquivo = request.FILES.get('arquivo')
        if arquivo is None:
            erros = ['Selecione um arquivo antes de enviar.']
        else:
            bruto = arquivo.read()
            formato = _formato_do_envio(arquivo.name, 'sql' if aba_ativa == 'sql' else 'csv')
            if (arquivo.name or '').lower().endswith('.xls'):
                erros = ['O formato .xls (Excel antigo) não é aceito — abra no Excel e salve como '
                         '.xlsx ou .csv.']
            elif formato == 'xlsx':
                linhas, erros = seguranca.extrair_linhas_xlsx(bruto)
            else:
                try:
                    texto = _decodificar(bruto)
                except UnicodeDecodeError:
                    texto, erros = None, ['Não consegui ler o arquivo (encoding não reconhecido) — '
                                          'salve como UTF-8 e tente de novo.']
                if not erros:
                    if formato == 'sql':
                        linhas, erros = seguranca.extrair_linhas_insert(texto, tabela.tabela_sql)
                    else:
                        linhas, erros = seguranca.extrair_linhas_csv(texto)
            if not erros:
                # Planilha (CSV/XLSX) é o formato "fácil" — diferente do script SQL real (que já
                # vem com instituicao_id explícito), aqui a instituição é sempre a do usuário
                # logado, não precisa aparecer na planilha.
                # `insts.count() == 1`: ver a nota em `_salvar_grade`. Para quem enxerga as cinco
                # instituições, adivinhar aqui gravava tudo na ADAI sem avisar.
                if formato != 'sql' and tabela.tem_instituicao_direta and insts.count() == 1:
                    inst_padrao = str(insts.first().id)
                    for linha in linhas:
                        linha.setdefault('instituicao_id', inst_padrao)
                instancias, erros = validar_e_preparar(tabela, linhas, insts)
                if not erros:
                    itens = itens_de_alerta(tabela, instancias)
                    qtd = salvar_tudo(instancias, tabela)
                    avisos.registrar_do_envio(tabela, instancias, itens, request.user)   # item J
                    messages.success(request, f'{qtd} registro(s) de {tabela.nome} importado(s) com sucesso.')
                    for alerta in resumir_itens(itens):
                        messages.warning(request, f'Atenção (o envio foi gravado): {alerta}')
                    return redirect(tabela.rota_lista, tabela_slug=tabela_slug)

    return render(request, 'portal/upload.html', _contexto_tabela(request.user, insts, tabela, {
        'erros': erros,
        'aba_ativa': 'sql' if aba_ativa == 'sql' else 'planilha',
        'campos_esperados': exemplos.colunas_csv(tabela),
        'fks_sem_opcao': exemplos.fks_sem_opcao(tabela, insts),
        'exemplo_csv': exemplos.gerar_exemplo_csv(tabela, insts),
        'exemplo_sql': exemplos.gerar_exemplo_sql(tabela, insts),
    }))


@login_required(login_url='portal:login')
def exemplo_download_view(request, tabela_slug, formato):
    tabela = get_tabela_ou_404(tabela_slug)
    insts = instituicoes_do_usuario(request.user)
    if formato == 'csv':
        conteudo = exemplos.gerar_exemplo_csv(tabela, insts)
        content_type = 'text/csv; charset=utf-8'
    elif formato == 'sql':
        conteudo = exemplos.gerar_exemplo_sql(tabela, insts)
        content_type = 'text/plain; charset=utf-8'
    elif formato == 'xlsx':
        conteudo = exemplos.gerar_exemplo_xlsx(tabela, insts)
        content_type = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    else:
        raise Http404('Formato de exemplo não reconhecido.')
    resposta = HttpResponse(conteudo, content_type=content_type)
    resposta['Content-Disposition'] = f'attachment; filename="exemplo_{tabela.slug}.{formato}"'
    return resposta
