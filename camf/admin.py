from ati_camf.admin import *
from camf.models import *

from reportlab.pdfgen import canvas
from django.urls import path
from django.http import HttpResponse
from reportlab.lib.pagesizes import letter

admin.site.register(atividade_avaliacao)
admin.site.register(avaliacao_desempenho_ati)
admin.site.register(evento_atividade)
admin.site.register(evento_atividade_padrao)
admin.site.register(evento_comunidade)
admin.site.register(evento_documento)
admin.site.register(evento_instituicao)
admin.site.register(evento_ocorrencia)
admin.site.register(funcionario_camf_evento)
admin.site.register(funcionario_evento_documento)
admin.site.register(grupo_social_classificacao_grupo_social)
admin.site.register(grupo_social_comunidade)
admin.site.register(objetivo_camf)
admin.site.register(plano_avaliacao)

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

class EventoInstituicao(admin.TabularInline):
    model = evento_instituicao
    extra = 0
class EventoDocumento(admin.TabularInline):
    model = evento_documento
    extra = 0
class EventoComunidade(admin.TabularInline):
    model = evento_comunidade
    extra = 0
class EventoAtividadePadrao(admin.TabularInline):
    model = evento_atividade_padrao
    extra = 0
class EventoAtividade(admin.TabularInline):
    model = evento_atividade
    extra = 0
class EventoFuncionario(admin.TabularInline):
    model = funcionario_camf_evento
    extra = 0
class EventoOcorrencia(admin.TabularInline):
    model = evento_ocorrencia
    extra = 0
class EventoAdmin(admin.ModelAdmin):
    date_hierarchy = 'dt_inicio'
    search_fields = ['descricao', 'local']
    list_per_page = 15
    list_editable = ['indica_camf', 'indica_cancelado']
    list_filter = [('dt_inicio', ProximosDias), ('indica_cancelado', BooleanFieldListFilter), ('indica_camf', BooleanFieldListFilter), ('instituicao_evento', RelatedDropdownFilter), ('evento_instituicao__instituicao_evento', RelatedDropdownFilter), ('funcionario_camf_evento__funcionario_camf', RelatedDropdownFilter), ('tipo_evento', RelatedDropdownFilter), ('classificacao_evento', RelatedDropdownFilter), ('evento_comunidade__comunidade', RelatedDropdownFilter)]
    list_display = ('inicio', 'fim', 'descricao', 'local', 'exportar_pdf', 'indica_camf', 'indica_cancelado', 'tipo_evento', 'classificacao_evento')
    inlines = [EventoInstituicao, EventoDocumento, EventoComunidade, EventoFuncionario, EventoAtividadePadrao, EventoAtividade, EventoOcorrencia]

    def inicio(self, obj):
        dias = ['Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb', 'Dom']
        return f'{obj.dt_inicio.strftime("%d-%m-%y %H:%M")} ({dias[obj.dt_inicio.weekday()]} - semana {obj.dt_inicio.strftime("%U")})'
    def fim(self, obj):
        dias = ['Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb', 'Dom']
        return f'{obj.dt_fim.strftime("%d-%m-%y %H:%M")} ({dias[obj.dt_fim.weekday()]} - semana {obj.dt_fim.strftime("%U")})'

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


class GrupoSocialClassificacao(admin.TabularInline):
    model = grupo_social_classificacao_grupo_social
    extra = 0
class GrupoSocialComunidade(admin.TabularInline):
    model = grupo_social_comunidade
    extra = 0
class GrupoSocialAdmin(admin.ModelAdmin):
    list_per_page = 20
    list_filter = [('grupo_social_comunidade__comunidade', RelatedDropdownFilter)]
    #list_display = ('folha_id', 'competencia', 'tipo_folha', 'dt_pagamento', 'valor_bruto')
    inlines = [GrupoSocialClassificacao, GrupoSocialComunidade]
admin.site.register(grupo_social, GrupoSocialAdmin)


class RelatorioCamf(admin.ModelAdmin):
    list_filter = [('funcionario_camf', RelatedDropdownFilter), ('objetivo_camf', RelatedDropdownFilter)]
    readonly_fields = ['funcionario_camf', 'objetivo_camf', 'dt_relatorio']
    date_hierarchy = 'dt_relatorio'

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        if (request.user.is_superuser) or (request.user.pk in [3, 4, 6]): # Poueri, Bárbara, Josimara
            queryset = queryset
        else:
            lista_funcionarios = [x['id'] for x in funcionario_camf.objects.filter(usuario=request.user.pk).values()]
            queryset = queryset.filter(funcionario_camf__in=lista_funcionarios)
        return queryset
admin.site.register(objetivo_camf_relatorio, RelatorioCamf)

class ComunidadeAdmin(admin.ModelAdmin):
    search_fields = ['nome', 'municipio', 'distrito']
    list_filter = [('plano', RelatedDropdownFilter), ('municipio', DropdownFilter), ('indica_rural', BooleanFieldListFilter)]
    list_display = ('plano', 'nome', 'indica_rural', 'total_atingidos', 'latitude', 'longitude')
admin.site.register(comunidade, ComunidadeAdmin)


# view_relatorio_camf e view_evento_camf não foram portadas pra esse projeto — ver nota em
# camf/models.py.
