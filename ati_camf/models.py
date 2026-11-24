from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.safestring import mark_safe

from datetime import date, datetime
from dateutil import relativedelta
from unidecode import unidecode
from django.core.validators import FileExtensionValidator

estados = [('MG', 'MG - Minas Gerais'), ('AC', 'AC - Acre'), ('AL', 'AL - Alagoas'), ('AP', 'AP - Amapá'), ('AM', 'AM - Amazonas'), ('BA', 'BA - Bahia'), ('CE', 'CE - Ceará'), ('DF', 'DF - Distrito Federal'), ('ES', 'ES - Espírito Santo'), ('GO', 'GO - Goiás'), ('MA', 'MA - Maranhão'), ('MT', 'MT - Mato Grosso'), ('MS', 'MS - Mato Grosso do Sul'), ('PA', 'PA - Pará'), ('PB', 'PB - Paraíba'), ('PR', 'PR - Paraná'), ('PE', 'PE - Pernambuco'), ('PI', 'PI - Piauí'), ('RJ', 'RJ - Rio de Janeiro'), ('RN', 'RN - Rio Grande do Norte'), ('RS', 'RS - Rio Grande do Sul'), ('RO', 'RO - Rondônia'), ('RR', 'RR - Roraima'), ('SC', 'SC - Santa Catarina'), ('SP', 'SP - São Paulo'), ('SE', 'SE - Sergipe'), ('TO', 'TO - Tocantins'), ('EX', 'EX - Exterior')]
bancos = [('077', '077 - Banco Inter'), ('237', '237 - Banco Bradesco S.A.'), ('336', '336 - Banco C6 S.A – C6 Bank'), ('104', '104 - Banco Caixa Econômica Federal'), ('756', '756 - Banco Cooperativo do Brasil S.A. – BANCOOB'), ('001', '001 - Banco do Brasil S.A.'), ('341', '341 - Banco Itaú'), ('033', '033 - Banco SANTANDER'), ('260', '260 - Nubank')]
extensoes_arquivos = [('CSV', 'CSV'), ('PDF', 'PDF'), ('XLS', 'XLS'), ('XLSX', 'XLSX')]

# Competências cobrindo o ciclo 2025-2027 (execução física mai/2026-ago/2027, mais folga
# antes/depois) — estendido em relação ao projeto de referência, que só ia até 202406.
def _gera_competencias(ano_inicio, mes_inicio, ano_fim, mes_fim):
    comp = []
    ano, mes = ano_fim, mes_fim
    while (ano, mes) >= (ano_inicio, mes_inicio):
        aaaamm = f'{ano}{mes:02d}'
        comp.append((aaaamm, aaaamm))
        mes -= 1
        if mes == 0:
            mes = 12
            ano -= 1
    return comp

competencias = _gera_competencias(2025, 1, 2027, 12)


def competencia_atual():
    """A competência do mês corrente, como `default` dos campos `competencia`.

    Tem que ser FUNÇÃO, não valor. Antes era `default=datetime.now().strftime('%Y%m')`, que o
    Python avalia **uma vez, ao importar o módulo**. Dois estragos:

    1. O valor entrava congelado na migration. Quando o mês virava, o Django via diferença entre
       o model e a migration e queria gerar um `AlterField` — todo mês, para sempre. Apareceu de
       verdade em 03/09/2026: a migration de agosto tinha `'202608'` e o `makemigrations --check`
       passou a acusar mudança pendente, o que atrapalharia a conferência no deploy.
    2. Pior em produção: o worker do gunicorn importa o módulo ao subir e guarda aquele valor.
       Um processo iniciado em setembro continuaria preenchendo `202609` em outubro, até alguém
       reiniciar.

    Passando a função, o Django guarda a REFERÊNCIA na migration (estável) e chama a cada linha
    inserida (sempre o mês certo).
    """
    return datetime.now().strftime('%Y%m')

######################################
# atividade_padrao removido em 2026-08-14 (decisão P1, reunião 13/08): era um catálogo de
# "atividade tipo" da CAMF que nunca se firmou — as ATIs sempre descreveram a atividade com o
# texto delas. A `meta` (numerada dentro do plano de cada ATI) passa a ser o padrão de
# classificação. Ver ati_orc.atividade.

class cargo_padrao(models.Model):
    id = models.AutoField(primary_key=True)
    nome = models.CharField(unique=True, max_length=50, verbose_name='Nome')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.nome}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Funcionários - Cargo padrão', 'Funcionários - Cargos padrão'
        ordering = ['nome']

# categoria_atividade removido em 2026-08-14 (decisão P2, reunião 13/08): a `meta` passa a dar
# essa granularidade. Não confundir com `classificacao_atividade` (que continua existindo) nem com
# `categoria_espaco_participativo` (catálogo de outro domínio, ver mais abaixo neste arquivo).

class cbo(models.Model):
    id = models.AutoField(primary_key=True)
    cbo = models.CharField(unique=True, max_length=7)
    nome = models.CharField(unique=True, max_length=150, verbose_name='Nome')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.cbo} - {self.nome}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Funcionários - CBO', 'Funcionários - CBOs'
        ordering = ['cbo', 'nome']

class classificacao_atividade(models.Model):
    id = models.AutoField(primary_key=True)
    nome = models.CharField(unique=True, max_length=50, verbose_name='Nome')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.nome}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Atividades - Classificação', 'Atividades - Classificações'
        ordering = ['nome']

class classificacao_rh(models.Model):
    id = models.AutoField(primary_key=True)
    nome = models.CharField(unique=True, max_length=50, verbose_name='Nome')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.nome}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Funcionários - Classificação de RH', 'Funcionários - Classificações de RH'
        ordering = ['nome']

class classificacao_indicador(models.Model):
    """Processo × Resultado. Era um `IntegerField` com o significado escrito só num
    `db_comment` — `0 - processo 1 - resultado` —, duplicado em `ati_camf.indicador_padrao` e
    `ati_orc.indicador`. Quem abrisse a tabela via uma coluna de inteiros, e nada impedia gravar
    `7`: sem `choices`, sem catálogo, sem validação. Virou catálogo em 25/08/2026, igual aos
    outros (`classificacao_atividade`, `situacao_atividade`)."""
    id = models.AutoField(primary_key=True)
    nome = models.CharField(unique=True, max_length=50, verbose_name='Nome')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.nome}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Indicadores - Classificação', 'Indicadores - Classificações'
        ordering = ['id']

class situacao_evento(models.Model):
    """Em que pé está o evento. Substitui o booleano `indica_cancelado`, que era rotulado
    "Cancelada / Arquivada" — dois estados diferentes no mesmo campo: cancelada não aconteceu,
    arquivada aconteceu e saiu de vista. `evento` era a única tabela de agenda sem catálogo de
    situação, enquanto `atividade` já tinha o dela."""
    id = models.AutoField(primary_key=True)
    nome = models.CharField(unique=True, max_length=50, verbose_name='Nome')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.nome}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Eventos - Situação', 'Eventos - Situações'
        ordering = ['id']

class indicador_padrao(models.Model):
    id = models.AutoField(primary_key=True)
    nome = models.CharField(unique=True, max_length=50, verbose_name='Nome')
    descricao = models.TextField(verbose_name='Descrição')
    classificacao_indicador = models.ForeignKey(classificacao_indicador, models.PROTECT,
                                                verbose_name='Classificação')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.nome}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Indicadores - Padrão', 'Indicadores - Padrões'
        ordering = ['nome']

class instituicao(models.Model):
    id = models.AutoField(primary_key=True)
    nome = models.CharField(unique=True, max_length=50, verbose_name='Nome')
    tipo = models.CharField(max_length=20, default='ATI', db_default='ATI', choices=[('ATI', 'ATI'), ('Entidade Gestora', 'Entidade Gestora'), ('Outro', 'Outro')], verbose_name='Tipo')
    perc_inss_terceiros = models.DecimalField(max_digits=5, decimal_places=4, verbose_name='% INSS terceiros')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.nome}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Instituição', 'Instituições'
        ordering = ['nome']

class usuario_instituicao(models.Model):
    """Controle de acesso por ATI (Fase 2/3, preparado em 2026-08-07 — ver system_design.md).
    Liga um usuário do Django à(s) instituição(ões) que ele pode ver/editar quando as telas de
    Fase 2 existirem. M:N explícito (não `ManyToManyField` direto em `instituicao`) porque cada
    vínculo pode ganhar campos próprios no futuro (papel, vigência) sem precisar de migration
    disruptiva. Um usuário pode ter mais de uma instituição (equipe CAMF que atende várias ATIs);
    uma instituição pode ter mais de um usuário (várias pessoas da mesma ATI)."""
    id = models.AutoField(primary_key=True)
    usuario = models.ForeignKey(User, models.CASCADE, verbose_name='Usuário')
    instituicao = models.ForeignKey(instituicao, models.CASCADE, verbose_name='Instituição')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.usuario} - {self.instituicao}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Usuário - Instituição', 'Usuários - Instituições'
        unique_together = (('usuario', 'instituicao'),)
        ordering = ['usuario', 'instituicao']

GRUPO_PLANO_TRABALHO_CHOICES = [
    ('padrao', 'PADRAO'),
    ('r1r2', 'R1R2'),
]

class regiao(models.Model):
    id = models.AutoField(primary_key=True)
    codigo = models.CharField(unique=True, max_length=5, verbose_name='Código')
    nome = models.CharField(unique=True, max_length=50, verbose_name='Nome')
    grupo_plano_trabalho = models.CharField(max_length=10, choices=GRUPO_PLANO_TRABALHO_CHOICES, default='padrao', db_default='padrao', verbose_name='Grupo de plano de trabalho', db_comment='PADRAO (R3/R4/R5, metas 1-18) ou R1R2 (R1/R2, plano próprio) — fonte: Sistema de Avaliação do João, obterGrupoDaRegiao_(). Mesmo ID de meta pode significar coisas diferentes entre os grupos.')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.codigo} - {self.nome}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Região', 'Regiões'
        ordering = ['codigo']

class instituicao_regiao(models.Model):
    id = models.AutoField(primary_key=True)
    instituicao = models.ForeignKey(instituicao, models.CASCADE, verbose_name='Instituição')
    regiao = models.ForeignKey(regiao, models.PROTECT, verbose_name='Região')
    dt_inicio = models.DateField(verbose_name='Início da vigência')
    dt_fim = models.DateField(blank=True, null=True, verbose_name='Fim da vigência')
    observacao = models.TextField(blank=True, null=True, verbose_name='Observação')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.instituicao} - {self.regiao} ({self.dt_inicio} - {self.dt_fim or "atual"})'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Instituição - Região (vigência)', 'Instituições - Regiões (vigência)'
        ordering = ['regiao', '-dt_inicio']

TIPO_PLANO_CHOICES = [
    ('anexo_i1', 'Anexo I.1'),
    ('participacao_informada', 'Participação Informada'),
    ('processo', 'Processo'),
]

class plano(models.Model):
    id = models.AutoField(primary_key=True)
    instituicao = models.ForeignKey(instituicao, models.PROTECT, verbose_name='Instituição')
    nome = models.CharField(max_length=50, verbose_name='Nome')
    tipo_plano = models.CharField(max_length=25, choices=TIPO_PLANO_CHOICES, verbose_name='Tipo de plano', db_comment='Anexo I.1 / Participação Informada / Processo (achado nos ofícios, 2026-08-06 — "Processo" não tem orçamento/atividade detalhados aqui, só existe pra rateio poder referenciar)')
    valor_contratado = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Valor')
    # Acrescentada em 2026-09-15, quando o Guaicuy passou de 2 para 4 planos: os documentos de
    # plano de trabalho aprovados são um por (tipo × região), e as chaves únicas de `meta`
    # (plano, codigo_local), `atividade` (plano, descricao) e `orcamento_rubrica`
    # (plano, ano, mes, nivel_3) COLIDIAM quando os documentos de R4 e R5 caíam no mesmo plano.
    #
    # O ganho que só esta coluna dá: `orcamento_rubrica` se prende a PLANO, não a atividade —
    # sem região no plano, o eixo rubrica do orçamento não podia ser agrupado por região, e o
    # Termo separa o valor contratado por região. A conciliação da EY não fechava por região.
    #
    # Nula por dois motivos: o tipo `processo` não tem região definida, e uma ATI futura pode
    # entrar antes de o vínculo de região estar resolvido. Para as 10 linhas que existiam foi
    # preenchida pela migration de dado 0005.
    regiao = models.ForeignKey(regiao, models.PROTECT, blank=True, null=True,
                               verbose_name='Região')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.instituicao} - {self.nome}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Plano', 'Planos'
        unique_together = (('instituicao', 'nome'),)
        ordering = ['instituicao', 'nome']

class produto_padrao(models.Model):
    id = models.AutoField(primary_key=True)
    nome = models.CharField(unique=True, max_length=50, verbose_name='Nome')
    descricao = models.TextField(verbose_name='Descrição')
    indica_organizacao_social = models.BooleanField(default=0, db_default=0, verbose_name='Organização social')
    indica_reconhecimento = models.BooleanField(default=0, db_default=0, verbose_name='Reconhecimento')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.nome}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Produtos - Padrão', 'Produtos - Padrões'
        ordering = ['nome']

class rubrica_padrao(models.Model):
    id = models.AutoField(primary_key=True)
    nome = models.CharField(unique=True, max_length=50, verbose_name='Nome')
    tipo = models.CharField(max_length=15, verbose_name='Tipo')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.nome}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Rubricas - Padrão', 'Rubricas - Padrões'
        ordering = ['nome']

class situacao_atividade(models.Model):
    id = models.AutoField(primary_key=True)
    nome = models.CharField(unique=True, max_length=50, verbose_name='Nome')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.nome}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Atividades - Situação', 'Atividades - Situações'
        ordering = ['nome']

class categoria_espaco_participativo(models.Model):
    """Fase 3 (ciclo 2025-2027) — categoria de reunião/encontro do espaço participativo
    (Apêndice B do "Modelo de Avaliação e Orientações — CAMF"), ex.: Conselho, Comissão,
    Instância Local, Visita Técnica. Catálogo próprio da CAMF — é a única classificação de
    espaço participativo que existe (o antigo `categoria_atividade`, que classificava a atividade
    orçamentária macro, foi removido em 2026-08-14 pela decisão P2)."""
    id = models.AutoField(primary_key=True)
    nome = models.CharField(unique=True, max_length=100, verbose_name='Nome')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.nome}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Espaço participativo - Categoria', 'Espaço participativo - Categorias'
        ordering = ['nome']

class categoria_espaco_participativo_instituicao(models.Model):
    """De quais ATIs é cada categoria de espaço participativo (24/11/2026, decisão do Paulo): cada
    ATI tem as categorias do próprio plano de trabalho. O envio só aceita categoria LIGADA à ATI de
    quem envia. Tabela de ligação porque a mesma categoria pode servir a várias ATIs."""
    id = models.AutoField(primary_key=True)
    categoria_espaco_participativo = models.ForeignKey(categoria_espaco_participativo, models.CASCADE, verbose_name='Categoria')
    instituicao = models.ForeignKey('instituicao', models.PROTECT, verbose_name='ATI')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    def __str__(self):
        return f'{self.categoria_espaco_participativo} → {self.instituicao}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Espaço participativo - Categoria ↔ ATI', 'Espaço participativo - Categorias ↔ ATIs'
        unique_together = (('categoria_espaco_participativo', 'instituicao'),)
        ordering = ['instituicao', 'categoria_espaco_participativo']

# REMOVIDA em 15/09/2026: `tipo_documento_conta_bancaria`.
#
# Era o catálogo de "que tipo de documento é este anexo de extrato" — Extrato, Aplicação, etc. —
# e existia SÓ para ser referenciada por `conta_bancaria_documento`, que saiu mais cedo no mesmo
# dia. Sem o consumidor, virou o único CATÁLOGO SEM CONSUMIDOR do banco: nenhuma FK de entrada e
# nenhuma de saída.
#
# ⚠️ Não confundir com "tabela sem FK de entrada", que é coisa diferente e normal: `lancamento`,
# `timesheet` e `orcamento_rubrica` também não têm, porque são o FIM da cadeia. O critério que
# identifica catálogo abandonado é não ter NENHUMA das duas pontas.
#
# As 2 linhas que ela tinha vinham do `seed_demo`, não de ATI nenhuma.

class tipo_demissao(models.Model):
    id = models.AutoField(primary_key=True)
    nome = models.CharField(unique=True, max_length=50)
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.nome}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Funcionários - Tipo de demissão', 'Funcionários - Tipos de demissao'
        ordering = ['nome']

class plano_parcela(models.Model):
    id = models.AutoField(primary_key=True)
    plano = models.ForeignKey(plano, models.CASCADE, verbose_name='Plano')
    nome = models.CharField(max_length=10)
    ano = models.SmallIntegerField(verbose_name='Ano')
    mes = models.SmallIntegerField(verbose_name='Mes')
    valor_parcela = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Valor principal')
    valor_excedente = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_default=0, verbose_name='Valor do excedente')
    valor_reserva = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_default=0, verbose_name='Valor reserva')
    outro_valor = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_default=0, verbose_name='Outros valores')
    observacao = models.TextField(blank=True, null=True, verbose_name='Observação')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.plano} - {self.ano} - {self.mes} - {self.valor_parcela}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Planos - Parcela', 'Planos - Parcelas'
        unique_together = (('plano', 'ano', 'mes'), ('plano', 'nome'))
        ordering = ['plano', 'ano', 'mes']

class tipo_evento(models.Model):
    id = models.AutoField(primary_key=True)
    nome = models.CharField(unique=True, max_length=50, verbose_name='Nome')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.nome}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Eventos - Tipo', 'Eventos - Tipos'
        ordering = ['nome']

class classificacao_evento(models.Model):
    id = models.AutoField(primary_key=True)
    nome = models.CharField(unique=True, max_length=50, verbose_name='Nome')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.nome}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Eventos - Classificação', 'Eventos - Classificações'
        ordering = ['nome']

class funcionario_camf(models.Model):
    id = models.AutoField(primary_key=True)
    usuario = models.ForeignKey(User, models.PROTECT, verbose_name='Usuário')
    nome = models.CharField(unique=True, max_length=30, verbose_name='Nome')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.nome}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Funcionário CAMF', 'Funcionários CAMF'
        ordering = ['nome']

class instituicao_evento(models.Model):
    id = models.AutoField(primary_key=True)
    nome = models.CharField(unique=True, max_length=50, verbose_name='Nome')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.nome}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Eventos - Instituição', 'Eventos - Instituições'
        ordering = ['nome']

class tipo_documento_evento(models.Model):
    id = models.AutoField(primary_key=True)
    nome = models.CharField(unique=True, max_length=50)
    nome_diretorio = models.CharField(unique=True, max_length=25)
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.nome}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Eventos - Tipo de documento', 'Eventos - Tipos de documentos'
        ordering = ['nome']

class classificacao_grupo_social(models.Model):
    id = models.AutoField(primary_key=True)
    nome = models.CharField(unique=True, max_length=50, verbose_name='Nome')
    observacao = models.TextField(blank=True, null=True, verbose_name='Observação')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.nome}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Associações, grupos ou coletividades - Classificação', 'Associações, grupos ou coletividades - Classificações'
        ordering = ['nome']

class tipo_ocorrencia_evento(models.Model):
    id = models.AutoField(primary_key=True)
    nome = models.CharField(unique=True, max_length=50, verbose_name='Tipo')
    dt_criacao = models.DateTimeField(auto_now_add=True)
    dt_atualizacao = models.DateTimeField(auto_now=True)
    def __str__(self):
        return f'{self.nome}'
    class Meta:
        managed, verbose_name, verbose_name_plural = True, 'Evento - Tipo de ocorrência', 'Eventos - Tipos de ocorrência'
        ordering = ['nome']
