"""
Registro declarativo das tabelas que as ATIs preenchem pelo portal — CRUD manual, grade tipo
planilha, upload de planilha (CSV/XLSX) ou upload do script SQL que a ATI já monta. Uma entrada
aqui define tudo que as views genéricas (`portal/views.py`), os parsers de segurança
(`portal/seguranca.py`) e o validador (`portal/importador.py`) precisam pra funcionar sem código
repetido por tabela.

Adicionar uma tabela nova = adicionar uma entrada aqui, não escrever view nova.

Três grupos (`grupo`), por ASSUNTO e não por app (ver comentário em GRUPOS):
- `orc`   — Orçamento: metas, atividades e o orçamento mês a mês.
- `acomp` — Acompanhamento: fornecedor e lançamento financeiro.
- `rh`    — RH: tudo sobre pessoas, das duas apps — funcionário, cargo, folha, custo, rateio,
            planejamento e timesheet.

Três modos de grade (`grade`):
- `'generica'` — uma linha da tela = uma linha no banco.
- `'meses'`    — uma linha da tela = chave + um valor por mês do ciclo; o salvamento gera **uma
                 linha no banco por mês**. É como o plano de trabalho já é montado.
- `None`       — sem grade (só formulário e upload). Usado só em `funcionario_custo`, que tem ~40
                 colunas de folha — ver `explicação/portal-fase2.md`.
"""

from ati_acomp.models import conta_bancaria, fornecedor, funcionario_cargo, funcionario_pagamento, lancamento, timesheet
from ati_camf.models import plano, regiao
from ati_orc.models import (atividade, funcionario, funcionario_custo, meta, orcamento_atividade,
                            orcamento_rubrica, planejamento_atividade, rateio_planejado)

# Três grupos, divididos por ASSUNTO — não pelo app em que a tabela mora (decisão do Paulo,
# 19/08). `funcionario` é `ati_orc_funcionario`, mas quem procura por funcionário procura em RH,
# não em Orçamento; obrigar a pessoa a saber o app para achar a tela é atrito à toa.
GRUPOS = (
    ('orc', 'Orçamento'),
    ('acomp', 'Acompanhamento'),
    ('rh', 'RH'),
)


class GradeMeses:
    """Configuração da grade mês a mês: a tela mostra a chave uma vez e um campo por mês; o
    salvamento explode isso em uma linha por mês no banco."""

    def __init__(self, campos_chave, campo_valor, rotulo_valor='Valor', defaults=None):
        self.campos_chave = campos_chave      # campos que identificam a linha da tela
        self.campo_valor = campo_valor        # campo que recebe o valor de cada mês
        self.rotulo_valor = rotulo_valor
        self.defaults = defaults or {}        # {attname: valor} aplicado em toda linha gerada


class Tabela:
    def __init__(self, slug, model, nome, tabela_sql, instituicao_lookup, campos_form,
                 exemplo_valores, fk_restritas=None, colunas_lista=None, ordering=None,
                 grupo='acomp', grade='generica', grade_meses=None, ajuda=''):
        self.slug = slug
        self.model = model
        self.nome = nome
        self.tabela_sql = tabela_sql  # nome real da tabela (app_label_model), pra validar o script SQL
        self.instituicao_lookup = instituicao_lookup  # caminho ORM até instituicao, a partir do model
        self.campos_form = campos_form  # campos expostos no ModelForm (sem id/instituicao/dt_criacao/dt_atualizacao)
        self.exemplo_valores = exemplo_valores  # dict {coluna_sql: valor} pro arquivo de exemplo (id/instituicao_id incluídos)
        self.fk_restritas = fk_restritas or {}  # {campo: callable(instituicao) -> queryset}
        self.colunas_lista = colunas_lista or campos_form[:6]  # campos mostrados na listagem
        self.ordering = ordering or ['-id']
        self.grupo = grupo
        self.grade = grade
        self.grade_meses = grade_meses
        self.ajuda = ajuda

    def queryset_da_instituicao(self, insts):
        """QuerySet do model filtrado pelas instituições (queryset de `instituicao`) do usuário."""
        return self.model.objects.filter(**{f'{self.instituicao_lookup}__in': insts}).order_by(*self.ordering)

    def instituicao_de(self, obj):
        """A instituição DONA da linha, seguindo `instituicao_lookup` pelos atributos do objeto —
        funciona também com objeto ainda não gravado, desde que as FKs estejam preenchidas.
        `None` quando alguma FK do caminho está vazia (a validação acusa isso por outro lado).

        É o dono que decide o bloco de id, e não quem está logado: a conta da CAMF enxerga as
        cinco instituições e não tem bloco próprio."""
        atual = obj
        for parte in self.instituicao_lookup.split('__'):
            try:
                atual = getattr(atual, parte)
            except Exception:  # RelatedObjectDoesNotExist: FK vazia ou apontando para o nada
                return None
            if atual is None:
                return None
        return atual

    @property
    def plano_lookup(self):
        """Caminho ORM até `plano`, para o filtro de plano da tela de preenchimento. `None` nas
        tabelas que não se dividem por plano (fornecedor e as de folha, que são por pessoa)."""
        nomes = {f.name for f in self.model._meta.fields}
        if 'plano' in nomes:
            return 'plano'
        if 'atividade' in nomes:
            return 'atividade__plano'
        return None

    @property
    def tem_instituicao_direta(self):
        return any(f.name == 'instituicao' for f in self.model._meta.get_fields())

    @property
    def tem_grade(self):
        return self.grade is not None

    @property
    def rotulo_grupo(self):
        return dict(GRUPOS).get(self.grupo, self.grupo)

    @property
    def rota_lista(self):
        """Nome da rota da listagem desta tabela. Cada grupo tem a sua URL e o seu template —
        `/portal/orcamento/<slug>/`, `/portal/acompanhamento/<slug>/`, `/portal/rh/<slug>/` —
        porque são assuntos diferentes para a ATI e o cabeçalho de um não serve para o outro.
        Use sempre `{% url t.rota_lista t.slug %}`, nunca a rota fixa."""
        return {
            'orc': 'portal:orcamento_tabela',
            'acomp': 'portal:acompanhamento_tabela',
            'rh': 'portal:rh_tabela',
        }[self.grupo]


def _planos_da_ati(inst):
    return plano.objects.filter(instituicao__in=inst)


def _metas_da_ati(inst):
    return meta.objects.filter(plano__instituicao__in=inst)


def _atividades_da_ati(inst):
    return atividade.objects.filter(plano__instituicao__in=inst)


def _funcionarios_da_ati(inst):
    return funcionario.objects.filter(instituicao__in=inst)


def _regioes_da_ati(inst):
    """As regiões que a ATI de fato atende, por `instituicao_regiao`.

    Três das quatro ATIs têm UMA região só (NACAB R3, IBGP R1, ADAI R2) — para elas o seletor
    oferecia cinco opções com uma única resposta possível, digitada linha a linha. Só o Guaicuy
    tem duas (R4 e R5).

    E o ganho maior não é na tela: `validar_linhas` usa `fk_restritas` para checar as FKs do
    arquivo importado. Sem isto, um script da NACAB com `regiao_id=5` era **aceito em silêncio**,
    e a atividade nascia na região de outra assessoria.
    """
    return regiao.objects.filter(instituicao_regiao__instituicao__in=inst).distinct()


TABELAS = {
    # ------------------------------------------------------------------ ati_orc (Fase 2)
    'meta': Tabela(
        slug='meta',
        model=meta,
        nome='Meta',
        tabela_sql='ati_orc_meta',
        instituicao_lookup='plano__instituicao',
        grupo='orc',
        campos_form=['plano', 'codigo_local', 'descricao', 'observacao'],
        exemplo_valores={
            'id': '9000001', 'plano_id': '4', 'codigo_local': 'M1',
            'descricao': 'Assessoria técnica às comissões de atingidos', 'observacao': '',
        },
        fk_restritas={'plano': _planos_da_ati},
        colunas_lista=['plano', 'codigo_local', 'descricao'],
        ordering=['plano', 'codigo_local'],
        ajuda='As metas vêm prontas do plano de trabalho oficial — a numeração (código) é a do '
              'próprio plano da ATI, única dentro de cada plano.',
    ),
    'atividade': Tabela(
        slug='atividade',
        model=atividade,
        nome='Atividade',
        tabela_sql='ati_orc_atividade',
        instituicao_lookup='plano__instituicao',
        grupo='orc',
        campos_form=['plano', 'meta', 'regiao', 'codigo', 'dt_inicio', 'dt_fim', 'descricao',
                     'descricao_metodologica', 'situacao_atividade', 'classificacao_atividade',
                     'indica_ausencia_produto', 'indica_ausencia_indicador', 'observacao'],
        exemplo_valores={
            'id': '9000001', 'plano_id': '4', 'meta_id': '9000001', 'regiao_id': '3',
            'codigo': 'MA01', 'dt_inicio': '2026-05-01', 'dt_fim': '2027-08-31',
            'descricao': 'Mobilização e assessoria às comissões',
            'descricao_metodologica': '', 'situacao_atividade_id': '1', 'classificacao_atividade_id': '1',
            'indica_ausencia_produto': '0', 'indica_ausencia_indicador': '0',
            'observacao': '',
        },
        fk_restritas={'plano': _planos_da_ati, 'meta': _metas_da_ati,
                      'regiao': _regioes_da_ati},
        colunas_lista=['codigo', 'descricao', 'plano', 'meta', 'situacao_atividade'],
        ordering=['plano', 'codigo'],
        ajuda='Cada atividade pertence a um plano e a uma única meta — é essa regra que permite '
              'somar o custo por meta. A descrição é única dentro do plano.',
    ),
    'orcamento_rubrica': Tabela(
        slug='orcamento_rubrica',
        model=orcamento_rubrica,
        nome='Orçamento por rubrica',
        tabela_sql='ati_orc_orcamento_rubrica',
        instituicao_lookup='plano__instituicao',
        grupo='orc',
        campos_form=['plano', 'ano', 'mes', 'nivel_1', 'nivel_2', 'nivel_3', 'rubrica_padrao',
                     'valor', 'valor_nao_alocado_atividades', 'observacao'],
        exemplo_valores={
            'id': '9000001', 'plano_id': '4', 'ano': '2026', 'mes': '5',
            'nivel_1': '2 - DESPESAS ADMINISTRATIVAS', 'nivel_2': '2.10 - Escritórios',
            'nivel_3': '2.10 Locação e condomínio dos escritórios', 'rubrica_padrao_id': '9',
            'valor': '12500.00', 'valor_nao_alocado_atividades': '0.00', 'observacao': '',
        },
        fk_restritas={'plano': _planos_da_ati},
        colunas_lista=['plano', 'ano', 'mes', 'nivel_3', 'rubrica_padrao', 'valor'],
        ordering=['plano', 'ano', 'mes', 'nivel_3'],
        grade='meses',
        grade_meses=GradeMeses(
            campos_chave=['plano', 'nivel_1', 'nivel_2', 'nivel_3', 'rubrica_padrao'],
            campo_valor='valor',
            rotulo_valor='Valor (R$)',
            defaults={'valor_nao_alocado_atividades': '0'},
        ),
        ajuda='Os três níveis são a taxonomia da própria ATI (fiel ao plano de trabalho); a '
              'rubrica padrão é a classificação grossa da CAMF, só pro rollup. Único por '
              'plano + ano + mês + nível 3.',
    ),
    'orcamento_atividade': Tabela(
        slug='orcamento_atividade',
        model=orcamento_atividade,
        nome='Orçamento por atividade',
        tabela_sql='ati_orc_orcamento_atividade',
        instituicao_lookup='atividade__plano__instituicao',
        grupo='orc',
        campos_form=['atividade', 'rubrica_padrao', 'ano', 'mes', 'valor', 'observacao'],
        exemplo_valores={
            'id': '9000001', 'atividade_id': '9000001', 'rubrica_padrao_id': '9',
            'ano': '2026', 'mes': '5', 'valor': '4300.00', 'observacao': '',
        },
        fk_restritas={'atividade': _atividades_da_ati},
        colunas_lista=['atividade', 'rubrica_padrao', 'ano', 'mes', 'valor'],
        ordering=['atividade', 'ano', 'mes'],
        grade='meses',
        grade_meses=GradeMeses(
            campos_chave=['atividade', 'rubrica_padrao'],
            campo_valor='valor',
            rotulo_valor='Valor (R$)',
        ),
        ajuda='Mesmo dinheiro do orçamento por rubrica, visto por outro eixo — não some os dois. '
              'Único por atividade + rubrica padrão + ano + mês.',
    ),
    'funcionario_custo': Tabela(
        slug='funcionario_custo',
        model=funcionario_custo,
        nome='Funcionário — Custo (folha)',
        tabela_sql='ati_orc_funcionario_custo',
        instituicao_lookup='funcionario__instituicao',
        grupo='rh',
        campos_form=['funcionario', 'ano', 'mes', 'carga_horaria', 'cargo', 'indica_chefia',
                     'cargo_padrao', 'cbo', 'perc_atuacao_acordo', 'departamento', 'equipe',
                     'classificacao_rh', 'salario_base_bruto', 'gratificacao_comissao_bruto',
                     'outros_proventos_bruto', 'total_proventos_bruto', 'inss_empregado', 'irrf',
                     'plano_odontologico_empregado', 'plano_saude_empregado', 'seguro_vida_empregado',
                     'vale_alimentacao_empregado', 'vale_transporte_empregado', 'outros_descontos_empregado',
                     'total_proventos_liquido', 'plano_odontologico_empresa', 'plano_saude_empresa',
                     'seguro_vida_empresa', 'vale_alimentacao_empresa', 'vale_transporte_empresa',
                     'outros_descontos_empresa', 'inss_patronal', 'inss_terceiros', 'inss_rat', 'fgts',
                     'multa_fgts', 'pis_folha', 'total_proventos_salario', 'n13_salario_bruto_com_encargos',
                     'n_1_3_ferias_bruto_com_encargos', 'aviso_previo_proporcional',
                     'aviso_previo_bruto_com_encargos', 'observacao'],
        exemplo_valores={
            'id': '9000001', 'funcionario_id': '9000001', 'ano': '2026', 'mes': '5',
            'carga_horaria': '200', 'cargo': 'Analista Administrativo', 'indica_chefia': '0',
            'cargo_padrao_id': '2', 'cbo_id': '1', 'perc_atuacao_acordo': '100.00',
            'departamento': 'Administrativo', 'equipe': 'Gestao', 'classificacao_rh_id': '1',
            'salario_base_bruto': '6200.00', 'total_proventos_bruto': '6200.00',
            'total_proventos_liquido': '5100.00', 'total_proventos_salario': '8350.00',
            'observacao': '',
        },
        fk_restritas={'funcionario': _funcionarios_da_ati},
        colunas_lista=['funcionario', 'ano', 'mes', 'cargo', 'total_proventos_bruto'],
        ordering=['funcionario', 'ano', 'mes'],
        grade=None,  # ~40 colunas de folha — grade fica ilegível. Ver explicação/portal-fase2.md
        ajuda='São ~40 colunas de folha de pagamento — esta é a única tabela do portal sem grade: '
              'use o envio de planilha (XLSX/CSV) ou o script SQL. O formulário existe pra '
              'corrigir uma linha pontual.',
    ),
    'rateio_planejado': Tabela(
        slug='rateio_planejado',
        model=rateio_planejado,
        nome='Rateio planejado de RH',
        tabela_sql='ati_orc_rateio_planejado',
        instituicao_lookup='funcionario__instituicao',
        grupo='rh',
        campos_form=['funcionario', 'plano', 'percentual', 'observacao'],
        exemplo_valores={
            'id': '9000001', 'funcionario_id': '9000001', 'plano_id': '4',
            'percentual': '60.00', 'observacao': '',
        },
        fk_restritas={'funcionario': _funcionarios_da_ati, 'plano': _planos_da_ati},
        colunas_lista=['funcionario', 'plano', 'percentual'],
        ordering=['funcionario', 'plano'],
        ajuda='Percentual de rateio do funcionário entre os planos. Os percentuais de uma mesma '
              'pessoa podem não somar 100% — ela pode ter uma fatia no plano do Processo, que a '
              'CAMF não detalha aqui.',
    ),
    'planejamento_atividade': Tabela(
        slug='planejamento_atividade',
        model=planejamento_atividade,
        nome='Planejamento de RH por atividade',
        tabela_sql='ati_orc_planejamento_atividade',
        instituicao_lookup='atividade__plano__instituicao',
        grupo='rh',
        campos_form=['atividade', 'funcionario', 'ano', 'mes', 'carga_horaria', 'observacao'],
        exemplo_valores={
            'id': '9000001', 'atividade_id': '9000001', 'funcionario_id': '9000001',
            'ano': '2026', 'mes': '5', 'carga_horaria': '40.0000', 'observacao': '',
        },
        fk_restritas={'atividade': _atividades_da_ati, 'funcionario': _funcionarios_da_ati},
        colunas_lista=['atividade', 'funcionario', 'ano', 'mes', 'carga_horaria'],
        ordering=['atividade', 'ano', 'mes'],
        grade='meses',
        grade_meses=GradeMeses(
            campos_chave=['atividade', 'funcionario'],
            campo_valor='carga_horaria',
            rotulo_valor='Horas',
        ),
        ajuda='Horas planejadas de cada pessoa em cada atividade, mês a mês. Único por '
              'atividade + funcionário + ano + mês.',
    ),

    # ------------------------------------------------------------------ ati_acomp (já existia)
    'fornecedor': Tabela(
        slug='fornecedor',
        model=fornecedor,
        nome='Fornecedor',
        tabela_sql='ati_acomp_fornecedor',
        instituicao_lookup='instituicao',
        campos_form=['cnpj', 'nome', 'endereco', 'cidade', 'sigla_estado', 'cep', 'observacao'],
        exemplo_valores={
            'id': '9000001', 'cnpj': '12345678000199', 'nome': 'Papelaria Central Ltda',
            'endereco': 'Rua Exemplo, 100', 'cidade': 'Belo Horizonte', 'sigla_estado': 'MG',
            'cep': '30000000', 'observacao': '',
        },
        grupo='acomp',
        colunas_lista=['nome', 'cnpj', 'cidade', 'sigla_estado'],
    ),
    'funcionario': Tabela(
        slug='funcionario',
        model=funcionario,
        nome='Funcionário',
        tabela_sql='ati_orc_funcionario',
        instituicao_lookup='instituicao',
        campos_form=['identificador', 'dt_contratacao', 'dt_demissao', 'tipo_demissao',
                     'saldo_anterior_13', 'saldo_anterior_ferias', 'saldo_anterior_rescisao',
                     'saldo_anterior_total', 'observacao'],
        exemplo_valores={
            'id': '9000001', 'identificador': '123', 'dt_contratacao': '2025-08-01',
            'dt_demissao': None, 'tipo_demissao_id': None,
            'saldo_anterior_13': '0.00', 'saldo_anterior_ferias': '0.00',
            'saldo_anterior_rescisao': '0.00', 'saldo_anterior_total': '0.00', 'observacao': '',
        },
        grupo='rh',
        colunas_lista=['identificador', 'dt_contratacao', 'dt_demissao'],
    ),
    'funcionario_cargo': Tabela(
        slug='funcionario_cargo',
        model=funcionario_cargo,
        nome='Funcionário — Cargo',
        tabela_sql='ati_acomp_funcionario_cargo',
        instituicao_lookup='funcionario__instituicao',
        campos_form=['funcionario', 'ano', 'mes', 'cargo', 'cargo_padrao', 'cbo', 'carga_horaria',
                     'perc_atuacao_acordo', 'classificacao_rh', 'indica_chefia', 'departamento', 'equipe', 'observacao'],
        exemplo_valores={
            'id': '9000001', 'funcionario_id': '9000001', 'ano': '2025', 'mes': '9',
            'cargo': 'Analista Administrativo', 'cargo_padrao_id': '2', 'cbo_id': '1',
            'carga_horaria': '200', 'perc_atuacao_acordo': '100.00', 'classificacao_rh_id': '1',
            'indica_chefia': '0', 'departamento': 'Financeiro', 'equipe': 'Gestão', 'observacao': '',
        },
        fk_restritas={'funcionario': _funcionarios_da_ati},
        grupo='rh',
        colunas_lista=['funcionario', 'ano', 'mes', 'cargo', 'classificacao_rh'],
    ),
    'funcionario_pagamento': Tabela(
        slug='funcionario_pagamento',
        model=funcionario_pagamento,
        nome='Funcionário — Pagamento',
        tabela_sql='ati_acomp_funcionario_pagamento',
        instituicao_lookup='funcionario__instituicao',
        campos_form=['funcionario', 'ano', 'mes', 'indica_apropriacao_atividade', 'total_proventos_bruto',
                     'beneficios_empregado', 'encargos_patronal', 'n13_proporcional_bruto_com_encargos',
                     'n_1_3_ferias_proporcional_bruto_com_encargos', 'aviso_previo_proporcional_bruto_com_encargos',
                     'total_custo_rh', 'outros_descontos_empregado', 'valor_total_rescisao',
                     'valor_total_pago_13', 'valor_total_pago_ferias', 'valor_total_pago_rescisao',
                     'valor_total_pago', 'valor_usado_saldo_anterior_13', 'valor_usado_saldo_anterior_ferias',
                     'valor_usado_saldo_anterior_rescisao', 'valor_usado_saldo_anterior_total', 'observacao'],
        exemplo_valores={
            'id': '9000001', 'funcionario_id': '9000001', 'ano': '2025', 'mes': '9',
            'indica_apropriacao_atividade': '1', 'total_proventos_bruto': '6200.00',
            'beneficios_empregado': '350.00', 'encargos_patronal': '1800.00',
            'n13_proporcional_bruto_com_encargos': '0.00', 'n_1_3_ferias_proporcional_bruto_com_encargos': '0.00',
            'aviso_previo_proporcional_bruto_com_encargos': '0.00', 'total_custo_rh': '8350.00',
            'outros_descontos_empregado': '0.00', 'valor_total_rescisao': '0.00',
            'valor_total_pago_13': '0.00', 'valor_total_pago_ferias': '0.00', 'valor_total_pago_rescisao': '0.00',
            'valor_total_pago': '6200.00', 'valor_usado_saldo_anterior_13': '0.00',
            'valor_usado_saldo_anterior_ferias': '0.00', 'valor_usado_saldo_anterior_rescisao': '0.00',
            'valor_usado_saldo_anterior_total': '0.00', 'observacao': '',
        },
        fk_restritas={'funcionario': _funcionarios_da_ati},
        grupo='rh',
        colunas_lista=['funcionario', 'ano', 'mes', 'total_proventos_bruto', 'total_custo_rh'],
    ),
    'timesheet': Tabela(
        slug='timesheet',
        model=timesheet,
        nome='Timesheet',
        tabela_sql='ati_acomp_timesheet',
        instituicao_lookup='funcionario__instituicao',
        campos_form=['funcionario', 'atividade', 'dt_timesheet', 'horas_realizadas'],
        exemplo_valores={
            'id': '9000001', 'funcionario_id': '9000001', 'atividade_id': '9000001',
            'dt_timesheet': '2025-09-05', 'horas_realizadas': '4.00',
        },
        fk_restritas={
            'funcionario': _funcionarios_da_ati,
            'atividade': _atividades_da_ati,
        },
        grupo='rh',
        colunas_lista=['dt_timesheet', 'funcionario', 'atividade', 'horas_realizadas'],
    ),
    'lancamento': Tabela(
        slug='lancamento',
        model=lancamento,
        nome='Lançamento financeiro',
        tabela_sql='ati_acomp_lancamento',
        # Escopado por ATIVIDADE, não por conta bancária — mudou em 22/09/2026.
        #
        # Era `conta_bancaria__plano__instituicao`, e isso deixou de funcionar em 14/09, quando
        # `lancamento.conta_bancaria` virou opcional. O filtro de `queryset_da_instituicao` é um
        # `filter(...__in=insts)`, ou seja, INNER JOIN: com a conta nula a linha não sobrevive ao
        # join. O lançamento GRAVAVA com sucesso e depois sumia — da listagem, do editar e do
        # apagar (views.py:242, 385 e 405 passam todos por aqui), para a ATI e para a CAMF, sem
        # erro nenhum na tela.
        #
        # `atividade` é obrigatória e leva ao mesmo dono pelo mesmo `plano`, então o escopo é
        # idêntico para quem preenche a conta — e passa a existir para quem não preenche.
        instituicao_lookup='atividade__plano__instituicao',
        campos_form=['conta_bancaria', 'descricao', 'dt_lancamento', 'competencia', 'fornecedor',
                     'num_documento', 'valor_lancamento', 'indica_dispendio', 'rubrica_ati',
                     'rubrica_padrao', 'atividade', 'valor_atividade', 'observacao'],
        exemplo_valores={
            'id': '9000001', 'conta_bancaria_id': '1', 'descricao': 'Material de escritório',
            'dt_lancamento': '2025-09-10', 'competencia': '202509', 'fornecedor_id': '1',
            'num_documento': 'NF-00123', 'valor_lancamento': '800.00', 'indica_dispendio': '1',
            'rubrica_ati': '1.2 - Material de Consumo e Expediente', 'rubrica_padrao_id': '5',
            'atividade_id': '9000001', 'valor_atividade': '800.00', 'observacao': '',
        },
        fk_restritas={
            'conta_bancaria': lambda inst: conta_bancaria.objects.filter(plano__instituicao__in=inst),
            'fornecedor': lambda inst: fornecedor.objects.filter(instituicao__in=inst),
            'atividade': _atividades_da_ati,
        },
        grupo='acomp',
        colunas_lista=['dt_lancamento', 'descricao', 'fornecedor', 'valor_lancamento'],
    ),
}


def tabelas_do_grupo(grupo):
    return [t for t in TABELAS.values() if t.grupo == grupo]


def get_tabela_ou_404(slug):
    from django.http import Http404
    t = TABELAS.get(slug)
    if t is None:
        raise Http404(f'Tabela "{slug}" não existe no portal.')
    return t
