"""
Popula o catálogo REAL de monitoramento de metas (Fase 4) — transcrito diretamente do sistema
que o João já usa em produção paralela (Google Apps Script + Sheets), repositório local
`C:\\Users\\PauloLima\\Documents\\Projetos\\Sistema-CAMF-Final-stico\\monitoramento\\
REVISAO_V2_CATALOGO.gs`, lido em 2026-08-07. Não é dado fictício — é o catálogo real de metas
(descrição, produto principal, peso, critérios de qualidade) dos dois grupos de plano de
trabalho (PADRAO: R3/R4/R5; R1R2: R1/R2).

Uso: python manage.py seed_monitoramento_catalogo

Idempotente — usa get_or_create/update_or_create, pode rodar de novo sem duplicar.

NÃO INCLUÍDO neste seed: as faixas de nota por quantidade (`meta_regra_quantidade`) — são
~300 linhas espalhadas em tabelas por meta+região em METAS_QUANTITATIVAS_REVISAO_V2_ (mesmo
arquivo). Risco de erro de transcrição alto demais pra fazer às pressas; fica documentado em
monitoramento.md exatamente onde estão, como próximo passo mecânico.

Duas inconsistências reais encontradas no sistema de origem, que precisam ser confirmadas com o
João antes de usar isso pra desconto de repasse de verdade — ver monitoramento.md:
- Meta '14' (grupo PADRAO): a lista de metas quantitativas em MONITORAMENTO_CORE.gs ainda inclui
  '14', mas o catálogo de faixas em REVISAO_V2_CATALOGO.gs marca que ela foi removida das
  quantitativas em 10/07/2026 (Ofício CAMF 22/2026) — sem banda de nota associada.
- Meta '18' (grupo PADRAO): tratada como quantitativa (com regra especial de data em
  isMetaQuantitativaComDataPrevista_), mas não apareceu banda de nota no dicionário
  `regrasR3` lido — pode estar em outro lugar do sistema não revisado ainda.
Neste seed, marcamos `indica_quantitativa` seguindo o catálogo de descrições
(`qtd_criterios`/presença em `criterios`), não a lista de flags — ver monitoramento.md.
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from ati_camf.models import regiao
from camf.models import criterio_qualidade_meta, meta_padrao_monitoramento, meta_padrao_monitoramento_criterio

CRITERIOS = [
    'Documentação Normativa',
    'Relatória e Memória do Processo',
    'Dados de Participação',
    'Material de Apoio Técnico e Educativo',
    'Publicização e Transparência',
    'Prestação de Contas',
]

# Normaliza pequenas variações de grafia encontradas no arquivo de origem pro nome canônico acima.
_ALIAS_CRITERIO = {
    'documentação normativa': 'Documentação Normativa',
    'relatória e memória do processo': 'Relatória e Memória do Processo',
    'relatoria e memória do processo': 'Relatória e Memória do Processo',
    'dados de participação': 'Dados de Participação',
    'material de apoio técnico e educativo': 'Material de Apoio Técnico e Educativo',
    'publicização e transparência': 'Publicização e Transparência',
    'prestação de contas': 'Prestação de Contas',
    'prestação de contas ': 'Prestação de Contas',
}

def _c(nome):
    return _ALIAS_CRITERIO[nome.strip().lower()]

# Fonte: METAS_QUANTITATIVAS_MAP_POR_GRUPO_ (MONITORAMENTO_CORE.gs) — quais códigos têm critério
# de quantidade em cada grupo. Meta '14' PADRAO excluída aqui (ver nota no topo do arquivo).
QUANTITATIVAS_PADRAO = {'2', '3', '5', '7', '10', '11', '12', '18', 'PI-2', 'PI-4', 'PI-5'}
QUANTITATIVAS_R1R2 = {'1', '2', '4', '6', '7', '10', '11', '12', '15', 'PI-2', 'PI-4', 'PI-5'}

# Fonte: campo `type` de METAS_QUANTITATIVAS_REVISAO_V2_.map (REVISAO_V2_CATALOGO.gs) — um único
# mapa compartilhado pelos dois grupos (quando o código se repete, o tipo é o mesmo). '18' não
# aparece nesse mapa (ver nota do topo do arquivo) — fica sem tipo definido, de propósito.
TIPO_QUANTITATIVA = {
    '1': 'numero', '2': 'numero', '3': 'numero', '4': 'percentual', '5': 'percentual',
    '6': 'percentual', '7': 'numero', '10': 'percentual', '11': 'numero', '12': 'numero',
    '15': 'percentual', 'PI-2': 'percentual', 'PI-4': 'percentual', 'PI-5': 'numero',
}

# Fonte: META_DESCRICOES_REVISAO_V2_ (REVISAO_V2_CATALOGO.gs) — grupo PADRAO (R3/R4/R5).
META_PADRAO = {
    '1': dict(peso=1, produto='Listagem dos participantes eleitos nas instâncias locais e regionais',
              descricao='Listagem dos participantes eleitos de cada região nas instâncias locais e regionais',
              criterios=['Documentação Normativa', 'Publicização e Transparência', 'Relatória e Memória do Processo']),
    '2': dict(peso=2, produto='Listas de presença com certificações',
              descricao='Formações concluídas: proposição de projetos - [X] pessoas certificadas no treinamento',
              criterios=['Dados de Participação', 'Documentação Normativa', 'Material de Apoio Técnico e Educativo', 'Publicização e Transparência']),
    '3': dict(peso=1, produto='Listas de presença com certificações',
              descricao='Formações concluídas: escrita de projetos e execução - [X] pessoas certificadas no treinamento',
              criterios=['Dados de Participação', 'Documentação Normativa', 'Material de Apoio Técnico e Educativo', 'Publicização e Transparência']),
    '4': dict(peso=1, produto='Material informativo e didático',
              descricao='Material informativo e didático, com a síntese da região para a população atingida, sobre a evolução do Anexo 1.1',
              criterios=['Material de Apoio Técnico e Educativo', 'Publicização e Transparência']),
    '5': dict(peso=1, produto='Listas de presença de todos os eventos',
              descricao='80% dos conselheiros com transporte e hospedagem disponibilizados para participação nos espaços participativos da EG',
              criterios=['Prestação de Contas', 'Dados de Participação', 'Publicização e Transparência']),
    '6': dict(peso=1, produto='Listagem dos participantes eleitos nos conselhos locais, regionais e setores',
              descricao='Documento apresentando a estrutura com os conselhos locais e regionais e seu regramento inicial',
              criterios=['Dados de Participação', 'Publicização e Transparência', 'Relatória e Memória do Processo', 'Documentação Normativa']),
    '7': dict(peso=2, produto='Listas de presença dos espaços decisórios',
              descricao='Envolvimento das pessoas atingidas, incluído fase preparatória e devolutiva, a cada processo decisório - MÍNIMO de 5 processos decisórios com [X] pessoas envolvidas',
              criterios=['Publicização e Transparência', 'Relatória e Memória do Processo', 'Dados de Participação']),
    '8': dict(peso=1, produto='Diagnóstico de danos atualizado e validado',
              descricao='Revisão do diagnóstico de danos coletivos/comunitários (formulário), se houver necessidade, a partir do Banco de Dados consolidado da Entidade Gestora e validado com os conselhos locais.',
              criterios=['Publicização e Transparência', 'Relatória e Memória do Processo', 'Dados de Participação']),
    '9': dict(peso=1, produto='Lista preliminar de projetos',
              descricao='Lista preliminar de projetos sugeridos pelas pessoas atingidas surgidos nas discussões dos espaços de participação - MÍNIMO 1 lista por Região',
              criterios=['Publicização e Transparência', 'Dados de Participação', 'Relatória e Memória do Processo']),
    '10': dict(peso=1, produto='Listas de presença dos encontros',
               descricao='Formações concluídas: crédito e microcrédito, focada em finanças solidárias - 3 encontros coletivos por região - MÍNIMO de participação de 80% dos conselhos locais contemplados na formação',
               criterios=['Dados de Participação', 'Documentação Normativa', 'Material de Apoio Técnico e Educativo', 'Publicização e Transparência']),
    '11': dict(peso=1, produto='Listas de presença com certificações',
               descricao='Formações concluídas com as pessoas atingidas: governança - [X] pessoas certificadas no treinamento',
               criterios=['Dados de Participação', 'Documentação Normativa', 'Material de Apoio Técnico e Educativo', 'Publicização e Transparência']),
    '12': dict(peso=2, produto='Listas de presença dos espaços decisórios',
               descricao='Envolvimento das pessoas atingidas, incluso fase preparatória, para contribuições ao plano participativo - MÍNIMO de [X] pessoas envolvidas em cada processo decisório',
               criterios=['Publicização e Transparência', 'Relatória e Memória do Processo', 'Dados de Participação']),
    '13': dict(peso=1, produto='Registro da formação com lista de presença e fotos',
               descricao='Formação para a EG feita por cada ATI, por região - contextualização do território',
               criterios=['Relatória e Memória do Processo', 'Dados de Participação']),
    '14': dict(peso=1, produto='Extratos das reuniões com lista de presença',
               descricao='Organizar reuniões para subsídio da manifestação técnica da EG sobre divisão de recursos - ao menos uma (1) reunião por região',
               criterios=['Publicização e Transparência', 'Relatória e Memória do Processo', 'Dados de Participação']),
    '15': dict(peso=1, produto='Documento com sistematização das propostas',
               descricao='Sistematização das proposições de cada região sobre estruturação do conselho inter-regional, com sugestão de proporcionalidade/representatividade',
               criterios=['Material de Apoio Técnico e Educativo', 'Relatória e Memória do Processo', 'Dados de Participação', 'Publicização e Transparência']),
    '16': dict(peso=1, produto='Lista de materiais de divulgação',
               descricao='Divulgação dos editais de projetos e de crédito e microcrédito para a população em todos os canais de comunicação das ATIs',
               criterios=['Material de Apoio Técnico e Educativo', 'Publicização e Transparência']),
    '17': dict(peso=1, produto='Lista de materiais de divulgação',
               descricao='Entrega/divulgação para as pessoas atingidas de material impresso e digital para auxiliá-las na decisão sobre projetos locais, regionais e PCTs',
               criterios=['Material de Apoio Técnico e Educativo', 'Publicização e Transparência']),
    '18': dict(peso=1, produto='Relatório Trimestral de prestação de contas',
               descricao='Prestação de contas trimestral, física e financeira, pelas ATIs, com base no material disponibilizado auditoria (meta mínima: publicação nos sítios eletrônicos, apresentação nas reuniões dos conselhos e instâncias regionais, jornal)',
               criterios=['Prestação de Contas', 'Dados de Participação', 'Publicização e Transparência']),
    'PI-1': dict(peso=2, produto='Listagem com materiais informativos produzidos',
                 descricao='Material didático informativo em formato impresso e digital sobre os temas do Acordo',
                 criterios=['Material de Apoio Técnico e Educativo', 'Publicização e Transparência']),
    'PI-2': dict(peso=2, produto='Relatório consolidado de demandas/propostas gerais (locais e regionais)',
                 descricao='Participação MÍNIMA superior a 50% dos membros da Instância Regional nas reuniões dos espaços participativos, com relatório consolidado de demandas/propostas gerais e devolução às comunidades, trimestralmente.',
                 criterios=['Publicização e Transparência', 'Relatória e Memória do Processo', 'Dados de Participação']),
    'PI-3': dict(peso=2, produto='Relatório de espaços com atores externos',
                 descricao='24 Reuniões com atores externos conforme demandas das Comissões Locais',
                 criterios=['Relatória e Memória do Processo', 'Dados de Participação']),
    'PI-4': dict(peso=1, produto='Relatório Trimestral de prestação de contas',
                 descricao='Apresentar prestação de contas físico-financeira da atuação das ATIs em linguagem simples. Participação MÍNIMA de 50% membros da Instância Regional',
                 criterios=['Prestação de Contas', 'Dados de Participação', 'Publicização e Transparência']),
    'PI-5': dict(peso=2, produto='Listas de presença dos debates',
                 descricao='Envolvimento das pessoas atingidas no debate sobre o andamento dos anexos - MÍNIMO de [X] pessoas envolvidas em cada processo',
                 criterios=['Publicização e Transparência', 'Relatória e Memória do Processo', 'Dados de Participação']),
    'PI-6': dict(peso=2, produto="Relatório didático contendo registro completo das atividades referentes à elaboração e acompanhamento de projetos dos Anexos I.3 e I.4 para os PCTs",
                 descricao="Envolvimento, esclarecimento e apoio aos PCT's para elaboração e acompanhamento de projetos dos Anexos I.3 e I.4",
                 criterios=['Publicização e Transparência', 'Relatória e Memória do Processo', 'Dados de Participação']),
}

# Fonte: META_DESCRICOES_R1R2_ (REVISAO_V2_CATALOGO.gs) — grupo R1R2 (R1/R2). Mesmos códigos do
# PADRAO reaproveitados com significado próprio — catálogo deliberadamente separado.
META_R1R2 = {
    '1': dict(peso=2, produto='Listas de presença com certificações',
              descricao='Formações concluídas: proposição de projetos - [X] pessoas certificadas no treinamento - com fase preparatória para 1º e 2º Ondas de decisões sobre projetos',
              criterios=['Documentação Normativa', 'Material de Apoio Técnico e Educativo', 'Dados de Participação', 'Publicização e Transparência']),
    '2': dict(peso=1, produto='Listas de presença com certificações',
              descricao='Formações concluídas: escrita de projetos e execução - [X] pessoas certificadas no treinamento - 1º e 2º Onda',
              criterios=['Documentação Normativa', 'Material de Apoio Técnico e Educativo', 'Dados de Participação', 'Publicização e Transparência']),
    '3': dict(peso=1, produto='Material informativo e didático',
              descricao='Material informativo e didático, com a síntese da região para a população atingida, sobre a evolução do Anexo 1.1, disponível em formato virtual e com apresentação presencial',
              criterios=['Material de Apoio Técnico e Educativo', 'Publicização e Transparência']),
    '4': dict(peso=1, produto='Listas de presença de todos os eventos',
              descricao='80% dos conselheiros com transporte e hospedagem disponibilizados para participação nos espaços participativos da EG',
              criterios=['Prestação de Contas', 'Dados de Participação', 'Publicização e Transparência']),
    '5': dict(peso=1, produto='Listagem dos participantes eleitos nos conselhos locais, regionais e setores',
              descricao='Documento apresentando a estrutura com os conselhos locais e regionais e seu regramento inicial',
              criterios=['Relatória e Memória do Processo', 'Documentação Normativa', 'Dados de Participação', 'Publicização e Transparência']),
    '6': dict(peso=1, produto='Listas de presença dos espaços decisórios',
              descricao='Convite para 100% dos conselheiros familiares de vítimas fatais com metodologia construída juntos aos familiares para no MÍNIMO 4 processos decisórios (2ª onda, crédito e microcrédito, assembleia final, monitoramento), com relato dos encaminhamentos e lista de presença',
              criterios=['Relatória e Memória do Processo', 'Dados de Participação', 'Publicização e Transparência']),
    '7': dict(peso=2, produto='Listas de presença dos espaços decisórios',
              descricao='Envolvimento das pessoas atingidas, incluído fase preparatória e devolutiva, a cada processo decisório - MÍNIMO de 5 processos decisórios com [X] pessoas envolvidas',
              criterios=['Relatória e Memória do Processo', 'Dados de Participação', 'Publicização e Transparência']),
    '8': dict(peso=1, produto='Diagnóstico de danos atualizado e validado',
              descricao='Revisão do diagnóstico de danos coletivos/comunitários (formulário), se houver necessidade, a partir do Banco de Dados consolidado da Entidade Gestora e validado com os conselhos locais.',
              criterios=['Relatória e Memória do Processo', 'Dados de Participação', 'Publicização e Transparência']),
    '9': dict(peso=1, produto='Lista preliminar de projetos',
              descricao='Lista preliminar de projetos sugeridos pelas pessoas atingidas surgidos nas discussões dos espaços de participação - MÍNIMO 1 lista por Região',
              criterios=['Relatória e Memória do Processo', 'Publicização e Transparência', 'Dados de Participação']),
    '10': dict(peso=1, produto='Listas de presença dos encontros',
               descricao='Formações concluídas: crédito e microcrédito, focada em finanças solidárias - 3 encontros coletivos por região - MÍNIMO de participação de 80% dos conselhos locais contemplados na formação',
               criterios=['Documentação Normativa', 'Material de Apoio Técnico e Educativo', 'Dados de Participação', 'Publicização e Transparência']),
    '11': dict(peso=1, produto='Listas de presença com certificações',
               descricao='Formações concluídas com as pessoas atingidas: governança - [X] pessoas certificadas no treinamento',
               criterios=['Documentação Normativa', 'Material de Apoio Técnico e Educativo', 'Dados de Participação', 'Publicização e Transparência']),
    '12': dict(peso=2, produto='Listas de presença dos espaços decisórios',
               descricao='Envolvimento das pessoas atingidas, incluído fase preparatória, para contribuições ao plano participativo - MÍNIMO de [X] pessoas envolvidas em cada processo decisório',
               criterios=['Relatória e Memória do Processo', 'Dados de Participação', 'Publicização e Transparência']),
    '13': dict(peso=1, produto='Lista de materiais de divulgação',
               descricao='Divulgação dos editais de projetos e crédito e microcrédito para a população em todos os canais de comunicação das ATIs',
               criterios=['Material de Apoio Técnico e Educativo', 'Publicização e Transparência']),
    '14': dict(peso=1, produto='Lista de materiais de divulgação',
               descricao='Entrega/divulgação para as pessoas atingidas de material impresso e digital para auxiliá-las na decisão sobre projetos locais, regionais e PCTs',
               criterios=['Material de Apoio Técnico e Educativo', 'Publicização e Transparência']),
    '15': dict(peso=1, produto='Relatório Trimestral de prestação de contas',
               descricao='Apresentar prestação de contas físico-financeira da atuação do trabalho das ATIs, considerando padrão mínimo de informações definido pela auditoria, em linguagem simples. Participação MÍNIMA superior a 50% dos membros da Instância Regional nas reuniões, PREFERENCIALMENTE presenciais, ocorridas nos espaços participativos.',
               criterios=['Prestação de Contas', 'Dados de Participação', 'Publicização e Transparência']),
    '16': dict(peso=1, produto='Extratos das reuniões com lista de presença',
               descricao='Organizar reuniões para subsídio da manifestação técnica da EG sobre divisão de recursos - ao menos uma (1) reunião por região',
               criterios=['Relatória e Memória do Processo', 'Dados de Participação', 'Publicização e Transparência']),
    'PI-1': dict(peso=2, produto='Listagem com materiais informativos produzidos',
                 descricao='Material didático informativo em formato impresso e digital sobre os temas do Acordo',
                 criterios=['Material de Apoio Técnico e Educativo', 'Publicização e Transparência']),
    'PI-2': dict(peso=2, produto='Relatório consolidado de demandas/propostas gerais (locais e regionais)',
                 descricao='Participação MÍNIMA superior a 50% dos membros da Instância Regional nas reuniões dos espaços participativos, com relatório consolidado de demandas/propostas gerais e devolução às comunidades, trimestralmente.',
                 criterios=['Relatória e Memória do Processo', 'Dados de Participação', 'Publicização e Transparência']),
    'PI-3': dict(peso=2, produto='Relatório de espaços com atores externos',
                 descricao='18 reuniões com atores externos conforme demandas das Comissões Locais, com relatório consolidado de espaços com atores externos do Acordo (exceto EG), por trimestre',
                 criterios=['Relatória e Memória do Processo', 'Dados de Participação']),
    'PI-4': dict(peso=1, produto='Relatório Trimestral de prestação de contas',
                 descricao='Apresentar prestação de contas físico-financeira da atuação do trabalho das ATIs, considerando padrão mínimo de informações definido pela auditoria, em linguagem simples. Participação MÍNIMA superior a 50% dos membros da Instância Regional nas reuniões, PREFERENCIALMENTE presenciais, ocorridas nos espaços participativos.',
                 criterios=['Prestação de Contas', 'Dados de Participação', 'Publicização e Transparência']),
    'PI-5': dict(peso=2, produto='Listas de presença dos debates',
                 descricao='Envolvimento das pessoas atingidas no debate sobre o andamento dos anexos - MÍNIMO de [X] pessoas envolvidas em cada processo',
                 criterios=['Relatória e Memória do Processo', 'Dados de Participação', 'Publicização e Transparência']),
    'PI-6': dict(peso=2, produto="Relatório didático contendo registro completo das atividades referentes à elaboração e acompanhamento de projetos dos Anexos I.3 e I.4 para os PCTs",
                 descricao="Envolvimento, esclarecimento e apoio aos PCT's para elaboração e acompanhamento de projetos dos Anexos I.3 e I.4",
                 criterios=['Publicização e Transparência', 'Relatória e Memória do Processo', 'Dados de Participação']),
}


class Command(BaseCommand):
    help = 'Popula o catálogo real de monitoramento de metas (Fase 4) — ver docstring do arquivo.'

    @transaction.atomic
    def handle(self, *args, **options):
        criterios_obj = {}
        for nome in CRITERIOS:
            obj, _ = criterio_qualidade_meta.objects.get_or_create(nome=nome)
            criterios_obj[nome] = obj
        self.stdout.write(f'{len(criterios_obj)} critérios de qualidade ok.')

        # regiao.grupo_plano_trabalho — R1/R2 = R1R2, R3/R4/R5 = PADRAO
        regiao.objects.filter(codigo__in=['R1', 'R2']).update(grupo_plano_trabalho='r1r2')
        regiao.objects.filter(codigo__in=['R3', 'R4', 'R5']).update(grupo_plano_trabalho='padrao')
        self.stdout.write('grupo_plano_trabalho das 5 regiões atualizado.')

        total = 0
        for grupo, catalogo, quantitativas in [
            ('padrao', META_PADRAO, QUANTITATIVAS_PADRAO),
            ('r1r2', META_R1R2, QUANTITATIVAS_R1R2),
        ]:
            for codigo, dados in catalogo.items():
                meta_obj, _ = meta_padrao_monitoramento.objects.update_or_create(
                    grupo_plano_trabalho=grupo, codigo=codigo,
                    defaults=dict(
                        descricao=dados['descricao'],
                        produto_principal=dados['produto'],
                        peso=dados['peso'],
                        indica_quantitativa=codigo in quantitativas,
                        tipo_valor_quantidade=TIPO_QUANTITATIVA.get(codigo) if codigo in quantitativas else None,
                    ),
                )
                meta_padrao_monitoramento_criterio.objects.filter(meta_padrao_monitoramento=meta_obj).delete()
                for nome_criterio in dados['criterios']:
                    meta_padrao_monitoramento_criterio.objects.get_or_create(
                        meta_padrao_monitoramento=meta_obj, criterio_qualidade=criterios_obj[_c(nome_criterio)],
                    )
                total += 1

        self.stdout.write(self.style.SUCCESS(
            f'{total} metas padrão de monitoramento cadastradas ({len(META_PADRAO)} PADRAO + {len(META_R1R2)} R1R2).'
        ))
        self.stdout.write(self.style.WARNING(
            'meta_regra_quantidade NÃO populada neste seed — ver docstring do arquivo e monitoramento.md.'
        ))
