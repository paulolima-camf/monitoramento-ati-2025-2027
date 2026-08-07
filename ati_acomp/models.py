from ati_camf.models import *
from ati_orc.models import *
from camf.models import comunidade, grupo_social

######################################
FINALIDADE_CONTA_CHOICES = [
    ('operacional', 'Operacional'),
    ('fundo_reserva', 'Fundo de reserva'),
    ('reserva_trabalhista', 'Reserva trabalhista'),
]

class conta_bancaria(models.Model):
    id = models.AutoField(primary_key=True)
    plano = models.ForeignKey(plano, models.DO_NOTHING, verbose_name='Plano')
    finalidade = models.CharField(max_length=25, choices=FINALIDADE_CONTA_CHOICES, default='operacional', db_default='operacional', verbose_name='Finalidade')
    saldo_inicial_extrato = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Saldo inicial')
    nome = models.CharField(unique=True, max_length=50)
    dt_abertura = models.DateField(null=True, blank=True, verbose_name='Data abertura')
    dt_encerramento = models.DateField(null=True, blank=True, verbose_name='Data encerramento')
    nome_diretorio = models.CharField(unique=True, max_length=25)
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        if self.dt_encerramento is None:
            situacao = ''
        else:
            situacao = ' - Encerrada'
        return f'{self.plano} - {self.nome} ({self.nome_diretorio}){situacao}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Conta bancária', 'Contas bancárias'
        ordering = ['nome']

def conta_bancaria_comprovante(instance, filename):
    return unidecode(f'atis/bancos/{instance.conta_bancaria.nome_diretorio}/extrato/{instance.competencia[:4]}/{instance.competencia} - {instance.conta_bancaria.nome_diretorio} - {instance.tipo_documento_conta_bancaria.nome_diretorio}.{filename.split(".")[-1]}').lower()
class conta_bancaria_documento(models.Model):
    id = models.AutoField(primary_key=True)
    conta_bancaria = models.ForeignKey(conta_bancaria, models.DO_NOTHING, verbose_name='Conta')
    tipo_documento_conta_bancaria = models.ForeignKey(tipo_documento_conta_bancaria, models.DO_NOTHING, verbose_name='Tipo')
    competencia = models.CharField(max_length=6, choices=competencias, default=datetime.now().strftime('%Y%m'), verbose_name='Competência (AAAAMM)')
    indica_movimento = models.BooleanField(default=1, db_default=1, verbose_name='Teve movimento')
    arquivo_xls = models.FileField(upload_to=conta_bancaria_comprovante, blank=True, null=True, validators=[FileExtensionValidator(allowed_extensions=['xls', 'xlsx'])], verbose_name='Arquivo XLS-XLSX')
    arquivo_pdf = models.FileField(upload_to=conta_bancaria_comprovante, blank=True, null=True, validators=[FileExtensionValidator(allowed_extensions=['pdf'])], verbose_name='Arquivo PDF')
    arquivo_csv = models.FileField(upload_to=conta_bancaria_comprovante, blank=True, null=True, validators=[FileExtensionValidator(allowed_extensions=['csv'])], verbose_name='Arquivo CSV')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.competencia} - {self.conta_bancaria} - {self.tipo_documento_conta_bancaria.nome}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Contas bancárias - Documento', 'Contas bancárias - Documentos'
        unique_together = (('tipo_documento_conta_bancaria', 'conta_bancaria', 'competencia'),)
        ordering = ['-competencia', 'conta_bancaria', 'tipo_documento_conta_bancaria']

class conta_bancaria_extrato(models.Model):
    id = models.AutoField(primary_key=True)
    conta_bancaria = models.ForeignKey(conta_bancaria, models.DO_NOTHING, verbose_name='Conta')
    dt_lancamento = models.DateField(verbose_name='Data')
    indica_dispendio = models.BooleanField(default=1, db_default=1, verbose_name='É dispêndio')
    documento = models.CharField(null=True, blank=True, max_length=50, verbose_name='Documento')
    descricao = models.CharField(null=True, blank=True, max_length=100, verbose_name='Descrição')
    valor_lancamento = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Valor')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.conta_bancaria} - {self.dt_lancamento} - {self.descricao} - {self.valor_lancamento}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Contas bancárias - Lançamento', 'Contas bancárias - Lançamentos'
        ordering = ['conta_bancaria', '-dt_lancamento', 'indica_dispendio', '-valor_lancamento', 'documento', 'descricao']

class fornecedor(models.Model):
    id = models.AutoField(primary_key=True)
    instituicao = models.ForeignKey(instituicao, models.DO_NOTHING, verbose_name='Instituição')
    cnpj = models.BigIntegerField(verbose_name='CNPJ ou CPF (somente números)')
    nome = models.CharField(max_length=100)
    endereco = models.CharField(max_length=200, blank=True, null=True, verbose_name='Endereço completo')
    cidade = models.CharField(max_length=100, verbose_name='Cidade')
    sigla_estado = models.CharField(max_length=2, choices=estados, verbose_name='Estado')
    cep = models.IntegerField(verbose_name='CEP (somente números)')
    observacao = models.TextField(blank=True, null=True, verbose_name='Obervação')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.nome} ({self.cnpj})'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Fornecedor', 'Fornecedores'
        unique_together = (('instituicao', 'cnpj'),)
        ordering = ['nome']

class funcionario_pagamento(models.Model):
    id = models.AutoField(primary_key=True)
    funcionario = models.ForeignKey(funcionario, models.DO_NOTHING, verbose_name='Funcionário')
    ano = models.SmallIntegerField(verbose_name='Ano')
    mes = models.SmallIntegerField(verbose_name='Mês')
    indica_apropriacao_atividade = models.BooleanField(default=1, db_default=1, verbose_name='Valor será alocado atividade')
    total_proventos_bruto = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_default=0, verbose_name='Total proventos bruto')
    beneficios_empregado = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_default=0, verbose_name='Benefícios empregado')
    encargos_patronal = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_default=0, verbose_name='Encargos patronal')
    n13_proporcional_bruto_com_encargos = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_default=0, verbose_name='13o proporcional bruto com encargos')
    n_1_3_ferias_proporcional_bruto_com_encargos = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_default=0, verbose_name='1/3 férias proporcional bruto com encargos')
    aviso_previo_proporcional_bruto_com_encargos = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_default=0, verbose_name='Aviso prévio proporcional bruto com encargos')
    total_custo_rh = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_default=0, verbose_name='Total custo RH')
    outros_descontos_empregado = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_default=0, verbose_name='Outros descontos empregado')
    valor_total_rescisao = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_default=0, verbose_name='Valor total rescisão')
    valor_total_pago_13 = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_default=0, verbose_name='Valor total pago 13')
    valor_total_pago_ferias = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_default=0, verbose_name='Valor total pago férias')
    valor_total_pago_rescisao = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_default=0, verbose_name='Valor total pago rescisão')
    valor_total_pago = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_default=0, verbose_name='Valor total pago')
    valor_usado_saldo_anterior_13 = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_default=0, verbose_name='Valor usado saldo anterior 13')
    valor_usado_saldo_anterior_ferias = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_default=0, verbose_name='Valor usado saldo anterior férias')
    valor_usado_saldo_anterior_rescisao = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_default=0, verbose_name='Valor usado saldo anterior rescisão')
    valor_usado_saldo_anterior_total = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_default=0, verbose_name='Valor usado saldo anterior total')
    observacao = models.TextField(blank=True, null=True, verbose_name='Observação')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.funcionario.identificador}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Funcionários - Pagamento', 'Funcionários - Pagamentos'
        ordering = ['funcionario', 'ano', 'mes']
        unique_together = (('funcionario', 'ano' , 'mes'),)

class funcionario_pagamento_detalhe(models.Model):
    id = models.AutoField(primary_key=True)
    funcionario = models.ForeignKey(funcionario, models.DO_NOTHING, verbose_name='Funcionário')
    ano = models.SmallIntegerField(verbose_name='Ano')
    mes = models.SmallIntegerField(verbose_name='Mês')
    total_proventos_bruto = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_default=0, verbose_name='Total proventos bruto')
    beneficios_empregado = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_default=0, verbose_name='Benefícios empregado')
    encargos_patronal = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_default=0, verbose_name='Encargos patronal')
    n13_proporcional_bruto_com_encargos = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_default=0, verbose_name='13o proporcional bruto com encargos')
    n_1_3_ferias_proporcional_bruto_com_encargos = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_default=0, verbose_name='1/3 férias proporcional bruto com encargos')
    aviso_previo_proporcional_bruto_com_encargos = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_default=0, verbose_name='Aviso prévio proporcional bruto com encargos')
    total_custo_rh = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_default=0, verbose_name='Total custo RH')
    valor_total_rescisao = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_default=0, verbose_name='Valor total rescisão')
    outros_descontos_empregado = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_default=0, verbose_name='Outros descontos empregado')
    indica_apropriacao_atividade = models.BooleanField(default=1, db_default=1, verbose_name='Valor total será alocado atividade')
    salario_base_bruto = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Salário base bruto')
    gratificacao_comissao_bruto = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Gratificação ou comissão bruto')
    outros_proventos_bruto = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Outros proventos bruto')
    inss_empregado = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='INSS empregado')
    irrf = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='IRRF')
    plano_odontologico_empregado = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Plano odontológico empregado')
    plano_saude_empregado = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Plano saúde empregado')
    seguro_vida_empregado = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Seguro vida empregado')
    vale_alimentacao_empregado = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Vale alimentação empregado')
    vale_transporte_empregado = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Vale transporte empregado')
    total_proventos_liquido = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Total proventos liquido')
    plano_odontologico_empresa = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Plano odontológico empresa')
    plano_saude_empresa = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Plano saúde empresa')
    seguro_vida_empresa = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Seguro vida empresa')
    vale_alimentacao_empresa = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Vale alimentação empresa')
    vale_transporte_empresa = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Vale transporte empresa')
    outros_descontos_empresa = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Outros descontos empresa')
    inss_patronal = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='INSS patronal')
    inss_terceiros = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='INSS terceiros')
    inss_rat = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='INSS rat')
    fgts = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='FGTS')
    multa_fgts = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Multa FGTS')
    pis_folha = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='PIS folha')
    total_proventos_salario = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Total proventos salário')
    n13_salario_bruto_com_encargos = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='13 salário bruto com encargos')
    n_1_3_ferias_bruto_com_encargos = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='1/3 férias bruto com encargos')
    aviso_previo_proporcional = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Aviso prévio proporcional')
    aviso_previo_bruto_com_encargos = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Aviso prévio bruto com encargos')
    observacao = models.TextField(blank=True, null=True, verbose_name='Observação')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.funcionario.identificador}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Funcionários - Pagamento detalhado', 'Funcionários - Pagamentos detalhados'
        ordering = ['funcionario', 'ano', 'mes']
        unique_together = (('funcionario', 'ano' , 'mes'),)

class funcionario_cargo(models.Model):
    id = models.AutoField(primary_key=True)
    funcionario = models.ForeignKey(funcionario, models.DO_NOTHING, verbose_name='Funcionário')
    ano = models.SmallIntegerField(verbose_name='Ano')
    mes = models.SmallIntegerField(verbose_name='Mês')
    carga_horaria = models.IntegerField(verbose_name='Carga horária')
    cargo = models.CharField(max_length=100, verbose_name='Cargo')
    indica_chefia = models.BooleanField(default=0, db_default=0, verbose_name='Coordena pessoas')
    cargo_padrao = models.ForeignKey(cargo_padrao, models.DO_NOTHING, verbose_name='Cargo padrão')
    cbo = models.ForeignKey(cbo, models.DO_NOTHING, verbose_name='CBO')
    perc_atuacao_acordo = models.DecimalField(max_digits=10, decimal_places=2, verbose_name='% atuação no acordo')
    departamento = models.CharField(max_length=100, blank=True, null=True, verbose_name='Departamento')
    equipe = models.CharField(max_length=100, blank=True, null=True, verbose_name='Equipe')
    classificacao_rh = models.ForeignKey(classificacao_rh, models.DO_NOTHING, verbose_name='Classificação')
    observacao = models.TextField(blank=True, null=True, verbose_name='Observação')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.funcionario.identificador}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Funcionários - Cargo', 'Funcionários - Cargo'
        ordering = ['funcionario', 'ano', 'mes']
        unique_together = (('funcionario', 'ano' , 'mes'),)

class lancamento(models.Model):
    id = models.AutoField(primary_key=True)
    conta_bancaria = models.ForeignKey(conta_bancaria, models.DO_NOTHING, verbose_name='Conta bancária')
    descricao = models.CharField(max_length=150, verbose_name='Descrição')
    dt_lancamento = models.DateField(blank=True, null=True, verbose_name='Pago em')
    competencia = models.CharField(max_length=6, choices=competencias, default=datetime.now().strftime('%Y%m'), verbose_name='Competência')
    fornecedor = models.ForeignKey(fornecedor, models.DO_NOTHING, verbose_name='Fornecedor')
    num_documento = models.CharField(max_length=100, verbose_name='Número documento fiscal')
    valor_lancamento = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Valor principal')
    indica_dispendio = models.BooleanField(default=1, db_default=1, verbose_name='É dispêndio')
    observacao = models.TextField(blank=True, null=True, verbose_name='Observação')
    rubrica_ati = models.CharField(max_length=100, verbose_name='Rubrica ATI')
    rubrica_padrao = models.ForeignKey(rubrica_padrao, models.DO_NOTHING, null=True, blank=True, verbose_name='Rubrica padrão')
    atividade = models.ForeignKey(atividade, models.DO_NOTHING, verbose_name='Atividade')
    valor_atividade = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Valor atividade')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.dt_lancamento} - {self.competencia} ({self.id}) - {self.valor_lancamento} - {self.descricao} ({self.fornecedor} - {self.num_documento} - {self.conta_bancaria})'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Lançamento por atividade', 'Lançamentos por atividade'
        unique_together = (('conta_bancaria', 'dt_lancamento', 'fornecedor', 'num_documento', 'valor_lancamento', 'competencia', 'indica_dispendio', 'atividade', 'descricao'),)
        ordering = ['-dt_lancamento', '-valor_lancamento']

class timesheet(models.Model):
    id = models.AutoField(primary_key=True)
    funcionario = models.ForeignKey(funcionario, models.DO_NOTHING, verbose_name='Funcionário')
    atividade = models.ForeignKey(atividade, models.DO_NOTHING, verbose_name='Atividade')
    produto_padrao = models.ForeignKey(produto_padrao, models.DO_NOTHING, verbose_name='Produto')
    dt_timesheet = models.DateField(verbose_name='Data')
    horas_realizadas = models.DecimalField(max_digits=5, decimal_places=2, verbose_name='Horas realizadas')
    indica_rateio_padrao = models.BooleanField(default=1, db_default=1, verbose_name='Indica rateio padrão')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.dt_timesheet} - {self.funcionario} - {self.produto_padrao} ({self.atividade})'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Timesheet', 'Timesheets'
        unique_together = (('funcionario', 'dt_timesheet', 'atividade', 'produto_padrao'),)
        ordering = ['-dt_timesheet', 'funcionario', 'atividade']
    # Nota (2026-08-06): timesheet deixou de ser opcional neste ciclo — pedido formal da CAMF
    # (ver CLAUDE.md, seção "Contexto operacional"). Não modelamos obrigatoriedade no schema
    # (isso é regra de processo/cobrança, não de integridade de dados), mas fica registrado aqui.

class detalhe_atividade_comunidade(models.Model):
    id = models.AutoField(primary_key=True)
    detalhe_atividade = models.ForeignKey(detalhe_atividade, models.DO_NOTHING, verbose_name='Detalhe da atividade')
    comunidade = models.ForeignKey(comunidade, models.DO_NOTHING, verbose_name='Comunidade')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.detalhe_atividade} - {self.comunidade})'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Detalhe atividade - comunidade', 'Detalhes das atividades - comunidades'
        unique_together = (('detalhe_atividade', 'comunidade'),)
        ordering = ['detalhe_atividade', 'comunidade']

class detalhe_atividade_grupo_social(models.Model):
    id = models.AutoField(primary_key=True)
    detalhe_atividade = models.ForeignKey(detalhe_atividade, models.DO_NOTHING, verbose_name='Detalhe da atividade')
    grupo_social = models.ForeignKey(grupo_social, models.DO_NOTHING, verbose_name='Associação, grupo ou coletividade')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.detalhe_atividade} - {self.grupo_social})'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Detalhe atividade - Associação, grupo ou coletividade', 'Detalhes das atividades - Associações, grupos ou coletividades'
        unique_together = (('detalhe_atividade', 'grupo_social'),)
        ordering = ['detalhe_atividade', 'grupo_social']

# Nota (2026-08-06): atividade202301 / lancamento202301 / atividade_ati202301 do projeto de
# referência (padrão de versionamento por sufixo de ciclo) foram cortados de propósito — eram
# específicos de um ciclo anterior e não fazem sentido nesse projeto novo, que já nasce escopado
# ao ciclo 2025-2027 (aval do Poeri, ver CLAUDE.md "Opinião sobre banco novo vs. mesmo banco").
