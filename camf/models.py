from ati_camf.models import *
from ati_orc.models import atividade

class comunidade(models.Model):
    """Catálogo de comunidades da CAMF — reutilizável por qualquer domínio que precise apontar
    pra uma comunidade (espaço participativo, detalhe de atividade, evento). Decisão P7 da reunião
    de 13/08: manter UMA tabela de comunidade só, em vez de repetir o nome como texto livre em
    cada tabela que precisa dela."""
    id = models.AutoField(primary_key=True)
    plano = models.ForeignKey(plano, models.PROTECT, blank=True, null=True, verbose_name='Plano', db_comment='Passou a ser OPCIONAL em 2026-08-14 (decisão P7): comunidade é catálogo da CAMF, não pertence a um plano só — a mesma comunidade aparece no Anexo I.1 e na Participação Informada, e agora também nos espaços participativos. Continua preenchível pra quem quiser rastrear a origem do cadastro.')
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
        return f'{self.nome} ({self.municipio})'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Comunidade', 'Comunidades'
        # Chave única passou de (plano, nome) para (nome, municipio) em 2026-08-14: com `plano`
        # opcional, (plano, nome) deixaria de proteger — no MySQL dois NULL são distintos entre si,
        # então a mesma comunidade sem plano poderia ser cadastrada infinitas vezes. Município
        # entra porque nomes de comunidade se repetem entre municípios ("Zona Rural", "Retiro").
        unique_together = (('nome', 'municipio'),)
        ordering = ['municipio', 'nome']

class comunidade_instituicao(models.Model):
    """De quais ATIs é cada comunidade (24/11/2026, decisão do Paulo). O envio de espaço
    participativo só aceita comunidade LIGADA à ATI de quem envia; fora disso o nome fica pendente.
    Tabela de ligação (e não coluna) porque uma comunidade pode servir a várias ATIs — "Outra",
    "Familiares de Vítimas Fatais". Catálogo da CAMF: nenhuma ATI popula por script; quem liga é
    o comando de cadastro de cada ATI ou a TI pelo admin."""
    id = models.AutoField(primary_key=True)
    comunidade = models.ForeignKey(comunidade, models.CASCADE, verbose_name='Comunidade')
    instituicao = models.ForeignKey(instituicao, models.PROTECT, verbose_name='ATI')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    def __str__(self):
        return f'{self.comunidade} → {self.instituicao}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Comunidade ↔ ATI', 'Comunidades ↔ ATIs'
        unique_together = (('comunidade', 'instituicao'),)
        ordering = ['instituicao', 'comunidade']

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
    classificacao_grupo_social = models.ForeignKey(classificacao_grupo_social, models.PROTECT, verbose_name='Classificação')
    grupo_social = models.ForeignKey(grupo_social, models.CASCADE, verbose_name='Grupo social')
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
    grupo_social = models.ForeignKey(grupo_social, models.CASCADE, verbose_name='Grupo social')
    comunidade = models.ForeignKey(comunidade, models.PROTECT, verbose_name='Comunidade')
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
    instituicao_evento = models.ForeignKey(instituicao_evento, models.PROTECT, verbose_name='Instituição responsável')
    descricao = models.CharField(unique=True, max_length=200, verbose_name='Nome')
    local = models.CharField(max_length=100, verbose_name='Local')
    indica_camf = models.BooleanField(default=0, db_default=0, verbose_name='Tem acompanhamento CAMF')
    situacao_evento = models.ForeignKey(situacao_evento, models.PROTECT, default=1, db_default=1,
                                        verbose_name='Situação')
    pauta = models.TextField(blank=True, null=True, verbose_name='Pauta')
    dt_inicio = models.DateTimeField(verbose_name='Data início')
    dt_fim = models.DateTimeField(verbose_name='Data fim')
    tipo_evento = models.ForeignKey(tipo_evento, models.PROTECT, verbose_name='Tipo de evento')
    classificacao_evento = models.ForeignKey(classificacao_evento, models.PROTECT, verbose_name='Classificação')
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
    evento = models.ForeignKey(evento, models.CASCADE, verbose_name='Evento')
    tipo_documento_evento = models.ForeignKey(tipo_documento_evento, models.PROTECT, verbose_name='Tipo')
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
    evento = models.ForeignKey(evento, models.CASCADE, verbose_name='Evento')
    atividade = models.ForeignKey(atividade, models.PROTECT, verbose_name='Atividade')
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

# evento_atividade_padrao removido em 2026-08-14 (decisão P1, reunião 13/08): `atividade_padrao`
# deixou de existir como catálogo — a `meta` passa a dar essa granularidade. O vínculo real do
# evento com o que foi executado continua em `evento_atividade` (FK pra ati_orc.atividade), que
# é mais específico. A tabela estava vazia no banco local.

class evento_instituicao(models.Model):
    id = models.AutoField(primary_key=True)
    evento = models.ForeignKey(evento, models.CASCADE, verbose_name='Evento')
    instituicao_evento = models.ForeignKey(instituicao_evento, models.PROTECT, verbose_name='Instituição participante')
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
    comunidade = models.ForeignKey(comunidade, models.PROTECT, verbose_name='Comunidade')
    evento = models.ForeignKey(evento, models.CASCADE, verbose_name='Evento')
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
    funcionario_camf = models.ForeignKey(funcionario_camf, models.PROTECT, verbose_name='Funcionário')
    evento = models.ForeignKey(evento, models.CASCADE, verbose_name='Evento')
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
    funcionario_camf_evento = models.ForeignKey(funcionario_camf_evento, models.CASCADE, verbose_name='Funcionário no evento')
    tipo_documento_evento = models.ForeignKey(tipo_documento_evento, models.PROTECT, verbose_name='Tipo')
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
    evento = models.ForeignKey(evento, models.CASCADE, verbose_name='Evento')
    tipo_ocorrencia_evento = models.ForeignKey(tipo_ocorrencia_evento, models.PROTECT, verbose_name='Tipo de ocorrência')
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
    atividade = models.ForeignKey(atividade, models.PROTECT, verbose_name='Atividade')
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
    plano = models.ForeignKey(plano, models.PROTECT, verbose_name='Plano')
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
    plano = models.ForeignKey(plano, models.PROTECT, verbose_name='Plano')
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
    objetivo_camf = models.ForeignKey(objetivo_camf, models.CASCADE, verbose_name='Objetivo CAMF')
    funcionario_camf = models.ForeignKey(funcionario_camf, models.PROTECT, verbose_name='Funcionário')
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

######################################
# Monitoramento de metas (Fase 4, 2026-08-07)
#
# Portado do sistema real do João (Google Apps Script + Sheets, repositório local
# Sistema-CAMF-Final-stico/monitoramento/) — não é proposta especulativa, é o schema que já
# funciona em produção paralela há meses. Ver monitoramento.md pro detalhe completo e pra fórmula
# de cálculo de nota (que fica na aplicação, não no banco).

class criterio_qualidade_meta(models.Model):
    """Catálogo fixo de 6 critérios de qualidade (fonte: REVISAO_V2_CATALOGO.gs do sistema do
    João) — cada meta pode exigir vários desses critérios simultaneamente."""
    id = models.AutoField(primary_key=True)
    nome = models.CharField(unique=True, max_length=100, verbose_name='Nome')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.nome}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Monitoramento - Critério de qualidade', 'Monitoramento - Critérios de qualidade'
        ordering = ['nome']

TIPO_VALOR_QUANTIDADE_CHOICES = [
    ('numero', 'Número'),
    ('percentual', 'Percentual'),
]

PERIODICIDADE_SEM_DATA_CHOICES = [
    ('livre', 'Livre — qualquer mês'),
    ('ultimo_mes_trimestre', 'Só no último mês do trimestre'),
    ('mensal', 'Mensal — todo mês, indefinidamente'),
]

class meta_padrao_monitoramento(models.Model):
    """Catálogo de metas do monitoramento — **não confundir com `ati_orc.meta`** (que é local ao
    plano de cada ATI). Aqui a chave é `(grupo_plano_trabalho, codigo)`: o mesmo código de meta
    (ex.: '7') significa coisas diferentes em PADRAO (R3/R4/R5) e em R1R2 (R1/R2) — dois
    catálogos paralelos, nunca misturados (fonte: META_DESCRICOES_REVISAO_V2_ e
    META_DESCRICOES_R1R2_ em REVISAO_V2_CATALOGO.gs)."""
    id = models.AutoField(primary_key=True)
    grupo_plano_trabalho = models.CharField(max_length=10, choices=GRUPO_PLANO_TRABALHO_CHOICES, verbose_name='Grupo de plano de trabalho')
    codigo = models.CharField(max_length=10, verbose_name='Código da meta (ex.: 7, PI-2)')
    descricao = models.TextField(verbose_name='Descrição')
    produto_principal = models.CharField(max_length=300, verbose_name='Produto principal')
    peso = models.SmallIntegerField(verbose_name='Peso')
    indica_quantitativa = models.BooleanField(default=0, db_default=0, verbose_name='Tem critério de quantidade')
    tipo_valor_quantidade = models.CharField(max_length=10, blank=True, null=True, choices=TIPO_VALOR_QUANTIDADE_CHOICES, verbose_name='Tipo do valor de quantidade')
    rotulo_quantidade = models.CharField(max_length=120, blank=True, null=True, verbose_name='Rótulo da quantidade', db_comment='O que o valor de qtd_metas_aplicadas representa PARA ESTA META — ex. "número de pessoas atingidas", "percentual de conselheiros participantes". Em branco até o time preencher.')
    criterios_qualidade = models.ManyToManyField(criterio_qualidade_meta, through='meta_padrao_monitoramento_criterio', verbose_name='Critérios de qualidade')
    periodicidade_sem_data = models.CharField(max_length=20, default='livre', db_default='livre', choices=PERIODICIDADE_SEM_DATA_CHOICES, verbose_name='Periodicidade (metas sem data fixa)', db_comment='Só relevante para metas totalmente sem data (catalogo_datas.metas_sem_data). "livre" = a ATI registra em qualquer mês (padrão); "ultimo_mes_trimestre" = só liberada pra registro no último mês de cada trimestre (ex.: meta 16).')
    nota_redundancia = models.TextField(blank=True, null=True, verbose_name='Nota de redundância/relação com outra meta', db_comment='Texto fixo mostrado no painel "Informações da Entrega" quando esta meta se relaciona com outra (ex.: mesma evidência, material de apoio de outra). Em branco na maioria das metas.')
    espelha_meta = models.ForeignKey('self', models.PROTECT, blank=True, null=True, related_name='espelhada_por', verbose_name='Espelha a meta', db_comment='Quando preenchido, esta meta NÃO é preenchida pela ATI — o registro_entrega é sincronizado automaticamente a partir do registro da meta referenciada (mesma região/mês), entrega `espelha_n_entrega`. Ex.: meta 12 espelha a entrega 4 da meta 7 (mesma evidência).')
    espelha_n_entrega = models.IntegerField(blank=True, null=True, verbose_name='Entrega espelhada', db_comment='O n_entrega de `espelha_meta` cujo conteúdo é copiado. Só tem sentido junto de `espelha_meta`.')
    janela_mes_exato = models.BooleanField(default=False, db_default=False, verbose_name='Janela só no mês exato da entrega', db_comment='Decisão da Irla, 14/10/2026: metas de Prestação de Contas e a PI-2 não devem aparecer antes — nem no início do trimestre (regra padrão), nem no ajuste de ciclo longo (GAP_CICLO_LONGO). Quando True, a janela da entrega é só o próprio mês dela, ignorando as duas regras de antecipação.')
    sugere_processo_de = models.ForeignKey('self', models.PROTECT, blank=True, null=True, related_name='sugerida_por', verbose_name='Sugere processo decisório de', db_comment='Diferente de espelha_meta: aqui só o SELETOR de processo decisório vem pré-preenchido com o mesmo número já escolhido num registro da meta referenciada (mesma região) — evidência/notas continuam preenchidas à parte pela ATI. Ex.: meta 17 sugere o processo da meta 7 (correlação forte, mas conteúdo independente).')
    # --- Fase 5, item D (16/10/2026): "Sem demanda no mês" — só pras metas com cadência mensal
    # que dependem de evento externo (hoje: 5 padrão/4 r1r2 "80% dos conselheiros" e PI-3). Não é
    # mecanismo genérico pra qualquer meta mensal — por isso o flag por meta, não um campo livre.
    permite_sem_demanda = models.BooleanField(default=False, db_default=False, verbose_name='Permite "Sem demanda no mês"')
    modelo_declaracao_sem_demanda = models.TextField(blank=True, null=True, verbose_name='Orientação do modelo de declaração',
        db_comment='Texto de apoio mostrado junto do anexo da declaração de "sem demanda" — em branco até a CAMF enviar o modelo real (mesmo padrão do texto_apoio por critério).')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.get_grupo_plano_trabalho_display()} - {self.codigo}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Monitoramento - Meta padrão', 'Monitoramento - Metas padrão'
        unique_together = (('grupo_plano_trabalho', 'codigo'),)
        ordering = ['grupo_plano_trabalho', 'codigo']

class meta_padrao_monitoramento_criterio(models.Model):
    id = models.AutoField(primary_key=True)
    meta_padrao_monitoramento = models.ForeignKey(meta_padrao_monitoramento, models.CASCADE, verbose_name='Meta padrão')
    criterio_qualidade = models.ForeignKey(criterio_qualidade_meta, models.PROTECT, verbose_name='Critério de qualidade')
    texto_apoio = models.TextField(blank=True, null=True, verbose_name='Texto de apoio', db_comment='O que é aceito como evidência deste critério PARA ESTA META — varia por meta, não só pelo critério (o catálogo tem só 6 critérios fixos reaproveitados). Mostrado no formulário junto do slot de upload; em branco até ser preenchido pelo time.')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.meta_padrao_monitoramento} - {self.criterio_qualidade}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Monitoramento - Meta padrão - Critério', 'Monitoramento - Metas padrão - Critérios'
        unique_together = (('meta_padrao_monitoramento', 'criterio_qualidade'),)
        ordering = ['meta_padrao_monitoramento', 'criterio_qualidade']

class meta_regra_quantidade(models.Model):
    """Faixa de valor → nota, por meta padrão **e por região** (a mesma meta pode ter régua
    diferente em cada região, mesmo dentro do mesmo grupo — ex.: Meta 2 tem faixas diferentes em
    Região 4 e Região 5 do Guaicuy). `valor_max` nulo = faixa aberta pra cima (a melhor banda);
    `valor_min` nulo não deveria ocorrer nos dados de origem, mas o campo aceita por segurança.
    Fonte: METAS_QUANTITATIVAS_REVISAO_V2_ em REVISAO_V2_CATALOGO.gs."""
    id = models.AutoField(primary_key=True)
    meta_padrao_monitoramento = models.ForeignKey(meta_padrao_monitoramento, models.PROTECT, verbose_name='Meta padrão')
    regiao = models.ForeignKey(regiao, models.PROTECT, verbose_name='Região')
    valor_min = models.IntegerField(blank=True, null=True, verbose_name='Valor mínimo')
    valor_max = models.IntegerField(blank=True, null=True, verbose_name='Valor máximo (vazio = sem teto)')
    nota = models.DecimalField(max_digits=4, decimal_places=2, verbose_name='Nota')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.meta_padrao_monitoramento} - {self.regiao} - [{self.valor_min}-{self.valor_max}] = {self.nota}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Monitoramento - Regra de quantidade', 'Monitoramento - Regras de quantidade'
        unique_together = (('meta_padrao_monitoramento', 'regiao', 'valor_min', 'valor_max'),)
        ordering = ['meta_padrao_monitoramento', 'regiao', 'valor_min']

class meta_prazo(models.Model):
    """Catálogo de datas de entrega previstas por meta padrão — cada meta tem uma ou mais entregas,
    numeradas (`n_entrega`), cada uma com sua data. É a origem do que o relatório mensal usa para
    saber quais metas vencem em cada período (e assim filtrar/despoluir a lista de preenchimento).

    A data fica no nível da META PADRÃO (não da região), porque no cronograma as datas são as mesmas
    para todas as regiões de um grupo (`meta_padrao_monitoramento.grupo_plano_trabalho`): PADRAO
    para R3/R4/R5, R1R2 para R1/R2. `data_prevista` nula = prazo relativo ("sob demanda", "10 dias
    após o ciclo"): a entrega existe, mas sem data fixa — fica de fora do filtro por período.
    Fonte: CATALOGO_DATAS_POR_GRUPO_ em MONITORAMENTO_CATALOGO_DATAS.gs (sistema do João)."""
    id = models.AutoField(primary_key=True)
    meta_padrao_monitoramento = models.ForeignKey(meta_padrao_monitoramento, models.PROTECT, verbose_name='Meta padrão')
    n_entrega = models.IntegerField(verbose_name='Número da entrega')
    data_prevista = models.DateField(blank=True, null=True, verbose_name='Data prevista', db_comment='Nula = prazo relativo (sem data fixa); a entrega existe mas não entra no filtro por período.')
    rotulo = models.CharField(max_length=120, blank=True, null=True, verbose_name='Rótulo da entrega', db_comment='Nome do processo/etapa que esta entrega representa (ex.: "(1) Priorização de danos"), só preenchido quando a meta tem várias entregas sem data que NÃO são intercambiáveis — a ATI escolhe pelo rótulo, não só pelo mês. Em branco na maioria das entregas.')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.meta_padrao_monitoramento} - entrega {self.n_entrega} ({self.data_prevista or "sem data"})'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Monitoramento - Prazo de entrega', 'Monitoramento - Prazos de entrega'
        unique_together = (('meta_padrao_monitoramento', 'n_entrega'),)
        ordering = ['meta_padrao_monitoramento', 'n_entrega']

STATUS_REGISTRO_ENTREGA_CHOICES = [
    ('pendente', 'PENDENTE'),
    ('validado', 'VALIDADO'),
    ('incompleto', 'INCOMPLETO'),
    ('rejeitado', 'REJEITADO'),
    ('cancelado', 'CANCELADO'),
    ('excluido_fonte', 'EXCLUIDO_FONTE'),
    # Fase 5, item D (16/10/2026): veredito da CAMF ao aceitar "Sem demanda no mês" — termo novo
    # de propósito, não reaproveita 'cancelado' (decisão explícita do João).
    ('confirmado_sem_demanda', 'CONFIRMADO SEM DEMANDA'),
]

# Frente B do finalístico (30/09/2026). Os dois eixos da "regra da Irla" (reflexões.csv): quais
# campos do relatório mensal abrem depende de STATUS DA META × SITUAÇÃO EM RELAÇÃO AO PRAZO. A
# visibilidade em si é da APLICAÇÃO (item 8 do plano), não do banco — aqui só guardamos os dois
# eixos e os campos. `status` (acima) é outra coisa: é o estado de revisão da CAMF (pendente/
# validado/incompleto), não o que a ATI reporta sobre a execução.
SITUACAO_EXECUCAO_CHOICES = [
    ('nao_iniciada', 'Não iniciada'),
    ('em_andamento', 'Em andamento'),
    ('concluida', 'Concluída'),
]
SITUACAO_PRAZO_CHOICES = [
    ('dentro', 'Dentro do prazo'),
    # 'atencao' ("Atenção") saiu em 20/10/2026, decisão do Paulo: não fazia mais sentido, e o
    # sistema passou a SUGERIR dentro/atraso pela data prevista (`regras.sugerir_situacao_prazo`).
    # Não havia dado real com esse valor — o banco só tinha registro de teste.
    ('atraso', 'Em atraso'),
]

class registro_entrega(models.Model):
    """Tabela central do monitoramento — uma linha por entrega registrada por uma ATI contra uma
    meta, num período avaliatório. Espelha as colunas reais das planilhas-fonte de cada região
    (`CONFIG.colunasChave` em MONITORAMENTO_CORE.gs). Chave natural de origem é o par
    `(id_externo, origem)` — mesmo padrão usado pra deduplicar no sistema do João.

    Cálculo de nota (aplicação, não banco — ver monitoramento.md): pesos de
    prazo/qualidade/quantidade dependem de `meta_padrao_monitoramento.indica_quantitativa`
    (35/35/15 com pesquisa ou 70/0/15 sem quantidade; 35/35/30 ou 70/0/30 sem pesquisa de
    satisfação). `nota_item` (com pesquisa) tem teto 8,5; `nota_item_sem_pesquisa` tem teto 10."""
    id = models.AutoField(primary_key=True)
    id_externo = models.CharField(max_length=50, verbose_name='ID (UUID da planilha de origem)')
    origem = models.CharField(max_length=20, verbose_name='Origem', db_comment='Ex.: IBGP-R1, ADAI-R2, NACAB-R3, GUAICUY-R4, GUAICUY-R5 — combina instituição+região, igual ao sistema do João')
    meta_padrao_monitoramento = models.ForeignKey(meta_padrao_monitoramento, models.PROTECT, verbose_name='Meta padrão')
    regiao = models.ForeignKey(regiao, models.PROTECT, verbose_name='Região')
    n_entrega = models.IntegerField(blank=True, null=True, verbose_name='Número da entrega')
    dt_prevista = models.DateField(blank=True, null=True, verbose_name='Data prevista')
    dt_entrega = models.DateField(blank=True, null=True, verbose_name='Data de entrega')
    periodo_avaliatorio = models.CharField(max_length=30, blank=True, null=True, verbose_name='Período avaliatório')
    nota_prazo = models.DecimalField(max_digits=4, decimal_places=2, blank=True, null=True, verbose_name='Nota de prazo')
    nota_qualidade = models.DecimalField(max_digits=4, decimal_places=2, blank=True, null=True, verbose_name='Nota de qualidade')
    qtd_metas_aplicadas = models.DecimalField(max_digits=12, decimal_places=2, blank=True, null=True, verbose_name='Quantidade aplicada')
    nota_quantidade = models.DecimalField(max_digits=4, decimal_places=2, blank=True, null=True, verbose_name='Nota de quantidade')
    nota_item = models.DecimalField(max_digits=4, decimal_places=2, blank=True, null=True, verbose_name='Nota do item (com pesquisa, teto 8,5)')
    nota_item_sem_pesquisa = models.DecimalField(max_digits=4, decimal_places=2, blank=True, null=True, verbose_name='Nota do item (sem pesquisa, teto 10)')
    link_url = models.CharField(max_length=500, blank=True, null=True, verbose_name='Link da evidência')
    responsavel = models.CharField(max_length=150, blank=True, null=True, verbose_name='Responsável')
    cpf = models.CharField(max_length=14, blank=True, null=True, verbose_name='CPF do responsável')
    status = models.CharField(max_length=25, choices=STATUS_REGISTRO_ENTREGA_CHOICES, default='pendente', db_default='pendente', verbose_name='Status')
    comentario = models.TextField(blank=True, null=True, verbose_name='Comentário')
    # --- Frente B (30/09/2026): campos do relatório mensal por status × prazo (regra da Irla).
    # Todos nuláveis: a matriz de visibilidade (reflexões.csv) decide quais são preenchidos em cada
    # combinação — ver camf/monitoramento_regras.py. O banco não impõe a matriz (é da aplicação).
    situacao_execucao = models.CharField(max_length=15, blank=True, null=True, choices=SITUACAO_EXECUCAO_CHOICES, verbose_name='Execução', db_comment='O que a ATI reporta sobre a execução (não iniciada/em andamento/concluída). Não confundir com `status`, que é o estado de revisão da CAMF.')
    situacao_prazo = models.CharField(max_length=10, blank=True, null=True, choices=SITUACAO_PRAZO_CHOICES, verbose_name='Situação em relação ao prazo')
    justificativa = models.TextField(blank=True, null=True, verbose_name='Justificativa', db_comment='Abre só em "Não iniciada + Atenção" (regra da Irla).')
    metodologia = models.TextField(blank=True, null=True, verbose_name='Metodologia')
    desafios = models.TextField(blank=True, null=True, verbose_name='Desafios e dificuldades')
    estrategias = models.TextField(blank=True, null=True, verbose_name='Estratégias adotadas')
    proximos_passos = models.TextField(blank=True, null=True, verbose_name='Próximos passos')
    necessita_acomp_camf = models.BooleanField(default=0, db_default=0, verbose_name='Necessita acompanhamento da CAMF')
    acomp_camf_descricao = models.TextField(blank=True, null=True, verbose_name='Acompanhamento CAMF (descrever)')
    # --- Fase 5, item D (redesenho 16/10/2026): "Sem demanda no mês" deixou de ser um valor de
    # `situacao_execucao` (que contaminava o campo da Irla) — vira uma declaração independente,
    # feita na Seção 3 (Entrega e Evidências), só pras metas elegíveis
    # (`meta_padrao_monitoramento.permite_sem_demanda=True`). A Execução continua obrigatória e com
    # os 3 valores normais, qualquer que seja o valor deste campo.
    sem_demanda_no_mes = models.BooleanField(default=False, db_default=False,
        verbose_name='Sem demanda/ocorrência no mês',
        db_comment='Declaração da ATI de que não houve demanda/ocorrência este mês (ex.: reunião de conselho não ocorreu) — exige anexo da declaração (registro_entrega_evidencia, tipo=declaracao_sem_demanda).')
    # --- Fase 5 (redesenho 15/10/2026), item A: resposta da CAMF ao alerta de acompanhamento.
    # Cada mês é um registro novo, então o alerta é sempre daquele mês específico — não existe
    # "reabrir", só responder ou não. Campo único (mesmo padrão minimalista do `comentario` geral
    # da revisão, sem thread/múltiplas mensagens nesta rodada).
    resposta_acomp_camf = models.TextField(blank=True, null=True, verbose_name='Resposta da CAMF ao acompanhamento')
    dt_resposta_acomp_camf = models.DateTimeField(blank=True, null=True, verbose_name='Resposta ao acompanhamento em')
    resposta_acomp_por = models.ForeignKey(User, models.PROTECT, blank=True, null=True,
                                           related_name='respostas_acomp_camf', verbose_name='Resposta ao acompanhamento por')
    # --- Fase 5, item E (redesenho 15/10/2026): janela de complementação com prazo — devolvida só
    # pelo Consolidado Trimestral (item G/C), nunca direto na Avaliação da Meta. Calculado pela
    # aplicação (CAMF escolhe 1-30 dias corridos no momento de devolver; nunca passa de 15 dias
    # úteis após o fim do trimestre — Termo Aditivo, Item 3.4), nunca digitado direto.
    complementacao_prazo = models.DateField(blank=True, null=True, verbose_name='Prazo de complementação',
        db_comment='Data-limite pra ATI complementar depois de devolvida (Incompleto/Rejeitado) pelo Consolidado Trimestral.')
    # --- Fase 5, item B (per-critério/revisão de dados, 19/10/2026): a CAMF pode corrigir a data
    # de entrega ou a quantidade declaradas pela ATI — recalcula nota_prazo/nota_quantidade de
    # verdade (gravado em nota_*, não só prévia). Preenchido = usa este valor no cálculo oficial em
    # vez do declarado; vazio = usa o declarado normalmente.
    dt_entrega_revisada = models.DateField(blank=True, null=True, verbose_name='Data de entrega (revisada pela CAMF)',
        db_comment='Quando preenchida, substitui dt_entrega no cálculo de nota_prazo — a ATI continua vendo o valor que declarou.')
    qtd_metas_aplicadas_revisada = models.DecimalField(max_digits=12, decimal_places=2, blank=True, null=True,
        verbose_name='Quantidade aplicada (revisada pela CAMF)',
        db_comment='Quando preenchida, substitui qtd_metas_aplicadas no cálculo de nota_quantidade.')
    # --- Comentário de entregas/evidências da ATI (item 2/9, desenho confirmado 27/10/2026): campo
    # único, livre, no fim da Seção 3 — serve três propósitos sem desenho bespoke pra nenhum deles:
    # comentário geral sobre o que foi entregue, contestação da ATI quando a CAMF revisa
    # dt_entrega/qtd_metas_aplicadas (item 8, valor revisado continua travado — isto é só o
    # contraponto por escrito), e histórico entre devolutivas (resolvido pela trilha de auditoria
    # por campo do item 3, sem versionamento próprio aqui). Editável enquanto rascunho, trava no
    # envio — mesma regra dos demais campos.
    comentario_entrega_ati = models.TextField(blank=True, null=True, verbose_name='Comentário sobre entregas e evidências',
        db_comment='Comentário livre da ATI sobre o que foi entregue; também usado para contestar por escrito prazo/quantidade revisados pela CAMF.')
    # --- Snapshot pré-rejeição (achado 19/10/2026): "Rejeitado" zera nota_* na hora (ver item C),
    # mas enquanto a meta não for DEVOLVIDA (enviado_em ainda preenchido), isso é só rascunho
    # interno da CAMF — a ATI não pode ver o 0 ainda. Guarda aqui o valor de ANTES da rejeição,
    # pra "Ver nota do trimestre" (e sua agregação) mostrarem esse valor até a devolução de fato;
    # limpo ao sair de Rejeitado (volta a não fazer sentido).
    nota_prazo_pre_rejeicao = models.DecimalField(max_digits=4, decimal_places=2, blank=True, null=True, verbose_name='Nota de prazo (antes de Rejeitado)')
    nota_qualidade_pre_rejeicao = models.DecimalField(max_digits=4, decimal_places=2, blank=True, null=True, verbose_name='Nota de qualidade (antes de Rejeitado)')
    nota_quantidade_pre_rejeicao = models.DecimalField(max_digits=4, decimal_places=2, blank=True, null=True, verbose_name='Nota de quantidade (antes de Rejeitado)')
    nota_item_pre_rejeicao = models.DecimalField(max_digits=4, decimal_places=2, blank=True, null=True, verbose_name='Nota do item com pesquisa (antes de Rejeitado)')
    nota_item_sem_pesquisa_pre_rejeicao = models.DecimalField(max_digits=4, decimal_places=2, blank=True, null=True, verbose_name='Nota do item sem pesquisa (antes de Rejeitado)')
    # --- Redesenho do relatório mensal, Fase 1 (07/10/2026): a trava deixa de ser "alerta de
    # duplicidade" e passa a ser real. `enviado_em` é gravado só pela ação de ENVIAR no panorama
    # (portal/relatorio.py), nunca pelo salvar-rascunho do formulário — o formulário em si não tem
    # botão de envio. `preenchido_por` é capturado de `request.user` ao salvar, nunca editável na tela.
    enviado_em = models.DateTimeField(blank=True, null=True, verbose_name='Enviado em', db_comment='Trava a edição pela ATI quando preenchido (exceto durante janela de complementação da CAMF). Vale para qualquer situacao_execucao.')
    preenchido_por = models.ForeignKey(User, models.PROTECT, blank=True, null=True, verbose_name='Preenchido por')
    dt_registro_sistema = models.DateTimeField(blank=True, null=True, verbose_name='Data de registro (origem)')
    dt_atualizacao_monitoramento = models.DateTimeField(blank=True, null=True, verbose_name='Data de atualização (monitoramento)')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    # --- Indicador de presença "Em preenchimento" (item 3b, desenho confirmado 27/10/2026): marcado
    # ao abrir a ficha (GET), atualizado por heartbeat JS a cada 2-3 min enquanto a aba fica aberta,
    # tratado como expirado (ninguém editando) depois de ~10 min sem heartbeat — não depende de
    # clicar em "Salvar". Vale pros dois lados (ATI em portal/relatorio.py, CAMF em
    # portal/revisao.py), mesma tabela.
    editando_por = models.ForeignKey(User, models.PROTECT, blank=True, null=True,
        related_name='registros_em_preenchimento', verbose_name='Em preenchimento por')
    editando_desde = models.DateTimeField(blank=True, null=True, verbose_name='Em preenchimento desde',
        db_comment='Último heartbeat — expira sozinho depois de ~10 min sem atualização; a aplicação decide quando tratar como expirado, não há limpeza automática no banco.')
    def __str__(self):
        return f'{self.origem} - {self.meta_padrao_monitoramento} - {self.periodo_avaliatorio} ({self.status})'

    @property
    def entrega_antecipada(self):
        """Concluída num mês ANTERIOR ao do vencimento da entrega (achado do João, 29/10/2026):
        a janela permite, mas a ATI é avisada e a CAMF vê a marca na revisão. A nota conta no
        trimestre do vencimento (`portal.revisao.filtro_do_trimestre`)."""
        return bool(self.situacao_execucao == 'concluida' and self.dt_prevista and self.periodo_avaliatorio
                    and str(self.dt_prevista)[:7] > self.periodo_avaliatorio)
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Monitoramento - Registro de entrega', 'Monitoramento - Registros de entrega'
        unique_together = (('id_externo', 'origem'),)
        ordering = ['-dt_entrega', 'origem', 'meta_padrao_monitoramento']

# Nota (2026-08-07): revisão técnica (fila REVISOES + log append-only HISTORICO_REVISOES do
# sistema do João) ainda não foi portada — é fluxo operacional (estado temporário + diff), não
# schema de dado permanente. Fica pra próxima sessão (Frente C), depois que `registro_entrega`
# estiver populado com dado real. Ver monitoramento.md.

# =============================================================================================
# Frente B (30/09/2026) — apoio do relatório mensal: evidências e vínculos do registro de entrega.
# São tabelas do MONITORAMENTO (camf.*), fora do contrato das ATIs. `atividade` já está importada
# no topo; `espaco_participativo` mora em `ati_acomp`, que importa `camf` — então a FK vai por
# STRING ('ati_acomp.espaco_participativo'), para não criar import circular.

TIPO_EVIDENCIA_CHOICES = [
    ('produto_principal', 'Produto principal'),
    ('criterio', 'Critério de qualidade'),
    ('relatorio', 'Relatório'),
    ('outro', 'Outro'),
    ('declaracao_sem_demanda', 'Declaração de sem demanda'),
]

# Limites do upload (item 12/13 do plano): recusa arquivo grande ou de formato inesperado ANTES de
# gravar. 40 MB (decisão do Paulo, 08/10/2026 — subiu de 25 MB) cobre PDF/planilha de prestação de
# contas com folga; a lista de extensões é a que a ATI de fato manda (documento, planilha, imagem
# escaneada).
TAMANHO_MAX_EVIDENCIA = 40 * 1024 * 1024
# .pptx entrou em 16/11/2026 (pedido do Paulo): a ATI manda apresentação de reunião como evidência.
EXTENSOES_EVIDENCIA = {'pdf', 'jpg', 'jpeg', 'png', 'doc', 'docx', 'xls', 'xlsx', 'pptx',
                       'csv', 'odt', 'ods', 'txt'}
# O texto que a ATI lê na tela e nas mensagens de erro — mantenha em dia com a lista acima.
FORMATOS_EVIDENCIA_TEXTO = 'PDF, imagem (JPG ou PNG), Word, Excel, PowerPoint (.pptx), CSV, TXT, ODT ou ODS'


def extensao_de(nome):
    """'Foto.JPEG' -> 'jpeg'; sem ponto (ou terminando em ponto) -> ''."""
    nome = nome or ''
    return nome.rsplit('.', 1)[-1].lower() if '.' in nome else ''


def descrever_tamanho(n_bytes):
    """5_400_000 -> '5,1 MB'. Para mensagem de erro: a pessoa compara com o limite em MB."""
    return f'{n_bytes / (1024 * 1024):.1f} MB'.replace('.', ',')


def validar_arquivo_evidencia(arquivo):
    """Mensagens escritas para a ATI entender sozinha (16/11/2026): dizem o formato/tamanho que
    veio e o que fazer, em vez de só "não aceita". O nome do arquivo é prefixado por quem chama."""
    from django.core.exceptions import ValidationError
    ext = extensao_de(arquivo.name)
    if not ext:
        raise ValidationError('o nome do arquivo não tem extensão (.pdf, .jpg…), então o sistema não '
                              'sabe que tipo de arquivo é. Renomeie incluindo a extensão.')
    if ext not in EXTENSOES_EVIDENCIA:
        dica = ''
        if ext == 'ppt':
            dica = ' Abra no PowerPoint e use "Salvar como" .pptx.'
        elif ext == 'zip':
            dica = ' Há um .zip dentro do .zip: descompacte o de dentro e envie os arquivos dele.'
        raise ValidationError(f'o formato .{ext} não é aceito.{dica}')
    if arquivo.size and arquivo.size > TAMANHO_MAX_EVIDENCIA:
        raise ValidationError(f'o arquivo tem {descrever_tamanho(arquivo.size)} e o limite é 40 MB '
                              'por arquivo. Comprima ou divida antes de enviar.')


def registro_entrega_evidencia_path(instance, filename):
    """`atis/monitoramento/<origem>/<periodo>/<meta>-<tipo>-<hash>.<ext>`. Usa um hash aleatório em
    vez do id da linha: o id ainda não existe quando o FileField grava o arquivo (é uma linha
    nova), e o hash evita colisão sem depender do pk. O nome não é adivinhável — mas quem protege é
    `portal/arquivos.py`, não o nome."""
    import uuid
    ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else 'bin'
    r = instance.registro_entrega
    origem = (r.origem or 'sem-origem').replace('/', '-')
    periodo = (r.periodo_avaliatorio or 'sem-periodo').replace('/', '-')
    return unidecode(f'atis/monitoramento/{origem}/{periodo}/'
                     f'{r.meta_padrao_monitoramento_id}-{instance.tipo}-{uuid.uuid4().hex}.{ext}').lower()


class registro_entrega_evidencia(models.Model):
    """Uma evidência anexada a um registro de entrega, SEGMENTADA por tipo/critério (item 11 do
    plano). Substitui o `link_url` do Drive (mantido como legado em `registro_entrega`). Quando
    `tipo='criterio'`, `criterio_qualidade_meta` diz qual critério esta evidência atende."""
    id = models.AutoField(primary_key=True)
    registro_entrega = models.ForeignKey(registro_entrega, models.CASCADE, verbose_name='Registro de entrega')
    tipo = models.CharField(max_length=25, choices=TIPO_EVIDENCIA_CHOICES, default='produto_principal', db_default='produto_principal', verbose_name='Tipo de documento')
    criterio_qualidade_meta = models.ForeignKey(criterio_qualidade_meta, models.PROTECT, blank=True, null=True, verbose_name='Critério de qualidade', db_comment='Só quando tipo=criterio: qual critério esta evidência atende.')
    arquivo = models.FileField(upload_to=registro_entrega_evidencia_path, validators=[validar_arquivo_evidencia], verbose_name='Arquivo')
    descricao = models.CharField(max_length=200, blank=True, null=True, verbose_name='Descrição')
    nome_original = models.CharField(
        max_length=255, blank=True, null=True, verbose_name='Nome original do arquivo',
        db_comment='Nome com que a ATI enviou o arquivo (o disco guarda outro, com hash — ver '
                   'registro_entrega_evidencia_path). Mostrado nas telas e usado no ZIP de backup. '
                   'Vazio nas evidências enviadas antes de 21/10/2026.')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)

    @property
    def nome_exibicao(self):
        """O nome que a ATI deu ao arquivo; nas evidências antigas, o nome do disco."""
        import os
        return self.nome_original or os.path.basename(self.arquivo.name)

    def __str__(self):
        return f'{self.registro_entrega_id} - {self.get_tipo_display()}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Monitoramento - Evidência', 'Monitoramento - Evidências'
        ordering = ['registro_entrega', 'tipo']


class registro_entrega_atividade(models.Model):
    """Atividades do plano de trabalho vinculadas a uma entrega (item 10 do plano). M:N — uma
    entrega de meta cobre uma ou mais atividades.

    `principal` marca a atividade principal da meta (uma por entrega), derivada do orçamento em
    `camf/catalogo_atividades.py` e gravada ao salvar; as demais são secundárias, escolhidas no
    formulário. O banco não impõe "uma principal por entrega" — é a aplicação que garante."""
    id = models.AutoField(primary_key=True)
    registro_entrega = models.ForeignKey(registro_entrega, models.CASCADE, verbose_name='Registro de entrega')
    atividade = models.ForeignKey(atividade, models.PROTECT, verbose_name='Atividade')
    principal = models.BooleanField(default=0, db_default=0, verbose_name='Atividade principal da meta')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.registro_entrega_id} - {self.atividade_id}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Monitoramento - Entrega × Atividade', 'Monitoramento - Entregas × Atividades'
        unique_together = (('registro_entrega', 'atividade'),)
        ordering = ['registro_entrega', 'atividade']


class registro_entrega_espaco(models.Model):
    """Espaços participativos vinculados a uma entrega — os "IDs de agenda" que o João quer cruzar
    (item 10 do plano). FK por string para não importar `ati_acomp` dentro de `camf`."""
    id = models.AutoField(primary_key=True)
    registro_entrega = models.ForeignKey(registro_entrega, models.CASCADE, verbose_name='Registro de entrega')
    espaco_participativo = models.ForeignKey('ati_acomp.espaco_participativo', models.PROTECT, verbose_name='Espaço participativo')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.registro_entrega_id} - {self.espaco_participativo_id}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Monitoramento - Entrega × Espaço participativo', 'Monitoramento - Entregas × Espaços participativos'
        unique_together = (('registro_entrega', 'espaco_participativo'),)
        ordering = ['registro_entrega', 'espaco_participativo']


TIPO_EVENTO_HISTORICO_CHOICES = [
    ('criado', 'Criado'),
    ('enviado', 'Enviado à CAMF'),
    ('revisao_rascunho', 'Rascunho de revisão salvo'),
    ('revisado', 'Devolvida pela CAMF'),
    ('resposta_acomp', 'CAMF respondeu acompanhamento'),
]


class registro_entrega_historico(models.Model):
    """Trilha de auditoria do relatório mensal — Fase 2 do Módulo de Revisão (08/10/2026, decisão
    do Paulo: opção B, uma tabela só para todos os eventos, e só os 3 marcos que importam —
    'editado' (cada salvar de rascunho) fica de fora por ora, de propósito, para não gerar uma
    linha a cada clique em "Salvar".

    IMUTÁVEL POR CONVENÇÃO: a aplicação só faz INSERT aqui, nunca UPDATE nem DELETE — não há
    trigger de banco impondo isso (seria mais peso do que o problema pede), é disciplina de código.
    `status_anterior`/`status_novo`/`comentario` só fazem sentido quando `tipo_evento='revisado'`;
    nos outros dois eventos ficam nulos, de propósito — o veredito é o único que muda `status`."""
    id = models.AutoField(primary_key=True)
    registro_entrega = models.ForeignKey(registro_entrega, models.CASCADE, verbose_name='Registro de entrega')
    tipo_evento = models.CharField(max_length=20, choices=TIPO_EVENTO_HISTORICO_CHOICES, verbose_name='Evento')
    usuario = models.ForeignKey(User, models.PROTECT, verbose_name='Usuário')
    status_anterior = models.CharField(max_length=25, blank=True, null=True, choices=STATUS_REGISTRO_ENTREGA_CHOICES, verbose_name='Status anterior')
    status_novo = models.CharField(max_length=25, blank=True, null=True, choices=STATUS_REGISTRO_ENTREGA_CHOICES, verbose_name='Status novo')
    comentario = models.TextField(blank=True, null=True, verbose_name='Comentário')
    dt_evento = models.DateTimeField(auto_now_add=True, verbose_name='Quando')
    def __str__(self):
        return f'{self.registro_entrega_id} - {self.get_tipo_evento_display()} - {self.dt_evento}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Monitoramento - Histórico da entrega', 'Monitoramento - Histórico das entregas'
        ordering = ['registro_entrega', 'dt_evento']


ORIGEM_EDICAO_CHOICES = [
    ('ati', 'ATI'),
    ('camf', 'CAMF'),
]


class registro_entrega_edicao(models.Model):
    """Trilha de auditoria por campo ("quem preencheu o quê" — item 3, desenho confirmado
    27/10/2026). Diferente de `registro_entrega_historico` (só marcos de status), esta tabela
    grava UMA LINHA POR CAMPO que mudou, a cada salvamento normal do formulário — sem botão por
    campo, sem autosave. Serve os dois lados (ATI e CAMF) na mesma tabela; `origem` é o que
    diferencia quem editou, não uma tabela separada por lado — mesma linha de raciocínio dos
    campos `editando_por`/`editando_desde` em `registro_entrega` (item 3b).

    Regra de visibilidade (aplicação, não banco): a ATI não pode ver linhas `origem='camf'`
    enquanto a revisão daquele ciclo ainda for rascunho (mesma régua de `_oculta_status_da_ati`/
    `_devolvida`) — a CAMF não tem equivalente, já vê a ficha da ATI inteira assim que enviada.

    `valor_anterior`/`valor_novo` guardam a representação em texto do valor (serve pra campo de
    texto, data, decimal ou escolha, sem precisar de uma coluna tipada por tipo de campo)."""
    id = models.AutoField(primary_key=True)
    registro_entrega = models.ForeignKey(registro_entrega, models.CASCADE, verbose_name='Registro de entrega')
    usuario = models.ForeignKey(User, models.PROTECT, verbose_name='Usuário')
    campo = models.CharField(max_length=50, verbose_name='Campo alterado')
    valor_anterior = models.TextField(blank=True, null=True, verbose_name='Valor anterior')
    valor_novo = models.TextField(blank=True, null=True, verbose_name='Valor novo')
    origem = models.CharField(max_length=4, choices=ORIGEM_EDICAO_CHOICES, verbose_name='Origem')
    dt_edicao = models.DateTimeField(auto_now_add=True, verbose_name='Quando')
    def __str__(self):
        return f'{self.registro_entrega_id} - {self.campo} ({self.origem}) - {self.dt_edicao}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Monitoramento - Edição de campo', 'Monitoramento - Edições de campo'
        ordering = ['registro_entrega', 'dt_edicao']


class registro_entrega_campo_em_edicao(models.Model):
    """Bloqueio de UM campo de texto da ficha enquanto alguém digita nele (decisão do Paulo,
    05/11/2026 — ver `demandas.md` da raiz, "duas pessoas na mesma ficha").

    Antes, duas pessoas na mesma ficha apagavam o texto uma da outra: o salvamento automático
    mandava os 7 campos de texto juntos, do jeito que estavam na tela de quem digitou. Agora quem
    clica num campo fica com ele; para os outros o campo fica cinza com "Usuário X está editando
    esse campo", e cada pessoa salva só o campo que digitou.

    Uma linha por campo bloqueado, apagada ao liberar. Sem renovação por `SEGUNDOS_TRAVA`
    (`portal/edicao_campo.py`), a linha vale como livre — cobre aba fechada e internet caída; a
    tela para de renovar depois de 1 minuto sem digitar. Mora no banco, e não em memória, porque o
    gunicorn roda vários processos e a memória de um não é vista pelos outros.

    Não é a trilha de auditoria (essa continua em `registro_entrega_edicao`) nem o aviso de
    presença da ficha inteira (`registro_entrega.editando_por`, item 3b)."""
    id = models.AutoField(primary_key=True)
    registro_entrega = models.ForeignKey(registro_entrega, models.CASCADE, verbose_name='Registro de entrega')
    campo = models.CharField(max_length=50, verbose_name='Campo')
    usuario = models.ForeignKey(User, models.CASCADE, related_name='+', verbose_name='Quem está editando')
    desde = models.DateTimeField(verbose_name='Desde')
    renovado_em = models.DateTimeField(verbose_name='Última renovação',
                                       db_comment='Sem renovação recente, o bloqueio vale como livre (aba fechada, internet caída, 1 min sem digitar).')
    def __str__(self):
        return f'{self.registro_entrega_id} - {self.campo} - {self.usuario}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Monitoramento - Campo em edição', 'Monitoramento - Campos em edição'
        unique_together = (('registro_entrega', 'campo'),)
        ordering = ['registro_entrega', 'campo']


class registro_entrega_criterio_revisao(models.Model):
    """Fase 5, item B (per-critério, 17/10/2026) — a CAMF pode aceitar/recusar um critério de
    qualidade específico mesmo que a ATI tenha anexado evidência pra ele (ex.: evidência não
    convincente). `aceito=False` tira o critério da contagem de `nota_qualidade` nesta revisão,
    recalculando a nota ao vivo na Avaliação da Meta — sem alterar `registro_entrega.nota_*`
    (que continua sendo a autodeclaração da ATI até a meta ser de fato devolvida; a ATI só vê o
    resultado desta revisão — status e nota — depois da devolução, nunca antes, confirmado
    19/10/2026). Comentário por item mora em `registro_entrega_comentario_item`, abaixo."""
    id = models.AutoField(primary_key=True)
    registro_entrega = models.ForeignKey(registro_entrega, models.CASCADE, verbose_name='Registro de entrega')
    criterio_qualidade_meta = models.ForeignKey(criterio_qualidade_meta, models.PROTECT, verbose_name='Critério de qualidade')
    aceito = models.BooleanField(verbose_name='Aceito pela CAMF', db_comment='False = CAMF recusa este critério mesmo com evidência anexada pela ATI — sai da contagem de nota_qualidade desta revisão.')
    usuario = models.ForeignKey(User, models.PROTECT, verbose_name='Decidido por')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.registro_entrega_id} - {self.criterio_qualidade_meta} - {"aceito" if self.aceito else "recusado"}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Monitoramento - Revisão de critério', 'Monitoramento - Revisões de critério'
        unique_together = (('registro_entrega', 'criterio_qualidade_meta'),)
        ordering = ['registro_entrega', 'criterio_qualidade_meta']


class registro_entrega_comentario_item(models.Model):
    """Fase 5, item B (comentário por item, 19/10/2026) — a CAMF aponta um comentário pra um item
    ESPECÍFICO (o produto principal, ou um critério de qualidade em particular), não só o
    `comentario` geral da meta inteira. Pode existir mesmo quando a ATI não anexou nada pro item
    (daí não dar pra pendurar em `registro_entrega_evidencia`) — tabela própria, pequena.
    Visibilidade (Fase 5, "Pontos em aberto"): só aparece pra ATI depois que a meta for de fato
    DEVOLVIDA (mesma régua do status — `portal.revisao._oculta_status_da_ati`), nunca antes;
    na tela da ATI, cada comentário aparece junto do slot correspondente em "Entrega e
    Evidências", não num bloco solto (`relatorio_form.html`)."""
    id = models.AutoField(primary_key=True)
    registro_entrega = models.ForeignKey(registro_entrega, models.CASCADE, verbose_name='Registro de entrega')
    tipo = models.CharField(max_length=25, choices=[
        ('produto_principal', 'Produto principal'), ('criterio', 'Critério de qualidade'),
        ('prazo', 'Data de entrega'), ('quantidade', 'Quantidade aplicada')], verbose_name='Tipo do item')
    criterio_qualidade_meta = models.ForeignKey(criterio_qualidade_meta, models.PROTECT, blank=True, null=True, verbose_name='Critério de qualidade', db_comment='Só quando tipo=criterio: qual critério este comentário aponta.')
    comentario = models.TextField(verbose_name='Comentário')
    usuario = models.ForeignKey(User, models.PROTECT, verbose_name='Escrito por')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.registro_entrega_id} - {self.get_tipo_display()}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Monitoramento - Comentário por item', 'Monitoramento - Comentários por item'
        unique_together = (('registro_entrega', 'tipo', 'criterio_qualidade_meta'),)
        ordering = ['registro_entrega', 'tipo', 'criterio_qualidade_meta']


class meta_nao_entregue_desconsiderada(models.Model):
    """Fase 6, item F (16-17/10/2026) — a CAMF pode desconsiderar do cálculo do trimestre uma meta
    que virou "Não Entregue" (nota 0 sintética, `_metas_nao_entregues` em `portal/revisao.py`) —
    mecanismo manual já existente no sistema legado, pra evitar que um peso alto distorça a nota
    do trimestre inteiro quando a CAMF julgar a ausência justificável. Linha SINTÉTICA por
    natureza (meta, região, período) — não tem `registro_entrega` por trás (nada foi enviado),
    por isso a tabela própria em vez de um campo no registro. Efeito: a meta sai INTEIRAMENTE do
    cálculo (nem o peso entra no denominador), não só o 0 é "perdoado".

    03/11/2026 (decisão do João): vale para QUALQUER linha do trimestre, inclusive ficha concluída
    (a ficha e a revisão ficam como estão, só saem da nota). Nasce como rascunho
    (`confirmada_em` vazio, conta normalmente) e só vale depois de confirmada — no Consolidado, ou
    ao devolver a revisão da ficha à ATI. A chave continua (meta, região, mês da entrega): numa
    meta mensal, vale só para a entrega daquele mês."""
    id = models.AutoField(primary_key=True)
    meta_padrao_monitoramento = models.ForeignKey(meta_padrao_monitoramento, models.PROTECT, verbose_name='Meta padrão')
    regiao = models.ForeignKey(regiao, models.PROTECT, verbose_name='Região')
    periodo_avaliatorio = models.CharField(max_length=30, verbose_name='Período avaliatório (original da obrigação)')
    registro_entrega = models.ForeignKey('registro_entrega', models.SET_NULL, null=True, blank=True,
                                         verbose_name='Ficha (quando houver)')
    justificativa = models.TextField(verbose_name='Justificativa')
    usuario = models.ForeignKey(User, models.PROTECT, verbose_name='Decidido por')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    confirmada_em = models.DateTimeField(null=True, blank=True, verbose_name='Confirmada em (vazio = rascunho)')
    confirmada_por = models.ForeignKey(User, models.PROTECT, null=True, blank=True, related_name='+',
                                       verbose_name='Confirmada por')
    def __str__(self):
        return f'{self.meta_padrao_monitoramento} - {self.regiao} - {self.periodo_avaliatorio} (desconsiderada)'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Monitoramento - Meta desconsiderada da nota', 'Monitoramento - Metas desconsideradas da nota'
        unique_together = (('meta_padrao_monitoramento', 'regiao', 'periodo_avaliatorio'),)
        ordering = ['-dt_criacao']


class nota_pesquisa_satisfacao(models.Model):
    """Nota da Pesquisa de Satisfação (item 11, 27/10/2026) — implementação manual: a pesquisa em
    si não tem mecanismo estruturado no sistema, só a nota (0 a 10) que a CAMF digita depois de
    apurá-la por fora. Contribui com peso 0,15 na "Nota Final com Pesquisa de Satisfação" do
    Consolidado Trimestral — `camf.monitoramento_regras.pesos()` já reserva esses 0,15 em
    `nota_item` (teto 8,5); a nota final completa = `resultado` ponderado do trimestre + média da
    pesquisa × 0,15.

    29/10/2026 (pedido do João, como no mockup do Consolidado): uma nota POR MÊS do trimestre (o
    mês da aba da planilha da pesquisa), não uma nota do trimestre. A média do trimestre é calculada
    só com os meses que têm nota — `nota` vazia = mês sem respostas, fora da média
    (`portal.revisao._nota_pesquisa_do_trimestre`). `respostas_validas` é só informativo, para a
    memória de cálculo. Chave: região × Plano de Trabalho (`tipo_plano`) × mês — a mesma
    granularidade que o Consolidado usa pra agrupar."""
    id = models.AutoField(primary_key=True)
    regiao = models.ForeignKey(regiao, models.PROTECT, verbose_name='Região')
    tipo_plano = models.CharField(max_length=25, choices=TIPO_PLANO_CHOICES, verbose_name='Plano de Trabalho')
    mes = models.CharField(max_length=7, verbose_name='Mês',
        db_comment='"AAAA-MM", um mês do trimestre — o mês da aba da planilha da pesquisa. O trimestre sai do calendário do grupo da região.')
    nota = models.DecimalField(max_digits=4, decimal_places=2, blank=True, null=True,
                               verbose_name='Nota da Pesquisa de Satisfação (0 a 10)',
                               db_comment='Vazia = mês sem respostas: fica fora da média do trimestre.')
    respostas_validas = models.PositiveIntegerField(blank=True, null=True, verbose_name='Respostas válidas',
        db_comment='Só informativo, para a memória de cálculo do Consolidado.')
    usuario = models.ForeignKey(User, models.PROTECT, verbose_name='Preenchido por')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.regiao} - {self.get_tipo_plano_display()} - {self.mes}: {self.nota}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Monitoramento - Nota da Pesquisa de Satisfação', 'Monitoramento - Notas da Pesquisa de Satisfação'
        unique_together = (('regiao', 'tipo_plano', 'mes'),)
        ordering = ['regiao', 'mes', 'tipo_plano']


ORIGEM_AVISO_CHOICES = [
    ('envio', 'No envio'),
    ('conferencia', 'Conferência entre tabelas'),
]


class aviso_envio(models.Model):
    """Aviso que deixamos passar no envio de dados de uma ATI — para o analista da CAMF ver na tela
    "Preenchimento das ATIs" (pedido do Paulo, 21/10/2026; demandas.md, item J).

    Duas origens:
    - `envio`: registrado na hora em que o envio gravou com aviso (fora de época, data futura...) —
      guarda quem enviou e quando;
    - `conferencia`: recalculado sempre que a tela abre (`portal/avisos.py`), para o que depende de
      somar tabelas (orçamento das atividades × rubrica, horas planejadas × carga). Pega o que já
      estava no banco antes das regras e some sozinho quando a ATI corrige. `referencia` identifica
      o grupo (plano/rubrica/mês, funcionário/mês) para não duplicar.

    O analista marca como visto (`visto_por`/`dt_visto`) e o aviso sai da contagem — decisão do
    Paulo. Tabela da CAMF: as ATIs não populam nem enxergam."""
    id = models.AutoField(primary_key=True)
    instituicao = models.ForeignKey(instituicao, models.PROTECT, verbose_name='ATI')
    tabela = models.CharField(max_length=50, verbose_name='Tabela', db_comment='Slug de portal/tabelas.py (ex.: timesheet).')
    origem = models.CharField(max_length=12, choices=ORIGEM_AVISO_CHOICES, verbose_name='Origem')
    chave = models.CharField(max_length=60, verbose_name='Regra', db_comment='Chave da regra em portal/regras_tabelas.py.')
    referencia = models.CharField(max_length=200, blank=True, null=True, verbose_name='Referência',
                                  db_comment='Só na conferência: identifica o grupo, para recalcular sem duplicar.')
    mensagem = models.TextField(verbose_name='Aviso')
    linhas = models.CharField(max_length=500, blank=True, null=True, verbose_name='Linhas do envio')
    enviado_por = models.ForeignKey(User, models.SET_NULL, blank=True, null=True, related_name='avisos_enviados',
                                    verbose_name='Enviado por')
    visto_por = models.ForeignKey(User, models.SET_NULL, blank=True, null=True, related_name='avisos_vistos',
                                  verbose_name='Visto por')
    dt_visto = models.DateTimeField(blank=True, null=True, verbose_name='Visto em')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.instituicao} - {self.tabela} - {self.chave}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Aviso de envio', 'Avisos de envio'
        ordering = ['-dt_criacao']
        indexes = [models.Index(fields=['instituicao', 'visto_por'])]
