# Explicação — pra você entender de verdade o que foi feito

Esse arquivo é diferente do `apresentacao.md` (que é o discurso pro seu superior) e do
`perguntas.md` (que é o roteiro pra conduzir a reunião). Este aqui é só pra você — sem
simplificar demais, mas explicando cada termo técnico que aparece, pra você conseguir responder
perguntas na reunião sem depender de decorar frase.

## O que é, no fundo, esse projeto

Um sistema de banco de dados guarda informação em **tabelas** (parecido com abas de uma
planilha — cada tabela tem colunas fixas e várias linhas de dado). O Django (a ferramenta que
esse projeto usa) deixa você descrever essas tabelas em código Python (os arquivos `models.py`)
e ele mesmo gera o SQL pra criar/alterar as tabelas de verdade no banco MySQL.

**O schema** é justamente essa estrutura — quais tabelas existem, quais colunas cada uma tem,
como elas se conectam entre si. Reformular o schema significa mudar essa estrutura, não os
dados que já existem nela.

## Por que reformular em vez de só ajustar o banco atual

O banco que já existe (o projeto `monitoramento-ati`, que agora é só referência) tinha alguns
problemas de estrutura que o próprio time técnico da CAMF (o João) já tinha identificado — o
mais claro é que o "tipo de plano" (Anexo I.1, Anexo I.2 etc.) virou **4 colunas separadas de
sim/não** em vez de **1 coluna só dizendo qual é o tipo**. Isso deixa fácil ter dado
contraditório (ex.: duas colunas marcadas "sim" ao mesmo tempo, o que não devia ser possível) e
difícil de consultar.

Em vez de tentar consertar isso em cima do banco antigo (arriscado, porque pode quebrar coisa que
já funciona em produção), construímos um projeto novo do zero, com a estrutura corrigida — mas
reaproveitando tudo que já funcionava bem, sem reinventar o que não precisava mudar.

## O que é uma "migration"

Toda vez que uma tabela precisa mudar (criar, adicionar coluna, etc.), o Django gera um arquivo
de "migration" — é tipo uma receita: "crie a tabela X com essas colunas" ou "adicione a coluna Y
na tabela Z". Rodar `manage.py migrate` executa essas receitas no banco de verdade, na ordem
certa. O banco guarda um histórico de quais migrations já rodaram, pra nunca rodar a mesma duas
vezes.

**Por que isso importa pra reunião**: quando eu digo "rodamos as migrations e criamos o banco do
zero", isso significa literalmente "geramos e executamos essas receitas", criando todas as 67
tabelas do sistema novo, vazias, prontas pra receber dado.

## O que significa "rodar um script SQL de uma ATI"

Hoje, quando uma ATI (tipo o Guaicuy) quer atualizar dado no banco (novos funcionários, folha de
pagamento do mês, timesheet), ela não usa uma tela — ela manda um arquivo de texto com comandos
SQL (tipo `INSERT INTO tabela (coluna1, coluna2) VALUES (valor1, valor2)`), e o Carlos roda esse
arquivo direto no banco de produção usando uma ferramenta chamada DBeaver.

**O teste que fizemos**: pegamos scripts reais que o Guaicuy já mandou (e que já rodaram em
produção, funcionando) e tentamos rodar eles contra o banco **novo**. A pergunta era: será que a
estrutura nova aceita o mesmo formato de arquivo que a ATI já manda hoje, ou vai precisar pedir
pra elas mudarem como escrevem? **Resposta: aceita, quase sem mudança nenhuma** — só trocamos o
nome do banco no topo do arquivo.

## Os dois problemas técnicos que achamos (e por que importam)

### 1. Coluna "esquecia" o valor padrão

Algumas colunas têm um valor padrão — por exemplo, "é dispêndio" (uma pergunta de sim/não sobre
um lançamento financeiro) tem padrão "sim", porque a maioria dos lançamentos são dispêndio.
Quando a ATI manda um script que **não menciona** essa coluna (confiando que o banco vai usar o
padrão sozinho), isso só funciona se o banco realmente "souber" qual é o padrão.

Descobri que o jeito como eu tinha configurado essas colunas fazia o Django "saber" o padrão só
por dentro do próprio programa Python — mas a coluna, de fato, dentro do MySQL, não tinha
nenhum padrão gravado. Então quando um script real da ATI omitia essa coluna (prática comum),
o banco reclamava "não sei que valor botar aqui" e recusava o script inteiro.

**Corrigi isso em 66 colunas** — agora o valor padrão está gravado de verdade dentro do MySQL,
igual já acontecia no banco antigo (foi assim que descobri o problema: comparei as duas
colunas, uma tinha o padrão gravado, a outra não).

**Por que isso é importante de mencionar na reunião**: se eu não tivesse achado isso, o banco
pareceria pronto (nenhum erro nos meus próprios testes), mas quebraria na primeira vez que
alguém tentasse rodar um script real da forma como as ATIs realmente escrevem — um bug
silencioso, do tipo que só aparece na hora errada.

### 2. Cada ATI usa sua própria "faixa" de números de identificação

Toda linha de uma tabela tem um número único (o "ID"). Normalmente, o banco distribui esses
números sozinho, em ordem (1, 2, 3...). Mas descobri que o Carlos (ou a própria ATI) escolhe os
números manualmente pro Guaicuy — sempre entre 4.000.000 e 4.999.999, usado em várias tabelas
diferentes (funcionário, lançamento, atividade — cada uma pega uma faixinha livre dentro desse
intervalo grande).

Isso é uma convenção que só faz sentido se alguém souber quais faixas já estão "reservadas" pra
cada ATI, pra nunca duas ATIs usarem o mesmo número sem querer. **Não sei se isso está escrito
em algum lugar ou só na cabeça do Carlos** — é uma das perguntas mais importantes do
`perguntas.md` (C1), porque se for só na cabeça dele, precisamos capturar isso antes dele sair.

## O que realmente já está provado, e o que ainda não está

Pra você não prometer mais do que temos:

**Já provado**:
- A estrutura nova aceita os scripts reais que uma ATI (Guaicuy) já manda hoje, quase sem
  mudança.
- As 6 tabelas do fluxo financeiro/RH (fornecedor, funcionário, cargo, pagamento, timesheet,
  lançamento) funcionam.

**Ainda não provado** (e importante ser honesto sobre isso na reunião):
- Não testamos com dado real do **ciclo 2025-2027** ainda (só um exemplo que eu montei, imitando
  o formato real) — porque nenhuma ATI ainda cadastrou nada formalmente sob o ciclo novo.
- Não testamos as outras dezenas de tabelas do sistema (orçamento, indicador, produto, eventos
  etc.) — só as 6 que vieram no lote de scripts que você conseguiu.
- Não sabemos ainda como funciona todo o processo em volta do script (o que o Carlos confere
  antes/depois de rodar) — só testamos o "rodar o SQL em si".
- Nada disso está em produção. É tudo local, no seu computador.

## Como usar isso na reunião

A ideia não é "vender" que está tudo pronto — é mostrar um resultado concreto e honesto, e usar
a experiência da Josi e do Carlos pra descobrir o que ainda falta antes de ir pra produção. As
perguntas do `perguntas.md` são exatamente isso: pontos onde vocês (time CAMF) sabem mais do que
eu sobre o processo real, e eu preciso dessas respostas pra continuar certo.
