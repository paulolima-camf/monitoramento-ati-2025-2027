# Graph Report - monitoramento-ati-2025-2027  (2026-08-11)

## Corpus Check
- Corpus is ~47,326 words - fits in a single context window. You may not need a graph.

## Summary
- 590 nodes · 777 edges · 145 communities (44 shown, 101 thin omitted)
- Extraction: 98% EXTRACTED · 2% INFERRED · 0% AMBIGUOUS · INFERRED: 13 edges (avg confidence: 0.63)
- Token cost: 0 input · 160,512 output

## Community Hubs (Navigation)
- Community 0
- Community 1
- Community 2
- Community 3
- Community 4
- Community 5
- Community 6
- Community 7
- Community 8
- Community 9
- Community 10
- Community 11
- Community 12
- Community 13
- Community 14
- Community 15
- Community 16
- Community 17
- Community 18
- Community 19
- Community 20
- Community 21
- Community 22
- Community 23
- Community 24
- Community 25
- Community 26
- Community 27
- Community 28
- Community 29
- Community 30
- Community 31
- Community 32
- Community 33
- Community 34
- Community 35
- Community 36
- Community 37
- Community 38
- Community 39
- Community 40
- Community 41
- Community 42
- Community 43
- Community 44
- Community 45
- Community 46
- Community 47
- Community 48
- Community 49
- Community 50
- Community 51
- Community 52
- Community 53
- Community 54
- Community 55
- Community 56
- Community 57
- Community 58
- Community 59
- Community 60
- Community 61
- Community 62
- Community 63
- Community 64
- Community 65
- Community 66
- Community 67
- Community 68
- Community 69
- Community 70
- Community 71
- Community 72
- Community 73
- Community 74
- Community 75
- Community 91
- Community 92
- Community 93
- Community 94
- Community 95
- Community 102
- Community 103
- Community 104
- Community 105
- Community 106
- Community 107
- Community 108
- Community 109
- Community 110
- Community 111
- Community 112
- Community 113
- Community 114
- Community 115
- Community 116
- Community 117
- Community 118
- Community 119
- Community 120
- Community 121
- Community 122
- Community 123
- Community 124
- Community 125
- Community 126
- Community 127
- Community 128
- Community 129
- Community 130
- Community 131
- Community 132
- Community 133
- Community 134
- Community 135
- Community 137
- Community 138
- Community 139
- Community 140
- Community 141
- Community 143
- Community 144

## God Nodes (most connected - your core abstractions)
1. `BaseAdmin` - 77 edges
2. `Command` - 62 edges
3. `Meta` - 26 edges
4. `Meta` - 23 edges
5. `meta` - 17 edges
6. `Meta` - 14 edges
7. `monitoramento-ati-2025-2027 (CLAUDE.md)` - 10 edges
8. `Demandas — ciclo 2025-2027` - 8 edges
9. `Orçamento e Planejamento de Atividades` - 8 edges
10. `EventoAdmin` - 7 edges

## Surprising Connections (you probably didn't know these)
- `atividade_avaliacao / plano_avaliacao (app camf)` --semantically_similar_to--> `avaliacao_desempenho_ati (tabela, app camf)`  [INFERRED] [semantically similar]
  atividade.md → orcamento.md
- `registro_entrega` --semantically_similar_to--> `avaliacao_desempenho_ati (tabela, app camf)`  [INFERRED] [semantically similar]
  monitoramento.md → orcamento.md
- `Faixa de ID por ATI (bloco de milhão)` --semantically_similar_to--> `Achado crítico: catálogos pequenos com ID diferente de produção`  [INFERRED] [semantically similar]
  CLAUDE.md → orcamento.md
- `Relação evento ↔ espaço participativo (não são sinônimos)` --semantically_similar_to--> `atividade_avaliacao / plano_avaliacao (app camf)`  [INFERRED] [semantically similar]
  espacoparticipativo.md → atividade.md
- `ContaBancariaAdmin` --inherits--> `BaseAdmin`  [EXTRACTED]
  ati_acomp/admin.py → ati_camf/admin.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Fluxo de validação da Fase 1 com scripts reais de ATI** — demandas_decisao4, atividade_validacao_script_real, claude_db_default_achado, claude_faixa_id_ati [INFERRED 0.85]
- **Modelo de espaço participativo (Apêndice B)** — espacoparticipativo_espaco_participativo, espacoparticipativo_participante, espacoparticipativo_espaco_participativo_participante, espacoparticipativo_categoria_espaco_participativo [EXTRACTED 1.00]
- **Design de controle de acesso por ATI** — system_design_usuario_instituicao, system_design_grupos_permissoes, system_design_instituicao_scoped_admin_mixin, demandas_controle_acesso_ati [EXTRACTED 1.00]

## Communities (145 total, 101 thin omitted)

### Community 1 - "Community 1"
Cohesion: 0.07
Nodes (21): atividade_padrao, cargo_padrao, categoria_espaco_participativo, classificacao_atividade, classificacao_grupo_social, classificacao_rh, funcionario_camf, indicador_padrao (+13 more)

### Community 2 - "Community 2"
Cohesion: 0.08
Nodes (19): Migration, conta_bancaria, conta_bancaria_documento, conta_bancaria_extrato, detalhe_atividade_comunidade, detalhe_atividade_grupo_social, espaco_participativo, espaco_participativo_participante (+11 more)

### Community 3 - "Community 3"
Cohesion: 0.11
Nodes (18): Popula o banco local com dado de demonstração: catálogo básico (baseado nos…, atividade, detalhe_atividade, detalhe_atividade_rubrica, funcionario, funcionario_custo, indicador, indicador_atividade (+10 more)

### Community 4 - "Community 4"
Cohesion: 0.11
Nodes (32): AtividadePadraoAdmin, BaseAdmin, CargoPadraoAdmin, CategoriaAtividadeAdmin, CategoriaEspacoParticipativoAdmin, CboAdmin, ClassificacaoAtividadeAdmin, ClassificacaoEventoAdmin (+24 more)

### Community 5 - "Community 5"
Cohesion: 0.06
Nodes (31): AtividadeAvaliacaoAdmin, AvaliacaoDesempenhoAtiAdmin, ComunidadeAdmin, CriterioQualidadeMetaAdmin, EventoAtividade, EventoAtividadeAdmin, EventoAtividadePadrao, EventoAtividadePadraoAdmin (+23 more)

### Community 6 - "Community 6"
Cohesion: 0.09
Nodes (21): AtividadeAdmin, AtividadeInline, DetalheAtividadeAdmin, DetalheAtividadeRubricaAdmin, DetalheAtividadeRubricaInline, FuncionarioAdmin, FuncionarioCustoAdmin, FuncionarioCustoInline (+13 more)

### Community 7 - "Community 7"
Cohesion: 0.11
Nodes (20): Roteiro sugerido pra demonstração ao vivo, Tabela: o que muda de fato no banco (Antes/Agora), atividade_avaliacao / plano_avaliacao (app camf), Josimara Sampaio Magalhães (Josi), Decisão 2 — modelagem das entidades novas, Fase 4 — Monitoramento (metas), participante (tabela), Relação evento ↔ espaço participativo (não são sinônimos) (+12 more)

### Community 8 - "Community 8"
Cohesion: 0.23
Nodes (17): Apresentação — Sistema de Monitoramento das ATIs, ciclo 2025-2027, Atividade — Execução Financeira e de RH, monitoramento-ati-2025-2027 (CLAUDE.md), Demandas — ciclo 2025-2027, Espaço Participativo (Fase 3), Explicação — pra você entender de verdade o que foi feito, Como rodar e subir o projeto (sem precisar do Claude Code), Monitoramento de Metas (Fase 4) (+9 more)

### Community 9 - "Community 9"
Cohesion: 0.12
Nodes (15): ContaBancariaAdmin, ContaBancariaDocumentoAdmin, ContaBancariaExtratoAdmin, ContaBancariaExtratoInline, DetalheAtividadeComunidadeAdmin, DetalheAtividadeGrupoSocialAdmin, EspacoParticipativoAdmin, EspacoParticipativoParticipanteInline (+7 more)

### Community 10 - "Community 10"
Cohesion: 0.13
Nodes (8): atividade_avaliacao, evento, evento_instituicao, grupo_social_classificacao_grupo_social, Meta, objetivo_camf, objetivo_camf_relatorio, plano_avaliacao

### Community 11 - "Community 11"
Cohesion: 0.15
Nodes (4): Migration, comunidade, evento_atividade, funcionario_camf_evento

### Community 12 - "Community 12"
Cohesion: 0.18
Nodes (8): atomic, _c(), Command, BaseCommand, Popula o catálogo REAL de monitoramento de metas (Fase 4) — transcrito…, meta_padrao_monitoramento, meta_padrao_monitoramento_criterio, Catálogo de metas do monitoramento — **não confundir com `ati_orc.meta`** (que…

### Community 13 - "Community 13"
Cohesion: 0.20
Nodes (11): Achado: default= do Django não gera DEFAULT real no MySQL, Faixa de ID por ATI (bloco de milhão), seed_demo (management command), Os dois problemas técnicos achados (default ausente, faixa de ID), Achado crítico: catálogos pequenos com ID diferente de produção, import_catalogo_producao (management command), C1 — faixa de ID de cada ATI, Catálogos pequenos — confirmar processo de referência por ID (+3 more)

### Community 14 - "Community 14"
Cohesion: 0.33
Nodes (4): Command, extrai_insert(), BaseCommand, Corrige um achado crítico (2026-08-07): os catálogos pequenos deste projeto…

### Community 16 - "Community 16"
Cohesion: 0.40
Nodes (3): Command, BaseCommand, Prepara os grupos de permissão do controle de acesso por ATI (Fase 2/3) — ver…

### Community 17 - "Community 17"
Cohesion: 0.50
Nodes (4): Prova real: scripts SQL de uma ATI de verdade, Validação com script SQL real do Guaicuy (6 tabelas), Decisão 4 — validar com script SQL real de ATI piloto, O que significa rodar um script SQL de uma ATI

### Community 19 - "Community 19"
Cohesion: 0.67
Nodes (4): Crítica ao schema herdado (booleanos de anexo em vez de FK única), João Pedro Guimarães Vila Real, Poeri do Carmo Mário, Decisão 0 — mesmo projeto/banco, banco novo, ou híbrido?

### Community 20 - "Community 20"
Cohesion: 0.50
Nodes (4): Checklist de implementação — Fase 1, C2 — outras tabelas/scripts além das 6 testadas (mais urgente), G1 — autorização pra seguir pra produção, Bloco crítico: lista exata de tabelas ORC que as ATIs mandam

### Community 21 - "Community 21"
Cohesion: 0.67
Nodes (3): Passo a passo — rodando scripts de exemplo pelo DBeaver, lancamento, timesheet

### Community 36 - "Community 36"
Cohesion: 0.67
Nodes (3): Carlos, Paulo (usuário, TI GPACC/CAMF), Prazo crítico (Carlos sai 17/08/2026)

### Community 37 - "Community 37"
Cohesion: 0.67
Nodes (3): Controle de acesso por ATI (item 17, requisito futuro), InstituicaoScopedAdminMixin, usuario_instituicao (M:N User↔instituicao)

## Knowledge Gaps
- **118 isolated node(s):** `ContaBancariaExtratoInline`, `EspacoParticipativoParticipanteInline`, `Migration`, `Migration`, `Migration` (+113 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **101 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Command` connect `Community 0` to `Community 2`, `Community 3`?**
  _High betweenness centrality (0.104) - this node is a cross-community bridge._
- **Why does `BaseAdmin` connect `Community 4` to `Community 5`, `Community 6`, `Community 9`, `Community 15`, `Community 24`?**
  _High betweenness centrality (0.030) - this node is a cross-community bridge._
- **Why does `EventoAdmin` connect `Community 15` to `Community 4`, `Community 5`?**
  _High betweenness centrality (0.010) - this node is a cross-community bridge._
- **Are the 6 inferred relationships involving `Command` (e.g. with `conta_bancaria` and `fornecedor`) actually correct?**
  _`Command` has 6 INFERRED edges - model-reasoned connections that need verification._
- **What connects `ContaBancariaExtratoInline`, `EspacoParticipativoParticipanteInline`, `Migration` to the rest of the system?**
  _118 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Community 0` be split into smaller, more focused modules?**
  _Cohesion score 0.07012987012987013 - nodes in this community are weakly interconnected._
- **Should `Community 1` be split into smaller, more focused modules?**
  _Cohesion score 0.06852497096399536 - nodes in this community are weakly interconnected._