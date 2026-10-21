# Documentação do sistema — Monitoramento ATI 2025-2027

> **Para quem chega agora** (João, ou qualquer sessão de Claude nova): leia este arquivo inteiro
> antes de tocar em código. Ele explica **como o sistema funciona e por quê**. O `demandas.md`,
> nesta mesma pasta, é o **log cronológico de decisões** — o que falta, o que já foi decidido mas
> não implementado, o histórico de reuniões. Os dois se complementam: aqui é "como construímos",
> lá é "o que decidimos e quando". Quando os dois divergirem sobre um detalhe técnico, **o código
> vence** — confira antes de assumir.
>
> ⚠️ **Nota sobre onde este arquivo mora**: até 03/09/2026 a documentação do projeto vivia fora
> deste repositório (no workspace local do Paulo), de propósito — a ideia era manter o repo só com
> código, porque ele vai para a VM de produção. Em 07/10/2026 o Paulo decidiu trazer este arquivo e
> o `demandas.md` de volta para dentro do repo, como **exceção pontual**, para o João conseguir
> puxar por `git pull` e discutir com o próprio Claude dele. Se isso incomodar o fluxo de deploy,
> vale revisitar.

---

## 1. O que o sistema é, em uma frase

Django que registra o que as **ATIs** (Assessorias Técnicas Independentes) planejam e executam no
acordo de reparação de Brumadinho, ciclo 2025-2027, para a **CAMF** (Câmara de Acompanhamento)
conferir. Cada ATI tem um plano de trabalho → metas → atividades → orçamento mês a mês → RH/folha
→ lançamentos financeiros → (agora) relatório mensal finalístico e espaços participativos.

**Pilha**: Django 5.1 · MySQL 8 · Python 3.12.

## 2. Quem usa o sistema

| Quem | O que vê/faz |
|---|---|
| **ATI** (uma conta por pessoa, ex. `rodrigo.nacab`) | Só o dado da própria instituição, pelo **portal** (`/portal/`). Preenche orçamento, RH, financeiro, espaço participativo e (em construção) o relatório mensal finalístico |
| **CAMF** (equipe interna) | Vê todas as ATIs, pelo **admin** (`/admin/`) e por telas específicas do portal (ex. "Preenchimento das ATIs", revisão) |
| **Claude / Paulo** | Implementa, não decide schema sozinho — toda mudança de tabela que afeta as ATIs passa por aprovação explícita (ver seção 8) |

O escopo por instituição é **filtro de queryset**, não de tela — vale no portal e no admin
(`portal/seguranca.py`, `InstituicaoScopedAdminMixin`). Uma pessoa da ATI nunca recebe dado de
outra ATI, nem por querystring/URL manipulada.

## 3. Os 5 apps e o que cada um guarda

| App | Papel | Tabelas típicas |
|---|---|---|
| `ati_camf` | Catálogo/base — "lookup", não "movimento". Entidades mestre e listas fixas | `instituicao`, `plano`, `regiao`, `rubrica_padrao`, `cargo_padrao`, `cbo`, `situacao_atividade`, `classificacao_atividade` |
| `ati_orc` | **O planejado** pela ATI | `meta`, `atividade`, `orcamento_rubrica`, `orcamento_atividade`, `funcionario`, `funcionario_custo`, `rateio_planejado`, `planejamento_atividade` |
| `ati_acomp` | **O executado** pela ATI | `fornecedor`, `funcionario_cargo`, `funcionario_pagamento`, `timesheet`, `lancamento`, `conta_bancaria`, `espaco_participativo` (+ 4 tabelas de apoio), `participante` |
| `camf` | O que a **própria CAMF** registra ao acompanhar (não é dado que a ATI envia) | `evento`, `avaliacao_desempenho_ati`, `meta_padrao_monitoramento`, `criterio_qualidade_meta`, `registro_entrega` (+ evidência/vínculos/`registro_entrega_historico`), `comunidade`, `grupo_social` |
| `portal` | Telas para a ATI preencher os próprios dados. **Sem models** — só views/forms/templates | — |

Regra de ouro de organização: tabela nova entra no app por **tema** (planejado/executado/CAMF),
nunca um app novo por ciclo. Um app novo só se justifica por domínio funcional genuinamente
distinto (decisão registrada, `/grill-me` Q3).

### 3.1 Planejado × Executado — não confundir

- `ati_orc` é o que a ATI **disse que vai fazer** (orçamento, metas).
- `ati_acomp` é o que **de fato aconteceu** (lançamento financeiro, timesheet, espaço
  participativo realizado).
- Os dois se **comparam** (orçado × realizado), nunca se somam como se fossem a mesma coisa.
- Dentro do próprio orçamento, `orcamento_rubrica` (por tipo de despesa) e `orcamento_atividade`
  (por atividade) também descrevem **o mesmo dinheiro por dois eixos** — não se somam entre si,
  se conferem. Um relatório que soma as duas conta o orçamento em dobro.

## 4. Glossário de domínio

| Termo | Significado |
|---|---|
| **ATI** | Assessoria Técnica Independente — executa o plano de trabalho numa região |
| **CAMF** | A instituição que fiscaliza as ATIs |
| **Plano** | Um documento de plano de trabalho aprovado. Desde 15/09/2026 tem `regiao` própria — o Guaicuy tem **4 planos** (um por tipo × região), as outras 3 ATIs têm 2 cada (Anexo I.1 + Participação Informada) |
| **Meta** | O que precisa ser entregue. Numeração **local a cada ATI** (meta 1 da IBGP ≠ meta 1 da NACAB) |
| **Atividade** | Unidade de execução. Regra forte: **uma atividade pertence a uma única meta só** — é o que permite somar custo por meta. Quando uma atividade "atende" mais de uma meta na prática (caso do Guaicuy), a solução é **duplicar a linha de atividade**, uma por meta, e usar o `timesheet` para apropriar o esforço real a cada uma — não afrouxar a FK |
| **Rubrica** | Categoria de despesa. Cada ATI usa a própria taxonomia em 3 níveis (`nivel_1/2/3`); `rubrica_padrao` é a classificação grossa da CAMF, só para somar entre ATIs |
| **Espaço participativo** | Granularidade abaixo de atividade: reunião de conselho, comissão, visita técnica, atendimento |
| **Bloco de ID / bloco de milhão** | Cada ATI tem uma faixa de 1 milhão de IDs reservada — ver seção 5 |
| **Timesheet** | Apuração de horas por pessoa/dia/atividade. Obrigatório neste ciclo |
| **Relatório mensal** | Tela finalística nova (Fase 4) onde a ATI registra, por meta/mês, situação, evidências e vínculos com atividade/espaço participativo — ver seção 7 |

## 5. Bloco de ID por ATI — a convenção mais importante do sistema

Cada ATI usa uma faixa de **1.000.000 de IDs** reservada, consistente em toda tabela que ela
popula (via script SQL ou pelo portal): `atividade`, `meta`, `orcamento_rubrica`,
`orcamento_atividade`, `fornecedor`, `funcionario`, `timesheet`, `lancamento`,
`espaco_participativo`.

| ATI | Bloco | Faixa de ID |
|---|---|---|
| **ADAI** | 1 | 1.000.001 – 1.999.999 |
| **NACAB** | 2 | 2.000.001 – 2.999.999 |
| **Guaicuy** | 4 | 4.000.001 – 4.999.999 |
| **IBGP** | 5 | 5.000.001 – 5.999.999 |

Fonte única no código: `ati_camf/blocos.py` (`BLOCOS`, `TAMANHO`, `faixa()`). **Nunca redigite o
número em um comando novo** — importe de lá. Isso já foi bug real uma vez (IBGP e ADAI saíram
trocados em três lugares diferentes por terem sido digitados à mão).

**Nunca deixe dado de ATI (real ou fictício) cair em auto-increment.** O portal atribui o próximo
id livre do bloco automaticamente (`portal/ids_bloco.py`); um script que a ATI manda por fora tem
que trazer o `id` explícito dentro do bloco dela, e a validação de envio recusa id fora da faixa
ou da faixa de outra ATI.

## 6. O portal — como a ATI preenche dado

`portal/tabelas.py` é um **registro declarativo**: uma entrada por tabela que a ATI preenche,
descrevendo campos do formulário, exemplo de valores, FKs restritas à própria instituição, e a
tabela SQL real (para validar scripts). A partir desse registro, as views genéricas de
`portal/views.py` oferecem **4 formas de entrada**, todas levando ao mesmo lugar (gravação via
Django ORM, nunca execução direta de SQL):

1. **CRUD manual** — formulário linha a linha.
2. **Grade tipo planilha** (`portal/grade.py`) — cola direto do Excel. Usada quando "uma linha da
   tela" não é "uma linha do banco" (ex.: orçamento mês a mês — uma rubrica com 12 colunas de mês
   vira 12 linhas no banco). `GradeMeses` declara a explosão.
3. **Upload de arquivo** (`.xlsx`/CSV) — `portal/importador.py` lê e valida linha a linha.
4. **Upload de script SQL** que a própria ATI já monta — `portal/seguranca.py` recusa qualquer
   comando que não seja um `INSERT` reconhecido (bloqueia `ALTER`, `DROP`, `DELETE` e outros 19
   comandos), confere dono, duplicidade e tipos, e só grava com **zero erros, tudo ou nada**.
   **O script nunca é executado** — é parseado e os valores são gravados pelo ORM.

**Regras de conteúdo e avisos (21/10/2026).** Depois de só-INSERT e FK real (que já resistiam a
21 ataques), cada linha passa por `portal/regras_tabelas.py`: mês 1-12, ano e datas no ciclo
2025-2027, nada negativo (nem em `lancamento`), percentual até 100, fim depois do início, meta do
mesmo plano da atividade, atividade com código, CNPJ válido (numérico ou o **alfanumérico** emitido
desde jul/2026), UF e CEP; e, somando o lote com o banco, 24 h por dia no timesheet, rateio até
100%, orçamento até o valor contratado do plano. Isso é **ERRO** (bloqueia, "o arquivo não foi
enviado — corrija e envie de novo", erro repetido agrupado). **AVISO** (grava e avisa): fora de
época, data futura, orçamento das atividades que não fecha com a rubrica, horas planejadas acima
da carga. Os avisos vão para `camf.aviso_envio` e aparecem na tela "Preenchimento das ATIs" da
CAMF, onde o analista marca como visto. Contas de RH (bruto/líquido) **não** são conferidas —
decisão do Paulo.

Três grupos de tabela, por **assunto** (não por app): `orc` (Orçamento), `acomp`
(Acompanhamento), `rh` (RH) — decidido assim porque quem procura "funcionário" procura em RH, não
precisa saber que o model mora em `ati_orc`.

Modelo de exemplo para baixar (`portal/exemplos.py`) e os pacotes completos gerados por
`gerar_exemplos_orcamento`/`gerar_exemplos_acompanhamento` (ver seção 9) seguem o mesmo registro —
colunas, ajuda e exemplo nunca divergem do que o portal realmente aceita, **desde que
`portal/tabelas.py` esteja atualizado com o model** (foi encontrado e corrigido um caso real de
divergência em `funcionario` em 06/10/2026 — ver `demandas.md`).

## 7. As duas frentes finalísticas novas (Fase 4)

### 7.1 Espaço participativo — ✅ feita; atividade obrigatória de novo desde 21/10/2026

Tabelas desde 13/08: `ati_acomp.espaco_participativo` + 4 tabelas de apoio (`_comunidade`,
`_atividade` secundária, `_profissional`, `participante`/`_participante`).

**21/10/2026 (decisão do Paulo):** a tela de vínculo da CAMF foi considerada inútil e **saiu**.
Quem cadastra o espaço (planilha ou formulário) informa **plano** ("Anexo I.1" / "Participação
Informada") e **código da atividade** como está no plano de trabalho (ex.: `MA04`); o sistema
resolve na hora por **região + plano + código** — só o código é ambíguo (no Guaicuy o mesmo
código existe nos dois planos, e R4/R5 repetem os códigos). Código inexistente recusa a linha,
listando os códigos válidos. Secundárias também por código. `atividade` voltou a ser obrigatória
(`ati_acomp.0007`); saíram `plano_bruto`, `atividade_bruta`, `atividades_secundarias_bruto`. As
colunas antigas da planilha (`plano_bruto`/`atividade_bruta`, "MA04 - descrição") seguem aceitas.

> Histórico: entre 08/10 e 21/10 a atividade foi opcional, com texto livre e vínculo depois pela
> CAMF (`revisao_espaco.py`, removido). O `git log` guarda essa versão.

Telas da ATI em `portal/espaco.py`: lista, upload de planilha CSV/Excel (forma principal,
tudo-ou-nada) e formulário manual (reserva). A normalização (comunidade, função, participante
separados por `;` **ou `,`**; datas ISO 8601 com fuso; total de profissionais pela soma do
detalhe) está em `portal/espaco_servico.py`, compartilhada com o comando
`importar_espaco_participativo`.

### 7.2 Relatório mensal — ✅ Fases 1 e 2 feitas (08/10/2026)

A ATI registra, por **meta/mês**, a situação da execução. Os campos que abrem dependem de
**status × prazo** (regra da Irla — matriz em `reflexões.csv`, aplicada em
`camf/monitoramento_regras.py`):

| Status | Prazo | O que abre |
|---|---|---|
| Não iniciada | dentro do prazo | nada |
| Não iniciada | em atraso | justificativa |
| Em andamento | qualquer | espaço participativo vinculado, metodologia, desafios, estratégias, próximos passos |
| Concluída | qualquer | tudo acima + data de entrega + critérios de qualidade + documentação |

Schema em `camf/models.py`: `registro_entrega` (alargado com os campos finalísticos) +
`registro_entrega_evidencia` (arquivo por critério de qualidade) +
`registro_entrega_atividade`/`registro_entrega_espaco` (M:N — os vínculos que o time finalístico
chama de "IDs de agenda") + `registro_entrega_historico` (trilha de auditoria, ver abaixo). Cálculo
de nota: pesos 35/35/15 (com pesquisa, teto 8,5) ou 35/35/30 (sem, teto 10), nota de quantidade por
faixa populada em `meta_regra_quantidade`.

**21/10/2026:** a "situação em relação ao prazo" só tem *dentro do prazo* / *em atraso* ("Atenção"
saiu) e vem **sugerida** pela data prevista × hoje; os textos **salvam sozinhos** e não somem ao
anexar; a evidência guarda o **nome original** do arquivo (`nome_original`) e PDF tem prévia.

**Evidência fica no disco** (`registro_entrega_evidencia.arquivo`, `FileField`): o link do Drive
chegou a ser decidido em 06/10 mas foi **revertido na mesma tarde** depois da estimativa de custo
(~US$0/mês neste ciclo). Limite de **40 MB** por arquivo; aceita seleção **múltipla** e **`.zip`**
(expande em uma evidência por arquivo interno, com proteção contra zip-slip/zip-bomb) — tudo em
`portal/relatorio.py:_adicionar_evidencia` + `portal/seguranca.py`.

**Envio e trava** — o botão "Enviar relatório" (`acao=enviar`) grava `registro_entrega.enviado_em`
e trava a edição pela ATI. Antes de 08/10 esse campo existia mas nenhuma tela o escrevia.

**Módulo de Revisão (CAMF)** — `portal/revisao.py`, tela só-`is_staff` em `/portal/revisao/`: lista
os relatórios enviados, abre o detalhe com as evidências visualizadas **inline** (imagem via `<img>`,
PDF via `<iframe>` — a URL já passa por `portal/arquivos.py` autenticado, a única rota com
`X-Frame-Options: SAMEORIGIN`), e registra a **avaliação da CAMF** (`status` =
validado/incompleto/rejeitado + `comentario`). A devolução é feita na aba "Revisão", com prazo de
complementação: **grava a nota revisada pela CAMF** (critérios recusados, data/quantidade
revisadas — `portal.revisao.notas_vigentes`), manda **e-mail** à ATI e reabre a edição. Devolvida
como "Incompleto", a ATI só altera os critérios recusados; como "Rejeitado", o relatório inteiro.

**Backup para o Drive (21/10):** "Backup das evidências" (`portal/backup.py`, só superusuário) gera
um ZIP do mês em pastas ATI/mês/meta/slot — montado em fluxo, sem arquivo temporário (a VM tem
disco somente leitura fora de `arquivos/` e `static/`).

**Trilha de auditoria (Fase 2)** — `registro_entrega_historico` (tabela nova, 08/10): uma linha por
evento `criado`/`enviado`/`revisado`, com usuário, timestamp e (na revisão) status antes/depois +
comentário. Imutável por convenção (só `INSERT`). Exibida como "Linha do tempo" na tela de revisão.

### 7.3 Conferência — ampliada para o supervisor da ATI (08/10/2026)

`portal/views.py:conferencia_view` ganhou, além da conferência financeira (rubrica × atividade ×
contratado), uma seção **"Produção da equipe"**: cartões e tabelas do que foi construído
recentemente no relatório mensal (com "por quem", via `preenchido_por`) e no espaço participativo
(só "o quê" e "quando" — sem campo de usuário na tabela, decisão do Paulo). Zero schema novo.

## 8. Regras de ouro — leia antes de propor qualquer schema

1. **Tabelas do "contrato com as 4 ATIs" não se tocam sem aprovação explícita, coluna por
   coluna, por escrito**: `lancamento`, `timesheet`, `atividade`, `meta`, `orcamento_rubrica`,
   `orcamento_atividade`, `fornecedor`, `funcionario`. Cada coluna nova nelas = retrabalho das 4
   ATIs + regerar os 4 pacotes de exemplo/dump. **Responder a uma pergunta técnica sobre o tema
   não é aprovação da proposta inteira** — já aconteceu de uma implementação ser desfeita no mesmo
   dia por esse motivo exato (17/09/2026, `lancamento.tipo`).
2. **`on_delete=PROTECT` é o padrão.** `CASCADE` só em satélite de detalhe de baixo risco.
   `DO_NOTHING` nunca.
3. **`db_default=` sempre junto de `default=`.** Sem o par, um script SQL bruto que omite a coluna
   quebra silenciosamente (o default só existiria no nível do Django, não na coluna MySQL).
4. **Unicidade de campo descritivo de uma ATI nunca é `unique=True` global** — sempre escopada
   por `plano`/`instituicao` via `unique_together`. "Único dentro de quê?" é a pergunta certa.
5. **Catálogo pequeno semeado tem que bater em ID com produção**, não só em nome — um script real
   de ATI referencia catálogo por número.
6. **Nomes de model em `snake_case` minúsculo** (`class meta`, `class atividade`), herdado do
   schema de referência — não "corrigir" para PascalCase.
7. **Nunca** comitar dump real, segredo ou senha. `*.sql` é gitignored em todo nível, exceto os
   modelos com placeholder em `exemplo_envio/`.

Decidir primeiro, implementar depois: toda proposta de schema/funcionalidade nova se registra
no `demandas.md` e espera revisão explícita antes de virar migration — mesmo sob pressão de prazo.

## 9. Comandos de gestão que produzem os entregáveis

Ficam em `ati_camf/management/commands/` (a maioria):

| Comando | O que faz |
|---|---|
| `gerar_dump_ati --ati NOME --saida PASTA` | Dump com estrutura + catálogos + cadastro base só daquela ATI |
| `gerar_pdf_ati` / `gerar_docx_ati` | Documentação que acompanha o dump |
| `gerar_exemplo_orc_ati --ati NOME` | `exemplo_orc.sql` com o bloco de ID daquela ATI |
| `gerar_exemplos_orcamento --ati NOME --saida PASTA` | Os 8 `.xlsx` de orçamento/RH planejado, com ids reais e abas de instrução |
| `gerar_exemplos_acompanhamento --ati NOME --saida PASTA` | **Novo (06/10/2026)**: os 5 `.xlsx` de acompanhamento (fornecedor, funcionário-cargo, funcionário-pagamento, timesheet, lançamento), mesmo padrão de 3 abas |
| `gerar_dump_producao --saida PASTA` | Carga inicial de produção — recusa se houver dado de ATI |
| `cadastrar_atis_2025_2027` | Cadastra as 4 ATIs e os planos do ciclo (idempotente, `--dry-run`) |
| `importar_espaco_participativo` | Importa a planilha de espaço participativo |
| `seed_grupos_permissoes` | (Re)semeia os grupos `CAMF`/`ATI` — rodar depois de toda migration que cria model novo |
| `verificar_telas` | Renderiza todas as telas com dado real do banco local — roda antes de qualquer push que toque template/view |

Pacote completo de uma ATI (dump + docs + exemplos de orçamento + exemplos de acompanhamento) vai
para `~/Documents/dumps/<ATI>/`, fora do repositório — nunca em pasta versionada.

## 10. Testes

```bash
python manage.py test --settings=ati.settings_test   # SQLite em memória, roda sempre antes de push
python manage.py verificar_telas                      # contra o banco local de verdade
```

Cada teste corresponde a um defeito real que o sistema já teve, ou a uma regra cuja quebra
corrompe dado em silêncio (`portal/tests/__init__.py` documenta o porquê de cada um). **391 testes
em 21/10/2026.** Um intermitente conhecido (`EdicaoOtimistaRascunho...token_desatualizado`, relógio
do Windows) — rode de novo antes de investigar.

## 11. Para continuar a partir daqui

Leia o `demandas.md` (mesma pasta) e procure a seção mais recente marcada **"▶️ RETOMAR AQUI"** —
é sempre datada e é onde ficam as decisões já tomadas que ainda não viraram código, e as perguntas
em aberto.

Estado em **21/10/2026**: tudo do backlog de 20/10 está **em produção** — ver o resumo no
`README.md` ("O que mudou em 20–21/10/2026") e o registro completo no `demandas.md`. Em produção:
e-mail `suporte@camf.org.br`, verificação em duas etapas ligada, avisos para a CAMF.

Estado anterior, em **09/10/2026** (depois da grande leva de 08/10): relatório mensal com envio/trava/revisão/
trilha de auditoria, espaço participativo com envio sem vínculo + tela de vínculo da CAMF,
conferência ampliada, evidência a 40 MB com zip/seleção múltipla — **tudo feito e testado no banco
local** (182 testes). O que segue **decidido-mas-não-implementado** e depende de schema sensível:
dois campos novos em `fornecedor` (nome + código internacional, item de 07/10) e o tratamento de
edição concorrente do relatório mensal — **confirme com o Paulo antes de migrar**, mesmo que
pareçam simples. O 4º ponto da planilha de espaço participativo (coluna `ID_espaço_participativo`
como chave de deduplicação) também aguarda aval para virar `id_externo` + `unique_together`.
