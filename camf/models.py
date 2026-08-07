from ati_camf.models import *
from ati_orc.models import atividade

class comunidade(models.Model):
    id = models.AutoField(primary_key=True)
    plano = models.ForeignKey(plano, models.DO_NOTHING, verbose_name='Plano')
    nome = models.CharField(max_length=100, verbose_name='Nome')
    indica_rural = models.BooleanField(default=0, db_default=0, verbose_name='Rural')
    latitude = models.DecimalField(blank=True, null=True, max_digits=12, decimal_places=10, verbose_name='Latitude')
    longitude = models.DecimalField(blank=True, null=True, max_digits=12, decimal_places=10, verbose_name='Longitude')
    dt_autorizacao_ij = models.DateField(blank=True, null=True, verbose_name='Data autorização IJ')
    estado = models.CharField(max_length=2, default='MG', db_default='MG', verbose_name='Estado')
    municipio = models.CharField(max_length=100, verbose_name='Município')
    distrito = models.CharField(blank=True, null=True, max_length=100, verbose_name='Distrito')
    total_atingidos = models.DecimalField(blank=True, null=True, max_digits=12, decimal_places=10, verbose_name='Total atingidos')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.plano} - {self.nome}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Comunidade', 'Comunidades'
        unique_together = (('plano', 'nome'),)
        ordering = ['plano', 'nome']

class grupo_social(models.Model):
    id = models.AutoField(primary_key=True)
    nome = models.CharField(unique=True, max_length=100, verbose_name='Nome')
    estado = models.CharField(max_length=2, default='MG', db_default='MG', verbose_name='Estado')
    municipio = models.CharField(max_length=100, verbose_name='Município')
    distrito = models.CharField(blank=True, null=True, max_length=100, verbose_name='Distrito')
    num_atingidos = models.DecimalField(blank=True, null=True, max_digits=12, decimal_places=10, verbose_name='Total atingidos')
    num_pcts = models.DecimalField(blank=True, null=True, max_digits=12, decimal_places=10, verbose_name='Total PCTs')
    data_inicio = models.DateField(null=True, blank=True, verbose_name='Data início')
    data_fim = models.DateField(null=True, blank=True, verbose_name='Data encerramento')
    observacao = models.TextField(blank=True, null=True, verbose_name='Observação')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.nome}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Associação, grupo ou coletividade', 'Associações, grupos ou coletividades'
        ordering = ['nome']

class grupo_social_classificacao_grupo_social(models.Model):
    id = models.AutoField(primary_key=True)
    classificacao_grupo_social = models.ForeignKey(classificacao_grupo_social, models.DO_NOTHING, verbose_name='Classificação')
    grupo_social = models.ForeignKey(grupo_social, models.DO_NOTHING, verbose_name='Grupo social')
    observacao = models.TextField(blank=True, null=True, verbose_name='Observação')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.classificacao_grupo_social} - {self.grupo_social}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Associações, grupos ou coletividades - Classificação', 'Associações, grupos ou coletividades - Classificações'
        unique_together = (('classificacao_grupo_social', 'grupo_social'),)
        ordering = ['classificacao_grupo_social', 'grupo_social']

class grupo_social_comunidade(models.Model):
    id = models.AutoField(primary_key=True)
    grupo_social = models.ForeignKey(grupo_social, models.DO_NOTHING, verbose_name='Grupo social')
    comunidade = models.ForeignKey(comunidade, models.DO_NOTHING, verbose_name='Comunidade')
    observacao = models.TextField(blank=True, null=True, verbose_name='Observação')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.grupo_social} - {self.comunidade}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Associações, grupos ou coletividades - Comunidade', 'Associações, grupos ou coletividades - Comunidades'
        unique_together = (('comunidade', 'grupo_social'),)
        ordering = ['grupo_social', 'comunidade']

def evento_comprovante_path(instance, filename):
    return unidecode(f'atis/eventos/{instance.dt_inicio.year}/{instance.dt_inicio.month}/{instance.dt_inicio} - {instance.tipo_evento} - {instance.id} - evidencia.{filename.split(".")[-1]}').lower()
def evento_lista_path(instance, filename):
    return unidecode(f'atis/eventos/{instance.dt_inicio.year}/{instance.dt_inicio.month}/{instance.dt_inicio} - {instance.tipo_evento} - {instance.id} - lista.{filename.split(".")[-1]}').lower()
class evento(models.Model):
    id = models.AutoField(primary_key=True)
    instituicao_evento = models.ForeignKey(instituicao_evento, models.DO_NOTHING, verbose_name='Instituição responsável')
    descricao = models.CharField(unique=True, max_length=200, verbose_name='Nome')
    local = models.CharField(max_length=100, verbose_name='Local')
    indica_camf = models.BooleanField(default=0, db_default=0, verbose_name='Tem acompanhamento CAMF')
    indica_cancelado = models.BooleanField(default=0, db_default=0, verbose_name='Cancelada / Arquivada')
    pauta = models.TextField(blank=True, null=True, verbose_name='Pauta')
    dt_inicio = models.DateTimeField(verbose_name='Data início')
    dt_fim = models.DateTimeField(verbose_name='Data fim')
    tipo_evento = models.ForeignKey(tipo_evento, models.DO_NOTHING, verbose_name='Tipo de evento')
    classificacao_evento = models.ForeignKey(classificacao_evento, models.DO_NOTHING, verbose_name='Classificação')
    num_pessoas = models.IntegerField(default=0, db_default=0, verbose_name='Número de pessoas (total)')
    num_pessoas_ati = models.IntegerField(default=0, db_default=0, blank=True, null=True, verbose_name='Número de pessoas da ATI')
    num_pessoas_atingidas = models.IntegerField(default=0, db_default=0, blank=True, null=True, verbose_name='Número de pessoas atingidas')
    relato = models.TextField(blank=True, null=True, verbose_name='Relato')
    lista_presenca = models.TextField(blank=True, null=True, verbose_name='Lista de presença')
    observacao = models.TextField(blank=True, null=True, verbose_name='Observação (CAMF)')
    resumo = models.TextField(blank=True, null=True, verbose_name='Resumo (prestação de contas)')
    arquivo_comprovante = models.ImageField(upload_to=evento_comprovante_path, default='', blank=True, null=True, verbose_name='Foto (prestação de contas)')
    arquivo_lista = models.ImageField(upload_to=evento_lista_path, default='', blank=True, null=True, verbose_name='Lista de presença (prestação de contas)')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.instituicao_evento} - {self.tipo_evento} - {self.dt_inicio} - {self.descricao}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Evento', 'Eventos'
        ordering = ['dt_inicio', 'local', 'descricao']

def evento_documento_comprovante(instance, filename):
    return unidecode(f'atis/eventos/{instance.evento.dt_inicio.year}/{instance.evento.dt_inicio.month}/{instance.evento.dt_inicio} - {instance.evento.tipo_evento} - {instance.evento.id} - {instance.tipo_documento_evento.nome_diretorio} - {instance.id}.{filename.split(".")[-1]}').lower()
class evento_documento(models.Model):
    id = models.AutoField(primary_key=True)
    evento = models.ForeignKey(evento, models.DO_NOTHING, verbose_name='Evento')
    tipo_documento_evento = models.ForeignKey(tipo_documento_evento, models.DO_NOTHING, verbose_name='Tipo')
    dt_documento = models.DateField(verbose_name='Data')
    descricao = models.CharField(max_length=100, verbose_name='Descrição')
    link = models.CharField(max_length=200, null=True, blank=True, verbose_name='Link')
    arquivo_comprovante = models.FileField(upload_to=evento_documento_comprovante, default='', blank=True, null=True, verbose_name='Comprovante')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.evento} - {self.tipo_documento_evento} ({self.id})'
    def imagem(self):
        if self.arquivo_comprovante.url is not None:
            return mark_safe('<img src="{}" height="50"/>'.format(self.arquivo_comprovante.url))
        else:
            return ""
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Eventos - Documento', 'Eventos - Documentos'
        unique_together = (('tipo_documento_evento', 'evento', 'dt_documento', 'descricao'),)
        ordering = ['evento', 'tipo_documento_evento']

class evento_atividade(models.Model):
    id = models.AutoField(primary_key=True)
    evento = models.ForeignKey(evento, models.DO_NOTHING, verbose_name='Evento')
    atividade = models.ForeignKey(atividade, models.DO_NOTHING, verbose_name='Atividade')
    local = models.TextField(blank=True, null=True, verbose_name='Local')
    observacao = models.TextField(blank=True, null=True, verbose_name='Observação')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.atividade.plano} - {self.evento}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Eventos - Atividade', 'Eventos - Atividades'
        unique_together = (('evento', 'atividade'),)
        ordering = ['evento', 'atividade']

class evento_atividade_padrao(models.Model):
    id = models.AutoField(primary_key=True)
    evento = models.ForeignKey(evento, models.DO_NOTHING, verbose_name='Evento')
    atividade_padrao = models.ForeignKey(atividade_padrao, models.DO_NOTHING, verbose_name='Atividade padrão')
    local = models.TextField(blank=True, null=True, verbose_name='Local')
    observacao = models.TextField(blank=True, null=True, verbose_name='Observação')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.evento} - {self.atividade_padrao}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Eventos - Atividade padrão', 'Eventos - Atividades padrão'
        unique_together = (('evento', 'atividade_padrao'),)
        ordering = ['evento', 'atividade_padrao']

class evento_instituicao(models.Model):
    id = models.AutoField(primary_key=True)
    evento = models.ForeignKey(evento, models.DO_NOTHING, verbose_name='Evento')
    instituicao_evento = models.ForeignKey(instituicao_evento, models.DO_NOTHING, verbose_name='Instituição participante')
    num_pessoas = models.IntegerField(default=0, db_default=0, blank=True, null=True, verbose_name='Número de pessoas')
    observacao = models.TextField(blank=True, null=True, verbose_name='Observação')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.evento} - {self.instituicao_evento}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Eventos - Instituição participante', 'Eventos - Instituições participantes'
        unique_together = (('evento', 'instituicao_evento'),)
        ordering = ['evento', 'instituicao_evento']

class evento_comunidade(models.Model):
    id = models.AutoField(primary_key=True)
    comunidade = models.ForeignKey(comunidade, models.DO_NOTHING, verbose_name='Comunidade')
    evento = models.ForeignKey(evento, models.DO_NOTHING, verbose_name='Evento')
    num_pessoas = models.IntegerField(default=0, db_default=0, verbose_name='Número de pessoas')
    observacao = models.TextField(blank=True, null=True, verbose_name='Observação')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.comunidade} - {self.evento}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Eventos - Comunidade', 'Eventos - Comunidades'
        unique_together = (('comunidade', 'evento'),)
        ordering = ['evento', 'comunidade']
    # Nota (2026-08-06): `evento`/`evento_atividade`/`evento_comunidade` cobrem boa parte do
    # conceito de "espaço participativo" (ver CLAUDE.md), mas ainda falta o conceito de
    # participante único rastreável (hoje só `num_pessoas` agregado) — combinado como prioridade
    # #2 com o João, depois do banco pronto pra receber os scripts das ATIs. Ver demandas.md.

class funcionario_camf_evento(models.Model):
    id = models.AutoField(primary_key=True)
    funcionario_camf = models.ForeignKey(funcionario_camf, models.DO_NOTHING, verbose_name='Funcionário')
    evento = models.ForeignKey(evento, models.DO_NOTHING, verbose_name='Evento')
    indica_hospedagem = models.BooleanField(default=0, db_default=0, verbose_name='Hospedagem')
    indica_transporte = models.BooleanField(default=0, db_default=0, verbose_name='Transporte')
    num_diarias = models.SmallIntegerField(default=0, db_default=0, verbose_name='Diárias')
    planejamento = models.TextField(blank=True, null=True, verbose_name='Planejamento')
    observacao = models.TextField(blank=True, null=True, verbose_name='Observação')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.funcionario_camf} - {self.evento}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Funcionário CAMF no evento', 'Funcionários CAMF nos eventos'
        unique_together = (('funcionario_camf', 'evento'),)
        ordering = ['evento', 'funcionario_camf']

def funcionario_evento_documento_comprovante(instance, filename):
    return unidecode(f'atis/eventos/{instance.evento.dt_inicio.year}/{instance.evento.dt_inicio.month}/{instance.evento.dt_inicio} - {instance.evento.tipo_evento} - {instance.evento.id} - {instance.tipo_documento_evento.nome_diretorio} - {instance.id}.{filename.split(".")[-1]}').lower()
class funcionario_evento_documento(models.Model):
    id = models.AutoField(primary_key=True)
    funcionario_camf_evento = models.ForeignKey(funcionario_camf_evento, models.DO_NOTHING, verbose_name='Funcionário no evento')
    tipo_documento_evento = models.ForeignKey(tipo_documento_evento, models.DO_NOTHING, verbose_name='Tipo')
    dt_documento = models.DateField(verbose_name='Data')
    descricao = models.CharField(max_length=100, verbose_name='Descrição')
    arquivo_comprovante = models.FileField(upload_to=funcionario_evento_documento_comprovante, default='', blank=True, null=True, verbose_name='Comprovante')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.evento} - {self.tipo_documento_evento} ({self.id})'
    def imagem(self):
        if self.arquivo_comprovante.url is not None:
            return mark_safe('<img src="{}" height="50"/>'.format(self.arquivo_comprovante.url))
        else:
            return ""
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Funcionários CAMF nos eventos - Documento', 'Funcionários CAMF nos eventos - Documentos'
        unique_together = (('tipo_documento_evento', 'funcionario_camf_evento', 'dt_documento', 'descricao'),)
        ordering = ['funcionario_camf_evento', 'tipo_documento_evento']

class evento_ocorrencia(models.Model):
    id = models.AutoField(primary_key=True)
    evento = models.ForeignKey(evento, models.DO_NOTHING, verbose_name='Evento')
    tipo_ocorrencia_evento = models.ForeignKey(tipo_ocorrencia_evento, models.DO_NOTHING, verbose_name='Tipo de ocorrência')
    dt_ocorrencia = models.DateField(verbose_name='Data')
    descricao = models.CharField(max_length=100, verbose_name='Descrição')
    observacao = models.TextField(blank=True, null=True, verbose_name='Observação')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.evento} - {self.tipo_ocorrencia_evento} - {self.descricao}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Eventos - Ocorrência', 'Eventos - Ocorrências'
        unique_together = (('evento', 'tipo_ocorrencia_evento', 'dt_ocorrencia', 'descricao'),)
        ordering = ['evento', 'dt_ocorrencia', 'tipo_ocorrencia_evento', 'descricao']

valores_avaliacao = [('Cumpriu totalmente', 'Cumpriu totalmente'), ('Cumpriu parcialmente', 'Cumpriu parcialmente'), ('Não cumpriu', 'Não cumpriu')]
class atividade_avaliacao(models.Model):
    id = models.AutoField(primary_key=True)
    atividade = models.ForeignKey(atividade, models.DO_NOTHING, verbose_name='Atividade')
    dt_avaliacao = models.DateField(verbose_name='Data da avaliação')
    avaliacao_objetivo = models.CharField(max_length=25, choices=valores_avaliacao, verbose_name='Avaliação do objetivo')
    avaliacao_cronograma = models.CharField(max_length=25, choices=valores_avaliacao, verbose_name='Avaliação do cronograma')
    avaliacao_orcamento = models.CharField(max_length=25, choices=valores_avaliacao, verbose_name='Avaliação do orçamento')
    observacao = models.TextField(blank=True, null=True, verbose_name='Observação')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.atividade} - {self.dt_avaliacao}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Atividade - Avaliação', 'Atividades - Avaliações'
        unique_together = (('atividade', 'dt_avaliacao'),)
        ordering = ['atividade', 'dt_avaliacao']

class plano_avaliacao(models.Model):
    id = models.AutoField(primary_key=True)
    plano = models.ForeignKey(plano, models.DO_NOTHING, verbose_name='Plano')
    dt_avaliacao = models.DateField(verbose_name='Data da avaliação')
    satisfacao_beneficiario = models.TextField(blank=True, null=True, verbose_name='Satisfação do beneficiário')
    qualidade_trabalho = models.TextField(blank=True, null=True, verbose_name='Qualidade do trabalho')
    observacao = models.TextField(blank=True, null=True, verbose_name='Observação')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.plano} - {self.dt_avaliacao}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Plano - Avaliação', 'Planos - Avaliações'
        unique_together = (('plano', 'dt_avaliacao'),)
        ordering = ['plano', 'dt_avaliacao']

class avaliacao_desempenho_ati(models.Model):
    """Nova na Fase 1 — nota trimestral de desempenho da ATI que gera desconto automático no
    repasse seguinte (decidido no /grill-me). Trimestre alinhado aos cortes do período
    avaliatório (31/7, 31/10, 31/1, 30/4 — ver CLAUDE.md)."""
    id = models.AutoField(primary_key=True)
    plano = models.ForeignKey(plano, models.DO_NOTHING, verbose_name='Plano')
    dt_fim_trimestre = models.DateField(verbose_name='Data fim do trimestre avaliado')
    nota = models.DecimalField(max_digits=5, decimal_places=2, verbose_name='Nota')
    perc_desconto_repasse = models.DecimalField(max_digits=5, decimal_places=2, default=0, db_default=0, verbose_name='% de desconto no repasse')
    observacao = models.TextField(blank=True, null=True, verbose_name='Observação')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.plano} - {self.dt_fim_trimestre} - {self.nota}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Avaliação de desempenho da ATI', 'Avaliações de desempenho das ATIs'
        unique_together = (('plano', 'dt_fim_trimestre'),)
        ordering = ['plano', 'dt_fim_trimestre']

class objetivo_camf(models.Model):
    id = models.AutoField(primary_key=True)
    numero = models.SmallIntegerField(unique=True, verbose_name='Número')
    nome = models.CharField(unique=True, max_length=100, verbose_name='Nome')
    descricao = models.TextField(verbose_name='Descrição')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.numero} - {self.nome} - {self.descricao}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Objetivo CAMF', 'Objetivos CAMF'
        ordering = ['numero']

class objetivo_camf_relatorio(models.Model):
    id = models.AutoField(primary_key=True)
    objetivo_camf = models.ForeignKey(objetivo_camf, models.DO_NOTHING, verbose_name='Objetivo CAMF')
    funcionario_camf = models.ForeignKey(funcionario_camf, models.DO_NOTHING, verbose_name='Funcionário')
    dt_relatorio = models.DateField(verbose_name='Data do relatório')
    relato = models.TextField(verbose_name='Relato')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.dt_relatorio} - {self.objetivo_camf} - {self.funcionario_camf}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Relatório CAMF', 'Relatórios CAMF'
        unique_together = (('objetivo_camf', 'funcionario_camf', 'dt_relatorio'),)
        ordering = ['-dt_relatorio', 'objetivo_camf', 'funcionario_camf']

# Nota (2026-08-06): view_relatorio_camf e view_evento_camf do projeto de referência (views SQL
# `managed=False`, junto com todo o app `ati_exporta`) não foram portadas — são relatórios sobre
# o schema antigo. Recriar como views novas quando o app estiver rodando com dados reais e ficar
# claro que formato de relatório faz sentido, não antes (mesma lógica de corte do ati_exporta,
# ver ati/settings.py).
