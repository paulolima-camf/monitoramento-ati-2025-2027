# Orçamento e Planejamento de Atividades

> Ver [`demandas.md`](demandas.md) pro histórico completo de decisões e [`CLAUDE.md`](CLAUDE.md)
> pro contexto institucional. Este documento é só sobre esta fatia do sistema: o que a ATI
> **planeja fazer** e **quanto planeja gastar** — não o que de fato já aconteceu (isso é
> [`atividade.md`](atividade.md)).

> 🗺️ **Mapa visual das 14 tabelas de `ati_orc`** (o que cada uma representa, como se relacionam,
> e exatamente o que é novo/removido/renomeado frente à produção): publicado como página à parte
> — https://claude.ai/code/artifact/0376f2b6-b4cd-4dfb-b345-a07ef0ae18e3. O conteúdo detalhado
> abaixo é a fonte de verdade; a página é a visão de conjunto pra quem prefere ver antes de ler.

## O que é esta parte do sistema

Cada ATI, dentro de cada plano de trabalho (Anexo I.1 ou Participação Informada), define um
conjunto de **atividades** — cada uma ligada a uma única **meta** — com um **orçamento** próprio,
detalhado mês a mês, por rubrica. É a espinha dorsal financeira do acompanhamento: sem essa
estrutura, não dá pra responder "quanto a ATI X planeja gastar em maio de 2027 na rubrica
Material de Consumo, dentro da atividade Y, que serve à meta Z".

## Por que é a prioridade #1 agora

Na reunião de validação de 2026-08-07, o Poeri (liderança CAMF) definiu que a primeira entrega
real do banco novo precisa ser **o banco de orçamento** — não qualquer script rodando. Isso
inverteu a prioridade que a gente supunha: as tabelas deste documento, e não as de
`atividade.md`, são o gate de verdade da Fase 1 agora.

**Diferente de `atividade.md`, nenhuma tabela deste documento foi testada com script real de
ATI ainda.** Não existe nenhum script de orçamento real neste computador — procurei em todo lugar
acessível (repositório de referência, zips recebidos das ATIs, Downloads, Desktop) e só existem
os 12 scripts do lote de execução/RH do Guaicuy (já testados, ver `atividade.md`). É isso que a
sessão prática com o Carlos (terça-feira de manhã) deve resolver — ver `perguntas.md`, pergunta
C2, e o novo `reuniao_carlos_perguntas.md`.

## Comparação com o schema de produção (2026-08-07)

Como não há script real de orçamento pra testar ainda, comparei nossas tabelas `ati_orc`
diretamente contra o dump real de produção (`Downloads\monitoramento_ati_dump.sql`, 90MB,
schema completo do banco que roda hoje). Isso mostra exatamente o que vai quebrar ou precisar de
atenção quando um script real chegar — sem precisar do script em mãos.

### ✅ Achado crítico, corrigido: catálogos pequenos tinham ID diferente de produção

**Era mais sério que a mudança semestre→mês abaixo, porque era silencioso.** Os catálogos
pequenos deste projeto (`cargo_padrao`, `cbo`, `classificacao_rh`, `categoria_atividade`,
`classificacao_atividade`, `situacao_atividade`, `atividade_padrao`, `produto_padrao`,
`indicador_padrao`, `tipo_demissao`) tinham sido semeados pelo `seed_demo` com `get_or_create`
**sem IDs explícitos** — cada um tinha ficado com uma numeração própria, sem relação com a
numeração real de produção.

Um script real de ATI referencia essas tabelas **pelo número** (`cargo_padrao_id=7`), não pelo
nome — porque quem escreve o script normalmente copia de uma consulta contra o banco de
produção. Se o número 7 significa "Chefe" em produção mas outra coisa no nosso banco, o `INSERT`
não dava erro nenhum (o ID existia) — só gravava o dado **errado, silenciosamente**.

**Prova concreta, não era hipótese**: no script real `20250930 - ati_acomp_funcionario_cargo (1).sql`
(lote real do Guaicuy), a linha do "CHEFE ADMINISTRATIVO" tinha `cargo_padrao_id=7`. Em produção,
id=7 é "Chefe" (bate). No nosso banco (antes da correção), id=7 era "Assistente administrativo"
(**não batia**). Isso pode já ter acontecido sem ninguém perceber quando validamos
`funcionario_cargo` antes — a validação só checou "rodou sem erro", nunca "os dados batem com o
que a ATI quis dizer".

**Corrigido em 2026-08-07**, com autorização do usuário: `python manage.py
import_catalogo_producao "caminho\do\dump.sql"` recarregou **11 catálogos pequenos** com os IDs
reais de produção (extraindo via staging table no próprio MySQL, não regex frágil em cima do
texto do dump) — `cargo_padrao`, `cbo` (2694 linhas), `classificacao_rh`, `categoria_atividade`,
`classificacao_atividade`, `situacao_atividade`, `atividade_padrao`, `indicador_padrao`,
`produto_padrao`, `rubrica_padrao`, `tipo_demissao`. Confirmado: `cargo_padrao_id=7` agora é
"Chefe" (era "Assistente administrativo"); `rubrica_padrao_id=7` agora é "Encargos sociais -
empregado e patronal" (era "Serviços Terceirizados" — mesmo problema, achado numa segunda
passada). As 2 rubricas novas do ciclo 2025-2027 (Serviços Terceirizados, Despesas
Intercorrentes, que não existem em produção) ficaram com ids 100/101 — continuando exatamente de
onde o contador `AUTO_INCREMENT` de produção pararia (99), zero risco de colisão futura. Dado
fictício de teste recriado depois com `seed_demo` (idempotente, usa nome pra casar com o catálogo
agora correto); o funcionário real do Guaicuy que tinha `tipo_demissao` setado teve o vínculo
preservado (valores já batiam com produção, conferido antes de restaurar). Smoke-test de 78
models sem falhas depois da correção. Ferramenta documentada em `system_design.md`, pra usar de
novo se mais catálogos precisarem do mesmo tratamento.

### Tabela por tabela — diferenças reais encontradas

| Tabela | Diferença encontrada | Impacto num script real |
|---|---|---|
| `atividade` | Removidos os 4 booleanos `indica_anexo_i1/i2/i3_i4/ii` e `indica_organizacao_social`/`indica_reconhecimento` (cruft, já documentado). **Adicionado `meta_id`, obrigatório, sem equivalente em produção.** | Script real vai ter colunas a menos (falha se INSERT citar as removidas) e precisa de uma coluna nova que não existia — **como a ATI vai saber qual meta usar?** Pergunta central de terça. |
| `orcamento_atividade` | Campo `semestre` virou `mes` (decisão consciente, orçamento mensal). | **Todo script real de orçamento por atividade vai falhar** — a coluna `semestre` não existe mais. Não tem como rodar "como está": precisa decidir como a ATI vai reportar (12 linhas por rubrica em vez de 2? conversão automática?). |
| `orcamento_rubrica` | Mesma mudança `semestre`→`mes`. | Mesmo impacto do item acima. |
| `indicador` | Campo se chama `meta_valor` aqui, mas **`meta` em produção**. Não encontrei nenhum comentário explicando o motivo do rename — parece não intencional. | Script real com `INSERT INTO ati_orc_indicador (...,meta,...)` falha (coluna não existe). Vale decidir: renomear de volta pra `meta` (compatibilidade) ou manter e documentar como decisão deliberada. |
| `detalhe_atividade` / `detalhe_atividade_rubrica` | Nenhuma — colunas idênticas às de produção. | 100% compatível. |
| `funcionario` (ati_orc) | Nenhuma — já validado com script real. | 100% compatível (confirmado). |
| `funcionario_custo` | Nenhuma — mesmas colunas de produção. | Provavelmente compatível (não testado ainda, mas mesmo formato de `funcionario_pagamento`, que já validamos). |
| `indicador_atividade` / `produto_atividade` / `produto` | Nenhuma. | 100% compatível. |
| `planejamento_atividade` | Nenhuma — produção já usava `mes`, não `semestre`, aqui. | 100% compatível. |
| `meta` / `rateio_planejado` | Não existem em produção — 100% novas. | Não há "script antigo" pra comparar — é conceito novo do ciclo 2025-2027. |
| **Catálogos pequenos** (`cargo_padrao`, `cbo`, `classificacao_rh`, `categoria_atividade`, `classificacao_atividade`, `situacao_atividade`, `atividade_padrao`, `rubrica_padrao`) | **IDs não batiam com produção** (achado crítico acima). | ✅ Corrigido — os 11 catálogos foram realinhados com os IDs reais de produção em 2026-08-07. |

**Resumo pra terça**: mesmo sem ter um script real de orçamento em mãos, já sabemos que `semestre`
→`mes` vai quebrar 100% dos scripts de `orcamento_atividade`/`orcamento_rubrica` como estão hoje,
e que `meta_id` obrigatório em `atividade` é uma pergunta em aberto sobre processo. Os catálogos
pequenos já foram realinhados com produção — não é mais bloqueio.

## App Django

`ati_orc` (tabelas de movimento) + catálogos em `ati_camf` (tabelas de apoio/lista fixa).

## Tabelas de movimento

### `atividade`
A tabela central deste domínio. Cada atividade pertence a **um único plano** e a **uma única
meta** (regra da Josi, 2026-08-06 — antes uma atividade podia estar em mais de uma meta, o que
impedia calcular custo por meta). Campos principais: `plano`, `meta`, `codigo`, `dt_inicio`,
`dt_fim`, `descricao` (única por plano), `descricao_metodologica`, `atividade_padrao` (catálogo),
`situacao_atividade`, `categoria_atividade`, `classificacao_atividade`, três flags
(`indica_ausencia_produto`, `indica_ausencia_indicador`, `indica_gestao`), `observacao`.

Nota de schema: os 4 booleanos `indica_anexo_i1/i2/i3_i4/ii` do banco antigo **foram cortados de
propósito** — João confirmou que foi erro de modelagem do Max (ver "Crítica ao schema herdado"
no `CLAUDE.md`). O tipo de plano já vem de `atividade.plano.tipo_plano`.

### `meta`
Versão mínima da Fase 1 — só `plano` + `codigo_local` (numeração conforme o próprio plano da
ATI, único por plano) + `descricao` + `observacao`. Sem comparação entre ATIs, sem peso, sem
critério de qualidade — isso tudo é `monitoramento.md` (Fase 4).

### `orcamento_atividade`
Orçamento de uma atividade específica, por rubrica, **mês a mês** (`ano` + `mes` — migrado de
ano+semestre do banco antigo, decidido no `/grill-me` já que o banco novo não carrega dado
antigo). Campos: `ano`, `mes`, `atividade`, `rubrica_padrao`, `valor`, `observacao`. Único por
`(atividade, rubrica_padrao, ano, mes)`.

### `orcamento_rubrica`
Orçamento agregado por **plano** inteiro (não por atividade), com hierarquia de rubrica em até 3
níveis (`nivel_1`, `nivel_2`, `nivel_3` — só o nível 3 é obrigatório) + `valor` +
`valor_nao_alocado_atividades` (parte do orçamento que ainda não foi distribuída em nenhuma
atividade específica). Único por `(plano, ano, mes, nivel_3)`.

### `indicador` / `indicador_atividade`
`indicador`: `nome` (único), `classificacao_indicador` (0=processo, 1=resultado), `meta_valor`,
`indicador_padrao` (catálogo). `indicador_atividade` é o vínculo M:N entre indicador e atividade
(uma atividade pode ter vários indicadores, um indicador pode servir várias atividades).

### `produto` / `produto_atividade`
Mesma lógica do indicador: `produto` (`nome` único + `produto_padrao`) e `produto_atividade`
(M:N com `valor` associado — quanto daquele produto uma atividade específica entrega).

### `detalhe_atividade` / `detalhe_atividade_rubrica`
Tecnicamente vivem no app `ati_orc` (junto com todo o resto deste documento), por isso completam
a explicação aqui — mesmo sendo mais sobre execução do que planejamento em espírito. Detalhamento
por período de uma atividade: `nome`, `dt_inicio`/`dt_fim`, `publico_alvo`,
`instrumentos_metodologicos`, número de reuniões (virtual/presencial/híbrida) e número de pessoas
(presencial/virtual/atingidas). `detalhe_atividade_rubrica` distribui o orçamento desse
detalhamento por rubrica (`valor` por `rubrica_padrao`). Único por `(atividade, nome)`.
Granularidade **mais agregada** que `espaco_participativo` (que é uma linha por reunião
individual, não um rollup de período — ver `espacoparticipativo.md`). Os satélites
`detalhe_atividade_comunidade`/`detalhe_atividade_grupo_social` (vínculo M:N com comunidades e
grupos sociais abrangidos) ficam documentados em `atividade.md`, junto com o resto da execução.

### `rateio_planejado`
Percentual de rateio de RH de um **funcionário** entre os planos que ele atende — fixo pra todo
o plano (não varia mês a mês), editável direto se mudar. Campos: `funcionario`, `plano`,
`percentual`, `observacao`. Único por `(funcionario, plano)`. **Os percentuais de um funcionário
entre os planos rastreados podem não somar 100%** — ele pode ter uma fatia no plano "Processo",
que este projeto não detalha (só existe pra rateio poder referenciar). Um ofício da Guaicuy já
mostrou esse percentual mudando entre revisões do plano (51/6/45 → outros valores) — existe uma
disputa formal em andamento entre NACAB e CAMF sobre isso; `dt_atualizacao` dá algum rastro de
auditoria, histórico completo fica pra melhoria futura se a disputa exigir.

### `planejamento_atividade`
Quantas horas (`carga_horaria`) um funcionário está planejado pra dedicar a uma atividade, em um
mês/ano específico. Único por `(atividade, funcionario, ano, mes)`.

### `funcionario` / `funcionario_custo`
`funcionario`: `instituicao` + `identificador` (único por instituição — é o ID que a própria ATI
usa, dentro da faixa de milhão reservada dela, ver `CLAUDE.md`), datas de contratação/demissão,
saldos anteriores (13º, férias, rescisão). `funcionario_custo`: o **custo mensal planejado** de
cada funcionário — cargo, CBO, classificação de RH, carga horária, e uma lista longa de
componentes de folha (salário base, gratificações, INSS, FGTS, benefícios, etc.) — é o
"orçamento de RH" mês a mês, análogo ao `orcamento_atividade` mas pro lado de pessoal.

## Catálogos de apoio (`ati_camf`)

| Tabela | Pra que serve |
|---|---|
| `atividade_padrao` | Lista fixa de nomes de atividade "padrão" que a CAMF reconhece |
| `categoria_atividade` | Classificação macro da atividade orçamentária (ex.: Planejamento e coordenação estratégica, Prestação de contas) — **não confundir** com `categoria_espaco_participativo` (`espacocolaborativo.md`), que é outro conceito |
| `classificacao_atividade` | Fim / Apoio / Gestão |
| `situacao_atividade` | Situação corrente da atividade (catálogo aberto) |
| `rubrica_padrao` | Catálogo oficial de rubricas orçamentárias — inclui 2 rubricas novas do ciclo 2025-2027 que precisam ser cadastradas manualmente ("Serviços Terceirizados", "Despesas Intercorrentes") |
| `indicador_padrao` / `produto_padrao` | Catálogos padrão — `produto_padrao` **sem** os 4 booleanos de anexo do schema herdado (cortados de propósito) |
| `cargo_padrao` / `cbo` / `classificacao_rh` | Catálogos de RH usados em `funcionario_custo` |
| `plano_parcela` | Cronograma de repasse (6 parcelas trimestrais: 30/15/15/15/15/10%) — portado sem mudança do schema herdado, parece flexível o bastante |

## Avaliação ligada ao repasse

### `avaliacao_desempenho_ati` (app `camf`)
Novo na Fase 1. Nota trimestral (0-10) atribuída pela CAMF a um plano, que gera **desconto
automático no repasse seguinte** (até 20% se nota <6, 0% se 9-10; duas notas <6 seguidas geram
troca da ATI — achado nos Termos Aditivos). Campos: `plano`, `dt_fim_trimestre`, `nota`,
`perc_desconto_repasse`, `observacao`. Trimestre alinhado aos cortes do período avaliatório
(31/7, 31/10, 31/1, 30/4).

## Status atual

- ✅ Schema implementado (2026-08-06), migrations rodadas sem erro.
- ✅ Cadastro manual testado pelo admin em `meta`, `rateio_planejado`, `avaliacao_desempenho_ati`
  (2026-08-07) — formulários funcionam ponta a ponta, sem bugs.
- 🔜 **Script SQL real de ATI: nunca testado.** Candidatas confirmadas por Carlos (não 100%
  certas ainda): `atividade`, `meta`, `orcamento_atividade`, `orcamento_rubrica`. Prováveis "não"
  (Carlos deu sinal): `produto`, `produto_atividade`, `indicador`, `indicador_atividade`.
- 🎯 **Próximo passo real**: sessão prática com o Carlos, terça-feira de manhã, rodando os
  scripts de orçamento de exemplo ao vivo e confirmando a lista exata de tabelas.
