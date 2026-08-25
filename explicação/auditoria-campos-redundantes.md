# Auditoria de campos redundantes — 25/08/2026

Feita a pedido do Paulo, depois da remoção do `indica_gestao`. A pergunta era: **existem outros
campos com o mesmo problema — booleano que duplica um catálogo, ou booleano onde deveria haver
escolha?**

Método: os 19 campos booleanos dos 4 apps, cada um cruzado com (a) os catálogos da própria
tabela, (b) quantos lugares do código realmente o consultam — descontando model, migration e
documentação —, e (c) se veio do schema antigo. Depois, os `IntegerField` e `CharField` usados
como código.

> **Decisão do Paulo, item a item.** Nada aqui foi alterado além do `indica_gestao`, que ele já
> mandou remover.

---

## Resumo

| # | Campo | Problema | Recomendação |
|---|---|---|---|
| **1** | `indicador.classificacao_indicador` (em **2** tabelas) | Inteiro mágico: o significado só existe num comentário de banco | **Corrigir** — é o pior dos achados |
| **2** | `evento.indica_cancelado` | Um booleano para **dois** estados diferentes | **Virar catálogo** |
| **3** | `atividade.indica_ausencia_produto` / `indica_ausencia_indicador` | Deriváveis, e podem contradizer o dado real | **Manter, com trava** — têm defesa |
| **4** | `classificacao_atividade` (3) × `classificacao_rh` (5) | Mesmo eixo, granularidades diferentes | **Decidir** — não é redundância, é incoerência |
| **5** | `produto_padrao.indica_organizacao_social` / `indica_reconhecimento` | Quase sem uso | **Decidir quando popular** |
| — | outros 12 booleanos | verificados, **não** são redundantes | Manter |

---

## 1 · O inteiro mágico — o achado mais grave

```python
# ati_camf/models.py:89   (indicador_padrao)
# ati_orc/models.py:84    (indicador)
classificacao_indicador = models.IntegerField(db_comment='0 - processo 1 - resultado')
```

Isto é pior que o `indica_gestao`, por três razões:

1. **O significado não está no banco, está num comentário.** Quem abrir a tabela no DBeaver vê
   uma coluna de inteiros. `0` e `1` não querem dizer nada sozinhos.
2. **Não há `choices=` nem catálogo.** Nada impede gravar `7`. O Django não valida, o MySQL
   aceita, e o valor fica lá para sempre.
3. **Está duplicado em duas tabelas de dois apps** — `ati_camf.indicador_padrao` e
   `ati_orc.indicador` —, cada uma com sua cópia do comentário. Se um dia surgir um terceiro
   tipo de indicador, são dois lugares para lembrar.

Compare com o resto do projeto, que faz certo: `situacao_atividade`, `classificacao_atividade`,
`tipo_evento` são catálogos de verdade, com nome legível e id estável.

**O que eu faria**: um catálogo `classificacao_indicador` em `ati_camf`, com `1 = Processo` e
`2 = Resultado`, igual aos outros. Se parecer exagero para dois valores, o mínimo aceitável é
`choices=[(0, 'Processo'), (1, 'Resultado')]` — pelo menos o admin passa a mostrar o nome e o
Django passa a recusar valor inválido.

**Custo**: baixo. Nenhuma das duas tabelas tem dado hoje.

---

## 2 · Um booleano para dois estados diferentes

```python
# camf/models.py — evento
indica_cancelado = models.BooleanField(..., verbose_name='Cancelada / Arquivada')
```

O próprio rótulo entrega: **cancelada e arquivada não são a mesma coisa.** Uma reunião cancelada
não aconteceu; uma arquivada aconteceu e saiu de vista. Hoje as duas viram o mesmo `1`, e depois
não há como separá-las.

E há uma assimetria no modelo: `atividade` tem `situacao_atividade` (Planejada / Em execução /
Finalizada / Outro), mas `evento` **não tem catálogo de situação nenhum** — só este booleano.

**O que eu faria**: catálogo `situacao_evento` — Prevista / Realizada / Cancelada / Arquivada —
no lugar do booleano. Resolve a ambiguidade e alinha com o que já existe para atividade.

**Custo**: baixo hoje (a tabela `evento` não é preenchida por ATI). Sobe se a CAMF começar a
usar a agenda de eventos antes de decidir.

---

## 3 · Deriváveis, mas com defesa

```python
# ati_orc/models.py — atividade
indica_ausencia_produto   = BooleanField(verbose_name='Não gera produto')
indica_ausencia_indicador = BooleanField(verbose_name='Não possui indicador')
```

Existem `produto_atividade` e `indicador_atividade` ligando atividade a produto e a indicador.
Então, na letra, `indica_ausencia_produto` é derivável: *não existe linha em `produto_atividade`
para esta atividade*. Mesma doença do `indica_gestao` — e com o mesmo risco: nada impede marcar
"não gera produto" **e** cadastrar três produtos.

**Mas aqui há uma defesa que o `indica_gestao` não tinha.** Os dois estados não são iguais:

| | significado |
|---|---|
| sem linha em `produto_atividade` | **ainda não preenchi** |
| `indica_ausencia_produto = 1` | **declaro que esta atividade não gera produto** |

A ausência declarada é informação; a ausência por omissão não é. Derivar apagaria essa
diferença, e ela importa: é o que permite à CAMF cobrar quem esqueceu sem cobrar quem já disse
que não se aplica.

**O que eu faria**: **manter os dois campos**, e travar a contradição com uma validação —
`indica_ausencia_produto = 1` só é aceito se não houver produto vinculado. Custo pequeno,
resolve o único risco real.

---

## 4 · Não é redundância, é incoerência

Dois catálogos descrevem o **mesmo eixo** com granularidade diferente:

| `classificacao_atividade` (3) | `classificacao_rh` (5) |
|---|---|
| Fim | Fim |
| Apoio | Apoio |
| Gestão | Gestão |
| — | **Apoio e fim** |
| — | **Apoio e Gestão** |

Isso apareceu na prática ontem, na conversa com a NACAB: a atividade `MF00` é *"Suporte às
atividades finalísticas"* — que é exatamente **"Apoio e fim"**. Esse valor existe no catálogo de
RH e não no de atividade, então tive que classificar `MF00` como "Apoio", que é aproximação.

**O que eu faria**: acrescentar "Apoio e fim" e "Apoio e Gestão" a `classificacao_atividade`, e
passar a usar o mesmo catálogo nos dois lugares. Mas **isto é decisão de negócio, não técnica** —
se a CAMF quer mesmo comparar atividade e RH pelo mesmo eixo, vale perguntar à Josi antes.

**Custo**: acrescentar dois valores é trivial. Unificar os dois catálogos num só é migration com
remapeamento — maior, e só vale se a resposta da Josi for "é o mesmo eixo".

---

## 5 · Quase sem uso

`produto_padrao.indica_organizacao_social` e `indica_reconhecimento` — o catálogo tem **3 linhas**
e as duas flags são `False` em quase todas. Não são redundantes com nada; são atributos que
ninguém preencheu.

`produto_padrao` está em stand-by por decisão P5 (o Paulo vai popular à mão). **Sugiro decidir na
hora de popular**: se ao cadastrar os produtos reais essas duas colunas continuarem vazias, elas
não existem de fato e podem sair.

---

## Verificados e mantidos

Doze booleanos que **não** têm o problema. Registro para não serem reauditados à toa:

| campo | por que fica |
|---|---|
| `funcionario_custo.indica_chefia` · `funcionario_cargo.indica_chefia` | `classificacao_rh` é Fim/Apoio/Gestão — **não tem chefia**. `cargo_padrao` tem "Chefe" entre 23 cargos, mas um Analista também pode coordenar pessoas. Atributo independente |
| `lancamento.indica_dispendio` · `conta_bancaria_extrato.indica_dispendio` | Confirmado pela Josi em 21/08. `rubrica_padrao.tipo` (RH / Não RH / Reservas) é outro eixo |
| `evento.indica_camf` | "Tem acompanhamento CAMF" ≠ `instituicao_evento` ("Instituição responsável"). Uma diz quem organiza, a outra se a CAMF acompanha |
| `conta_bancaria_documento.indica_movimento` | Sem catálogo equivalente |
| `funcionario_pagamento.indica_apropriacao_atividade` (×2) | Regra de rateio, sem catálogo equivalente |
| `timesheet.indica_rateio_padrao` | Idem |
| `funcionario_camf_evento.indica_hospedagem` · `indica_transporte` | Não são excludentes — a pessoa pode ter os dois. Booleano é a forma certa |
| `comunidade.indica_rural` | Binário de verdade |
| `meta_padrao_monitoramento.indica_quantitativa` | Nosso, não herdado; binário de verdade |

---

## Uma observação sobre a origem

**Dezoito dos dezenove booleanos vieram do schema antigo.** O único nosso é
`indica_quantitativa`. E no sistema antigo o `indica_gestao` também não era consultado por
ninguém — a única ocorrência dele lá é a linha que o define.

Não é crítica a quem fez: schema herdado acumula campos que um dia alguém quis. É argumento para
**revisar o que foi transplantado antes de o dado entrar**, que é exatamente o que esta auditoria
faz. Depois do deploy, cada remoção passa a exigir migração de dado real.
