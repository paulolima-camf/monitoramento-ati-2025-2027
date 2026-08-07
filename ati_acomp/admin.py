from ati_camf.admin import *
from ati_acomp.models import *

######################################
# Contas bancárias

class ContaBancariaExtratoInline(admin.TabularInline):
    model = conta_bancaria_extrato
    extra = 0
    fields = ['dt_lancamento', 'indica_dispendio', 'documento', 'descricao', 'valor_lancamento']

class ContaBancariaAdmin(BaseAdmin):
    list_display = ('nome', 'plano', 'finalidade', 'saldo_inicial_extrato', 'dt_abertura', 'dt_encerramento')
    list_filter = [('plano', RelatedDropdownFilter), ('finalidade', DropdownFilter)]
    search_fields = ['nome', 'nome_diretorio']
    autocomplete_fields = ['plano']
    inlines = [ContaBancariaExtratoInline]
admin.site.register(conta_bancaria, ContaBancariaAdmin)

class ContaBancariaDocumentoAdmin(BaseAdmin):
    list_filter = [('conta_bancaria', RelatedDropdownFilter), ('competencia', DropdownFilter), ('tipo_documento_conta_bancaria', RelatedDropdownFilter)]
    list_display = ('competencia', 'conta_bancaria', 'tipo_documento_conta_bancaria', 'indica_movimento')
    autocomplete_fields = ['conta_bancaria', 'tipo_documento_conta_bancaria']
    fieldsets = [
        ('Dados Gerais', {'fields': ('conta_bancaria', ('tipo_documento_conta_bancaria', 'competencia', 'indica_movimento'))}),
        ('Arquivos', {'fields': ('arquivo_xls', ('arquivo_pdf',), ('arquivo_csv'))}),
    ]
admin.site.register(conta_bancaria_documento, ContaBancariaDocumentoAdmin)

class ContaBancariaExtratoAdmin(BaseAdmin):
    list_display = ('conta_bancaria', 'dt_lancamento', 'descricao', 'valor_lancamento', 'indica_dispendio')
    list_filter = [('conta_bancaria', RelatedDropdownFilter), ('indica_dispendio', BooleanFieldListFilter)]
    search_fields = ['descricao', 'documento']
    date_hierarchy = 'dt_lancamento'
    autocomplete_fields = ['conta_bancaria']
admin.site.register(conta_bancaria_extrato, ContaBancariaExtratoAdmin)

######################################
# Fornecedores e lançamentos

class FornecedorAdmin(BaseAdmin):
    list_display = ('nome', 'cnpj', 'instituicao', 'cidade', 'sigla_estado')
    list_filter = [('instituicao', RelatedDropdownFilter), ('sigla_estado', DropdownFilter)]
    search_fields = ['nome', 'cnpj', 'cidade']
    autocomplete_fields = ['instituicao']
admin.site.register(fornecedor, FornecedorAdmin)

class LancamentoAdmin(BaseAdmin):
    list_display = ('dt_lancamento', 'competencia', 'conta_bancaria', 'descricao', 'fornecedor', 'valor_lancamento', 'rubrica_padrao', 'atividade')
    list_filter = [
        ('conta_bancaria', RelatedDropdownFilter), ('conta_bancaria__plano', RelatedDropdownFilter),
        ('rubrica_padrao', RelatedDropdownFilter), ('competencia', DropdownFilter),
        ('indica_dispendio', BooleanFieldListFilter),
    ]
    search_fields = ['descricao', 'num_documento', 'rubrica_ati', 'fornecedor__nome']
    date_hierarchy = 'dt_lancamento'
    autocomplete_fields = ['conta_bancaria', 'fornecedor', 'rubrica_padrao', 'atividade']
    list_per_page = 50
admin.site.register(lancamento, LancamentoAdmin)

######################################
# Funcionários — folha e cargo

class FuncionarioPagamentoAdmin(BaseAdmin):
    list_display = ('funcionario', 'ano', 'mes', 'total_proventos_bruto', 'total_custo_rh', 'valor_total_pago')
    list_filter = [('ano', DropdownFilter), ('mes', DropdownFilter), ('indica_apropriacao_atividade', BooleanFieldListFilter)]
    search_fields = ['funcionario__identificador']
    autocomplete_fields = ['funcionario']
    ordering = ['funcionario', '-ano', '-mes']
    list_per_page = 50
admin.site.register(funcionario_pagamento, FuncionarioPagamentoAdmin)

class FuncionarioPagamentoDetalheAdmin(BaseAdmin):
    list_display = ('funcionario', 'ano', 'mes', 'salario_base_bruto', 'total_proventos_bruto', 'total_proventos_liquido')
    list_filter = [('ano', DropdownFilter), ('mes', DropdownFilter)]
    search_fields = ['funcionario__identificador']
    autocomplete_fields = ['funcionario']
    ordering = ['funcionario', '-ano', '-mes']
    list_per_page = 50
admin.site.register(funcionario_pagamento_detalhe, FuncionarioPagamentoDetalheAdmin)

class FuncionarioCargoAdmin(BaseAdmin):
    list_display = ('funcionario', 'ano', 'mes', 'cargo', 'cargo_padrao', 'classificacao_rh', 'perc_atuacao_acordo', 'indica_chefia')
    list_filter = [
        ('ano', DropdownFilter), ('mes', DropdownFilter), ('cargo_padrao', RelatedDropdownFilter),
        ('classificacao_rh', RelatedDropdownFilter), ('indica_chefia', BooleanFieldListFilter),
    ]
    search_fields = ['funcionario__identificador', 'cargo', 'departamento', 'equipe']
    autocomplete_fields = ['funcionario', 'cargo_padrao', 'cbo', 'classificacao_rh']
    ordering = ['funcionario', '-ano', '-mes']
admin.site.register(funcionario_cargo, FuncionarioCargoAdmin)

######################################
# Timesheet

class TimesheetAdmin(BaseAdmin):
    list_display = ('dt_timesheet', 'funcionario', 'atividade', 'produto_padrao', 'horas_realizadas')
    list_filter = [
        ('funcionario', RelatedDropdownFilter), ('atividade__plano', RelatedDropdownFilter),
        ('produto_padrao', RelatedDropdownFilter), ('indica_rateio_padrao', BooleanFieldListFilter),
    ]
    search_fields = ['funcionario__identificador', 'atividade__descricao']
    date_hierarchy = 'dt_timesheet'
    autocomplete_fields = ['funcionario', 'atividade', 'produto_padrao']
    list_per_page = 50
admin.site.register(timesheet, TimesheetAdmin)

######################################
# Detalhamento de atividade — comunidades e grupos sociais

class DetalheAtividadeComunidadeAdmin(BaseAdmin):
    list_display = ('detalhe_atividade', 'comunidade')
    list_filter = [('comunidade', RelatedDropdownFilter)]
    autocomplete_fields = ['detalhe_atividade', 'comunidade']
admin.site.register(detalhe_atividade_comunidade, DetalheAtividadeComunidadeAdmin)

class DetalheAtividadeGrupoSocialAdmin(BaseAdmin):
    list_display = ('detalhe_atividade', 'grupo_social')
    list_filter = [('grupo_social', RelatedDropdownFilter)]
    autocomplete_fields = ['detalhe_atividade', 'grupo_social']
admin.site.register(detalhe_atividade_grupo_social, DetalheAtividadeGrupoSocialAdmin)

######################################
# Espaços participativos (Fase 3, ciclo 2025-2027)

class EspacoParticipativoParticipanteInline(admin.TabularInline):
    model = espaco_participativo_participante
    extra = 0
    autocomplete_fields = ['participante']

class EspacoParticipativoAdmin(BaseAdmin):
    list_display = ('atividade', 'categoria_espaco_participativo', 'modalidade', 'regiao', 'comunidade', 'dt_hora', 'num_participantes')
    list_filter = [
        ('categoria_espaco_participativo', RelatedDropdownFilter), ('modalidade', DropdownFilter),
        ('regiao', RelatedDropdownFilter), ('comunidade', RelatedDropdownFilter),
    ]
    search_fields = ['atividade__descricao', 'pauta']
    date_hierarchy = 'dt_hora'
    autocomplete_fields = ['atividade', 'categoria_espaco_participativo', 'regiao', 'comunidade']
    inlines = [EspacoParticipativoParticipanteInline]
admin.site.register(espaco_participativo, EspacoParticipativoAdmin)

class ParticipanteAdmin(BaseAdmin):
    list_display = ('instituicao', 'id_externo')
    list_filter = [('instituicao', RelatedDropdownFilter)]
    search_fields = ['id_externo']
    autocomplete_fields = ['instituicao']
admin.site.register(participante, ParticipanteAdmin)
