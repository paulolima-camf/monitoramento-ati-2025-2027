# -*- coding: utf-8 -*-
"""Envio de e-mail do sistema (Sprint 2, 20/10/2026 — ver demandas.md da raiz).

Uma regra só, e ela vale para todo e-mail: **falha de envio nunca quebra a ação de quem está
usando o sistema.** A devolução de um relatório já foi gravada quando o aviso sai; se o Google
recusar ou demorar, a CAMF vê um aviso na tela e o erro vai para o log (`journalctl -u
monitoramento` na VM) — mas a devolução continua feita.

A exceção é o código da verificação em duas etapas: lá a falha TEM que aparecer, porque sem o
e-mail a pessoa não entra. Quem chama recebe o booleano e decide.

E-mail em texto puro, de propósito: chega igual em qualquer cliente, não cai em filtro de
promoção, e não há o que formatar além de um link.
"""
import logging

from django.conf import settings
from django.core.mail import EmailMessage, get_connection
from django.template.loader import render_to_string

from ati_camf.models import usuario_instituicao

logger = logging.getLogger(__name__)


def enviar(assunto, destinatarios, template, contexto):
    """Um e-mail por destinatário (ninguém vê o endereço do colega). Devolve quantos saíram."""
    if not destinatarios:
        return 0
    corpo = render_to_string(template, contexto)
    try:
        with get_connection(fail_silently=False) as conexao:
            mensagens = [EmailMessage(assunto, corpo, settings.DEFAULT_FROM_EMAIL, [d],
                                      connection=conexao) for d in destinatarios]
            return conexao.send_messages(mensagens) or 0
    except Exception:   # SMTP fora, senha de app revogada, timeout — nada disso derruba a tela
        logger.exception('Falha ao enviar e-mail "%s" para %d destinatário(s)', assunto, len(destinatarios))
        return 0


def destinatarios_da_ati(instituicao):
    """(com_email, sem_email) — os usuários ATIVOS vinculados à ATI. `sem_email` é a lista de
    nomes de usuário que a CAMF precisa corrigir no admin para passarem a receber aviso."""
    vinculos = (usuario_instituicao.objects.filter(instituicao=instituicao, usuario__is_active=True)
                .select_related('usuario'))
    com, sem = [], []
    for v in vinculos:
        email = (v.usuario.email or '').strip()
        if email:
            if email not in com:
                com.append(email)
        else:
            sem.append(v.usuario.username)
    return com, sem
