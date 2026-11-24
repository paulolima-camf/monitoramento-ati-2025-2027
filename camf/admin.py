from ati_camf.admin import *
from camf.models import *

from reportlab.pdfgen import canvas
from django.urls import path
from django.http import HttpResponse
from reportlab.lib.pagesizes import letter

def draw_text(pdf, y_position, text, font_size=12, max_width=500):
    pdf.setFont("Helvetica", font_size)

    # Divide o texto em linhas, tratando as quebras de linha explícitas (por exemplo, '\n')
    paragraphs = text.split("\n")  # Divide o texto por parágrafos (quebra de linha explícita)

    for paragraph in paragraphs:
        paragraph = paragraph.strip()
        words = paragraph.split(" ")  # Divide o parágrafo em palavras
        line = ""

        for word in words:
            # Verifica a largura da linha com a nova palavra
            test_line = line + " " + word if line else word
            width = pdf.stringWidth(test_line, "Helvetica", font_size)

            # Se a linha ultrapassar o limite de largura, imprime a linha anterior e começa uma nova linha
            if width < max_width:
                line = test_line
            else:
                pdf.drawString(50, y_position, line)
                y_position -= 25  # Move para baixo após a linha
                line = word  # Começa uma nova linha com a palavra atual
        # Desenha a última linha
        if line:
            pdf.drawString(50, y_position, line)
            y_position -= 25  # Move para baixo após a última linha
    return y_position  # Retorna a nova posição y após escrever a linha

######################################
# Comunidades e grupos sociais

class ComunidadeInstituicaoInline(admin.TabularInline):
    """De quais ATIs é a comunidade (24/11/2026). O envio de espaço só aceita comunidade ligada à ATI."""
    model = comunidade_instituicao
    extra = 0
    verbose_name, verbose_name_plural = 'ATI', 'ATIs que usam esta comunidade'

class ComunidadeAdmin(BaseAdmin):
    search_fields = ['nome', 'municipio', 'distrito']
    list_filter = [('comunidade_instituicao__instituicao', RelatedDropdownFilter), ('plano', RelatedDropdownFilter), ('municipio', DropdownFilter), ('indica_rural', BooleanFieldListFilter)]
    list_display = ('nome', 'municipio', 'atis', 'indica_rural', 'total_atingidos')
    # Link de edição no NOME (24/11/2026): na coluna "plano", quase sempre vazia, o Paulo não achava onde clicar.
    list_display_links = ('nome',)
    autocomplete_fields = ['plano']
    inlines = [ComunidadeInstituicaoInline]
    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related('comunidade_instituicao_set__instituicao')
    @admin.display(description='ATIs')
    def atis(self, obj):
        return ', '.join(sorted(v.instituicao.nome for v in obj.comunidade_instituicao_set.all())) or '— (nenhuma)'
admin.site.register(comunidade, ComunidadeAdmin)

class ComunidadeInstituicaoAdmin(BaseAdmin):
    list_display = ('comunidade', 'instituicao', 'dt_criacao')
    list_filter = [('instituicao', RelatedDropdownFilter)]
    search_fields = ['comunidade__nome', 'comunidade__municipio']
    autocomplete_fields = ['comunidade']
admin.site.register(comunidade_instituicao, ComunidadeInstituicaoAdmin)

class GrupoSocialClassificacao(admin.TabularInline):
    model = grupo_social_classificacao_grupo_social
    extra = 0
    autocomplete_fields = ['classificacao_grupo_social']
class GrupoSocialComunidade(admin.TabularInline):
    model = grupo_social_comunidade
    extra = 0
    autocomplete_fields = ['comunidade']
class GrupoSocialAdmin(BaseAdmin):
    list_display = ('nome', 'municipio', 'num_atingidos', 'num_pcts')
    list_filter = [('municipio', DropdownFilter), ('grupo_social_comunidade__comunidade', RelatedDropdownFilter)]
    search_fields = ['nome', 'municipio']
    inlines = [GrupoSocialClassificacao, GrupoSocialComunidade]
admin.site.register(grupo_social, GrupoSocialAdmin)

class GrupoSocialClassificacaoAdmin(BaseAdmin):
    list_display = ('grupo_social', 'classificacao_grupo_social')
    list_filter = [('classificacao_grupo_social', RelatedDropdownFilter)]
    autocomplete_fields = ['grupo_social', 'classificacao_grupo_social']
admin.site.register(grupo_social_classificacao_grupo_social, GrupoSocialClassificacaoAdmin)

class GrupoSocialComunidadeAdmin(BaseAdmin):
    list_display = ('grupo_social', 'comunidade')
    list_filter = [('comunidade', RelatedDropdownFilter)]
    autocomplete_fields = ['grupo_social', 'comunidade']
admin.site.register(grupo_social_comunidade, GrupoSocialComunidadeAdmin)

######################################
# Eventos

class EventoInstituicao(admin.TabularInline):
    model = evento_instituicao
    extra = 0
    autocomplete_fields = ['instituicao_evento']
class EventoDocumento(admin.TabularInline):
    model = evento_documento
    extra = 0
    autocomplete_fields = ['tipo_documento_evento']
class EventoComunidade(admin.TabularInline):
    model = evento_comunidade
    extra = 0
    autocomplete_fields = ['comunidade']
class EventoAtividade(admin.TabularInline):
    model = evento_atividade
    extra = 0
    autocomplete_fields = ['atividade']
class EventoFuncionario(admin.TabularInline):
    model = funcionario_camf_evento
    extra = 0
    autocomplete_fields = ['funcionario_camf']
class EventoOcorrencia(admin.TabularInline):
    model = evento_ocorrencia
    extra = 0
    autocomplete_fields = ['tipo_ocorrencia_evento']
class EventoAdmin(BaseAdmin):
    date_hierarchy = 'dt_inicio'
    search_fields = ['descricao', 'local']
    list_per_page = 15
    list_editable = ['indica_camf', 'situacao_evento']
    list_filter = [('dt_inicio', ProximosDias), ('situacao_evento', RelatedDropdownFilter), ('indica_camf', BooleanFieldListFilter), ('instituicao_evento', RelatedDropdownFilter), ('evento_instituicao__instituicao_evento', RelatedDropdownFilter), ('funcionario_camf_evento__funcionario_camf', RelatedDropdownFilter), ('tipo_evento', RelatedDropdownFilter), ('classificacao_evento', RelatedDropdownFilter), ('evento_comunidade__comunidade', RelatedDropdownFilter)]
    list_display = ('inicio', 'fim', 'descricao', 'local', 'exportar_pdf', 'indica_camf', 'situacao_evento', 'tipo_evento', 'classificacao_evento')
    autocomplete_fields = ['instituicao_evento', 'tipo_evento', 'classificacao_evento']
    inlines = [EventoInstituicao, EventoDocumento, EventoComunidade, EventoFuncionario, EventoAtividade, EventoOcorrencia]

    def inicio(self, obj):
        dias = ['Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb', 'Dom']
        return f'{obj.dt_inicio.strftime("%d-%m-%y %H:%M")} ({dias[obj.dt_inicio.weekday()]} - semana {obj.dt_inicio.strftime("%U")})'
    inicio.short_description = 'Início'
    def fim(self, obj):
        dias = ['Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb', 'Dom']
        return f'{obj.dt_fim.strftime("%d-%m-%y %H:%M")} ({dias[obj.dt_fim.weekday()]} - semana {obj.dt_fim.strftime("%U")})'
    fim.short_description = 'Fim'

    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
            path('exportar-pdf/<int:pk>/', self.exportar_pdf_individual, name='exportar_pdf_individual'),
        ]
        return custom_urls + urls

    def exportar_pdf_individual(self, request, pk):
        # Obtém o objeto com base no ID (pk)
        obj = self.model.objects.get(pk=pk)

        # Resposta com tipo de conteúdo PDF
        response = HttpResponse(content_type='application/pdf')
        response['Content-Disposition'] = f'attachment; filename="exportacao_{obj.id}.pdf"'

        # Criação do documento PDF
        pdf = canvas.Canvas(response, pagesize=letter)
        y = 750  # Posição inicial um pouco abaixo do topo da página (ajuste se necessário)

        # Desenhar o título
        img_path = 'https://www.camf.org.br/arquivos/logo_camf.jpg'
        pdf.drawImage(img_path, 50, y, width=45, height=45)  # Ajuste a posição e tamanho conforme necessário
        pdf.setFont("Helvetica", 16)
        pdf.drawString(50, y-15, "Relatório de prestação de contas")  # Título
        y -= 20  # Ajusta a posição vertical após o título

        # Linha separadora
        pdf.setFont("Helvetica", 10)
        pdf.drawString(50, y, "-"*71)  # Linha separadora
        y -= 20  # Ajusta a posição após a linha separadora

        # Dados que queremos exportar
        data = [
            f"ID: {obj.id}",
            f"Data: {obj.dt_inicio} a {obj.dt_fim}",
            f"Local: {obj.local}",
            f"Acompanhamento da atividade de campo: {obj.resumo}",
        ]

        # Desenha os dados no PDF
        for line in data:
            y = draw_text(pdf, y, line)  # Atualiza a posição y
            # Se a posição y chegar perto do final da página, cria uma nova página
            if y < 50:
                pdf.showPage()
                y = 750  # Reinicia a posição vertical na nova página

        # Agora, desenha o anexo por último
        if obj.arquivo_comprovante:
            img_path = obj.arquivo_comprovante.path  # ou obj.anexo.url dependendo da necessidade
            try:
                y = draw_text(pdf, y, "Evidência:", font_size=12)  # Texto explicativo para o anexo
                pdf.drawImage(img_path, 50, y-140, width=200, height=150)  # Ajuste a posição e tamanho conforme necessário
                y -= 200  # Ajusta a posição depois de exibir a imagem
            except Exception as e:
                y = draw_text(y, f"Erro ao carregar a imagem: {str(e)}", font_size=10)

        # Agora, desenha a lista
        if obj.arquivo_lista:
            img_path = obj.arquivo_lista.path  # ou obj.anexo.url dependendo da necessidade
            try:
                y = draw_text(pdf, y, "Lista de presença:", font_size=12)  # Texto explicativo para o anexo
                pdf.drawImage(img_path, 50, y-140, width=200, height=150)  # Ajuste a posição e tamanho conforme necessário
                y -= 200  # Ajusta a posição depois de exibir a imagem
            except Exception as e:
                y = draw_text(y, f"Erro ao carregar a imagem: {str(e)}", font_size=10)

        # Salva o PDF
        pdf.save()
        return response

    # Função para gerar o link do botão de exportação
    def exportar_pdf(self, obj):
        # Adiciona o botão individual ao list_display com o ícone de download
        return format_html(
            '<a class="button" href="{}" title="Exportar PDF">'
            '<span style="font-size: 16px;">&#x1F4E5;</span>'  # Ícone de download
            '</a>',
            f"exportar-pdf/{obj.id}/"
        )
    exportar_pdf.short_description = ""

admin.site.register(evento, EventoAdmin)

class EventoDocumentoAdmin(BaseAdmin):
    list_display = ('evento', 'tipo_documento_evento', 'dt_documento', 'descricao')
    list_filter = [('tipo_documento_evento', RelatedDropdownFilter)]
    search_fields = ['descricao', 'evento__descricao']
    date_hierarchy = 'dt_documento'
    autocomplete_fields = ['evento', 'tipo_documento_evento']
admin.site.register(evento_documento, EventoDocumentoAdmin)

class EventoAtividadeAdmin(BaseAdmin):
    list_display = ('evento', 'atividade')
    list_filter = [('atividade__plano', RelatedDropdownFilter)]
    autocomplete_fields = ['evento', 'atividade']
admin.site.register(evento_atividade, EventoAtividadeAdmin)

class EventoComunidadeAdmin(BaseAdmin):
    list_display = ('evento', 'comunidade', 'num_pessoas')
    list_filter = [('comunidade', RelatedDropdownFilter)]
    autocomplete_fields = ['evento', 'comunidade']
admin.site.register(evento_comunidade, EventoComunidadeAdmin)

class EventoInstituicaoAdmin(BaseAdmin):
    list_display = ('evento', 'instituicao_evento', 'num_pessoas')
    list_filter = [('instituicao_evento', RelatedDropdownFilter)]
    autocomplete_fields = ['evento', 'instituicao_evento']
admin.site.register(evento_instituicao, EventoInstituicaoAdmin)

class EventoOcorrenciaAdmin(BaseAdmin):
    list_display = ('evento', 'tipo_ocorrencia_evento', 'dt_ocorrencia', 'descricao')
    list_filter = [('tipo_ocorrencia_evento', RelatedDropdownFilter)]
    date_hierarchy = 'dt_ocorrencia'
    autocomplete_fields = ['evento', 'tipo_ocorrencia_evento']
admin.site.register(evento_ocorrencia, EventoOcorrenciaAdmin)

class FuncionarioCamfEventoAdmin(BaseAdmin):
    list_display = ('funcionario_camf', 'evento', 'indica_hospedagem', 'indica_transporte', 'num_diarias')
    list_filter = [('funcionario_camf', RelatedDropdownFilter), ('indica_hospedagem', BooleanFieldListFilter), ('indica_transporte', BooleanFieldListFilter)]
    search_fields = ['funcionario_camf__nome', 'evento__descricao']
    autocomplete_fields = ['funcionario_camf', 'evento']
admin.site.register(funcionario_camf_evento, FuncionarioCamfEventoAdmin)

class FuncionarioEventoDocumentoAdmin(BaseAdmin):
    list_display = ('funcionario_camf_evento', 'tipo_documento_evento', 'dt_documento', 'descricao')
    list_filter = [('tipo_documento_evento', RelatedDropdownFilter)]
    date_hierarchy = 'dt_documento'
    autocomplete_fields = ['funcionario_camf_evento', 'tipo_documento_evento']
admin.site.register(funcionario_evento_documento, FuncionarioEventoDocumentoAdmin)

######################################
# Avaliações

class AtividadeAvaliacaoAdmin(BaseAdmin):
    list_display = ('atividade', 'dt_avaliacao', 'avaliacao_objetivo', 'avaliacao_cronograma', 'avaliacao_orcamento')
    list_filter = [('avaliacao_objetivo', DropdownFilter), ('avaliacao_cronograma', DropdownFilter), ('avaliacao_orcamento', DropdownFilter)]
    search_fields = ['atividade__descricao']
    date_hierarchy = 'dt_avaliacao'
    autocomplete_fields = ['atividade']
admin.site.register(atividade_avaliacao, AtividadeAvaliacaoAdmin)

class PlanoAvaliacaoAdmin(BaseAdmin):
    list_display = ('plano', 'dt_avaliacao')
    list_filter = [('plano', RelatedDropdownFilter)]
    date_hierarchy = 'dt_avaliacao'
    autocomplete_fields = ['plano']
admin.site.register(plano_avaliacao, PlanoAvaliacaoAdmin)

class AvaliacaoDesempenhoAtiAdmin(BaseAdmin):
    list_display = ('plano', 'dt_fim_trimestre', 'nota', 'perc_desconto_repasse')
    list_filter = [('plano', RelatedDropdownFilter), ('plano__instituicao', RelatedDropdownFilter)]
    date_hierarchy = 'dt_fim_trimestre'
    autocomplete_fields = ['plano']
admin.site.register(avaliacao_desempenho_ati, AvaliacaoDesempenhoAtiAdmin)

######################################
# Objetivos e relatórios CAMF

class ObjetivoCamfAdmin(BaseAdmin):
    list_display = ('numero', 'nome')
    search_fields = ['nome', 'descricao']
    ordering = ['numero']
admin.site.register(objetivo_camf, ObjetivoCamfAdmin)

class RelatorioCamf(BaseAdmin):
    list_display = ('dt_relatorio', 'objetivo_camf', 'funcionario_camf')
    list_filter = [('funcionario_camf', RelatedDropdownFilter), ('objetivo_camf', RelatedDropdownFilter)]
    readonly_fields = ['funcionario_camf', 'objetivo_camf', 'dt_relatorio']
    date_hierarchy = 'dt_relatorio'
    autocomplete_fields = ['objetivo_camf', 'funcionario_camf']

    # Busca acrescentada em 03/09/2026. É a maior tabela de trabalho da CAMF — 4.688 relatos — e
    # era a única grande sem `search_fields`: dava para filtrar por pessoa, objetivo e data, mas
    # não para procurar uma PALAVRA dentro do relato. Quem precisava achar "o relato em que
    # falamos de tal comunidade" tinha que paginar.
    #
    # `relato` é TextField e a busca vira LIKE '%...%', que não usa índice. Com 4.688 linhas isso
    # é irrelevante; se um dia passar de algumas dezenas de milhares, vale trocar por busca
    # fulltext do MySQL.
    search_fields = ['relato', 'funcionario_camf__nome', 'objetivo_camf__nome']

    # `list_display` mostra dois FK: sem isto, a listagem faz uma consulta por linha para buscar
    # o nome de cada um (o clássico N+1). Com 100 linhas por página são 200 consultas a menos.
    list_select_related = ('objetivo_camf', 'funcionario_camf')

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        if (request.user.is_superuser) or (request.user.pk in [3, 4, 6]): # Poueri, Bárbara, Josimara
            queryset = queryset
        else:
            lista_funcionarios = [x['id'] for x in funcionario_camf.objects.filter(usuario=request.user.pk).values()]
            queryset = queryset.filter(funcionario_camf__in=lista_funcionarios)
        return queryset
admin.site.register(objetivo_camf_relatorio, RelatorioCamf)

# view_relatorio_camf e view_evento_camf não foram portadas pra esse projeto — ver nota em
# camf/models.py.

######################################
# Monitoramento de metas (Fase 4)

class CriterioQualidadeMetaAdmin(BaseAdmin):
    list_display = ('nome',)
    search_fields = ['nome']
admin.site.register(criterio_qualidade_meta, CriterioQualidadeMetaAdmin)

class MetaPadraoMonitoramentoCriterioInline(admin.TabularInline):
    model = meta_padrao_monitoramento_criterio
    extra = 0
    autocomplete_fields = ['criterio_qualidade']

class MetaRegraQuantidadeInline(admin.TabularInline):
    model = meta_regra_quantidade
    extra = 0
    autocomplete_fields = ['regiao']

class MetaPrazoInline(admin.TabularInline):
    model = meta_prazo
    extra = 0

class MetaPadraoMonitoramentoAdmin(BaseAdmin):
    list_display = ('grupo_plano_trabalho', 'codigo', 'peso', 'indica_quantitativa', 'produto_principal')
    list_filter = [('grupo_plano_trabalho', DropdownFilter), ('indica_quantitativa', BooleanFieldListFilter)]
    search_fields = ['codigo', 'descricao', 'produto_principal']
    inlines = [MetaPadraoMonitoramentoCriterioInline, MetaRegraQuantidadeInline, MetaPrazoInline]
admin.site.register(meta_padrao_monitoramento, MetaPadraoMonitoramentoAdmin)

class MetaPrazoAdmin(BaseAdmin):
    list_display = ('meta_padrao_monitoramento', 'n_entrega', 'data_prevista')
    list_filter = [('meta_padrao_monitoramento', RelatedDropdownFilter)]
    autocomplete_fields = ['meta_padrao_monitoramento']
admin.site.register(meta_prazo, MetaPrazoAdmin)

class RegistroEntregaAdmin(BaseAdmin):
    list_display = ('origem', 'meta_padrao_monitoramento', 'regiao', 'periodo_avaliatorio', 'status', 'nota_item', 'nota_item_sem_pesquisa')
    list_filter = [
        ('origem', DropdownFilter), ('regiao', RelatedDropdownFilter),
        ('meta_padrao_monitoramento', RelatedDropdownFilter), ('status', DropdownFilter),
    ]
    search_fields = ['id_externo', 'responsavel', 'periodo_avaliatorio']
    date_hierarchy = 'dt_entrega'
    autocomplete_fields = ['meta_padrao_monitoramento', 'regiao']
admin.site.register(registro_entrega, RegistroEntregaAdmin)
