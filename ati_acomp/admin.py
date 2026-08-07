from ati_camf.admin import *
from ati_acomp.models import *

#admin.site.register(atividade)

admin.site.register(classificacao_grupo_social)
admin.site.register(conta_bancaria)
#admin.site.register(conta_bancaria_documento)
admin.site.register(conta_bancaria_extrato)
admin.site.register(detalhe_atividade_comunidade)
admin.site.register(detalhe_atividade_grupo_social)
#admin.site.register(evento)
admin.site.register(fornecedor)
admin.site.register(funcionario_pagamento)
admin.site.register(funcionario_pagamento_detalhe)
admin.site.register(funcionario_cargo)
#admin.site.register(grupo_social)
admin.site.register(lancamento)
admin.site.register(timesheet)

class ContaBancariaDocumento(admin.ModelAdmin):
#    date_hierarchy = 'dt_vencimento'
#    search_fields = ['valor_lancamento', 'descricao_situacao', 'descricao_lancamento']
    list_filter = [('conta_bancaria', RelatedDropdownFilter), ('competencia', DropdownFilter)]
    list_display = ('competencia', 'conta_bancaria', 'indica_movimento')
#    readonly_fields = ('identificador', 'dt_contratacao')
    fieldsets = [('Dados Gerais', {'fields': 
                           ('conta_bancaria', 
                           ('tipo_documento_conta_bancaria', 'competencia', 'indica_movimento'))}),
        ('Arquivos',   {'fields':
                        ('arquivo_xls', 
                        ('arquivo_pdf',),
                         ('arquivo_csv'))})]
#    def Editar(self, obj):
#        change_url = reverse('admin:lri_fin_lancamento_change', args=[obj.id])
#        return format_html('<a href="{}">Editar</a>', change_url)
admin.site.register(conta_bancaria_documento, ContaBancariaDocumento)

