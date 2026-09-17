from django.core.exceptions import ValidationError

from ati_camf.models import *
from ati_orc.models import *
from camf.models import comunidade, grupo_social

######################################
# Os três tipos de lançamento. CharField com choices, e não tabela de catálogo: é o padrão que o
# projeto já usa para conjunto fechado (`plano.tipo_plano`, `conta_bancaria.finalidade`), e com
# `db_default` um script que não menciona a coluna continua funcionando, gravando Despesa.
#
# Os três têm REGRAS diferentes no `clean()` de `lancamento` — acrescentar um quarto tipo exige
# código de qualquer forma, então uma tabela não daria a flexibilidade que aparenta.
TIPO_LANCAMENTO_CHOICES = [
    ('despesa', 'Despesa'),
    ('folha', 'Folha de pagamento'),
    ('transferencia', 'Transferência entre contas'),
]

FINALIDADE_CONTA_CHOICES = [
    ('operacional', 'Operacional'),
    ('fundo_reserva', 'Fundo de reserva'),
    ('reserva_trabalhista', 'Reserva trabalhista'),
]

class conta_bancaria(models.Model):
    id = models.AutoField(primary_key=True)
    plano = models.ForeignKey(plano, models.PROTECT, verbose_name='Plano')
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

# REMOVIDAS em 15/09/2026: `conta_bancaria_documento` e `conta_bancaria_extrato`.
#
# Eram a maquinaria de extrato bancário — anexo de XLS/PDF/CSV por competência e o extrato bruto
# linha a linha. Foram usadas no ciclo ANTERIOR e abandonadas: no banco antigo há 94 linhas de
# documento e 2.586 de extrato, todas entre janeiro e outubro de 2023 — e nada depois disso. No
# ciclo 2025-2027, zero. O extrato bancário chega à CAMF em PDF por fora do sistema, e o Carlos e
# o Higor (Guaicuy) confirmaram em 14/09/2026 que a conciliação não passa por aqui.
#
# ⚠️ Correção de 15/09/2026: este comentário dizia "nunca foram usadas, zero linhas no banco
# antigo e no novo". Era falso — eu não havia medido o banco antigo. A decisão de remover não
# muda; a justificativa escrita, sim, porque ela vai impressa no documento que a ATI recebe, e a
# NACAB e o Guaicuy operavam em 2023.
#
# A tabela `conta_bancaria` FICA, de propósito: é o vínculo de cada `lancamento` com a conta de
# onde o dinheiro saiu, e o Higor preenche (uma conta por projeto × região). O que saiu foi a
# maquinaria em volta dela, não ela.
#
# O `upload_to` que morava aqui (`conta_bancaria_comprovante`) saiu junto — era o único campo de
# arquivo pertencente a uma ATI. Com ele, `portal/arquivos.py` passa a servir SÓ arquivo de
# domínio da CAMF; ver a nota de lá.

class fornecedor(models.Model):
    id = models.AutoField(primary_key=True)
    instituicao = models.ForeignKey(instituicao, models.PROTECT, verbose_name='Instituição')
    # TEXTO, não número. Dois motivos, os dois definitivos:
    #   1. O CNPJ é ALFANUMÉRICO desde 2026 (os 12 primeiros caracteres aceitam letras; só os 2
    #      dígitos verificadores continuam numéricos). Um campo inteiro simplesmente não aceita o
    #      formato novo.
    #   2. Nunca se faz conta com CNPJ ou CPF. É identificador, não quantidade.
    # Veio como BigIntegerField do schema antigo (ver ..\monitoramento-ati\ati_acomp\models.py) —
    # corrigido em 19/08/2026.
    cnpj = models.CharField(max_length=14, verbose_name='CNPJ ou CPF (sem pontuação)',
                            help_text='14 caracteres para CNPJ (aceita letras desde 2026) ou 11 '
                                      'para CPF. Sem ponto, barra ou hífen.')
    nome = models.CharField(max_length=100)
    endereco = models.CharField(max_length=200, blank=True, null=True, verbose_name='Endereço completo')
    cidade = models.CharField(max_length=100, verbose_name='Cidade')
    sigla_estado = models.CharField(max_length=2, choices=estados, verbose_name='Estado')
    # Também texto: como número, CEP com zero à esquerda perde o zero — 01310-100 viraria 1310100.
    cep = models.CharField(max_length=8, verbose_name='CEP (sem hífen)',
                           help_text='8 dígitos, com o zero à esquerda quando houver.')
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
    funcionario = models.ForeignKey(funcionario, models.PROTECT, verbose_name='Funcionário')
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
    funcionario = models.ForeignKey(funcionario, models.PROTECT, verbose_name='Funcionário')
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
    # OPCIONAL desde 14/09/2026, por decisão do Paulo. Era NOT NULL, e isso travava o uso do
    # sistema: nenhuma ATI conseguia enviar um lançamento enquanto a CAMF não cadastrasse
    # contas — e não havia nenhuma cadastrada.
    #
    # ⚠️ O custo: este campo está na chave única de 9 colunas abaixo. Com ele nulo, o MySQL
    # trata NULL como distinto, então dois lançamentos idênticos SEM conta não colidem. Para
    # esses, o que diferencia é `num_documento` + `competencia` + `valor_lancamento` +
    # `descricao`. Quem preenche a conta continua protegido como antes.
    conta_bancaria = models.ForeignKey(conta_bancaria, models.PROTECT, null=True, blank=True,
                                       verbose_name='Conta bancária',
                                       related_name='lancamentos')
    # Acrescentado em 17/09/2026. Substitui a ATIVIDADE FALSA "RH" que o ciclo anterior usava para
    # preencher `atividade`, que era NOT NULL — uma folha de pagamento não pertence a UMA
    # atividade, e o detalhe por pessoa vive em `funcionario_pagamento`.
    #
    # A regra de relatório passa a ser explícita:
    #     custo total = Σ lançamentos de tipo "despesa"  +  Σ funcionario_pagamento
    # em vez de "filtrar fora a rubrica 4.999.999", que era conhecimento na cabeça de quem saiu.
    #
    # `db_default` importa: script que não manda a coluna continua funcionando, e o lançamento
    # nasce Despesa — o comportamento de antes desta mudança.
    tipo = models.CharField(max_length=15, choices=TIPO_LANCAMENTO_CHOICES, default='despesa',
                            db_default='despesa', verbose_name='Tipo de lançamento')
    # Só para transferência entre contas (Higor, 14/09: move o dinheiro para uma conta
    # centralizadora e paga de lá).
    #
    # UMA linha com origem e destino, e não duas (débito numa conta, crédito na outra). Duas
    # linhas deixariam a transferência pela metade se alguém lançasse só um lado, e nada no
    # sistema perceberia. Uma linha torna isso impossível. O custo é que somar o saldo de uma
    # conta exige olhar as duas colunas — aceitável porque o sistema NÃO calcula saldo de conta:
    # as tabelas de extrato saíram em 15/09 justamente porque a conciliação acontece fora daqui.
    #
    # ⚠️ O modelo vai por STRING, não pela classe: dentro do corpo de `lancamento` o nome
    # `conta_bancaria` já foi reatribuído ao CAMPO definido acima, e passá-lo aqui faria o Django
    # receber um ForeignKey onde espera um modelo. É consequência de os modelos deste projeto
    # terem nome em minúsculas, igual ao dos campos.
    conta_bancaria_destino = models.ForeignKey(
        'conta_bancaria', models.PROTECT, null=True, blank=True,
        related_name='lancamentos_recebidos', verbose_name='Conta de destino (transferência)')
    descricao = models.CharField(max_length=150, verbose_name='Descrição')
    dt_lancamento = models.DateField(blank=True, null=True, verbose_name='Pago em')
    competencia = models.CharField(max_length=6, choices=competencias, default=competencia_atual, verbose_name='Competência')
    # Opcional desde 17/09/2026: folha de pagamento e transferência entre contas não têm
    # fornecedor. Exigido quando `tipo = despesa`, pelo `clean()`.
    fornecedor = models.ForeignKey(fornecedor, models.PROTECT, null=True, blank=True,
                                   verbose_name='Fornecedor')
    num_documento = models.CharField(max_length=100, verbose_name='Número documento fiscal')
    valor_lancamento = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Valor principal')
    indica_dispendio = models.BooleanField(default=1, db_default=1, verbose_name='É dispêndio')
    observacao = models.TextField(blank=True, null=True, verbose_name='Observação')
    # `blank=True` desde 17/09/2026: transferência entre contas não tem rubrica. Continua
    # NOT NULL no banco (aceita texto vazio) para não somar mais uma coluna nula à chave única.
    rubrica_ati = models.CharField(max_length=100, blank=True, verbose_name='Rubrica ATI')
    rubrica_padrao = models.ForeignKey(rubrica_padrao, models.PROTECT, null=True, blank=True, verbose_name='Rubrica padrão')
    # OPCIONAL desde 17/09/2026. Era NOT NULL, e foi essa obrigatoriedade que produziu a
    # atividade falsa "RH" no ciclo anterior. Exigida quando `tipo = despesa`; PROIBIDA nos
    # outros dois — ver o `clean()` abaixo.
    atividade = models.ForeignKey(atividade, models.PROTECT, null=True, blank=True,
                                  verbose_name='Atividade')
    valor_atividade = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True,
                                          verbose_name='Valor atividade')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def clean(self):
        """Cada tipo de lançamento tem o seu conjunto de campos, e o modelo diz qual.

        Antes de 17/09/2026 `atividade` e `fornecedor` eram obrigatórios para tudo, e por isso a
        folha de pagamento precisava de uma atividade FALSA ("RH") só para preencher o campo.
        Agora a exigência depende do tipo — e a validação vale no admin, no shell e na importação,
        porque o importador roda `full_clean`.

        ⚠️ FOLHA E TRANSFERÊNCIA NÃO PODEM APONTAR ATIVIDADE, e isso é mais forte do que "não é
        obrigatório". Se a folha pudesse carregar atividade, alguém preencheria, e o realizado
        daquela atividade passaria a incluir a folha inteira: o total global ficaria certo (a
        regra soma só `despesa`), mas o valor POR ATIVIDADE ficaria errado — exatamente a
        duplicação que este campo existe para matar.
        """
        super().clean()
        erros = {}

        if self.tipo == 'despesa':
            if not self.atividade_id:
                erros['atividade'] = (
                    'Lançamento de tipo Despesa precisa apontar a atividade. Se este pagamento '
                    'é folha, use o tipo "Folha de pagamento"; se é movimento entre contas, use '
                    '"Transferência entre contas".')
            if not self.fornecedor_id:
                erros['fornecedor'] = 'Lançamento de tipo Despesa precisa do fornecedor.'
            if self.valor_atividade is None:
                erros['valor_atividade'] = (
                    'Lançamento de tipo Despesa precisa do valor atribuído à atividade.')

        elif self.tipo == 'folha':
            if self.atividade_id:
                erros['atividade'] = (
                    'Folha de pagamento NÃO aponta atividade — o detalhe por pessoa vai em '
                    '`funcionario_pagamento`, e a ligação é pela competência (AAAAMM). Apontar '
                    'atividade aqui faria o custo daquela atividade incluir a folha inteira.')

        elif self.tipo == 'transferencia':
            if not self.conta_bancaria_destino_id:
                erros['conta_bancaria_destino'] = (
                    'Transferência entre contas precisa da conta de destino.')
            if self.atividade_id:
                erros['atividade'] = 'Transferência entre contas não é despesa de atividade.'
            if self.fornecedor_id:
                erros['fornecedor'] = 'Transferência entre contas não tem fornecedor.'
            if self.conta_bancaria_id and self.conta_bancaria_id == self.conta_bancaria_destino_id:
                erros['conta_bancaria_destino'] = 'A conta de destino é a mesma da origem.'

        if self.tipo != 'transferencia' and self.conta_bancaria_destino_id:
            erros['conta_bancaria_destino'] = (
                'Conta de destino só existe em lançamento do tipo "Transferência entre contas".')

        if erros:
            raise ValidationError(erros)

    def __str__(self):
        return f'{self.dt_lancamento} - {self.competencia} ({self.id}) - {self.valor_lancamento} - {self.descricao} ({self.fornecedor} - {self.num_documento} - {self.conta_bancaria})'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Lançamento por atividade', 'Lançamentos por atividade'
        # ⚠️ A CHAVE ÚNICA ENFRAQUECEU, e foi decisão consciente do Paulo (17/09/2026).
        #
        # `conta_bancaria` virou nula em 14/09 e `atividade` em 17/09. O MySQL trata NULL como
        # DISTINTO num índice único, então duas folhas idênticas — mesma conta, mesmo valor, mesma
        # competência, ambas sem atividade — NÃO colidem.
        #
        # O que ainda diferencia, para esses casos: `num_documento` + `competencia` +
        # `valor_lancamento` + `descricao`. Quem preenche conta e atividade segue protegido como
        # antes. O `tipo` NÃO entra na chave de propósito: acrescentar coluna a um índice único o
        # torna mais FROUXO, não mais estrito — passariam a conviver linhas que só diferem no tipo.
        unique_together = (('conta_bancaria', 'dt_lancamento', 'fornecedor', 'num_documento', 'valor_lancamento', 'competencia', 'indica_dispendio', 'atividade', 'descricao'),)
        ordering = ['-dt_lancamento', '-valor_lancamento']

class timesheet(models.Model):
    id = models.AutoField(primary_key=True)
    funcionario = models.ForeignKey(funcionario, models.PROTECT, verbose_name='Funcionário')
    atividade = models.ForeignKey(atividade, models.PROTECT, verbose_name='Atividade')
    dt_timesheet = models.DateField(verbose_name='Data')
    horas_realizadas = models.DecimalField(max_digits=5, decimal_places=2, verbose_name='Horas realizadas')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.dt_timesheet} - {self.funcionario} ({self.atividade})'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Timesheet', 'Timesheets'
        # produto_padrao removido da chave única em 2026-08-14 (decisão P4, reunião 13/08): o
        # produto deixou de qualificar o apontamento de horas. A proteção contra duplicata
        # continua existindo, agora por (funcionário, data, atividade) — uma linha por
        # funcionário/dia/atividade.
        unique_together = (('funcionario', 'dt_timesheet', 'atividade'),)
        # `indica_rateio_padrao` removido em 2026-09-15. Marcava "estas horas seguem o rateio
        # padrão em vez de apontamento individual" — e o rateio padrão vive em
        # `ati_orc.rateio_planejado`, que é por funcionário × plano, não por linha de timesheet.
        #
        # ⚠️ ELA TEVE USO REAL NO CICLO ANTERIOR: 65.484 das 181.716 linhas de timesheet do banco
        # antigo têm o valor 1 — 36%. Correção de 15/09/2026: este comentário afirmava que
        # "nenhum script real de ATI preenchia a coluna", com base em UM script de exemplo do
        # Guaicuy que a omitia. Medir o banco antigo desmentiu.
        #
        # A razão de sair continua valendo (o rateio é por funcionário × plano, não por
        # apontamento), e no ciclo 2025-2027 a coluna nunca foi preenchida — a tabela estava
        # vazia. Mas se alguma ATI perguntar por ela, a resposta honesta é "saiu de propósito",
        # não "ninguém usava".
        ordering = ['-dt_timesheet', 'funcionario', 'atividade']
    # Nota (2026-08-06): timesheet deixou de ser opcional neste ciclo — pedido formal da CAMF
    # (ver CLAUDE.md, seção "Contexto operacional"). Não modelamos obrigatoriedade no schema
    # (isso é regra de processo/cobrança, não de integridade de dados), mas fica registrado aqui.

class detalhe_atividade_comunidade(models.Model):
    id = models.AutoField(primary_key=True)
    detalhe_atividade = models.ForeignKey(detalhe_atividade, models.CASCADE, verbose_name='Detalhe da atividade')
    comunidade = models.ForeignKey(comunidade, models.PROTECT, verbose_name='Comunidade')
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
    detalhe_atividade = models.ForeignKey(detalhe_atividade, models.CASCADE, verbose_name='Detalhe da atividade')
    grupo_social = models.ForeignKey(grupo_social, models.PROTECT, verbose_name='Associação, grupo ou coletividade')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.detalhe_atividade} - {self.grupo_social})'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Detalhe atividade - Associação, grupo ou coletividade', 'Detalhes das atividades - Associações, grupos ou coletividades'
        unique_together = (('detalhe_atividade', 'grupo_social'),)
        ordering = ['detalhe_atividade', 'grupo_social']

######################################
# Espaços participativos (Fase 3, ciclo 2025-2027)
#
# Modelo oficial: Apêndice B do "Modelo de Avaliação e Orientações — CAMF" (nunca implementado
# antes — nem no Apps Script do João, nem em nenhum sistema, ver demandas.md Fase 3). Não é o
# mesmo conceito de `camf.evento`: esclarecido por João (WhatsApp, 2026-08-06) que boa parte dos
# eventos que a CAMF acompanha SÃO espaços participativos, mas `evento` é só o subconjunto que a
# CAMF efetivamente presenciou (qualificação por amostragem) — não a fonte completa de "quantos
# espaços participativos a ATI realizou". Ver demandas.md, Fase 3, pro detalhe da relação.

MODALIDADE_ESPACO_PARTICIPATIVO_CHOICES = [
    ('presencial', 'Presencial'),
    ('virtual', 'Virtual'),
    ('hibrida', 'Híbrida'),
]

class espaco_participativo(models.Model):
    """Uma linha por espaço participativo realizado (reunião de conselho, comissão, visita
    técnica etc.) — granularidade abaixo de `atividade`.

    Reestruturado em 2026-08-14 a partir da planilha real do João (390 espaços da NACAB) e das
    decisões P7-P14 da reunião de 13/08. O que mudou em relação à Fase 3:

    - `atividade` virou OBRIGATÓRIA (P12) e é a **atividade principal**. Um espaço pode se
      vincular a mais de uma atividade (o João mostrou casos com "02, 05, 08") — as demais vão
      em `espaco_participativo_atividade` (P8). A FK direta sobrevive porque a CAMF precisa de um
      vínculo não-ambíguo pra cobrar o preenchimento, e porque `meta` continua saindo por
      atividade → meta (P12: sem FK direta pra meta).
    - `comunidade` (FK única, opcional) saiu: o dado real traz VÁRIAS comunidades por espaço, cada
      uma com quantas pessoas vieram de lá. Virou `espaco_participativo_comunidade` (P7).
    - `dt_hora` (um instante) virou `dt_inicio` + `dt_fim`, ambos com data E hora (P9). 43 dos 390
      espaços atravessam mais de um dia; o caso extremo ("Atendimento no Escritório", 01/10 08:00
      → 31/10 17:48) é o agregado do mês inteiro e foi aceito de propósito.
    - Quatro campos de texto novos, todos bem preenchidos na planilha (P10).
    """
    id = models.AutoField(primary_key=True)
    atividade = models.ForeignKey(atividade, models.PROTECT, verbose_name='Atividade principal', db_comment='Obrigatória desde 2026-08-14 (decisão P12). É a atividade PRINCIPAL do espaço — as secundárias ficam em espaco_participativo_atividade. A meta sai daqui por atividade→meta; não existe FK direta pra meta, de propósito (duplicaria e poderia divergir).')
    categoria_espaco_participativo = models.ForeignKey(categoria_espaco_participativo, models.PROTECT, verbose_name='Categoria')
    modalidade = models.CharField(max_length=10, choices=MODALIDADE_ESPACO_PARTICIPATIVO_CHOICES, verbose_name='Modalidade')
    regiao = models.ForeignKey(regiao, models.PROTECT, verbose_name='Região')
    dt_inicio = models.DateTimeField(verbose_name='Início (data e hora)')
    dt_fim = models.DateTimeField(verbose_name='Fim (data e hora)')
    municipio = models.CharField(max_length=200, blank=True, null=True, verbose_name='Município', db_comment='Texto livre — a planilha traz múltiplos municípios na mesma célula ("Paraopeba, Caetanópolis"). Preenchido em 73% das linhas.')
    num_participantes = models.IntegerField(verbose_name='Número de participantes')
    num_profissionais_ati = models.IntegerField(verbose_name='Número de profissionais da ATI')
    pauta = models.TextField(verbose_name='Pauta')
    encaminhamentos = models.TextField(blank=True, null=True, verbose_name='Encaminhamentos', db_comment='O que ficou decidido. A Bárbara distinguiu explicitamente de "pauta" na reunião de 13/08. Preenchido em 89% das linhas da planilha.')
    demandas = models.TextField(blank=True, null=True, verbose_name='Demandas', db_comment='Demanda específica levantada no espaço. 91% preenchido.')
    origem_demanda = models.TextField(blank=True, null=True, verbose_name='Origem da demanda', db_comment='Texto por ora (P10). Ex.: "Demanda de Atingidos", "Demanda de Outros Atores". 100% preenchido — vira catálogo depois, se os valores se mostrarem estáveis.')
    observacao = models.TextField(blank=True, null=True, verbose_name='Observação')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.atividade} - {self.categoria_espaco_participativo} - {self.dt_inicio}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Espaço participativo', 'Espaços participativos'
        ordering = ['-dt_inicio']

class espaco_participativo_comunidade(models.Model):
    """Quantas pessoas de cada comunidade vieram a um espaço (decisão P7, opção A).

    O dado real chega da ATI como uma string só — `"Shopping da Minhoca: 19;Lagoinha e
    Adjacências: 4;Quilombo da Pontinha: 2"` — e é normalizada na importação, uma linha por
    comunidade. A FK aponta pro catálogo único `camf.comunidade` (e não pra texto livre) pra que
    "quantas pessoas de Quilombo da Pontinha no trimestre?" seja uma consulta, não um LIKE."""
    id = models.AutoField(primary_key=True)
    espaco_participativo = models.ForeignKey(espaco_participativo, models.CASCADE, verbose_name='Espaço participativo')
    comunidade = models.ForeignKey(comunidade, models.PROTECT, verbose_name='Comunidade')
    num_pessoas = models.IntegerField(verbose_name='Número de pessoas', db_comment='Quantas pessoas desta comunidade participaram deste espaço.')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.espaco_participativo} - {self.comunidade}: {self.num_pessoas}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Espaço participativo - Comunidade', 'Espaços participativos - Comunidades'
        unique_together = (('espaco_participativo', 'comunidade'),)
        ordering = ['espaco_participativo', 'comunidade']

class espaco_participativo_atividade(models.Model):
    """Atividades SECUNDÁRIAS de um espaço participativo (decisão P8, opção A).

    O João foi explícito: *"às vezes um espaço participativo vai estar vinculado a mais de uma
    atividade"* — uma reunião de 3h cobre mais de uma pauta. A atividade principal continua na FK
    direta de `espaco_participativo`; esta tabela guarda as demais.

    ⚠️ Isso NÃO reabre a ambiguidade de custo por meta que a Josi quis eliminar: o custo por meta
    continua saindo de `lancamento` → `atividade` → `meta`, nunca daqui. Este vínculo é
    finalístico (o que foi tratado no espaço), não financeiro."""
    id = models.AutoField(primary_key=True)
    espaco_participativo = models.ForeignKey(espaco_participativo, models.CASCADE, verbose_name='Espaço participativo')
    atividade = models.ForeignKey(atividade, models.PROTECT, verbose_name='Atividade')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.espaco_participativo} - {self.atividade}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Espaço participativo - Atividade', 'Espaços participativos - Atividades'
        unique_together = (('espaco_participativo', 'atividade'),)
        ordering = ['espaco_participativo', 'atividade']

class espaco_participativo_profissional(models.Model):
    """Composição da equipe executora por função (decisão P11).

    A planilha traz `"Facilitador: 2;Relatoria: 1;Acompanhamento técnico: 1"` — mesma normalização
    da comunidade. `funcao` é texto livre porque ainda não há catálogo fechado de funções e cada
    ATI usa a sua nomenclatura; vira catálogo se os valores se estabilizarem.

    A Bárbara avisou na reunião de 13/08 que o Guaicuy hoje só manda o total, não a composição —
    então esta tabela fica vazia pra ele por enquanto, e `num_profissionais_ati` continua sendo o
    número agregado (que deve bater com a soma de `quantidade` quando o detalhe existir)."""
    id = models.AutoField(primary_key=True)
    espaco_participativo = models.ForeignKey(espaco_participativo, models.CASCADE, verbose_name='Espaço participativo')
    funcao = models.CharField(max_length=100, verbose_name='Função')
    quantidade = models.IntegerField(verbose_name='Quantidade')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.espaco_participativo} - {self.funcao}: {self.quantidade}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Espaço participativo - Profissional', 'Espaços participativos - Profissionais'
        unique_together = (('espaco_participativo', 'funcao'),)
        ordering = ['espaco_participativo', 'funcao']

class participante(models.Model):
    """ID único de participante/pessoa atingida (Decisão 2, item 2 — demandas.md): as ATIs já
    mantêm esse identificador internamente. Guardamos só o ID, não nome — não há necessidade de
    dado pessoal identificável pra cruzar presença em espaços participativos."""
    id = models.AutoField(primary_key=True)
    instituicao = models.ForeignKey(instituicao, models.PROTECT, verbose_name='Instituição')
    id_externo = models.CharField(max_length=50, verbose_name='ID (definido pela ATI)')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.instituicao} - {self.id_externo}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Participante', 'Participantes'
        unique_together = (('instituicao', 'id_externo'),)
        ordering = ['instituicao', 'id_externo']

class espaco_participativo_participante(models.Model):
    """Implementa a coluna 'ID Participantes' do Apêndice B (lista de IDs separados por vírgula)
    de forma normalizada — uma linha por pessoa/espaço, em vez de string."""
    id = models.AutoField(primary_key=True)
    espaco_participativo = models.ForeignKey(espaco_participativo, models.CASCADE, verbose_name='Espaço participativo')
    participante = models.ForeignKey(participante, models.PROTECT, verbose_name='Participante')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.espaco_participativo} - {self.participante}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Espaço participativo - Participante', 'Espaços participativos - Participantes'
        unique_together = (('espaco_participativo', 'participante'),)
        ordering = ['espaco_participativo', 'participante']

# Nota (2026-08-06): atividade202301 / lancamento202301 / atividade_ati202301 do projeto de
# referência (padrão de versionamento por sufixo de ciclo) foram cortados de propósito — eram
# específicos de um ciclo anterior e não fazem sentido nesse projeto novo, que já nasce escopado
# ao ciclo 2025-2027 (aval do Poeri, ver CLAUDE.md "Opinião sobre banco novo vs. mesmo banco").
