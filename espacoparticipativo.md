# Espaço Participativo (Fase 3)

> Ver [`demandas.md`](demandas.md), seção "Fase 3", pro histórico completo de decisões.

## O que é esta parte do sistema

"Espaço participativo" é a granularidade **abaixo de atividade**: uma reunião de conselho, uma
comissão, uma visita técnica — um encontro específico, numa data e hora específicas, com um
número de participantes específico. Não existia implementação real em lugar nenhum antes desta
sessão (2026-08-07) — nem no Apps Script do João, nem em nenhum sistema da CAMF. Existia só um
**modelo oficial de planilha**: Apêndice B do "Modelo de Avaliação e Orientações — CAMF", nunca
implementado.

Colunas do modelo oficial: `ID, Nome da atividade, Categoria da atividade, Modalidade
(Presencial/Virtual/Híbrida), Região, Data/Hora, Número de Participantes, Número de profissionais
da ATI, Pauta, ID Participantes` (lista de IDs únicos separados por vírgula).

## Relação com `evento` (app `camf`) — não são a mesma coisa

Ponto esclarecido por João (WhatsApp, 2026-08-06 — ele ainda vai confirmar com a Bárbara se o
entendimento se mantém): `evento` e "espaço participativo" **não são sinônimos**, mas boa parte
dos eventos que a CAMF já acompanha hoje **são** espaços participativos. A correlação existe, mas
não dá pra cruzar automaticamente pelo "ID único do espaço" no momento do preenchimento — as ATIs
só sistematizam/atribuem esse ID depois, na sistematização posterior. No "Modelo de Avaliação e
Orientações — CAMF", o acompanhamento de eventos funciona como uma **qualificação por
amostragem** dentro do espaço participativo: a ATI realiza "X" espaços participativos num mês,
dos quais a CAMF acompanha "Y" (uma amostra) — isso está entre os tópicos que a CAMF tecnicamente
deveria observar ao acompanhar os espaços.

Ou seja: `evento` não é a fonte de "quantos espaços participativos aconteceram" (isso só
`espaco_participativo` captura por completo) — é o subconjunto que a CAMF efetivamente
presenciou/qualificou. Dado complementar, não substituto.

**Decisão de schema tomada**: tabela nova dedicada, não extensão de `evento` — a diferença de
propósito (fonte completa vs. amostra qualificada) não se resolve bem numa tabela só.

## App Django

`ati_acomp` (dado reportado pela ATI, mesmo domínio de `detalhe_atividade_comunidade`/
`detalhe_atividade_grupo_social`) + catálogo `categoria_espaco_participativo` em `ati_camf`.

## Tabelas

### `categoria_espaco_participativo` (`ati_camf`)
Catálogo simples (`nome` único) — categoria de reunião/encontro: Conselho, Comissão, Instância
Local, Visita Técnica, etc. **Não é o mesmo conceito de `categoria_atividade`** (que classifica a
atividade orçamentária macro, ver `orcamento.md`) — catálogo próprio, propositalmente separado.

### `espaco_participativo`
Uma linha por espaço participativo realizado. Campos:
- `atividade` (FK, obrigatória) — a "atividade macro" do modelo oficial, liga o espaço à
  estrutura de plano/meta já existente.
- `categoria_espaco_participativo` (FK, obrigatória).
- `modalidade` (choices: Presencial / Virtual / Híbrida — campo do modelo oficial).
- `regiao` (FK, obrigatória).
- `comunidade` (FK, **opcional**) — nem todo espaço é territorializado numa comunidade
  específica (ex.: reunião de instância regional). Quando preenchido, dispensa campo próprio de
  município: `comunidade.municipio` já existe, não duplicamos.
- `dt_hora` (data/hora única do encontro).
- `num_participantes`, `num_profissionais_ati` (inteiros).
- `pauta` (texto livre).
- `observacao`.

### `participante`
ID único de participante/pessoa atingida/beneficiária — implementa a Decisão 2, item 2, do
`demandas.md`. As ATIs já mantêm esse identificador internamente. Campos: `instituicao` +
`id_externo` (definido pela própria ATI, único por instituição). **Deliberadamente sem nome** —
não há necessidade de dado pessoal identificável só pra cruzar presença em espaços
participativos, e evita o tipo de risco de privacidade que a Josi já levantou sobre outras
tabelas (cruzar cargo+salário dentro da mesma instituição pra inferir identidade).

### `espaco_participativo_participante`
Tabela de vínculo M:N, só como inline no admin (sem tela própria — mesmo padrão de
`indicador_atividade`/`produto_atividade` em `orcamento.md`). Implementa a coluna "ID
Participantes" do Apêndice B (lista separada por vírgula no modelo oficial) de forma
normalizada: uma linha por pessoa/espaço.

## Status atual

- ✅ **Implementado em 2026-08-07** — schema, admin e migrations completos nos 2 apps
  (`ati_camf`, `ati_acomp`).
- ✅ Testado ponta a ponta pelo admin (`Client` de teste do Django, autenticado como `Camf`):
  criar categoria → criar participante → criar espaço participativo com participante vinculado
  via inline → editar. Sem bugs encontrados.
- ✅ Smoke-test amplo depois (74 models do admin inteiro, changelist + tela de adicionar)
  confirmou que nada mais quebrou com as migrations novas.
- 🔜 **Nunca testado com script real** — diferente de `atividade.md`/`orcamento.md`, aqui não
  existe nem conceito de "script real" ainda: é ideia nova, nunca sistematizada por nenhuma ATI
  até hoje. Não há lote de dado real pra testar contra.
- ⏸️ Prioridade #2 conforme combinado com o João — depois do banco pronto pra receber os scripts
  das ATIs (ver `orcamento.md`/`atividade.md`).
