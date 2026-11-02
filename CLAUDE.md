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
| `portal` | Telas para as ATIs preencherem os próprios dados **e** telas só-CAMF de revisão. **Sem models** — só views, forms, templates. Cobre 13 tabelas de preenchimento (Orçamento 4, Acompanhamento 2, RH 7) + relatório mensal, espaço participativo, e as telas só-CAMF (`revisao.py`, `preenchimento.py` com os avisos, `backup.py`) |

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
python manage.py test --settings=ati.settings_test        # 391 verificações, ~10s, SQLite em memória
```

`settings_test` usa SQLite porque o usuário do projeto não tem privilégio para criar banco de teste
no MySQL. O que essa escolha não cobre está em [ati/settings_test.py](ati/settings_test.py). Para
rodar contra MySQL de verdade: `conceder_banco_de_teste.py` e depois `manage.py test` sem `--settings`.
Cada teste corresponde a um defeito real ou a uma regra cuja quebra corrompe dado em silêncio — o
detalhe está em [portal/tests/__init__.py](portal/tests/__init__.py).

Três verificações contra o banco local que a suíte não substitui:

```bash
python manage.py verificar_telas          # as 148 telas com o dado que existe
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
- **`espaco_participativo.atividade` é OBRIGATÓRIA de novo desde 21/10/2026** (`ati_acomp.0007`,
  volta à P12). O envio resolve a atividade por **região + plano + código** (`MA04`) — só o código
  é ambíguo (Guaicuy repete códigos entre planos e entre R4/R5). Saíram a tela de vínculo e os
  campos de texto bruto.
- **Regras de conteúdo do envio moram em `portal/regras_tabelas.py`** e valem para os 4 caminhos
  (SQL, CSV, XLSX, grade). ERRO bloqueia; ALERTA grava, avisa quem enviou e vira registro em
  `camf.aviso_envio` para a CAMF (tela "Preenchimento das ATIs", `portal/avisos.py`). Regra nova
  vai lá, com teste em `portal/tests/test_regras_tabelas.py` — e rode
  `limpar_dados_fora_das_regras` (só lista) para ver o que já está no banco quebrando a regra.
- **Devolução do relatório mensal:** a nota revisada pela CAMF é gravada na devolução e ao validar
  (`portal.revisao.notas_vigentes`); devolvida como "Incompleto", a ATI só edita os critérios
  recusados (trava no servidor).
- **E-mail e acesso:** `portal/emails.py` (falha de envio nunca derruba a ação), `portal/acesso.py`
  (verificação em 2 etapas, ligada em produção; "lembrar 30 dias" é cookie assinado que morre na
  troca de senha). Contato da TI = `settings.EMAIL_SUPORTE` (`suporte@camf.org.br`) — use a tag
  `{% email_suporte %}`, nunca escreva o endereço à mão.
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

## Gerar a planilha de folha de pagamento pelo DBeaver (manual → Google Drive)

Procedimento que o Paulo usa para atualizar a aba `folha_pagamento_funcionario` do arquivo
**`Acompanhamento folha`** (Google Sheets no Drive). Registrado em 14/10/2026 a pedido dele.

> **Por que manual, e não o comando?** Existe o `exportar_folha_pagamento --drive`, mas o `--drive`
> depende de autenticação ADC do gcloud (`gcloud auth application-default login --scopes=...drive.file`)
> que nunca foi configurada e deu atrito. **O DBeaver não sobe para o Drive sozinho** — não existe
> botão "DBeaver → Drive". O caminho manual abaixo sempre funciona e é o que o Paulo adotou.

**Passo 0 — a view (cria uma vez).** Na conexão **`monitoramento_ati (LOCAL)`** (porta 3307 — o
banco **antigo**, que tem os ~11.292 registros reais; o banco **novo** está vazio até as ATIs
enviarem RH). ⚠️ **Não rodar na produção antiga (34.23.115.242) sem o Paulo confirmar nesta
conversa** — é DDL, mesmo que `CREATE VIEW` não altere dado.

```sql
CREATE OR REPLACE VIEW view_folha_pagamento_funcionario AS
SELECT
    i.id AS ati_id, i.nome AS ati, f.identificador AS funcionario,
    fc.cargo AS cargo_ati, cp.nome AS cargo_camf, f.dt_contratacao, f.dt_demissao,
    td.nome AS tipo_demissao, fp.ano,
    CONCAT(fp.ano, '-0', IF(fp.mes <= 6, 1, 2))       AS semestre,
    CONCAT(fp.ano, '-0', FLOOR((fp.mes - 1) / 3) + 1) AS trimestre,
    CONCAT(fp.ano, '-', LPAD(fp.mes, 2, '0'))         AS mes,
    NULL AS dif_rescisao, NULL AS dif_total_custo_rh, NULL AS dif_total_pago,
    fp.total_proventos_bruto, fp.outros_descontos_empregado,
    fp.aviso_previo_proporcional_bruto_com_encargos, fp.beneficios_empregado, fp.encargos_patronal,
    fp.indica_apropriacao_atividade, fp.n13_proporcional_bruto_com_encargos,
    fp.n_1_3_ferias_proporcional_bruto_com_encargos, fp.total_custo_rh, fp.observacao,
    fp.valor_total_pago, fp.valor_total_pago_13, fp.valor_total_pago_ferias, fp.valor_total_pago_rescisao,
    fp.valor_usado_saldo_anterior_13, fp.valor_usado_saldo_anterior_ferias,
    fp.valor_usado_saldo_anterior_rescisao, fp.valor_usado_saldo_anterior_total,
    fp.valor_total_rescisao, fc.carga_horaria, fp.funcionario_id, fp.dt_criacao, fp.dt_atualizacao
FROM ati_acomp_funcionario_pagamento fp
JOIN      ati_orc_funcionario         f  ON f.id  = fp.funcionario_id
JOIN      ati_camf_instituicao        i  ON i.id  = f.instituicao_id
LEFT JOIN ati_acomp_funcionario_cargo fc ON fc.funcionario_id = fp.funcionario_id
                                        AND fc.ano = fp.ano AND fc.mes = fp.mes
LEFT JOIN ati_camf_cargo_padrao       cp ON cp.id = fc.cargo_padrao_id
LEFT JOIN ati_camf_tipo_demissao      td ON td.id = f.tipo_demissao_id
ORDER BY i.id, f.identificador, fp.ano, fp.mes;
```

Reproduz as **38 colunas** da aba `folha_pagamento_funcionario` (o **detalhe**, 1 linha por
pagamento). A aba `folha_pagamento` do mesmo arquivo é o **resumo** (27 colunas, `GROUP BY`
ATI/ano/semestre/trimestre/mês) — não foi feita ainda.

**Para atualizar a planilha (cada vez):**
1. Editor SQL em `monitoramento_ati (LOCAL)`: `SELECT * FROM view_folha_pagamento_funcionario;` → `Ctrl+Enter`.
2. Canto superior esquerdo da grade (seleciona tudo) → botão direito → **Cópia avançada → Cópia
   avançada…** → ☑ **Copiar cabeçalho**, ☐ **Valores de células entre aspas** (DESMARCAR — no paste
   o Sheets não interpreta aspas e elas apareceriam literais), delimitadores `\t` e `\n` → **OK**.
3. No navegador: **Google Drive → Acompanhamento folha →** aba **`folha_pagamento_funcionario`**
   (não a `folha_pagamento`) → célula **A1** → **`Ctrl+V`**. Como o arquivo vive no Drive, já fica salvo lá.

**Gotchas:**
- O aviso **"No unique key was found. Data modification is not possible"** ao abrir a view é normal
  (view não tem PK) — não atrapalha copiar nem exportar.
- Se `observacao` tiver quebra de linha, o paste direto pode desalinhar a linha (a colagem só
  entende TAB/ENTER, não aspas). Aí: **Exportar dados → CSV** e no Sheets **Arquivo → Importar**.
- `valor_total_pago` = `valor_total_pago_13 + _ferias + _rescisao` (confirmado no dado real,
  ver `demandas.md` 13/10/2026) — é total de provisões, não o salário do mês.

## Contas de acesso

- **Equipe CAMF:** vem do sistema anterior via `importar_camf_do_antigo`, com ids e hashes de senha
  originais (ambos Django, `pbkdf2_sha256`). Ninguém redefine nada.
- **ATIs:** uma conta por pessoa, padrão `nome.ati` (`rodrigo.nacab`). Criada à mão no `/admin/`:
  (1) criar usuário — `is_staff` não é necessário, o portal tem login próprio; (2) pôr no grupo
  `ATI` (add/change/view, sem delete, só nas tabelas da ATI); (3) vincular à instituição em
  *Usuário ↔ Instituição* — é esse vínculo que define o que a pessoa enxerga; (4) se for gestor,
  grupo `Gestor ATI` também — só ele vê a Conferência e envia o relatório mensal (inclusive a
  devolutiva). Regra em `portal.views.e_gestor`; esconder botão não basta, as views recusam.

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
