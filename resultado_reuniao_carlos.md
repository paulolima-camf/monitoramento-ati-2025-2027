# Resultado da sessão prática com o Carlos — 2026-08-08

> Transcrição completa: [`reuniao_carlos_paulo.md`](reuniao_carlos_paulo.md). Roteiro de
> perguntas original (com as respostas incorporadas): [`reuniao_carlos_perguntas.md`](reuniao_carlos_perguntas.md).
> Este documento é a síntese — o que mudou de verdade e o que ficou entendido, sem o histórico de
> pergunta-por-pergunta.

## Resumo em uma frase

A reunião confirmou a lista de tabelas de orçamento, resolveu praticamente todas as dúvidas
técnicas em aberto, e revelou um problema real de schema (anexo dentro de Participação Informada)
que já foi corrigido — mas o resultado mais importante é que **nenhuma ATI ainda mandou um script
de orçamento real**, então tudo isso continua não testado na prática até a reunião de amanhã.

## O que mudou no schema

### `atividade.eixo` — campo novo

`plano.tipo_plano` (Anexo I.1 / Participação Informada / Processo) não é granular o suficiente.
O Carlos explicou que atividades de Participação Informada frequentemente se referem a um anexo
específico (1.2, 1.3, 1.3+1.4), e a CAMF faz **análise trimestral de orçamento por anexo**,
inclusive dentro de Participação Informada. Sem esse campo, essa pergunta não tinha como ser
respondida pelo banco.

Implementado como campo único (não voltamos aos 4 booleanos que já tinham sido cortados — essa
parte da correção original continua certa), opcional, com os 7 valores da Nota Técnica 001/2024
(Anexo I.1, I.2, I.3, I.3 e I.4, Gestão, Participação Informada, PCT). Detalhe completo e as
citações da conversa: `demandas.md`, Decisão 5.

### Blocos de ID pra IBGP e ADAI

Decidido ao vivo, na reunião — **IBGP = bloco 6, ADAI = bloco 8**. Isso substitui a sugestão que
tínhamos preparado antes (bloco 1/3) — o Carlos não usou nossa sugestão, escolheu outros números
na hora ("é arbitrário, a pessoa que cria ali na hora"). Atualizado em `perguntas.md`.

## O que entendi sobre como o processo funciona de verdade

### As ATIs têm um espelho do nosso banco

Achado que eu não sabia antes: cada ATI mantém uma cópia (espelho) do banco de dados da CAMF, só
com os dados da própria instituição, e é nesse espelho que eles consultam os IDs antes de montar
um script (`INSERT INTO ... rubrica_padrao_id=7 ...` — o "7" vem de uma consulta nesse espelho,
não de memória). Isso confirma que a correção dos catálogos pequenos (realinhar nossos IDs com
os de produção) era necessária de verdade, não só teoricamente. **Não sabemos ainda** o que
exatamente esse espelho contém nem com que frequência sincroniza — pergunta pro Rodrigo amanhã.

### As metas não são criadas pela ATI

Já suspeitava disso, mas ficou confirmado: as metas vêm prontas do plano de trabalho oficial —
a ATI só aloca atividades a metas que já existem, nunca cria uma meta nova. Isso valida o desenho
de `ati_orc.meta` (chave única por plano, não global) — o próprio Carlos levantou a dúvida se a
"meta 7" de uma ATI é a mesma "meta 7" de outra, e a resposta é não necessariamente.

### O orçamento das ATIs já é mensal

A mudança de `semestre` pra `mes` (que eu esperava que fosse gerar resistência) não é problema —
o Carlos confirmou que o orçamento que as ATIs montam internamente já é mensal. A mudança é só de
formato do script (12 linhas por rubrica em vez de 2), não de processo.

### `indicador.meta_valor` foi renomeado de propósito

Não é bug — expliquei ao vivo por que precisei de um nome diferente do `meta` original (pra não
colidir com a nova tabela `ati_orc.meta`), e o Carlos confirmou que não vê problema. Fica assim.

## Lista final de tabelas ORC

Confirmada indo tabela por tabela no admin com o Carlos:

**Usadas de verdade**: `atividade`, `meta`, `orcamento_atividade`, `orcamento_rubrica`,
`rateio_planejado`, `funcionario`, `funcionario_custo`, `planejamento_atividade` (esse último foi
achado durante a reunião — não estava na nossa lista de candidatas antes).

**Confirmado não usadas**: `indicador`, `indicador_atividade` — só a NACAB preencheu uma vez, em
2023, não é obrigatório.

**Uso incerto**: `produto`, `produto_atividade` — mantidas no schema por segurança.

## O que aprendi sobre o financeiro (Fase 2, não implementar ainda)

Mostrei o protótipo do portal de upload (`portal_ati_prototipo`) e o Carlos deu um feedback que
muda o desenho da Fase 2:

- **ATIs antigas (Guaicuy, NACAB) devem continuar mandando script** — não faz sentido forçar
  migração pra quem já tem processo rodando.
- **ATIs novas (IBGP principalmente, tem menos estrutura de TI que a ADAI)** são o público real
  do portal self-service.
- **Validação em tempo real é obrigatória** — erro tem que aparecer na hora, não falhar
  silenciosamente.
- **Precisa de um fluxo de correção, mas restrito**: o Carlos descreveu um cenário real — a CAMF
  cruza os lançamentos com o relatório mensal da Ernst & Young (auditoria) e às vezes acha
  divergência (erro material, tipo R$800 lançado como R$8.000). Hoje isso vira um novo script de
  correção. No portal, a ideia seria permitir editar só alguns campos (descrição, fornecedor,
  valor, rubrica) — **nunca a data de pagamento**, que fica travada pelo prazo de envio (dia 25
  do mês seguinte).

## O que ainda não sabemos

- **Nenhuma ATI mandou script de orçamento do ciclo novo ainda** — tudo que fizemos até aqui
  (schema, catálogos, campo eixo) continua sem teste real. É o gate de verdade.
- O que exatamente o espelho de banco de cada ATI contém, e como sincroniza.
- Se o catálogo de 7 valores de `eixo` está completo/correto — não validado com a Josi ainda.
- Quem popula `ati_orc.meta` e quando, antes da ATI escrever o primeiro script de `atividade`.
- Se `eixo` vai precisar se propagar pra `orcamento_atividade`/`orcamento_rubrica` também, ou se
  filtrar por `atividade.eixo` já resolve a consulta trimestral da CAMF.

## Próximo passo

Reunião amanhã, **2026-08-09 às 9h, com o Rodrigo (equipe da NACAB)** — primeira validação com
quem de fato escreve o script numa ATI, não só com quem roda pra CAMF. Perguntas específicas em
`perguntas.md`, seção "Pro Rodrigo".
