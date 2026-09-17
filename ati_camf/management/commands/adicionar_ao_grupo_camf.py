# -*- coding: utf-8 -*-
"""Põe a equipe da CAMF no grupo "CAMF".

POR QUE UM COMANDO, E NÃO NOVE CLIQUES NO ADMIN
-----------------------------------------------
São nove pessoas × cinco campos na tela de usuário do Django. É onde se erra — e o erro caro aqui
não é esquecer alguém (isso se vê), é **pôr no grupo quem não devia**: quem entra no grupo CAMF
passa a ver o dado das quatro ATIs, e ganha permissão de criar e editar usuário.

Por isso a lista é explícita no código, revisável no diff, e o comando **recusa** quem não é da
equipe da CAMF.

AS DUAS GUARDAS, e o que cada uma evita
---------------------------------------
1. **Só `is_staff`.** É o divisor medido nas 30 contas em 15/09: os 4 superusuários e as 9 pessoas
   da equipe CAMF têm; os 4 usuários de ATI não têm. Zero exceção. Um usuário de ATI no grupo CAMF
   veria o dado das outras assessorias — é a falha que a estrutura toda existe para impedir.
2. **Ninguém que esteja no grupo "ATI".** Os dois grupos são excludentes por natureza: um restringe
   à própria instituição, o outro dá todas. Estar nos dois é contradição, e o Django resolveria a
   favor do mais permissivo, em silêncio.

⚠️ O QUE ENTRAR NO GRUPO SIGNIFICA
   O grupo CAMF tem TODAS as permissões, inclusive as do app `auth` — criar e editar usuário e
   grupo. Quem está nele pode, portanto, se tornar superusuário. Na prática equivale a
   superusuário. Foi decisão do Paulo em 17/09/2026: "as pessoas da CAMF têm que ter todas as
   permissões que eu tenho".

Uso:
    manage.py adicionar_ao_grupo_camf --dry-run   # mostra o que faria, sem gravar
    manage.py adicionar_ao_grupo_camf
    manage.py adicionar_ao_grupo_camf --usuario fulano.tal   # um específico, fora da lista
"""
from django.contrib.auth.models import Group, User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

# A equipe da CAMF, em 17/09/2026. Lista EXPLÍCITA de propósito: quem entra no grupo ganha acesso
# ao dado das quatro ATIs, e isso tem de ser revisável no diff, não deduzido por consulta.
EQUIPE_CAMF = [
    'amanda.carolino',
    'barbara.cunha',
    'caroline.mendonca',
    'cassia.ferreira',
    'heloisa.gomes',
    'joaopedro.real',
    'jordania.torquette',
    'josimara.magalhaes',
    'richard.almeida',
]


class Command(BaseCommand):
    help = 'Põe a equipe da CAMF no grupo "CAMF", com as guardas de segurança.'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true',
                            help='Mostra o que faria, sem gravar nada.')
        parser.add_argument('--usuario', action='append', default=None,
                            help='Usuário específico, em vez da lista da equipe. Pode repetir.')

    def handle(self, *args, **opts):
        seco = opts['dry_run']
        alvos = opts['usuario'] or EQUIPE_CAMF

        try:
            grupo = Group.objects.get(name='CAMF')
        except Group.DoesNotExist:
            raise CommandError(
                'O grupo "CAMF" não existe. Rode `manage.py seed_grupos_permissoes` primeiro.')

        total = grupo.permissions.count()
        self.stdout.write(f'Grupo "CAMF": {total} permissões · {grupo.user_set.count()} usuário(s)')
        if seco:
            self.stdout.write(self.style.WARNING('--dry-run: nada será gravado'))
        self.stdout.write('')

        entraram, ja_estavam, recusados, inexistentes = [], [], [], []

        with transaction.atomic():
            for username in alvos:
                u = User.objects.filter(username=username).first()
                if u is None:
                    inexistentes.append(username)
                    self.stdout.write(f'  [nao existe] {username}')
                    continue

                if not u.is_staff:
                    recusados.append((username, 'não é is_staff'))
                    self.stdout.write(self.style.ERROR(
                        f'  [RECUSADO  ] {username} — não é `is_staff`. Quem entra neste grupo vê '
                        f'o dado das quatro ATIs; se esta pessoa é de uma ATI, o vínculo certo é '
                        f'`usuario_instituicao`, que RESTRINGE à instituição dela.'))
                    continue

                if u.groups.filter(name='ATI').exists():
                    recusados.append((username, 'está no grupo ATI'))
                    self.stdout.write(self.style.ERROR(
                        f'  [RECUSADO  ] {username} — está no grupo "ATI". Os dois grupos são '
                        f'excludentes: um restringe à própria instituição, o outro dá todas. '
                        f'Tire do "ATI" primeiro, se a mudança é intencional.'))
                    continue

                if u.groups.filter(name='CAMF').exists():
                    ja_estavam.append(username)
                    self.stdout.write(f'  [ja estava ] {username}')
                    continue

                if not seco:
                    u.groups.add(grupo)
                entraram.append(username)
                self.stdout.write(self.style.SUCCESS(f'  [ENTROU    ] {username}'))

            if seco:
                transaction.set_rollback(True)

        self.stdout.write('')
        self.stdout.write(f'  entraram      {len(entraram)}')
        self.stdout.write(f'  já estavam    {len(ja_estavam)}')
        self.stdout.write(f'  recusados     {len(recusados)}')
        self.stdout.write(f'  não existem   {len(inexistentes)}')

        # O retrato final é o que interessa: quem está no grupo agora.
        grupo.refresh_from_db()
        nomes = sorted(grupo.user_set.values_list('username', flat=True))
        self.stdout.write('')
        self.stdout.write(f'=== no grupo "CAMF" agora: {len(nomes)}')
        for n in nomes:
            self.stdout.write(f'   {n}')

        if recusados or inexistentes:
            self.stderr.write('')
            for username, motivo in recusados:
                self.stderr.write(f'  recusado: {username} ({motivo})')
            for username in inexistentes:
                self.stderr.write(f'  não existe: {username} — confira a grafia do usuário')
            raise SystemExit(1)
