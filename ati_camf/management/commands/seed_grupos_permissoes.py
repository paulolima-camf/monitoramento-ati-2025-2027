"""
Prepara os grupos de permissão do controle de acesso por ATI (Fase 2/3) — ver system_design.md.
Ainda não há tela que dependa disso (Fase 2 não começou), mas os grupos ficam prontos:

- "CAMF": acesso completo (add/change/view/delete) em **todos** os models. É o mais perto que um
  grupo chega do que um superusuário tem.

  ⚠️ DUAS COISAS QUE VALE SABER SOBRE ESSE "TODOS":

  1. **O grupo envelhece.** Ele recebe as permissões que existem NO MOMENTO em que este comando
     roda. Modelo novo depois disso não entra sozinho — diferente de superusuário, que tem tudo por
     definição, inclusive do que ainda não existe. Em 17/09/2026 o grupo estava com 312 de 332
     justamente por isso: os `espaco_participativo_*` e o `classificacao_indicador` entraram em
     agosto e ninguém rodou o comando de novo. **Rode este comando depois de toda migration que
     crie modelo**, e use `--check` no checklist de deploy.

  2. **"Todas" inclui as do app `auth`**, isto é, criar e editar usuário e grupo. Quem está neste
     grupo pode, portanto, se tornar superusuário. Na prática o grupo equivale a superusuário —
     decisão do Paulo em 17/09: "as pessoas da CAMF têm que ter todas as permissões que eu tenho".
- "ATI": add/change/view (sem delete) só nos models que uma ATI eventualmente vai preencher
  diretamente — orçamento, atividade, RH, financeiro, espaço participativo. Catálogos, avaliação
  de desempenho e monitoramento de metas continuam exclusivos da CAMF.
- "Gestor ATI" (02/11/2026): SEM permissão nenhuma do Django. O gestor fica em "ATI" + "Gestor ATI";
  o que o grupo dá a mais (ver a Conferência e enviar o relatório mensal) é decidido no código do
  portal, por `portal.views.e_gestor`. Este comando só garante que o grupo exista, para ele
  aparecer no /admin/ na hora de marcar a conta.

Uso:
    python manage.py seed_grupos_permissoes           # aplica, e relata o que mudou
    python manage.py seed_grupos_permissoes --check   # só confere, não grava (sai 1 se divergir)

Idempotente.
"""

from django.apps import apps
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.core.management.base import BaseCommand

from portal.views import GRUPO_GESTOR_ATI

MODELS_ATI = [
    ('ati_orc', 'funcionario'), ('ati_orc', 'funcionario_custo'),
    ('ati_orc', 'planejamento_atividade'), ('ati_orc', 'atividade'), ('ati_orc', 'meta'),
    ('ati_orc', 'orcamento_atividade'), ('ati_orc', 'orcamento_rubrica'),
    ('ati_orc', 'indicador'), ('ati_orc', 'indicador_atividade'),
    ('ati_orc', 'produto'), ('ati_orc', 'produto_atividade'),
    ('ati_orc', 'detalhe_atividade'), ('ati_orc', 'detalhe_atividade_rubrica'),
    ('ati_orc', 'rateio_planejado'),
    ('ati_acomp', 'conta_bancaria'), ('ati_acomp', 'fornecedor'),
    ('ati_acomp', 'funcionario_cargo'), ('ati_acomp', 'funcionario_pagamento'),
    ('ati_acomp', 'funcionario_pagamento_detalhe'), ('ati_acomp', 'lancamento'),
    ('ati_acomp', 'timesheet'), ('ati_acomp', 'detalhe_atividade_comunidade'),
    ('ati_acomp', 'detalhe_atividade_grupo_social'), ('ati_acomp', 'espaco_participativo'),
    ('ati_acomp', 'participante'),
]


class Command(BaseCommand):
    help = 'Cria os grupos "CAMF", "ATI" e "Gestor ATI" com as permissões base do controle de acesso por instituição.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--check', action='store_true',
            help='Só confere se os grupos estão completos, sem gravar. Sai com 1 se divergir — '
                 'serve para o checklist de deploy.')

    def handle(self, *args, **options):
        checar = options['check']
        divergiu = False

        grupo_camf, _ = Group.objects.get_or_create(name='CAMF')
        todas_permissoes = Permission.objects.all()

        # O relatório do que MUDA existe porque a falta é silenciosa: o grupo continua
        # funcionando, só vai ficando incompleto a cada modelo novo. Sem dizer "faltavam 20",
        # rodar o comando parece não ter feito nada.
        antes = set(grupo_camf.permissions.values_list('id', flat=True))
        agora = set(todas_permissoes.values_list('id', flat=True))
        entrando = [p for p in todas_permissoes if p.id not in antes]
        saindo = grupo_camf.permissions.exclude(id__in=agora)

        if entrando or saindo.exists():
            divergiu = True
            self.stdout.write(self.style.WARNING(
                f'Grupo "CAMF" estava com {len(antes)} de {len(agora)} permissões.'))
            for p in entrando[:40]:
                self.stdout.write(f'    + {p.content_type.app_label}.{p.codename}')
            if len(entrando) > 40:
                self.stdout.write(f'    + ... e mais {len(entrando) - 40}')
            for p in saindo:
                self.stdout.write(f'    - {p.content_type.app_label}.{p.codename}  (não existe mais)')

        if not checar:
            grupo_camf.permissions.set(todas_permissoes)
        self.stdout.write(self.style.SUCCESS(
            f'Grupo "CAMF": {todas_permissoes.count()} permissões (acesso completo)'
            f'{" — CONFERÊNCIA, nada gravado" if checar else ""}.'))

        grupo_ati, _ = Group.objects.get_or_create(name='ATI')
        permissoes_ati = []
        faltando = []
        for app_label, model_name in MODELS_ATI:
            try:
                model = apps.get_model(app_label, model_name)
            except LookupError:
                faltando.append(f'{app_label}.{model_name}')
                continue
            content_type = ContentType.objects.get_for_model(model)
            permissoes_ati += list(Permission.objects.filter(content_type=content_type, codename__in=[
                f'add_{model_name}', f'change_{model_name}', f'view_{model_name}',
            ]))
        atual_ati = set(grupo_ati.permissions.values_list('id', flat=True))
        if atual_ati != {p.id for p in permissoes_ati}:
            divergiu = True
            self.stdout.write(self.style.WARNING(
                f'Grupo "ATI" estava com {len(atual_ati)} permissões, esperado '
                f'{len(permissoes_ati)}.'))
        if not checar:
            grupo_ati.permissions.set(permissoes_ati)
        self.stdout.write(self.style.SUCCESS(f'Grupo "ATI": {len(permissoes_ati)} permissões (add/change/view em {len(MODELS_ATI)} models, sem delete).'))
        if faltando:
            self.stdout.write(self.style.WARNING(f'Models não encontrados (conferir MODELS_ATI): {faltando}'))

        grupo_gestor = Group.objects.filter(name=GRUPO_GESTOR_ATI).first()
        if grupo_gestor is None:
            divergiu = True
            self.stdout.write(self.style.WARNING(f'Grupo "{GRUPO_GESTOR_ATI}" não existia.'))
            if not checar:
                grupo_gestor = Group.objects.create(name=GRUPO_GESTOR_ATI)
        elif grupo_gestor.permissions.exists():
            divergiu = True
            self.stdout.write(self.style.WARNING(
                f'Grupo "{GRUPO_GESTOR_ATI}" tinha permissões, e deve ficar sem nenhuma.'))
            if not checar:
                grupo_gestor.permissions.clear()
        if grupo_gestor is not None:
            self.stdout.write(self.style.SUCCESS(
                f'Grupo "{GRUPO_GESTOR_ATI}": sem permissões do Django (o que ele libera está no portal).'))

        # Quem está em cada grupo — é a pergunta que vem em seguida, e evita uma consulta à mão.
        self.stdout.write('')
        for g in (g for g in (grupo_camf, grupo_ati, grupo_gestor) if g is not None):
            nomes = list(g.user_set.values_list('username', flat=True))
            self.stdout.write(f'  no grupo "{g.name}": {len(nomes)} usuário(s)'
                              + (f' — {", ".join(sorted(nomes))}' if nomes else ''))

        if checar and divergiu:
            self.stderr.write('')
            self.stderr.write('Os grupos estão DESATUALIZADOS. Rode sem --check para corrigir.')
            raise SystemExit(1)
