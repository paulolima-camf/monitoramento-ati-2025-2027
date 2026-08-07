# Monitoramento de Metas (Fase 4)

> Ver [`demandas.md`](demandas.md), seção "Fase 4", pro histórico completo de decisões.

## O que é esta parte do sistema

É o cálculo de **nota de cada meta** — o quanto a ATI está efetivamente cumprindo o que se
comprometeu no plano de trabalho, com peso, critério de qualidade, critério de quantidade,
prazo, e evidência anexada. Hoje isso vive **inteiramente fora do banco**: no "dicionário de
metas" pessoal do João (Google Sheets) + um Apps Script que ele mesmo escreveu, que já calcula
nota de forma automatizada — é sistema real, só que paralelo, sem apoio de TI, fora do Django.

Diferente de `espacoparticipativo.md` (que partiu de um modelo oficial nunca implementado), aqui
já existe um **sistema funcionando de verdade** — só que fora do banco. O trabalho da Fase 4 é
trazer essa lógica pra dentro do Django, não inventar do zero.

## Por que ainda não foi implementado

Diferente das outras 3 partes, aqui não há como avançar sozinho sem risco real de errar: o
schema depende dos detalhes exatos do dicionário de metas e da fórmula de nota do João — dado que
não está disponível neste projeto sem ler o Apps Script real dele com calma (ou sem ele mesmo
explicar). Uma sessão anterior já leu o código real e levantou a proposta de schema abaixo, mas
ela não foi implementada nem revisada com o João depois disso.

Há inclusive um ponto específico já identificado como incerto: a fórmula de nota final parece ter
uma divisão adicional (÷2 ou ÷3) nos Quadros 7/8 dos documentos oficiais que **não bate** com o
sistema real do João — ver `perguntas.md`, pergunta J5, ainda sem resposta.

## Proposta de schema (não implementada — levantada lendo o código real do João)

`meta_catalogo`: numeração de meta é **local a cada ATI** ("a meta 1 do IBGP não é a meta 1 do
NACAB"), definida pelas Instituições de Justiça e anexada em cada plano de trabalho. Schema
precisaria de dois níveis:
- `meta_local` — id conforme numerado no plano de cada ATI. **Já existe uma versão mínima disso
  na Fase 1**: é o `ati_orc.meta` documentado em `orcamento.md` (`plano` + `codigo_local` +
  `descricao`).
- `meta_conceitual`/canônica — o que a meta *significa* de fato, comparável entre ATIs — mais uma
  tabela de equivalência ligando as duas. **Não implementada.**

Outras tabelas propostas, nenhuma implementada:
- `meta_criterio_qualidade`: M:N com catálogo fixo de 6 categorias — Documentação Normativa,
  Relatória e Memória do Processo, Dados de Participação, Material de Apoio Técnico e Educativo,
  Publicização e Transparência, Prestação de Contas.
- `meta_regra_quantidade`: faixa de valores → nota, por meta **e por região** (a mesma meta pode
  ter régua de nota diferente dependendo da região).
- `meta_entrega_esperada`: catálogo de datas previstas por meta/entrega/grupo.
- `registro_entrega` (tabela central): meta, região, origem, entrega, datas, notas
  (prazo/qualidade/quantidade/item), link de evidência, responsável, status
  (`PENDENTE/VALIDADO/INCOMPLETO/REJEITADO/CANCELADO/EXCLUIDO_FONTE`), comentário.
- `revisao_tecnica`/`historico_revisao`: log append-only de mudanças (campo, de/para, revisor) —
  suporta a revisão técnica detalhada que a Josi já conduz hoje manualmente sobre os planos.

## Indicador/meta enriquecido (item 4, Decisão 2 do `demandas.md`)

Complementar ao schema acima — hoje `indicador`/`indicador_padrao` (ver `orcamento.md`) só têm
`nome`, `classificacao_indicador` (processo/resultado) e `meta_valor`. Faltam, todos vivendo hoje
só no dicionário do João: **peso (%)**, fonte de dados primária, descrição, fatores de risco,
"entrega correspondente da Entidade Gestora" (a EG já existe como `instituicao.tipo` — ver
`orcamento.md` — mas o vínculo de entrega correspondente não existe ainda), critérios de
prazo/qualidade/quantidade, temporalidade, número de "entrega"/parcela.

## Status atual

- ❌ **Não implementado.** Nenhuma tabela deste documento existe no schema hoje.
- 📄 Proposta de schema já levantada (lendo código real do João em sessão anterior), mas não
  revisada com ele nem estressada via `/grill-me`.
- ❓ Pendência aberta: fórmula de nota final (possível divisão ÷2 ou ÷3 nos Quadros 7/8 que não
  bate com o sistema real) — pergunta J5 em `perguntas.md`, sem resposta ainda.
- ⏸️ Prioridade #3 na ordem combinada com João: banco pronto → espaços participativos →
  monitoramento de metas. Não é elegível pra avanço autônomo sem o dado do João em mãos.
