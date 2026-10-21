# -*- coding: utf-8 -*-
"""Acesso ao sistema: verificação em duas etapas por e-mail e "esqueci minha senha" (Sprint 2,
20/10/2026 — US-3.1 e US-3.2, ver demandas.md da raiz).

VERIFICAÇÃO EM DUAS ETAPAS
--------------------------
Senha certa não loga mais direto: o sistema manda um código de 6 dígitos para o e-mail da pessoa,
válido por 10 minutos, com no máximo 5 tentativas. Só depois do código é que `login()` acontece.

Nada disso tem tabela. O código pendente vive na SESSÃO (como hash, nunca em claro), e o
"lembrar este navegador por 30 dias" (decisão do Paulo, 20/10) é um cookie ASSINADO com a
`SECRET_KEY` que carrega o id do usuário e um pedaço derivado do hash da senha — trocou a senha,
todo navegador lembrado deixa de valer, sem precisar apagar nada.

Liga e desliga por `DOIS_FATORES_ATIVO` no `.env`. Nasce desligada: ver `settings.py`.

O DJANGO ADMIN PASSA POR AQUI
-----------------------------
`/admin/login/` redireciona para o login do portal (ver `ati/urls.py`). Sem isso o admin seria
uma segunda porta de entrada, só com senha, e a verificação em duas etapas não protegeria
justamente as contas com mais poder.
"""
import secrets
import time

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth import views as auth_views
from django.core import signing
from django.shortcuts import redirect, render
from django.urls import reverse, reverse_lazy
from django.utils.crypto import constant_time_compare, salted_hmac
from django.utils.http import url_has_allowed_host_and_scheme

from . import emails

VALIDADE_CODIGO_S = 10 * 60
MAX_TENTATIVAS = 5
MAX_REENVIOS = 3
INTERVALO_REENVIO_S = 60
DIAS_LEMBRAR = 30
COOKIE_LEMBRAR = 'camf_dispositivo'
_SAL_COOKIE = 'portal.acesso.dispositivo'
_CHAVE_SESSAO = 'acesso_pendente'
_BACKEND = 'django.contrib.auth.backends.ModelBackend'


# --------------------------------------------------------------------------- destino pós-login

def destino_seguro(request, candidato):
    """O `next` só vale se for deste próprio site — senão vira redirecionamento aberto (o link do
    e-mail de phishing manda para `?next=https://site-falso`)."""
    if candidato and url_has_allowed_host_and_scheme(
            candidato, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return candidato
    return reverse('portal:dashboard')


def admin_login_redirect(request):
    """`/admin/login/` → login do portal, preservando o `next` (ver docstring do módulo)."""
    proximo = request.GET.get('next') or reverse('admin:index')
    return redirect(f"{reverse('portal:login')}?next={proximo}")


# --------------------------------------------------------------------------- navegador lembrado

def _impressao_da_senha(user):
    return salted_hmac(_SAL_COOKIE, user.password).hexdigest()[:20]


def navegador_lembrado(request, user):
    bruto = request.COOKIES.get(COOKIE_LEMBRAR)
    if not bruto:
        return False
    try:
        dado = signing.loads(bruto, salt=_SAL_COOKIE, max_age=DIAS_LEMBRAR * 24 * 3600)
    except signing.BadSignature:
        return False
    return dado.get('u') == user.pk and constant_time_compare(dado.get('h', ''), _impressao_da_senha(user))


def _lembrar_navegador(resposta, user):
    valor = signing.dumps({'u': user.pk, 'h': _impressao_da_senha(user)}, salt=_SAL_COOKIE)
    resposta.set_cookie(COOKIE_LEMBRAR, valor, max_age=DIAS_LEMBRAR * 24 * 3600, httponly=True,
                        secure=settings.SESSION_COOKIE_SECURE, samesite='Lax')


# --------------------------------------------------------------------------- código

def _hash_codigo(codigo, user_id):
    return salted_hmac('portal.acesso.codigo', f'{user_id}:{codigo}').hexdigest()


def _enviar_codigo(request, user):
    """Gera um código novo, guarda o hash na sessão e manda por e-mail. Devolve True se saiu."""
    codigo = f'{secrets.randbelow(10 ** 6):06d}'
    pendente = request.session.get(_CHAVE_SESSAO, {})
    pendente.update({'uid': user.pk, 'hash': _hash_codigo(codigo, user.pk),
                     'expira': time.time() + VALIDADE_CODIGO_S, 'tentativas': 0,
                     'enviado_em': time.time()})
    request.session[_CHAVE_SESSAO] = pendente
    return emails.enviar('Seu código de acesso — Monitoramento CAMF', [user.email],
                         'portal/email/codigo_acesso.txt',
                         {'codigo': codigo, 'minutos': VALIDADE_CODIGO_S // 60, 'user': user}) == 1


def iniciar_login(request, user, proximo):
    """Chamado pelo login depois de a SENHA conferir. Devolve a resposta HTTP a dar, ou None
    quando o login já pode acontecer direto (verificação desligada, ou navegador lembrado)."""
    if not settings.DOIS_FATORES_ATIVO or navegador_lembrado(request, user):
        return None
    if not (user.email or '').strip():
        return render(request, 'portal/login.html', {
            'erro': 'Sua conta não tem e-mail cadastrado, e o código de acesso é enviado por '
                    f'e-mail. Peça à TI da CAMF ({settings.EMAIL_SUPORTE}) para cadastrar.',
            'recuperacao_ativa': settings.EMAIL_CONFIGURADO, 'proximo': proximo})
    request.session[_CHAVE_SESSAO] = {'reenvios': 0, 'proximo': proximo}
    if not _enviar_codigo(request, user):
        request.session.pop(_CHAVE_SESSAO, None)
        return render(request, 'portal/login.html', {
            'erro': 'Não foi possível enviar o código de acesso agora. Tente de novo em alguns '
                    f'minutos; se persistir, avise a TI ({settings.EMAIL_SUPORTE}).',
            'recuperacao_ativa': settings.EMAIL_CONFIGURADO, 'proximo': proximo})
    return redirect('portal:verificar_codigo')


def _mascarar(email):
    nome, _, dominio = email.partition('@')
    return f'{nome[:2]}{"•" * max(len(nome) - 2, 1)}@{dominio}'


def verificar_codigo_view(request):
    pendente = request.session.get(_CHAVE_SESSAO)
    if not pendente or 'uid' not in pendente:
        return redirect('portal:login')
    user = get_user_model().objects.filter(pk=pendente['uid'], is_active=True).first()
    if user is None:
        request.session.pop(_CHAVE_SESSAO, None)
        return redirect('portal:login')

    erro = None
    if request.method == 'POST' and request.POST.get('acao') == 'reenviar':
        if pendente.get('reenvios', 0) >= MAX_REENVIOS:
            erro = 'Limite de reenvios atingido. Volte ao login e entre de novo.'
        elif time.time() - pendente.get('enviado_em', 0) < INTERVALO_REENVIO_S:
            erro = 'Aguarde um minuto antes de pedir outro código.'
        else:
            pendente['reenvios'] = pendente.get('reenvios', 0) + 1
            request.session[_CHAVE_SESSAO] = pendente
            if _enviar_codigo(request, user):
                messages.success(request, 'Enviamos um código novo. O anterior deixou de valer.')
                return redirect('portal:verificar_codigo')
            erro = 'Não foi possível reenviar agora. Tente de novo em alguns minutos.'
    elif request.method == 'POST':
        codigo = (request.POST.get('codigo') or '').strip().replace(' ', '')
        if time.time() > pendente['expira']:
            erro = 'O código expirou. Peça outro abaixo.'
        elif pendente['tentativas'] >= MAX_TENTATIVAS:
            erro = 'Tentativas esgotadas para este código. Peça outro abaixo.'
        elif constant_time_compare(_hash_codigo(codigo, user.pk), pendente['hash']):
            proximo = pendente.get('proximo')
            lembrar = bool(request.POST.get('lembrar'))
            request.session.pop(_CHAVE_SESSAO, None)
            login(request, user, backend=_BACKEND)
            resposta = redirect(destino_seguro(request, proximo))
            if lembrar:
                _lembrar_navegador(resposta, user)
            return resposta
        else:
            pendente['tentativas'] += 1
            request.session[_CHAVE_SESSAO] = pendente
            restantes = MAX_TENTATIVAS - pendente['tentativas']
            erro = (f'Código incorreto. Restam {restantes} tentativa(s).' if restantes
                    else 'Código incorreto. Tentativas esgotadas — peça outro abaixo.')
    return render(request, 'portal/verificar_codigo.html', {
        'erro': erro, 'email_mascarado': _mascarar(user.email), 'dias_lembrar': DIAS_LEMBRAR})


# --------------------------------------------------------------------------- esqueci minha senha

def _exige_email(view):
    """Sem e-mail configurado, a tela de recuperação NÃO anuncia "enviamos um e-mail" — a pessoa
    esperaria por algo que nunca chega. Mostra a alternativa (falar com a TI) no lugar."""
    def embrulho(request, *args, **kwargs):
        if not settings.EMAIL_CONFIGURADO:
            return render(request, 'portal/senha_recuperar.html', {'indisponivel': True})
        return view(request, *args, **kwargs)
    return embrulho


recuperar_senha_view = _exige_email(auth_views.PasswordResetView.as_view(
    template_name='portal/senha_recuperar.html',
    email_template_name='portal/email/recuperar_senha.txt',
    subject_template_name='portal/email/recuperar_senha_assunto.txt',
    success_url=reverse_lazy('portal:recuperar_senha_enviado')))
recuperar_senha_enviado_view = auth_views.PasswordResetDoneView.as_view(
    template_name='portal/senha_recuperar_enviado.html')
redefinir_senha_view = _exige_email(auth_views.PasswordResetConfirmView.as_view(
    template_name='portal/senha_redefinir.html',
    success_url=reverse_lazy('portal:redefinir_senha_ok')))
redefinir_senha_ok_view = auth_views.PasswordResetCompleteView.as_view(
    template_name='portal/senha_redefinir_ok.html')
