# Decisões de design do sistema

Registro técnico das convenções e decisões de arquitetura que se repetem pelo projeto — pra não
errar diferente da última vez, nem esquecer por que uma coisa é do jeito que é. Complementa
`demandas.md` (que é o log cronológico de decisões de schema/escopo); este documento é o
"como construímos", não o "o que decidimos construir".

## Controle de acesso por ATI (Fase 2/3 — preparado em 2026-08-07, **aplicado em 2026-08-12**)

**Problema**: cada ATI só deveria ver/editar o próprio dado, nunca de outra — levantado pela Josi
na reunião de 2026-08-07, inclusive por privacidade (dá pra inferir identidade cruzando
cargo+salário dentro da mesma instituição). Até 2026-08-11 só existia o usuário `Camf`
(superusuário, vê tudo) porque é a CAMF quem roda os scripts pelas ATIs — o desenho ficou pronto
mas sem aplicar, "pra quando as ATIs começarem a usar telas diretamente".

**Aplicado de verdade em 2026-08-12** — motivo: reunião com o Rodrigo (NACAB) marcada pra
2026-08-12, usuário pediu um login funcional real pra mostrar algo concreto. `InstituicaoScopedAdminMixin`
foi aplicado em **todos os `ModelAdmin` da lista `MODELS_ATI`** (`ati_orc/admin.py` e
`ati_acomp/admin.py`) — não só nas 8 tabelas de orçamento, porque a lista de permissões do grupo
"ATI" já incluía `ati_acomp` inteiro (fornecedor, funcionário-cargo, funcionário-pagamento,
timesheet, lançamento, espaço participativo etc.). Aplicar só em `ati_orc` teria deixado esses
models de `ati_acomp` **sem filtro nenhum** — qualquer usuário do grupo "ATI" veria salário e
lançamento financeiro de todas as ATIs, exatamente o problema de privacidade que a Josi
levantou. Duas exceções deliberadas, sem filtro por ora: `indicador` e `produto` (os models
"soltos", sem FK direta nem indireta até `instituicao` — só suas tabelas de junção,
`indicador_atividade`/`produto_atividade`, têm caminho até a instituição e foram escopadas) —
baixo risco: ambos confirmados não usados/uso incerto, sem dado sensível hoje.

**Usuário real criado como piloto**: `nacab`, `is_staff=True`, grupo "ATI", vinculado via
`usuario_instituicao` só à instituição NACAB. Testado com `django.test.Client` simulando login:
não enxerga `atividade`/`funcionario` de outra instituição (confirmado — funcionário real do
Guaicuy, id `4000001`, não aparece pra esse usuário). **Limitação conhecida, aceita por ora**: a
sidebar de `list_filter` (ex.: filtro "por Plano" na changelist de `atividade`) ainda lista os
planos de **todas** as instituições, não só da logada — vazamento de metadado (nome do plano,
não dado financeiro/pessoal), já que o Django não filtra automaticamente as opções de
`list_filter` pelo queryset escopado. Clicar numa opção de outra instituição não vaza dado (o
`get_queryset` do mixin já filtra antes do filtro do Django ser aplicado, resultado fica vazio),
só é uma UX confusa. Corrigir isso (override de `lookup_choices` por filtro) fica pra depois —
não bloqueia o uso de hoje.

**Modelo implementado**:
- `ati_camf.usuario_instituicao` — M:N explícito entre `User` (Django) e `instituicao`, com
  tabela própria (não `ManyToManyField` direto) pra poder ganhar campos no futuro (papel,
  vigência) sem migration disruptiva. Um usuário pode ter mais de uma instituição (equipe CAMF
  que atende várias ATIs); uma instituição pode ter mais de um usuário (várias pessoas da mesma
  ATI — confirmado como requisito).
- Dois grupos Django (`django.contrib.auth.models.Group`), criados por
  `python manage.py seed_grupos_permissoes`:
  - **"CAMF"**: todas as permissões (add/change/view/delete) em todos os models — pra contas CAMF
    que não devem ser superusuário.
  - **"ATI"**: add/change/view (sem delete) só nos models que uma ATI eventualmente preenche
    diretamente (orçamento, atividade, RH, financeiro, espaço participativo — lista completa em
    `MODELS_ATI` no próprio comando). Catálogos, avaliação de desempenho e monitoramento de
    metas continuam exclusivos da CAMF.
- `ati_camf.admin.InstituicaoScopedAdminMixin` — mixin de `ModelAdmin` pronta pra filtrar
  queryset por instituição do usuário logado. Superusuário e grupo "CAMF" veem tudo; qualquer
  outro usuário só vê registros das instituições vinculadas a ele via `usuario_instituicao`.

**Como aplicar quando as telas de Fase 2 existirem** (não feito ainda, de propósito — não faz
sentido restringir acesso numa interface que só a CAMF usa hoje):
```python
class FuncionarioAdmin(InstituicaoScopedAdminMixin, BaseAdmin):
    instituicao_lookup = 'instituicao'  # FK direta

class AtividadeAdmin(InstituicaoScopedAdminMixin, BaseAdmin):
    instituicao_lookup = 'plano__instituicao'  # via plano, caso mais comum no projeto
```
Precisa ser aplicado individualmente em cada `ModelAdmin` relevante (a mixin não se auto-aplica
em todo o site) — na hora de construir as telas de Fase 2, esse é o ponto de partida, não decisão
nova.

## Convenção de `on_delete` — PROTECT por padrão [Decisão 3b, `demandas.md`]

`PROTECT` em qualquer FK que aponta pra uma entidade "mestre" ou registro financeiro/histórico
(instituição, plano, atividade, funcionário, lançamento, timesheet, orçamento, catálogos).
`CASCADE` só em satélite de detalhe de baixo risco (ex.: `detalhe_atividade_comunidade` some
junto se `detalhe_atividade` some — não tem sentido sozinho). Nunca `DO_NOTHING` (era o padrão
herdado do schema antigo e causava `IntegrityError` cru em vez de aviso do admin — bug real já
corrigido).

## `db_default=`, não só `default=` [achado real, `demandas.md`]

Django 5.1+ tem os dois: `default=` só existe no nível da aplicação (Python), `db_default=` gera
`DEFAULT` de verdade na coluna MySQL. **Sempre os dois juntos** em campo com valor padrão — sem
`db_default`, um script SQL bruto que omite a coluna (comportamento comum de ATI) quebra
silenciosamente. Já corrigido em 66 campos; todo campo novo com `default=` precisa do par.

## Unicidade: escopar pelo dono do dado, não global [achado real, 2026-08-12]

**Regra**: campo de texto que descreve algo *de uma ATI* nunca deve ser `unique=True` global.
A unicidade tem que ser escopada por `plano` (ou por `instituicao`), via `unique_together`.

O caso concreto: `atividade.descricao` tinha `unique=True` **e** `unique_together (plano,
descricao)` — o primeiro redundante e nocivo. Efeito prático: **duas ATIs diferentes não podiam
ter atividades com o mesmo nome**. Como "Gestão", "Comunicação" e "Suporte às atividades
finalísticas" são nomes que toda ATI usa, a colisão é questão de tempo.

Bateu de verdade na importação da NACAB (2026-08-12): `MF00`/`MG00` se repetem entre os dois
planos dela, e a importação estourou `IntegrityError`. Corrigido pela migration
`ati_orc/0006_alter_atividade_descricao` — removeu só o `unique=True`, manteve o
`unique_together`. Verificado no banco: sobrou `PRIMARY(id)` e
`(plano_id, descricao)`; testado que mesmo nome em planos diferentes passa e no mesmo plano é
bloqueado.

Ao revisar qualquer model, desconfie de `unique=True` em campo descritivo — pergunte "único
dentro de quê?". Quase sempre a resposta é "dentro do plano", não "no banco inteiro".

## Tornar uma FK opcional quebra o `unique_together` que a contém [achado real, 2026-08-14]

**Regra**: ao afrouxar uma FK que participa de um `unique_together`, a chave **tem que ser
refeita**. No MySQL dois `NULL` são considerados distintos entre si, então
`unique_together = (fk_agora_opcional, nome)` deixa de proteger qualquer coisa: a mesma linha
com `fk = NULL` pode ser inserida infinitas vezes.

O caso concreto (`camf.comunidade`, decisão P7): `plano` virou opcional porque comunidade passou a
ser catálogo reutilizável — a mesma comunidade aparece no Anexo I.1, na Participação Informada e
nos espaços participativos. A chave foi de `(plano, nome)` para **`(nome, municipio)`**. Município
entra porque nome de comunidade se repete entre municípios ("Zona Rural", "Retiro", "Vista
Alegre").

Na migration, a ordem importa: `AlterUniqueTogether` para `set()` **antes** do `AlterField`, senão
o índice composto antigo continua exigindo a coluna `NOT NULL`.

## `DeleteModel` entre apps precisa de dependência explícita [achado real, 2026-08-14]

**Regra**: quando a migration apaga uma tabela e **outro app** tem uma FK apontando pra ela, a
migration que dropa precisa declarar `dependencies` para as migrations que removem os apontadores.
O autodetector do Django **não** infere essa ordem quando os dois lados são `DeleteModel`.

Sintoma: `OperationalError (3730) Cannot drop table 'X' referenced by a foreign key constraint`.
Aconteceu de verdade ao apagar `ati_camf.atividade_padrao` — `camf.evento_atividade_padrao` e
`ati_orc.atividade` ainda apontavam. A migration `ati_camf/0007` declara `camf/0005` e
`ati_orc/0007` como dependências.

O `migrate` é transacional aqui: a falha não deixou o banco em estado parcial. Ainda assim, a
ordem certa é conferir quem aponta pra tabela **antes** de gerar a migration.

## Deletar em lote: fixe os IDs antes do primeiro delete [achado real, 2026-08-14]

**Regra**: num script que apaga muitas tabelas em cascata manual, **materialize cada conjunto por
ID antes de apagar qualquer coisa**. QuerySet com filtro por travessia
(`evento.objects.filter(evento_atividade__atividade__in=ativs)`) é reavaliado a cada uso — depois
que a tabela do meio é apagada, ele devolve vazio e a linha-alvo **sobrevive órfã**, sem erro
nenhum.

Padrão usado em `limpar_seed_demo`:

```python
ids = list(Modelo.objects.filter(<travessia>).values_list("id", flat=True))
alvo = Modelo.objects.filter(id__in=ids)   # estável a partir daqui
```

Vale também pro caminho inverso: se a tabela é catálogo reutilizável (`camf.comunidade`), a ação
certa não é apagar, é **desvincular** (`update(fk=None)`).

## Duas tabelas de orçamento descrevem o MESMO dinheiro [importante — 2026-08-12]

`orcamento_rubrica` e `orcamento_atividade` **não se somam**. São o mesmo orçamento visto por
eixos diferentes: a primeira por tipo de despesa, a segunda por atividade. Na NACAB, cada uma
soma os mesmos R$ 13,9 mi do Anexo I.1. Qualquer relatório que agregue as duas conta o orçamento
em dobro.

### Onde a rubrica real da ATI vive

Cada ATI usa **sua própria taxonomia** de rubricas (a NACAB tem ~53 sub-rubricas: "2.10 Locação e
condomínio dos escritórios", "6.1 Combustível"), e o catálogo `rubrica_padrao` da CAMF tem 23
entradas mais grossas. O desenho de três níveis resolve isso e **é intencional**:

| Campo | Papel |
|---|---|
| `nivel_1` / `nivel_2` / `nivel_3` | A taxonomia **da ATI**, fiel ao que ela mandou. É onde a prestação de contas dela acontece. `unique_together` usa `nivel_3`. |
| `rubrica_padrao` | Classificação grossa **da CAMF**, só para rollup |

Consequência esperada, **não é defeito**: a distribuição por `rubrica_padrao` fica concentrada
(na NACAB, 465 das 1.090 linhas caem em "Serviços Terceirizados"). Confirmado com o usuário em
2026-08-12: **a comparação entre ATIs é no total do plano, não por rubrica fina** — cada ATI
presta contas na taxonomia dela. Se um dia a CAMF quiser comparar rubrica entre ATIs, aí sim vira
mudança estrutural (tabela de sub-rubrica com de-para).

## Uma linha na tela ≠ uma linha no banco: a grade mês a mês [padrão novo — 2026-08-18]

`orcamento_rubrica` e `orcamento_atividade` são **por mês**: a chave única inclui `ano` e `mes`.
Um plano de trabalho da NACAB tem ~1.088 linhas de rubrica só por causa disso — 90 rubricas × 12
meses. Um formulário por linha é inviável nessa escala, e a planilha que a ATI já usa não é
organizada assim: nela a rubrica é **uma linha** com uma coluna por mês.

O portal segue a forma da planilha, não a do banco. `portal/tabelas.py` declara isso por
`GradeMeses(campos_chave, campo_valor, defaults)`, e `portal/grade.py` faz a explosão:

    tela:   plano | nivel_1 | nivel_2 | nivel_3 | rubrica | mai/26 | jun/26 | ... | abr/27
    banco:  uma linha por mês preenchido, com `ano` e `mes` derivados da coluna

Três consequências de projeto que valem para qualquer grade futura:

1. **O intervalo de meses é escolhido pela ATI, não fixo no código.** O padrão de tela é mai/2026 a
   ago/2027, mas a NACAB, por Termo Aditivo, vai de mai/26 a mai/27 — prazos diferentes por ATI são
   esperados (ver `CLAUDE.md` da raiz).
2. **O erro tem que voltar na célula, não numa lista no fim.** `grade.py` carrega `origens`
   (`(índice_da_linha_na_tela, 'm-2026-5')`) justamente para isso: sem esse mapeamento, quem digitou
   90 linhas recebe "erro na linha 47" e não sabe qual mês.
3. **Tabela larga não ganha grade.** `funcionario_custo` tem ~40 colunas de folha; a grade exigiria
   rolagem horizontal permanente e a pessoa perde de vista qual linha está editando — que é
   exatamente o problema que a grade deveria resolver. `grade=None` e o caminho é upload. Ver
   `explicação/portal-fase2.md`.

## Faixa de ID por ATI — "bloco de milhão" [`CLAUDE.md`, achado 2026-08-07, revisado 2026-08-09]

Cada ATI usa um bloco de 1.000.000 de IDs reservado, consistente em várias tabelas ao mesmo tempo
(funcionário, atividade, fornecedor, lançamento, timesheet). Confirmado por query direta no banco
espelho de produção local (cruzando bloco de ID com `instituicao_id`, não só de cabeça): Aedas=
bloco 0 (< 1.000.000), NACAB=bloco 2 (2.000.001-2.999.999, **só esse bloco** — o Carlos lembrava
de cabeça que seriam dois blocos, mas o dado real mostra só um), Guaicuy=bloco 4
(4.000.001-4.999.999). Sem fórmula rígida ligando o bloco ao `instituicao_id`, mas o Carlos confirmou
que os blocos existentes seguem a **região** da ATI (Aedas=R1/R2, NACAB=R3, Guaicuy=R4/R5).

**Atribuição vigente do ciclo 2025-2027 — ADAI = 1 · NACAB = 2 · Guaicuy = 4 · IBGP = 5.**
Confirmada pelo Paulo em **2026-08-18**, seguindo a tabela da Fase 3.3 do `..\demandas.md`
("conferidos contra o espelho de produção em 17/08"). É a atribuição usada nos dumps, nos
documentos e nos `exemplo_orc.sql` das 4 ATIs.

> ⚠️ **Isto inverteu uma decisão anterior.** Até 18/08 este arquivo (e o `CLAUDE.md` da raiz, e o
> `exemplo_orc.sql`) registravam **IBGP = 1 e ADAI = 5**, por uma regra que fazia sentido:
> *bloco = número da região, exceto quando colide* — IBGP é R1, logo bloco 1; ADAI é R2, que
> colidiria com o bloco 2 real da NACAB, então ia para o primeiro livre depois do 4 do Guaicuy.
> Essa regra foi **abandonada para estas duas ATIs**: com IBGP=5 e ADAI=1 nenhuma das duas
> corresponde mais ao número da região. Não "corrija" de volta — a versão de 18/08 é a válida, e é
> a que está impressa nos documentos que as ATIs receberam.
>
> Os dois blocos estavam **vazios em todas as tabelas** quando a troca aconteceu, então não houve
> dado a migrar. ADAI=1 não colide com a Aedas, que usa a faixa sub-milhão (`1..999.999`); o id
> `999.999` do fornecedor dela é uma linha sentinela ("não informado"), não um fornecedor real.

Blocos 3, 6, 7, 8, 9+ continuam livres. **Nunca deixar o Django auto-incrementar ID de dado de ATI** (real ou fictício)
sem checar antes se cai dentro de algum bloco real conhecido ou plausível — já causou bug real no
`seed_demo` (funcionários fictícios caíram no bloco do Guaicuy sem querer).

## Alinhamento de ID em catálogos pequenos [achado crítico, corrigido em 2026-08-07 — ver `orcamento.md`]

**Toda vez que um catálogo pequeno for semeado** (`cargo_padrao`, `cbo`, `categoria_atividade`,
`rubrica_padrao` e afins), os IDs precisam bater com produção — não só os nomes. Um script real
de ATI referencia catálogo por número, não por nome (normalmente copiado de uma consulta contra o
banco de produção). `get_or_create(nome=...)` sem `id=` explícito cria numeração própria, e um
script real que citar esse número silenciosamente grava o dado errado (a FK existe, só aponta pra
outra coisa) — não dá erro, então não é pego em teste "rodou sem falha".

**Corrigido nos 11 catálogos existentes** (`cargo_padrao`, `cbo`, `classificacao_rh`,
`categoria_atividade`, `classificacao_atividade`, `situacao_atividade`, `atividade_padrao`,
`indicador_padrao`, `produto_padrao`, `rubrica_padrao`, `tipo_demissao`) com
`python manage.py import_catalogo_producao "caminho\dump.sql"` (extrai do dump real via staging
table no MySQL, não regex — comando em `ati_camf/management/commands/`). **Rodar de novo sempre
que um catálogo novo for criado** e existir equivalente em produção — não é correção de uma vez
só, é regra permanente pra qualquer catálogo futuro.

## Fronteiras entre apps [`CLAUDE.md`, "Apps e responsabilidades"]

- `ati_camf` — catálogo/base: listas fixas e entidades mestre (instituição, plano, região,
  catálogos padrão). Tudo que é "lookup", não "movimento".
- `ati_orc` — o que a ATI **planeja**: atividade, meta, orçamento, indicador, produto, RH
  planejado.
- `ati_acomp` — o que **de fato aconteceu**: execução financeira (lançamento, conta bancária),
  RH realizado (pagamento, cargo), timesheet, espaço participativo.
- `camf` — o que a **própria CAMF registra** ao acompanhar as ATIs: evento, avaliação,
  monitoramento de metas (Fase 4).

Tabela nova entra no app por **tema**, nunca um app novo por ciclo (decidido no `/grill-me`, Q3) —
mas um app novo por **domínio funcional genuinamente distinto** (ex.: se monitoramento de metas
crescesse muito, poderia virar app próprio; não foi necessário até agora porque coube dentro de
`camf`).

## Padrão "grupo" pra catálogo que se repete com significado diferente [`monitoramento.md`]

Quando o mesmo código/ID pode significar coisas diferentes dependendo de um contexto (ex.: "Meta
7" no grupo PADRAO ≠ "Meta 7" no grupo R1R2), a solução usada foi: campo de classificação
(`grupo_plano_trabalho`) tanto na entidade que dá o contexto (`regiao`) quanto no catálogo que
depende dele (`meta_padrao_monitoramento`), com `unique_together` incluindo o campo de grupo.
Evita ter dois catálogos com nomes de tabela diferentes pra "a mesma coisa com regra diferente".

## Convenção de nomenclatura

- Nome de model em `snake_case`, minúsculo, igual ao nome da tabela no banco (não
  `PascalCase` — desvio deliberado da convenção padrão do Django, herdado do schema de
  referência, mantido por consistência com o banco de produção atual).
- `verbose_name`/`verbose_name_plural` sempre em português, mesmo quando o nome do model é
  técnico.
- Campo booleano usa prefixo `indica_` (ex.: `indica_gestao`, `indica_quantitativa`).
- Campo de data usa prefixo `dt_` (ex.: `dt_criacao`, `dt_inicio`). Todo model tem
  `dt_criacao`/`dt_atualizacao` (`auto_now_add`/`auto_now`).
- Tabela de vínculo M:N nomeada `<tabela_a>_<tabela_b>` (ex.: `indicador_atividade`,
  `meta_padrao_monitoramento_criterio`).
