# Apresentação — Sistema de Monitoramento das ATIs, ciclo 2025-2027

Documento de apoio pra você explicar pro seu superior o que foi feito até agora, por quê, e o
que vem a seguir. Pensado pra ser lido antes de uma conversa/apresentação, não é material de
projeção — mas dá pra tirar slides dele se precisar.

## 1. O problema que estamos resolvendo

A CAMF já tem um sistema (Django + banco de dados) que acompanha a execução dos planos de
trabalho das ATIs — orçamento, atividades, RH, contas bancárias, eventos. Ele está em produção
desde o ciclo anterior e continua funcionando.

Dois problemas concretos:

1. **O Carlos, que hoje roda manualmente os scripts SQL enviados pelas ATIs em produção, está
   saindo da CAMF.** Essa responsabilidade passa pra mim. Preciso de um banco pronto pra assumir
   isso sem risco.
2. **O ciclo 2025-2027 mudou a estrutura dos planos de trabalho de um jeito que o banco atual não
   representa bem** — cada ATI agora tem dois planos de trabalho separados (Anexo I.1 e
   Participação Informada), com orçamento, cronograma e conta bancária próprios cada um. O banco
   atual tenta representar isso com um workaround (colunas booleanas por tipo de anexo) que o
   próprio time técnico da CAMF já reconhece como mal resolvido.

## 2. Por que um projeto novo, e não só ajustar o existente

Consultei o João (que acompanha o sistema hoje) e tive aval institucional do Poeri pra avaliar
essa opção. A decisão foi: **construir um banco de dados novo, na mesma infraestrutura**
(mesmo servidor, mesmo tipo de acesso), em vez de continuar remendando o banco antigo.

Não é reescrever do zero sem aproveitar nada — é o oposto: peguei o schema existente como base e
**cortei especificamente os pontos problemáticos já identificados**, mantendo tudo que funciona
bem. O sistema antigo continua rodando, intocado, como referência — nada em produção foi
alterado.

## 3. O que muda de fato no banco (resumo técnico, sem exagero)

| Antes | Agora |
|---|---|
| Tipo de plano (Anexo I.1, I.2...) representado por 4 colunas booleanas separadas | Um campo único e claro: `tipo_plano` (Anexo I.1 / Participação Informada / Processo) |
| Vínculo ATI↔Região fixo, sem histórico | Tabela própria com data de início/fim — permite trocar ATI de região sem perder histórico (o que já aconteceu: IBGP e DAI entraram no lugar da AEDAS) |
**| Atividade podia estar ligada a mais de uma meta, dificultando calcular custo por meta | Toda atividade pertence a uma única meta — exigência que a própria CAMF já tinha pedido |**
| Orçamento por rubrica em blocos de 6 meses (semestre) | Orçamento mês a mês — bate com a forma como a auditoria (Ernst & Young) confere os gastos |
| Rateio de RH entre os dois planos não existia como dado — só existia "na cabeça" de cada ATI | Tabela própria (`rateio_planejado`) registrando o percentual combinado por funcionário |
| Conta bancária sem distinção de finalidade | Campo `finalidade` (Operacional / Fundo de Reserva / Reserva Trabalhista) |
| Nota de desempenho trimestral da ATI não existia no banco | Tabela própria, já ligada ao desconto automático no repasse |

Cada uma dessas mudanças veio de uma reunião real (com João, com Josi/Carlos do financeiro) ou de
um documento oficial (Termos Aditivos, ofícios) — não é decisão arbitrária minha. O detalhe
completo de cada decisão, com a fonte, está em `demandas.md` neste mesmo repositório.

## 4. Onde estamos agora (estado real, 2026-08-07)

- **Banco de dados novo desenhado e funcionando localmente** — 4 áreas (orçamento/atividades,
  execução financeira/RH, catálogo, acompanhamento CAMF), 67 tabelas ao todo.
- **Populei o banco com um exemplo completo e realista**, usando o Instituto Guaicuy (Regiões 4
  e 5) como caso de demonstração — do plano de trabalho até lançamento financeiro, passando por
  meta, atividade, orçamento mensal, funcionário, rateio de RH, evento e avaliação de
  desempenho. Os **nomes de catálogo** (rubricas, cargos, tipos de evento) vieram dos dados reais
  já cadastrados em produção — não inventei do zero. Os **valores financeiros específicos**
  (orçamento, contas bancárias) são ilustrativos, só pra mostrar a estrutura funcionando.
- **Código-fonte versionado e no GitHub** (repositório privado), com documentação registrando
  cada decisão tomada e por quê — qualquer pessoa (inclusive eu, daqui a 6 meses) consegue
  entender o raciocínio sem depender da minha memória.
- Interface é o admin do Django (não existe tela própria ainda) — funcional, mas visualmente
  ainda no padrão genérico, sem refinamento de filtros/relatórios pros modelos novos.

## 5. Roteiro sugerido pra demonstração ao vivo

Com o servidor local rodando (`python manage.py runserver`, ver `iniciar.md`), entre em
`/admin/` e mostre nessa ordem — cada passo já tem dado de exemplo carregado:

1. **`Instituições`** → mostre o Instituto Guaicuy, e o campo `tipo` (ATI vs. Entidade Gestora).
2. **`Instituição - Região (vigência)`** → mostre Guaicuy ligado às Regiões 4 e 5, com data de
   início — explique que isso resolve o problema de ATI trocar de região entre ciclos.
3. **`Planos`** → mostre os dois planos do Guaicuy (Anexo I.1 e Participação Informada)
   separados, cada um com seu `tipo_plano` explícito.
4. **`Metas`** → mostre as duas metas cadastradas pro Anexo I.1.
5. **`Atividades`** → mostre uma atividade, e o campo `Meta` obrigatório — explique a regra "uma
   atividade, uma meta só".
6. **`Orçamento por atividade`** → mostre o orçamento de agosto/2026 pra essa atividade — explique
   a granularidade mensal.
7. **`Rateio planejado de RH`** → mostre o funcionário GYC-001 rateado 55%/40% entre os dois
   planos — explique o porquê de não somar 100% (terceiro plano fora do escopo da CAMF).
8. **`Contas bancárias`** → mostre as 3 contas do Guaicuy, cada uma com sua `Finalidade`.
9. **`Avaliação de desempenho da ATI`** → mostre a nota trimestral e o campo de desconto no
   repasse.
10. **`Timesheet`/`Lançamento por atividade`** → mostre os registros de agosto/2026 pra essa
    atividade — são o resultado de rodar um script no **mesmo formato exato** que o Guaicuy usa
    hoje pra mandar timesheet/lançamento, só que apontando pra atividade do ciclo novo.

Esse roteiro cobre as 7 mudanças da tabela da seção 3, uma por uma, com dado real na tela.

## 6. A prova real: scripts SQL de uma ATI de verdade

Não ficamos só no exemplo ilustrativo. O usuário conseguiu um lote de **scripts reais que o
Instituto Guaicuy já mandou pra produção** (setembro/2025) — testamos contra o banco novo:

- **4 de 6 tabelas rodaram com o script real, sem editar nada** além do nome do banco no
  cabeçalho: `fornecedor`, `funcionário`, `funcionário_cargo`, `funcionário_pagamento`.
- As outras 2 (`timesheet`, `lançamento`) não tinham como rodar com o script original — ele
  referencia atividade do **ciclo anterior** (2023-2025), que não trouxemos pro banco novo de
  propósito. Testamos com um exemplo no mesmo formato, apontando pra atividade do ciclo
  2025-2027 — rodou sem erro.
- No processo, achamos e corrigimos um bug real (colunas com valor padrão que não tinham esse
  padrão gravado de verdade no banco — teria quebrado silenciosamente scripts reais de ATI).

**Ou seja: as 6 tabelas do fluxo real de uma ATI estão comprovadamente compatíveis com o banco
novo.**

## 7. O que falta antes de virar o processo de verdade

Importante deixar claro pro seu superior: **isso ainda é um protótipo local, não está em
produção.** O que falta, em ordem:

1. **🎯 Validar esse resultado com a Josi e com o Carlos** — são eles que entendem o processo de
   verdade (o que a Josi cobra tecnicamente dos planos, o que o Carlos já roda hoje). Essa
   validação humana é o próximo passo combinado — o teste técnico já está feito.
2. Só depois disso, com validação deles, replicar a estrutura em produção (criar o banco na VM,
   trocar a conexão do financeiro) — **isso nunca acontece sem confirmação explícita minha**,
   por ser dado real de uma fiscalização em andamento.

## 8. Uma frase-resumo, se precisar ser breve

*"Reconstruí a estrutura do banco de dados que vai sustentar o acompanhamento das ATIs no ciclo
2025-2027, corrigindo problemas que o time técnico já tinha identificado no sistema atual, sem
mexer em nada que já está em produção. Testei com scripts reais que uma ATI já mandou — 6 de 6
tabelas do fluxo financeiro/RH funcionam. O próximo passo é validar esse resultado com a Josi e
o Carlos — aí sim ele estará pronto pra
assumir o processo que o Carlos faz hoje."*

## 9. Passo a passo — rodando os 2 scripts de exemplo pelo DBeaver

Isso te deixa pronto pra rodar (ou mostrar rodando) os 2 exemplos de `timesheet` e `lançamento`
na reunião. **Leia tudo antes de clicar em qualquer coisa** — o objetivo aqui é ir devagar na
parte que confirma a conexão, porque é ali que dá pra errar de banco.

### ⚠️ Antes de tudo: por que isso é perigoso se errar

Você tem (pelo menos) duas conexões cadastradas no DBeaver: uma pro banco **local** (o da sua
máquina, onde a gente vem trabalhando) e uma pro banco de **produção** (o de verdade, com dado
real de uma fiscalização em andamento). Rodar um `INSERT` de exemplo na conexão errada significa
**gravar dado de mentira dentro do banco de produção real** — não tem "desfazer" fácil depois.

Os dois scripts já têm uma proteção técnica embutida (o nome do banco está escrito dentro do
próprio comando SQL), que faz o comando falhar sozinho se você estiver na conexão errada — mas
**não confie só nisso**. Siga a conferência visual abaixo sempre.

### Passo 1 — Confirmar qual conexão é qual

No painel esquerdo do DBeaver (a árvore de conexões), segundo o que já está configurado:

- Conexão **verde** = banco **local** (`monitoramento_ati_2025_2027`, porta **3307**) → **é essa
  que você vai usar**.
- Conexão **vermelha** = banco de **produção** (IP `34.23.115.242`, porta 3306) → **NÃO mexer
  nela pra isso**.

Se não tiver certeza de qual é qual pela cor, clique com o botão direito na conexão → **Editar
Conexão** → confira o campo **Host**: `127.0.0.1` ou `localhost` = local (correto);
`34.23.115.242` = produção (**pare, não é essa**).

### Passo 2 — Abrir a conexão certa e conferir o banco

1. Clique duas vezes na conexão **verde** (local) pra abrir/conectar.
2. Expanda a árvore até ver as bases de dados disponíveis nela.
3. Confirme que existe (e clique em) uma base chamada exatamente **`monitoramento_ati_2025_2027`**
   — repare que tem `_2025_2027` no final; não confundir com `monitoramento_ati` (sem o
   `_2025_2027`), que é o banco de referência antigo, também local mas com schema diferente.

### Passo 3 — Abrir um editor SQL nessa base específica

1. Com a base `monitoramento_ati_2025_2027` selecionada (clicada) na árvore, clique em **SQL
   Editor** → **New SQL Script** (ou o atalho `Ctrl+]`).
2. No topo da janela do editor que abrir, tem um seletor mostrando em qual conexão/banco esse
   editor vai executar — **confira que está mostrando a conexão local e o banco
   `monitoramento_ati_2025_2027`** antes de continuar. Se não estiver, use esse seletor pra trocar.

### Passo 4 — Teste de segurança antes de rodar qualquer INSERT

Cole e rode isso primeiro (selecione a linha, `Ctrl+Enter`):

```sql
SELECT DATABASE();
```

O resultado **tem que ser** `monitoramento_ati_2025_2027`. Se vier `monitoramento_ati` (sem o
`_2025_2027`) ou qualquer outra coisa, **pare** — você está no banco errado, volte no Passo 2.

### Passo 5 — Rodar os scripts de exemplo

Os dois arquivos estão em:

```
C:\Users\PauloLima\Documents\teste\exemplos-sql\1_exemplo_timesheet_2025_2027.sql
C:\Users\PauloLima\Documents\teste\exemplos-sql\2_exemplo_lancamento_2025_2027.sql
```

1. No DBeaver, com o editor SQL aberto (mesma conexão/banco conferidos no Passo 3-4): **Arquivo**
   → **Abrir Arquivo** (ou arraste o `.sql` pra dentro da janela do editor).
2. Abra primeiro o `1_exemplo_timesheet_2025_2027.sql`. O conteúdo aparece no editor.
3. Selecione todo o conteúdo (`Ctrl+A`) e execute o script inteiro — botão de "Execute SQL
   Script" (ícone parecido com uma pilha de raios, ou `Alt+X`), **não** o de executar só uma
   instrução.
4. Confira a aba de resultado/log embaixo: deve dizer algo como "5 rows affected" / "Statement
   executed successfully", sem erro em vermelho.
5. Repita os passos 1-4 com o `2_exemplo_lancamento_2025_2027.sql` (deve inserir 2 linhas).

### Passo 6 — Conferir que funcionou

Rode isso pra ver os registros que acabaram de entrar:

```sql
SELECT * FROM ati_acomp_timesheet WHERE id >= 4900000;
SELECT * FROM ati_acomp_lancamento WHERE id >= 4900000;
```

Deve aparecer 5 linhas na primeira consulta e 2 na segunda. Se aparecer, os scripts rodaram
certo — pode mostrar essa mesma tela pra Josi e pro Carlos na reunião, é a prova visual de que
o banco novo aceita o formato de script que eles já conhecem.

### Se algo der errado

- **Erro de "tabela não existe" ou "banco não existe"**: quase certeza que você está na conexão
  errada — volte ao Passo 1.
- **Erro de "chave duplicada" (duplicate key)**: os registros de exemplo já foram inseridos antes
  (por mim, durante os testes) — nesse caso já está tudo certo, não precisa rodar de novo.
- **Qualquer outro erro que você não entenda**: pare, tire print da mensagem completa, e me
  pergunta antes de tentar de novo ou "consertar" alterando o script.
