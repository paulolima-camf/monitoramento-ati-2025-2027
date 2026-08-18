# Perguntas pra reunião com Josi, Carlos e as ATIs — validação do banco novo

Guia pra te ajudar a conduzir a reunião. Dividido por quem provavelmente sabe responder (Rodrigo/
ATIs = como o script é escrito de verdade, na ponta; Josi = regras de negócio/plano de trabalho;
Carlos = processo operacional/scripts, já respondido em 2026-08-08) — mas não precisa seguir à
risca, pergunta pra quem estiver lá. Anota a resposta no campo **Resposta** de cada uma; depois eu
incorporo tudo em `CLAUDE.md`/`demandas.md`.

**Sugestão de ordem**: comece pelas perguntas do Rodrigo (reunião de amanhã, 2026-08-09 9h — é a
mais urgente agora) e só depois vá pras da Josi (menos urgentes, mas importantes pra validar se o
schema faz sentido). O bloco do Carlos já foi todo respondido — ver
[`resultado_reuniao_carlos.md`](resultado_reuniao_carlos.md).

---

## Pro Rodrigo (NACAB) — reunião 2026-08-09, 9h [🎯 mais urgente]

Primeira validação com quem de fato escreve o script numa ATI — o Carlos roda o script pra CAMF,
mas não é ele quem monta. Contexto completo em `resultado_reuniao_carlos.md`.

### R1. ✅ Já sabemos a resposta — não é mais pergunta, é um aviso + oferta pro Rodrigo

**Contexto**: o Carlos revelou que cada ATI mantém uma cópia (espelho) do banco de dados da CAMF,
só com os dados da própria instituição, consultada antes de montar um script (ex.:
`rubrica_padrao_id=7`). O usuário já sabe a resposta completa (2026-08-09): as ATIs baixaram um
dump **uma vez, no início**, e **nunca atualizam** — não é sincronização automática nem periódica,
é uma cópia estática, cada vez mais desatualizada.

**O que fazer na reunião, em vez de perguntar**: explicar essa situação pro Rodrigo (o espelho dele
está parado desde que foi baixado) e **oferecer a oportunidade de espelhar o banco novo** assim que
as tabelas de ORC estiverem populadas pela CAMF — sem precisar esperar script nenhum da NACAB.

**Resposta**: confirmado pelo usuário, não depende do Rodrigo.

### R2. A lista de tabelas de orçamento bate com o que vocês realmente mandam?

**Contexto**: confirmamos com o Carlos que as tabelas de orçamento usadas de verdade são
`atividade`, `meta`, `orcamento_atividade`, `orcamento_rubrica`, `rateio_planejado`,
`funcionario`, `funcionario_custo`, `planejamento_atividade` — e que `indicador`/
`indicador_atividade` não são usadas (só a NACAB preencheu uma vez, em 2023).

**Pergunta simplificada**: Do seu lado, escrevendo o script, essa lista bate? Falta alguma tabela
que vocês mandam e a gente não sabe? Sobre `indicador_atividade` especificamente — foi vocês que
preencheram em 2023, lembra por quê? Ainda faz sentido, ou pode ficar de fora mesmo?

**Resposta**:

### R3. A NACAB já tem algum rascunho de script de orçamento pro ciclo 2025-2027?

**Contexto**: o Carlos confirmou que nenhuma ATI mandou ainda um script real de orçamento
(`atividade`/`meta`/`orcamento_atividade`/`orcamento_rubrica`) pro ciclo novo — só temos exemplos
que nós mesmos montamos.

**Pergunta simplificada**: Vocês já têm algo montado, mesmo que rascunho ou incompleto? Se tiver,
seria muito útil testar contra o banco novo agora, antes de qualquer coisa ir pra produção.

**Resposta**:

### R4. Como vocês decidem hoje a qual anexo uma atividade de Participação Informada se refere?

**Contexto**: implementamos um campo novo (`atividade.eixo`) depois que o Carlos explicou que
atividades de Participação Informada podem se referir a um anexo específico (1.2, 1.3, 1.3+1.4).
Usamos um catálogo de 7 valores (Anexo I.1, I.2, I.3, I.3 e I.4, Gestão, Participação Informada,
PCT) de uma Nota Técnica — mas não confirmamos com quem escreve o script de verdade.

**Pergunta simplificada**: Na prática, quando vocês registram uma atividade de Participação
Informada, vocês já sabem/anotam a qual anexo específico ela se refere? Esse catálogo de 7
valores faz sentido pro que vocês usam, ou falta/sobra alguma coisa?

**Resposta**:

### R5. ✅ Resolvida — Faixa de ID da NACAB é só o bloco 2

**Contexto**: o Carlos descreveu o intervalo da NACAB como "de 2.000.000 até 4.000.000" (dois
blocos), mas os dados reais que vimos só usavam o bloco 2 (2.000.001-2.999.999).

**Confirmado em 2026-08-09**, direto no banco espelho de produção restaurado localmente (cruzando
bloco de ID com `instituicao_id` nas tabelas `ati_acomp_fornecedor` e `ati_orc_funcionario`): a
NACAB usa **só o bloco 2**, nenhum dado no bloco 3. O bloco 3 está livre. Não precisa mais
perguntar pro Rodrigo — só avisar, se for útil, que os blocos 5, 6, 7, 8, 9+ também estão livres.

**Resposta**:

### R6. O que mais incomoda no processo atual de mandar script pra CAMF?

**Contexto**: estamos desenhando uma Fase 2 (portal de upload self-service) pensada
principalmente pras ATIs novas (IBGP), mas o Carlos sugeriu que ATIs como a NACAB, que já têm
processo rodando, devem continuar podendo mandar script.

**Pergunta simplificada**: Existe algum ponto de atrito real no processo de hoje que vocês
gostariam que fosse resolvido (mesmo continuando com script)? E se a gente mostrasse um portal
alternativo (temos um protótipo), faria sentido pra vocês usarem, ou preferem continuar como
está?

**Resposta**:

---

## Pro Carlos (✅ respondido em 2026-08-08 — ver `resultado_reuniao_carlos.md`)

### C1. Como você decide a faixa de ID de cada ATI?

**Contexto**: reparamos que os scripts do Guaicuy usam IDs na faixa 4.000.000-4.999.999,
espalhados por várias tabelas (funcionário, atividade, fornecedor, lançamento). Isso parece uma
convenção deliberada, não acidente.

**Pergunta simplificada**: Existe uma tabela/planilha em algum lugar com a faixa de ID de cada
ATI (Guaicuy = 4M, NACAB = ?, Aedas = ?...)? Como você decide a próxima faixa livre quando uma
ATI nova entra (ex.: IBGP, ADAI)? Isso precisa continuar existindo do jeito que é, ou dá pra
simplificar (ex.: deixar o banco gerar o ID sozinho, e a ATI só referenciar por outro campo)?

**Por que isso importa pro banco novo**: se esse controle só existe na sua cabeça, preciso
capturar antes de você sair — senão ninguém mais sabe qual faixa é livre pra próxima ATI.

**Status**: **Parcialmente resolvida (2026-08-07)** — confirmamos que a regra existe de verdade
(não é imaginação nossa) e está embutida nos IDs reais de produção: cada ATI usa um bloco de
milhão inteiro (Aedas sem bloco, NACAB = bloco 2, Guaicuy = bloco 4), consistente em 5 tabelas
diferentes (atividade, fornecedor, funcionário, lançamento, timesheet). Detalhe completo em
`CLAUDE.md`. **Ainda falta perguntar pro Carlos**: qual bloco (se algum) já foi reservado pra
IBGP e ADAI (ATIs novas — não tem dado delas em produção pra gente derivar sozinho), e se existe
algum registro formal em algum lugar (planilha, documento) além do próprio padrão nos dados, ou
se é só na cabeça dele mesmo.

**Sugestão nossa pra levar pronta na conversa (2026-08-07)**: os blocos usados hoje são 2
(NACAB) e 4 (Guaicuy) — não existe fórmula ligando o bloco ao `instituicao_id` (Guaicuy tem
`id=2` mas bloco 4; NACAB tem `id=3` mas bloco 2), então não dá pra derivar os blocos livres por
lógica, só por eliminação. Os blocos 1, 3, 5, 6... nunca apareceram em nenhuma tabela real
consultada (inclusive o bloco 1: os IDs da Aedas, apesar de não seguirem o padrão de bloco,
nunca passam de ~1 milhão em nenhuma tabela — `fornecedor` chega a 999.999 mas não ultrapassa).
**Sugestão**: IBGP = bloco 1 (1.000.001–1.999.999), ADAI = bloco 3 (3.000.001–3.999.999) — os
dois blocos livres mais baixos, sem qualquer risco de colisão com dado real existente. Ainda
assim, **confirmar com o Carlos antes de usar de verdade** — ele pode ter outro critério em
mente que a gente não tem visibilidade (ex.: ordem de entrada da ATI no sistema, alguma
convenção documentada em outro lugar).

**✅ RESOLVIDA na reunião (2026-08-08, ver `reuniao_carlos_paulo.md`)**, depois **revista e corrigida
pelo usuário em 2026-08-09** com dado real. Carlos tinha decidido ao vivo, na hora: bloco 6 (IBGP),
bloco 8 (ADAI) — mas também descreveu a regra existente como "a região de cada ATI" ("Por que a
Aedas ficou com o primeiro? Porque ela é R1 e R2. Por que a NACAB ficou com a segunda faixa? Porque
é R3... o Guaicuy é R4 e R5") e disse de cabeça que a NACAB usaria dois blocos ("de 2.000.000 até
4.000.000").

O usuário pediu pra verificar direto no banco espelho de produção (restaurado localmente, conectado
no DBeaver) em vez de confiar na memória do Carlos. Cruzando bloco de ID com `instituicao_id` nas
tabelas `ati_acomp_fornecedor` e `ati_orc_funcionario`, confirmado:

| Instituição | `instituicao_id` | Bloco real | Região |
|---|---|---|---|
| Aedas | 1 | bloco 0 (< 1.000.000) | R1/R2 (antiga) |
| NACAB | 3 | bloco 2 — **só esse bloco**, nada no 3 | R3 |
| Guaicuy | 2 | bloco 4 | R4/R5 |

Ou seja: a NACAB usa só um bloco (a memória do Carlos estava errada nesse detalhe), e a regra
"bloco = região" não bate com o histórico real (NACAB é R3 mas está no bloco 2 — não dá pra corrigir
isso sem migrar dado real, custo alto sem ganho). **Decisão final, aplicando a regra região=bloco só
onde não colide**:
- **IBGP = bloco 1** — Região 1, sem conflito (bloco 1 livre).
- **ADAI = bloco 5** — Região 2 colidiria com o bloco 2 da NACAB (dado real), então usamos o próximo
  bloco livre depois do 4 (Guaicuy). Decisão confirmada pelo usuário.

Confirmado também (isso não mudou): cada novo ciclo zera a contagem dentro do bloco (Guaicuy
2025-2027 começa em `4.000.001`, não continua de onde o ciclo antigo parou).

**Resposta final**: bloco 1 (IBGP), bloco 5 (ADAI) — substitui a sugestão original do Carlos
(bloco 6/8), corrigida com dado real em 2026-08-09.

### C2. Que outras tabelas/scripts você recebe regularmente, além das 6 que testamos? [🎯 MAIS URGENTE — confirmar terça]

**Contexto**: testamos `fornecedor`, `funcionário`, `funcionário_cargo`, `funcionário_pagamento`,
`timesheet`, `lançamento` — vieram de um lote que o Guaicuy mandou. Mas o banco tem dezenas de
outras tabelas (orçamento, atividade, conta bancária, indicador, produto...).

**Pergunta simplificada**: Dessas outras tabelas, quais as ATIs realmente mandam script pra você
rodar, com que frequência, e quais praticamente nunca usam? (isso ajuda a priorizar o que testar
a seguir, em vez de eu adivinhar)

**Status**: **✅ Resolvida (reunião de 2026-08-08)** — indo tabela por tabela no admin com o
Carlos. Confirmado **usadas de verdade**: `atividade`, `meta` (nova), `orcamento_atividade`,
`orcamento_rubrica`, `rateio_planejado` (nova, só controle), `funcionario` (ati_orc),
`funcionario_custo`, `planejamento_atividade` (achado novo — não estava na nossa lista de
candidatas, mas Carlos confirmou que é enviada pra popular o banco). **Confirmado não usadas**:
`indicador`, `indicador_atividade` ("hoje em dia eles não usam" — só a NACAB preencheu uma vez, em
2023, "não é obrigatório"). `produto`/`produto_atividade`: uso incerto, mantidas no schema por
segurança, baixa prioridade. Detalhe completo em `reuniao_carlos_perguntas.md`.

**Resposta**: atividade, meta, orcamento_atividade, orcamento_rubrica, rateio_planejado,
funcionario, funcionario_custo, planejamento_atividade — confirmado por Carlos em 2026-08-08.

### C3. Alguma ATI já tem (ou está preparando) um script pro ciclo 2025-2027 — atividade, orçamento, conta bancária?

**Contexto**: os scripts reais que testamos são do ciclo 2023-2025 (plano antigo). Simulamos um
exemplo equivalente pro ciclo novo, mas seria muito melhor validar com um script real, se existir.

**Pergunta simplificada**: Alguma ATI já mandou (ou sinalizou que vai mandar em breve) o primeiro
script de atividade/orçamento já sob o Anexo I.1 ou Participação Informada do ciclo 2025-2027?

**Status**: **✅ Resolvida (2026-08-08)** — não, nenhuma ATI mandou ainda ("Não, não mandaram
nada"). Confirma que não existe script real de orçamento em lugar nenhum ainda — segue sendo o
próximo teste real a fazer, assim que existir.

**Resposta**: não, nenhuma ATI mandou script de orçamento do ciclo novo ainda.

### C4. Existe algum passo manual que você faz antes/depois de rodar o script, que não está no SQL?

**Contexto**: queremos saber se "rodar o script" é literalmente só isso, ou se tem verificação
manual, ajuste, comunicação com a ATI, etc. em volta.

**Pergunta simplificada**: Quando um script chega, o que você faz antes de rodar (confere algo?
pede ajuste pra ATI?) e depois de rodar (confirma no admin? avisa alguém?)? Tem algum checklist,
mesmo informal?

**Status**: **✅ Resolvida (2026-08-08)** — rodar o script é só isso, sem verificação manual antes.
Depois de rodar, Carlos atualiza manualmente tabelas do Excel vinculadas ao banco (via views) —
"vou lá no Excel, abro tabela por tabela e atualizo, só dá aquele comando atualizar". Quando o
banco novo for pra produção, esse vínculo Excel↔banco precisa ser recriado apontando pro banco
novo — o próprio Carlos notou isso ("a gente vai ter que criar as mesmas tabelas que a gente tem,
mas agora pra esse plano novo").

**Resposta**:
Vincular tabelas de exceL

---

## Pra Josi

### J1. O schema novo faz sentido pra você?

**Contexto**: mudamos `tipo_plano` (Anexo I.1/Participação Informada/Processo) de booleano pra
campo único, criamos `meta` com FK obrigatória em `atividade`, `rateio_planejado`, orçamento
mensal, `finalidade` de conta bancária, `avaliacao_desempenho_ati`. Já é o que você via nos
`/grill-me` anteriores, mas vale confirmar com a estrutura de verdade na tela.

**Pergunta simplificada**: Olhando o admin com dado de exemplo (roteiro no `apresentacao.md`),
alguma dessas tabelas/campos não bate com o que você esperava, ou falta algo óbvio?

**Status**: Pendente.

**Resposta**:

### J3. [Carregado do `reuniões/perguntas.md` do repo antigo] Rateio da NACAB — qual percentual usar?

**Contexto**: NACAB tinha rateio aprovado 63%/20%/17% (Anexo I.1/Participação Informada/Processo)
mas está praticando ~76%/24% sem autorização formal, segundo a CAMF — disputa em aberto, sem
decisão das Instituições de Justiça ainda.

**Pergunta simplificada**: Pro rateio da NACAB no banco novo, uso o percentual original aprovado
ou o que estão praticando agora, já que a disputa não foi resolvida?

**Status**: Pendente — não bloqueia o schema (comporta qualquer valor), mas precisa de resposta
antes de cadastrar o dado real da NACAB.

**Resposta**:

### J4. [Carregado do repo antigo] "Plano do Processo" existe pras 4 ATIs, ou só pras 2 mais antigas?

**Contexto**: confirmamos que NACAB e Guaicuy (vêm do Termo Aditivo 2023) têm um "Plano do
Processo" à parte. Não confirmamos se IBGP e ADAI (Termo de Compromisso novo, 2026) também têm.

**Pergunta simplificada**: IBGP e ADAI também têm "Plano do Processo", ou isso é só das ATIs mais
antigas?

**Status**: Pendente.

**Resposta**:

### J5. A fórmula de nota final tem uma divisão (÷2 ou ÷3) que não bate com o sistema do João?

**Contexto**: [Carregado do repo antigo] no "Modelo de Avaliação e Orientações" (R3/4/5), os
Quadros 7/8 parecem sugerir uma divisão adicional na fórmula que não aparece no sistema do João —
pode ser erro de extração do PDF, não necessariamente erro real.

**Pergunta simplificada**: No cálculo final da nota de uma meta, os pesos de prazo/qualidade/
quantidade somam 100% direto, ou tem alguma divisão adicional?

**Status**: Pendente — não bloqueia Fase 1 (é Fase 4, monitoramento de metas), mas boa
oportunidade de perguntar já que ela estará na sala. **Atualização (2026-08-07)**: implementamos
o schema real de monitoramento com base no sistema do João (`monitoramento.md`) e achamos 2
inconsistências reais na fonte dele mesmo (meta '14' e '18' do grupo PADRAO, sobre serem ou não
quantitativas) — vale perguntar sobre isso também, pode ser a mesma raiz da dúvida do J5.

**Resposta**:

### J6. Estrutura de governança paralela — quantos níveis tem o Anexo I.1?

**Contexto**: `demandas.md` (baseado nos planos de trabalho lidos) descreve a governança do
Anexo I.1 como `conselho`/`setor` com 2 níveis (local, regional). Mas o resumo em `CLAUDE.md`
(baseado em outra leitura/reunião) fala em 4 níveis (Local, Regional, Inter-regional, Assembleia
Geral). Não temos o regimento oficial lido linha a linha pra decidir com segurança — por isso
esse pedaço do schema (conselho/setor/conselheiro do Anexo I.1, comissão/instância da
Participação Informada) ainda não foi implementado (ver `demandas.md`, Decisão 2, item 1).

**Pergunta simplificada**: A estrutura de governança do Anexo I.1 tem 2 níveis (local, regional)
ou 4 (Local, Regional, Inter-regional, Assembleia Geral)? Existe um regimento/documento único que
descreve isso formalmente, ou precisamos montar a partir de vários ofícios?

**Status**: Pendente — não bloqueia Fase 1. Fazer com a Josi (ou a Bárbara, se fizer mais sentido
institucionalmente) quando surgir oportunidade — não é assunto pra levar pro Carlos.

**Resposta**:

---

## Pergunta pros dois juntos

### G1. Esse resultado é suficiente pra vocês autorizarem seguir pro próximo passo (produção)?

**Contexto**: é a pergunta mais importante da reunião. Tudo o mais é detalhe.

**Pergunta simplificada**: Com o que viram hoje — schema novo, scripts reais rodando sem edição,
exemplo do ciclo 2025-2027 funcionando — dá pra seguir pra criar o banco em produção e migrar a
conexão de vocês pra lá, ou tem algo que precisa resolver antes?

**Status**: **Respondida indiretamente (reunião de 2026-08-07)** — a resposta não foi um "sim,
pode ir pra produção" nem um "não" — foi uma correção de escopo: primeiro precisa validar
**orçamento** de verdade (ver C2), que é o que falta. Produção continua não autorizada até isso
fechar.

**Resposta**:

---

## Transcrição da reunião

_(cole aqui a transcrição completa, se for gravar — pode colar bruta, sem formatar)_
