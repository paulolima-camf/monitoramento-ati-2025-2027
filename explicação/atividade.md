# Atividade — Execução Financeira e de RH

> Ver [`demandas.md`](demandas.md) pro histórico completo de decisões e [`CLAUDE.md`](CLAUDE.md)
> pro contexto institucional. Este documento é sobre o que **de fato aconteceu** — pagamentos
> reais, horas reais trabalhadas, extrato real da conta. O que foi **planejado** é
> [`orcamento.md`](orcamento.md).

> 🗺️ **Mapa visual das 14 tabelas de `ati_acomp`** (o que cada uma representa, como se
> relacionam, e exatamente o que é novo/removido/alterado frente à produção): publicado como
> página à parte — https://claude.ai/code/artifact/2bf2e49c-90df-4672-b365-24d436f90857. Inclui
> um achado novo (ver abaixo, seção "Timesheet"): o *default* de `indica_rateio_padrao` está
> invertido em relação a produção.

## O que é esta parte do sistema

Registra a execução financeira e de RH da ATI mês a mês: quanto cada funcionário efetivamente
custou e recebeu, quanto foi pago a cada fornecedor, quantas horas cada funcionário trabalhou em
cada atividade (timesheet), e o extrato real de cada conta bancária do plano. É o "realizado",
em contraste com o "planejado" de `orcamento.md`.

## Por que já está mais avançado que o orçamento

Estas foram justamente as tabelas testadas com um lote real de scripts que o Instituto Guaicuy
mandou em duas remessas (02/09 e 30/09/2025) — 12 arquivos, 6 tabelas. Ver Decisão 4 no
`demandas.md` pro detalhe completo. Na reunião de validação (2026-08-07), o Carlos confirmou que
essas tabelas **"vêm tranquilo depois"** — não são a prioridade imediata dele agora (isso mudou
pro banco de orçamento, ver `orcamento.md`), mas já estão provadas funcionando.

**[`exemplo_envio/`](exemplo_envio/)** tem um arquivo real por tabela (dado real de produção —
gitignored, nunca sobe pro GitHub) — é a referência oficial de "isso é o que a ATI manda de
verdade", usada como base pro protótipo de tela de upload (`portal_ati_prototipo`, publicado à
parte) e pra qualquer trabalho futuro de importação.

## App Django

`ati_acomp` (+ `detalhe_atividade`/`detalhe_atividade_rubrica`, que tecnicamente vivem em
`ati_orc` mas documentamos aqui por serem sobre execução, não planejamento).

## Tabelas

### `conta_bancaria` / `conta_bancaria_documento` / `conta_bancaria_extrato`
`conta_bancaria`: uma por plano (ou mais — tem campo `finalidade`: Operacional / Fundo de
Reserva / Reserva Trabalhista, novo neste ciclo), com `saldo_inicial_extrato`, datas de
abertura/encerramento. `conta_bancaria_documento` guarda os anexos (XLS/PDF/CSV) por competência.
`conta_bancaria_extrato` é o lançamento linha a linha do extrato bancário puro (sem ligação com
atividade). **Confirmado baixa prioridade** na reunião com Josi: essas 2 satélites foram
tentadas pelo Max (ex-TI) mas nunca usadas de verdade — o financeiro só usa a aba de `lancamento`
mesmo, o extrato em PDF chega por fora e é lançado manualmente ali.

### `fornecedor`
`instituicao` + `cnpj` (único por instituição) + `nome`, `endereco`, `cidade`, `sigla_estado`,
`cep`. Uma das 6 tabelas já validadas com script real.

### `funcionario_cargo`
Histórico de cargo mês a mês (diferente de `funcionario_custo`, que é o custo — este é só cargo,
carga horária, chefia, CBO, classificação de RH, `perc_atuacao_acordo`). Único por
`(funcionario, ano, mes)`. Validada com script real.

### `funcionario_pagamento` / `funcionario_pagamento_detalhe`
O que de fato foi pago a cada funcionário, mês a mês — dezenas de campos de folha (proventos
brutos/líquidos, encargos, 13º, férias, rescisão, saldos usados de períodos anteriores).
`funcionario_pagamento` é o resumo mensal; `funcionario_pagamento_detalhe` replica praticamente
os mesmos campos em maior detalhe. Ambas validadas com script real (8 dos 12 arquivos do lote
Guaicuy rodaram sem editar nada além do nome do banco).

### `lancamento`
Cada despesa lançada contra uma conta bancária, ligada a uma **atividade** e a um **fornecedor**:
`descricao`, `dt_lancamento`, `competencia`, `num_documento`, `valor_lancamento`,
`indica_dispendio`, `rubrica_ati` (texto livre, como a ATI chama a rubrica) +
`rubrica_padrao` (FK opcional, pro nosso catálogo), `valor_atividade`. **Testada com exemplo
equivalente** — os scripts originais (ciclo 2023-2025) não rodaram por apontar pro plano/conta
antigos, não por incompatibilidade de schema; um exemplo no mesmo formato, apontando pro ciclo
novo, rodou sem erro.

### `timesheet`
Horas trabalhadas por funcionário, por dia, numa atividade específica. **Deixou de ser opcional
neste ciclo** — exigência formal da CAMF (não modelado como obrigatoriedade no schema, é regra de
processo). Mesma situação de teste do `lancamento`: script original bloqueado por FK do ciclo
antigo, exemplo equivalente no ciclo novo rodou sem erro.

> ⚠️ **Mudou em 2026-08-14** (decisão P4): a FK `produto_padrao` saiu — o produto deixou de
> qualificar o apontamento de horas. A chave única foi de
> `(funcionario, dt_timesheet, atividade, produto_padrao)` para
> **`(funcionario, dt_timesheet, atividade)`**: a proteção contra duplicata continua existindo
> (opção A da P4; sem chave nenhuma, a mesma pessoa poderia lançar as mesmas horas várias vezes e
> o cálculo de horas por meta iria junto).
>
> **Efeito prático pra ATI**: agora é **uma linha por pessoa/dia/atividade**. Quem hoje gera duas
> linhas para a mesma pessoa/dia/atividade — o que era possível quando o produto diferenciava —
> precisa somá-las antes do envio, senão o banco recusa. Está avisado no PDF (bloco 1).
> Conferido antes de aplicar: 0 grupos duplicados no banco local.

**Achado e corrigido (2026-08-08)**: o campo `indica_rateio_padrao` tinha `DEFAULT 1` neste banco,
mas produção usa `DEFAULT 0` — valor padrão invertido. Confirmado como bug real, não hipotético:
o script real do Guaicuy em `exemplo_envio/` não preenche essa coluna, então gravaria o sentido
oposto do que grava em produção. Corrigido direto no model (`default=0, db_default=0`), migration
aplicada.

### `detalhe_atividade` / `detalhe_atividade_rubrica`
Tecnicamente vivem no app `ati_orc`, não `ati_acomp` — documentação completa está em
`orcamento.md` (que reúne todo o app `ati_orc` num só lugar). Resumo: detalhamento por período
de uma atividade (datas, público-alvo, número de reuniões e de pessoas por modalidade).

### `detalhe_atividade_comunidade` / `detalhe_atividade_grupo_social`
Vínculo M:N entre um `detalhe_atividade` e as comunidades/grupos sociais abrangidos.

### Avaliação da CAMF sobre a execução

`atividade_avaliacao` (app `camf`): avaliação qualitativa (Cumpriu totalmente / parcialmente /
Não cumpriu) de objetivo, cronograma e orçamento de uma atividade específica, numa data. `plano_avaliacao`:
mesma lógica em nível de plano, com campos de satisfação do beneficiário e qualidade do trabalho.

## Catálogos de apoio (`ati_camf`)

`cargo_padrao`, `cbo`, `classificacao_rh`, `tipo_demissao`, `estados` (lista fixa de UFs),
`bancos` (lista fixa dos bancos mais usados), `competencias` (lista fixa AAAAMM, gerada de
2025-01 a 2027-12), `tipo_documento_conta_bancaria`.

## Status atual

- ✅ Schema implementado (2026-08-06).
- ✅ **6 tabelas validadas com script SQL real do Guaicuy** (2026-08-07): `fornecedor`,
  `funcionario` (ati_orc), `funcionario_cargo`, `funcionario_pagamento` rodaram sem editar nada
  além do nome do banco; `timesheet` e `lancamento` testados com exemplo equivalente (mesmo
  formato real, apontando pro ciclo novo).
- ✅ Achado crítico corrigido: `default=` do Django não gerava `DEFAULT` real na coluna MySQL —
  corrigido com `db_default=` em 66 campos, nos 4 apps.
- ✅ Regra de faixa de ID por ATI confirmada: cada instituição usa um bloco de milhão inteiro
  reservado (Guaicuy = bloco 4, NACAB = bloco 2), consistente nessas mesmas tabelas.
- 🔜 Falta confirmar o bloco de ID reservado pra IBGP e ADAI (ATIs novas do ciclo, ainda sem
  dado real em produção).
- ⏸️ `conta_bancaria_extrato`/`conta_bancaria_documento` mantidas no schema mas sem prioridade
  de refinamento (confirmado nunca usadas de verdade).
