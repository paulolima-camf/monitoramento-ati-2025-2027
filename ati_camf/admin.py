from django.contrib import admin
from django.db import models
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.debug import sensitive_post_parameters
from django_admin_listfilter_dropdown.filters import DropdownFilter, ChoiceDropdownFilter, RelatedDropdownFilter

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

# Identidade visual do admin — nome da CAMF aparece no topo de toda página.
admin.site.site_header = 'CAMF — Monitoramento das ATIs'
admin.site.site_title = 'CAMF Monitoramento'
admin.site.index_title = 'Painel administrativo — ciclo 2025-2027'


class BaseAdmin(ExportActionMixin, admin.ModelAdmin):
    """Base comum a todas as telas do admin.

    `ExportActionMixin` (django-import-export) acrescenta a ação **"Exportar"** na listagem: a
    pessoa filtra, marca as linhas e baixa em CSV, XLSX ou JSON. Vale para TODA tela que herda
    daqui, que são todas as nossas.

    O import já existia desde o começo do projeto e nunca tinha sido usado — a biblioteca estava
    instalada, indo para produção, sem entregar nada. Ligada em 03/09/2026, junto com a busca em
    `objetivo_camf_relatorio`: são os dois lados da mesma necessidade da equipe financeira, que
    hoje acha o dado no admin e recopia à mão para o Excel.

    A exportação respeita o queryset da tela, então o escopo por instituição
    (`InstituicaoScopedAdminMixin`) continua valendo — ninguém exporta o que não enxerga.
    """
    list_per_page = 40


class InstituicaoScopedAdminMixin:
    """Controle de acesso por ATI (Fase 2/3) — preparado em 2026-08-07, ver system_design.md.
    Ainda **não aplicado** a nenhum ModelAdmin (as telas de Fase 2 não existem ainda) — fica
    pronto pra quando fizermos as telas. Superusuário e membros do grupo "CAMF" continuam vendo
    tudo; qualquer outro usuário só vê registros das instituições vinculadas a ele em
    `usuario_instituicao`.

    Uso: herdar essa mixin ANTES de `BaseAdmin` na classe do ModelAdmin e definir
    `instituicao_lookup` com o caminho ORM até `instituicao` a partir do model registrado — ex.:
    `instituicao_lookup = 'instituicao'` (FK direta) ou `instituicao_lookup = 'plano__instituicao'`
    (quando o model só chega em `instituicao` through `plano`, caso mais comum neste projeto)."""
    instituicao_lookup = None

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        if self.instituicao_lookup is None:
            return queryset
        if request.user.is_superuser or request.user.groups.filter(name='CAMF').exists():
            return queryset
        instituicoes = usuario_instituicao.objects.filter(usuario=request.user).values_list('instituicao_id', flat=True)
        return queryset.filter(**{f'{self.instituicao_lookup}__in': instituicoes})


from django.contrib.admin.models import LogEntry

class LogEntryAdmin(BaseAdmin):
    search_fields = ('object_repr',)
    list_filter = ('action_time', 'content_type', 'user')
    list_display = ('action_time', 'user', 'content_type', 'tipo', 'object_repr')
    fields = ('action_time', 'user', 'content_type', 'object_id', 'object_repr', 'action_flag', 'change_message', )
    readonly_fields = ('action_time', 'user', 'content_type', 'object_id', 'object_repr', 'action_flag', 'tipo', 'change_message', )
    date_hierarchy = 'action_time'
    def tipo(self, obj):
        if obj.is_addition():
            return u"Adicionado"
        elif obj.is_change():
            return u"Modificado"
        elif obj.is_deletion():
            return u"Deletado"
    tipo.short_description = 'Ação'
    def has_add_permission(self, request):
        return False
admin.site.register(LogEntry, LogEntryAdmin)

######################################
# Instituições e regiões

class InstituicaoRegiaoInline(admin.TabularInline):
    model = instituicao_regiao
    extra = 0
    autocomplete_fields = ['regiao']

class PlanoInline(admin.TabularInline):
    model = plano
    extra = 0
    fields = ['nome', 'tipo_plano', 'valor_contratado']
    show_change_link = True

class UsuarioInstituicaoInline(admin.TabularInline):
    model = usuario_instituicao
    extra = 0
    autocomplete_fields = ['usuario']

class InstituicaoAdmin(BaseAdmin):
    list_display = ('nome', 'tipo', 'perc_inss_terceiros')
    list_filter = [('tipo', DropdownFilter)]
    search_fields = ['nome']
    inlines = [InstituicaoRegiaoInline, PlanoInline, UsuarioInstituicaoInline]
admin.site.register(instituicao, InstituicaoAdmin)

class UsuarioInstituicaoAdmin(BaseAdmin):
    list_display = ('usuario', 'instituicao')
    list_filter = [('instituicao', RelatedDropdownFilter)]
    search_fields = ['usuario__username', 'usuario__first_name', 'usuario__last_name']
    autocomplete_fields = ['usuario', 'instituicao']
admin.site.register(usuario_instituicao, UsuarioInstituicaoAdmin)

class RegiaoAdmin(BaseAdmin):
    list_display = ('codigo', 'nome')
    search_fields = ['codigo', 'nome']
admin.site.register(regiao, RegiaoAdmin)

class InstituicaoRegiaoAdmin(BaseAdmin):
    list_display = ('instituicao', 'regiao', 'dt_inicio', 'dt_fim')
    list_filter = [('instituicao', RelatedDropdownFilter), ('regiao', RelatedDropdownFilter)]
    date_hierarchy = 'dt_inicio'
    autocomplete_fields = ['instituicao', 'regiao']
admin.site.register(instituicao_regiao, InstituicaoRegiaoAdmin)

######################################
# Planos

class PlanoParcelaInline(admin.TabularInline):
    model = plano_parcela
    extra = 0
    fields = ['nome', 'ano', 'mes', 'valor_parcela', 'valor_excedente', 'valor_reserva', 'outro_valor']

class PlanoAdmin(BaseAdmin):
    # `regiao` aparece na lista e no filtro desde 15/09/2026: com o Guaicuy em 4 planos, o tipo de
    # plano deixou de identificar a linha sozinho — há dois "Anexo I.1 - Guaicuy", um por região.
    list_display = ('instituicao', 'nome', 'tipo_plano', 'regiao', 'valor_contratado')
    list_filter = [('instituicao', RelatedDropdownFilter), ('tipo_plano', DropdownFilter),
                   ('regiao', RelatedDropdownFilter)]
    search_fields = ['nome', 'instituicao__nome']
    autocomplete_fields = ['instituicao', 'regiao']
    inlines = [PlanoParcelaInline]
admin.site.register(plano, PlanoAdmin)

class PlanoParcelaAdmin(BaseAdmin):
    list_display = ('plano', 'nome', 'ano', 'mes', 'valor_parcela', 'valor_excedente', 'valor_reserva')
    list_filter = [('plano', RelatedDropdownFilter), ('ano', DropdownFilter), ('mes', DropdownFilter)]
    autocomplete_fields = ['plano']
    ordering = ['plano', 'ano', 'mes']
admin.site.register(plano_parcela, PlanoParcelaAdmin)

######################################
# Catálogo — rubricas, atividades padrão, RH

class RubricaPadraoAdmin(BaseAdmin):
    list_display = ('nome', 'tipo')
    list_filter = [('tipo', DropdownFilter)]
    search_fields = ['nome']
admin.site.register(rubrica_padrao, RubricaPadraoAdmin)

class CargoPadraoAdmin(BaseAdmin):
    list_display = ('nome',)
    search_fields = ['nome']
admin.site.register(cargo_padrao, CargoPadraoAdmin)

class CboAdmin(BaseAdmin):
    list_display = ('cbo', 'nome')
    search_fields = ['cbo', 'nome']
    ordering = ['cbo']
admin.site.register(cbo, CboAdmin)

class ClassificacaoRhAdmin(BaseAdmin):
    list_display = ('nome',)
    search_fields = ['nome']
admin.site.register(classificacao_rh, ClassificacaoRhAdmin)

class ClassificacaoAtividadeAdmin(BaseAdmin):
    list_display = ('nome',)
    search_fields = ['nome']
admin.site.register(classificacao_atividade, ClassificacaoAtividadeAdmin)

class SituacaoAtividadeAdmin(BaseAdmin):
    list_display = ('nome',)
    search_fields = ['nome']
admin.site.register(situacao_atividade, SituacaoAtividadeAdmin)

class CategoriaInstituicaoInline(admin.TabularInline):
    """De quais ATIs é a categoria (24/11/2026). O envio de espaço só aceita categoria ligada à ATI."""
    model = categoria_espaco_participativo_instituicao
    extra = 0
    verbose_name, verbose_name_plural = 'ATI', 'ATIs que usam esta categoria'

class CategoriaEspacoParticipativoAdmin(BaseAdmin):
    list_display = ('nome', 'atis')
    search_fields = ['nome']
    list_filter = [('categoria_espaco_participativo_instituicao__instituicao', RelatedDropdownFilter)]
    inlines = [CategoriaInstituicaoInline]
    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related('categoria_espaco_participativo_instituicao_set__instituicao')
    @admin.display(description='ATIs')
    def atis(self, obj):
        return ', '.join(sorted(v.instituicao.nome for v in obj.categoria_espaco_participativo_instituicao_set.all())) or '— (nenhuma)'
admin.site.register(categoria_espaco_participativo, CategoriaEspacoParticipativoAdmin)

class CategoriaInstituicaoAdmin(BaseAdmin):
    list_display = ('categoria_espaco_participativo', 'instituicao', 'dt_criacao')
    list_filter = [('instituicao', RelatedDropdownFilter)]
    search_fields = ['categoria_espaco_participativo__nome']
admin.site.register(categoria_espaco_participativo_instituicao, CategoriaInstituicaoAdmin)

class ProdutoPadraoAdmin(BaseAdmin):
    list_display = ('nome', 'indica_organizacao_social', 'indica_reconhecimento')
    list_filter = [('indica_organizacao_social', BooleanFieldListFilter), ('indica_reconhecimento', BooleanFieldListFilter)]
    search_fields = ['nome', 'descricao']
admin.site.register(produto_padrao, ProdutoPadraoAdmin)

class IndicadorPadraoAdmin(BaseAdmin):
    list_display = ('nome', 'classificacao_indicador')
    list_filter = [('classificacao_indicador', RelatedDropdownFilter)]
    search_fields = ['nome', 'descricao']
admin.site.register(indicador_padrao, IndicadorPadraoAdmin)

class TipoDemissaoAdmin(BaseAdmin):
    list_display = ('nome',)
    search_fields = ['nome']
admin.site.register(tipo_demissao, TipoDemissaoAdmin)


######################################
# Catálogo — eventos

class TipoEventoAdmin(BaseAdmin):
    list_display = ('nome',)
    search_fields = ['nome']
admin.site.register(tipo_evento, TipoEventoAdmin)

class ClassificacaoEventoAdmin(BaseAdmin):
    list_display = ('nome',)
    search_fields = ['nome']
admin.site.register(classificacao_evento, ClassificacaoEventoAdmin)

class TipoOcorrenciaEventoAdmin(BaseAdmin):
    list_display = ('nome',)
    search_fields = ['nome']
admin.site.register(tipo_ocorrencia_evento, TipoOcorrenciaEventoAdmin)

class InstituicaoEventoAdmin(BaseAdmin):
    list_display = ('nome',)
    search_fields = ['nome']
admin.site.register(instituicao_evento, InstituicaoEventoAdmin)

class TipoDocumentoEventoAdmin(BaseAdmin):
    list_display = ('nome', 'nome_diretorio')
    search_fields = ['nome']
admin.site.register(tipo_documento_evento, TipoDocumentoEventoAdmin)

class ClassificacaoGrupoSocialAdmin(BaseAdmin):
    list_display = ('nome',)
    search_fields = ['nome']
admin.site.register(classificacao_grupo_social, ClassificacaoGrupoSocialAdmin)

class FuncionarioCamfAdmin(BaseAdmin):
    list_display = ('nome', 'usuario')
    search_fields = ['nome']
    autocomplete_fields = ['usuario']
admin.site.register(funcionario_camf, FuncionarioCamfAdmin)
