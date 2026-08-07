"""
Prepara os grupos de permissão do controle de acesso por ATI (Fase 2/3) — ver system_design.md.
Ainda não há tela que dependa disso (Fase 2 não começou), mas os grupos ficam prontos:

- "CAMF": acesso completo (add/change/view/delete) em todos os models — equivalente ao que o
  usuário `Camf` (superusuário) já tem hoje, mas pra quando existirem outras contas CAMF que não
  devem ser superusuário.
- "ATI": add/change/view (sem delete) só nos models que uma ATI eventualmente vai preencher
  diretamente — orçamento, atividade, RH, financeiro, espaço participativo. Catálogos, avaliação
  de desempenho e monitoramento de metas continuam exclusivos da CAMF.

Uso: python manage.py seed_grupos_permissoes — idempotente.
"""

from django.apps import apps
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.core.management.base import BaseCommand

MODELS_ATI = [
    ('ati_orc', 'funcionario'), ('ati_orc', 'funcionario_custo'),
    ('ati_orc', 'planejamento_atividade'), ('ati_orc', 'atividade'), ('ati_orc', 'meta'),
    ('ati_orc', 'orcamento_atividade'), ('ati_orc', 'orcamento_rubrica'),
    ('ati_orc', 'indicador'), ('ati_orc', 'indicador_atividade'),
    ('ati_orc', 'produto'), ('ati_orc', 'produto_atividade'),
    ('ati_orc', 'detalhe_atividade'), ('ati_orc', 'detalhe_atividade_rubrica'),
    ('ati_orc', 'rateio_planejado'),
    ('ati_acomp', 'conta_bancaria'), ('ati_acomp', 'conta_bancaria_documento'),
    ('ati_acomp', 'conta_bancaria_extrato'), ('ati_acomp', 'fornecedor'),
    ('ati_acomp', 'funcionario_cargo'), ('ati_acomp', 'funcionario_pagamento'),
    ('ati_acomp', 'funcionario_pagamento_detalhe'), ('ati_acomp', 'lancamento'),
    ('ati_acomp', 'timesheet'), ('ati_acomp', 'detalhe_atividade_comunidade'),
    ('ati_acomp', 'detalhe_atividade_grupo_social'), ('ati_acomp', 'espaco_participativo'),
    ('ati_acomp', 'participante'),
]


class Command(BaseCommand):
    help = 'Cria os grupos "CAMF" e "ATI" com as permissões base do controle de acesso por instituição.'

    def handle(self, *args, **options):
        grupo_camf, _ = Group.objects.get_or_create(name='CAMF')
        todas_permissoes = Permission.objects.all()
        grupo_camf.permissions.set(todas_permissoes)
        self.stdout.write(self.style.SUCCESS(f'Grupo "CAMF": {todas_permissoes.count()} permissões (acesso completo).'))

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
        grupo_ati.permissions.set(permissoes_ati)
        self.stdout.write(self.style.SUCCESS(f'Grupo "ATI": {len(permissoes_ati)} permissões (add/change/view em {len(MODELS_ATI)} models, sem delete).'))
        if faltando:
            self.stdout.write(self.style.WARNING(f'Models não encontrados (conferir MODELS_ATI): {faltando}'))
