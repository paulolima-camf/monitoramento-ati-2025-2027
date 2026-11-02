# Monitoramento ATI — ciclo 2025-2027

Sistema da **CAMF** (Câmara de acompanhamento) para acompanhar as **ATIs** — Assessorias Técnicas
Independentes que executam planos de trabalho financiados pelo acordo de reparação de Brumadinho.

Cada ATI tem planos de trabalho que se desdobram em metas, atividades, orçamento mês a mês, folha
de pagamento e lançamentos financeiros. O sistema é onde isso é registrado e conferido.

> **Django 5.1 · MySQL 8 · Python 3.12**

---

## O que tem aqui

| App | Papel |
|---|---|
| `ati_camf` | Catálogos e cadastros base mantidos pela CAMF — rubricas, cargos, CBO, instituições, regiões, planos |
| `ati_orc` | **O planejado** — metas, atividades e o orçamento mês a mês |
| `ati_acomp` | **O executado** — RH, folha, lançamentos, timesheet, espaços participativos |
| `camf` | O que a CAMF registra ao acompanhar (eventos, avaliação de desempenho, monitoramento de metas) |
| `portal` | Telas para as ATIs preencherem os próprios dados. Sem models — só views e templates |

O `portal` cobre **13 tabelas**, divididas por assunto: Orçamento (4), Acompanhamento (2) e RH (7).
Ele aceita preenchimento manual, **grade tipo planilha** (com colar direto do Excel) e envio em
lote por `.xlsx`, CSV ou script SQL. O texto enviado **nunca** é executado como SQL — é parseado e
validado antes de virar objeto.

---


## Testes

```bash
python manage.py test --settings=ati.settings_test
```

391 verificações, ~10 segundos. **Rode antes de todo push.** Cada teste corresponde a um defeito que
o sistema teve ou a uma regra cuja quebra corrompe dado em silêncio — o detalhe de cada arquivo
está em [`portal/tests/__init__.py`](portal/tests/__init__.py).

O `--settings=ati.settings_test` troca o banco por SQLite em memória, porque criar banco de teste
no MySQL exige um privilégio que o usuário do projeto não tem. O que essa escolha não cobre está
escrito em [`ati/settings_test.py`](ati/settings_test.py); para rodar em MySQL, use
`conceder_banco_de_teste.py` e depois `manage.py test` sem `--settings`.

Contra o banco local de verdade, três verificações que a suíte não substitui:

```bash
python manage.py verificar_telas          # as 148 telas com o dado que existe
python manage.py verificar_mapa_arquivos  # campo de arquivo fora do controle de acesso
python manage.py seed_planos --dry-run    # planos e regiões como devem estar
```

## Rodando localmente

Precisa de Python 3.12 e um MySQL 8 acessível.

```bash
python -m venv venv
venv/Scripts/activate          # Windows;  source venv/bin/activate no Linux/macOS
pip install -r requirements.txt

cp .env.example .env           # preencha SECRET_KEY, DB_PASSWORD e a porta do seu MySQL
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

O admin fica em `/admin/` e o portal das ATIs em `/portal/`. O `/admin/login/` redireciona para o
login do portal — é por lá que passa a verificação em duas etapas.

Em desenvolvimento, **sem `EMAIL_HOST` no `.env`, todo e-mail vira arquivo em `emails_dev/`**
(fora do Git): é ali que se lê o código de acesso e o link de "esqueci minha senha". Para testar a
verificação em duas etapas localmente, suba com `DOIS_FATORES_ATIVO=True` no ambiente.

> Nenhum segredo tem valor padrão no código. Se o `.env` estiver faltando, o Django avisa qual
> variável não foi definida em vez de subir com uma chave embutida.

### Catálogos e dados de exemplo

```bash
python manage.py seed_grupos_permissoes            # grupos e permissões (CAMF / ATI)
python manage.py seed_espaco_participativo_catalogo
python manage.py cadastrar_atis_2025_2027          # as 4 ATIs e os planos do ciclo (idempotente)
python manage.py seed_demo                         # dados fictícios, só para desenvolvimento
```

---

## Comandos de gestão

Os que existem para produzir o que é enviado às ATIs:

| Comando | O que faz |
|---|---|
| `gerar_dump_ati --ati NOME --saida PASTA` | Dump com a estrutura completa, os catálogos e o cadastro base **só daquela ATI** |
| `gerar_pdf_ati` / `gerar_docx_ati` | A documentação que acompanha o dump — mesma fonte, dois formatos |
| `gerar_exemplo_orc_ati --ati NOME` | O `exemplo_orc.sql` daquela ATI, com o bloco de ID e os ids de plano dela |
| `gerar_exemplos_orcamento --ati NOME` | Os 8 `.xlsx` de orçamento para a ATI preencher — **com coluna `id`**, os ids reais dela e abas de instrução |
| `gerar_dump_producao --saida PASTA` | A **carga inicial do banco de produção**: só catálogo, cadastro e dado da CAMF, com os ids originais. Recusa gerar se houver dado de ATI |
| `gerar_diagrama_er` / `gerar_diagrama_drawio` | O diagrama do banco, em Mermaid ou `.drawio` |
| `cadastrar_atis_2025_2027` | Cadastra as 4 ATIs e os 6 planos do ciclo (tem `--dry-run`) |
| `popular_nacab_orc_v2` | Recarrega o `ati_orc` da NACAB a partir das planilhas oficiais |
| `carregar_dump_ati --arquivo DUMP --ati NOME` | Troca o `ati_orc` da ATI pelo da seção "DADO DE <ATI>" de um dump do `gerar_dump_ati_com_dado`, **com os mesmos ids**. Não executa estrutura nem catálogo do arquivo. Sem `--aplicar` simula e desfaz |
| `importar_espaco_participativo` | Importa a planilha de espaços participativos |

Os de operação do servidor (21/10/2026):

| Comando | O que faz |
|---|---|
| `auditar_contas_email` | Lista contas ativas **sem e-mail** (não recebem o código da verificação em 2 etapas) e e-mails repetidos. Só lê |
| `limpar_dados_fora_das_regras` | Acha o que já está no banco quebrando as regras de conteúdo do envio (`portal/regras_tabelas.py`). Só lista; `--aplicar` apaga |
| `gerar_pagina_fora_do_ar` | Gera `static/fora_do_ar.html`, que o nginx mostra quando o Django cai. Rodar depois de todo `collectstatic` |

Os dumps gerados **nunca contêm dado de outra ATI** — o isolamento é auditado a cada geração.

### Segurança do arquivo enviado

O dump não tem `DROP DATABASE` nem `DROP TABLE`. Tudo é "crie se não existir"
(`CREATE TABLE IF NOT EXISTS`, `INSERT IGNORE`), então rodá-lo duas vezes, ou por cima de um banco
em que a ATI já trabalhou, não apaga nada. O `gerar_dump_ati` **falha** se algum `DROP` escapar
para o arquivo.

---

## Onde ficam os entregáveis das ATIs

Fora do repositório, em `~/Documents/dumps/` — `*.sql` é gitignored em todo nível, mas o
conteúdo continua sendo dado sensível no disco.

**Uma pasta por ATI, com tudo dentro.** É a regra desde 25/08/2026, depois de uma cópia
desatualizada das planilhas da ADAI ficar num lugar enquanto a boa estava em outro:

```
~/Documents/dumps/<ATI>/
    monitoramento_ati_2025_2027_estrutura_<ATI>_<data>.sql   o dump
    Banco_Dados_2025-2027_documentacao_<ATI>_<data>.pdf      a documentação
    Banco_Dados_2025-2027_documentacao_<ATI>_<data>.docx     a mesma, em Word
    exemplo_orc.sql                                          o modelo de script
    <ATI>_exemplos/                                          as 8 planilhas + COMO_PREENCHER.md
    _substituidos/                                           as versões anteriores
```

`_substituidos/` existe para não haver dois arquivos parecidos na hora de enviar. Nada é
apagado; o que foi superado só sai da frente.

Gerar o pacote de uma ATI são cinco comandos, nesta ordem:

```bash
D=~/Documents/dumps/IBGP
python manage.py gerar_dump_ati           --ati IBGP --saida "$D"
python manage.py gerar_pdf_ati            --ati IBGP --saida "$D"
python manage.py gerar_docx_ati           --ati IBGP --saida "$D"
python manage.py gerar_exemplo_orc_ati    --ati IBGP --saida "$D"
python manage.py gerar_exemplos_orcamento --ati IBGP --saida "$D/IBGP_exemplos"
```

> ⚠️ Antes de enviar, o checklist do [`CLAUDE.md` da raiz](../CLAUDE.md): abrir o `.docx` e
> **ler**, conferir o bloco impresso (ADAI 1 · NACAB 2 · Guaicuy 4 · IBGP 5), conferir os ids de
> plano contra o banco, e conferir que o `exemplo_orc.sql` usa o bloco daquela ATI.

---

## Branches

- **`main` = produção.** O servidor só faz `pull` do `main`, e o `main` só recebe o que a equipe
  aprovou. Antes de atualizar o servidor, leia o que vai entrar
  (`git log --oneline HEAD..origin/main`).
- **`João-Dev` = desenvolvimento.** O trabalho novo nasce ali e entra no `main` por merge aprovado.

## Convenções que não são óbvias

Estão detalhadas em `system_design.md`, que fica em `Projetos/historico/monitoramento-ati-2025-2027/` (ver a seção **Documentação**). As que mais pegam:

- **Bloco de milhão por ATI.** Cada ATI tem uma faixa de IDs reservada — ADAI 1, NACAB 2,
  Guaicuy 4, IBGP 5 — usada em todas as tabelas que ela popula por script. Nunca deixe dado de
  ATI cair em auto-increment.
- **`orcamento_rubrica` e `orcamento_atividade` descrevem o mesmo dinheiro**, por eixos
  diferentes. Não se somam: se conferem.
- **Uma atividade pertence a uma única meta.** É o que torna possível somar custo por meta.
- **Nomes de model em minúsculo** (`class meta`, `class atividade`) — herdado do schema anterior,
  mantido de propósito para o de-para continuar legível.
- **`PROTECT` é o padrão** em `on_delete`.

## Documentação

**A documentação de projeto fica neste repositório, sim — desde 07/10/2026.**

| Arquivo | Para quê |
|---|---|
| [`documentacao.md`](documentacao.md) | **Comece aqui.** Como o sistema funciona: os apps, o bloco de ID por ATI, como o portal aceita dado, as duas frentes finalísticas novas, as regras de ouro de schema |
| [`demandas.md`](demandas.md) | Log cronológico de decisões — escopo, fases, o que está decidido mas ainda não implementado, transcrição resumida das reuniões mais recentes |
| `CLAUDE.md` | Resumo operacional para uma sessão de Claude Code que abre este repositório |

> Entre 03/09 e 07/10/2026 esses arquivos ficaram fora do repositório, no workspace local do
> Paulo, para que o repo (e a VM) carregassem só o código necessário para rodar. Voltaram para
> dentro **de propósito**: quem implementa — o João e o Claude de cada um — precisa conseguir
> `git pull` o estado mais atual sem depender do disco de ninguém. O detalhe mais fino por domínio
> (`system_design.md`, `explicação/`, transcrições completas de reunião) continua só no workspace
> local do Paulo, em `Projetos/historico/monitoramento-ati-2025-2027/` — se algo de lá passar a
> ser necessário com frequência aqui, é sinal de trazer também.

O histórico de decisões **não se perdeu do Git** mesmo no período em que ficou fora: os arquivos
estiveram versionados até 03/09/2026, então `git log --follow -- CLAUDE.md` continua mostrando
tudo.

---

## Contas de acesso

### Equipe da CAMF

Vêm do sistema anterior pelo `importar_camf_do_antigo`, **com os ids e as senhas que já usavam** —
o hash é copiado, os dois sistemas são Django e usam `pbkdf2_sha256`. Ninguém precisa redefinir
nada, e não existe senha compartilhada.

### ATIs — uma conta por pessoa

Criadas à mão pelo admin, no padrão `nome.ati` (`rodrigo.nacab`, `sarah.nacab`, …). Cada ATI pode
ter quantas contas precisar. Três passos, todos no `/admin/`:

1. **Criar o usuário** em *Usuários*, **com e-mail**. `is_staff` **não é necessário** — o portal
   tem login próprio. Só marque se a pessoa também for usar o admin.
   ⚠️ **Em produção a verificação em duas etapas está ligada** (`DOIS_FATORES_ATIVO=True`, desde
   21/10/2026): o código de acesso vai por e-mail, e **conta ativa sem e-mail não entra**. Rode
   `auditar_contas_email` depois de criar ou importar contas.
2. **Pôr no grupo `ATI`** — dá add/change/view (sem delete) só nas tabelas que a ATI preenche.
   Catálogos, avaliação de desempenho e monitoramento continuam exclusivos da CAMF.
3. **Vincular à instituição** em *Usuário ↔ Instituição*. É esse vínculo que define o que a pessoa
   enxerga: sem ele o portal não mostra nada, e com ele a pessoa só vê o dado da própria ATI.
4. **Se for gestor da ATI, pôr também no grupo `Gestor ATI`.** Só o gestor vê a tela
   *Conferência* e **envia** o relatório mensal à CAMF (inclusive a devolutiva); os demais
   escrevem e salvam rascunho. Pode haver mais de um gestor por ATI. ⚠️ **ATI sem nenhum gestor
   não consegue enviar relatório.** O grupo é criado pelo `seed_grupos_permissoes`.

O escopo por instituição vale em toda consulta do portal e do admin — não é filtro de tela, é
filtro de queryset.

---

## O que mudou em 20–21/10/2026 (resumo para quem chega)

Tudo em produção. Detalhe e decisões em [`demandas.md`](demandas.md), seção "20–21/10/2026".

- **Relatório mensal:** salvamento automático dos textos; prévia de PDF; prazo sugerido (sem
  "Atenção"); a devolução leva a **nota da CAMF** (gravada na devolução) e só os critérios
  recusados ficam editáveis; botões "Salvar rascunho"/"Enviar devolutiva"; nome original do arquivo.
- **E-mail** pela conta `suporte@camf.org.br` (Google Workspace, senha de app no `.env`): aviso
  de devolução, "esqueci minha senha", **verificação em duas etapas** com "lembrar 30 dias".
  O contato da TI em telas e e-mails vem de `EMAIL_SUPORTE`.
- **Envio de dados das ATIs:** regras de conteúdo em `portal/regras_tabelas.py` — ERRO bloqueia
  (mês/ano/data fora do ciclo, negativo, percentual > 100, 24 h/dia, orçamento > contratado, CNPJ
  inválido — aceita o alfanumérico...), AVISO sobe e avisa (fora de época, orçamento das
  atividades × rubrica, horas planejadas × carga). Mensagem diz onde, o quê e como corrigir.
- **Avisos para a CAMF** na tela "Preenchimento das ATIs" (`portal/avisos.py`, tabela
  `camf.aviso_envio`): o analista marca como visto.
- **Espaço participativo:** plano + código da atividade obrigatórios no envio; saiu a tela de vínculo.
- **Operação:** "Backup das evidências" (ZIP por mês), página de "fora do ar" no nginx.

## Licença e dados

Repositório **privado**. O banco contém dado pessoal de pessoas atingidas (CPF, salário) — sujeito
à LGPD. Por isso `*.sql` é ignorado pelo Git em todos os níveis, com exceção dos modelos de envio
em `exemplo_envio/`, que só têm placeholders.
