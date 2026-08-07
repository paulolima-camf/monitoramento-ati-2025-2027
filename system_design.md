# Decisões de design do sistema

Registro técnico das convenções e decisões de arquitetura que se repetem pelo projeto — pra não
errar diferente da última vez, nem esquecer por que uma coisa é do jeito que é. Complementa
`demandas.md` (que é o log cronológico de decisões de schema/escopo); este documento é o
"como construímos", não o "o que decidimos construir".

## Controle de acesso por ATI (Fase 2/3 — preparado em 2026-08-07, ainda não aplicado nas telas)

**Problema**: cada ATI só deveria ver/editar o próprio dado, nunca de outra — levantado pela Josi
na reunião de 2026-08-07, inclusive por privacidade (dá pra inferir identidade cruzando
cargo+salário dentro da mesma instituição). Hoje só existe o usuário `Camf` (superusuário, vê
tudo) porque é a CAMF quem roda os scripts pelas ATIs — não é urgente enquanto isso continuar
assim, mas o desenho já está pronto pra quando as ATIs começarem a usar telas diretamente.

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

## Faixa de ID por ATI — "bloco de milhão" [`CLAUDE.md`, achado 2026-08-07]

Cada ATI usa um bloco de 1.000.000 de IDs reservado, consistente em várias tabelas ao mesmo tempo
(funcionário, atividade, fornecedor, lançamento, timesheet): NACAB=bloco 2, Guaicuy=bloco 4. Sem
fórmula ligando o bloco ao `instituicao_id` — é decisão manual de quem roda os scripts (hoje
Carlos). IBGP/ADAI: sugerido bloco 1 e bloco 3 respectivamente (ver `perguntas.md`, C1) — a
confirmar. **Nunca deixar o Django auto-incrementar ID de dado de ATI** (real ou fictício) sem
checar antes se cai dentro de algum bloco real conhecido ou plausível — já causou bug real no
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
