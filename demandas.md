# Demandas — ciclo 2025-2027

> **Painel do workspace (2026-08-12)**: existe agora um nível acima deste documento —
> `..\demandas.md` (o que está aberto em todas as frentes, incluindo as que não são deste projeto)
> e `..\CLAUDE.md` (mapa dos 4 projetos, glossário, regras de ouro). Este arquivo continua sendo
> **a fonte da verdade técnica** deste projeto; o painel da raiz só organiza a prioridade entre
> frentes. Os itens 1-23 do checklist da Fase 1, todos concluídos, foram arquivados em
> [`HISTORICO_FASE1.md`](HISTORICO_FASE1.md).

---

## ✅ Estado em 2026-08-18 — o plano de execução da raiz rodou inteiro

O bloco "PLANO DE EXECUÇÃO" de [`..\demandas.md`](../demandas.md) foi executado do início ao fim.
Branch `plano-execucao-18-08` (sem push). O que mudou **neste projeto**:

| Área | Mudança |
|---|---|
| **Documentos** | `gerar_docx_ati` / `gerar_pdf_ati` / `_dicionario_tabelas.py` reescritos para falar **à ATI**, não sobre a CAMF. Contagem de tabelas agora **calculada**: 55 (`ati_camf` 24 + `ati_orc` 14 + `ati_acomp` 17). App `camf` fora do apêndice. Nome do arquivo virou `Banco_Dados_2025-2027_...` |
| **Portal** | 13 tabelas (as 7 de `ati_orc` novas), upload `.xlsx`, e a **grade tipo planilha** (`portal/grade.py` + `t/<slug>/grade/`). Detalhe em [`explicação/portal-fase2.md`](explicação/portal-fase2.md) |
| **Cadastro** | `cadastrar_atis_2025_2027` (idempotente): Guaicuy 2, IBGP 4, ADAI 5 com os ids de produção + 6 planos (ids 6–11). Proveniência dos valores em [`explicação/planos-2025-2027-valores.md`](explicação/planos-2025-2027-valores.md) |
| **Exemplo de envio** | `gerar_exemplo_orc_ati` renderiza o `exemplo_orc.sql` por ATI a partir de `exemplo_envio/exemplo_orc_modelo.sql`, lendo os ids do banco |

**Verificado**: `check` limpo, `makemigrations --check` sem pendência, 155 telas do admin em 200
(a única fora é o `LogEntry`, que o Django proíbe criar à mão), 97 rotas do portal em 200/302, e o
critério de aceite da Fase 2 exercitado com o login `nacab` — 24 linhas de orçamento pela tela,
somas conferindo, e a grade rejeitando plano de outra ATI.

### 19/08 — o dump deixou de poder apagar o banco da ATI

Pedido do Paulo, olhando o arquivo do ADAI: **quem recebe o dump não necessariamente sabe SQL**, e
um `DROP` no meio de um script de 400 KB apaga o trabalho da ATI sem aviso.

O que o arquivo tinha: **1 `DROP DATABASE` + 76 `DROP TABLE`**. Restaurar por cima de um banco em
que a ATI já tivesse trabalhado apagava tudo, silenciosamente.

| Antes | Agora |
|---|---|
| `DROP DATABASE IF EXISTS` | *(removido)* |
| `CREATE DATABASE` | `CREATE DATABASE IF NOT EXISTS` |
| `DROP TABLE IF EXISTS` × 76 | *(removidos — `mysqldump --skip-add-drop-table`)* |
| `CREATE TABLE` × 76 | `CREATE TABLE IF NOT EXISTS` (pós-processado; o `mysqldump` não tem essa opção) |
| `INSERT INTO` | `INSERT IGNORE INTO` (`--insert-ignore`) |

**Por que o `INSERT IGNORE` entrou junto**: sem ele, o `IF NOT EXISTS` fica incoerente — rodar o
arquivo de novo criaria nada e abortaria no primeiro catálogo com *duplicate key*. Com IGNORE, o
que já existe fica como está e só entra o que falta.

**Contrapartida registrada no próprio arquivo e no PDF**: se a CAMF mudar o valor de uma linha de
catálogo, rodar o dump de novo **não** atualiza a linha antiga. Quando um catálogo mudar, a CAMF
manda o `UPDATE` junto.

**Verificado de verdade, não por leitura**: o dump do ADAI foi executado contra um banco que já
tinha dados, com um marcador simulando dado da ATI. Resultado — 88 tabelas e 3.901 linhas com
`COUNT` **e** `CHECKSUM` idênticos antes e depois, código de saída 0, `stderr` limpo, e o marcador
sobreviveu.

O `gerar_dump_ati` agora **falha** se algum `DROP` escapar para o arquivo — rede de segurança para
o caso de alguém remover o `--skip-add-drop-table` no futuro.

> ⚠️ **O arquivo de 17/08 que pode já ter ido para a NACAB tem os 77 `DROP`.**
> (`NACAB/monitoramento_ati_2025_2027_estrutura_20260817.sql`). Se ele foi enviado, vale mandar o
> novo avisando por quê. Os arquivos de 18/08 foram apagados para ninguém enviar a versão errada.

### Duas coisas que ficaram decididas por necessidade

1. **`plano` não ganhou coluna `observacao`.** O plano da raiz mandava registrar ali a proveniência
   dos valores contratados. Criar a coluna faria surgir uma linha nova no apêndice do `.docx` e
   quebraria o critério de diff-zero da Fase 1. A proveniência foi para o `.md`. Se a coluna for
   desejada, é migration própria + novo `.docx`.
2. **`funcionario_custo` não tem grade** (`grade=None`). ~40 colunas de folha tornam a grade
   ilegível — fica upload + formulário. Registrado em `explicação/portal-fase2.md`.

### Ainda não verificado

O **colar-do-Excel** é JavaScript de DOM (`portal/static/portal/grade.js`). O teste automatizado
cobre o POST que ele produz, não o evento `paste` no navegador. Vale um teste manual.

---

Documento de trabalho para escopo e ordem de construção deste projeto. Decisões de arquitetura
foram estressadas via skill `/grill-me` antes de implementar (log completo no fim deste
documento). Histórico de descoberta (reuniões, leitura de ofícios/planos) foi feito no repo de
referência `..\monitoramento-ati\` — este documento é a versão já **decidida**, não o processo de
descoberta em si.

## ✅ Os dois bugs de 21/08 — corrigidos em 24/08

**1 · Os exemplos do portal não voltavam a subir.** Baixar o `.xlsx` de cada tabela e reenviar —
o que uma ATI faz — falhava em 9 das 13. Duas causas: as FKs apontavam para `9000001`, id
ilustrativo que não existe em banco nenhum; e **não havia coluna `id`**, então o registro entrava
por auto-increment, fora do bloco de milhão da ATI — essa falhava em silêncio.

O que mudou em [`portal/exemplos.py`](portal/exemplos.py):

| | |
|---|---|
| `id` virou a **primeira coluna** dos três formatos | e vem com o próximo id livre do bloco da ATI, não com o começo fixo do bloco — quem baixa depois de já ter carregado dado não recebe "id duplicado" |
| FK deixou de ser número inventado | resolve contra o banco: primeiro o registro da própria ATI (via `fk_restritas`), depois o catálogo da CAMF; só cai no bloco quando o pai ainda não existe — e aí o número é o que ela vai usar mesmo |
| Aviso novo na tela de envio | quando uma FK obrigatória não tem **nenhuma** opção para a ATI, a tela diz isso antes, em vez de deixar a pessoa descobrir pelo erro de validação (`fks_sem_opcao`) |

**Verificado**, e é o teste que faltava: as 13 planilhas baixadas e reenviadas pelo caminho real
do importador, na ordem de carga, dentro de uma transação desfeita — **12 de 13 gravam** com id
no bloco 2. A 13ª é `lancamento`, e não é defeito de código: ver o item aberto logo abaixo.
Pelo navegador, com o login `rodrigo.nacab`, as 13 telas de envio e os 39 downloads respondem 200.

**2 · O `gerar_dump_ati` levava o `AUTO_INCREMENT` do banco local.** Eram 61 ocorrências por
arquivo, com o contador do banco de desenvolvimento: ADAI, IBGP e Guaicuy saíam com contador na
faixa **2**, que é da NACAB. Resolvido com um `re.subn(r" AUTO_INCREMENT=\d+", "", ...)` no mesmo
pós-processamento que troca `CREATE TABLE` por `CREATE TABLE IF NOT EXISTS`. A palavra-chave
`AUTO_INCREMENT` na coluna `id` continua onde tem que estar; só o contador saiu.

**Os 4 pacotes foram regerados em 24/08** e conferidos por script: `0` DROP, `0`
`AUTO_INCREMENT=`, e todo id de exemplo impresso no `.docx` e no `exemplo_orc.sql` dentro do
bloco certo — ADAI 1 · NACAB 2 · Guaicuy 4 · IBGP 5. As versões antigas foram para
`_substituidos/` dentro de cada pasta, para não haver dois arquivos parecidos na hora de enviar.

### De quebra: uma única tabela de blocos

A troca IBGP↔ADAI de 18/08 aconteceu porque o mapa de blocos estava escrito à mão em vários
lugares. Agora existe [`ati_camf/blocos.py`](ati_camf/blocos.py) e mais nenhum: os três comandos
que tinham cópia própria (`gerar_exemplos_orcamento`, `gerar_exemplo_orc_ati`, e o par
`gerar_pdf_ati`/`gerar_docx_ati`) importam de lá. Nos geradores de PDF e DOCX, `--bloco-id`
**deixou de ter `2` como padrão** — rodar `--ati IBGP` sem passar o bloco imprimia bloco 2 no
documento da IBGP. Agora o bloco vem da ATI, e o argumento só existe para sobrepor de propósito.

## 🚀 Deploy — procedimento escrito, e DESTRAVADO em 31/08

[`explicação/deploy-vm-nova.md`](explicação/deploy-vm-nova.md), 12 passos. Escrito, revisado e
**ainda não executado** — mas o bloqueio caiu: **o custo da VM foi aprovado em 31/08**.

O que falta antes de executar:

1. **Decidir o subdomínio.** Reaproveitar `monitoramentoati.camf.org.br` apontando para a VM nova
   (recomendado — de quebra fecha 80/443 na VM antiga, tirando da internet um Django sem
   manutenção) ou criar `monitoramento2025`. O DNS fica na **A2 Hosting**, não no Google Cloud
   DNS, e o registro tem TTL de 3 horas: baixar para 300 um dia antes.
2. **Definir quem faz o patch do sistema operacional.** É o maior risco da escolha por VM, e o
   motivo de o Render ter sido considerado.

> ⚠️ **Nunca executar deploy sem confirmação explícita do Paulo na conversa.** Aprovação de custo
> não é autorização de execução.

O que mudou no código por causa dele:

- **`gerar_dump_producao`** — a carga inicial do banco de produção. 28 tabelas, 7.652 linhas: os
  catálogos (CBO com 2.694), o cadastro base (5 instituições, 8 planos, as regiões), o domínio da
  CAMF (24 funcionários, 9 objetivos, 4.688 relatos) e `auth_user` com as 28 contas. **Ids
  originais** — a equipe usa URL do admin com o id dentro. **Hash de senha preservado** — os dois
  sistemas são Django e usam `pbkdf2_sha256`, então ninguém redefine nada. E uma trava: o comando
  **recusa gerar** se qualquer tabela de `ati_orc` ou `ati_acomp` tiver linha.
- **`USAR_HTTPS`** no `settings.py` — `SECURE_SSL_REDIRECT`, cookie seguro, HSTS e
  `SECURE_PROXY_SSL_HEADER`, ligados por variável para o `runserver` local (HTTP puro) não entrar
  em laço de redirecionamento. Sem isso, `check --deploy` acusava 4 avisos de segurança; com as
  variáveis de produção sobra **um**, o `X_FRAME_OPTIONS='SAMEORIGIN'` herdado do sistema antigo,
  que está documentado no checklist como item a testar — não a trocar no dia do deploy.

Uma coisa **não** foi possível verificar aqui: o ensaio da carga num banco limpo. O usuário
`monitoramento_ati` do MySQL local não tem privilégio para criar banco — o que está **certo** e é
a mesma restrição que o procedimento manda aplicar na VM. O ensaio é o passo 5 do procedimento,
onde há root.

## ✅ Auditoria de campos — 25/08

Antes de o dado real entrar, revisamos os **19 campos booleanos** dos 4 apps procurando o problema
do `indica_gestao`: booleano que duplica catálogo, ou booleano onde deveria haver escolha. O
levantamento completo, com o motivo de cada campo que **ficou**, está em
[`explicação/auditoria-campos-redundantes.md`](explicação/auditoria-campos-redundantes.md).

Quatro achados. Três corrigidos, um mantido de propósito:

| | o que era | o que virou |
|---|---|---|
| `atividade.indica_gestao` | duplicava `classificacao_atividade`, e podia contradizê-la | **removido** (migration `ati_orc` 0002) |
| `indicador.classificacao_indicador` | `IntegerField` com o significado só num `db_comment`, duplicado em duas tabelas; nada impedia gravar `7` | **catálogo** `classificacao_indicador` (migration `ati_camf` 0002) |
| `evento.indica_cancelado` | rotulado "Cancelada / Arquivada" — dois estados num campo só | **catálogo** `situacao_evento`, com 4 valores |
| `atividade.indica_ausencia_produto` / `_indicador` | deriváveis de `produto_atividade` / `indicador_atividade` | **mantidos**, com `clean()` impedindo a contradição — "declaro que não gera produto" ≠ "ainda não preenchi" |

E `classificacao_atividade` ganhou **"Apoio e fim"** e **"Apoio e Gestão"** (migration `ati_camf`
0003), com os mesmos ids do catálogo de RH. Veio da conversa com a NACAB: `MF00` é "Suporte às
atividades finalísticas", que é exatamente "Apoio e fim" — valor que existia só do lado do RH.

**Não unificamos os dois catálogos.** Seria migration com remapeamento e depende de a Josi
confirmar que é o mesmo eixo. É a pergunta em aberto.

### Outras correções do mesmo dia

- **Id fora do bloco passou a ser recusado no envio.** Escrever `19` na coluna `id` — o número da
  meta no plano de trabalho, que é o que vem à cabeça — era **aceito**, e o registro nascia fora
  do bloco da ATI sem nada avisar. Mesmo defeito da coluna `id` ausente, por outro caminho.
- **Gate do espaço participativo ficou preciso**: só barra código ambíguo que a planilha
  realmente usa. Repetir `MF00`/`MG00` entre os dois planos é normal na NACAB, e a versão
  anterior do gate teria bloqueado o import legítimo.
- **`COMMENT` interno saiu do dump das ATIs** — eram 13 por arquivo, com número de decisão, data
  de reunião, quem disse o quê, e um que listava as quatro assessorias pelo nome.

## 🐛 Aberto — nenhuma conta bancária cadastrada

`lancamento` aponta para `conta_bancaria`, e **não existe nenhuma no banco** (a limpeza do
`seed_demo` levou as de demonstração). Enquanto isso, nenhuma ATI consegue enviar lançamento:
a validação recusa, corretamente, um `conta_bancaria_id` que não existe.

A conta é cadastrada **pela CAMF**, pelo admin — não há tela no portal para ela, de propósito.
Campos obrigatórios: `plano`, `finalidade`, `nome`, `saldo_inicial_extrato`, `nome_diretorio`.
Não dá para inventar: o dado é bancário e real. **Falta o Paulo levantar as contas de cada plano
e cadastrar.** A tela de envio já avisa a ATI enquanto isso não acontece.

## 🚨 Prazo crítico (confirmado em reunião, 2026-08-05; data exata confirmada 2026-08-07)

> ⚠️ **Corrigido em 21/08/2026: o Carlos NÃO saiu da CAMF — tirou férias.** O texto abaixo é
> registro do que se acreditava durante a construção, e o prazo de fato organizou o trabalho. Ele
> segue na CAMF e continua rodando os scripts; a passagem do processo virou transição normal.

O Carlos (responsável por rodar manualmente os scripts SQL das ATIs em produção) **sairia da CAMF
em 17/08/2026**, e o Paulo assumiria essa responsabilidade. Foi o driver real de prioridade até
21/08.

## Fases do projeto (detalhado com você, 2026-08-05)

O destino final é tudo dentro do Django, incluindo telas usuais pras ATIs e pro time CAMF — mas
chegamos lá em fases, não de uma vez. Ordem combinada:

### Fase 1 — Banco de dados (Plano de Trabalho 07), transição do Carlos [EM ANDAMENTO]
Banco novo (mesma VM/servidor de produção que o sistema atual, ver Decisão 0), projeto Django
novo (ver Decisão 0 — pivô de 2026-08-06), modelando o ciclo atual. **Josi e o financeiro
continuam rodando os scripts SQL deles via DBeaver por enquanto** — só troca de conexão pro
banco novo, sem mudar processo ainda. Resolve o prazo crítico do dia 17. Ver checklist detalhado
no fim deste documento.

### Fase 2 — Telas de upload no Django (substitui gradualmente o script bruto)
Telas que aceitam **upload de CSV**, usuais o bastante pra financeiro (e depois as próprias
ATIs) subirem lote de dados sem escrever SQL. Scripts de validação são entregável explícito —
validar antes de aceitar. O caminho de subir via script SQL **provavelmente continua habilitado**
em paralelo — é transição, não corte seco. **Princípio confirmado com Josi**: preferir que a ATI
preencha/confirme os próprios dados (mesmo dados de catálogo, tipo fornecedor) em vez da CAMF
pré-popular ou duplicar via script. Motivo institucional: se a CAMF pré-popula e algo fica
errado, a responsabilidade cai pra CAMF; deixando a ATI preencher, o banco continua sendo "delas"
também.

### Fase 3 — Espaços participativos [IMPLEMENTADO — 2026-08-07]
Não existia implementação real em lugar nenhum — nem no Apps Script do João, nem em script
nenhum. Existe só um **modelo oficial de planilha** (Apêndice B do "Modelo de Avaliação e
Orientações — CAMF"), nunca implementado até agora. Colunas do modelo oficial: `ID, Nome da
atividade, Categoria da atividade, Modalidade (Presencial/Virtual/Híbrida), Região, Data/Hora,
Número de Participantes, Número de profissionais da ATI, Pauta, ID Participantes` (lista de IDs
únicos separados por vírgula). Construído do zero a partir do desenho oficial, sem migrar nada
existente. Implementado em `ati_acomp` (execução, dado reportado pela ATI — mesmo app de
`detalhe_atividade_comunidade`/`detalhe_atividade_grupo_social`, que seguem o mesmo padrão de
satélite de execução) + catálogo `categoria_espaco_participativo` em `ati_camf`:
- `espaco_participativo`: `atividade` (FK, a "atividade macro" do modelo oficial),
  `categoria_espaco_participativo` (FK, catálogo novo — não é o mesmo conceito de
  `categoria_atividade`, que classifica a atividade orçamentária), `modalidade` (choices:
  Presencial/Virtual/Híbrida), `regiao` (FK), `comunidade` (FK, **opcional** — nem todo espaço é
  territorializado numa comunidade específica, ex. reunião de instância regional; quando
  preenchido, dispensa campo próprio de município — `comunidade.municipio` já existe), `dt_hora`,
  `num_participantes`, `num_profissionais_ati`, `pauta`.
- `participante`: implementa o "participante único" do item 2 abaixo — `instituicao` + `id_externo`
  (definido pela própria ATI), **sem nome** (não há necessidade de dado pessoal identificável só
  pra cruzar presença).
- `espaco_participativo_participante` (M:N, só como inline — sem tela própria, mesmo padrão de
  `indicador_atividade`/`produto_atividade`): implementa a coluna "ID Participantes" do Apêndice B
  de forma normalizada (uma linha por pessoa/espaço, em vez de string separada por vírgula).

Testado ponta a ponta pelo admin (`Client` de teste do Django, autenticado como `Camf`): criar
categoria → criar participante → criar espaço participativo com participante vinculado via
inline → editar. Sem bugs. Smoke-test amplo depois (74 models, changelist + add de cada um)
confirmou que nada mais quebrou com as migrations novas.

**Relação `evento` (app `camf`, já implementado) ↔ `espaço participativo` (esclarecido por João,
WhatsApp 2026-08-06 — ele ainda vai confirmar com a Bárbara se o entendimento se mantém)**: não
são sinônimos, mas boa parte dos eventos que a CAMF já acompanha hoje **são** espaços
participativos. A correlação existe, mas não dá pra cruzar automaticamente pelo "ID único do
espaço" no momento do preenchimento — as ATIs só sistematizam/atribuem esse ID depois; o
cruzamento com `evento` teria que ser feito posteriormente (ex.: por data + atividade +
comunidade), não capturado em tempo real. No "Modelo de Avaliação e Orientações — CAMF", o
acompanhamento de eventos funciona como uma **qualificação por amostragem** dentro do espaço
participativo: a ATI realiza "X" espaços participativos num mês, dos quais a CAMF acompanha "Y"
(uma amostra) — isso está entre os tópicos que a CAMF tecnicamente deveria observar ao acompanhar
os espaços. Ou seja, `evento` não é a fonte de "quantos espaços participativos aconteceram" (isso
só o `espaco_participativo` captura por completo); é o subconjunto que a CAMF efetivamente
presenciou/qualificou — dado complementar, não substituto, quando `espaco_participativo` for
implementado (Fase 3).

### Fase 4 — Monitoramento (metas)
Pegar o que o João fez em Apps Script (sistema real, com cálculo de nota automatizado), modelar
no banco, melhorar e trazer pro Django.

**Proposta inicial de schema** (levantada lendo o código real do João):
- `meta_catalogo`: numeração de meta é **local a cada ATI** ("a meta 1 do IBGP não é a meta 1 do
  NACAB"), definida pelas Instituições de Justiça e anexada em cada plano de trabalho. Schema
  precisa de dois níveis: `meta_local` (id conforme numerado no plano de cada ATI — já existe uma
  versão mínima disso na Fase 1, ver `ati_orc.meta`) e `meta_conceitual`/canônica (o que a meta
  *significa* de fato, comparável entre ATIs) + tabela de equivalência ligando as duas.
- `meta_criterio_qualidade` (M:N com catálogo fixo de 6 categorias: Documentação Normativa,
  Relatória e Memória do Processo, Dados de Participação, Material de Apoio Técnico e
  Educativo, Publicização e Transparência, Prestação de Contas).
- `meta_regra_quantidade`: faixa de valores → nota, por meta **e por região**.
- `meta_entrega_esperada`: catálogo de datas previstas por meta/entrega/grupo.
- `registro_entrega` (tabela central): meta, região, origem, entrega, datas, notas
  (prazo/qualidade/quantidade/item), link de evidência, responsável, status
  (`PENDENTE/VALIDADO/INCOMPLETO/REJEITADO/CANCELADO/EXCLUIDO_FONTE`), comentário.
- `revisao_tecnica`/`historico_revisao`: log append-only de mudanças (campo, de/para, revisor).
- `nota_pesquisa_satisfacao`: região/plano/período → nota (hoje digitada manualmente, nunca
  persistida em lugar nenhum).

### Requisitos que atravessam todas as fases
- **Admin do Django usável por gente não-técnica desde já** — não é polimento final, é exigência
  em cada `admin.py` (filtros, list_display, busca, inlines), porque Josi e outras pessoas
  não-técnicas vão mexer direto nisso.
- **Webapp instalável/baixável** pras ATIs preencherem coisas em campo (PWA) — registrado como
  requisito de escopo, vem mais pra frente na implementação.

## Decisão 0 — mesmo projeto/banco, banco novo, ou híbrido? [RESOLVIDA — 2026-08-06]

### Como chegamos aqui

Proposta original (dentro do repo de referência): mesmo banco + tabelas com sufixo, replicando o
padrão `*202301` do schema herdado. Depois de ouvir o João (que acompanhou a criação do banco
atual) e ter aval institucional explícito do Poeri, a avaliação evoluiu:

- **João, direto**: *"eu acho aquele banco de dados que foi gerado... mal feito"*. Achado
  concreto, não só gosto pessoal: o eixo do plano (Anexo I.1/I.2/I.3-I.4/II) virou uma coluna
  booleana por anexo (`indica_anexo_i1`, `indica_anexo_i2`...) em vez de uma FK única — confirmado
  como erro de modelagem do Max, não decisão proposital.
- **Poeri (repassado por João)**: *"criar um novo banco de dados ou apenas melhorar o atual.
  Copiar o atual e gerar um novo conjunto de arquivos que comecem com as ATIs atuais e
  respectivos planos de trabalho vigentes. Já pode deixar o espaço para outros planos de trabalho
  também, se você achar que faz sentido."*

### Decisão final: projeto Django novo, do zero, mesma infraestrutura

**Pivô de 2026-08-06**: em vez de um projeto híbrido (mesmo projeto Django, banco novo, tabelas
com sufixo de ciclo), o usuário confirmou explicitamente que o repositório antigo
(`monitoramento-ati`) é **só uma cópia de referência** do sistema em produção — não o lugar onde
a implementação deveria acontecer. Decisão: **projeto Django novo** (este repositório), em pasta
irmã, com:
- **Mesma infraestrutura**: mesmo servidor MySQL/MariaDB (local e produção), sem custo de VM
  nova, IP novo ou processo de deploy novo. Banco `monitoramento_ati_2025_2027`, banco antigo
  (`monitoramento_ati`) continua intocado, sem risco — coexistem no mesmo servidor.
- **Models limpos desde o primeiro migration**: mesma estrutura de apps (`ati_camf`, `ati_orc`,
  `ati_acomp`, `camf`), mas cortando o cruft identificado (booleanos de anexo, tabelas
  `*202301`, apps `ati_exporta`/`relatorio`/`teste`) e já embutindo as mudanças da Fase 1 — não
  um `ALTER TABLE` incremental em cima do schema antigo.
- **Escopo**: **4 ATIs** — Guaicuy, NACAB, IBGP, DAI/ADAI (resolvido em reunião com Josi,
  2026-08-06). Carregar só a versão mais recente aprovada de cada plano — não subir dados de
  versões/anos anteriores.

Josi e o time financeiro continuam rodando os scripts deles via DBeaver, só que agora apontando
pro banco novo — troca de conexão (mesmo host/porta, banco diferente), sem mudança de processo
por enquanto (Fase 1).

## Decisão 1 — mapear o banco de produção antes de modelar [CONCLUÍDA, no repo de referência]

Feito no repo de referência (`..\monitoramento-ati\demandas.md` tem o detalhe completo — cópia
local de produção restaurada, contagens de linha reais, rubricas conferidas, tabelas vazias
identificadas). Achados relevantes pra este projeto:
- Núcleo operacional real do sistema é timesheet + lançamentos financeiros + planejamento de RH
  (são as tabelas com mais linhas em produção).
- `classificacao_grupo_social`/`grupo_social`/`indicador_padrao`/`produto_padrao` estão vazias em
  produção — confirma que metas/indicadores de verdade vivem fora do banco (dicionário do João) e
  que a estrutura de grupos sociais precisa ser populada do zero pro ciclo 2025-2027.
- Duas rubricas dos planos 2025-2027 não existem no catálogo herdado: "Serviços Terceirizados" e
  "Despesas Intercorrentes" (custos do período de desmobilização/encerramento, "19º mês"
  informal, pós os 18 meses formais) — precisam ser cadastradas manualmente neste banco novo (não
  são criadas automaticamente por nenhuma migration, são dado de catálogo). **Confirmado
  cadastradas (2026-08-07)**: já estão no `seed_demo` (`rubrica_padrao` ids 7 e 10) — checado
  direto no banco local, nenhuma ação pendente.

## Decisão 2 — modelagem das entidades novas [Fase 1 IMPLEMENTADA — 2026-08-06]

Candidatas identificadas na leitura dos planos (Participação Informada rev8 e Anexo I.1 rev08,
IBGP/Região 1) e refinadas em reunião com João/Josi. **Itens 2, 3, 5, 6, 7, 8, 9, 10, 11, 12
abaixo já estão implementados no schema deste projeto** (ver `CLAUDE.md`, seção "Apps e
responsabilidades"). Item 1 (governança) e item 4 (indicador/meta enriquecido) continuam em
aberto — ver justificativa em cada um.

1. **[Fase 3/4, EM ABERTO — deliberadamente não implementado ainda, avaliado e adiado em
   2026-08-07]** Duas estruturas de governança paralelas, não uma:
   - **Anexo I.1 → "estrutura de governança"**: `conselho`/`setor` (níveis: local, regional;
     setores nomeados: PCT, Zona Quente, Familiares de Vítimas Fatais, com Mulheres e Pessoas com
     Deficiência previstos) e `conselheiro`.
   - **Participação Informada → "sistema de participação"**: `comissao` → `instancia_local` →
     `instancia_regional` — estrutura mais antiga/orgânica.
   - Uma pessoa pode ser conselheiro **e** membro de comissão/instância ao mesmo tempo — sugere
     um conceito comum de "pessoa/representante" com vínculos não-exclusivos às duas hierarquias.
   - **Por que ainda não implementado**: diferente do espaço participativo (item 9, que tinha o
     Apêndice B como fonte oficial completa), aqui as fontes disponíveis se contradizem — este
     item fala em 2 níveis (local, regional), mas o resumo em `CLAUDE.md` (seção "O que o ciclo
     2025-2027 muda") fala em 4 (Local, Regional, Inter-regional, Assembleia Geral), e não há
     regimento/estatuto lido linha a linha pra decidir com segurança. Implementar assim seria
     chutar estrutura institucional formal — o tipo de decisão que este projeto normalmente
     estressa via `/grill-me` antes de codificar (ver cabeçalho deste documento). Melhor avaliar
     com Josi/Bárbara (quem entende de governança) do que adivinhar sozinho.
2. **[Fase 3, IMPLEMENTADO — 2026-08-07] Participante único**: as ATIs mantêm internamente um ID
   único por pessoa atingida/beneficiária, antes não capturado no banco (só `num_pessoas`
   agregado em `evento`). Implementado como `ati_acomp.participante` (`instituicao` +
   `id_externo`, sem nome) — ver Fase 3 acima pro detalhe completo, junto com
   `espaco_participativo`.
3. **[Fase 3/4] Entidade Gestora (EG)**: terceira instituição envolvida na execução do Anexo I.1,
   com "entregas correspondentes" vinculadas às metas da ATI. **Decidido**: campo `tipo` em
   `instituicao` (não tabela própria) — já implementado.
4. **[Fase 4] Indicador/meta enriquecido**: hoje vive inteiramente fora do banco (dicionário de
   metas do João). Peso (%), fonte de dados primária, descrição, fatores de risco, entrega
   correspondente da EG, critérios de prazo/qualidade/quantidade, temporalidade, número de
   "entrega"/parcela.
5. **[Fase 1, IMPLEMENTADO] Rateio planejado de RH entre planos**: cada ATI define sua própria
   metodologia de rateio (não é percentual único institucional — é escolha de cada ATI). Uma vez
   definido, o percentual é **fixo pra todos os meses do plano**. ATI tem um 3º plano
   ("Processo") fora do escopo detalhado, então **os percentuais dos dois planos rastreados podem
   não somar 100%**. Shape implementado: `rateio_planejado(funcionario, plano, percentual)`, sem
   histórico embutido, editável diretamente se mudar (`ati_orc.rateio_planejado`).
   - Nota: um ofício da Guaicuy mostrou rateio mudando entre revisões do plano (51/6/45 em
     ago-set/2025, valores diferentes depois) — compatível com o shape simples. Existe uma
     disputa formal em andamento entre NACAB e CAMF sobre uma mudança de rateio — não bloqueante
     pra Fase 1, mas `dt_atualizacao` (já existe no model) dá algum rastro de auditoria; considerar
     histórico completo como melhoria futura se a disputa exigir.
6. **[Fase 1, IMPLEMENTADO] Orçamento mensal**: `orcamento_rubrica`/`orcamento_atividade` usam
   `ano`+`mes` (banco novo, sem dado antigo, não precisou manter `semestre` por compatibilidade).
7. **[Fase 1, IMPLEMENTADO] Região com vigência**: `instituicao_regiao(instituicao, regiao,
   dt_inicio, dt_fim)` + catálogo fixo `regiao` (R1-R5). ATIs são eleitas por região a cada ciclo
   (ex.: Guaicuy saiu da R1, entrou nas R4/R5; IBGP entrou na R1).
8. **[Fase 1, IMPLEMENTADO] Dois planos por ATI/região, com tipo explícito**: `plano.tipo_plano`
   tem **3 valores** — Anexo I.1, Participação Informada, Processo (achado nos ofícios: "Plano do
   Processo" tem nome oficial, financiado por processo judicial à parte). Não criamos
   `plano`/orçamento/atividades pro Processo em detalhe — só permitimos que `rateio_planejado`
   referencie "Processo" como destino do percentual restante. Substitui os booleanos paralelos do
   schema herdado (`indica_anexo_i1/i2/i3_i4/ii`) — confirmado pelo próprio João que aquele
   padrão foi erro de modelagem, não pra repetir. Nota Técnica 001/2024 tem um catálogo oficial
   de 7 valores de eixo (Anexo I.1, Anexo I.2, Anexo I.3, Anexo I.3 e I.4, Gestão, Participação
   Informada, PCT) — referência caso precise expandir os 3 valores atuais no futuro. **Decidido
   com Josi**: não usar a numeração "7"/"8" em lugar nenhum do schema.
9. **[Fase 3, IMPLEMENTADO — 2026-08-07] Espaço participativo**: categoria de reunião/encontro
   (conselho, comissão, visita técnica...), com atividade vinculada, data, **modalidade**
   (Presencial/Virtual/Híbrida — campo do modelo oficial), comunidade (município vem de
   `comunidade.municipio`, sem campo duplicado), número de participantes e o ID único de
   participante do item 2. **Decisão tomada**: tabela nova dedicada (`ati_acomp.espaco_participativo`
   + catálogo `ati_camf.categoria_espaco_participativo`), não extensão de `evento` — confirmado
   por João (ver Fase 3 acima) que `evento` é só o subconjunto que a CAMF efetivamente acompanhou
   (qualificação por amostragem), não a fonte completa de espaços realizados pela ATI. Ver Fase 3
   acima pro detalhe completo do schema.
10. **[Fase 1, IMPLEMENTADO] Atividade pertence a uma única meta**: exigência da CAMF desde a
    revisão de agosto/2025 (Guaicuy/NACAB tinham atividades compartilhadas entre metas e isso
    impedia calcular custo por meta). `atividade` tem FK direta (obrigatória) pra `meta`, não M:N
    — facilita o rollup de custo por meta que o time financeiro precisa.
11. **[Fase 1, IMPLEMENTADO] Avaliação de desempenho da ATI → desconto no repasse** (achado nos
    Termos Aditivos): nota trimestral (0-10) atribuída pela CAMF gera desconto automático no
    repasse seguinte (até 20% se <6, 0% se 9-10); duas notas <6 seguidas geram troca da ATI.
    Implementado como `avaliacao_desempenho_ati(plano, dt_fim_trimestre, nota,
    perc_desconto_repasse)` no app `camf`.
12. **[Fase 1, IMPLEMENTADO] `finalidade` em `conta_bancaria`**: além de "Operacional", existem
    contas de "Fundo de Reserva" e "Reserva Trabalhista" com regras de uso diferentes — campo
    simples adicionado (`ati_acomp.conta_bancaria.finalidade`).
13. **[Fase 1, avaliado, sem mudança necessária] Cronograma de repasse não é único**: difere por
    tipo de plano e por ciclo. `plano_parcela` (já existia no schema herdado, portado sem
    mudança) parece flexível o bastante — confirmar que comporta percentuais/datas diferentes por
    plano quando os dados reais chegarem.

## Decisão 3 — convenção e criação das migrations [CONCLUÍDA]

Tabelas novas entram nos apps existentes (`ati_orc`, `ati_acomp`, `ati_camf`, `camf`), por tema —
sem app novo dedicado ao ciclo (decidido no `/grill-me`, Q3). Cada app tem um único
`0001_initial.py` gerado do zero (2026-08-06) — sem histórico incremental problemático pra
carregar, diferente do schema herdado no repo de referência.

## Decisão 3b — `on_delete` das chaves estrangeiras: PROTECT por padrão, CASCADE só em detalhe de baixo risco [CONCLUÍDA — 2026-08-07]

**Achado pelo usuário**: apagar uma instituição com região vinculada pelo admin quebrava com um
`IntegrityError` cru do MySQL (1451), em vez de um aviso do Django. Causa: as ~85 FKs do projeto
tinham vindo do schema de referência com `on_delete=models.DO_NOTHING` — isso não avisa o admin
de nada, só deixa o banco rejeitar o `DELETE` bruto quando existe filho apontando pro registro.

**Corrigido com dois critérios**, aplicados a cada uma das ~85 relações individualmente (não em
bloco):
- **`PROTECT`** (62 campos) — qualquer FK que aponta pra uma entidade "mestre" ou registro
  financeiro/histórico que não pode sumir sem querer: instituição, plano, atividade, funcionário,
  lançamento, timesheet, orçamento (por atividade e por rubrica), rubrica/cargo/cbo/classificação
  padrão, fornecedor, comunidade, grupo social, meta, indicador/produto padrão, avaliações. Django
  agora mostra uma tela clara ("Não é possível remover X") listando cada registro que bloqueia,
  com link — em vez de tentar e falhar cru.
- **`CASCADE`** (23 campos) — só pra relações que são puro detalhe do pai, sem valor sozinho e
  sem mais nada dependendo delas: vínculo instituição↔região, parcela de plano, extrato/documento
  de conta bancária, satélites de evento (documento, atividade, instituição, comunidade,
  ocorrência, funcionário CAMF no evento), satélites de detalhe de atividade (rubrica, comunidade,
  grupo social), vínculos de grupo social, indicador↔atividade e produto↔atividade (tabelas de
  ligação pura), relatório de objetivo CAMF.

**Regra geral pra decisões futuras** (models novos ou revisão): se apagar o pai **deveria**
arrastar o filho sem confirmação extra (o filho não tem sentido nem valor de auditoria sozinho),
usa `CASCADE`; se existe qualquer chance de o filho ser dado financeiro/histórico que a CAMF
precisaria preservar ou revisar antes de perder, usa `PROTECT` — nunca `DO_NOTHING`.

## 🚧 Checklist de implementação — Fase 1

**Se você está lendo isso numa sessão nova**: este é o plano ativo de implementação, já
combinado e confirmado com o usuário. **O passo final (produção) NÃO deve ser executado sem
confirmação explícita do usuário nesta conversa** — mesmo que todos os passos anteriores já
estejam marcados como concluídos por uma sessão anterior. Pare e pergunte antes de tocar em
produção, sempre.

### ✅ Itens 1-23 — concluídos, arquivados

Os 23 primeiros itens do checklist estão **todos concluídos** e foram movidos para
[`HISTORICO_FASE1.md`](HISTORICO_FASE1.md) em 2026-08-12, para deixar este documento focado no que
está aberto. Nada foi perdido — o registro completo, com datas e achados, está lá.

Resumo do que eles cobriram: scaffold do projeto e dos 4 apps · `models.py`/`admin.py` com o corte
de cruft e as adições da Fase 1 · migrations limpas · smoke test e superusuário · repositório no
GitHub · seed de demonstração · validação com scripts SQL **reais** do Guaicuy · correção do
`db_default` em 66 campos · blocos de ID por ATI confirmados empiricamente · reuniões de validação
com Josi, Carlos e Rodrigo · correção de escopo (orçamento primeiro) · campos `atividade.anexo` e
`atividade.regiao` · realinhamento dos catálogos com os IDs de produção · lista final das tabelas
ORC.

### 🔓 Itens ainda abertos

- [ ] **24. Requisitos novos pra Fase 2 (portal de upload), do feedback do Carlos sobre o
      protótipo (`portal_ati_prototipo`)** — não implementar ainda, só registrar: (a) ATIs antigas
      (Guaicuy, NACAB) mantêm o caminho de script, não forçar migração; (b) ATIs novas (IBGP
      principalmente) usam o portal self-service; (c) validação em tempo real obrigatória, erro
      visível na hora; (d) fluxo de correção restrito — só alguns campos editáveis (descrição,
      fornecedor, valor, rubrica), nunca a data de pagamento/competência, hoje travada pelo prazo
      de envio (dia 25 do mês seguinte). Detalhe completo em `reuniao_carlos_perguntas.md`.

**— A partir daqui, envolve produção. —**

- [ ] 🛑 **25. Subir o projeto pra VM de produção** (não é "replicar o banco" — é subir o projeto
      Django inteiro, banco incluso; termo corrigido em 2026-08-07 a pedido do usuário) —
      **último passo de uma sequência, não algo isolado**: (a) estrutura validada aqui em
      localhost (em andamento), (b) validada com o
      time (Josi/Carlos — reuniões de 2026-08-07 e 2026-08-08 já foram rodadas disso, a de
      amanhã com o Rodrigo é a próxima), (c) só então criar o banco na mesma VM que já roda o
      sistema atual, rodar as mesmas migrations lá, decidir forma de deploy (mesma VM/path
      novo/gunicorn separado, ainda não decidido) e trocar a conexão da Josi/financeiro no
      DBeaver pro banco novo. **NUNCA fazer isso sem o usuário confirmar diretamente nesta
      conversa**, mesmo que os passos anteriores pareçam prontos — produção é dado real de uma
      fiscalização em andamento, e a VM de produção é a mesma que já roda o sistema
      `monitoramento-ati` atual (não é uma VM nova nem um banco desconhecido — ver `CLAUDE.md`,
      "Infraestrutura de produção").

Cada passo vira um commit separado, não um só gigante — mais fácil revisar/reverter se algo não
bater.

## Decisão 4 — validar com script SQL real de uma ATI piloto [VALIDADA — 2026-08-07]

**Esta é a entrega real que prova que o banco está pronto pra assumir o processo do Carlos** —
mais importante, na prática, que qualquer refinamento de admin. **As 6 tabelas testadas
funcionam.**

### O que testamos e o resultado

O usuário subiu um lote real (`drive-download-...zip`, não versionado — protegido por
`*.zip` no `.gitignore`) com 12 scripts que o **Instituto Guaicuy** mandou em duas remessas
(02/09/2025 e 30/09/2025), cobrindo 6 tabelas: `fornecedor`, `funcionario` (ati_orc),
`funcionario_cargo`, `funcionario_pagamento`, `timesheet`, `lancamento`.

**Referência permanente (2026-08-08)**: os 6 arquivos representativos desse lote (um por tabela)
foram extraídos e organizados em [`exemplo_envio/`](exemplo_envio/), na raiz deste projeto —
**dado real** (CNPJ, salário, nomes de fornecedor), por isso a pasta inteira está coberta pelo
`*.sql` já existente no `.gitignore` (nunca vai pro GitHub). É a referência oficial de "isso é
literalmente o que uma ATI manda" — usar como base pra qualquer trabalho futuro de importação,
protótipo de tela de upload, ou dúvida sobre formato real de script (colunas, nomes de tabela,
convenção de ID). Essas são exatamente as 6 tabelas já validadas nesta seção — as candidatas de
orçamento (`atividade`, `meta`, `orcamento_atividade`, `orcamento_rubrica`) ainda não têm
equivalente real nessa pasta (ninguém mandou ainda, ver `orcamento.md`).

**Rodamos de verdade** (não simulado) os scripts de `fornecedor`, `funcionario`,
`funcionario_cargo` e `funcionario_pagamento` (8 arquivos) contra `monitoramento_ati_2025_2027`,
só trocando o prefixo `monitoramento_ati.` por `monitoramento_ati_2025_2027.` — **todos rodaram
com sucesso, sem editar uma linha de SQL além do nome do banco.**

`timesheet` e `lancamento` **não rodaram** com os scripts originais — não por incompatibilidade
de schema, mas porque referenciam `atividade_id`/`conta_bancaria_id` do **ciclo 2023-2025**
(plano anterior, sem `tipo_plano`), que decidimos deliberadamente não trazer pro banco novo.
Como nenhuma ATI ainda tem atividade cadastrada formalmente sob o ciclo 2025-2027 em produção,
construímos um exemplo equivalente — **mesmo formato exato que a ATI usa hoje** (mesma lista de
colunas, mesmo padrão de faixa de ID 4.000.000+), só que apontando pra atividade/conta bancária
do ciclo novo (as do exemplo Guaicuy/Anexo I.1 já criadas pelo `seed_demo`) em vez do antigo:

```sql
-- timesheet (funcionário real importado de produção, id=4000001, trabalhando na atividade
-- do ciclo 2025-2027 já cadastrada pelo seed_demo)
INSERT INTO monitoramento_ati_2025_2027.ati_acomp_timesheet
  (id,dt_timesheet,horas_realizadas,atividade_id,funcionario_id,produto_padrao_id,dt_atualizacao,dt_criacao) VALUES
	 (4900001,'2026-08-03',4.00,1,4000001,2,NOW(),NOW()),
	 (4900002,'2026-08-04',3.50,1,4000001,2,NOW(),NOW()),
	 (4900003,'2026-08-05',4.00,1,4000001,2,NOW(),NOW()),
	 (4900004,'2026-08-06',2.75,1,4000001,2,NOW(),NOW()),
	 (4900005,'2026-08-07',4.00,1,4000001,2,NOW(),NOW());

-- lancamento (mesma atividade e conta bancária do ciclo novo, fornecedor de exemplo do seed_demo)
INSERT INTO monitoramento_ati_2025_2027.ati_acomp_lancamento
  (id,descricao,dt_lancamento,competencia,num_documento,valor_lancamento,indica_dispendio,observacao,rubrica_ati,valor_atividade,dt_criacao,dt_atualizacao,atividade_id,fornecedor_id,rubrica_padrao_id,conta_bancaria_id) VALUES
	 (4910001,'Lançamento 1 202608 - Material educativo Conselho Regional R4','2026-08-10','202608','NF-4521',800.0000,1,'Material educativo pra reunião do Conselho Regional R4','1.2 - Material de Consumo e Expediente',800.0000,NOW(),NOW(),1,1,5,1),
	 (4910002,'Lançamento 2 202608 - Transporte equipe técnica reunião regional','2026-08-15','202608','NF-4522',350.0000,1,'Transporte da equipe técnica até a sede regional','1.3 - Transporte',350.0000,NOW(),NOW(),1,1,8,1);
```

**Rodaram os dois, sem erro.** Isso fecha a validação: **as 6 tabelas do fluxo real de ATI
funcionam no schema novo** — 4 delas com o script real e sem edição nenhuma, 2 delas com um
exemplo no mesmo formato apontando pro ciclo certo (porque o script real dessas 2 ainda não
existe, já que o ciclo 2025-2027 é novo).

### Achado 1 — `default=` do Django não gera `DEFAULT` de verdade na coluna (CORRIGIDO)

Scripts reais de ATI costumam omitir colunas com valor padrão (ex.: `indica_rateio_padrao` no
timesheet). Em produção isso funciona porque a coluna tem `DEFAULT` gravado de verdade no MySQL.
No projeto novo, `default=` do Django só existia do lado Python — a coluna real ficava sem
`DEFAULT`, e com `sql_mode=STRICT_TRANS_TABLES` (padrão do MySQL 8) qualquer INSERT que omitisse
essa coluna quebrava com `Field '...' doesn't have a default value`.

**Corrigido**: adicionado `db_default=` (recurso do Django 5.1+) em todo campo com valor padrão
estático — 66 campos, nos 4 apps (migrations `0002_*`). Confirmado que resolveu rodando o
`timesheet` de novo (passou a falhar só pelo motivo esperado — FK do ciclo antigo, não mais pelo
`doesn't have a default value`). **Isso teria quebrado silenciosamente todo script real de ATI
que chegasse — foi um achado crítico, não cosmético.**

### Achado 2 — cada ATI usa uma faixa de ID própria (confirmado empiricamente, 2026-08-07)

Os IDs não são sequenciais automáticos comuns — o Carlos (ou a própria ATI) reserva um **bloco de
números só dela**, e usa esse bloco em várias tabelas diferentes (funcionário, atividade,
fornecedor, lançamento todos "dentro" da mesma faixa grande, cada tabela pegando uma sub-faixa
livre). Confirmado consultando o espelho local de produção (`monitoramento_ati`, só leitura,
**nunca produção de verdade**) pras 3 instituições cadastradas lá:

| Instituição | Faixa de ID | Observação |
|---|---|---|
| Aedas (id=1) | ~1 – 999.999 | Sem bloco reservado — auto-incremento comum. Instituição mais antiga, fora do escopo do ciclo 2025-2027 de qualquer forma. |
| NACAB (id=3) | **2.000.000 – 2.999.999** | Bloco reservado. |
| Guaicuy (id=2) | **4.000.000 – 4.999.999** | Bloco reservado. |

**Não existe fórmula simples** ligando o bloco ao `instituicao_id` (Guaicuy é id=2 mas usa o
bloco "4"; NACAB é id=3 mas usa o bloco "2") — é atribuição manual, não computada. Pra IBGP e
ADAI (ATIs novas do ciclo 2025-2027), ainda não sabemos qual faixa foi (ou será) reservada —
**não inventar isso sem confirmar com o Carlos** (pergunta C1 do `perguntas.md`). Isso importa
pra qualquer trabalho futuro de importação/tradução de script — não dá pra assumir auto-increment
"normal" do banco, os scripts das ATIs já vêm com o ID explícito.

**Bug real encontrado e corrigido no processo**: os 2 funcionários fictícios do `seed_demo`
(`GYC-001`/`GYC-002`) tinham, sem querer, caído **dentro do bloco real do Guaicuy** — o
`auto_increment` do MySQL simplesmente continuou a partir do último ID explícito que eu tinha
importado (4000035 → 4000036, 4000037). Corrigido: os funcionários fictícios agora usam uma
faixa dedicada (**9.000.000+**), claramente fora de qualquer bloco real conhecido ou plausível,
com ID explícito no `seed_demo.py` (nunca mais depender de auto-increment pra dado de
funcionário de uma ATI que tem/pode ter bloco reservado). Dado já existente no banco local foi
migrado pra essa faixa nova (cascata em 6 tabelas que referenciavam o funcionário antigo).

### Escopo do teste (decidido com o usuário)

- Trouxemos só uma **amostra pequena** da base real do Guaicuy pro banco novo (não a tabela
  inteira) — 10 funcionários (de 225 reais), 20 CBOs (de ~2700 reais), catálogos pequenos
  inteiros (já eram poucas linhas). Ver `[[feedback-sample-data-not-full-tables]]` na memória —
  preferência confirmada do usuário, vale pra qualquer importação futura de dado real.
- `lancamento`/`timesheet` originais (ciclo 2023-2025) não foram forçados a rodar — decisão
  explícita de não misturar dado desse ciclo no banco novo. Validados via exemplo equivalente do
  ciclo novo (ver acima).

### Próximos passos [status em 2026-08-08 — ver bloco "🎯 Próximos passos — entrega de ORC" abaixo]

- [x] Testar `lancamento`/`timesheet` com exemplo do ciclo 2025-2027. **Concluído 2026-08-07.**
- [x] **Mostrar pra Josi e pro Carlos pra validação** — aconteceu em 2026-08-07 (Josi/Carlos) e
      2026-08-08 (sessão prática com o Carlos). As 6 tabelas de execução seguem provadas; o foco
      virou orçamento (ver Decisão 5 e o bloco de próximos passos logo abaixo).
- [ ] **Conversar com a ATI (Guaicuy) sobre eventualmente ajustar como ela escreve o script** —
      o usuário sinalizou abertura pra isso. Não é urgente: o formato atual já roda quase sem
      mudança. Se decidir mudar algo, provavelmente vale mudar só o nome do banco no cabeçalho
      (ela manda pro nome certo direto) — não precisa de mudança estrutural.

## Decisão 5 — campos `anexo` e `regiao` em `atividade` [IMPLEMENTADA — 2026-08-08/09]

### O problema

Explicando pro Carlos, numa sessão prática, por que cortamos os 4 booleanos `indica_anexo_*` de
`atividade` (ver Decisão 2, item 8), ele apontou uma lacuna real: **"Participação Informada" não é
uma categoria monolítica** — ela referencia anexos específicos. Citação direta (transcrição
completa em `reuniao_carlos_paulo.md`):

> "vai ter atividade da participação informada que é vinculada ao anexo 1.2. Vai ter atividade da
> participação informada que é vinculada a 1.3 e 1.4."

E o motivo de isso importar de verdade, não só semântica:

> "eu acho importante a gente ter essa separação, porque tem uma análise que a gente faz
> trimestral... falando da parte de orçamento, a gente olha por anexo também... no participação
> informada a gente vai olhar com quais recursos foram gastos com quais atividades... foi pra o
> anexo 1.2, 1.3 e tal."

Ou seja: `plano.tipo_plano` (Anexo I.1 / Participação Informada / Processo — 3 valores) resolve a
separação de banco/orçamento no nível do **plano inteiro**, mas a CAMF precisa filtrar orçamento
por anexo **dentro** de um plano de Participação Informada, atividade por atividade. Com só 3
valores em `tipo_plano`, essa pergunta não tem como ser respondida pelo banco.

### A decisão

**Campo novo, único, não uma volta aos 4 booleanos** — mantém a correção original (Decisão 2, item
8), só que granular o bastante: `atividade.anexo`, `CharField` com `choices`, **opcional**
(atividades de Anexo I.1 normalmente não precisam preencher, já que o plano inteiro já é esse
anexo — só relevante pra atividades de Participação Informada que precisam apontar o anexo
específico). Catálogo de 7 valores, reaproveitando a Nota Técnica 001/2024 que já estava
documentada desde 2026-08-06 como "referência caso precise expandir" — **catálogo confirmado
correto pelo usuário em 2026-08-09**, não é mais pendência:

```python
ANEXO_CHOICES = [
    ('anexo_i1', 'Anexo I.1'),
    ('anexo_i2', 'Anexo I.2'),
    ('anexo_i3', 'Anexo I.3'),
    ('anexo_i3_i4', 'Anexo I.3 e I.4'),
    ('gestao', 'Gestão'),
    ('participacao_informada', 'Participação Informada'),
    ('pct', 'PCT'),
]
```

Implementado em `ati_orc/models.py`, migration `0004_atividade_eixo` (nome do arquivo mantém o
nome antigo `eixo` por ser só um identificador de migration, não afeta o schema). **Campo
renomeado de `eixo` pra `anexo` em 2026-08-09**, a pedido explícito do usuário — nome mais direto
—, migration `0005_remove_atividade_eixo_atividade_anexo_and_more`. Testado no admin (changelist +
tela de adicionar, campo aparece corretamente). Ver `orcamento.md` e o mapa visual de `ati_orc`
(Artifact) pro detalhe de campo.

**Campo `atividade.regiao` — novo, adicionado junto (2026-08-09)**: na mesma reunião o Carlos
sugeriu que `plano` deveria representar a região da atividade. O usuário **rejeitou** essa ideia
explicitamente — `plano` continua representando só `tipo_plano` (Anexo I.1/Participação
Informada/Processo), sem mudar de significado. Em vez disso, criamos um campo **separado**,
`atividade.regiao` (FK pra `ati_camf.regiao`, já existente), opcional. Dá acesso direto à região
(R1-R5) sem precisar resolver a cadeia indireta `atividade → plano → instituição →
instituicao_regiao` (que tem vigência por data). `anexo` e `regiao` são dois eixos de classificação
independentes, ambos direto na atividade — mesma migration `0005`.

### O que ainda não está resolvido

- Não decidimos se `anexo` deveria também aparecer em `orcamento_atividade`/`orcamento_rubrica`
  diretamente (pra facilitar a consulta trimestral "quanto foi gasto no anexo X") ou se um filtro
  via `atividade.anexo` já resolve o caso de uso do Carlos. Por ora, ficou só em `atividade`
  (mais simples, expande depois se a consulta trimestral precisar).

## Decisão 6 — unicidade de `atividade.descricao` escopada por plano [IMPLEMENTADA — 2026-08-12]

### O problema

`atividade.descricao` tinha **duas** restrições de unicidade ao mesmo tempo:

```python
descricao = models.CharField(unique=True, max_length=300, ...)   # global
...
unique_together = (('plano', 'descricao'),)                       # por plano
```

O `unique=True` era redundante (o `unique_together` já é mais restritivo no que importa) e
**nocivo**: impedia que duas ATIs diferentes tivessem atividades com o mesmo nome. Como "Gestão",
"Comunicação" e "Suporte às atividades finalísticas" são nomes que praticamente toda ATI usa, a
colisão era questão de tempo.

Deixou de ser hipótese em 2026-08-12: na importação das planilhas oficiais da NACAB, as
atividades `MF00` e `MG00` existem **nos dois planos dela** com o mesmo nome, e a importação
estourou `IntegrityError`. Contornei na hora sufixando a descrição com o nome do plano — mas isso
é gambiarra que viraria cascata quando Guaicuy, IBGP e ADAI entrarem.

### A decisão

Remover **só** o `unique=True` do campo, mantendo o `unique_together (plano, descricao)`.
Migration `ati_orc/0006_alter_atividade_descricao`. Aprovado pelo usuário em 2026-08-12.

Risco baixo por construção: **relaxa** uma restrição, não aperta. Nenhum dado existente violaria
a regra nova, então não há chance de a migration falhar por dado sujo.

### Verificação

Índices no banco depois da migration — exatamente os esperados:

```
PRIMARY: ['id']
ati_orc_atividade_plano_id_descricao_3fc44291_uniq: ['plano_id', 'descricao']
```

Testado com rollback (nada gravado): mesmo nome em **planos diferentes** → permitido (era o bug);
mesmo nome no **mesmo plano** → bloqueado (`unique_together` intacto).

### Regra geral que fica

Registrada em `system_design.md` ("Unicidade: escopar pelo dono do dado, não global"): campo de
texto que descreve algo *de uma ATI* nunca deve ser `unique=True` global. Ao revisar um model,
desconfiar de `unique=True` em campo descritivo e perguntar **"único dentro de quê?"** — quase
sempre a resposta é "dentro do plano", não "no banco inteiro".

> Os sufixos "(Anexo I.1)"/"(Remanescente)" em `MF00`/`MG00` foram **mantidos** no
> `popular_nacab_orc_v2`, mas agora por legibilidade no admin, não por restrição técnica.

## Decisão 7 — as 17 decisões da reunião de 13/08 [IMPLEMENTADA — 2026-08-14]

Fonte: `..\reuniões\13-08\decisoes-pendentes.md` (respostas do usuário) traduzidas em
`..\reuniões\13-08\plano-implementacao.md`. Executada de ponta a ponta em 14/08.

### 7a · Exclusões (P1-P4)

| O que saiu | Migration | Motivo |
|---|---|---|
| `timesheet.produto_padrao` + chave única | `ati_acomp/0006` | O produto deixou de qualificar horas. Chave passou a `(funcionario, dt_timesheet, atividade)` — **mantém proteção** (opção A da P4). Conferido antes: 0 grupos duplicados no banco |
| `camf.evento_atividade_padrao` | `camf/0005` | Tabela de vínculo que dependia de `atividade_padrao`. Estava vazia (0 linhas) |
| `atividade.anexo`, `.categoria_atividade`, `.atividade_padrao` | `ati_orc/0007` | A `meta` passa a ser a única classificação da atividade |
| `ati_camf.atividade_padrao` e `.categoria_atividade` | `ati_camf/0007` | Catálogos que a meta substitui |

> ⚠️ **`ati_camf/0007` precisou de dependências explícitas** para `camf/0005` e `ati_orc/0007`.
> O autodetector do Django não ordena `DeleteModel` entre apps, e o MySQL recusa o `DROP TABLE`
> com FK viva (erro 3730). Bateu de verdade na primeira execução.

> ✅ **`produto` / `produto_padrao` / `indicador` / `indicador_padrao` ficaram intactos** (P5). O
> usuário vai popular `produto_padrao` à mão. **"Produto" = entrega de relatório ou compromisso
> firmado, não objeto físico** — registrado no glossário do `CLAUDE.md` da raiz.

### 7b · `espaco_participativo` reestruturado (P7-P14)

Migrations `ati_acomp/0007` e `camf/0006`, ambas **escritas à mão** — o autodetector pede default
interativo pros campos não-nulos novos, e a tabela estava vazia (0 linhas conferidas antes).

- `dt_hora` → **`dt_inicio` + `dt_fim`**, ambos `DateTimeField` (data e hora, P9)
- FK única `comunidade` → tabela **`espaco_participativo_comunidade`** com `num_pessoas` (P7)
- **`espaco_participativo_atividade`** — M:N de atividades secundárias (P8)
- **`espaco_participativo_profissional`** — função + quantidade (P11)
- 4 campos de texto novos: `municipio`, `encaminhamentos`, `demandas`, `origem_demanda` (P10)

**Duas decisões técnicas que o plano delegou explicitamente:**

1. **A FK direta `atividade` sobreviveu ao M:N**, como *atividade principal* (obrigatória, P12).
   As secundárias vão na tabela M:N. Motivo: a P12 exige atividade obrigatória, a CAMF precisa de
   um vínculo não-ambíguo pra cobrar preenchimento, e a `meta` continua saindo por
   `atividade → meta` (a P12 dispensa FK direta pra meta). O custo por meta continua vindo de
   `lancamento`, nunca daqui — a ambiguidade que a Josi quis eliminar não volta.
2. **`camf.comunidade` virou catálogo reutilizável** (P7): `plano` passou a **opcional** e a chave
   única foi de `(plano, nome)` para **`(nome, municipio)`**. A troca é obrigatória, não estética:
   com `plano` nulável, `(plano, nome)` deixaria de proteger — no MySQL dois `NULL` são distintos
   entre si, então a mesma comunidade sem plano entraria infinitas vezes. Município entra na chave
   porque nomes se repetem entre municípios ("Zona Rural", "Retiro").

### 7c · Catálogos populados (P7, P14)

`manage.py seed_espaco_participativo_catalogo`, a partir da planilha real do João.

- **`categoria_espaco_participativo`: 13 valores.** A planilha tem **18 distintos**, não os 12 que
  apareceram na reunião. A P14 pede "padronizar nos nomes mais usados": os sufixos "(Equipe
  Nacab)" caíram (são de uma ATI só, não cabem num catálogo da CAMF) e as variações de encontro
  regional foram agrupadas. Sobrou 1 a mais que os 12 previstos — "Reunião do Conselho Regional"
  (4 usos) é um nível real que não estava na lista abreviada.
- **`camf.comunidade`: 78 linhas** (76 da planilha + as 2 que já existiam, desvinculadas do plano).
  ⚠️ **O município é APROXIMAÇÃO**: a planilha traz município numa coluna multivalorada por linha
  ("Paraopeba, Caetanópolis"), então 66 dos 76 nomes coocorrem com mais de um município. Usamos a
  moda, e o nome entre parênteses quando existe ("Cachoeirinha (Esmeraldas)"). **Quem corrige é a
  NACAB ao receber o dump.**

### 7d · O importador está pronto, mas parado — e por quê

`manage.py importar_espaco_participativo` normaliza corretamente os três campos agregados
(comunidade, equipe executora e os **1.263 participantes** distintos batem com o esperado).
**Nenhuma das 390 linhas foi importada.**

`atividade` é obrigatória (P12). A planilha traz `atividade_plano` em 71 de 390 linhas (18%), como
**texto livre** — e os 9 valores distintos são do plano do ciclo **anterior** (PT07/2025:
"Formação sobre o Anexo 1.1", "Organização das comissões"). Nenhum casa com as 21 atividades reais
da NACAB no ciclo 2025-2027 (`MA04`..`MG00`, `MR01`..`MF00`).

Vincular seria inventar exatamente o dado que a Bárbara pediu pra parar de inventar. O comando
**recusa a importação** sem a coluna `codigo_atividade` preenchida (tem `--dry-run` pra inspeção),
e o PDF faz o pedido formal no bloco 4.

### 7e · `seed_demo` do Guaicuy removido (questão em aberto da P6)

`manage.py limpar_seed_demo` (com `--dry-run`). **50 linhas** apagadas, em 27 etapas ordenadas das
folhas pra raiz. **O banco tem exatamente 2 planos agora** — os dois reais da NACAB.

Dois aprendizados que valem pra qualquer limpeza futura:

1. **Filtro por travessia é reavaliado a cada uso.** `evento.objects.filter(evento_atividade__...)`
   devolve vazio depois que `evento_atividade` é apagado — o `evento` sobreviveria órfão. Todos os
   conjuntos são materializados por ID **antes** do primeiro delete.
2. **`comunidade` não é apagada, é desvinculada** (`plano = NULL`). Desde a P7 ela é catálogo
   reutilizável; o nome continua válido mesmo sem o plano de demonstração.

`popular_nacab_orc_v2` rodou depois: 18 metas, 21 atividades, 1.088 `orcamento_rubrica`, somas
batendo com `valor_contratado`, **0 atividades com meta PENDENTE**.

> O comando `popular_nacab_orc` (v1, que lia os PDFs de 2025) foi **apagado** — estava totalmente
> superado pelo v2, e quebraria com a saída de `atividade_padrao`/`categoria_atividade`.

### 7f · PDF expandido — blocos 5 e 6 (pedido do usuário, 14/08)

O PDF de 11 páginas foi aprovado ("ficou bom"), com um pedido: **destrinchar todas as tabelas de
`ati_orc` e `ati_acomp`, em ordem de principais mudanças, explicando a função de cada coluna e o
que foi alterado — como nos artifacts.** Feito: **20 páginas**, dois blocos novos.

- **Bloco 5 (`ati_orc`)**: 10 entradas. Ordem: `meta` (tabela nova) → `atividade` (a que mais
  mudou) → `orcamento_rubrica` → `orcamento_atividade` → `funcionario` → `rateio_planejado` →
  o que não mudou, resumido.
- **Bloco 6 (`ati_acomp`)**: 12 entradas. Ordem: `espaco_participativo` e as 3 tabelas novas →
  `timesheet` (chave única) → `participante` → `conta_bancaria` → `lancamento` → RH e herdadas.
- **109 colunas descritas**, cada uma com tarja `NOVO` (28) / `REMOVIDO` (5) / `ALTERADO` (4) ou
  travessão, mais chave única e um bloco "Atenção" por tabela quando há armadilha real.

Duas decisões de implementação que valem registro:

1. **O conteúdo mora em `_dicionario_tabelas.py`**, separado do `gerar_pdf_ati.py`. Texto e layout
   em arquivos diferentes: corrigir uma descrição não exige tocar no código do ReportLab, e o
   arquivo de texto é legível para quem não programa.
2. **A ordem é a da mudança, não alfabética.** É o que diferencia uma referência de trabalho de um
   dicionário: quem lê de cima para baixo encontra primeiro o que precisa reler.

Conferido por script que as colunas documentadas batem com o schema real — nenhuma coluna do banco
ficou de fora, e nenhuma coluna documentada deixou de existir.

### 7i · Correções do usuário no PDF + `.docx` editável (14/08, segunda rodada)

O usuário revisou o PDF e apontou **três erros meus de conteúdo**, todos da mesma raiz: eu
transformei um trabalho que **eu** fiz (popular o `ati_orc` da NACAB a partir das planilhas) numa
afirmação sobre o **processo da CAMF**, e escrevi o texto para ele em vez de para o TI da NACAB.

| O que eu tinha escrito | Por que estava errado |
|---|---|
| *"a CAMF preenchia o `ati_orc` lendo o PDF do plano de trabalho"* | **A CAMF não faz isso.** Eu inventei a partir do que eu mesmo fiz numa carga pontual |
| *"NOVIDADE DESTE CICLO: agora é a ATI quem popula estas tabelas"* | **Não existe essa novidade.** Repeti em 3 lugares do documento |
| *"instituicao/regiao/plano não vêm com dados — peça os IDs à CAMF"* | Decisão do usuário: **esses dados vão no dump**, com os IDs preenchidos |

**Corrigido**: as três passagens saíram do `gerar_pdf_ati.py` e do `_dicionario_tabelas.py`. O texto
sobre `ati_orc` passou a dizer apenas o que é verdade e o que importa — *"o preenchimento do
orçamento é responsabilidade da ATI"*.

**Cadastro base agora vai no dump** (`CADASTRO_BASE_SQL` em `gerar_dump_ati.py`): `regiao` (as 5,
catálogo fixo), `instituicao` (só a ATI de destino + a Entidade Gestora), `instituicao_regiao` e
`plano` (só os dela). O filtro existe porque mandar `instituicao` inteira entregaria à NACAB a
lista das outras assessorias. **PDF e DOCX listam exatamente os mesmos IDs**, lidos do banco na
hora de gerar — se divergissem, o Rodrigo leria um id que não existe no `.sql`.

**`manage.py gerar_docx_ati`** — mesmo conteúdo, em `.docx` editável, a pedido do usuário (o PDF
não dá pra corrigir à mão). Sai do mesmo `_dicionario_tabelas.py` e da mesma leitura do banco, então
os dois não divergem. Fluxo: gera o `.docx` → o usuário revisa no Word → o texto corrigido volta
pro `_dicionario_tabelas.py`, ou ele exporta o PDF final dali mesmo.

**Escopo fechado**: dump e documento são **só para a NACAB** (decisão do usuário nesta rodada). Os
comandos aceitam `--ati` para gerar para outra depois, mas o arquivo enviado agora é o dela.

> ✋ **A questão dos 2 planos vs. 8 foi levantada e encerrada nesta rodada.** O usuário perguntou
> por que eu proporia 2 planos por ATI. Levantei o custo real de tornar `plano` global — `plano`
> carrega `valor_contratado` próprio e 9 tabelas dependem dele para saber de quem é o dado, então
> `meta`/`atividade`/`orcamento_rubrica`/`conta_bancaria`/`rateio_planejado` ficariam sem dono e o
> `ati_orc` da NACAB teria de ser remigrado. **Decisão: fica como está** — um plano por ATI, com o
> valor contratado dela. Guaicuy, IBGP e ADAI simplesmente ainda não têm plano cadastrado; quando
> entrarem, a CAMF cadastra.

### 7j · Banco local espelhando o dump (`seed_igual_ao_dump`, 14/08)

Pedido do usuário: *"crie uma seed no banco local apenas com os dados que vc vai mandar para o
dump do nacab (...) porque aí eu vejo o que vc vai enviar"*. O banco local deixou de ser um
ambiente de trabalho com dado acumulado e passou a ser **a prévia exata do que a NACAB recebe**.

`manage.py seed_igual_ao_dump` — tem `--confirmar` (sem isso é modo seco) e recusa host que não
seja local. **1.612 linhas apagadas**; sobraram os 17 catálogos + o cadastro base da NACAB.

Conferido por script, tabela a tabela, contando as tuplas de `VALUES` do `.sql` contra o
`COUNT(*)` do banco: **21 tabelas com dado, 0 divergências**. Admin e portal seguem em 200.

| Sobrou no banco | |
|---|---|
| Catálogos da CAMF | `cbo` 2.694 · `rubrica_padrao` 23 · `cargo_padrao` 23 · `categoria_espaco_participativo` 13 · `camf.comunidade` 78 · e os demais |
| Cadastro NACAB | `instituicao` id=3 (+ Cáritas id=6) · `plano` ids 4 e 5 · `regiao` 5 · `instituicao_regiao` 1 |
| Vazio | **todo** `ati_orc` e **todo** `ati_acomp` |

> O `ati_orc` da NACAB (18 metas, 21 atividades, 1.361 linhas de orçamento) **foi apagado com
> aval do usuário** — ele não vai no dump, e mantê-lo faria o banco divergir do que o Rodrigo
> recebe. Volta a qualquer momento com `manage.py popular_nacab_orc_v2`, que lê as planilhas
> oficiais de 31/07 e é idempotente. **Nada se perdeu de verdade.**

Não são tocados: `auth_user`, grupos de permissão e o tema do admin — apagar isso derrubaria o
login.

### 7g · Smoke test

- `manage.py check` limpo, `makemigrations --check` sem pendências
- **155 de 156 telas do admin em 200** (78 models × changelist + add). A única falha é o
  `admin.LogEntry` do Django, que **proíbe criação manual de propósito** — não é regressão
- Portal com o login real `nacab`: dashboard, atividades e rh em 200
- Soma de `orcamento_rubrica` × `valor_contratado`: Anexo I.1 fecha ao centavo; Remanescente tem
  R$ 0,23 de diferença, que é **arredondamento pré-existente da planilha**, não desta rodada

## 🎯 Próximos passos — entrega de ORC (atualizado 2026-08-12)

**Mudança de prioridade (usuário, 2026-08-09)**: em vez de esperar as ATIs mandarem script de
orçamento, **é a própria CAMF quem vai popular `ati_orc.meta` (e possivelmente `atividade`)**
diretamente, usando os planos de trabalho oficiais como fonte — pra facilitar o trabalho das ATIs,
não pra esperar delas.

> 🔄 **ISTO MUDOU EM 13/08/2026 — leia antes de seguir.** A decisão P16 inverteu o combinado
> abaixo: *"ele vai popular as tabelas de ati_orc e depois vai enviar sempre as tabelas de
> ati_acomp"*. **A ATI passa a popular `ati_orc` também**, não só `ati_acomp`. O PDF enviado à
> NACAB já comunica isso como a principal mudança de processo do ciclo. O texto abaixo descreve o
> arranjo de 12/08 e fica por histórico — o que vale hoje é a Decisão 7.

**⚠️ Correção importante sobre "testar as tabelas ORC" (usuário, 2026-08-12)**: a formulação
anterior deste documento ("testar quando alguma ATI mandar um script real de ORC") estava errada.
**Nenhuma ATI vai mandar script de `ati_orc`, nunca** — não é um processo que vai existir. O que
de fato acontece:

- A **CAMF** (usuário) popula `ati_orc` inteiro (`meta`, `atividade`, `orcamento_atividade`,
  `orcamento_rubrica`, `rateio_planejado`, `funcionario`, `funcionario_custo`,
  `planejamento_atividade`) a partir dos planos de trabalho oficiais.
- As **ATIs** mandam script só das tabelas de `ati_acomp` (as 6 principais: `fornecedor`,
  `funcionario_cargo`, `funcionario_pagamento`, `timesheet`, `lancamento`, além de `funcionario`
  que é `ati_orc` mas populado pela ATI) — essas são as que "testamos" com script real de verdade
  (Decisão 4).
- **A relação entre as duas**: os scripts de `ati_acomp` que a ATI manda **dependem via FK** do
  que a CAMF já populou em `ati_orc` — `timesheet.atividade_id` e `lancamento` só rodam sem erro
  se a `atividade` referenciada já existir no banco. Ou seja, "testar as tabelas ORC" não significa
  "receber um script de ORC" — significa **preencher ORC primeiro**, pra que os scripts reais de
  `ati_acomp` (que são os que a ATI manda) tenham o que referenciar e rodem sem erro de FK. Isso
  já foi validado uma vez com dado fictício (ver Decisão 4, exemplo de `timesheet`/`lancamento`
  apontando pra atividade do `seed_demo`) — falta fazer com dado real de uma ATI.

**Plano imediato (usuário, 2026-08-12) — reunião com o Rodrigo (NACAB) em 2026-08-12 — ✅ CONCLUÍDO**:

1. ✅ **Login funcional pro NACAB, implementado e testado — telas próprias, não só o admin.**
   App novo `portal/` (só views/templates, sem models — schema continua nos apps existentes,
   mantém a decisão do `/grill-me` de não criar app novo pra tabela) com login real, dashboard,
   página de atividades e página de orçamento por rubrica, usando o design system documentado em
   `explicação/design_system_portal.md` (mesma paleta/componentes do protótipo `portal_ati_prototipo`,
   agora como HTML/CSS servido de verdade pelo Django, com dado real do banco, não mockup em
   memória do navegador). Rotas em `/portal/` (`login`, `dashboard`, `atividades`, `orcamento`).
   Escopo por instituição usa a mesma regra do `InstituicaoScopedAdminMixin`
   (`portal/views.py:instituicoes_do_usuario`). Testado de ponta a ponta: login certo/errado,
   as 3 páginas com dado real da NACAB, confirmado que não vaza nada do Guaicuy, logout
   funcionando, CSS servido corretamente pelo `runserver`.
   O Django admin (item abaixo) continua a via de acesso completa/edição; o `portal/` é a
   fachada visual só de consulta pra mostrar pro Rodrigo — pode virar a base da Fase 2 (telas de
   upload) mais adiante.
1b. ✅ **CRUD completo + upload CSV/SQL pras 6 tabelas que a ATI manda por script hoje**
   (`fornecedor`, `funcionario`, `funcionario_cargo`, `funcionario_pagamento`, `timesheet`,
   `lancamento`), implementado em 2026-08-12 dentro do app `portal/`. Arquitetura registry-driven
   (`portal/tabelas.py` define cada tabela uma vez — model, campos do form, FKs restritas por
   instituição, nome real da tabela pro SQL — e as views/templates são genéricas, não uma cópia
   por tabela):
   - **Tela de listar + criar/editar/excluir** (`portal/views.py:crud_list_view` etc.) — formulário
     dinâmico (`portal/forms.py`) com os FKs (funcionário, atividade, conta bancária, fornecedor)
     restritos às opções da própria instituição.
   - **Upload de CSV ou do script SQL que a ATI já monta** (`portal/views.py:upload_view`),
     passando pela mesma validação de qualquer jeito que o dado chegue.
   - **Segurança do upload (`portal/seguranca.py` + `portal/importador.py`) — o texto enviado
     NUNCA é executado como SQL contra o banco**, só tem os valores literais extraídos por um
     parser conservador (rejeita tudo que não reconhece com confiança) e gravados via Django ORM
     — elimina risco de injeção de SQL por definição, não por filtro. Camadas, nessa ordem: (1)
     bloqueia o arquivo inteiro se aparecer DELETE/DROP/UPDATE/TRUNCATE/ALTER/CREATE/GRANT/etc.
     em qualquer lugar do texto; (2) só aceita instrução do tipo INSERT (via `sqlparse`); (3) a
     tabela do INSERT precisa bater com a da página; (4) toda FK (funcionário, atividade, conta
     bancária, fornecedor) precisa existir E pertencer à instituição de quem está logado; (5)
     `instituicao_id` explícito (quando a tabela tem esse campo) também precisa ser o do usuário
     logado; (6) `id` explícito que já existe no banco é rejeitado (upload nunca sobrescreve); (7)
     duplicidade de `unique_together` é checada contra o banco E dentro do próprio arquivo. Só
     entra alguma coisa no banco se **todas** as linhas passarem em tudo — tudo ou nada, numa
     transação.
   - **Achado real durante o teste**: o Django, por padrão, **pula a validação de `unique_together`
     quando um dos campos da combinação foi excluído do formulário** — é o caso de `instituicao`
     aqui (setado automático, não aparece no form). Sem perceber isso, dois fornecedores com o
     mesmo CNPJ estouravam `IntegrityError` cru do MySQL em vez de mensagem amigável — corrigido
     com uma validação manual de `unique_together` em `portal/forms.py` (mesma correção também
     evita o problema idêntico em `funcionario`, que tem a mesma estrutura).
   - Testado de ponta a ponta como o Rodrigo (NACAB) veria: criar/editar/excluir fornecedor,
     CNPJ duplicado rejeitado (form e upload), FK de outra instituição forçada via POST direto
     (bypass do dropdown) rejeitada, SQL com DELETE embutido rejeitado sem gravar nada, upload de
     tabela errada rejeitado, reenvio do mesmo script (ID já existente) rejeitado sem sobrescrever,
     CSV com dado inválido rejeitado sem erro 500.
2. ✅ **Controle de acesso por ATI aplicado no admin também (login funcional "de base"), implementado e testado.**
   Descoberta: o desenho já existia desde 2026-08-07 (`usuario_instituicao` + grupos "CAMF"/"ATI"
   + `InstituicaoScopedAdminMixin`, ver `system_design.md`) mas nunca tinha sido aplicado a
   nenhuma tela — só precisava ligar. Aplicado em **todos os `ModelAdmin` de `ati_orc` e
   `ati_acomp`** (não só as 8 tabelas de orçamento — o grupo "ATI" já tinha permissão em
   `ati_acomp` inteiro, então escopar só `ati_orc` deixaria salário/lançamento financeiro de
   outras ATIs visível pra um login "ATI", o problema de privacidade que a Josi levantou).
   Usuário real criado: `nacab` (staff, grupo ATI, vinculado só à instituição NACAB via
   `usuario_instituicao`) — credenciais com o usuário (fora deste documento). Testado com
   `django.test.Client` simulando login: não enxerga `atividade`/`funcionario` de outra
   instituição. Limitação conhecida e aceita: a sidebar de `list_filter` ainda lista nome de
   plano de outras instituições (vazamento de metadado, não de dado — ver `system_design.md`).
3. ✅ **`ati_orc` completo da NACAB populado**, a partir dos dois planos de trabalho oficiais
   reais dela (`ATI Paraopeba Nacab_Plano_Anexo I.1_2025.pdf` + `_Remanescente Acordo_2025.pdf`).
   Comando `python manage.py popular_nacab_orc` (idempotente, `ati_camf/management/commands/`).
   Resultado: **2 planos** (Anexo I.1 — R$ 20.857.956,44 — e Remanescente Acordo — R$
   6.563.412,34), **24 metas** (18 + 6, extraídas das seções "Metas/Entregas finais" de cada
   documento), **33 atividades** (17 + 16, com `anexo`/`regiao`/categoria preenchidos),
   **orçamento por rubrica** rateado nos 22 meses do ciclo (ago/2025-mai/2027), soma batendo com
   o valor contratado de cada plano (a menos de R$0,01, diferença já existente no PDF original).
   **Limitações documentadas na própria docstring do comando** (ler antes de mostrar em
   produção): (a) vínculo atividade↔meta não confirmado — toda atividade está ligada a uma meta
   "placeholder" (`codigo_local='PENDENTE'`) até validar com a NACAB, as metas reais existem mas
   soltas; (b) `categoria_atividade`/`atividade_padrao` são aproximação por leitura de conteúdo,
   não confirmados; (c) orçamento mensal é rateio uniforme do total (não é o cronograma real —
   esse veio ilegível na extração do PDF); (d) `orcamento_atividade` (granular por atividade) não
   populado, só `orcamento_rubrica` (nível do plano); (e) `funcionario`/`funcionario_custo`/
   `rateio_planejado`/`planejamento_atividade` não populados (não tem dado de RH nomeado no plano
   de trabalho). **Achado de schema pra discutir**: o eixo "Anexos I.3 e II" do plano
   Remanescente não tem valor equivalente exato em `ANEXO_CHOICES` (só existe `anexo_i3`/
   `anexo_i3_i4`, nada pra "Anexo II" isolado) — usei `anexo_i3_i4` como aproximação.
   **Decisão tomada com o usuário**: `tipo_plano` do plano "Remanescente Acordo" = "Participação
   Informada" (aproximação consciente — o plano cobre mais que só PI, mas o catálogo de 3
   valores não tem opção melhor).

### ✅ 3b. `ati_orc` da NACAB REPOPULADO das planilhas oficiais (2026-08-12, mesmo dia)

**O item 3 acima está superado.** O usuário entregou, em `documentos-orcamento/NACAB/`, as
**planilhas oficiais de 31/07/2026** — fonte muito melhor que os PDFs de 2025 usados antes.
Decisão dele: *"versão vigente, substitui tudo"*. Novo comando:
`python manage.py popular_nacab_orc_v2` (o antigo `popular_nacab_orc` fica como histórico).

**O que as planilhas trouxeram que os PDFs não tinham:**
- `202607_Planilha de atividades e metas do Anexo I.1.xlsx` — coluna `META` preenchida por
  atividade. **É isto que resolve o placeholder**, de forma documental, sem dedução.
- Códigos reais de atividade que a própria NACAB usa: `MA04`, `MR01`, `MF00`, `MG00` — não os
  `1A`/`1R` que tínhamos inventado ao ler PDF.
- Orçamento real mês a mês por rubrica (10 grupos, ~60 sub-rubricas) — não rateio uniforme.
- Orçamento por atividade/mês (aba própria) — `orcamento_atividade` estava com 2 linhas.

**Divergências encontradas (o dado antigo estava desatualizado, não errado):**

| | Antes (PDF 2025) | Agora (planilha 31/07/2026) |
|---|---|---|
| Anexo I.1 | R$ 20.857.956,44 | **R$ 13.918.612,41** |
| Remanescente | R$ 6.563.412,34 | **R$ 1.963.610,49** |
| Período | ago/2025–mai/2027 (22 meses) | **mai/2026–mai/2027 (13 meses)** |
| Atividades A.I.1 | 17 inventadas | **13 reais** |
| Atividades Remanesc. | 16 inventadas | **8 reais** |
| Metas | 19 + 7 | 12 + 6 |
| `orcamento_rubrica` | 418 | **1.090** |
| `orcamento_atividade` | 2 | **275** |
| Atividades com meta `PENDENTE` | **33** | **0** |

**Conferência**: a soma de `orcamento_rubrica` bate com o `valor_contratado` de cada plano ao
centavo. `orcamento_atividade` diverge R$ 0,11 (Anexo I.1) e R$ 0,13 (Remanescente) — arredondamento
da própria planilha, não erro de importação.

**Achado técnico → virou Decisão 6 (corrigido)**: `atividade.descricao` era `unique=True`
**global**, redundante com o `unique_together (plano, descricao)` que já existia. Como `MF00`/
`MG00` aparecem nos dois planos da NACAB com o mesmo nome, a importação estourou
`IntegrityError`. Corrigido — ver Decisão 6 abaixo.

**Limitações que permanecem** (documentadas na docstring do comando):
(a) `atividade_padrao`/`categoria_atividade`/`classificacao_atividade` continuam sendo
aproximação — a planilha só diz "Atividade para realização da meta N". **Quem corrige é a própria
NACAB ao receber o dump** (decisão do usuário: é exatamente por causa dessas confusões que o
preenchimento fica com a ATI);
(b) o plano Remanescente não tem planilha de metas equivalente — as 6 metas vêm do PDF e o
vínculo `MR0N`→meta N é hipótese (a numeração casa), registrada na observação de cada atividade;
(c) `funcionario`/`funcionario_custo`/`rateio_planejado` não populados — a planilha traz rateio
**62%/8%/30%** (Anexo I.1 / Remanescente / Processo) mas por **cargo**, não por pessoa nomeada, e
`rateio_planejado` exige FK de funcionário.

Testado: dry-run antes de gravar, conferência de somas, smoke test do admin (5 telas, 200) e do
portal com o login real `nacab` (3 telas, 200). Rodado **só no banco local** (`localhost:3307`,
`monitoramento_ati_2025_2027`, confirmado por `SELECT DATABASE()` antes de executar).

### 🔴 Demandas novas — validação com a NACAB (definidas com o usuário, 2026-08-12)

**Prioridade máxima.** A NACAB valida o banco novo primeiro; só depois falamos com Guaicuy, IBGP e
ADAI — não é paralelo. Detalhe e escopo completo no painel da raiz (`..\demandas.md`, Frente 1).

> 🔀 **CONFLITO A RESOLVER (2026-08-12, fim do dia)** — o escopo do item 26 abaixo foi definido
> de manhã como "schema + catálogos, **sem dado nenhum** da NACAB". Na reunião da tarde, o
> **Rodrigo pediu o contrário**: quer o banco espelho **com o orçamento já preenchido**, pra ver
> a estrutura funcionando com dado real dele. Palavras dele: *"a gente cria um banco idêntico...
> a gente mantém ele sempre sincronizado, e aí é bom pra gente entender como é a estrutura."*
> Também confirmou que a **NACAB usa MySQL** — o dump roda sem adaptação de sintaxe.
> **Decidir antes de gerar.**

- [ ] **26. Dump de schema + catálogos pra NACAB.** Um `.sql` com `CREATE DATABASE` no topo,
      estrutura completa dos 4 apps e os **catálogos de `ati_camf` populados** (`rubrica_padrao`,
      `cargo_padrao`, `cbo`, `classificacao_rh`, categorias, situações, tipos de evento,
      `categoria_espaco_participativo`, `estados`, `bancos`, `competencias`). **Sem
      `instituicao`, sem `regiao`, sem `plano`, e sem nenhum dado da NACAB** — o `ati_orc` que
      populamos dela **não vai junto** (decisão explícita do usuário: já validou com o Rodrigo e
      não precisa subir com esses dados). Gerar fora da pasta do repo (`*.sql` é gitignored) e
      conferir que nada de `auth_user`/`usuario_instituicao`/dado pessoal vazou junto.
- [ ] **28. Tratamento de lançamento de receita** — achado da reunião com a NACAB (2026-08-12,
      síntese em `..\reuniões\reuniao_nacab_12_08_2026\resultado.md`). O banco só comporta
      despesa; a NACAB precisa excluir receitas antes de mandar o script. Receita existe de
      verdade: adiantamento de campo devolvido, empréstimo entre regiões, depósito de parcela de
      repasse. **Consequência real**: divergência quase mensal entre o realizado do banco e o
      apurado pela Ernst & Young. Encaminhamento: (a) verificar se `lancamento.indica_dispendio`
      já cobre o caso antes de propor coisa nova; (b) se não, rubrica de devolução/reembolso —
      Carlos achou viável, **mas quer validar com a Josi antes**.
- [ ] **29. Combinados de processo com a NACAB** — reunião semanal fixa de 15-30 min (manhã, não
      segunda; falta marcar o dia); reunião com o financeiro deles pro orçamento (Rodrigo
      articula); formalizar envio por pasta do Drive em vez de e-mail (já existe uma
      compartilhada — o Rodrigo levantou que e-mail é inseguro pra dado sensível).
- [ ] **27. PDF explicativo pro Rodrigo (NACAB).** Três blocos: (a) **de-para banco antigo →
      novo** — o que sumiu (booleanos de anexo, tabelas `*202301`), o que nasceu (`meta`,
      `atividade.anexo`, `atividade.regiao`, `rateio_planejado`, `instituicao_regiao`,
      `avaliacao_desempenho_ati`, `conta_bancaria.finalidade`, espaços participativos), o que
      mudou de granularidade (semestre → mês); (b) **como montar o script SQL agora** — as 6
      tabelas, ordem de envio, FKs que precisam existir antes, exemplo real de `INSERT`, passo a
      passo de restauração do dump, e **a faixa de ID da NACAB: bloco 2, 2.000.001+** (pedido
      explícito do usuário); (c) **meta ↔ atividade** — a regra "uma atividade, uma única meta",
      por que a CAMF exige, e como ele confere. **Não incluir o `portal/`** — o Rodrigo não vai
      usar por enquanto. Precisa explicar por que instituição/região/plano não vêm no dump (são
      criados pela CAMF). Material reaproveitável: `explicação/orcamento.md`,
      `reuniao/apresentacao.md`, e a página visual meta↔atividade do Guaicuy.

Próximos passos (não urgentes pra reunião de amanhã):
- Levar as limitações acima pro Rodrigo — em especial o vínculo atividade↔meta e a categorização
  por aproximação — e corrigir com o que ele confirmar ao vivo.
- Decidir se `anexo` precisa se propagar pra `orcamento_atividade`/`orcamento_rubrica` (ver
  Decisão 5, "o que ainda não está resolvido").
- Popular `ati_orc` das outras 3 ATIs (Guaicuy, IBGP, ADAI) do mesmo jeito, reaproveitando o
  padrão do comando `popular_nacab_orc`.
- Corrigir a falha de metadado no `list_filter` antes de dar login real pra mais gente (não é
  urgente com só a NACAB usando).
- Só depois disso tudo, considerar produção (item 25 do checklist — nunca sem confirmação
  explícita).

## Fora de escopo por agora

- Melhorias de UX do admin além do necessário para os cadastros novos.
- Sistema de monitoramento de metas integrado ao Django (Fase 4 — depois do básico e dos espaços
  participativos).
- Frontend próprio.
- Migração do processo "ATI manda SQL, roda direto em produção" para algo mais seguro — já foi
  levantado (inclusive pelo próprio João, que concorda que é arriscado), mas a decisão
  institucional por enquanto é manter assim.
- Dashboard público de transparência (ideia do João de mapa/dashboard no site da CAMF) — visão
  de longo prazo, não prioridade agora.
- Migrar/importar dado histórico do banco antigo (`monitoramento_ati`) pra este banco novo — não
  combinado, e o próprio João avaliou que não é necessário (dados de espaços participativos, por
  exemplo, já existem fora do banco desde 2023 de qualquer forma).

## Perguntas em aberto

Perguntas institucionais que só o diretor do projeto pode responder (Ofícios Conjuntos IJs,
versão completa do Modelo de Avaliação R1/R2, fórmula de nota, etc.) continuam centralizadas em
`..\monitoramento-ati\reuniões\perguntas.md`, no repo de referência — não duplicadas aqui.

## Log de decisões

- 2026-08-05 — Confirmado: prioridade é estrutura de banco pronta antes de refinar admin.
- 2026-08-05 — Lidas transcrições de reunião (João, apresentação do sistema de monitoramento,
  plano de trabalho/cronograma). Descoberto o prazo crítico (Carlos sai dia 17), a ordem de
  prioridade (banco → espaços participativos → monitoramento de metas), e evidência sobre a
  Decisão 0 (João acha o banco atual mal feito, Poeri deu aval institucional pra banco novo ou
  híbrido).
- 2026-08-06 — **Sessão `/grill-me` da Fase 1 concluída** (ainda dentro do repo de referência,
  antes do pivô). Escopo da Fase 1: itens 5, 6, 7, 8, 10, 11, 12, 13 da Decisão 2. Decisões de
  schema fechadas: banco `monitoramento_ati_2025_2027` no mesmo servidor; tabelas novas nos apps
  existentes; `tipo_plano` com 3 valores; `meta` mínima + FK direta em `atividade`;
  `rateio_planejado` simples; orçamento `ano`+`mes`; `instituicao_regiao` com vigência; Entidade
  Gestora como campo `tipo` em `instituicao`; participante como chave composta (Fase 3);
  `avaliacao_desempenho_ati` e `finalidade` em `conta_bancaria` como achados extra dos ofícios.
- 2026-08-06 — **Pivô de arquitetura**: usuário confirmou que o repositório `monitoramento-ati`
  é só uma cópia de referência da produção atual, não o lugar de implementação. Decisão: criar
  projeto Django novo (`monitoramento-ati-2025-2027`, este repositório), do zero, com os models
  já limpos desde o primeiro migration, mesma infraestrutura (servidor MySQL/MariaDB
  compartilhado, banco separado). App structure preservada (`ati_camf`/`ati_orc`/`ati_acomp`/
  `camf`).
- 2026-08-06 — Scaffold do projeto novo, `models.py`/`admin.py` dos 4 apps escritos com os cortes
  e adições da Fase 1, `makemigrations`/`migrate` rodados com sucesso (zero bugs de dependência,
  diferente do repo de referência), smoke test local (`check`/`runserver`/admin) passando. Ver
  checklist acima pro que falta antes de produção.
- 2026-08-07 — Validado com scripts SQL reais do Guaicuy (Decisão 4), `db_default` corrigido em
  66 campos, blocos de ID por ATI confirmados empiricamente, catálogos pequenos realinhados com
  produção (achado crítico — ver Decisão 4, achado 2, e `orcamento.md`), Fase 3 (espaços
  participativos) implementada, `usuario_instituicao`/grupos de permissão preparados
  (`system_design.md`), reunião de validação com Josi/Carlos trouxe a correção de escopo (Poeri
  quer banco de orçamento primeiro).
- 2026-08-08 — **Sessão prática com o Carlos** (transcrição em `reuniao_carlos_paulo.md`).
  Resolveu 8 das 9 perguntas do roteiro (`reuniao_carlos_perguntas.md`) e confirmou a lista final
  de tabelas ORC (`atividade`, `meta`, `orcamento_atividade`, `orcamento_rubrica`,
  `rateio_planejado`, `funcionario`, `funcionario_custo`, `planejamento_atividade` — `indicador`/
  `indicador_atividade` confirmados não usados). Trouxe um achado estrutural real: `Participação
  Informada` referencia anexos específicos, `plano.tipo_plano` não é granular o suficiente —
  **Decisão 5**, campo `atividade.eixo` implementado. Blocos de ID pra IBGP (6) e ADAI (8)
  decididos ao vivo com o Carlos, substituindo nossa sugestão anterior. Reunião de validação com
  uma ATI de verdade (Rodrigo, NACAB) marcada pra 2026-08-09 9h — próximo passo real.
- 2026-08-09 — **Correções do usuário sobre a síntese da reunião com o Carlos**: campo renomeado
  de `eixo` pra `anexo`; novo campo separado `atividade.regiao` criado (usuário rejeitou a sugestão
  do Carlos de usar `plano` pra região); blocos de ID de IBGP/ADAI revistos com dado real da base
  espelho local (query direta, não confiar de cabeça no Carlos) — NACAB confirmada como bloco único
  (2), decisão final IBGP=bloco 1, ADAI=bloco 5 (Região 2 colidiria com o bloco real da NACAB).
  Confirmado que quem vai popular `ati_orc.meta`/`atividade` é a própria CAMF, a partir dos planos
  de trabalho oficiais — não é mais um processo de esperar script de ATI. Instrução explícita do
  usuário: não iniciar a população de meta real nem commitar essas mudanças ainda.
- 2026-08-12 — **Organização do workspace + repopulação da NACAB + Decisão 6.** (a) Criados
  `CLAUDE.md` e `demandas.md` no nível da raiz (`..\`), painel das 4 frentes; os itens 1-23 do
  checklist da Fase 1 foram arquivados em `HISTORICO_FASE1.md`. (b) Material da reunião de 13/08
  com Poeri e Josi montado em `..\reuniões\13-08\` — inclui `catalogo.md`, documentação do
  `ati_camf` que não existia. (c) **`ati_orc` da NACAB repopulado** a partir das planilhas
  oficiais de 31/07/2026 (`documentos-orcamento/NACAB/`), substituindo o que tinha sido extraído
  por aproximação dos PDFs de 2025 — decisão do usuário: "versão vigente, substitui tudo". As
  planilhas trazem a coluna `META` preenchida, o que **zerou os 33 placeholders `PENDENTE`**.
  Valores corrigidos (Anexo I.1 R$ 20,8mi → R$ 13,9mi; período 22 → 13 meses), `orcamento_rubrica`
  418 → 1.090 linhas, `orcamento_atividade` 2 → 275, somas batendo ao centavo com o contratado.
  Comando novo `popular_nacab_orc_v2` (o antigo fica como histórico). (d) **Decisão 6**: removido
  o `unique=True` global de `atividade.descricao` (migration `ati_orc/0006`), que impedia duas
  ATIs de terem atividades com o mesmo nome. (e) Confirmado com o usuário que **cada ATI presta
  contas na taxonomia de rubrica dela** — a comparação entre ATIs é no total do plano, então o
  desenho `nivel_1/2/3` + `rubrica_padrao` está correto como está e **não precisa de mudança
  estrutural**; registrado em `system_design.md`.
- 2026-08-12 (tarde) — **Reunião com a NACAB** (Rodrigo/TI + Sarah/BI, com o Carlos). Transcrição
  e síntese em `..\reuniões\reuniao_nacab_12_08_2026\`. Primeira conversa técnica direta com quem
  monta o script do lado da ATI. Resultados: (a) **o Rodrigo pediu o banco espelho antes de eu
  propor** — e quer com o orçamento preenchido, o que conflita com o escopo do item 26 definido
  de manhã (ver aviso acima do item); (b) **NACAB usa MySQL**, dump roda sem adaptação; (c)
  portal aprovado **em parte** — CSV é "muito bom", mas cadastro item a item só serve pra
  `funcionario` (admissões/demissões, poucas por mês); pra lançamento e timesheet "não vai ser
  prático, os arquivos são muito grandes"; (d) **demanda nova**: lançamento de receita não tem
  onde entrar (item 28); (e) reunião semanal fixa combinada (item 29); (f) as mudanças do
  orçamento **não preocupam a NACAB** — "no orçamento é bem tranquilo, não teve muita mudança
  não"; (g) eles vão regerar todos os scripts de maio pra cá de qualquer forma, porque estão
  trocando de ERP — nosso banco novo não cria retrabalho extra, pega carona; (h) confirmado
  início em **maio/2026 sem retroativo**, batendo com as planilhas oficiais usadas na carga.
- 2026-08-13 — **Duas reuniões. O banco foi VALIDADO pelo Poeri e pela Josi** (manhã), com
  pedidos de simplificação; e o **finalístico (João + Bárbara)** à tarde mudou o rumo do espaço
  participativo. Registro completo em `..\reuniões\13-08\` (`resultado.md` com as respostas do
  usuário item a item, `finalistico_ti.md` com a transcrição, `grill-me.md` com o que falta
  decidir).

  **Decidido (ainda NÃO implementado)**: excluir `atividade.anexo` (o Carlos estava na reunião e
  não objetou, apesar de ter sido ele quem pediu na Decisão 5), excluir `categoria_atividade` (a
  `meta` passa a dar essa granularidade) e excluir `atividade_padrao` (meta é o novo padrão —
  exige recarregar a NACAB). `produto`/`indicador` ficam em **stand-by**, não escondidos: o
  finalístico está redesenhando isso agora (a Bárbara: as metas atuais misturam
  meta/produto/indicador conceitualmente, e a Carol está na "qualificação das metas").
  `cbo` fica **e será populado**. `instituicao_regiao`, `instituicao_evento`, `plano_parcela` e
  `evento` ficam como estão.

  **Achados da planilha real do João** (`documentos-equipe/finalistico_espaco_participativo/`,
  390 espaços da NACAB): (a) **1.263 participantes únicos já identificados** — o
  `id_participantes` da Fase 3 já existe preenchido; (b) 🔴 **o vínculo espaço↔atividade está em
  só 18% das linhas, e é texto livre, não ID** — a correlação finalístico↔financeiro que todos
  querem ainda não é possível; (c) `comunidade` vem como **várias por espaço, com nº de pessoas
  cada** — nossa FK única não comporta; (d) campos que não temos e estão bem preenchidos:
  `encaminhamentos` (89%), `demandas` (91%), `origem_demanda` (100%), `equipe_executora` com
  função+quantidade; (e) 43 de 390 espaços atravessam mais de um dia, então `dt_hora` sozinho não
  basta.

  **Bloqueante pro espaço participativo**: definir **quem sobe o dado** — a ATI direto (formato
  cru, cada uma manda diferente) ou o João continua tratando em Python e sobe o consolidado. São
  schemas diferentes. Ver `grill-me.md`, P6.
