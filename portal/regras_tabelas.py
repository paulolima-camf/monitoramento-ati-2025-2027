# -*- coding: utf-8 -*-
"""Regras de conteúdo das tabelas que as ATIs enviam (script SQL, CSV, XLSX e a grade do portal).

POR QUE ESTE MÓDULO EXISTE (auditoria de 21/10/2026 — demandas.md, itens H e I)
------------------------------------------------------------------------------
O envio já barrava tudo que não fosse INSERT e toda FK falsa ou de outra ATI (21 ataques, nenhum
passou). O que passava era o CONTEÚDO: mês 13, valor negativo, percentual de 250%, conta que não
fecha, horas que somam mais que o dia. As regras moram AQUI, num lugar só, e têm dois usos:
  · `portal/importador.py` — antes de gravar, nos quatro caminhos de entrada;
  · `manage.py limpar_dados_fora_das_regras` — o mesmo critério para o que já está no banco.

ERRO × ALERTA (decisão do Paulo, 21/10/2026): bloqueia só o que quebra o dado — conta que não
fecha, valor impossível, soma que estoura. O que é só "fora de época" (dia trabalhado fora do
período da atividade, mês fora do contrato do funcionário, data no futuro) SOBE, com alerta.

Cada achado diz o QUE está errado e COMO corrigir — a tela junta os dois (item I.1).

Nenhuma mudança de schema: as tabelas do contrato com as ATIs ficam como estão.
"""
import datetime
import re
from collections import defaultdict, namedtuple
from decimal import Decimal

from django.db import models as djm
from django.db.models import Sum

CICLO_INICIO = datetime.date(2025, 1, 1)
CICLO_FIM = datetime.date(2027, 12, 31)
HORAS_MAX_DIA = Decimal('24')
TOLERANCIA = Decimal('0.01')

# Percentuais vêm na escala 0-100 (medido em 21/10: rateio de 8 a 62, atuação no acordo 70).
CAMPOS_PERCENTUAL = {'percentual', 'perc_atuacao_acordo'}

# Datas que precisam cair dentro do ciclo. `funcionario.dt_contratacao` fica de fora de
# propósito: quem foi contratado antes de 2025 e segue trabalhando no ciclo é caso normal.
DATAS_NO_CICLO = {
    'atividade': ('dt_inicio', 'dt_fim'),
    'timesheet': ('dt_timesheet',),
    'lancamento': ('dt_lancamento',),
    'funcionario': ('dt_demissao',),
}

UFS = {'AC', 'AL', 'AP', 'AM', 'BA', 'CE', 'DF', 'ES', 'GO', 'MA', 'MT', 'MS', 'MG', 'PA', 'PB',
       'PR', 'PE', 'PI', 'RJ', 'RN', 'RS', 'RO', 'RR', 'SC', 'SP', 'SE', 'TO'}

DESCONTOS_EMPREGADO = ('inss_empregado', 'irrf', 'plano_odontologico_empregado', 'plano_saude_empregado',
                       'seguro_vida_empregado', 'vale_alimentacao_empregado', 'vale_transporte_empregado',
                       'outros_descontos_empregado')

ERRO, ALERTA = 'erro', 'alerta'

# `chave` identifica a REGRA (não o valor) — é por ela que a tela agrupa o mesmo problema
# repetido em 300 linhas num item só.
Achado = namedtuple('Achado', 'campo chave mensagem como_corrigir nivel')

_BR = '%d/%m/%Y'


def _dt(valor):
    if isinstance(valor, datetime.datetime):
        return valor.date()
    if isinstance(valor, datetime.date):
        return valor
    return None


def _n(valor):
    return Decimal(valor) if valor not in (None, '') else Decimal('0')


def _campos_numericos(model):
    return [f for f in model._meta.fields
            if isinstance(f, (djm.DecimalField, djm.IntegerField, djm.FloatField))
            and not f.is_relation and f.name != 'id']


# --------------------------------------------------------------------------- CNPJ

def _valor_cnpj(c):
    return ord(c) - 48   # '0'..'9' -> 0..9 ; 'A'..'Z' -> 17..42 (regra da Receita, IN RFB 2.229/2024)


def cnpj_valido(cnpj):
    """CNPJ numérico OU alfanumérico (emitido desde julho/2026): 12 posições [0-9A-Z] + 2 dígitos
    verificadores numéricos, módulo 11 com pesos 2-9 sobre (código ASCII − 48). Espera o valor já
    sem máscara e em maiúsculas (ver `normalizar`). Os CNPJs numéricos antigos continuam válidos
    pela mesma conta — um algoritmo só para os dois formatos."""
    if not re.fullmatch(r'[0-9A-Z]{12}[0-9]{2}', cnpj or '') or len(set(cnpj)) == 1:
        return False
    for tamanho in (12, 13):
        pesos = list(range(tamanho - 7, 1, -1)) + list(range(9, 1, -1))
        soma = sum(_valor_cnpj(c) * p for c, p in zip(cnpj[:tamanho], pesos))
        resto = soma % 11
        if int(cnpj[tamanho]) != (0 if resto < 2 else 11 - resto):
            return False
    return True


def normalizar(slug, obj):
    """Limpa formatação ANTES das regras: a ATI manda CNPJ com máscara, CEP com hífen, UF em
    minúscula — nada disso é erro, é só formato. Grava a forma limpa."""
    if slug == 'fornecedor':
        if obj.cnpj:
            obj.cnpj = re.sub(r'[\s./-]', '', obj.cnpj).upper()
        if obj.cep:
            obj.cep = re.sub(r'\D', '', str(obj.cep))
        if obj.sigla_estado:
            obj.sigla_estado = obj.sigla_estado.strip().upper()


# --------------------------------------------------------------------------- regras por linha

def achados_da_linha(slug, obj):
    """Tudo o que a linha quebra, por si só. Lista de `Achado`."""
    a = []

    def erro(campo, chave, msg, corrigir):
        a.append(Achado(campo, chave, msg, corrigir, ERRO))

    def alerta(campo, chave, msg, corrigir=''):
        a.append(Achado(campo, chave, msg, corrigir, ALERTA))

    # Texto obrigatório só com espaços passa pela checagem de "em branco" do Django.
    for f in type(obj)._meta.fields:
        if isinstance(f, (djm.CharField, djm.TextField)) and not f.blank:
            v = getattr(obj, f.attname)
            if isinstance(v, str) and v and not v.strip():
                erro(f.name, f'{f.name}_vazio', f'{f.name} está só com espaços.', 'Preencha o campo com o texto.')

    for f in _campos_numericos(type(obj)):
        v = getattr(obj, f.attname)
        if v is None:
            continue
        if f.name == 'mes':
            if not 1 <= int(v) <= 12:
                erro('mes', 'mes_faixa', f'o valor {v} não é um mês.', 'Use um número de 1 a 12.')
        elif f.name == 'ano':
            if not CICLO_INICIO.year <= int(v) <= CICLO_FIM.year:
                erro('ano', 'ano_ciclo', f'o ano {v} está fora do ciclo.',
                     f'Use um ano de {CICLO_INICIO.year} a {CICLO_FIM.year}.')
        elif v < 0:
            erro(f.name, f'{f.name}_negativo', f'{f.name} está negativo ({v}).',
                 'Valor negativo não é aceito — informe o valor positivo.')
        elif f.name in CAMPOS_PERCENTUAL and v > 100:
            erro(f.name, f'{f.name}_acima_100', f'{f.name} = {v} passa de 100.',
                 'Informe o percentual de 0 a 100.')

    for campo in DATAS_NO_CICLO.get(slug, ()):
        d = _dt(getattr(obj, campo, None))
        if d is not None and not CICLO_INICIO <= d <= CICLO_FIM:
            erro(campo, f'{campo}_ciclo', f'{campo} ({d:{_BR}}) está fora do ciclo.',
                 f'Use uma data de {CICLO_INICIO:{_BR}} a {CICLO_FIM:{_BR}}.')

    hoje = datetime.date.today()
    if slug in ('timesheet', 'lancamento'):
        campo = 'dt_timesheet' if slug == 'timesheet' else 'dt_lancamento'
        d = _dt(getattr(obj, campo))
        if d and d > hoje:
            alerta(campo, f'{campo}_futuro', f'{campo} ({d:{_BR}}) é uma data futura.',
                   'Confira se a data está certa.')

    if slug == 'atividade':
        ini, fim = _dt(obj.dt_inicio), _dt(obj.dt_fim)
        if ini and fim and fim < ini:
            erro('dt_fim', 'atividade_datas', f'dt_fim ({fim:{_BR}}) é anterior a dt_inicio ({ini:{_BR}}).',
                 'Inverta as datas ou corrija a que estiver errada.')
        if obj.meta_id and obj.plano_id:
            from ati_orc.models import meta
            plano_da_meta = meta.objects.filter(pk=obj.meta_id).values_list('plano_id', flat=True).first()
            if plano_da_meta is not None and plano_da_meta != obj.plano_id:
                erro('meta', 'atividade_meta_plano', f'a meta (id={obj.meta_id}) é de outro plano de trabalho.',
                     'Use uma meta do mesmo plano da atividade (mesmo plano_id).')
        if not (obj.codigo or '').strip():
            erro('codigo', 'atividade_codigo', 'a atividade está sem código.',
                 'Informe o código da atividade como está no plano de trabalho (ex.: MA04) — é por ele '
                 'que os espaços participativos encontram a atividade.')

    if slug == 'funcionario':
        cont, dem = _dt(obj.dt_contratacao), _dt(obj.dt_demissao)
        if cont and dem and dem < cont:
            erro('dt_demissao', 'funcionario_datas', f'dt_demissao ({dem:{_BR}}) é anterior a dt_contratacao ({cont:{_BR}}).',
                 'Corrija a data que estiver errada.')
        if bool(obj.dt_demissao) != bool(obj.tipo_demissao_id):
            erro('tipo_demissao', 'funcionario_demissao_par', 'dt_demissao e tipo_demissao têm que vir juntos.',
                 'Preencha os dois (funcionário desligado) ou deixe os dois vazios.')
        soma = _n(obj.saldo_anterior_13) + _n(obj.saldo_anterior_ferias) + _n(obj.saldo_anterior_rescisao)
        if abs(soma - _n(obj.saldo_anterior_total)) > TOLERANCIA:
            erro('saldo_anterior_total', 'funcionario_saldo_total',
                 f'saldo_anterior_total ({_n(obj.saldo_anterior_total)}) não é a soma de 13º + férias + rescisão ({soma}).',
                 'Corrija o total ou as parcelas.')

    if slug == 'funcionario_custo':
        # ALERTA, não erro (medido em 21/10, 931 linhas): em 33 o bruto vem MENOR que a soma das
        # parcelas, sempre nesse sentido, e o líquido preenchido (28 linhas) nunca fecha com bruto
        # menos descontos. É padrão, não engano de digitação — a ATI usa uma fórmula que estas
        # colunas não capturam. Bloquear recusaria envio correto; a fórmula fica para confirmar
        # com o financeiro (Josi/Carlos) antes de virar erro.
        bruto = _n(obj.salario_base_bruto) + _n(obj.gratificacao_comissao_bruto) + _n(obj.outros_proventos_bruto)
        if abs(bruto - _n(obj.total_proventos_bruto)) > TOLERANCIA:
            alerta('total_proventos_bruto', 'custo_bruto',
                 f'total_proventos_bruto ({_n(obj.total_proventos_bruto)}) não é salário base + gratificação + '
                 f'outros proventos ({bruto}).', 'Corrija o total ou as parcelas.')
        # Medido em 21/10: as ATIs mandam o líquido sempre 0 — só confere quando vier preenchido.
        liquido = _n(obj.total_proventos_liquido)
        if liquido != 0:
            esperado = _n(obj.total_proventos_bruto) - sum(_n(getattr(obj, c)) for c in DESCONTOS_EMPREGADO)
            if abs(esperado - liquido) > TOLERANCIA:
                alerta('total_proventos_liquido', 'custo_liquido',
                     f'total_proventos_liquido ({liquido}) não é o bruto menos os descontos do empregado ({esperado}).',
                     'Corrija o líquido, ou deixe 0 se não calcula.')

    if slug == 'funcionario_pagamento':
        soma = (_n(obj.valor_usado_saldo_anterior_13) + _n(obj.valor_usado_saldo_anterior_ferias)
                + _n(obj.valor_usado_saldo_anterior_rescisao))
        if abs(soma - _n(obj.valor_usado_saldo_anterior_total)) > TOLERANCIA:
            erro('valor_usado_saldo_anterior_total', 'pagamento_saldo_total',
                 f'valor_usado_saldo_anterior_total ({_n(obj.valor_usado_saldo_anterior_total)}) não é a soma '
                 f'de 13º + férias + rescisão ({soma}).', 'Corrija o total ou as parcelas.')

    if slug == 'orcamento_rubrica' and _n(obj.valor_nao_alocado_atividades) > _n(obj.valor):
        erro('valor_nao_alocado_atividades', 'rubrica_nao_alocado',
             f'valor_nao_alocado_atividades ({obj.valor_nao_alocado_atividades}) passa do valor da rubrica ({obj.valor}).',
             'O valor não alocado é uma parte do valor da rubrica — não pode ser maior que ele.')

    if slug == 'timesheet' and obj.horas_realizadas is not None and obj.horas_realizadas <= 0:
        erro('horas_realizadas', 'timesheet_zero', 'horas_realizadas está zerado.',
             'Envie só os dias com horas trabalhadas (maior que zero).')

    if slug == 'lancamento':
        if obj.valor_lancamento is not None and obj.valor_lancamento == 0:
            erro('valor_lancamento', 'lancamento_zero', 'valor_lancamento está zerado.',
                 'Informe o valor do lançamento (maior que zero).')
        if (obj.valor_atividade is not None and obj.valor_lancamento is not None
                and obj.valor_atividade > obj.valor_lancamento):
            erro('valor_atividade', 'lancamento_atividade_maior',
                 f'valor_atividade ({obj.valor_atividade}) passa do valor_lancamento ({obj.valor_lancamento}).',
                 'A parte da atividade não pode ser maior que o lançamento inteiro.')

    if slug == 'fornecedor':
        if obj.cnpj and not cnpj_valido(obj.cnpj):
            erro('cnpj', 'fornecedor_cnpj', f'o CNPJ {obj.cnpj} não é válido (dígito verificador não confere).',
                 'Confira o número no cartão CNPJ. Desde julho/2026 o CNPJ pode ter letras nas 12 '
                 'primeiras posições — elas são aceitas.')
        if obj.sigla_estado and obj.sigla_estado not in UFS:
            erro('sigla_estado', 'fornecedor_uf', f'"{obj.sigla_estado}" não é uma UF.', 'Use a sigla do estado (ex.: MG).')
        if obj.cep and not re.fullmatch(r'\d{8}', obj.cep):
            erro('cep', 'fornecedor_cep', f'o CEP {obj.cep} não tem 8 dígitos.', 'Informe o CEP completo (ex.: 30130-000).')

    # Fora de época = alerta (decisão do Paulo): sobe, mas avisa.
    a.extend(_alertas_de_periodo(slug, obj))
    return a


def _alertas_de_periodo(slug, obj):
    from ati_orc.models import atividade, funcionario
    a = []

    def fora_da_atividade(data_ini, data_fim, campo, rotulo):
        ativ = atividade.objects.filter(pk=obj.atividade_id).values('dt_inicio', 'dt_fim').first()
        if ativ and data_ini and (data_fim < ativ['dt_inicio'] or data_ini > ativ['dt_fim']):
            a.append(Achado(campo, f'{slug}_fora_atividade',
                            f'{rotulo} fora do período da atividade ({ativ["dt_inicio"]:{_BR}} a {ativ["dt_fim"]:{_BR}}).',
                            'Confira se a atividade ou a data estão certas.', ALERTA))

    def fora_do_contrato(data_ini, data_fim, campo, rotulo):
        f = funcionario.objects.filter(pk=obj.funcionario_id).values('dt_contratacao', 'dt_demissao').first()
        if not f or not data_ini:
            return
        if (f['dt_contratacao'] and data_fim < f['dt_contratacao']) or (f['dt_demissao'] and data_ini > f['dt_demissao']):
            a.append(Achado(campo, f'{slug}_fora_contrato', f'{rotulo} fora do período de contrato do funcionário.',
                            'Confira a data ou o funcionário.', ALERTA))

    def mes(obj_):
        if obj_.ano and obj_.mes and 1 <= int(obj_.mes) <= 12:
            ini = datetime.date(int(obj_.ano), int(obj_.mes), 1)
            fim = (ini.replace(day=28) + datetime.timedelta(days=4)).replace(day=1) - datetime.timedelta(days=1)
            return ini, fim
        return None, None

    if slug == 'timesheet':
        d = _dt(obj.dt_timesheet)
        if obj.atividade_id:
            fora_da_atividade(d, d, 'dt_timesheet', 'dia trabalhado')
        if obj.funcionario_id:
            fora_do_contrato(d, d, 'dt_timesheet', 'dia trabalhado')
    elif slug == 'lancamento' and obj.atividade_id:
        d = _dt(obj.dt_lancamento)
        fora_da_atividade(d, d, 'dt_lancamento', 'lançamento')
    elif slug in ('funcionario_custo', 'funcionario_cargo', 'funcionario_pagamento', 'planejamento_atividade'):
        ini, fim = mes(obj)
        if obj.funcionario_id:
            fora_do_contrato(ini, fim, 'mes', 'mês')
        if slug == 'planejamento_atividade' and obj.atividade_id:
            fora_da_atividade(ini, fim, 'mes', 'mês planejado')
    elif slug == 'orcamento_atividade' and obj.atividade_id:
        ini, fim = mes(obj)
        fora_da_atividade(ini, fim, 'mes', 'mês orçado')
    return a


def violacoes(slug, obj):
    """Só os ERROS da linha, como `(campo, mensagem)` — usado pela limpeza do banco."""
    return [(x.campo, f'{x.mensagem} {x.como_corrigir}'.strip()) for x in achados_da_linha(slug, obj) if x.nivel == ERRO]


# --------------------------------------------------------------------------- regras do lote

def achados_do_lote(slug, instancias):
    """Regras que SOMAM linhas — do próprio envio e o que já está no banco (só há INSERT, então
    as linhas novas ainda não estão lá e não contam duas vezes). Lista de `(indice, Achado)`; o
    achado vai na primeira linha do grupo que estourou."""
    from ati_acomp.models import lancamento, timesheet
    from ati_camf.models import plano
    from ati_orc.models import (atividade, funcionario_custo, orcamento_atividade, orcamento_rubrica,
                                planejamento_atividade, rateio_planejado)
    saida = []
    grupos = defaultdict(list)

    if slug == 'timesheet':
        for i, o in enumerate(instancias):
            grupos[(o.funcionario_id, _dt(o.dt_timesheet))].append(i)
        for (func, dia), idx in grupos.items():
            ja = _n(timesheet.objects.filter(funcionario_id=func, dt_timesheet=dia).aggregate(s=Sum('horas_realizadas'))['s'])
            total = ja + sum(_n(instancias[i].horas_realizadas) for i in idx)
            if total > HORAS_MAX_DIA:
                saida.append((idx[0], Achado('horas_realizadas', 'timesheet_24h',
                    f'o funcionário {func} soma {total} horas em {dia:{_BR}}'
                    + (f' ({ja} já estavam no sistema)' if ja else '') + '.',
                    'Um dia tem no máximo 24 horas, somando todas as atividades — corrija as horas.', ERRO)))

    elif slug == 'rateio_planejado':
        for i, o in enumerate(instancias):
            grupos[o.funcionario_id].append(i)
        for func, idx in grupos.items():
            ja = _n(rateio_planejado.objects.filter(funcionario_id=func).aggregate(s=Sum('percentual'))['s'])
            total = ja + sum(_n(instancias[i].percentual) for i in idx)
            if total > 100:
                saida.append((idx[0], Achado('percentual', 'rateio_100',
                    f'o rateio do funcionário {func} soma {total}% entre os planos'
                    + (f' ({ja}% já estavam no sistema)' if ja else '') + '.',
                    'A soma dos percentuais de um funcionário não pode passar de 100.', ERRO)))

    elif slug == 'orcamento_rubrica':
        for i, o in enumerate(instancias):
            grupos[o.plano_id].append(i)
        for pl, idx in grupos.items():
            contratado = plano.objects.filter(pk=pl).values_list('valor_contratado', flat=True).first()
            if contratado is None:
                continue
            ja = _n(orcamento_rubrica.objects.filter(plano_id=pl).aggregate(s=Sum('valor'))['s'])
            total = ja + sum(_n(instancias[i].valor) for i in idx)
            if total > contratado + TOLERANCIA:
                saida.append((idx[0], Achado('valor', 'orcamento_contratado',
                    f'o orçamento do plano {pl} soma {total}, acima do valor contratado ({contratado}).',
                    'Confira os valores — o orçamento não pode passar do contrato.', ERRO)))

    elif slug == 'orcamento_atividade':
        plano_de = dict(atividade.objects.filter(pk__in={o.atividade_id for o in instancias})
                        .values_list('id', 'plano_id'))
        for i, o in enumerate(instancias):
            grupos[(plano_de.get(o.atividade_id), o.rubrica_padrao_id, o.ano, o.mes)].append(i)
        for (pl, rub, ano, mes_), idx in grupos.items():
            r = orcamento_rubrica.objects.filter(plano_id=pl, rubrica_padrao_id=rub, ano=ano, mes=mes_).aggregate(
                v=Sum('valor'), na=Sum('valor_nao_alocado_atividades'))
            ja = _n(orcamento_atividade.objects.filter(atividade__plano_id=pl, rubrica_padrao_id=rub, ano=ano,
                                                       mes=mes_).aggregate(s=Sum('valor'))['s'])
            soma = ja + sum(_n(instancias[i].valor) for i in idx)
            if r['v'] is None:
                saida.append((idx[0], Achado('rubrica_padrao', 'orc_atividade_sem_rubrica',
                    f'não há orçamento de rubrica para a rubrica {rub} em {mes_}/{ano} neste plano.',
                    'Envie primeiro o orçamento por rubrica (orcamento_rubrica) desse mês.', ALERTA)))
                continue
            disponivel = _n(r['v']) - _n(r['na'])
            if soma > disponivel + TOLERANCIA:
                saida.append((idx[0], Achado('valor', 'orc_atividade_passa',
                    f'as atividades somam {soma} na rubrica {rub} em {mes_}/{ano}, mas a rubrica tem {r["v"]} '
                    f'(dos quais {r["na"]} não alocados) — sobram só {disponivel} para as atividades.',
                    'Orçamento por atividade + não alocado tem que fechar com o valor da rubrica.', ERRO)))
            elif soma < disponivel - TOLERANCIA:
                saida.append((idx[0], Achado('valor', 'orc_atividade_falta',
                    f'as atividades somam {soma} na rubrica {rub} em {mes_}/{ano}; faltam {disponivel - soma} '
                    f'para fechar com a rubrica.', 'Se ainda vai enviar o resto, tudo bem.', ALERTA)))

    elif slug == 'planejamento_atividade':
        for i, o in enumerate(instancias):
            grupos[(o.funcionario_id, o.ano, o.mes)].append(i)
        for (func, ano, mes_), idx in grupos.items():
            carga = funcionario_custo.objects.filter(funcionario_id=func, ano=ano, mes=mes_).values_list(
                'carga_horaria', flat=True).first()
            if carga is None:
                continue
            ja = _n(planejamento_atividade.objects.filter(funcionario_id=func, ano=ano, mes=mes_).aggregate(
                s=Sum('carga_horaria'))['s'])
            total = ja + sum(_n(instancias[i].carga_horaria) for i in idx)
            if total > _n(carga) + TOLERANCIA:
                saida.append((idx[0], Achado('carga_horaria', 'planejamento_carga',
                    f'o funcionário {func} tem {total} h planejadas em {mes_}/{ano}, mas a carga horária dele '
                    f'no mês é {carga} h.', 'Reduza as horas planejadas ou corrija a carga em funcionario_custo.', ERRO)))

    elif slug == 'lancamento':
        for i, o in enumerate(instancias):
            grupos[(o.conta_bancaria_id, _dt(o.dt_lancamento), o.fornecedor_id, o.num_documento,
                    o.valor_lancamento)].append(i)
        for (conta, dia, forn, doc, valor), idx in grupos.items():
            ja = _n(lancamento.objects.filter(conta_bancaria_id=conta, dt_lancamento=dia, fornecedor_id=forn,
                                              num_documento=doc, valor_lancamento=valor)
                    .aggregate(s=Sum('valor_atividade'))['s'])
            total = ja + sum(_n(instancias[i].valor_atividade) for i in idx)
            if valor is not None and total > valor + TOLERANCIA:
                saida.append((idx[0], Achado('valor_atividade', 'lancamento_rateio',
                    f'o documento {doc} vale {valor}, mas as partes por atividade somam {total}.',
                    'A soma de valor_atividade das linhas do mesmo documento não pode passar do valor do lançamento.', ERRO)))
    return saida
