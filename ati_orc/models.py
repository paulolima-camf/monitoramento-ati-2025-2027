from ati_camf.models import *

######################################
class meta(models.Model):
    """Meta mínima da Fase 1 — escopada direto ao plano (sem comparação entre ATIs ainda,
    ver demandas.md Decisão 2 item 4 / Q8, Q12 do /grill-me). Enriquecimento (peso, critérios,
    fonte de dados) fica pra Fase 4 (monitoramento)."""
    id = models.AutoField(primary_key=True)
    plano = models.ForeignKey(plano, models.PROTECT, verbose_name='Plano')
    codigo_local = models.CharField(max_length=10, verbose_name='Código (conforme numerado no plano da ATI)')
    descricao = models.CharField(max_length=1000, verbose_name='Descrição')
    observacao = models.TextField(blank=True, null=True, verbose_name='Observação')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.plano} - {self.codigo_local} - {self.descricao}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Meta', 'Metas'
        unique_together = (('plano', 'codigo_local'),)
        ordering = ['plano', 'codigo_local']

# ANEXO_CHOICES removido em 2026-08-14 junto com o campo `atividade.anexo` (decisão P3, reunião
# 13/08 — o Carlos estava presente e não objetou). Ver a nota no fim desta classe.

class atividade(models.Model):
    id = models.AutoField(primary_key=True)
    plano = models.ForeignKey(plano, models.PROTECT, verbose_name='Plano')
    meta = models.ForeignKey(meta, models.PROTECT, verbose_name='Meta', db_comment='Regra da Josi (2026-08-06): uma atividade pertence a uma única meta — necessário pro rollup de custo por meta.')
    regiao = models.ForeignKey(regiao, models.PROTECT, blank=True, null=True, verbose_name='Região', db_comment='Adicionado em 2026-08-09 a pedido do usuário. Desde 2026-09-15 o PLANO também tem região (o Guaicuy virou 4 planos, um por tipo × região), então este campo passou a ser redundante quando o plano tem região — mantido por decisão do Paulo, e o clean() recusa contradição entre os dois.')
    codigo = models.CharField(max_length=15, blank=True, null=True, verbose_name='Código')
    dt_inicio = models.DateField(verbose_name='Data início')
    dt_fim = models.DateField(verbose_name='Data fim')
    # 700 (não 1000 como em meta.descricao): esta coluna entra na chave única (plano, descricao), e
    # um índice sobre varchar(1000) em utf8mb4 estoura o limite de 3072 bytes do InnoDB. 700 cobre
    # com folga o maior texto real visto (588) e ainda cabe no índice composto.
    descricao = models.CharField(max_length=700, verbose_name='Descrição', db_comment='unique=True global removido em 2026-08-12: era redundante com unique_together (plano, descricao) e impedia duas ATIs de terem atividades com o mesmo nome — "Gestão", "Comunicação" etc. são nomes que toda ATI usa. Bateu de verdade na importação da NACAB (MF00/MG00 se repetem entre os dois planos dela).')
    descricao_metodologica = models.TextField(blank=True, null=True, verbose_name='Descrição metodológica')
    situacao_atividade = models.ForeignKey(situacao_atividade, models.PROTECT, verbose_name='Situação')
    classificacao_atividade = models.ForeignKey(classificacao_atividade, models.PROTECT, verbose_name='Classificação')
    # Os dois `indica_ausencia_*` PODERIAM ser derivados de `produto_atividade` /
    # `indicador_atividade` — se não há linha lá, não há produto. Ficam de propósito, porque
    # "declaro que esta atividade não gera produto" é diferente de "ainda não preenchi", e é essa
    # diferença que permite à CAMF cobrar quem esqueceu sem cobrar quem já respondeu.
    #
    # O risco de manter os dois é a contradição — marcar "não gera produto" E cadastrar produtos.
    # É o que o `clean()` abaixo impede. Decisão do Paulo, 25/08/2026 (auditoria de campos).
    indica_ausencia_produto = models.BooleanField(default=0, db_default=0, verbose_name='Não gera produto')
    indica_ausencia_indicador = models.BooleanField(default=0, db_default=0, blank=True, null=True, verbose_name='Não possui indicador')
    observacao = models.TextField(blank=True, null=True, verbose_name='Observação')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)

    def clean(self):
        """Não deixa a declaração de ausência contradizer o que está cadastrado.

        Sem isto, marcar "não gera produto" e ter três produtos vinculados grava sem reclamar —
        e aí um relatório de "atividades sem produto" mente. É a trava que justifica manter os
        dois campos em vez de derivá-los."""
        super().clean()

        # A região da atividade não pode contradizer a do plano. Vale desde 15/09/2026, quando
        # `plano.regiao` passou a existir (o Guaicuy virou 4 planos, um por tipo × região).
        #
        # Sem esta trava, uma atividade de R5 lançada no plano de R4 é gravada em SILÊNCIO — e o
        # importador aceita, porque ele valida a FK contra a instituição, e o plano É da mesma
        # instituição. O resultado é despesa e horas contadas na região errada, o que corrompe
        # justamente a separação por região que motivou os 4 planos.
        #
        # Fica fora do bloco do `self.pk` abaixo de propósito: comparar duas FKs não exige que a
        # linha já exista, e é na INSERÇÃO (a importação) que isto precisa pegar.
        if self.plano_id and self.regiao_id:
            regiao_do_plano = self.plano.regiao_id
            if regiao_do_plano and regiao_do_plano != self.regiao_id:
                raise ValidationError({'regiao': (
                    f'A região informada não é a do plano. O plano "{self.plano.nome}" é da '
                    f'região {self.plano.regiao}, e esta atividade declara {self.regiao}. '
                    f'Corrija a região, ou lance a atividade no plano da região certa.')})

        if not self.pk:
            return
        erros = {}
        if self.indica_ausencia_produto and produto_atividade.objects.filter(atividade=self).exists():
            erros['indica_ausencia_produto'] = (
                'Esta atividade está marcada como "não gera produto", mas tem produto '
                'cadastrado. Desmarque, ou remova os produtos.')
        if self.indica_ausencia_indicador and indicador_atividade.objects.filter(atividade=self).exists():
            erros['indica_ausencia_indicador'] = (
                'Esta atividade está marcada como "não possui indicador", mas tem indicador '
                'cadastrado. Desmarque, ou remova os indicadores.')
        if erros:
            raise ValidationError(erros)

    def __str__(self):
        return f'{self.plano} - {self.dt_inicio} - {self.dt_fim} - {self.descricao}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Atividade', 'Atividades'
        unique_together = (('plano', 'descricao'),)
        ordering = ['plano', 'dt_inicio', 'dt_fim', 'descricao']
    # Nota (2026-08-06): as flags indica_anexo_i1/i2/i3_i4/ii do projeto de referência foram
    # removidas de propósito — o próprio João (que viu o schema original ser desenhado) confirmou
    # que isso foi um erro de modelagem do Max. O tipo de plano (Anexo I.1/Participação
    # Informada/Processo) já vem de `atividade.plano.tipo_plano`.
    #
    # Nota (2026-08-14, decisões P1/P2/P3 da reunião de 13/08): saíram daqui três campos —
    # `anexo` (CharField de 7 valores, adicionado em 08/08 a pedido do Carlos), `categoria_atividade`
    # e `atividade_padrao` (ambos FK pra catálogo do ati_camf). A `meta` passa a ser a única
    # granularidade de classificação da atividade: cada atividade pertence a uma meta só, e a meta
    # já é numerada dentro do plano da ATI. O Carlos estava na reunião e não objetou à saída do
    # `anexo`, que ele mesmo tinha pedido — o motivo é que a análise por anexo passa a sair do
    # plano + meta, sem campo paralelo. Se a análise trimestral por anexo dentro de Participação
    # Informada voltar a ser necessária, reabrir com ele antes de recriar a coluna.

class rateio_planejado(models.Model):
    """Percentual de rateio de RH de um funcionário entre planos — fixo pro plano inteiro,
    editável direto se mudar (decidido no /grill-me, Q7). Percentuais de um funcionário entre
    os planos rastreados podem não somar 100% (ele pode ter uma fatia no 'Processo', que não
    detalhamos — ver plano.tipo_plano)."""
    id = models.AutoField(primary_key=True)
    funcionario = models.ForeignKey('ati_orc.funcionario', models.PROTECT, verbose_name='Funcionário')
    plano = models.ForeignKey(plano, models.PROTECT, verbose_name='Plano')
    percentual = models.DecimalField(max_digits=5, decimal_places=2, verbose_name='% de rateio planejado')
    observacao = models.TextField(blank=True, null=True, verbose_name='Observação')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.funcionario} - {self.plano} - {self.percentual}%'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Rateio planejado de RH', 'Rateios planejados de RH'
        unique_together = (('funcionario', 'plano'),)
        ordering = ['funcionario', 'plano']

class indicador(models.Model):
    id = models.AutoField(primary_key=True)
    nome = models.CharField(unique=True, max_length=100, verbose_name='Indicador')
    classificacao_indicador = models.ForeignKey(classificacao_indicador, models.PROTECT,
                                                verbose_name='Classificação')
    meta_valor = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Meta (valor)')
    indicador_padrao = models.ForeignKey(indicador_padrao, models.PROTECT, verbose_name='Indicador padrão')
    observacao = models.TextField(blank=True, null=True, verbose_name='Observação')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.nome}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Indicador', 'Indicadores'
        ordering = ['nome']

class indicador_atividade(models.Model):
    id = models.AutoField(primary_key=True)
    indicador = models.ForeignKey(indicador, models.CASCADE, verbose_name='Indicador')
    atividade = models.ForeignKey(atividade, models.CASCADE, verbose_name='Atividade')
    observacao = models.TextField(blank=True, null=True, verbose_name='Observação')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.atividade.plano} - {self.indicador}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Indicadores - Atividade', 'Indicadores - Atividades'
        unique_together = (('indicador', 'atividade'),)
        ordering = ['indicador', 'atividade']

class produto(models.Model):
    id = models.AutoField(primary_key=True)
    nome = models.CharField(unique=True, max_length=100, verbose_name='Produto')
    produto_padrao = models.ForeignKey(produto_padrao, models.PROTECT, verbose_name='Produto padrão')
    observacao = models.TextField(blank=True, null=True, verbose_name='Observação')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.nome}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Produto', 'Produtos'
        ordering = ['nome']

class produto_atividade(models.Model):
    id = models.AutoField(primary_key=True)
    produto = models.ForeignKey(produto, models.CASCADE, verbose_name='Produto')
    atividade = models.ForeignKey(atividade, models.CASCADE, verbose_name='Atividade')
    valor = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Valor')
    observacao = models.TextField(blank=True, null=True, verbose_name='Observação')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.atividade.plano} - {self.atividade} - {self.produto.nome}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Produtos - Atividade', 'Produtos - Atividades'
        unique_together = (('produto', 'atividade'),)
        ordering = ['produto', 'atividade']

class funcionario(models.Model):
    id = models.AutoField(primary_key=True)
    instituicao = models.ForeignKey(instituicao, models.PROTECT, verbose_name='Instituição')
    identificador = models.CharField(max_length=15, verbose_name='Identificador')
    dt_contratacao = models.DateField(blank=True, null=True, verbose_name='Data de contratação',
                                      db_comment='Opcional desde 01/10/2026: algumas ATIs (NACAB) não têm a data de contratação de parte dos funcionários — decisão do Paulo.')
    dt_demissao = models.DateField(null=True, blank=True, verbose_name='Data de demissão')
    tipo_demissao = models.ForeignKey(tipo_demissao, models.PROTECT, blank=True, null=True, verbose_name='Tipo de demissão')
    saldo_anterior_13 = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_default=0, verbose_name='Saldo anterior 13')
    saldo_anterior_ferias = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_default=0, verbose_name='Saldo anterior férias')
    saldo_anterior_rescisao = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_default=0, verbose_name='Saldo anterior rescisão')
    saldo_anterior_total = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_default=0, verbose_name='Saldo anterior total')
    observacao = models.TextField(blank=True, null=True, verbose_name='Observação')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.identificador}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Funcionário', 'Funcionários'
        unique_together = (('instituicao', 'identificador'),)
        ordering = ['instituicao', 'identificador']

class funcionario_custo(models.Model):
    id = models.AutoField(primary_key=True)
    funcionario = models.ForeignKey(funcionario, models.PROTECT, verbose_name='Funcionário')
    ano = models.SmallIntegerField(verbose_name='Ano')
    mes = models.SmallIntegerField(verbose_name='Mês')
    carga_horaria = models.IntegerField(verbose_name='Carga horária')
    cargo = models.CharField(max_length=100, verbose_name='Cargo')
    indica_chefia = models.BooleanField(default=0, db_default=0, verbose_name='Coordena pessoas')
    cargo_padrao = models.ForeignKey(cargo_padrao, models.PROTECT, verbose_name='Cargo padrão')
    cbo = models.ForeignKey(cbo, models.PROTECT, verbose_name='CBO')
    perc_atuacao_acordo = models.DecimalField(max_digits=10, decimal_places=2, verbose_name='% atuação no acordo')
    departamento = models.CharField(max_length=100, blank=True, null=True, verbose_name='Departamento')
    equipe = models.CharField(max_length=100, blank=True, null=True, verbose_name='Equipe')
    classificacao_rh = models.ForeignKey(classificacao_rh, models.PROTECT, verbose_name='Classificação')
    salario_base_bruto = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Salário base bruto')
    gratificacao_comissao_bruto = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Gratificação ou comissão bruto')
    outros_proventos_bruto = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Outros proventos bruto')
    total_proventos_bruto = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Total proventos bruto')
    inss_empregado = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='INSS empregado')
    irrf = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='IRRF')
    plano_odontologico_empregado = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Plano odontológico empregado')
    plano_saude_empregado = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Plano saúde empregado')
    seguro_vida_empregado = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Seguro vida empregado')
    vale_alimentacao_empregado = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Vale alimentação empregado')
    vale_transporte_empregado = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Vale transporte empregado')
    outros_descontos_empregado = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Outros descontos empregado')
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
        managed, verbose_name, verbose_name_plural = True, 'Funcionários - Custos', 'Funcionários - Custos'
        ordering = ['funcionario', 'ano', 'mes']
        unique_together = (('funcionario', 'ano' , 'mes'),)

class planejamento_atividade(models.Model):
    id = models.AutoField(primary_key=True)
    atividade = models.ForeignKey(atividade, models.PROTECT, verbose_name='Plano')
    funcionario = models.ForeignKey(funcionario, models.PROTECT, verbose_name='Funcionário')
    ano = models.SmallIntegerField(verbose_name='Ano')
    mes = models.SmallIntegerField(verbose_name='Mês')
    carga_horaria = models.DecimalField(max_digits=12, decimal_places=4, verbose_name='Carga horária')
    observacao = models.TextField(blank=True, null=True, verbose_name='Observação')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.atividade} - {self.mes}/{self.ano} - {self.funcionario}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Atividades - Planejamento de RH', 'Atividades - Planejamento de RH'
        unique_together = (('atividade', 'funcionario', 'ano', 'mes'),)
        ordering = ['atividade', 'ano', 'mes', 'funcionario']

class orcamento_atividade(models.Model):
    """Granularidade migrada de ano+semestre pra ano+mes (decidido no /grill-me, Q10) — banco
    novo, sem dado antigo, não precisa manter semestre pra compatibilidade."""
    id = models.AutoField(primary_key=True)
    ano = models.SmallIntegerField(verbose_name='Ano')
    mes = models.SmallIntegerField(verbose_name='Mês')
    atividade = models.ForeignKey(atividade, models.PROTECT, verbose_name='Atividade')
    rubrica_padrao = models.ForeignKey(rubrica_padrao, models.PROTECT, verbose_name='Rubrica padrão')
    valor = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Valor')
    observacao = models.TextField(blank=True, null=True, verbose_name='Observação')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.atividade.plano} - {self.atividade} - {self.rubrica_padrao} - {self.valor}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Orçamento por atividade', 'Orçamento por atividades'
        unique_together = (('atividade', 'rubrica_padrao', 'ano', 'mes'),)
        ordering = ['atividade', 'rubrica_padrao', 'ano', 'mes']

class orcamento_rubrica(models.Model):
    id = models.AutoField(primary_key=True)
    plano = models.ForeignKey(plano, models.PROTECT, verbose_name='Plano')
    ano = models.SmallIntegerField(verbose_name='Ano')
    mes = models.SmallIntegerField(verbose_name='Mês')
    nivel_1 = models.CharField(max_length=150, blank=True, null=True, verbose_name='Nível 1')
    nivel_2 = models.CharField(max_length=150, blank=True, null=True, verbose_name='Nível 2')
    nivel_3 = models.CharField(max_length=150, verbose_name='Nível 3 (obrigatório)')
    rubrica_padrao = models.ForeignKey(rubrica_padrao, models.PROTECT, verbose_name='Rubrica padrão')
    valor = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Valor')
    valor_nao_alocado_atividades = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Valor não alocado em atividades')
    observacao = models.TextField(blank=True, null=True, verbose_name='Observação')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.plano} - {self.ano} - {self.mes} - {self.rubrica_padrao} - {self.valor}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Orçamento por rubrica', 'Orçamento por rubricas'
        unique_together = (('plano', 'ano', 'mes', 'nivel_3'),)
        ordering = ['plano', 'ano', 'mes', 'rubrica_padrao']

class detalhe_atividade(models.Model):
    id = models.AutoField(primary_key=True)
    atividade = models.ForeignKey(atividade, models.CASCADE, verbose_name='Atividade')
    dt_inicio = models.DateField(verbose_name='Data início')
    dt_fim = models.DateField(verbose_name='Data fim')
    nome = models.CharField(max_length=150, verbose_name='Nome')
    descricao = models.TextField(blank=True, null=True, verbose_name='Descrição')
    publico_alvo = models.CharField(max_length=100, verbose_name='Público alvo')
    instrumentos_metodologicos = models.TextField(blank=True, null=True, verbose_name='Instrumentos metodológicos')
    num_reuniao_virtual = models.IntegerField(verbose_name='Número de reuniões virtuais')
    num_reuniao_presencial = models.IntegerField(verbose_name='Número de reuniões presenciais')
    num_reuniao_hibrida = models.IntegerField(verbose_name='Número de reuniões híbridas')
    num_pessoas_presencial = models.IntegerField(default=0, db_default=0, verbose_name='Número de pessoas - presencial')
    num_pessoas_virtual = models.IntegerField(default=0, db_default=0, verbose_name='Número de pessoas - virtual')
    num_pessoas_atingidas_presencial = models.IntegerField(default=0, db_default=0, verbose_name='Número de pessoas atingidas presencial')
    num_pessoas_atingidas_virtual = models.IntegerField(default=0, db_default=0, verbose_name='Número de pessoas atingidas virtual')
    comunidades_abrangidas = models.TextField(verbose_name='Comunidades abrangidas')
    observacao = models.TextField(blank=True, null=True, verbose_name='Observação')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.atividade} - {self.nome} - {self.dt_inicio} - {self.dt_fim}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Atividade - detalhamento', 'Atividades - detalhamento'
        unique_together = (('atividade', 'nome'),)
        ordering = ['dt_inicio', 'dt_fim', 'nome']

class detalhe_atividade_rubrica(models.Model):
    id = models.AutoField(primary_key=True)
    detalhe_atividade = models.ForeignKey(detalhe_atividade, models.CASCADE, verbose_name='Detalhe atividade')
    rubrica_padrao = models.ForeignKey(rubrica_padrao, models.PROTECT, verbose_name='Rubrica padrão')
    valor = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Valor')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.detalhe_atividade} - {self.rubrica_padrao} - {self.valor}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Orçamento por detalhe atividade', 'Orçamento por detalhe atividades'
        unique_together = (('detalhe_atividade', 'rubrica_padrao'),)
        ordering = ['detalhe_atividade', 'rubrica_padrao']
