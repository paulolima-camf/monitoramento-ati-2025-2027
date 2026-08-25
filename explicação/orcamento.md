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
| `atividade` | Removidos os 4 booleanos `indica_anexo_i1/i2/i3_i4/ii` e `indica_organizacao_social`/`indica_reconhecimento` (cruft, já documentado). **Adicionado `meta_id`** (obrigatório), **`anexo`** (opcional, novo em 2026-08-08, renomeado de `eixo` em 2026-08-09) **e `regiao`** (opcional, novo em 2026-08-09). | ✅ Resolvido — meta vem do plano de trabalho, é a CAMF quem popula (não é a ATI quem cria, ver reunião com Carlos). `anexo` cobre o caso de Participação Informada referenciar anexo específico (1.2/1.3/1.3+1.4), catálogo confirmado correto. `regiao` é campo separado de `plano` (usuário rejeitou a sugestão do Carlos de usar `plano` pra região). |
| `orcamento_atividade` | Campo `semestre` virou `mes` (decisão consciente, orçamento mensal). | ✅ Resolvido — Carlos confirmou que o orçamento das ATIs já é mensal internamente, não é mudança de processo, só de formato do script. |
| `orcamento_rubrica` | Mesma mudança `semestre`→`mes`. | Mesmo — resolvido. |
| `indicador` | Campo se chama `meta_valor` aqui, `meta` em produção. | ✅ **Confirmado proposital** (reunião de 2026-08-08) — nome escolhido pra não colidir conceitualmente com a nova tabela `meta`. Não é bug, não será revertido. |
| `detalhe_atividade` / `detalhe_atividade_rubrica` | Nenhuma — colunas idênticas às de produção. | 100% compatível. |
| `funcionario` (ati_orc) | Nenhuma — já validado com script real. | 100% compatível (confirmado), e confirmado usado pelas ATIs. |
| `funcionario_custo` | Nenhuma — mesmas colunas de produção. | Confirmado usado (reunião 2026-08-08), mesmo formato de `funcionario_pagamento`, que já validamos. |
| `indicador_atividade` / `produto_atividade` / `produto` | Nenhuma. | **`indicador`/`indicador_atividade` confirmados NÃO usados** pelas ATIs hoje (reunião 2026-08-08) — só a NACAB preencheu uma vez, em 2023, não é obrigatório. `produto`/`produto_atividade`: uso incerto, mantidas por segurança. |
| `planejamento_atividade` | Nenhuma — produção já usava `mes`, não `semestre`, aqui. | **Confirmado usado** pelas ATIs pra popular o banco (achado na reunião — não estava na nossa lista de candidatas antes). |
| `meta` / `rateio_planejado` | Não existem em produção — 100% novas. | Confirmado: metas vêm prontas do plano de trabalho, ATI só aloca atividade à meta — não cria meta nova. `rateio_planejado` confirmado como só controle (não influencia cálculo automático ainda). |
| **Catálogos pequenos** (`cargo_padrao`, `cbo`, `classificacao_rh`, `categoria_atividade`, `classificacao_atividade`, `situacao_atividade`, `atividade_padrao`, `rubrica_padrao`) | **IDs não batiam com produção** (achado crítico acima). | ✅ Corrigido — os 11 catálogos foram realinhados com os IDs reais de produção em 2026-08-07. **Confirmado necessário** (reunião 2026-08-08): as ATIs têm um espelho do nosso banco, só com dado da própria instituição, e consultam esse espelho pra saber que ID usar. |

**Lista final de tabelas ORC usadas de verdade** (confirmada por Carlos em 2026-08-08, ver
`reuniao_carlos_perguntas.md`): `atividade`, `meta`, `orcamento_atividade`, `orcamento_rubrica`,
`rateio_planejado`, `funcionario`, `funcionario_custo`, `planejamento_atividade`. Não usadas:
`indicador`, `indicador_atividade`. Incerto: `produto`, `produto_atividade`.

## App Django

`ati_orc` (tabelas de movimento) + catálogos em `ati_camf` (tabelas de apoio/lista fixa).

## Tabelas de movimento

### `atividade`
A tabela central deste domínio. Cada atividade pertence a **um único plano** e a **uma única
meta** (regra da Josi, 2026-08-06 — antes uma atividade podia estar em mais de uma meta, o que
impedia calcular custo por meta). Campos principais: `plano`, `meta`, `regiao` (opcional, ver
abaixo), `codigo`, `dt_inicio`, `dt_fim`, `descricao` (única por plano),
`descricao_metodologica`, `situacao_atividade`, `classificacao_atividade`, três flags
(`indica_ausencia_produto`, `indica_ausencia_indicador`), `observacao`. Gestão/apoio/fim vive em `classificacao_atividade` — o booleano `indica_gestao`, que duplicava isso, foi removido em 25/08/2026.

Nota de schema: os 4 booleanos `indica_anexo_i1/i2/i3_i4/ii` do banco antigo **foram cortados de
propósito** — João confirmou que foi erro de modelagem do Max (ver "Crítica ao schema herdado"
no `CLAUDE.md`). O tipo de plano já vem de `atividade.plano.tipo_plano`.

> ⚠️ **Três campos saíram em 2026-08-14** (decisões P1/P2/P3 da reunião de 13/08):
> `atividade_padrao`, `categoria_atividade` e `anexo`. **A `meta` passa a ser a única
> classificação da atividade** — cada atividade pertence a uma meta só, e a meta já é numerada
> dentro do plano da ATI. Ver `demandas.md`, Decisão 7a.

<details><summary><b><code>anexo</code></b> — existiu entre 08/08 e 14/08/2026 (histórico)</summary>

Adicionado em 2026-08-08 (renomeado de `eixo` em 09/08) porque `plano.tipo_plano` (3 valores) não
parecia granular o suficiente: o Carlos explicou, numa sessão prática, que atividades de
**Participação Informada** frequentemente referenciam um **anexo específico** (1.2, 1.3, 1.3+1.4),
e que a CAMF faz análise trimestral de orçamento por anexo. Eram os 7 valores da Nota Técnica
001/2024.

**Removido em 14/08** por decisão da reunião de 13/08 — o Carlos estava presente e não objetou à
saída do campo que ele mesmo pediu. A análise por anexo passa a sair de plano + meta. **Se essa
análise voltar a ser necessária dentro de Participação Informada, reabrir com ele antes de
recriar a coluna.**

</details>

**`regiao` — campo novo, adicionado em 2026-08-09.** Na mesma reunião o Carlos sugeriu que `plano`
deveria representar a região da atividade. O usuário **rejeitou** essa sugestão — `plano` continua
representando só `tipo_plano`, sem mudar de significado. Em vez disso, criamos um campo **separado**
`regiao` (FK pra `ati_camf.regiao`, já existente), opcional, direto em `atividade` — dá acesso à
região (R1-R5) sem depender da cadeia indireta `atividade → plano → instituição →
instituicao_regiao` (que tem vigência por data). **`regiao` continua existindo** (só o `anexo` saiu
em 14/08): é um eixo de classificação independente do plano e da meta.

### `meta`
Versão mínima da Fase 1 — só `plano` + `codigo_local` (numeração conforme o próprio plano da
ATI, único por plano) + `descricao` + `observacao`. Sem comparação entre ATIs, sem peso, sem
critério de qualidade — isso tudo é `monitoramento.md` (Fase 4). **Confirmado (reunião
2026-08-08)**: as metas não são criadas pela ATI — vêm prontas do plano de trabalho oficial, a ATI
só aloca atividades a metas já existentes. `codigo_local` único **por plano** (não global) está
certo: o próprio Carlos confirmou que a "meta 7" de uma ATI não é necessariamente a mesma "meta 7"
de outra. **Confirmado quem popula (usuário, 2026-08-09)**: é a própria CAMF quem cadastra `meta`
diretamente a partir dos planos de trabalho oficiais — não é algo que se espera receber por script
de ATI. Documentos das 4 ATIs já localizados (ver `resultado_reuniao_carlos.md`), população real
ainda não iniciada.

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

> ⚠️ **As duas tabelas acima descrevem o MESMO dinheiro** (confirmado com dado real da NACAB em
> 2026-08-12: cada uma soma os mesmos R$ 13,9 mi do Anexo I.1). São eixos diferentes do mesmo
> orçamento — `orcamento_rubrica` por tipo de despesa, `orcamento_atividade` por atividade.
> **Qualquer relatório que agregue as duas conta o orçamento em dobro.**

#### Onde vive a rubrica real da ATI — e por que "Outros" concentra tanto

Ponto que gera dúvida ao olhar o banco pela primeira vez. Cada ATI usa **sua própria taxonomia**
de rubricas — a NACAB tem ~53 sub-rubricas ("2.10 Locação e condomínio dos escritórios",
"6.1 Combustível") — enquanto `rubrica_padrao` (catálogo da CAMF) tem 23 entradas mais grossas.
Os três níveis existem exatamente para acomodar isso:

| Campo | Papel |
|---|---|
| `nivel_1`/`nivel_2`/`nivel_3` | A taxonomia **da ATI**, fiel ao que ela mandou — é onde a prestação de contas dela acontece |
| `rubrica_padrao` | Classificação grossa **da CAMF**, só para o rollup |

Consequência esperada, **não é defeito**: a distribuição por `rubrica_padrao` fica concentrada
(na NACAB, 465 das 1.090 linhas caem em "Serviços Terceirizados"). Confirmado com o usuário em
2026-08-12: **a comparação entre ATIs é no total do plano, não por rubrica fina**. Se um dia a
CAMF quiser comparar rubrica entre ATIs, aí sim vira mudança estrutural (tabela de sub-rubrica
com de-para) — hoje não é o caso.

### `indicador` / `indicador_atividade`
`indicador`: `nome` (único), `classificacao_indicador` (0=processo, 1=resultado), `meta_valor`
(campo se chamava `meta` em produção — **renomeado de propósito**, confirmado com o Carlos em
2026-08-08, pra não colidir conceitualmente com a nova tabela `ati_orc.meta`; não é bug, não vai
ser revertido), `indicador_padrao` (catálogo). `indicador_atividade` é o vínculo M:N entre
indicador e atividade. **Confirmado (2026-08-08): nenhuma das duas é usada pelas ATIs hoje** — só
a NACAB preencheu `indicador_atividade` uma vez, em 2023, e não é obrigatório. Baixa prioridade
de teste/refinamento.

### `produto` / `produto_atividade`
Mesma lógica do indicador: `produto` (`nome` único + `produto_padrao`) e `produto_atividade`
(M:N com `valor` associado — quanto daquele produto uma atividade específica entrega). Uso pelas
ATIs incerto (não confirmado nem negado na reunião de 2026-08-08) — mantidas no schema por
segurança, sem prioridade.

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
| ~~`atividade_padrao`~~ | **Removido em 2026-08-14** (P1) — catálogo de "atividade tipo" que nunca se firmou; as ATIs sempre descreveram a atividade com o texto delas. A `meta` é o novo padrão |
| ~~`categoria_atividade`~~ | **Removido em 2026-08-14** (P2) — a `meta` passa a dar essa granularidade. Não confundir com `categoria_espaco_participativo` (`espacoparticipativo.md`), que **continua existindo** e é de outro domínio |
| `classificacao_atividade` | Fim / Apoio / Gestão |
| `situacao_atividade` | Situação corrente da atividade (catálogo aberto) |
| `rubrica_padrao` | Catálogo oficial de rubricas orçamentárias — inclui 2 rubricas novas do ciclo 2025-2027 que precisam ser cadastradas manualmente ("Serviços Terceirizados", "Despesas Intercorrentes") |
| `indicador_padrao` / `produto_padrao` | Catálogos padrão — `produto_padrao` **sem** os 4 booleanos de anexo do schema herdado (cortados de propósito). **Mantidos em 14/08** (P5): o usuário vai popular `produto_padrao` à mão. **"Produto" = entrega de relatório ou compromisso firmado, não objeto físico** |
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
