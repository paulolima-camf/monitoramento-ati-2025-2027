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
from camf.models import (criterio_qualidade_meta, meta_padrao_monitoramento,
                         meta_padrao_monitoramento_criterio, meta_regra_quantidade)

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

# =============================================================================================
# Faixas de nota por quantidade (Frente B, 30/09/2026) — transcrição de METAS_QUANTITATIVAS_
# REVISAO_V2_ (REVISAO_V2_CATALOGO.gs). Cada faixa é (valor_min, valor_max, nota); `None` = banda
# aberta (min None = "até valor_max"; max None = "a partir de valor_min", a melhor banda). A régua
# varia por meta E por região, mesmo dentro do mesmo grupo — por isso a chave inclui a região.
# Regiões: R3/R4/R5 = grupo PADRAO; R1/R2 = grupo R1R2 (ver monitoramento.md).
_P80 = [(80, None, 10), (70, 79, 9), (60, 69, 8), (50, 59, 6), (40, 49, 4), (None, 39, 0)]
_P50 = [(50, None, 10), (45, 49, 9), (40, 44, 8), (30, 39, 6), (25, 29, 4), (None, 24, 0)]
_P100 = [(100, None, 10), (90, 99, 9), (80, 89, 8), (60, 79, 6), (40, 59, 4), (None, 39, 0)]
_R3_2 = [(1000, None, 10), (900, 999, 9), (700, 899, 8), (500, 699, 6), (200, 499, 4), (None, 199, 0)]
_R3_3 = [(100, None, 10), (90, 99, 9), (70, 89, 8), (50, 69, 6), (20, 49, 4), (None, 19, 0)]
_R3_7 = [(270, None, 10), (250, 269, 9), (200, 249, 8), (135, 199, 6), (100, 134, 4), (None, 99, 0)]
_R3_11 = [(50, None, 10), (40, 49, 9), (35, 39, 8), (25, 34, 6), (15, 24, 4), (None, 14, 0)]
_M2_R4 = [(282, None, 10), (254, 281, 9), (197, 253, 8), (141, 196, 6), (56, 140, 4), (None, 55, 0)]
_M2_R5 = [(1473, None, 10), (1326, 1472, 9), (1031, 1325, 8), (737, 1030, 6), (294, 736, 4), (None, 293, 0)]
_M3_R4 = [(28, None, 10), (25, 27, 9), (20, 24, 8), (14, 19, 6), (3, 13, 4), (None, 2, 0)]
_M3_R5 = [(147, None, 10), (132, 146, 9), (103, 131, 8), (74, 102, 6), (29, 73, 4), (None, 28, 0)]
_M7_R4 = [(54, None, 10), (50, 53, 9), (40, 49, 8), (30, 39, 6), (23, 29, 4), (None, 22, 0)]
_M7_R5 = [(144, None, 10), (133, 143, 9), (107, 132, 8), (73, 106, 6), (27, 72, 4), (None, 26, 0)]
_M11_R4 = [(15, None, 10), (12, 14, 9), (11, 11, 8), (8, 10, 6), (5, 7, 4), (None, 4, 0)]
_M11_R5 = [(73, None, 10), (65, 72, 9), (55, 64, 8), (45, 54, 6), (30, 44, 4), (None, 29, 0)]
_M1_R1 = [(3211, None, 10), (2890, 3210, 9), (2569, 2889, 8), (1927, 2568, 6), (1284, 1926, 4), (None, 1283, 0)]
_M1_R2 = [(4034, None, 10), (3631, 4033, 9), (3227, 3630, 8), (2420, 3226, 6), (1614, 2419, 4), (None, 1613, 0)]
_M2_R1 = [(322, None, 10), (290, 321, 9), (258, 289, 8), (193, 257, 6), (129, 192, 4), (None, 128, 0)]
_M2_R2 = [(403, None, 10), (363, 402, 9), (322, 362, 8), (242, 321, 6), (161, 241, 4), (None, 160, 0)]
_M7_R1 = [(352, None, 10), (317, 351, 9), (282, 316, 8), (211, 281, 6), (141, 210, 4), (None, 140, 0)]
_M7_R2 = [(380, None, 10), (342, 379, 9), (304, 341, 8), (228, 303, 6), (152, 227, 4), (None, 151, 0)]
_M11_R1 = [(161, None, 10), (145, 160, 9), (129, 144, 8), (97, 128, 6), (64, 96, 4), (None, 63, 0)]
_M11_R2 = [(201, None, 10), (181, 200, 9), (161, 180, 8), (121, 160, 6), (80, 120, 4), (None, 79, 0)]

FAIXAS_QUANTIDADE = {
    '2': {'R3': _R3_2, 'R4': _M2_R4, 'R5': _M2_R5, 'R1': _M2_R1, 'R2': _M2_R2},
    '3': {'R3': _R3_3, 'R4': _M3_R4, 'R5': _M3_R5},
    '5': {'R3': _P80, 'R4': _P80, 'R5': _P80},
    '7': {'R3': _R3_7, 'R4': _M7_R4, 'R5': _M7_R5, 'R1': _M7_R1, 'R2': _M7_R2},
    '10': {'R3': _P80, 'R4': _P80, 'R5': _P80, 'R1': _P80, 'R2': _P80},
    '11': {'R3': _R3_11, 'R4': _M11_R4, 'R5': _M11_R5, 'R1': _M11_R1, 'R2': _M11_R2},
    '12': {'R3': _R3_7, 'R4': _M7_R4, 'R5': _M7_R5, 'R1': _M7_R1, 'R2': _M7_R2},
    'PI-2': {'R3': _P50, 'R4': _P50, 'R5': _P50, 'R1': _P50, 'R2': _P50},
    'PI-4': {'R3': _P50, 'R4': _P50, 'R5': _P50, 'R1': _P50, 'R2': _P50},
    'PI-5': {'R3': _R3_7, 'R4': _M7_R4, 'R5': _M7_R5, 'R1': _M7_R1, 'R2': _M7_R2},
    '1': {'R1': _M1_R1, 'R2': _M1_R2},
    '4': {'R1': _P80, 'R2': _P80},
    '6': {'R1': _P100, 'R2': _P100},
    '15': {'R1': _P50, 'R2': _P50},
}
_GRUPO_DA_REGIAO = {'R1': 'r1r2', 'R2': 'r1r2', 'R3': 'padrao', 'R4': 'padrao', 'R5': 'padrao'}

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

        # ---------------------------------------------------------------- faixas de quantidade
        regioes = {r.codigo: r for r in regiao.objects.all()}
        faixas = 0
        sem_meta = []
        for codigo_meta, por_regiao in FAIXAS_QUANTIDADE.items():
            for cod_regiao, regras in por_regiao.items():
                reg = regioes.get(cod_regiao)
                meta_obj = meta_padrao_monitoramento.objects.filter(
                    grupo_plano_trabalho=_GRUPO_DA_REGIAO[cod_regiao], codigo=codigo_meta).first()
                if reg is None or meta_obj is None:
                    sem_meta.append(f'{codigo_meta}/{cod_regiao}')
                    continue
                # delete+create por (meta, região) para o seed ser idempotente sem depender da
                # chave única (NULL de banda aberta é "distinto" no MySQL e não barra duplicata).
                meta_regra_quantidade.objects.filter(
                    meta_padrao_monitoramento=meta_obj, regiao=reg).delete()
                for vmin, vmax, nota in regras:
                    meta_regra_quantidade.objects.create(
                        meta_padrao_monitoramento=meta_obj, regiao=reg,
                        valor_min=vmin, valor_max=vmax, nota=nota)
                    faixas += 1

        self.stdout.write(self.style.SUCCESS(f'{faixas} faixas de quantidade cadastradas.'))
        if sem_meta:
            self.stdout.write(self.style.WARNING(
                f'{len(sem_meta)} combinações meta/região sem meta padrão correspondente '
                f'(ignoradas): {sem_meta[:8]}'))
