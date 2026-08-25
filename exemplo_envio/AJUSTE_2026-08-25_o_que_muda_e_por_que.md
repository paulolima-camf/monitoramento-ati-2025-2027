# Atualização do banco — 25 de agosto de 2026

**Para:** NACAB (Rodrigo, Sarah)
**De:** CAMF — coordenação de TI

---

## Escolham um dos dois caminhos

Revisamos o banco antes de ele entrar no ar e corrigimos **quatro campos mal modelados** — três
herdados do sistema anterior. Vocês têm duas formas de ficar em dia, e **só precisam de uma**:

| | quando usar | o que fazer |
|---|---|---|
| **A · Ajustar o que já existe** | vocês já restauraram o banco e **já começaram a preencher** | rodar `ajuste_2026-08-25_catalogos.sql` |
| **B · Começar limpo** | vocês ainda não preencheram nada, ou preferem recomeçar | restaurar `monitoramento_ati_2025_2027_estrutura_NACAB_20260825.sql` **num banco vazio** |

> ### ⚠️ O que **não** funciona: restaurar o dump novo por cima do antigo
>
> Testamos. O dump é propositalmente não-destrutivo — `CREATE TABLE IF NOT EXISTS` e
> `INSERT IGNORE` —, e é justamente por isso que **ele não altera tabela que já existe**.
> Rodá-lo sobre o banco atual de vocês:
>
> - **não** remove as colunas que saíram;
> - **não** converte a coluna que virou catálogo;
> - cria as duas tabelas novas e **para com erro** no meio:
>   `ERROR 1054: Unknown column 'classificacao_indicador_id'`.
>
> O resultado é um banco meio velho, meio novo. Se por engano alguém fizer isso, **não é grave** —
> basta seguir com o caminho A, que arruma o resto.
>
> Para o caminho B o banco precisa estar **vazio**: ou um banco novo, ou o atual depois de apagado
> de propósito, sabendo o que se perde.

---

## Por que estamos mexendo agora

Porque é o único momento barato. O sistema **ainda não está em produção** e nenhuma ATI carregou
dado real. Depois que entrar, cada correção dessas passa a exigir migrar dado de verdade, com
janela de parada e risco. Preferimos incomodar vocês uma vez agora a conviver com o problema pelos
22 meses do ciclo.

---

## O que muda

### 1 · Sai a coluna `indica_gestao` de `ati_orc_atividade`

**É a única mudança que afeta o preenchimento de vocês.**

A tabela tinha duas formas de dizer a mesma coisa: a coluna `classificacao_atividade_id`
(1 = Fim, 2 = Apoio, 3 = Gestão) e um "sim/não" chamado `indica_gestao`. Nada impedia as duas de
se contradizerem — dava para gravar `classificacao = Gestão` **e** `indica_gestao = 0` ao mesmo
tempo, sem nenhum aviso. Quando isso acontece, um relatório filtrado por um campo dá diferente do
mesmo relatório filtrado pelo outro, e não há como saber qual está certo.

Ficou só a classificação, que é mais precisa porque tem mais de dois valores.

### 2 · A classificação ganha dois valores que faltavam

| id | valor | |
|---|---|---|
| 1 | Fim | |
| 2 | Apoio | |
| 3 | Gestão | |
| **4** | **Apoio e fim** | ← novo |
| **5** | **Apoio e Gestão** | ← novo |

Isso saiu de uma conversa com vocês. A atividade **`MF00` — "Suporte às atividades finalísticas"**
não é bem "Apoio" nem bem "Fim": é **Apoio e fim**. Esses dois valores já existiam no catálogo de
RH e faltavam no de atividade, então a classificação de `MF00` era uma aproximação. Agora não é
mais.

Sugestão para o preenchimento de vocês:

| atividade | classificacao_atividade_id |
|---|---|
| `MG00` — Gestão | **3** (Gestão) |
| `MF00` — Suporte às atividades finalísticas | **4** (Apoio e fim) |
| `MA…` / `MR…` — as finalísticas | **1** (Fim) |

### 3 · `classificacao_indicador` vira catálogo

Era uma coluna de números inteiros cujo significado — `0` = processo, `1` = resultado — **só
existia num comentário interno do banco**. Quem abrisse a tabela via uma coluna de números sem
explicação, e nada impedia gravar `7`.

Virou uma tabela de catálogo (`ati_camf_classificacao_indicador`) com nome legível, como já é
`situacao_atividade` e `classificacao_atividade`. **Vocês não preenchem essa tabela** — é da CAMF.

### 4 · `indica_cancelado` vira `situacao_evento`

Um campo "sim/não" chamado **"Cancelada / Arquivada"** — dois estados diferentes no mesmo lugar.
Uma reunião cancelada não aconteceu; uma arquivada aconteceu e saiu de vista. Marcadas com o
mesmo `1`, não havia como separar depois.

Virou o catálogo `ati_camf_situacao_evento`: Prevista, Realizada, Cancelada, Arquivada.
**Também é tabela da CAMF** — vocês não preenchem.

---

## Caminho A — ajustar o banco que vocês já têm

Abram `ajuste_2026-08-25_catalogos.sql` no DBeaver e rodem **do início ao fim, na ordem**. Ele tem
9 passos numerados e comentados.

O que o arquivo faz por vocês, sem precisar pensar:

- **Passo 0** diz se vocês precisam rodar. Se responder *"JA ATUALIZADO"*, parem por aí.
- **Passos 1 e 2** fazem uma **cópia** de cada tabela que será alterada (prefixo `zzbackup_`) e
  conferem que a cópia tem o mesmo número de linhas. Se não tiver, mandam parar.
- **Passo 3** mostra o que havia em `indica_gestao` antes de a coluna sair. Anotem.
- **Passo 5** salva essa informação na classificação **antes** de remover a coluna, incluindo os
  casos em que os dois campos se contradiziam.
- **Passo 9** confere tudo e diz `ok` ou o que conferir.

Não há `DROP DATABASE` nem `DROP TABLE` de tabela de vocês em lugar nenhum. A única coluna
removida é `indica_gestao`, e o passo 5 preserva o que ela dizia.

> **Testamos este arquivo antes de mandar**, num banco montado no mesmo estado que o de vocês,
> com dado que inclui o caso da contradição. Os 15 pontos de conferência passaram.

**Sobre o outro ajuste da pasta** (`ajuste_2026-08_cnpj_cep_texto.sql`): ele é de agosto e só
interessa a quem restaurou um dump **anterior a 19/08**. Se vocês restauraram o de 24/08, já está
aplicado — o passo 0 daquele arquivo confirma.

---

## Caminho B — começar limpo

1. Criem um banco **vazio** (ou apaguem o atual de propósito).
2. Restaurem `monitoramento_ati_2025_2027_estrutura_NACAB_20260825.sql`.
3. Pronto — nenhum ajuste a rodar. A estrutura já nasce correta.

O dump traz as 78 tabelas, os catálogos da CAMF preenchidos e o cadastro base de vocês
(instituição, regiões, os planos **4** e **5**). Continua sem `DROP` nenhum e seguro de rodar
duas vezes.

---

## Nos dois caminhos: ajustem a planilha de atividade

Se vocês já preencheram `2_ati_orc_atividade.xlsx` com a coluna `indica_gestao`, ela **não sobe
mais**. O sistema recusa com a mensagem:

```
coluna "indica_gestao" não existe nesta tabela
```

É recusa limpa: nada é gravado pela metade, e a mensagem diz exatamente o problema.

**Duas formas de resolver — as duas preservam o que vocês digitaram:**

- **Apagar a coluna `indica_gestao`** da planilha que vocês já estão preenchendo. É só isso.
  Antes de apagar, confiram se alguma linha tinha `1` e transfiram para
  `classificacao_atividade_id` (3, 4 ou 5, conforme a tabela da seção 2).
- **Ou usar os modelos novos**, que estão na pasta `NACAB_exemplos/` desta entrega — já sem a
  coluna — e colar o que vocês já preencheram.

---

## O que **não** muda

- Os **ids** continuam iguais. O bloco da NACAB segue sendo **2.000.001 a 2.999.999**.
- Os **planos** continuam **4** (Anexo I.1) e **5** (Remanescente Acordo).
- **Nenhuma outra planilha muda.** Das oito, só a de atividade perde uma coluna.
- O `exemplo_orc.sql` da pasta **já está atualizado**.

---

## O que veio nesta pasta

| arquivo | para quê |
|---|---|
| `monitoramento_ati_2025_2027_estrutura_NACAB_20260825.sql` | o dump completo — **caminho B** |
| `ajuste_2026-08-25_catalogos.sql` | o ajuste do que já existe — **caminho A** |
| `Banco_Dados_2025-2027_documentacao_NACAB_20260825.pdf` / `.docx` | a documentação, atualizada |
| `exemplo_orc.sql` | modelo de script de orçamento |
| `NACAB_exemplos/` | as 8 planilhas + `COMO_PREENCHER.md` |
| `ajuste_2026-08_cnpj_cep_texto.sql` | ajuste antigo, só para quem restaurou antes de 19/08 |
| `_substituidos/` | as versões anteriores, guardadas |

---

## Se der errado

Parem no ponto em que deu, **não continuem**, e nos chamem. No caminho A, as cópias
`zzbackup_20260825_*` que o passo 1 criou têm o estado anterior de todas as tabelas tocadas, então
dá para voltar atrás.

Só apaguem as cópias depois de o passo 9 responder `ok` em todas as linhas — e não há pressa
nenhuma nisso. Elas não atrapalham o sistema.

---

## Por que só vocês receberam o arquivo de ajuste

Porque só vocês já restauraram o banco. As outras três ATIs ainda não receberam o dump, então
recebem a versão nova direto, já corrigida — não precisam de ajuste nenhum.

Qualquer dúvida, é só chamar.
