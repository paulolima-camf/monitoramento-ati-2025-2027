# Monitoramento de Metas (Fase 4)

> Ver [`demandas.md`](demandas.md), seção "Fase 4", pro histórico de decisões.

## O que é esta parte do sistema

É o cálculo de **nota de cada meta** — o quanto a ATI está efetivamente cumprindo o que se
comprometeu no plano de trabalho, com peso, critério de qualidade, critério de quantidade, prazo
e evidência anexada. A nota trimestral que sai daqui é a mesma que alimenta
`avaliacao_desempenho_ati` (ver `orcamento.md`) — o desconto automático no repasse.

## Fonte: sistema real do João, não proposta especulativa

**Atualizado em 2026-08-07**: este projeto tem acesso local ao repositório do sistema que o João
já roda em produção paralela — `Sistema-CAMF-Final-stico` (Google Apps Script + Google Sheets),
pasta `monitoramento/`. Isso muda o que "implementar a Fase 4" significa: não é mais desenhar um
schema do zero a partir de descrição de reunião, é **portar um sistema que já funciona e já tem
regra de negócio testada há meses** — pesos, critérios, faixas de nota por meta e por região, os
dois grupos de plano de trabalho, tudo já real. Fluxo completo documentado no `Claude.md` do
próprio repositório do João.

### Os dois grupos de plano de trabalho — ponto central do schema

Cada região pertence a um "grupo de plano de trabalho" (`obterGrupoDaRegiao_()` no sistema do
João):

| Grupo | Regiões | Metas |
|---|---|---|
| `PADRAO` | R3 (NACAB), R4 e R5 (Guaicuy) | Metas 1–18 + PI-1 a PI-6 |
| `R1R2` | R1 (IBGP), R2 (ADAI) | Metas 1–16 + PI-1 a PI-6 (plano próprio) |

**Os dois grupos reaproveitam os mesmos códigos de meta** (ex.: "Meta 7" existe nos dois), mas
descrição, critérios de qualidade, peso e faixas de quantidade podem ser **completamente
diferentes** entre eles pro mesmo código — nunca assumir que "Meta N" significa a mesma coisa nos
dois grupos. Implementado como campo `grupo_plano_trabalho` em `ati_camf.regiao` (`padrao`/`r1r2`)
+ mesmo campo em `meta_padrao_monitoramento`, formando dois catálogos paralelos.

## Tabelas implementadas (2026-08-07)

App `camf` (mesmo app de `avaliacao_desempenho_ati`, ver `orcamento.md`).

### `criterio_qualidade_meta`
Catálogo fixo de 6 critérios: Documentação Normativa, Relatória e Memória do Processo, Dados de
Participação, Material de Apoio Técnico e Educativo, Publicização e Transparência, Prestação de
Contas.

### `meta_padrao_monitoramento`
**Não confundir com `ati_orc.meta`** (que é local ao plano de cada ATI, ver `orcamento.md`) —
esta é a meta *conceitual*, comparável entre ATIs do mesmo grupo. Chave: `(grupo_plano_trabalho,
codigo)`. Campos: `descricao`, `produto_principal`, `peso` (1 ou 2), `indica_quantitativa`
(bool), `tipo_valor_quantidade` (Número/Percentual, só quando quantitativa),
`criterios_qualidade` (M:N com `criterio_qualidade_meta`).

### `meta_padrao_monitoramento_criterio`
Tabela de vínculo M:N, inline no admin.

### `meta_regra_quantidade`
Faixa de valor → nota, por meta padrão **e por região** — a mesma meta pode ter régua diferente
em cada região, mesmo dentro do mesmo grupo (ex.: Meta 2 tem faixas diferentes em Região 4 e
Região 5 do Guaicuy, apesar de as duas serem PADRAO). Campos: `meta_padrao_monitoramento`,
`regiao`, `valor_min`, `valor_max` (vazio = sem teto, é a melhor banda), `nota`.

**Schema implementado, mas nenhuma linha carregada ainda** — ver "O que falta" abaixo.

### `registro_entrega`
Tabela central — uma linha por entrega registrada por uma ATI contra uma meta, num período
avaliatório. Espelha as colunas reais das planilhas-fonte de cada região (`CONFIG.colunasChave`
no sistema do João). Chave natural de origem: par `(id_externo, origem)` — mesmo padrão de
deduplicação usado lá. Campos principais: `meta_padrao_monitoramento`, `regiao`, `n_entrega`,
`dt_prevista`, `dt_entrega`, `periodo_avaliatorio`, `nota_prazo`, `nota_qualidade`,
`qtd_metas_aplicadas`, `nota_quantidade`, `nota_item` (com pesquisa, teto 8,5),
`nota_item_sem_pesquisa` (sem pesquisa, teto 10), `link_url`, `responsavel`, `cpf`, `status`
(Pendente/Validado/Incompleto/Rejeitado/Cancelado/Excluído da fonte), `comentario`.

**Nota de privacidade**: `cpf` é campo sensível — está fiel ao sistema real (é o CPF de quem
registrou a entrega, normalmente equipe da ATI, não pessoa atingida), mas vale revisar se
precisa mesmo ficar em texto puro quando isso for pra produção de verdade.

### Fórmula de cálculo (fica na aplicação, não no banco)

Pesos de prazo/qualidade/quantidade dependem de `meta_padrao_monitoramento.indica_quantitativa`:

| | Prazo | Quantidade | Qualidade | Pesquisa |
|---|---|---|---|---|
| Com pesquisa, meta quantitativa | 0,35 | 0,35 | 0,15 | — (nota de pesquisa manual) |
| Com pesquisa, meta não quantitativa | 0,70 | 0 | 0,15 | — |
| Sem pesquisa, meta quantitativa | 0,35 | 0,35 | 0,30 | n/a |
| Sem pesquisa, meta não quantitativa | 0,70 | 0 | 0,30 | n/a |

`nota_item` = soma ponderada, teto **8,5**. `nota_item_sem_pesquisa` = soma ponderada, teto
**10**. Isso não foi implementado como lógica no Django ainda (é view/service, não schema) — fica
documentado aqui como referência exata pra quando for implementar.

## O que já foi carregado (seed real, não fictício)

`python manage.py seed_monitoramento_catalogo` — idempotente, popula:
- As 5 regiões com `grupo_plano_trabalho` correto.
- 6 critérios de qualidade.
- **46 metas padrão** (24 do grupo PADRAO + 22 do grupo R1R2), com descrição, produto principal,
  peso e critérios de qualidade **transcritos diretamente do catálogo real** (`REVISAO_V2_CATALOGO.gs`).

## O que falta (próximo passo mecânico, não decisão de schema)

**`meta_regra_quantidade` está com o schema pronto mas vazio.** As faixas de nota por quantidade
(~15 metas × até 5 regiões × ~6 faixas cada, ~300 linhas) vivem em
`METAS_QUANTITATIVAS_REVISAO_V2_` no mesmo arquivo `REVISAO_V2_CATALOGO.gs` — não foram
transcritas ainda porque o volume e o risco de erro de transcrição eram grandes demais pra fazer
de uma vez, junto com o resto. É trabalho mecânico (copiar tabela por tabela), não uma decisão de
arquitetura nova — próxima sessão.

**Revisão técnica** (fila `REVISOES` + log append-only `HISTORICO_REVISOES` do sistema do João)
também não foi portada — é fluxo operacional (estado temporário + diff), não dado permanente.
Fica pra depois que `registro_entrega` estiver populado com dado real.

## Duas inconsistências reais encontradas na fonte (não resolvidas — é o sistema do João, não erro nosso)

- **Meta '14' (grupo PADRAO)**: `MONITORAMENTO_CORE.gs` ainda lista ela como quantitativa, mas
  `REVISAO_V2_CATALOGO.gs` tem um comentário dizendo que ela foi removida das quantitativas em
  10/07/2026 (Ofício CAMF 22/2026) — sem faixa de nota associada. Neste projeto, seguimos o
  catálogo de regras (não quantitativa), por ser o mais atualizado.
- **Meta '18' (grupo PADRAO)**: tratada como quantitativa com uma regra especial de data
  (`isMetaQuantitativaComDataPrevista_`), mas não encontrei faixa de nota pra ela no dicionário de
  regras lido — pode estar em outra parte do sistema que não abri ainda.

Vale mencionar pro João quando tiver oportunidade — pode ser cruzamento que ele já resolveu em
outro lugar, ou uma pendência real dele também.

## Indicador/meta enriquecido — status real, não mais "travado"

O item "peso, fonte de dados, critérios" (Decisão 2, item 4, `demandas.md`) **deixa de estar
travado por completo** com este achado: peso e critérios de qualidade já estão no catálogo real
implementado acima. **O que ainda depende de conversa com as ATIs** é outra coisa: a
"organização" entre o que a ATI já registra hoje no formulário dela (`formularioibgp_main`,
`formularioadai_main`, `formularionacab_main`, `formularioguaicuy_main`) e o que este banco novo
vai efetivamente pedir — isso sim é decisão institucional, não técnica, e continua em aberto.

## Status atual

- ✅ **Schema implementado e testado (2026-08-07)** — `criterio_qualidade_meta`,
  `meta_padrao_monitoramento` (+ critério M:N), `meta_regra_quantidade`, `registro_entrega`.
  Admin com inlines. Smoke-test de 77 models (changelist + add) sem falhas.
- ✅ **Catálogo real carregado** — 46 metas, 6 critérios, 2 grupos, direto do sistema do João
  (não é mais proposta, é transcrição de dado real).
- 🔜 Faixas de nota por quantidade (`meta_regra_quantidade`) — schema pronto, dado não
  transcrito ainda (~300 linhas, próxima sessão).
- 🔜 Revisão técnica (fila + histórico) — não portada ainda.
- ⏸️ Fórmula de cálculo de nota — documentada aqui, não implementada como lógica de aplicação.
- ❓ Pergunta J5 (fórmula ÷2/÷3 dos Quadros 7/8) continua sem resposta — ver `perguntas.md`.
