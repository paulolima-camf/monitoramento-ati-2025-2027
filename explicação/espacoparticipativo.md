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

> ⚠️ **Reestruturado em 2026-08-14** (decisões P7-P14 da reunião de 13/08), depois de analisar a
> planilha real do João com 390 espaços da NACAB. O desenho original de 07/08 vinha do modelo
> oficial em papel; este vem do dado como ele de fato existe. Ver `demandas.md`, Decisão 7b.

### `categoria_espaco_participativo` (`ati_camf`)
Catálogo simples (`nome` único) — categoria de reunião/encontro: Conselho, Comissão, Instância
Local, Visita Técnica, etc. Catálogo próprio, propositalmente separado do resto.

**Populado com 13 valores** (`manage.py seed_espaco_participativo_catalogo`), padronizados a partir
dos 18 valores brutos da planilha da NACAB: sufixos de ATI ("(Equipe Nacab)") caíram e variações de
encontro regional foram agrupadas. A lista deve crescer quando as outras ATIs entrarem.

### `espaco_participativo`
Uma linha por espaço participativo realizado. Campos:
- `atividade` (FK, **obrigatória**) — é a **atividade principal** do encontro. Liga o espaço à
  estrutura plano/meta já existente. A meta sai daqui por `atividade → meta`; **não existe FK
  direta pra meta**, de propósito (duplicaria e poderia divergir).
- `categoria_espaco_participativo` (FK, obrigatória).
- `modalidade` (choices: Presencial / Virtual / Híbrida).
- `regiao` (FK, obrigatória).
- `dt_inicio` + `dt_fim` (**ambos com data e hora**). Substituíram o `dt_hora` único: 43 dos 390
  espaços da planilha atravessam mais de um dia. O caso extremo — "Atendimento no Escritório",
  01/10 08:00 → 31/10 17:48, que é o agregado do mês inteiro — **foi aceito de propósito**;
  exigir 22 registros/mês seria criar atrito por pouco ganho.
- `municipio` (texto, opcional) — texto livre porque a planilha traz múltiplos na mesma célula
  ("Paraopeba, Caetanópolis"). 73% preenchido.
- `num_participantes`, `num_profissionais_ati` (inteiros).
- `pauta` (texto).
- `encaminhamentos` (texto, 89% preenchido) — **o que ficou decidido**. A Bárbara distinguiu
  explicitamente de "pauta" na reunião de 13/08.
- `demandas` (texto, 91%) — demanda específica levantada.
- `origem_demanda` (texto, 100%) — ex.: "Demanda de Atingidos". Vira catálogo depois, se os
  valores se mostrarem estáveis.
- `observacao`.

### `espaco_participativo_comunidade`
**Quantas pessoas de cada comunidade** vieram ao espaço: FK pro espaço, FK pra `camf.comunidade`,
e `num_pessoas`. Único por `(espaço, comunidade)`.

Substituiu a FK única `comunidade` do desenho anterior, que perdia o dado inteiro: o real chega
como `"Shopping da Minhoca: 19;Lagoinha e Adjacências: 4;Quilombo da Pontinha: 2"` e é normalizado
na importação. A FK aponta pro catálogo (e não pra texto livre) pra que *"quantas pessoas de
Quilombo da Pontinha no trimestre?"* seja uma consulta, não um `LIKE`.

> `camf.comunidade` virou **catálogo único e reutilizável** para isso funcionar: `plano` passou a
> opcional e a chave única foi de `(plano, nome)` para `(nome, municipio)`. 78 linhas populadas da
> planilha. ⚠️ O **município é aproximação** — ver `demandas.md`, Decisão 7c.

### `espaco_participativo_atividade`
As atividades **secundárias** do encontro (M:N). O João foi explícito: *"às vezes um espaço
participativo vai estar vinculado a mais de uma atividade"* — uma reunião de 3h cobre mais de uma
pauta. A principal continua na FK direta.

> ⚠️ Isso **não** reabre a ambiguidade de custo por meta que a Josi quis eliminar: o custo continua
> saindo de `lancamento → atividade → meta`, nunca daqui. Este vínculo é finalístico (o que foi
> tratado), não financeiro.

### `espaco_participativo_profissional`
Composição da equipe executora por **função + quantidade** — a planilha traz
`"Facilitador: 2;Relatoria: 1;Acompanhamento técnico: 1"`. `funcao` é texto livre por ora (não há
catálogo fechado, e cada ATI usa a sua nomenclatura).

A Bárbara avisou que o **Guaicuy hoje só manda o total**, não a composição — então a tabela fica
vazia pra ele por enquanto, e `num_profissionais_ati` continua sendo o número agregado (que deve
bater com a soma de `quantidade` quando o detalhe existir).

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

## Status atual (2026-08-14)

- ✅ **Schema reestruturado** a partir do dado real — migrations `ati_acomp/0007` e `camf/0006`,
  admin com as 3 tabelas novas como inline.
- ✅ **Catálogos populados**: `categoria_espaco_participativo` (13) e `camf.comunidade` (78).
- ✅ **Importador escrito e validado na normalização**
  (`manage.py importar_espaco_participativo --dry-run`): comunidade, equipe executora e os
  **1.263 participantes distintos** saem corretos da planilha do João.
- ✅ Smoke test: 155 de 156 telas do admin em 200.
- 🔴 **As 390 linhas NÃO foram importadas** — e é o único bloqueio real desta parte do sistema.

### O bloqueio: o vínculo com atividade

`atividade` é obrigatória (P12), mas a planilha traz `atividade_plano` em **71 de 390 linhas
(18%)**, como **texto livre**. Pior: os 9 valores distintos são do plano do ciclo **anterior**
(PT07/2025 — "Formação sobre o Anexo 1.1", "Organização das comissões"), e nenhum casa com as 21
atividades reais da NACAB no ciclo 2025-2027 (`MA04`..`MG00`, `MR01`..`MF00`).

Vincular seria inventar exatamente o dado que a Bárbara pediu pra parar de inventar
(*"acrescenta a coluna de ID da atividade e da meta vinculada"*). O importador **recusa** a
importação sem `codigo_atividade` preenchido.

**O que destrava**: a ATI passar a mandar a coluna `codigo_atividade` com o código real da
atividade. O PDF enviado à NACAB (bloco 4) faz esse pedido formalmente. Quando o arquivo novo
chegar, o comando roda e importa tudo — normalização já provada.

### Ainda útil receber

- O **arquivo consolidado** com as outras ATIs (o que temos só tem NACAB, 390 linhas), pra saber
  se as categorias e os campos batem fora da NACAB.
- O **`.docx` do guia de leitura** do João em formato legível (PDF ou `.md`).
