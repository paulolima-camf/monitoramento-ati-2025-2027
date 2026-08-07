from django.contrib import admin
from django.db import models
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.debug import sensitive_post_parameters
from django_admin_listfilter_dropdown.filters import DropdownFilter, ChoiceDropdownFilter, RelatedDropdownFilter
from django_admin_inline_paginator.admin import TabularInlinePaginated

from django.db.models import Sum, Count
from .models import *
from import_export.admin import ExportActionMixin
from django.urls import reverse
from django.utils.html import format_html

csrf_protect_m = method_decorator(csrf_protect)
sensitive_post_parameters_m = method_decorator(sensitive_post_parameters())

import datetime
from django.contrib.admin.filters import DateFieldListFilter, BooleanFieldListFilter

class ProximosDias(DateFieldListFilter):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        today = datetime.date.today()
        sete_dias = today + datetime.timedelta(days=7)
        catorze_dias = today + datetime.timedelta(days=14)
        vinte_um_dias = today + datetime.timedelta(days=21)

        self.links = list(self.links)
        self.links.insert(2, ('Próximos 7 dias', {
            self.lookup_kwarg_since: str(today),
            self.lookup_kwarg_until: str(sete_dias),
        }))
        self.links.insert(3, ('Próximos 14 dias', {
            self.lookup_kwarg_since: str(today),
            self.lookup_kwarg_until: str(catorze_dias),
        }))
        self.links.insert(4, ('Próximos 21 dias', {
            self.lookup_kwarg_since: str(today),
            self.lookup_kwarg_until: str(vinte_um_dias),
        }))

admin.site.site_header = 'Monitoramento de ATIs'

from django.contrib.admin.models import LogEntry

class LogEntryAdmin(admin.ModelAdmin):
    search_fields = ('object_repr',)
    list_filter = ('action_time', 'content_type', 'user')
    list_display = ('action_time', 'user', 'content_type', 'tipo', 'object_repr')
    fields = ('action_time', 'user', 'content_type', 'object_id', 'object_repr', 'action_flag', 'change_message', )
    readonly_fields = ('action_time', 'user', 'content_type', 'object_id', 'object_repr', 'action_flag', 'tipo', 'change_message', )
    def tipo(self, obj):
        if obj.is_addition():
            return u"Adicionado"
        elif obj.is_change():
            return u"Modificado"
        elif obj.is_deletion():
            return u"Deletado"
admin.site.register(LogEntry, LogEntryAdmin)

admin.site.register(atividade_padrao)
admin.site.register(cargo_padrao)
admin.site.register(categoria_atividade)
admin.site.register(cbo)
admin.site.register(classificacao_atividade)
admin.site.register(classificacao_evento)
admin.site.register(classificacao_rh)
admin.site.register(tipo_ocorrencia_evento)
admin.site.register(funcionario_camf)
admin.site.register(indicador_padrao)
admin.site.register(instituicao)
admin.site.register(instituicao_evento)
admin.site.register(regiao)
admin.site.register(instituicao_regiao)
admin.site.register(plano)
admin.site.register(plano_parcela)
admin.site.register(produto_padrao)
admin.site.register(rubrica_padrao)
admin.site.register(situacao_atividade)
admin.site.register(tipo_demissao)
admin.site.register(tipo_documento_conta_bancaria)
admin.site.register(tipo_documento_evento)
admin.site.register(tipo_evento)

