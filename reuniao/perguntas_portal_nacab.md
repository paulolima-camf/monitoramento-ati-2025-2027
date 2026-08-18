# Perguntas pra reunião com o Rodrigo (NACAB) — validação do portal

> Complementa [`perguntas.md`](perguntas.md) (que tem as perguntas mais gerais de processo/schema,
> seção "Pro Rodrigo"). Este arquivo é específico pra demonstração do portal — login real,
> CRUD e upload de CSV/script — construído pra essa reunião. Ver `demandas.md` (seção "🎯 Próximos
> passos — entrega de ORC") e `system_design.md` (seção "Controle de acesso por ATI") pro detalhe
> técnico de como foi implementado.

## Roteiro da demonstração

1. Mostrar o `ati_orc` da NACAB já populado (planos, metas, atividades, orçamento por rubrica) —
   dados extraídos dos dois planos de trabalho oficiais (Anexo I.1 + Remanescente Acordo).
2. Login real do Rodrigo no portal (`/portal/`), mostrando que ele só vê dado da própria
   instituição.
3. Tela "RH & financeiro" — abas com as 6 tabelas que a NACAB manda por script hoje.
4. Tela "Enviar planilha ou script" — escolher uma tabela, baixar o exemplo, mostrar o
   preenchimento manual e o upload (CSV e SQL).

## Perguntas

### P1. Os dados de `ati_orc` que populamos batem com a realidade?

**Contexto**: populamos `meta`, `atividade` e orçamento por rubrica a partir da leitura dos PDFs
dos planos de trabalho (Anexo I.1 e Remanescente Acordo) — extração automática de um texto de PDF
bagunçado, então tem margem de erro. Duas pendências que já sabemos: (a) o vínculo entre cada
atividade e a meta específica dela não estava explícito no documento, então toda atividade ficou
ligada a uma meta "placeholder" até confirmar; (b) a categorização de cada atividade
(`categoria_atividade`/`atividade_padrao`) foi uma aproximação nossa por leitura de conteúdo, não
validada.

**Pergunta**: as 33 atividades e as 24 metas fazem sentido? Dá pra vincular cada atividade à meta
certa ao vivo, ou fica de tarefa de casa pra próxima conversa?

**Resposta**:

### P2. O formato de CSV que preparamos é utilizável de verdade pra vocês?

**Contexto**: pra cada uma das 6 tabelas (Fornecedor, Funcionário, Cargo, Pagamento, Timesheet,
Lançamento) tem um exemplo de CSV pra baixar, com cabeçalho igual ao nome das colunas do banco
(`funcionario_id`, `ano`, `mes` etc.) — não precisa incluir a instituição, isso é preenchido
automático pelo login.

**Pergunta**: esse formato de cabeçalho faz sentido pra quem só usa Excel/Google Sheets? Vocês
prefeririam nomes de coluna mais "amigáveis" (ex.: "Funcionário" em vez de `funcionario_id`) em
vez do nome técnico da coluna do banco?

**Resposta**:

### P3. O script SQL de exemplo bate com o formato que vocês realmente geram?

**Contexto**: o upload de script SQL só aceita `INSERT INTO tabela (colunas) VALUES (...);` — sem
`ON DUPLICATE KEY UPDATE`, sem `DELETE` antes do insert (padrão que vimos nalgum script real de
outra ATI, usado pra corrigir um mês já enviado). Hoje o sistema rejeita os dois.

**Pergunta**: a NACAB usa algum desses dois padrões (upsert com `ON DUPLICATE KEY UPDATE`,
`DELETE` de correção antes de reenviar um mês)? Se usa, isso vira prioridade pra ajustar antes do
portal virar o caminho principal — hoje só aceitamos INSERT puro, de propósito, por segurança.

**Resposta**:

### P4. A separação de telas faz sentido — "RH & financeiro" com abas, "Enviar dados" à parte?

**Contexto**: organizamos o portal em duas frentes: preencher direto pela tela (uma aba por
tabela, em "RH & financeiro") ou mandar em lote (CSV/script, em "Enviar planilha ou script").

**Pergunta**: essa divisão faz sentido pro jeito que vocês trabalham? Tem alguma tabela que vocês
preenchem uma linha de cada vez (faz mais sentido a tela) e outra que é sempre lote (faz mais
sentido o upload)?

**Resposta**:

### P5. Falta alguma tabela nessas 6, ou sobra alguma?

**Contexto**: a lista (Fornecedor, Funcionário, Funcionário-Cargo, Funcionário-Pagamento,
Timesheet, Lançamento) veio da Decisão 4 (`demandas.md`) — as tabelas que já validamos com script
real do Guaicuy. Não inclui `conta_bancaria` (a CAMF cadastra direto, baixo volume) nem
`funcionario_pagamento_detalhe` (achado incerto).

**Pergunta**: bate com o que a NACAB de fato manda? Falta alguma coisa que vocês mandam
regularmente e a gente não incluiu?

**Resposta**:

### P6. Sobre os blocos de ID (2.000.001-2.999.999 pra NACAB) — ainda é assim?

**Contexto**: confirmamos direto no banco espelho de produção que a NACAB usa só o bloco 2, sem
sobreposição com outra ATI. O portal aceita `id` explícito no script/CSV (pra manter esse padrão)
e rejeita se o ID já existir — nunca sobrescreve por upload.

**Pergunta**: continua sendo esse o processo de vocês pra decidir o próximo ID (consultar o
espelho, ou tem outra lógica)? Faz sentido a regra de "nunca sobrescreve, se o ID já existe dá
erro" — ou tem caso legítimo de corrigir uma linha reenviando com o mesmo ID?

**Resposta**:

## Achados desta reunião (preencher depois)

-
