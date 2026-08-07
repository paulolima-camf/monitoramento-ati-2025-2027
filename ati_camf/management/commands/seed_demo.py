"""
Popula o banco local com dado de demonstração: catálogo básico (baseado nos valores reais
cadastrados em produção, consultados em 2026-08-07) + um exemplo completo de ponta a ponta pra
uma ATI (Instituto Guaicuy, Regiões 4 e 5), cobrindo tudo que é novo na Fase 1 do ciclo
2025-2027 (tipo_plano, instituicao_regiao, meta, rateio_planejado, orçamento mensal, finalidade
de conta bancária, avaliação de desempenho).

Uso: python manage.py seed_demo

Idempotente — usa get_or_create em tudo, pode rodar de novo sem duplicar nada.

IMPORTANTE: valores financeiros, número de conta bancária, CNPJ de fornecedor e nomes de
comunidade são ILUSTRATIVOS — não são dados reais de produção. Os nomes de catálogo (rubricas,
cargos, CBOs, tipos de evento etc.) sim vieram de produção, pra deixar a demonstração realista.

IMPORTANTE (ID): cada ATI usa uma faixa de ID própria em produção pra várias tabelas ao mesmo
tempo (funcionário, atividade, lançamento...) — ex. Guaicuy = 4.000.000-4.999.999, NACAB =
2.000.000-2.999.999 (achado em 2026-08-07, ver demandas.md). Os funcionários fictícios deste
seed usam a faixa FUNCIONARIO_DEMO_ID_BASE (9.000.000+), de propósito fora de qualquer bloco
real conhecido ou plausível — NUNCA deixar o Django auto-incrementar um ID de funcionário pra
uma instituição que tem (ou pode vir a ter) bloco reservado, porque o auto_increment continua de
onde parou o último ID explícito inserido (isso já causou um bug real: dois funcionários
fictícios acabaram dentro do bloco do Guaicuy sem querer — corrigido, mas não repetir).
"""

FUNCIONARIO_DEMO_ID_BASE = 9000001
from datetime import date, datetime
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from ati_camf.models import (
    atividade_padrao, cargo_padrao, categoria_atividade, cbo, classificacao_atividade,
    classificacao_evento, classificacao_grupo_social, classificacao_rh, funcionario_camf,
    indicador_padrao, instituicao, instituicao_evento, instituicao_regiao, plano, plano_parcela,
    produto_padrao, regiao, rubrica_padrao, situacao_atividade, tipo_demissao,
    tipo_documento_conta_bancaria, tipo_documento_evento, tipo_evento, tipo_ocorrencia_evento,
)
from ati_orc.models import (
    atividade, detalhe_atividade, detalhe_atividade_rubrica, funcionario, funcionario_custo,
    indicador, indicador_atividade, meta, orcamento_atividade, orcamento_rubrica,
    planejamento_atividade, produto, produto_atividade, rateio_planejado,
)
from ati_acomp.models import (
    conta_bancaria, fornecedor, funcionario_cargo, funcionario_pagamento, lancamento, timesheet,
)
from camf.models import (
    atividade_avaliacao, avaliacao_desempenho_ati, comunidade, evento, evento_atividade,
    evento_comunidade, grupo_social, grupo_social_classificacao_grupo_social,
    grupo_social_comunidade, objetivo_camf, objetivo_camf_relatorio, plano_avaliacao,
)


class Command(BaseCommand):
    help = 'Popula o banco local com catálogo básico + exemplo completo (Instituto Guaicuy)'

    def handle(self, *args, **options):
        with transaction.atomic():
            self.stdout.write('Catálogo — regiões e instituições...')
            regioes = self.seed_regioes()
            instituicoes = self.seed_instituicoes()
            self.seed_instituicao_regiao(instituicoes, regioes)

            self.stdout.write('Catálogo — rubricas, atividades padrão, RH, produtos/indicadores...')
            rubricas = self.seed_rubricas()
            ativ_padrao = self.seed_atividade_padrao()
            cargos = self.seed_cargos()
            cbos = self.seed_cbos()
            class_rh = self.seed_classificacao_rh()
            cat_ativ = self.seed_categoria_atividade()
            class_ativ = self.seed_classificacao_atividade()
            sit_ativ = self.seed_situacao_atividade()
            produtos_padrao = self.seed_produto_padrao()
            indicadores_padrao = self.seed_indicador_padrao()
            tipo_demissoes = self.seed_tipo_demissao()

            self.stdout.write('Catálogo — eventos...')
            tipos_evento = self.seed_tipo_evento()
            class_evento = self.seed_classificacao_evento()
            tipos_doc_evento = self.seed_tipo_documento_evento()
            inst_evento = self.seed_instituicao_evento()
            tipos_ocorrencia = self.seed_tipo_ocorrencia_evento()
            tipos_doc_conta = self.seed_tipo_documento_conta_bancaria()
            class_grupo_social = self.seed_classificacao_grupo_social()

            self.stdout.write('Equipe CAMF...')
            func_camf = self.seed_funcionario_camf()

            self.stdout.write('Exemplo completo — Instituto Guaicuy (Regiões 4 e 5)...')
            guaicuy = instituicoes['Guaicuy']
            planos = self.seed_planos_guaicuy(guaicuy)
            self.seed_plano_parcelas(planos['anexo_i1'])
            metas = self.seed_metas(planos['anexo_i1'])
            atividades = self.seed_atividades(
                planos['anexo_i1'], metas, ativ_padrao, sit_ativ, cat_ativ, class_ativ,
            )
            funcionarios = self.seed_funcionarios(guaicuy)
            self.seed_rateio_planejado(funcionarios, planos)
            self.seed_funcionario_custo(funcionarios, cargos, cbos, class_rh)
            self.seed_funcionario_cargo(funcionarios, cargos, cbos, class_rh)
            self.seed_planejamento_atividade(atividades, funcionarios)
            indicadores = self.seed_indicadores(indicadores_padrao)
            self.seed_indicador_atividade(indicadores, atividades)
            produtos = self.seed_produtos(produtos_padrao)
            self.seed_produto_atividade(produtos, atividades)
            self.seed_orcamento_atividade(atividades, rubricas)
            self.seed_orcamento_rubrica(planos['anexo_i1'], rubricas)
            detalhes = self.seed_detalhe_atividade(atividades)
            self.seed_detalhe_atividade_rubrica(detalhes, rubricas)

            contas = self.seed_contas_bancarias(planos)
            fornecedores = self.seed_fornecedores(guaicuy)
            self.seed_funcionario_pagamento(funcionarios)
            self.seed_lancamentos(contas, fornecedores, atividades, rubricas)
            self.seed_timesheet(funcionarios, atividades, produtos_padrao)

            comunidades = self.seed_comunidades(planos['anexo_i1'])
            grupos_sociais = self.seed_grupos_sociais(class_grupo_social, comunidades)
            eventos = self.seed_eventos(inst_evento, tipos_evento, class_evento)
            self.seed_evento_atividade(eventos, atividades)
            self.seed_evento_comunidade(eventos, comunidades)
            self.seed_atividade_avaliacao(atividades)
            self.seed_plano_avaliacao(planos['anexo_i1'])
            self.seed_avaliacao_desempenho(planos['anexo_i1'])
            self.seed_objetivo_camf(func_camf)

        self.stdout.write(self.style.SUCCESS(
            '\nSeed concluído. Entre em /admin/ e explore ati_orc.atividade '
            '(veja o Guaicuy) ou ati_camf.plano pra começar.'
        ))

    # ---------------------------------------------------------------- catálogo básico

    def seed_regioes(self):
        nomes = {'R1': 'Região 1', 'R2': 'Região 2', 'R3': 'Região 3', 'R4': 'Região 4', 'R5': 'Região 5'}
        out = {}
        for codigo, nome in nomes.items():
            obj, _ = regiao.objects.get_or_create(codigo=codigo, defaults={'nome': nome})
            out[codigo] = obj
        return out

    def seed_instituicoes(self):
        dados = [
            ('Guaicuy', 'ATI', Decimal('0.0580')),
            ('IBGP', 'ATI', Decimal('0.0580')),
            ('ADAI', 'ATI', Decimal('0.0580')),
            ('NACAB', 'ATI', Decimal('0.0580')),
            ('Cáritas Brasileira Regional Minas Gerais', 'Entidade Gestora', Decimal('0.0000')),
        ]
        out = {}
        for nome, tipo, perc in dados:
            obj, _ = instituicao.objects.get_or_create(
                nome=nome, defaults={'tipo': tipo, 'perc_inss_terceiros': perc}
            )
            out[nome.split(' ')[0] if nome != 'Cáritas Brasileira Regional Minas Gerais' else 'Caritas'] = obj
        return out

    def seed_instituicao_regiao(self, inst, reg):
        vinculos = [
            ('Guaicuy', 'R4', date(2025, 8, 1)),
            ('Guaicuy', 'R5', date(2025, 8, 1)),
            ('NACAB', 'R3', date(2025, 8, 1)),
            ('IBGP', 'R1', date(2026, 3, 5)),
            ('ADAI', 'R2', date(2026, 3, 5)),
        ]
        for nome_inst, codigo_reg, dt_inicio in vinculos:
            instituicao_regiao.objects.get_or_create(
                instituicao=inst[nome_inst], regiao=reg[codigo_reg], defaults={'dt_inicio': dt_inicio}
            )

    def seed_rubricas(self):
        # Nomes e tipos ("01 - RH" / "02 - Não RH") conferidos no banco de produção
        # (ati_camf_rubrica_padrao, 2026-08-07). "Serviços Terceirizados" e "Despesas
        # Intercorrentes" são as 2 rubricas novas do ciclo 2025-2027 (ver demandas.md).
        dados = [
            ('Alimentação', '02 - Não RH'),
            ('Espaços Participativos', '02 - Não RH'),
            ('Material permanente / Investimentos', '02 - Não RH'),
            ('Consultorias', '02 - Não RH'),
            ('Material de Consumo e Expediente', '02 - Não RH'),
            ('Serviços', '02 - Não RH'),
            ('Serviços Terceirizados', '02 - Não RH'),
            ('Transporte', '02 - Não RH'),
            ('Viagens', '02 - Não RH'),
            ('Despesas Intercorrentes', '02 - Não RH'),
            ('Proventos bruto', '01 - RH'),
            ('Proventos líquido', '01 - RH'),
            ('Encargos sociais - empregado e patronal', '01 - RH'),
            ('Benefícios a empregados', '01 - RH'),
            ('Provisionamento rescisão', '01 - RH'),
        ]
        out = {}
        for nome, tipo in dados:
            obj, _ = rubrica_padrao.objects.get_or_create(nome=nome, defaults={'tipo': tipo})
            out[nome] = obj
        return out

    def seed_atividade_padrao(self):
        nomes = [
            'Elaboração do Plano de Trabalho do Anexo 1.1.',
            'Apoio técnico na governança do Anexo 1.1.',
            'Apoio técnico às comunidades e comissões no Anexo 1.2',
            'Comunicação',
            'Departamento pessoal e recursos humanos',
            'Acompanhamento e monitoramento das atividades finalísticas',
        ]
        out = {}
        for nome in nomes:
            obj, _ = atividade_padrao.objects.get_or_create(nome=nome)
            out[nome] = obj
        return out

    def seed_cargos(self):
        nomes = ['Coordenador', 'Assessor', 'Assistente administrativo', 'Analista', 'Estagiário']
        out = {}
        for nome in nomes:
            obj, _ = cargo_padrao.objects.get_or_create(nome=nome)
            out[nome] = obj
        return out

    def seed_cbos(self):
        # Códigos reais conferidos em produção (ati_camf_cbo, 2026-08-07)
        dados = [
            ('2516-05', 'Assistente social'),
            ('4110-10', 'Assistente administrativo'),
            ('1421-05', 'Gerente administrativo'),
        ]
        out = {}
        for codigo, nome in dados:
            obj, _ = cbo.objects.get_or_create(cbo=codigo, defaults={'nome': nome})
            out[codigo] = obj
        return out

    def seed_classificacao_rh(self):
        nomes = ['Fim', 'Apoio', 'Gestão', 'Apoio e fim', 'Apoio e Gestão']
        out = {}
        for nome in nomes:
            obj, _ = classificacao_rh.objects.get_or_create(nome=nome)
            out[nome] = obj
        return out

    def seed_categoria_atividade(self):
        dados = [
            ('Gestão', 'Planejamento e coordenação estratégica', 'Planejamento e coordenação estratégica das ações do plano de trabalho'),
            ('Gestão', 'Prestação de contas', 'Atividades de prestação de contas financeira e técnica'),
            ('Apoio', 'Operacionalização regional', 'Suporte operacional às equipes regionais'),
            ('Fim', 'Desenvolvimento de processos participativos', 'Atividades finalísticas de fortalecimento da participação social'),
        ]
        out = {}
        for classif, nome, descricao in dados:
            obj, _ = categoria_atividade.objects.get_or_create(
                nome=nome, defaults={'classificacao': classif, 'descricao': descricao}
            )
            out[nome] = obj
        return out

    def seed_classificacao_atividade(self):
        nomes = ['Fim', 'Apoio', 'Gestão']
        out = {}
        for nome in nomes:
            obj, _ = classificacao_atividade.objects.get_or_create(nome=nome)
            out[nome] = obj
        return out

    def seed_situacao_atividade(self):
        nomes = ['Planejada', 'Em execução', 'Finalizada', 'Outro']
        out = {}
        for nome in nomes:
            obj, _ = situacao_atividade.objects.get_or_create(nome=nome)
            out[nome] = obj
        return out

    def seed_produto_padrao(self):
        dados = [
            ('A definir', 'Produto ainda não especificado', False, False),
            ('Relatório de Atividades', 'Relatório periódico de atividades executadas', False, False),
            ('Plano de Ação Comunitário', 'Plano de ação elaborado com a comunidade', True, False),
        ]
        out = {}
        for nome, descricao, org_social, reconhecimento in dados:
            obj, _ = produto_padrao.objects.get_or_create(
                nome=nome,
                defaults={
                    'descricao': descricao,
                    'indica_organizacao_social': org_social,
                    'indica_reconhecimento': reconhecimento,
                },
            )
            out[nome] = obj
        return out

    def seed_indicador_padrao(self):
        dados = [
            ('A definir', 'Indicador ainda não especificado', 0),
            ('Número de participantes em atividades', 'Quantidade de pessoas presentes em atividades/eventos', 0),
            ('Percentual de metas cumpridas no prazo', 'Percentual de metas do plano cumpridas dentro do prazo previsto', 1),
        ]
        out = {}
        for nome, descricao, classif in dados:
            obj, _ = indicador_padrao.objects.get_or_create(
                nome=nome, defaults={'descricao': descricao, 'classificacao_indicador': classif}
            )
            out[nome] = obj
        return out

    def seed_tipo_demissao(self):
        nomes = [
            'Sem justa causa - aviso indenizado', 'Pedido de demissão - aviso trabalhado',
            'Justa causa', 'Acordo entre empregador e empregado',
        ]
        out = {}
        for nome in nomes:
            obj, _ = tipo_demissao.objects.get_or_create(nome=nome)
            out[nome] = obj
        return out

    def seed_tipo_evento(self):
        nomes = [
            'Encontro regional', 'Conselho e/ou Setor Regional - Anexo I.1',
            'Encontro de Comissões da Região', 'Formação de equipe',
        ]
        out = {}
        for nome in nomes:
            obj, _ = tipo_evento.objects.get_or_create(nome=nome)
            out[nome] = obj
        return out

    def seed_classificacao_evento(self):
        nomes = ['Presencial', 'Remoto', 'Híbrido', 'A definir']
        out = {}
        for nome in nomes:
            obj, _ = classificacao_evento.objects.get_or_create(nome=nome)
            out[nome] = obj
        return out

    def seed_tipo_documento_evento(self):
        dados = [
            ('Ata de Reunião', 'ata_reuniao'), ('Fotos', 'fotos'), ('Plano de Ação', 'plano_acao'),
            ('Ofício Conjunto', 'oficio_conjunto'), ('Convite', 'convite'),
        ]
        out = {}
        for nome, nome_dir in dados:
            obj, _ = tipo_documento_evento.objects.get_or_create(nome=nome, defaults={'nome_diretorio': nome_dir})
            out[nome] = obj
        return out

    def seed_instituicao_evento(self):
        nomes = ['CAMF', 'Guaicuy', 'NACAB', 'IBGP', 'ADAI', 'Entidade Gestora - Cáritas', 'IJs', 'EY']
        out = {}
        for nome in nomes:
            obj, _ = instituicao_evento.objects.get_or_create(nome=nome)
            out[nome] = obj
        return out

    def seed_tipo_ocorrencia_evento(self):
        nomes = ['Alteração de data', 'Alteração do local']
        out = {}
        for nome in nomes:
            obj, _ = tipo_ocorrencia_evento.objects.get_or_create(nome=nome)
            out[nome] = obj
        return out

    def seed_tipo_documento_conta_bancaria(self):
        dados = [('Extrato', 'extrato'), ('Aplicação - movimentação', 'aplic_movimentacao')]
        out = {}
        for nome, nome_dir in dados:
            obj, _ = tipo_documento_conta_bancaria.objects.get_or_create(nome=nome, defaults={'nome_diretorio': nome_dir})
            out[nome] = obj
        return out

    def seed_classificacao_grupo_social(self):
        nomes = ['Associação', 'Coletivo', 'Movimento Social']
        out = {}
        for nome in nomes:
            obj, _ = classificacao_grupo_social.objects.get_or_create(nome=nome)
            out[nome] = obj
        return out

    def seed_funcionario_camf(self):
        User = get_user_model()
        user, _ = User.objects.get_or_create(
            username='equipe.camf', defaults={'email': 'acompanhamento@camf.org.br', 'is_staff': False}
        )
        obj, _ = funcionario_camf.objects.get_or_create(
            nome='Equipe CAMF - Acompanhamento', defaults={'usuario': user}
        )
        return obj

    # ---------------------------------------------------------------- exemplo Guaicuy

    def seed_planos_guaicuy(self, guaicuy):
        # Valores contratados são ILUSTRATIVOS (ordem de grandeza inspirada no ciclo anterior,
        # não são o valor real do ciclo 2025-2027 — confirmar com Josi antes de qualquer uso além
        # de demonstração).
        anexo, _ = plano.objects.get_or_create(
            instituicao=guaicuy, nome='Anexo I.1 - Guaicuy (R4/R5) 2025-2027',
            defaults={'tipo_plano': 'anexo_i1', 'valor_contratado': Decimal('18000000.00')},
        )
        pi, _ = plano.objects.get_or_create(
            instituicao=guaicuy, nome='Participação Informada - Guaicuy (R4/R5) 2025-2027',
            defaults={'tipo_plano': 'participacao_informada', 'valor_contratado': Decimal('6500000.00')},
        )
        return {'anexo_i1': anexo, 'participacao_informada': pi}

    def seed_plano_parcelas(self, plano_anexo):
        # Cronograma do Anexo I.1 (1ª parcela até 30%, demais trimestrais 7,5%-15% — ver
        # CLAUDE.md, achado nos Termos Aditivos). Datas alinhadas ao início de execução real do
        # Guaicuy (agosto/2025).
        dados = [
            ('1ª Parcela', 2025, 8, Decimal('5400000.00')),
            ('2ª Parcela', 2025, 11, Decimal('2700000.00')),
            ('3ª Parcela', 2026, 2, Decimal('2700000.00')),
        ]
        for nome, ano, mes, valor in dados:
            plano_parcela.objects.get_or_create(
                plano=plano_anexo, ano=ano, mes=mes,
                defaults={'nome': nome, 'valor_parcela': valor, 'valor_excedente': 0, 'valor_reserva': 0, 'outro_valor': 0},
            )

    def seed_metas(self, plano_anexo):
        dados = [
            ('1', 'Fortalecer Conselhos e Setores Regionais (R4/R5)'),
            ('2', 'Ampliar acesso a serviços socioassistenciais nas comunidades atingidas'),
        ]
        out = {}
        for codigo, descricao in dados:
            obj, _ = meta.objects.get_or_create(plano=plano_anexo, codigo_local=codigo, defaults={'descricao': descricao})
            out[codigo] = obj
        return out

    def seed_atividades(self, plano_anexo, metas, ativ_padrao, sit_ativ, cat_ativ, class_ativ):
        dados = [
            (
                'Reunião mensal do Conselho Regional R4', metas['1'],
                'Apoio técnico na governança do Anexo 1.1.', 'Em execução',
                'Operacionalização regional', 'Apoio',
                date(2025, 8, 1), date(2027, 8, 31),
            ),
            (
                'Atendimento social a famílias atingidas em comunidades ribeirinhas', metas['2'],
                'Apoio técnico às comunidades e comissões no Anexo 1.2', 'Planejada',
                'Desenvolvimento de processos participativos', 'Fim',
                date(2026, 9, 1), date(2027, 6, 30),
            ),
        ]
        out = {}
        for descricao, meta_obj, ap, sit, cat, clas, dt_ini, dt_fim in dados:
            obj, _ = atividade.objects.get_or_create(
                plano=plano_anexo, descricao=descricao,
                defaults={
                    'meta': meta_obj, 'dt_inicio': dt_ini, 'dt_fim': dt_fim,
                    'atividade_padrao': ativ_padrao[ap], 'situacao_atividade': sit_ativ[sit],
                    'categoria_atividade': cat_ativ[cat], 'classificacao_atividade': class_ativ[clas],
                },
            )
            out[descricao] = obj
        return out

    def seed_funcionarios(self, guaicuy):
        # IDs explícitos (FUNCIONARIO_DEMO_ID_BASE+) de propósito — NUNCA deixar isso cair no
        # auto_increment padrão, que poderia avançar pra dentro de um bloco de ID real reservado
        # de alguma ATI (ver nota no topo do arquivo).
        dados = [
            (FUNCIONARIO_DEMO_ID_BASE, 'GYC-001', date(2025, 8, 1)),
            (FUNCIONARIO_DEMO_ID_BASE + 1, 'GYC-002', date(2025, 9, 15)),
        ]
        out = {}
        for id_, identificador, dt_contratacao in dados:
            obj, _ = funcionario.objects.get_or_create(
                id=id_, defaults={'instituicao': guaicuy, 'identificador': identificador, 'dt_contratacao': dt_contratacao}
            )
            out[identificador] = obj
        return out

    def seed_rateio_planejado(self, funcionarios, planos):
        # GYC-001: 55% Anexo I.1 + 40% Participação Informada — os 5% restantes vão pro "Plano do
        # Processo", fora do escopo do banco (regra confirmada com Josi, ver CLAUDE.md).
        dados = [
            ('GYC-001', 'anexo_i1', Decimal('55.00')),
            ('GYC-001', 'participacao_informada', Decimal('40.00')),
            ('GYC-002', 'anexo_i1', Decimal('100.00')),
        ]
        for ident, tipo_plano, perc in dados:
            rateio_planejado.objects.get_or_create(
                funcionario=funcionarios[ident], plano=planos[tipo_plano], defaults={'percentual': perc}
            )

    def seed_funcionario_custo(self, funcionarios, cargos, cbos, class_rh):
        # Valores de folha ILUSTRATIVOS/simplificados — não é cálculo real de encargos.
        funcionario_custo.objects.get_or_create(
            funcionario=funcionarios['GYC-001'], ano=2026, mes=8,
            defaults=dict(
                carga_horaria=40, cargo='Coordenador Regional', indica_chefia=True,
                cargo_padrao=cargos['Coordenador'], cbo=cbos['1421-05'],
                perc_atuacao_acordo=Decimal('100.00'), departamento='Coordenação', equipe='Regional R4/R5',
                classificacao_rh=class_rh['Gestão'],
                salario_base_bruto=Decimal('6500.00'), gratificacao_comissao_bruto=0, outros_proventos_bruto=0,
                total_proventos_bruto=Decimal('6500.00'), inss_empregado=Decimal('715.00'), irrf=Decimal('390.00'),
                plano_odontologico_empregado=0, plano_saude_empregado=Decimal('150.00'), seguro_vida_empregado=0,
                vale_alimentacao_empregado=0, vale_transporte_empregado=0, outros_descontos_empregado=0,
                total_proventos_liquido=Decimal('5245.00'), plano_odontologico_empresa=0,
                plano_saude_empresa=Decimal('300.00'), seguro_vida_empresa=Decimal('50.00'),
                vale_alimentacao_empresa=Decimal('600.00'), vale_transporte_empresa=Decimal('200.00'),
                outros_descontos_empresa=0, inss_patronal=Decimal('1430.00'), inss_terceiros=Decimal('377.00'),
                inss_rat=Decimal('130.00'), fgts=Decimal('520.00'), multa_fgts=0, pis_folha=0,
                total_proventos_salario=Decimal('6500.00'), n13_salario_bruto_com_encargos=Decimal('541.67'),
                n_1_3_ferias_bruto_com_encargos=Decimal('180.56'), aviso_previo_proporcional=0,
                aviso_previo_bruto_com_encargos=0,
            ),
        )

    def seed_funcionario_cargo(self, funcionarios, cargos, cbos, class_rh):
        funcionario_cargo.objects.get_or_create(
            funcionario=funcionarios['GYC-001'], ano=2026, mes=8,
            defaults=dict(
                carga_horaria=40, cargo='Coordenador Regional', indica_chefia=True,
                cargo_padrao=cargos['Coordenador'], cbo=cbos['1421-05'],
                perc_atuacao_acordo=Decimal('100.00'), departamento='Coordenação', equipe='Regional R4/R5',
                classificacao_rh=class_rh['Gestão'],
            ),
        )

    def seed_planejamento_atividade(self, atividades, funcionarios):
        planejamento_atividade.objects.get_or_create(
            atividade=atividades['Reunião mensal do Conselho Regional R4'],
            funcionario=funcionarios['GYC-001'], ano=2026, mes=8,
            defaults={'carga_horaria': Decimal('20.0000')},
        )

    def seed_indicadores(self, indicadores_padrao):
        obj, _ = indicador.objects.get_or_create(
            nome='Participantes em reuniões do Conselho Regional - Guaicuy R4/R5',
            defaults={
                'classificacao_indicador': 0, 'meta_valor': Decimal('30.00'),
                'indicador_padrao': indicadores_padrao['Número de participantes em atividades'],
            },
        )
        return {'participantes_conselho': obj}

    def seed_indicador_atividade(self, indicadores, atividades):
        indicador_atividade.objects.get_or_create(
            indicador=indicadores['participantes_conselho'],
            atividade=atividades['Reunião mensal do Conselho Regional R4'],
        )

    def seed_produtos(self, produtos_padrao):
        obj, _ = produto.objects.get_or_create(
            nome='Relatório de Atividades - Guaicuy R4/R5 (Anexo I.1)',
            defaults={'produto_padrao': produtos_padrao['Relatório de Atividades']},
        )
        return {'relatorio_atividades': obj}

    def seed_produto_atividade(self, produtos, atividades):
        produto_atividade.objects.get_or_create(
            produto=produtos['relatorio_atividades'],
            atividade=atividades['Reunião mensal do Conselho Regional R4'],
            defaults={'valor': Decimal('0.00')},
        )

    def seed_orcamento_atividade(self, atividades, rubricas):
        dados = [
            ('Reunião mensal do Conselho Regional R4', 'Serviços', Decimal('3000.00')),
            ('Reunião mensal do Conselho Regional R4', 'Transporte', Decimal('800.00')),
        ]
        for desc_ativ, nome_rubrica, valor in dados:
            orcamento_atividade.objects.get_or_create(
                atividade=atividades[desc_ativ], rubrica_padrao=rubricas[nome_rubrica], ano=2026, mes=8,
                defaults={'valor': valor},
            )

    def seed_orcamento_rubrica(self, plano_anexo, rubricas):
        dados = [
            ('Serviços', Decimal('15000.00'), Decimal('12000.00')),
            ('Despesas Intercorrentes', Decimal('0.00'), Decimal('0.00')),
        ]
        for nome_rubrica, valor, nao_alocado in dados:
            orcamento_rubrica.objects.get_or_create(
                plano=plano_anexo, ano=2026, mes=8, nivel_3=nome_rubrica,
                defaults={'rubrica_padrao': rubricas[nome_rubrica], 'valor': valor, 'valor_nao_alocado_atividades': nao_alocado},
            )

    def seed_detalhe_atividade(self, atividades):
        obj, _ = detalhe_atividade.objects.get_or_create(
            atividade=atividades['Reunião mensal do Conselho Regional R4'],
            nome='Reunião mensal do Conselho Regional R4 - agosto/2026',
            defaults=dict(
                dt_inicio=date(2026, 8, 1), dt_fim=date(2026, 8, 31),
                publico_alvo='Conselheiros regionais e representantes de PCT',
                num_reuniao_virtual=0, num_reuniao_presencial=1, num_reuniao_hibrida=0,
                num_pessoas_presencial=25, num_pessoas_atingidas_presencial=22,
                comunidades_abrangidas='Comunidades ribeirinhas da bacia do Paraopeba (Regiões 4 e 5)',
            ),
        )
        return {'reuniao_agosto': obj}

    def seed_detalhe_atividade_rubrica(self, detalhes, rubricas):
        detalhe_atividade_rubrica.objects.get_or_create(
            detalhe_atividade=detalhes['reuniao_agosto'], rubrica_padrao=rubricas['Transporte'],
            defaults={'valor': Decimal('800.00')},
        )

    def seed_contas_bancarias(self, planos):
        # Números de conta ILUSTRATIVOS (não são os números reais das contas do Guaicuy).
        dados = [
            ('anexo_i1', 'operacional', 'BB CC 3609-9 XXXXX-X (R4/R5 - Operacional)', 'gyc_anexo1_operac', Decimal('1200000.00')),
            ('anexo_i1', 'reserva_trabalhista', 'BB CC 3609-9 XXXXX-X (R4/R5 - Reserva Trabalhista)', 'gyc_anexo1_reserva', Decimal('250000.00')),
            ('participacao_informada', 'operacional', 'BB CC 3609-9 XXXXX-X (R4/R5 - PI Operacional)', 'gyc_pi_operac', Decimal('400000.00')),
        ]
        out = {}
        for tipo_plano, finalidade, nome, nome_dir, saldo in dados:
            obj, _ = conta_bancaria.objects.get_or_create(
                nome=nome,
                defaults={
                    'plano': planos[tipo_plano], 'finalidade': finalidade, 'saldo_inicial_extrato': saldo,
                    'nome_diretorio': nome_dir, 'dt_abertura': date(2025, 8, 1),
                },
            )
            out[f'{tipo_plano}_{finalidade}'] = obj
        return out

    def seed_fornecedores(self, guaicuy):
        # CNPJ ILUSTRATIVO.
        obj, _ = fornecedor.objects.get_or_create(
            instituicao=guaicuy, cnpj=12345678000199,
            defaults={'nome': 'Gráfica Regional Ltda', 'cidade': 'Betim', 'sigla_estado': 'MG', 'cep': 32600000},
        )
        return {'grafica_regional': obj}

    def seed_funcionario_pagamento(self, funcionarios):
        funcionario_pagamento.objects.get_or_create(
            funcionario=funcionarios['GYC-001'], ano=2026, mes=8,
            defaults=dict(
                total_proventos_bruto=Decimal('6500.00'), beneficios_empregado=Decimal('150.00'),
                encargos_patronal=Decimal('2457.00'), total_custo_rh=Decimal('8957.00'),
                valor_total_pago=Decimal('5245.00'),
            ),
        )

    def seed_lancamentos(self, contas, fornecedores, atividades, rubricas):
        lancamento.objects.get_or_create(
            conta_bancaria=contas['anexo_i1_operacional'],
            descricao='Pagamento gráfica - material educativo Conselho Regional',
            dt_lancamento=date(2026, 8, 10), fornecedor=fornecedores['grafica_regional'],
            num_documento='NF-4521', valor_lancamento=Decimal('800.00'),
            atividade=atividades['Reunião mensal do Conselho Regional R4'],
            defaults={
                'competencia': '202608', 'rubrica_ati': 'Material de Consumo',
                'rubrica_padrao': rubricas['Material de Consumo e Expediente'], 'valor_atividade': Decimal('800.00'),
            },
        )

    def seed_timesheet(self, funcionarios, atividades, produtos_padrao):
        dados = [
            (date(2026, 8, 5), Decimal('4.00')),
            (date(2026, 8, 12), Decimal('3.50')),
        ]
        for dt, horas in dados:
            timesheet.objects.get_or_create(
                funcionario=funcionarios['GYC-001'],
                atividade=atividades['Reunião mensal do Conselho Regional R4'],
                produto_padrao=produtos_padrao['Relatório de Atividades'],
                dt_timesheet=dt, defaults={'horas_realizadas': horas},
            )

    def seed_comunidades(self, plano_anexo):
        # Nomes/municípios ILUSTRATIVOS (não confirmados como reais com o time finalístico).
        # total_atingidos herda decimal_places=10 do schema original (só 2 dígitos antes da
        # vírgula cabem, max_digits=12) — valores pequenos de propósito, não é o tamanho real
        # das comunidades atendidas.
        dados = [
            ('Comunidade Vista Alegre', True, 'Pará de Minas', Decimal('68')),
            ('Comunidade Barra do Paraopeba', True, 'Betim', Decimal('45')),
        ]
        out = {}
        for nome, rural, municipio, atingidos in dados:
            obj, _ = comunidade.objects.get_or_create(
                plano=plano_anexo, nome=nome,
                defaults={'indica_rural': rural, 'municipio': municipio, 'total_atingidos': atingidos},
            )
            out[nome] = obj
        return out

    def seed_grupos_sociais(self, class_grupo_social, comunidades):
        obj, _ = grupo_social.objects.get_or_create(
            nome='Associação de Moradores Vista Alegre',
            defaults={'municipio': 'Pará de Minas', 'num_atingidos': Decimal('42')},
        )
        grupo_social_classificacao_grupo_social.objects.get_or_create(
            grupo_social=obj, classificacao_grupo_social=class_grupo_social['Associação']
        )
        grupo_social_comunidade.objects.get_or_create(
            grupo_social=obj, comunidade=comunidades['Comunidade Vista Alegre']
        )
        return {'assoc_vista_alegre': obj}

    def seed_eventos(self, inst_evento, tipos_evento, class_evento):
        obj, _ = evento.objects.get_or_create(
            descricao='Reunião do Conselho Regional R4 - Agosto/2026',
            defaults=dict(
                instituicao_evento=inst_evento['Guaicuy'], local='Sede regional Guaicuy - Pará de Minas/MG',
                indica_camf=True, dt_inicio=datetime(2026, 8, 15, 10, 0), dt_fim=datetime(2026, 8, 15, 12, 0),
                tipo_evento=tipos_evento['Conselho e/ou Setor Regional - Anexo I.1'],
                classificacao_evento=class_evento['Presencial'],
                num_pessoas=25, num_pessoas_ati=3, num_pessoas_atingidas=22,
            ),
        )
        return {'reuniao_conselho_ago': obj}

    def seed_evento_atividade(self, eventos, atividades):
        evento_atividade.objects.get_or_create(
            evento=eventos['reuniao_conselho_ago'],
            atividade=atividades['Reunião mensal do Conselho Regional R4'],
        )

    def seed_evento_comunidade(self, eventos, comunidades):
        evento_comunidade.objects.get_or_create(
            evento=eventos['reuniao_conselho_ago'], comunidade=comunidades['Comunidade Vista Alegre'],
            defaults={'num_pessoas': 15},
        )

    def seed_atividade_avaliacao(self, atividades):
        atividade_avaliacao.objects.get_or_create(
            atividade=atividades['Reunião mensal do Conselho Regional R4'], dt_avaliacao=date(2026, 8, 31),
            defaults={
                'avaliacao_objetivo': 'Cumpriu totalmente', 'avaliacao_cronograma': 'Cumpriu totalmente',
                'avaliacao_orcamento': 'Cumpriu parcialmente',
            },
        )

    def seed_plano_avaliacao(self, plano_anexo):
        plano_avaliacao.objects.get_or_create(
            plano=plano_anexo, dt_avaliacao=date(2026, 8, 31),
            defaults={
                'satisfacao_beneficiario': 'Boa avaliação nos grupos de escuta realizados em agosto',
                'qualidade_trabalho': 'Equipe técnica avaliada positivamente pelas comunidades',
            },
        )

    def seed_avaliacao_desempenho(self, plano_anexo):
        avaliacao_desempenho_ati.objects.get_or_create(
            plano=plano_anexo, dt_fim_trimestre=date(2026, 10, 31),
            defaults={'nota': Decimal('8.50'), 'perc_desconto_repasse': Decimal('0.00')},
        )

    def seed_objetivo_camf(self, func_camf):
        obj, _ = objetivo_camf.objects.get_or_create(
            numero=1, defaults={
                'nome': 'Acompanhamento técnico das ATIs',
                'descricao': 'Acompanhar a execução técnica e financeira dos planos de trabalho das ATIs',
            },
        )
        objetivo_camf_relatorio.objects.get_or_create(
            objetivo_camf=obj, funcionario_camf=func_camf, dt_relatorio=date(2026, 8, 6),
            defaults={'relato': 'Reunião de acompanhamento realizada com a equipe do Guaicuy sobre o andamento do Anexo I.1 nas Regiões 4 e 5.'},
        )
