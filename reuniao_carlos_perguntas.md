# Reunião com o Carlos — ✅ realizada em 2026-08-08

Roteiro pra essa sessão prática — todas as 9 perguntas abaixo foram respondidas na reunião
(transcrição completa em `reuniao_carlos_paulo.md`). Achados incorporados em `demandas.md`,
`orcamento.md`, `perguntas.md` e no schema (campo `eixo` novo em `atividade`). Fica aqui como
registro histórico das perguntas + respostas.

---

## 🎯 Bloco crítico

### 1. Lista exata das tabelas de ORC que as ATIs mandam

**Resposta (Carlos, na reunião)**: confirmado por eliminação, indo tabela por tabela no admin.
Usadas de verdade: `atividade`, `meta` (nova), `orcamento_atividade`, `orcamento_rubrica`,
`rateio_planejado` (nova, só controle), `funcionario` (ati_orc), `funcionario_custo`,
`planejamento_atividade` (confirmado usado — "eles mandam pra popular o banco"). **Não usadas**:
`indicador` e `indicador_atividade` ("hoje em dia eles não usam" — só a NACAB preencheu uma vez,
em 2023, "não é obrigatório"). `produto`/`produto_atividade`: uso incerto, mantidas no schema "se
alguém quiser usar ainda", baixa prioridade. Resumo do próprio Paulo, confirmado pelo Carlos:
"eles vão ter que mandar... atividade... o funcionário... esse aqui de produto se usarem" — as
outras tabelas "são dependentes", cascata a partir dessas.

### 2. Como a ATI escreve `meta_id` em `atividade`?

**Resposta**: as metas **não são criadas pela ATI** — vêm prontas do plano de trabalho (documento
oficial), a ATI só aloca atividades a metas já definidas. Carlos: "Não existe um mundo em que a
[ATI] vai criar uma meta pra ela nova... as metas já estão definidas, elas estão no plano de
trabalho." Confirma que nosso desenho (`meta.codigo_local` único **por plano**, não global) está
certo — o próprio Carlos levantou a dúvida se a "meta 7" de uma ATI é a mesma "meta 7" de outra, e
a resposta é não necessariamente, exatamente por isso que a chave é composta.
**Pendência real**: `ati_orc.meta` precisa estar **populada antes** da ATI escrever o script de
`atividade` — é a CAMF (Josi, provavelmente) quem cadastra as metas a partir do plano de trabalho,
não a ATI. Falta confirmar o processo exato de quando/como isso acontece.

### 3. Orçamento mensal (`mes`) em vez de semestral (`semestre`)

**Resposta**: **não é problema** — Carlos confirmou que o orçamento que as ATIs montam
internamente **já é mensal** ("O orçamento que eles montaram já é mensal"). A mudança de
`semestre` pra `mes` no banco não exige negociação de processo nenhuma — só formato do script
(12 linhas por rubrica em vez de 2), e o dado de origem já existe do lado deles.

### 4. Catálogos pequenos — como a ATI sabe o ID pra referenciar?

**Resposta, achado importante**: as ATIs **têm um espelho (mirror) do nosso banco de dados**, só
com os dados da própria instituição, e consultam esse espelho antes de montar o script. Carlos:
"Eles tem o nosso banco de dados, com as informações deles só... eles olham lá, eu sei que o
usuário Lucas é 2, eu vou colocar o 2 aqui." Isso **confirma que a correção dos catálogos
(2026-08-07/08) era necessária e correta** — se o espelho deles reflete o banco real, os IDs
precisam bater. Carlos não sabe exatamente quais tabelas/dados esse espelho inclui hoje —
**vira pergunta pra amanhã (reunião com Rodrigo, NACAB)**.

### 5. `indicador.meta` → `meta_valor` — foi proposital?

**Resposta**: **sim, proposital**. Paulo explicou ao vivo: criou a nova tabela `meta` e precisou
de um nome diferente pro campo antigo (que guarda um valor numérico, não uma referência à nova
tabela). Carlos confirmou que não vê problema ("Não, não tem, né?"). **Mantido como
`meta_valor`** — não é mais tratado como possível bug, é decisão definitiva.

---

## Bloco importante

### 6. Bloco de ID pra IBGP e ADAI — decidido ao vivo, diferente da nossa sugestão

**Resposta (decidido na reunião, não é mais sugestão nossa)**: **IBGP = bloco 6, ADAI = bloco 8**
— "Posso pular a IBGP de 6 a 8, e a outra de 8 a 10? [...] Isso é arbitrário, né? A pessoa que cria
ali na hora." **Isso substitui nossa sugestão anterior (bloco 1/3)** — não use mais aquela.
Achado complementar: Carlos descreveu a lógica dos blocos existentes como **ligada à região, não
à ordem de entrada**: "Por que a Aedas ficou com o primeiro? Porque ela é R1 e R2. Por que a NACAB
ficou com a segunda faixa? Porque é R3... O Guaicuy é R4 e R5." Também disse que o intervalo da
NACAB vai "de 2.000.000 até 4.000.000" (dois blocos, não um) — **diferente do que assumimos antes**
(bloco 2 sozinho). Não é urgente resolver essa diferença agora (não estamos usando o bloco 3 pra
nada), mas vale anotar que a lógica de blocos é menos rígida do que documentamos.
Confirmado também: cada novo ciclo **zera a contagem dentro do bloco** — Guaicuy 2025-2027 começa
do zero em `4.000.001`, não continua de onde o ciclo antigo parou.

### 7. Já existe script de orçamento pro ciclo 2025-2027?

**Resposta**: **não, nenhuma ATI mandou ainda** ("Não, não mandaram nada"). Confirma o que já
sabíamos — não existe script real de orçamento em lugar nenhum ainda.

### 8. Passo manual em volta do script

**Resposta**: rodar o script é só isso — sem passo de validação manual antes. **Depois** de rodar,
Carlos atualiza manualmente tabelas do Excel vinculadas ao banco via views ("vou lá no Excel, abro
tabela por tabela e atualizo, só dá aquele comando atualizar"). Isso não muda pra nós agora, mas
quando o banco novo for pra produção, o Carlos (ou quem assumir) vai precisar recriar esse mesmo
vínculo Excel↔banco apontando pro banco novo — ele mesmo notou isso: "a gente vai ter que criar as
mesmas tabelas que a gente tem, mas agora pra esse plano novo."

### 9. Timesheet — `indica_rateio_padrao`

**Resposta**: Paulo confirmou que já tinha resolvido isso numa conversa anterior (provavelmente
com a Josi) — "isso aqui já foi decidido". Consistente com a correção que já aplicamos
(`default=0`, batendo com produção). Significado prático do campo em si não ficou 100% claro na
conversa — não bloqueia nada, fica como curiosidade menor.

---

## 🎯 Achado que não estava no roteiro — o motivo desta reunião ter virado um replanejamento

Durante a conversa, ao explicar a remoção dos 4 booleanos `indica_anexo_*`, o Carlos apontou um
problema real: **"Participação Informada" não é uma categoria única — ela referencia anexos
específicos (1.2, 1.3, 1.3+1.4)**, e a CAMF faz **análise trimestral de orçamento por anexo**,
inclusive dentro de Participação Informada ("a gente olha por anexo também... no participação
informada a gente vai olhar com quais recursos foram gastos... foi pra o anexo 1.2, 1.3 e tal").

Isso significa que **`plano.tipo_plano` (3 valores) não é granular o suficiente**. Resolvido:
implementado `ati_orc.atividade.eixo`, campo único (não 4 booleanos — mantém a correção original)
com os 7 valores da Nota Técnica 001/2024 (Anexo I.1, I.2, I.3, I.3 e I.4, Gestão, Participação
Informada, PCT), opcional. Ver `demandas.md` pro detalhe completo da decisão.

## Requisitos novos pra Fase 2 (portal de upload), do feedback do Carlos sobre o protótipo

- **ATIs antigas (Guaicuy, NACAB)**: manter o caminho de script SQL como está — "não tem nenhum
  problema eles fazendo do jeito que eles fazem hoje". Não forçar migração.
- **ATIs novas (IBGP principalmente, tem menos estrutura de TI que a ADAI)**: o portal
  self-service (formulário) é "o caminho ideal".
- **Validação em tempo real obrigatória**: erro tem que aparecer pra pessoa na hora (ex.: pop-up),
  não falhar silenciosamente.
- **Fluxo de correção precisa existir, mas restrito**: cenário real — ATI erra um valor (R$800
  virou R$8000 por erro material), ou a CAMF cruza com o relatório mensal da Ernst & Young
  (auditoria) e acha divergência, pede correção. Hoje isso é resolvido com um novo script. No
  portal nunca, seria: permitir editar só alguns campos (descrição, fornecedor, valor, rubrica),
  **nunca a data de pagamento/competência** (trava ligada ao prazo mensal de envio, dia 25 do mês
  seguinte) — pra não virar uma porta de reescrever histórico livremente.

## Próximo passo real: reunião amanhã (2026-08-09), 9h, com Rodrigo (NACAB)

Carlos vai articular — primeira validação com uma ATI de verdade, não só com ele. Rodrigo foi
escolhido por ser mais solícito ("acho que o Rodrigo é mais fácil de conversar") — Carlos avisa
que outras ATIs (especialmente Guaicuy) costumam vir "na defensiva". Pauta sugerida: confirmar o
que o espelho do banco da ATI contém (pergunta 4 acima), e validar a lista de tabelas ORC (pergunta
1) do ponto de vista de quem realmente escreve o script.
