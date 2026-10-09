# CLAUDE.md

Guia para trabalhar neste repositório. O `README.md` explica o projeto para pessoas; este arquivo
é o resumo operacional para o Claude Code. Quando os dois divergirem, o código vence — verifique.

## O que é

Sistema **Django 5.1 / MySQL 8 / Python 3.12** da **CAMF** para monitorar as **ATIs** (Assessorias
Técnicas Independentes) do acordo de reparação de Brumadinho, ciclo 2025-2027. Cada ATI registra
planos de trabalho → metas → atividades → orçamento mensal → RH/folha → lançamentos financeiros.

Repositório **privado**. O banco tem dado pessoal sob LGPD (CPF, salário). `*.sql` é gitignored em
todo nível, exceto os modelos com placeholder em `exemplo_envio/`. Nunca faça commit de dump real.

## Apps

| App | Papel |
|---|---|
| `ati` | Configuração do projeto (settings, urls, wsgi/asgi). Não é app de negócio |
| `ati_camf` | Catálogos e cadastros base da CAMF (rubricas, cargos, CBO, instituições, regiões, planos). Também guarda a maioria dos comandos de gestão |
| `ati_orc` | **O planejado** — metas, atividades, orçamento mês a mês |
| `ati_acomp` | **O executado** — RH, folha, lançamentos, timesheet, espaços participativos |
| `camf` | O que a CAMF registra ao acompanhar (eventos, avaliação de desempenho, monitoramento de metas, trilha de auditoria do relatório mensal) |
| `portal` | Telas para as ATIs preencherem os próprios dados **e** telas só-CAMF de revisão. **Sem models** — só views, forms, templates. Cobre 13 tabelas de preenchimento (Orçamento 4, Acompanhamento 2, RH 7) + relatório mensal, espaço participativo, e as 3 telas de revisão (`revisao.py`, `revisao_espaco.py`, `preenchimento.py`) |

O `portal` aceita preenchimento manual, grade tipo planilha (colar do Excel) e envio em lote por
`.xlsx`/CSV/SQL. Texto enviado **nunca** é executado como SQL — é parseado e validado antes de virar
objeto (ver `portal/importador.py`).

## Rodar localmente

```bash
python -m venv venv && venv/Scripts/activate     # source venv/bin/activate no Linux/macOS
pip install -r requirements.txt
cp .env.example .env                             # preencha SECRET_KEY, DB_PASSWORD, DB_PORT
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Admin em `/admin/`, portal das ATIs em `/portal/`. Nenhum segredo tem valor padrão no código: se o
`.env` faltar, o Django avisa qual variável não foi definida. `DEBUG`, `USAR_HTTPS` etc. vêm do
`.env` — em desenvolvimento `USAR_HTTPS=False` (runserver é HTTP puro).

## Testes — rode antes de todo push

```bash
python manage.py test --settings=ati.settings_test        # 71 verificações, ~6s, SQLite em memória
```

`settings_test` usa SQLite porque o usuário do projeto não tem privilégio para criar banco de teste
no MySQL. O que essa escolha não cobre está em [ati/settings_test.py](ati/settings_test.py). Para
rodar contra MySQL de verdade: `conceder_banco_de_teste.py` e depois `manage.py test` sem `--settings`.
Cada teste corresponde a um defeito real ou a uma regra cuja quebra corrompe dado em silêncio — o
detalhe está em [portal/tests/__init__.py](portal/tests/__init__.py).

Três verificações contra o banco local que a suíte não substitui:

```bash
python manage.py verificar_telas          # as 118 telas com o dado que existe
python manage.py verificar_mapa_arquivos  # campo de arquivo fora do controle de acesso
python manage.py seed_planos --dry-run    # planos e regiões como devem estar
```

## Convenções que não são óbvias — respeite

- **Bloco de milhão por ATI.** Cada ATI tem faixa de IDs reservada: **ADAI 1 · NACAB 2 · Guaicuy 4
  · IBGP 5**, usada em toda tabela populada por script. **Nunca** deixe dado de ATI cair em
  auto-increment. Ver `portal/ids_bloco.py` e `ati_camf/blocos.py`.
- **`orcamento_rubrica` e `orcamento_atividade` descrevem o mesmo dinheiro** por eixos diferentes.
  Não se somam — se conferem.
- **Uma atividade pertence a uma única meta** (é o que torna possível somar custo por meta).
- **`espaco_participativo.atividade` é OPCIONAL desde 08/10/2026** (reverteu a decisão P12). A ATI
  envia sem vínculo; a atividade/plano vêm como texto bruto (`plano_bruto`/`atividade_bruta`) e a
  CAMF vincula depois na tela `/portal/revisao-espaco/` (automático ou manual). `None` = pendente.
- **Relatório mensal: envio trava edição.** `registro_entrega.enviado_em` preenchido = read-only
  para a ATI; a CAMF revisa em `/portal/revisao/` e marcar "incompleto" zera `enviado_em` (reabre).
  Toda mudança de estado vira linha em `registro_entrega_historico` (só `INSERT`, imutável).
- **Nomes de model em minúsculo** (`class meta`, `class atividade`) — herdado do schema anterior,
  mantido de propósito para o de-para continuar legível. Não "corrija" para PascalCase.
- **`on_delete=PROTECT` é o padrão.**
- **`/arquivos/` passa por view autenticada** (`portal/arquivos.py`), não é estático — os arquivos
  têm nome de pessoa atingida e caminho adivinhável. O path espelha `MEDIA_URL` de propósito.
- **Escopo por instituição é filtro de queryset**, não de tela: vale no portal e no admin. Uma
  pessoa da ATI só enxerga o dado da própria instituição, via `portal/seguranca.py`.

## Comandos de gestão (produzir entregáveis das ATIs)

Ficam em `ati_camf/management/commands/`. Os principais:

| Comando | O que faz |
|---|---|
| `gerar_dump_ati --ati NOME --saida PASTA` | Dump com estrutura + catálogos + cadastro base **só daquela ATI**. Falha se algum `DROP` escapar |
| `gerar_pdf_ati` / `gerar_docx_ati` | Documentação que acompanha o dump (mesma fonte, dois formatos) |
| `gerar_exemplo_orc_ati --ati NOME` | O `exemplo_orc.sql` com o bloco de ID daquela ATI |
| `gerar_exemplos_orcamento --ati NOME` | Os 8 `.xlsx` de orçamento com ids reais e abas de instrução |
| `gerar_dump_producao --saida PASTA` | Carga inicial de produção (só catálogo/cadastro/CAMF). Recusa se houver dado de ATI |
| `cadastrar_atis_2025_2027` | Cadastra as 4 ATIs e os 6 planos do ciclo (idempotente, tem `--dry-run`) |

Dumps **nunca** contêm dado de outra ATI — o isolamento é auditado a cada geração. O dump não tem
`DROP DATABASE`/`DROP TABLE`; tudo é `CREATE ... IF NOT EXISTS` / `INSERT IGNORE`, então rodar duas
vezes não apaga nada. Entregáveis vão para fora do repo, em `~/Documents/dumps/<ATI>/`.

## Contas de acesso

- **Equipe CAMF:** vem do sistema anterior via `importar_camf_do_antigo`, com ids e hashes de senha
  originais (ambos Django, `pbkdf2_sha256`). Ninguém redefine nada.
- **ATIs:** uma conta por pessoa, padrão `nome.ati` (`rodrigo.nacab`). Criada à mão no `/admin/`:
  (1) criar usuário — `is_staff` não é necessário, o portal tem login próprio; (2) pôr no grupo
  `ATI` (add/change/view, sem delete, só nas tabelas da ATI); (3) vincular à instituição em
  *Usuário ↔ Instituição* — é esse vínculo que define o que a pessoa enxerga.

## Documentação de projeto

**Desde 07/10/2026 a documentação de projeto fica neste repositório, sim** — leia
[`documentacao.md`](documentacao.md) (como o sistema funciona: apps, bloco de ID, portal, as
frentes finalísticas, regras de ouro) e [`demandas.md`](demandas.md) (log cronológico de
decisões — o que falta, o que já foi decidido mas não implementado). Comece pelo `documentacao.md`
se for sua primeira vez aqui; vá direto ao `demandas.md`, seção **"▶️ RETOMAR AQUI"** mais recente,
se já conhece o sistema e só quer saber o que está em aberto.

> Entre 03/09/2026 e 07/10/2026 esses dois arquivos ficaram fora do repo, no workspace local do
> Paulo (`Projetos/historico/monitoramento-ati-2025-2027/`), para o repo carregar só código — a
> ideia era que a VM de produção não precisasse puxar nada além do necessário para rodar. Isso
> voltou a trazer os dois para dentro **de propósito**, porque quem implementa (o João, e o Claude
> de cada um) precisa conseguir `git pull` o estado mais recente sem depender do disco do Paulo. O
> `system_design.md` e o detalhe por domínio (`explicação/`) continuam só no workspace local — se
> algo de lá for cotidianamente necessário aqui, é sinal de trazer também.
