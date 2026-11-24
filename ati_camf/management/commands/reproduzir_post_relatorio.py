# -*- coding: utf-8 -*-
"""Reproduz o "Salvar" de uma ficha do relatório mensal como uma pessoa, SEM GRAVAR NADA (24/11/2026).

    manage.py reproduzir_post_relatorio --usuario jacqueline.ibgp --registro 66

Para diagnosticar erro 500 sem pedir à ATI que tente de novo: abre a ficha como a pessoa, monta o
POST com o que já está preenchido na tela (os mesmos campos do formulário) e envia — tudo dentro de
uma transação que é DESFEITA no final. Se der erro, imprime o traceback completo. E-mail não sai
(backend em memória durante o comando).
"""
import traceback
from html.parser import HTMLParser

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.test import Client, override_settings


class _Form(HTMLParser):
    """Campos de <form id="form-relatorio"> e os de fora com form="form-relatorio"."""
    def __init__(self):
        super().__init__()
        self.dentro, self.dados, self._ta, self._sel = False, [], None, None
        self.desmarcados = []     # caixas de marcar NÃO marcadas: (nome, valor)

    def _do_form(self, a):
        return self.dentro or a.get('form') == 'form-relatorio'

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'form':
            self.dentro = a.get('id') == 'form-relatorio'
            return
        if not self._do_form(a) or not a.get('name') or 'disabled' in a:
            if tag == 'select':
                self._sel = None
            return
        if tag == 'input':
            tipo = (a.get('type') or 'text').lower()
            if tipo in ('checkbox', 'radio') and 'checked' not in a:
                if tipo == 'checkbox':
                    self.desmarcados.append((a['name'], a.get('value', 'on')))
                return
            if tipo in ('submit', 'button', 'file'):
                return
            self.dados.append((a['name'], a.get('value', 'on' if tipo == 'checkbox' else '')))
        elif tag == 'textarea':
            self._ta = [a['name'], '']
        elif tag == 'select':
            self._sel = [a['name'], None, None]
        elif tag == 'option' and self._sel is not None:
            v = a.get('value', '')
            if self._sel[2] is None:
                self._sel[2] = v
            if 'selected' in a:
                self._sel[1] = v

    def handle_data(self, data):
        if self._ta is not None:
            self._ta[1] += data

    def handle_endtag(self, tag):
        if tag == 'form':
            self.dentro = False
        elif tag == 'textarea' and self._ta is not None:
            self.dados.append(tuple(self._ta))
            self._ta = None
        elif tag == 'select' and self._sel is not None:
            self.dados.append((self._sel[0], self._sel[1] if self._sel[1] is not None else (self._sel[2] or '')))
            self._sel = None


class _Desfazer(Exception):
    pass


class Command(BaseCommand):
    help = 'Reproduz o Salvar de uma ficha do relatório mensal como uma pessoa, sem gravar nada.'

    def add_arguments(self, parser):
        parser.add_argument('--usuario', required=True)
        parser.add_argument('--registro', type=int, required=True)
        parser.add_argument('--marcar', default='',
                            help='Marca TAMBÉM as caixas desmarcadas destes campos (ex.: espacos,atividades) '
                                 '— simula a pessoa marcando. Continua sem gravar nada.')

    def handle(self, *args, **o):
        u = User.objects.filter(username=o['usuario']).first()
        if u is None:
            raise CommandError('Usuário não encontrado.')
        url = f'/portal/relatorio/{o["registro"]}/'
        with override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
                               ALLOWED_HOSTS=['*'], SECURE_SSL_REDIRECT=False):
            c = Client(raise_request_exception=True)
            c.force_login(u)
            try:
                with transaction.atomic():
                    r = c.get(url, secure=True)
                    self.stdout.write(f'GET {url}: {r.status_code}')
                    if r.status_code != 200:
                        raise _Desfazer()
                    p = _Form()
                    p.feed(r.content.decode('utf-8'))
                    dados = {}
                    for k, v in p.dados:
                        dados.setdefault(k, []).append(v)
                    dados.pop('csrfmiddlewaretoken', None)
                    marcar = {x.strip() for x in o['marcar'].split(',') if x.strip()}
                    for k, v in p.desmarcados:
                        if k in marcar:
                            dados.setdefault(k, []).append(v)
                    for k in sorted(marcar):
                        self.stdout.write(f'Marcando {k}: {len(dados.get(k, []))} caixa(s)')
                    self.stdout.write(f'Campos enviados: {sorted(dados)}')
                    r = c.post(url, dados, secure=True)
                    self.stdout.write(self.style.SUCCESS(f'POST {url}: {r.status_code} (sem erro)'))
                    raise _Desfazer()
            except _Desfazer:
                self.stdout.write('Transação desfeita — nada foi gravado.')
            except Exception:
                self.stdout.write(self.style.ERROR('ERRO reproduzido (nada foi gravado):'))
                self.stdout.write(traceback.format_exc())
