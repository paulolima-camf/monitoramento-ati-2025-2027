# -*- coding: utf-8 -*-
"""Gera o `COMO_PREENCHER.md` que acompanha os .xlsx de orçamento de uma ATI.

POR QUE ISTO É GERADO E NÃO ESCRITO À MÃO
-----------------------------------------
A primeira versão deste texto foi escrita para a NACAB, à mão, com os números dela no meio das
frases: bloco 2, ids 2000001, planos 4 e 5, região 3. Fazer as outras três copiando e trocando os
números é exatamente o erro que trocou IBGP e ADAI em 18/08 — e aqui seria pior, porque o texto
tem dezenas de ocorrências e o destinatário monta o plano de trabalho inteiro a partir dele.

Então o texto virou gabarito e os números vêm do banco. Se um plano mudar de id, o documento da
próxima geração já sai certo.

O que muda de ATI para ATI:
    - o bloco e a faixa de ids;
    - `instituicao_id`;
    - os planos (id, nome, valor contratado) — e a lista "4 ou 5" que aparece em cada tabela;
    - as regiões: a Guaicuy tem DUAS (R4 e R5), as outras têm uma. A frase muda de número
      para escolha;
    - os catálogos (rubrica, situação, classificação), lidos do banco.
"""

from ati_camf.blocos import TAMANHO
from ati_camf.models import (classificacao_atividade, plano, regiao, rubrica_padrao,
                             situacao_atividade)


def _moeda(valor):
    if valor is None:
        return "—"
    return f"R$ {valor:,.2f}".replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def _lista_ids(valores):
    """"4 ou 5" para dois, "4, 5 ou 6" para três, "4" para um."""
    valores = [str(v) for v in valores]
    if len(valores) == 1:
        return valores[0]
    return ", ".join(valores[:-1]) + " ou " + valores[-1]


def montar(inst, bloco):
    planos = list(plano.objects.filter(instituicao=inst).order_by("id"))
    regioes = list(regiao.objects.filter(instituicao_regiao__instituicao=inst)
                   .distinct().order_by("id"))
    primeiro = bloco * TAMANHO + 1
    fim = (bloco + 1) * TAMANHO - 1
    # 2.000.001 — ponto como separador de milhar, que é como se lê em português
    primeiro_pt = f"{primeiro:,}".replace(",", ".")
    fim_pt = f"{fim:,}".replace(",", ".")
    ids_plano = _lista_ids([p.id for p in planos])
    ids_regiao = _lista_ids([r.id for r in regioes])
    nome = inst.nome

    # O plano de maior valor é o que serve de âncora no exemplo de conferência dos dois eixos.
    maior = max(planos, key=lambda p: p.valor_contratado or 0)

    if len(regioes) == 1:
        frase_regiao = f"`regiao_id` = **{regioes[0].id}** ({regioes[0].codigo})"
        celula_regiao = str(regioes[0].id)
    else:
        # ⚠️ Esta frase dizia "Escolha a da atividade", e isso valia quando UM plano cobria as duas
        # regiões. Com um plano POR REGIÃO (Guaicuy desde 15/09/2026) ficou errada: a região tem
        # de ser a do plano, e o sistema recusa a contradição. Seguir a instrução antiga geraria
        # script recusado.
        com_regiao = [p for p in planos if p.regiao_id]
        if com_regiao:
            pares = " · ".join(f"plano **{p.id}** → **{p.regiao.id}** ({p.regiao.codigo})"
                               for p in com_regiao)
            frase_regiao = (f"`regiao_id` — a {nome} tem **um plano por região**, então a região "
                            f"tem de ser **a do plano** da linha: {pares}")
            celula_regiao = "a região do plano da linha"
        else:
            nomes = ", ".join(f"**{r.id}** ({r.codigo})" for r in regioes)
            frase_regiao = (f"`regiao_id` — a {nome} atende **mais de uma região**: {nomes}. "
                            f"Escolha a da atividade")
            celula_regiao = ids_regiao

    linhas_plano = "\n".join(
        # Valor zerado sai como "a preencher": num documento que a ATI lê, "R$ 0,00" parece
        # defeito, e o que é verdade é que o valor por região ainda vai ser informado.
        f"| **{p.id}** | {p.nome} | {p.regiao.codigo if p.regiao_id else '—'} "
        f"| {_moeda(p.valor_contratado) if p.valor_contratado else 'a preencher'} |"
        for p in planos)

    linhas_rubrica = "\n".join(
        f"| {r.id} | {r.nome} | {r.tipo or ''} |"
        for r in rubrica_padrao.objects.all().order_by("id"))

    linhas_situacao = "\n".join(
        f"| {'**' + str(s.id) + '**' if s.id == 1 else s.id} | {s.nome}"
        f"{' ← comece por esta' if s.id == 1 else ''} |"
        for s in situacao_atividade.objects.all().order_by("id"))

    linhas_class = "\n".join(
        f"| {'**' + str(c.id) + '**' if c.id == 1 else c.id} | {c.nome} |"
        for c in classificacao_atividade.objects.all().order_by("id"))

    return f"""# Como preencher as planilhas de orçamento — {nome}

> **Monitoramento ATI · CAMF · ciclo 2025-2027**
>
> **Oito planilhas**, uma por tabela — as 4 do orçamento do plano e as 4 do RH planejado. Todas
> são do módulo `ati_orc` (o *planejado*). Cada arquivo tem **três abas**:
>
> | aba | para quê |
> |---|---|
> | **dados** | é onde você escreve. Já vem com duas linhas de exemplo — apague e ponha as suas |
> | **como preencher** | coluna por coluna: o que é, se é obrigatória, o formato |
> | **ids** | os números que você precisa referenciar, já com os da {nome} |

---

## ⚠️ As três regras que, se quebradas, travam a carga

### 1 · Todo `id` começa em **{primeiro}**

A {nome} tem o **bloco {bloco}** reservado: todo número que você criar precisa estar entre
**{primeiro_pt}** e **{fim_pt}**.

Não é preferência. Cada ATI tem um bloco próprio, e é isso que permite separar o dado de cada uma
no mesmo banco. Se o número sair da faixa, ele se mistura com o de outra assessoria e não há como
desfazer depois.

Preencha sequencial: `{primeiro}`, `{primeiro + 1}`, `{primeiro + 2}`… **Nunca deixe em branco. Nunca repita.**

Cada tabela tem a própria contagem — a meta {primeiro} e a atividade {primeiro} são coisas
diferentes e não conflitam.

### 2 · A ordem dos arquivos importa

Os arquivos estão numerados porque **cada um depende do anterior**:

```
1_ati_orc_meta.xlsx                    →  precisa só do plano (que já existe)
2_ati_orc_atividade.xlsx               →  precisa das METAS do arquivo 1
3_ati_orc_orcamento_rubrica.xlsx       →  precisa só do plano
4_ati_orc_orcamento_atividade.xlsx     →  precisa das ATIVIDADES do arquivo 2
5_ati_orc_funcionario.xlsx             →  precisa só da instituição
6_ati_orc_funcionario_custo.xlsx       →  precisa dos FUNCIONÁRIOS do arquivo 5
7_ati_orc_rateio_planejado.xlsx        →  precisa dos FUNCIONÁRIOS do arquivo 5
8_ati_orc_planejamento_atividade.xlsx  →  precisa das ATIVIDADES (2) e dos FUNCIONÁRIOS (5)
```

Se mandar o 2 antes do 1, dá erro de referência: a atividade aponta para uma meta que ainda não
existe.

### 3 · Nada de texto solto na aba `dados`

Tudo que estiver preenchido naquela aba é lido como se fosse uma linha de dado. Um comentário, um
total no rodapé, uma anotação na lateral — tudo vira erro. Se precisar anotar algo, use a coluna
`observacao` ou outra aba.

---

## Os números da {nome}

Já estão na aba **ids** de cada arquivo. Repetidos aqui para consulta rápida:

### `plano_id`

| id | Plano | Região | Valor contratado |
|---|---|---|---|
{linhas_plano}

### `instituicao_id` = **{inst.id}** · {frase_regiao}

### `situacao_atividade_id`

| id | |
|---|---|
{linhas_situacao}

### `classificacao_atividade_id`

| id | |
|---|---|
{linhas_class}

### `rubrica_padrao_id` — as {rubrica_padrao.objects.count()} da CAMF

| id | Nome | Tipo |
|---|---|---|
{linhas_rubrica}

> **A `rubrica_padrao` não precisa ser exata.** Ela é a classificação **grossa** da CAMF, usada só
> para comparar entre assessorias. A sua taxonomia detalhada vai nos campos `nivel_1`, `nivel_2` e
> `nivel_3` da planilha de orçamento por rubrica — ali sim, fiel ao seu plano de trabalho.

---

## Arquivo 1 · `ati_orc_meta`

**O que é:** o compromisso de entrega, como está no plano de trabalho aprovado.

| coluna | obrigatória | como preencher |
|---|---|---|
| `id` | **sim** | {primeiro}, {primeiro + 1}… |
| `plano_id` | **sim** | {ids_plano} |
| `codigo_local` | **sim** | o código da meta no **seu** plano (M1, M2…). Único dentro do plano |
| `descricao` | **sim** | o texto como está no plano. Único dentro do plano |
| `observacao` | não | livre |

> A numeração da meta é **local ao seu plano**. A meta 1 da {nome} não é a meta 1 de outra ATI — a
> CAMF não compara metas entre assessorias pelo número.

---

## Arquivo 2 · `ati_orc_atividade`

**O que é:** a unidade de execução — como a meta será cumprida.

| coluna | obrigatória | como preencher |
|---|---|---|
| `id` | **sim** | {primeiro}, {primeiro + 1}… |
| `plano_id` | **sim** | {ids_plano} |
| `meta_id` | **sim** | **o id que você usou no arquivo 1** |
| `regiao_id` | não | {celula_regiao} |
| `codigo` | não | o código no seu plano (MA01, MG00…) |
| `dt_inicio` / `dt_fim` | **sim** | formato `AAAA-MM-DD`. Ex.: `2026-05-01` |
| `descricao` | **sim** | única dentro do plano |
| `descricao_metodologica` | não | como a atividade é executada |
| `situacao_atividade_id` | **sim** | 1 (Planejada) |
| `classificacao_atividade_id` | **sim** | 1, 2 ou 3 |
| `indica_ausencia_produto` | **sim** | **0** — não pode ficar vazio |
| `indica_ausencia_indicador` | não | 0 |
| `observacao` | não | livre |

> ⚠️ **Os dois `indica_*` não aceitam célula vazia.** Escreva `0` mesmo quando for "não".

> **Gestão, apoio ou finalística?** Vai em `classificacao_atividade_id` — 1=Fim, 2=Apoio,
> 3=Gestão. Não existe outra coluna para isso.

> **A regra que mais importa: uma atividade pertence a UMA meta.** É o que permite responder
> "quanto custou a meta 7?". Se a mesma atividade servisse a duas metas, o mesmo real seria contado
> duas vezes.

---

## Arquivo 3 · `ati_orc_orcamento_rubrica`

**O que é:** o orçamento visto por **tipo de despesa**, mês a mês.

| coluna | obrigatória | como preencher |
|---|---|---|
| `id` | **sim** | {primeiro}, {primeiro + 1}… |
| `plano_id` | **sim** | {ids_plano} |
| `ano` | **sim** | 4 dígitos. Ex.: `2026` |
| `mes` | **sim** | 1 a 12, **sem zero à esquerda**. Maio é `5` |
| `nivel_1` | **sim** | o 1º nível da **sua** taxonomia. Ex.: `2 - DESPESAS ADMINISTRATIVAS` |
| `nivel_2` | **sim** | o 2º nível. Ex.: `2.10 - Escritórios` |
| `nivel_3` | **sim** | o 3º, o mais específico. Ex.: `2.10 Locação e condomínio` |
| `rubrica_padrao_id` | **sim** | a classificação grossa da CAMF |
| `valor` | **sim** | `12500.00` — **ponto** decimal, sem separador de milhar |
| `valor_nao_alocado_atividades` | não | quanto ainda não foi distribuído entre atividades. Na dúvida, `0.00` |
| `observacao` | não | livre |

> **Uma linha por rubrica E POR MÊS.** Uma rubrica que corre 12 meses são 12 linhas, mudando só
> `mes` e `valor`.
>
> **Não pode repetir** a combinação `plano + ano + mes + nivel_3`.

---

## Arquivo 4 · `ati_orc_orcamento_atividade`

**O que é:** o **mesmo** orçamento, visto por atividade.

| coluna | obrigatória | como preencher |
|---|---|---|
| `id` | **sim** | {primeiro}, {primeiro + 1}… |
| `atividade_id` | **sim** | **o id que você usou no arquivo 2** |
| `rubrica_padrao_id` | **sim** | a classificação grossa |
| `ano` / `mes` | **sim** | como no arquivo 3 |
| `valor` | **sim** | ponto decimal |
| `observacao` | não | livre |

> ### Os dois orçamentos são o MESMO dinheiro
>
> O arquivo 3 vê por tipo de despesa; o 4 vê por atividade. **Eles não se somam — se conferem.**
> Os dois têm que fechar no mesmo total de cada plano: {_moeda(maior.valor_contratado)} para o
> plano {maior.id} ({maior.nome}).
>
> Se derem diferente, uma das duas faces está incompleta. O portal tem uma tela de conferência que
> mostra a diferença mês a mês.

---

## Como enviar

**Pelo portal** — `Enviar planilha ou script`, escolha a tabela, mande o `.xlsx`. Ele valida antes
de gravar: se houver erro, **nada é salvo** e a mensagem diz qual linha e qual coluna.

**Ou pela pasta do Drive**, que a CAMF carrega.

Em qualquer caminho o arquivo passa pela mesma checagem: formato, obrigatoriedade, se o id está no
seu bloco, se as referências existem e se não há duplicata.

---

## Se der erro

| Mensagem | O que é |
|---|---|
| `"id" inválido` | célula vazia, texto onde devia ser número, ou anotação solta na aba `dados` |
| `já existe um registro com este id` | o número já foi usado. Use o próximo livre |
| `X (id=N) não existe ou não é da sua instituição` | a referência aponta para algo que ainda não foi carregado — confira a ordem dos arquivos |
| `o valor "None" deve ser True ou False` | um campo `indica_*` ficou vazio. Escreva `0` |
| `deve ser único` | duas linhas repetem a combinação que não pode repetir |

---

## Arquivo 5 · `ati_orc_funcionario`

**O que é:** a pessoa da equipe. **Não mandamos nome** — cada pessoa é o código interno que a
{nome} já usa.

| coluna | obrigatória | como preencher |
|---|---|---|
| `id` | **sim** | {primeiro}, {primeiro + 1}… |
| `identificador` | **sim** | o seu código interno (F001…). Único dentro da instituição |
| `dt_contratacao` | **sim** | `AAAA-MM-DD` |
| `dt_demissao` | não | só se a pessoa saiu |
| `tipo_demissao_id` | não | só se houve demissão. Ver a aba `ids` |
| `instituicao_id` | **sim** | {inst.id} |

---

## Arquivo 6 · `ati_orc_funcionario_custo`

**O que é:** o custo **previsto** da folha, por pessoa e por mês. É a planilha mais larga —
43 colunas.

Chave: `funcionario` + `ano` + `mes`. Uma linha por pessoa e por mês.

> ⚠️ **Os campos de valor não aceitam célula vazia.** Quando não houver o item, escreva `0.00`.
> No exemplo eles já vêm zerados justamente para mostrar isso.
>
> O `cbo_id` tem 2.694 opções — o arquivo traz uma **aba `cbo`** só para você procurar.

---

## Arquivo 7 · `ati_orc_rateio_planejado`

**O que é:** quanto do tempo de cada pessoa é de cada plano.

| coluna | obrigatória | como preencher |
|---|---|---|
| `id` | **sim** | {primeiro}… |
| `funcionario_id` | **sim** | o id do arquivo 5 |
| `plano_id` | **sim** | {ids_plano} |
| `percentual` | **sim** | ex.: `38.00` |

> **Os percentuais podem não somar 100%.** Existe um terceiro plano, financiado por processo
> judicial à parte, fora deste escopo — parte do RH pode estar lá. Não force o fechamento.
>
> Não pode repetir a combinação `funcionario + plano`.

---

## Arquivo 8 · `ati_orc_planejamento_atividade`

**O que é:** as horas **previstas** de cada pessoa em cada atividade, por mês.

| coluna | obrigatória | como preencher |
|---|---|---|
| `id` | **sim** | {primeiro}… |
| `atividade_id` | **sim** | o id do arquivo 2 |
| `funcionario_id` | **sim** | o id do arquivo 5 |
| `ano` / `mes` | **sim** | mês de 1 a 12 |
| `carga_horaria` | **sim** | horas no mês, número inteiro |

> É o par planejado do `timesheet`: um diz quanto se pretendia gastar de hora, o outro quanto se
> gastou de fato.

---

Qualquer dúvida, fale com a coordenação de TI da CAMF.
"""
