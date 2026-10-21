# -*- coding: utf-8 -*-
"""Confere as contas antes de ligar a verificação em duas etapas (US-3.2, Sprint 2, 20/10/2026).

    python manage.py auditar_contas_email

Com `DOIS_FATORES_ATIVO=True`, o código de acesso vai por e-mail — conta ativa sem e-mail fica
trancada para fora. Este comando lista:

1. contas ATIVAS sem e-mail (bloqueia ligar);
2. e-mails repetidos entre contas ativas (o "esqueci minha senha" manda link para todas);
3. contas ainda com a senha padrão da equipe, se `SENHA_PADRAO_EQUIPE` estiver no `.env`
   (não bloqueia, mas com a verificação ligada é a hora de trocar).

Só lê. Não altera nenhuma conta. Sai com código 1 se houver conta ativa sem e-mail — dá para usar
como trava num roteiro de deploy.
"""
import os
from collections import Counter

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from ati_camf.models import usuario_instituicao


class Command(BaseCommand):
    help = 'Lista contas ativas sem e-mail (pré-requisito para ligar DOIS_FATORES_ATIVO).'

    def handle(self, *args, **opts):
        User = get_user_model()
        ativos = list(User.objects.filter(is_active=True).order_by('username'))
        atis = {}
        for v in usuario_instituicao.objects.select_related('instituicao'):
            atis.setdefault(v.usuario_id, []).append(v.instituicao.nome)

        def quem(u):
            onde = ', '.join(atis.get(u.pk, [])) or ('CAMF' if u.is_staff else 'sem vínculo')
            return f'  {u.username:<28} {onde}'

        sem_email = [u for u in ativos if not (u.email or '').strip()]
        self.stdout.write(f'{len(ativos)} conta(s) ativa(s).\n')
        if sem_email:
            self.stdout.write(self.style.ERROR(f'{len(sem_email)} conta(s) ativa(s) SEM e-mail — '
                                               'não podem receber o código:'))
            for u in sem_email:
                self.stdout.write(quem(u))
        else:
            self.stdout.write(self.style.SUCCESS('Toda conta ativa tem e-mail.'))

        repetidos = [e for e, n in Counter((u.email or '').strip().lower() for u in ativos).items() if e and n > 1]
        if repetidos:
            self.stdout.write(self.style.WARNING('\nE-mail usado por mais de uma conta ativa:'))
            for e in repetidos:
                self.stdout.write(f'  {e}: ' + ', '.join(u.username for u in ativos
                                                       if (u.email or '').strip().lower() == e))

        padrao = os.environ.get('SENHA_PADRAO_EQUIPE')
        if padrao:
            com_padrao = [u for u in ativos if u.check_password(padrao)]
            if com_padrao:
                self.stdout.write(self.style.WARNING(f'\n{len(com_padrao)} conta(s) ainda com a senha padrão:'))
                for u in com_padrao:
                    self.stdout.write(quem(u))
        else:
            self.stdout.write('\n(SENHA_PADRAO_EQUIPE não está no .env — checagem de senha padrão pulada.)')

        if sem_email:
            raise SystemExit(1)
