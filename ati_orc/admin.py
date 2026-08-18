from ati_camf.admin import *
from ati_orc.models import *

######################################
# Metas e atividades

class AtividadeInline(admin.TabularInline):
    model = atividade
    extra = 0
    fields = ['descricao', 'dt_inicio', 'dt_fim', 'situacao_atividade']
    show_change_link = True
    autocomplete_fields = ['situacao_atividade', 'classificacao_atividade']

class MetaAdmin(InstituicaoScopedAdminMixin, BaseAdmin):
    instituicao_lookup = 'plano__instituicao'
    list_display = ('plano', 'codigo_local', 'descricao')
    list_filter = [('plano', RelatedDropdownFilter)]
    search_fields = ['codigo_local', 'descricao', 'plano__nome']
    autocomplete_fields = ['plano']
    inlines = [AtividadeInline]
admin.site.register(meta, MetaAdmin)

class IndicadorAtividadeInline(admin.TabularInline):
    model = indicador_atividade
    extra = 0
    autocomplete_fields = ['indicador']

class ProdutoAtividadeInline(admin.TabularInline):
    model = produto_atividade
    extra = 0
    autocomplete_fields = ['produto']

class OrcamentoAtividadeInline(admin.TabularInline):
    model = orcamento_atividade
    extra = 0
    fields = ['ano', 'mes', 'rubrica_padrao', 'valor']
    autocomplete_fields = ['rubrica_padrao']

class AtividadeAdmin(InstituicaoScopedAdminMixin, BaseAdmin):
    instituicao_lookup = 'plano__instituicao'
    list_display = ('plano', 'descricao', 'meta', 'regiao', 'dt_inicio', 'dt_fim', 'situacao_atividade')
    list_filter = [
        ('plano', RelatedDropdownFilter), ('meta', RelatedDropdownFilter),
        ('regiao', RelatedDropdownFilter),
        ('situacao_atividade', RelatedDropdownFilter),
        ('classificacao_atividade', RelatedDropdownFilter), ('indica_gestao', BooleanFieldListFilter),
    ]
    search_fields = ['descricao', 'codigo', 'meta__descricao']
    date_hierarchy = 'dt_inicio'
    autocomplete_fields = ['plano', 'meta', 'regiao', 'situacao_atividade', 'classificacao_atividade']
    inlines = [IndicadorAtividadeInline, ProdutoAtividadeInline, OrcamentoAtividadeInline]
admin.site.register(atividade, AtividadeAdmin)

class DetalheAtividadeRubricaInline(admin.TabularInline):
    model = detalhe_atividade_rubrica
    extra = 0
    autocomplete_fields = ['rubrica_padrao']

class DetalheAtividadeAdmin(InstituicaoScopedAdminMixin, BaseAdmin):
    instituicao_lookup = 'atividade__plano__instituicao'
    list_display = ('atividade', 'nome', 'dt_inicio', 'dt_fim', 'publico_alvo', 'num_pessoas_presencial', 'num_pessoas_virtual')
    list_filter = [('atividade__plano', RelatedDropdownFilter), ('atividade', RelatedDropdownFilter)]
    search_fields = ['nome', 'publico_alvo', 'atividade__descricao']
    date_hierarchy = 'dt_inicio'
    autocomplete_fields = ['atividade']
    inlines = [DetalheAtividadeRubricaInline]
admin.site.register(detalhe_atividade, DetalheAtividadeAdmin)

class DetalheAtividadeRubricaAdmin(InstituicaoScopedAdminMixin, BaseAdmin):
    instituicao_lookup = 'detalhe_atividade__atividade__plano__instituicao'
    list_display = ('detalhe_atividade', 'rubrica_padrao', 'valor')
    list_filter = [('rubrica_padrao', RelatedDropdownFilter)]
    autocomplete_fields = ['detalhe_atividade', 'rubrica_padrao']
admin.site.register(detalhe_atividade_rubrica, DetalheAtividadeRubricaAdmin)

######################################
# Funcionários e RH

class RateioPlanejadoInline(admin.TabularInline):
    model = rateio_planejado
    extra = 0
    autocomplete_fields = ['plano']

class FuncionarioCustoInline(admin.TabularInline):
    model = funcionario_custo
    extra = 0
    fields = ['ano', 'mes', 'cargo', 'cargo_padrao', 'salario_base_bruto', 'total_proventos_bruto']
    autocomplete_fields = ['cargo_padrao', 'cbo', 'classificacao_rh']
    show_change_link = True

class FuncionarioAdmin(InstituicaoScopedAdminMixin, BaseAdmin):
    instituicao_lookup = 'instituicao'
    list_display = ('identificador', 'instituicao', 'dt_contratacao', 'dt_demissao')
    list_filter = [('instituicao', RelatedDropdownFilter), ('tipo_demissao', RelatedDropdownFilter)]
    search_fields = ['identificador']
    date_hierarchy = 'dt_contratacao'
    autocomplete_fields = ['instituicao', 'tipo_demissao']
    inlines = [RateioPlanejadoInline, FuncionarioCustoInline]
admin.site.register(funcionario, FuncionarioAdmin)

class FuncionarioCustoAdmin(InstituicaoScopedAdminMixin, BaseAdmin):
    instituicao_lookup = 'funcionario__instituicao'
    list_display = ('funcionario', 'ano', 'mes', 'cargo', 'cargo_padrao', 'classificacao_rh', 'salario_base_bruto', 'total_proventos_bruto')
    list_filter = [
        ('ano', DropdownFilter), ('mes', DropdownFilter), ('cargo_padrao', RelatedDropdownFilter),
        ('classificacao_rh', RelatedDropdownFilter), ('indica_chefia', BooleanFieldListFilter),
    ]
    search_fields = ['funcionario__identificador', 'cargo', 'departamento', 'equipe']
    autocomplete_fields = ['funcionario', 'cargo_padrao', 'cbo', 'classificacao_rh']
    ordering = ['funcionario', '-ano', '-mes']
admin.site.register(funcionario_custo, FuncionarioCustoAdmin)

class RateioPlanejadoAdmin(InstituicaoScopedAdminMixin, BaseAdmin):
    instituicao_lookup = 'funcionario__instituicao'
    list_display = ('funcionario', 'plano', 'percentual')
    list_filter = [('plano', RelatedDropdownFilter)]
    search_fields = ['funcionario__identificador']
    autocomplete_fields = ['funcionario', 'plano']
admin.site.register(rateio_planejado, RateioPlanejadoAdmin)

class PlanejamentoAtividadeAdmin(InstituicaoScopedAdminMixin, BaseAdmin):
    instituicao_lookup = 'funcionario__instituicao'
    list_display = ('atividade', 'funcionario', 'ano', 'mes', 'carga_horaria')
    list_filter = [('atividade__plano', RelatedDropdownFilter), ('ano', DropdownFilter), ('mes', DropdownFilter)]
    search_fields = ['atividade__descricao', 'funcionario__identificador']
    autocomplete_fields = ['atividade', 'funcionario']
    ordering = ['atividade', '-ano', '-mes']
admin.site.register(planejamento_atividade, PlanejamentoAtividadeAdmin)

######################################
# Indicadores e produtos

class IndicadorAdmin(BaseAdmin):
    list_display = ('nome', 'classificacao_indicador', 'meta_valor', 'indicador_padrao')
    list_filter = [('classificacao_indicador', DropdownFilter), ('indicador_padrao', RelatedDropdownFilter)]
    search_fields = ['nome']
    autocomplete_fields = ['indicador_padrao']
admin.site.register(indicador, IndicadorAdmin)

class IndicadorAtividadeAdmin(InstituicaoScopedAdminMixin, BaseAdmin):
    instituicao_lookup = 'atividade__plano__instituicao'
    list_display = ('indicador', 'atividade')
    list_filter = [('indicador', RelatedDropdownFilter)]
    autocomplete_fields = ['indicador', 'atividade']
admin.site.register(indicador_atividade, IndicadorAtividadeAdmin)

class ProdutoAdmin(BaseAdmin):
    list_display = ('nome', 'produto_padrao')
    list_filter = [('produto_padrao', RelatedDropdownFilter)]
    search_fields = ['nome']
    autocomplete_fields = ['produto_padrao']
admin.site.register(produto, ProdutoAdmin)

class ProdutoAtividadeAdmin(InstituicaoScopedAdminMixin, BaseAdmin):
    instituicao_lookup = 'atividade__plano__instituicao'
    list_display = ('produto', 'atividade', 'valor')
    list_filter = [('produto', RelatedDropdownFilter)]
    autocomplete_fields = ['produto', 'atividade']
admin.site.register(produto_atividade, ProdutoAtividadeAdmin)

######################################
# Orçamento

class OrcamentoAtividadeAdmin(InstituicaoScopedAdminMixin, BaseAdmin):
    instituicao_lookup = 'atividade__plano__instituicao'
    list_display = ('atividade', 'rubrica_padrao', 'ano', 'mes', 'valor')
    list_filter = [
        ('atividade__plano', RelatedDropdownFilter), ('rubrica_padrao', RelatedDropdownFilter),
        ('ano', DropdownFilter), ('mes', DropdownFilter),
    ]
    search_fields = ['atividade__descricao']
    autocomplete_fields = ['atividade', 'rubrica_padrao']
    ordering = ['atividade', '-ano', '-mes']
admin.site.register(orcamento_atividade, OrcamentoAtividadeAdmin)

class OrcamentoRubricaAdmin(InstituicaoScopedAdminMixin, BaseAdmin):
    instituicao_lookup = 'plano__instituicao'
    list_display = ('plano', 'nivel_3', 'rubrica_padrao', 'ano', 'mes', 'valor', 'valor_nao_alocado_atividades')
    list_filter = [('plano', RelatedDropdownFilter), ('rubrica_padrao', RelatedDropdownFilter), ('ano', DropdownFilter), ('mes', DropdownFilter)]
    search_fields = ['nivel_1', 'nivel_2', 'nivel_3']
    autocomplete_fields = ['plano', 'rubrica_padrao']
    ordering = ['plano', '-ano', '-mes']
admin.site.register(orcamento_rubrica, OrcamentoRubricaAdmin)
