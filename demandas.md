# Demandas — painel

## 25/11/2026 — Comunidades do Guaicuy (planilha do Guaicuy)

- `cadastrar_comunidades_guaicuy_2026_11` (`--dry-run`; idempotente): **110 comunidades** (24 R4,
  86 R5) da planilha "Comunidades_Guaicuy (1).xlsx", ligadas ao Guaicuy. Lista copiada no comando.
- **Nomes repetidos levam o município** (decisão do Paulo): Aldeia Indígena Kaxixó, Campo Alegre,
  Porto das Melancias e Porto Novo → "Porto Novo (Três Marias)" etc. Sem isso o nome é ambíguo e a
  linha vira pendente. Casa por (nome, município): o "Campo Alegre" da NACAB (Esmeraldas) não é usado.
- A conferir com o Guaicuy: planos falam em 22 comunidades na R4 (planilha tem 24); a Aldeia Kaxixó
  aparece em Pompéu e Martinho Campos (pode ser a mesma).

## 25/11/2026 — Relatório mensal: anexar em "Em andamento" + "Usar este arquivo"

- **"Em andamento" mostra os quadros de anexo** (bloco novo `anexos` em
  `camf/monitoramento_regras.py`). Data de entrega, quantidade e nota seguem só em "Concluída";
  anexo em andamento não é exigido (`documentacao`/`criterios_qualidade` continuam só em concluída).
- **"Arquivos de meses anteriores desta entrega"** (`_evidencias_anteriores`): arquivos das outras
  fichas da mesma meta + região + nº de entrega. **"Usar este arquivo"**
  (`acao=usar_evidencia_anterior`) cria evidência apontando para o mesmo arquivo em disco, sem novo
  upload. Só aceita id da lista (outra ATI/entrega é recusada); na devolução restrita, só critério
  recusado. Sem migration.
- Motivo: IBGP/ADAI queriam guardar documentos ao longo dos meses; as fichas 63–66 do IBGP
  (outubro) foram reabertas em produção no mesmo dia (`enviado_em = NULL`, nada apagado).
- **Concluída → Em andamento mantém as evidências** (decisão do Paulo, 25/11, relato do Ian/ADAI:
  o aviso dizia que apagaria os anexos). Saem só data de entrega e quantidade. Para "Não iniciada"
  ou "— escolha —" continua apagando tudo (regra do João, 07/10).
- Meta 7 da ADAI "sem anexo": conferido em produção — fichas 37, 44 e 51 mostram a seção 3 com os
  botões. Hipótese: o mês aberto ainda não tinha ficha (na tela de **criar** ficha a seção 3 só
  aparece depois do primeiro "Salvar").

## 24/11/2026 — Espaço participativo: catálogo POR ATI, Visualizar/Editar, trava por prazo, pendentes

Decisões do Paulo em 24/11 (detalhe e análise de impacto completa no `demandas.md` do workspace).
Responde aos pontos 1 e 3 da reunião com a ADAI registrados pelo João (branch `João-Dev`, `b6b4793`).

- **Catálogo por ATI**: `camf.comunidade_instituicao` e `ati_camf.categoria_espaco_participativo_instituicao`.
  O envio só aceita comunidade/categoria ligada à ATI. **Ligação por ATI, não por região** (decisão do
  Paulo; o Guaicuy enxerga R4 e R5 juntas). Catálogo novo chega por planilha → comando (sem tela).
- **Fora do catálogo = pendente**, não recusa: texto em `nome_informado` / `categoria_informada`; a TI
  resolve em `/portal/espaco/pendentes/`. `N/A (4)`, "Outros (4)" → comunidade **Outra**.
- **`id_externo` obrigatório**. **Visualizar** e **Editar** (atividade principal fixa, sem excluir).
- **Trava**: espaço em ficha enviada ou com prazo (`meta_prazo.data_prevista`) vencido não muda — nem
  por Editar, nem por reenvio. A CAMF clica **Liberar edição** na lista; vale uma gravação.
- **Não entram** (Paulo): "substituir × adicionar" no reenvio; pedido de ajuste pelo sistema (a ATI
  fala com a CAMF).
- Carga/verificação: `ligar_catalogo_por_ati` (só lê; `--gravar`), `cadastrar_catalogo_ibgp_2026_11`,
  `cadastrar_catalogo_guaicuy_2026_11` (só categorias; comunidades aguardam planilha).
- **25/11:** comparação de nome tolerante (`portal.catalogo_ati.chave_nome`: travessão/hífen, apóstrofo
  curvo/reto, espaço duplo, maiúscula, NFC) + `reconciliar_pendentes`. **Log de erros** (`LOGGING` em
  `ati/settings.py`, traceback no journal) + `reproduzir_post_relatorio` (refaz o Salvar de uma ficha
  numa transação desfeita). Em produção em `556027d`.
- **Atualizar a VM sem migration:** `pull` + recarga suave `systemctl kill -s HUP --kill-whom=main
  monitoramento` — não derruba quem está usando. `restart` só quando há migration.

## 16/11/2026 — Evidência do relatório mensal: .pptx e erro de anexo claro

Origem: a NACAB não conseguiu anexar um `.zip` de mobilização e não entendeu o erro. O zip tinha 3
áudios (`.mp3`/`.ogg`/`.mpeg`). Pela regra do tudo ou nada, os outros 19 arquivos também não
entraram, e o aviso "3 problema(s)" aparecia no topo da ficha, longe do botão.

- `.pptx` entra em `EXTENSOES_EVIDENCIA`. O texto exibido à ATI fica em `FORMATOS_EVIDENCIA_TEXTO`:
  mantenha os dois juntos.
- O erro de anexo vai para `erro_anexo` (não `erros`) e é exibido dentro do quadro do slot
  (`_erro_anexo.html`). O form posta para `#<âncora>`. A mensagem diz que nada foi salvo e nomeia
  arquivo + `.zip` de origem.
- `seguranca.extrair_arquivos_zip`: nome em cp850 do zip do Windows corrigido (`_nome_legivel`);
  lixo de sistema (`Thumbs.db`, `__MACOSX/`, `~$*`…) ignorado.
- JS na ficha confere formato, 40 MB/arquivo e **45 MB/envio** antes do upload. Esse é o
  `client_max_body_size` do nginx; acima dele a ATI via a página crua 413. Se o nginx mudar, mude
  a constante `LIMITE_ENVIO` em `relatorio_form.html`.
- Em aberto: aceitar áudio como evidência é decisão do Paulo.

## 🚀 20–21/10/2026 — Relatório mensal v2, e-mail, regras do envio, avisos para a CAMF

> Backlog montado em Scrum em 20/10 e validado pelo Paulo; implementado, testado no localhost pelo
> Paulo e **colocado em produção em 21/10**. Este é o registro técnico para quem chega ao
> repositório; o roteiro de teste e o painel diário ficam no workspace local do Paulo.

### Commits (todos em `main` e `João-Dev`, push direto, sem PR)

| Commit | Conteúdo |
|---|---|
| `c990552` | Sprints 1, 2, 3 + espaço participativo por código de atividade |
| `447b6c0` | Regras de conteúdo no envio (itens H e I) + `limpar_dados_fora_das_regras` |
| `ca8abfa` | Contato da TI vira `suporte@camf.org.br` (`EMAIL_SUPORTE`) |
| `700c5dd` | Login: sai a frase "Cada login enxerga só os dados da própria ATI." |
| `0034a4e` | Avisos na tela da CAMF (item J), nome original da evidência, ajustes de regra |

### Mudanças de schema (todas fora das tabelas do contrato com as ATIs, exceto a do espaço)

| Migration | O quê |
|---|---|
| `camf.0036` | `registro_entrega.situacao_prazo` perde a opção `atencao` (sem dado real com ela) |
| `ati_acomp.0007` | `espaco_participativo.atividade` volta a ser **obrigatória**; saem `plano_bruto`, `atividade_bruta`, `atividades_secundarias_bruto`. Apaga antes os espaços sem atividade (produção: 0) |
| `camf.0037` | `registro_entrega_evidencia.nome_original` |
| `camf.0038` | tabela nova `camf.aviso_envio` |

Nenhuma coluna nova em `lancamento`, `atividade`, `meta`, `orcamento_*`, `fornecedor`,
`funcionario`, `timesheet` (regra de ouro nº 6).

### Decisões do Paulo que mudam registros antigos

- **Revogada a decisão de 07/10** (evidência como link do Drive): o upload continua no sistema; o
  backup para o Drive é manual, pelo botão "Backup das evidências".
- **Revogada a tela de vínculo de 08/10** ("Vincular espaços participativos"): espaço
  participativo exige plano + código da atividade no envio (região + plano + código — só o código
  é ambíguo no Guaicuy). Volta à P12 de 14/08.
- "Situação em relação ao prazo": sai "Atenção"; o sistema sugere dentro/atraso pela data.
- Devolução "Incompleto": a ATI só edita os critérios recusados. "Rejeitado": libera tudo.
- A nota revisada pela CAMF passa a ser GRAVADA na devolução e ao validar (antes era só prévia —
  era o bug "a nota continuava a da ATI").
- Nenhum valor negativo, nem em `lancamento`; período válido 2025-01-01 a 2027-12-31 para todas.
- Erro bloqueia só o que quebra o dado; "fora de época", orçamento das atividades × rubrica e
  horas planejadas × carga são AVISO. Contas de RH (bruto/líquido): sem regra ("dá muita
  confusão" — o bruto vinha menor que a soma em 33 de 931 linhas; líquido não fechava em nenhuma).
- CNPJ alfanumérico (emitido desde jul/2026) aceito; CPF não muda.
- Contas com senha padrão continuam assim — risco aceito, atenuado pela verificação em 2 etapas.

### Módulos novos

| Arquivo | Papel |
|---|---|
| `portal/regras_tabelas.py` | regras de conteúdo por linha e por lote (erro × aviso), CNPJ |
| `portal/avisos.py` | avisos para a CAMF: registro do envio + conferência ao vivo + "visto" |
| `portal/acesso.py` | verificação em 2 etapas, "lembrar 30 dias", esqueci minha senha, admin pelo login do portal |
| `portal/emails.py` | envio de e-mail (falha nunca derruba a ação) |
| `portal/backup.py` | ZIP das evidências por mês, em fluxo |
| comandos | `auditar_contas_email`, `gerar_pagina_fora_do_ar`, `limpar_dados_fora_das_regras` |

### Auditoria do envio de script SQL (21/10)

28 ataques pelo caminho real do upload, sem gravar: só-INSERT e FK real já resistiam (21/21);
as regras de conteúdo furavam 7. Depois das regras: **0 falhas em 28**. O script da auditoria
fica no workspace local do Paulo (`historico/.../explicação/auditoria_sql.py`; só valida, nunca
grava, exige o banco LOCAL) — refazer a cada mudança grande no importador:
`manage.py shell -c "exec(open(r'<caminho>/auditoria_sql.py', encoding='utf-8').read())"`
⚠️ `<caminho>` é marcador: troque pelo caminho real da pasta `explicação/`.

### Produção (21/10/2026)

- VM estava em `a007743`, **atrás** do merge do João: o primeiro `pull` trouxe 28 migrations.
- E-mail: conta `suporte@camf.org.br` no **Google Workspace** (não Microsoft 365 — o domínio é do
  Google e o SMTP AUTH da Microsoft está sendo desligado), senha de app no `.env`.
- `DOIS_FATORES_ATIVO=True`. Todas as 20 contas ativas com e-mail.
- `error_page 502 503 504 /static/fora_do_ar.html;` no bloco 443 do nginx; `client_max_body_size 45M`.
- `limpar_dados_fora_das_regras` em produção: nada fora das regras.
- Ubuntu atualizado e reiniciado (kernel 7.0.0-1014-gcp). `do-release-upgrade` NÃO feito, de propósito.
- Testes: **391** (`manage.py test --settings=ati.settings_test`). Um intermitente conhecido
  (`EdicaoOtimistaRascunho...token_desatualizado`) — relógio do Windows.

---


## ⚠️ 14/10/2026 — Meta 7 (e 17/14): mais de um processo decisório no mesmo mês — NÃO suportado, ponto de ajuste futuro

**Pergunta do João**: se a ATI registrar, no mesmo mês, dois processos decisórios diferentes da
meta 7 (ex. entrega 2 em outubro E entrega 3 também em outubro), o sistema distingue os dois?

**Resposta: hoje não.** Dois pontos travam isso, de propósito mantidos como estão por decisão do
João (14/10/2026) — não é bug desconhecido, é limitação aceita por ora:

1. A checagem de duplicidade em `relatorio_novo_view` (`portal/relatorio.py`) considera só
   `(meta, região, período_avaliatorio)`, sem olhar `n_entrega` — se já existe um registro da meta 7
   naquele mês/região (qualquer processo), tentar criar um segundo com outro processo abre o
   registro existente em vez de criar um novo.
2. O panorama (`relatorio_lista_view`) monta a lista `feitos` indexada só por `(regiao_id, meta_id)`
   — mesmo que existissem dois registros no banco para o mesmo mês, só um apareceria na tela.

**Decisão (14/10/2026): fica como está.** Não implementar agora; manter documentado aqui como
ponto de ajuste futuro, caso vire necessidade real (ex. duas ATIs ou duas rodadas do mesmo processo
decisório precisando de registros distintos no mesmo mês).

---

## 💰 13/10/2026 — `funcionario_pagamento.valor_total_pago` = soma de 13º+férias+rescisão (dúvida NACAB) — ⏳ corrigir exemplos

**Origem**: pergunta do Rodrigo (NACAB) — *"`valor_total_pago = soma(valor_total_pago_13,
valor_total_pago_ferias, valor_total_pago_rescisao)`?"*

**Resposta, confirmada no DADO REAL**: **sim**. Rodado contra o banco antigo `monitoramento_ati`
(localhost:3307, a cópia que as ATIs de fato populavam), tabela `ati_acomp_funcionario_pagamento`:

| métrica | valor |
|---|---|
| total de linhas | 11.292 |
| linhas onde `valor_total_pago` = `_13 + _ferias + _rescisao` | **11.292** |
| linhas onde NÃO bate | **0** |
| linhas com evento (13º/férias/rescisão ≠ 0) | 2.901 |
| `SUM(_13+_ferias+_rescisao)` × `SUM(valor_total_pago)` | 17.619.846,10 = 17.619.846,10 |

Zero exceções, e os totais batem **ao centavo** — incluindo 2.901 linhas com evento real (ex.:
id 3 → 1.325,00 + 15.760,24 = 17.085,24). A coluna é o **total pago de provisões** (13º + férias +
rescisão), casando com os `valor_usado_saldo_anterior_*`; **não** é o salário do mês (esse fica em
`total_proventos_bruto` / `total_custo_rh`).

> ⚠️ **Lição de método**: a primeira resposta que dei foi "não é a soma" — eu tinha confiado nos
> valores de EXEMPLO do projeto novo (`seed_demo`, `portal/tabelas.py`), que são fictícios e
> **inconsistentes** com a regra real. Só o dado real resolveu. Para pergunta de semântica de
> coluna herdada, ir ao banco antigo primeiro.

**⏳ Mudança a fazer (os exemplos ensinam a relação errada):** os `exemplo_valores` de
`funcionario_pagamento` trazem `valor_total_pago=6200` com os três eventos em `0` — o que viola a
regra (se os três são 0, `valor_total_pago` tem de ser 0). Esses exemplos vão nas abas de instrução
geradas por `gerar_exemplos_orcamento`, então ensinam a ATI errado. Corrigir para um exemplo
coerente em:
- `portal/tabelas.py` (`exemplo_valores` de `funcionario_pagamento`, ~linha 399)
- `ati_camf/management/commands/seed_demo.py` (`seed_funcionario_pagamento`, ~linha 588)

Correção é só de dado de exemplo — **não toca schema nem `lancamento`**. Aguarda o Paulo mandar
aplicar.

---

## 🔒 09/10/2026 — ATI não edita/exclui tabela financeira pelo portal (reversível) — ✅ FEITO

**Decisão do Paulo**: com a conta da ATI, **desabilitar** (não remover — pode voltar no futuro) os
botões **Editar** e **Excluir** em todas as tabelas financeiras de `ati_orc` e `ati_acomp` (o CRUD
genérico do portal, grupos orc/acomp/rh). A ATI continua **vendo** e **enviando** (Novo/planilha/
grade); para alterar ou excluir um registro, manda e-mail à CAMF, que avalia com o time.
**Finalístico fica como está** (espaço participativo e relatório mensal têm telas próprias, fora do
CRUD genérico — não foram tocados). **CAMF não é afetada** (continua editando/excluindo).

**Como foi feito** (reversível por uma flag):
- `portal/views.py` — constante `ATI_PODE_EDITAR_FINANCEIRO = False` (voltar para `True` religa
  tudo). `pode_editar_financeiro(user)`: CAMF sempre pode; ATI só com a flag ligada.
- Esconder o botão **não basta** — os endpoints `crud_form_view` (quando é edição, `pk` != None) e
  `crud_delete_view` também recusam a ATI no servidor e redirecionam com mensagem. Criar (`pk`
  None) segue liberado — a trava é só sobre alterar/excluir o que já existe.
- `_lista_tabela.html` — botões só aparecem com `pode_editar`; senão, um "—" e um aviso explicando
  que é por e-mail à CAMF. `EMAIL_CONTATO_CAMF` (em `views.py`, vazio por ora) pode receber o
  endereço a exibir na mensagem.

**Testado**: `portal/tests/test_bloqueio_edicao.py` (5 testes: ATI não vê botão, editar/excluir por
URL direta bloqueados, criar ainda liberado, CAMF livre). Suíte completa **187/187**,
`verificar_telas` 147 telas ok. Um teste de `test_preenchimento` que editava como ATI passou a usar
a conta da CAMF (o invariante que ele testa continua valendo para quem pode editar).

> Escopo seguido à risca: só **Editar/Excluir**. Novo, envio de planilha/script e grade **não**
> foram travados (não foi pedido). Se quiser travar também esses caminhos de alteração, é um ajuste
> à parte — avisar.

---

## ▶️ RETOMAR AQUI — 09/10/2026 — o que shippou na leva de 08/10 e o que resta

**Feito e testado no banco local (182 testes, `verificar_telas` ok), tudo nesta leva:**
- **Relatório mensal** — botão "Enviar" (liga a trava `enviado_em`), **Módulo de Revisão da CAMF**
  (`/portal/revisao/`: lista, veredito status/comentário, evidência inline img/PDF, "incompleto"
  reabre), e **trilha de auditoria** `registro_entrega_historico` (criado/enviado/revisado).
- **Espaço participativo** — envio **sem plano/atividade** (viram texto bruto), tela de **vínculo
  da CAMF** (`/portal/revisao-espaco/`: automático por heurística ou manual). Schema aprovado:
  `atividade` opcional, `encaminhamento_demandas` funde 2 campos, 3 campos `*_bruto`.
- **Evidência** — limite **40 MB**, **seleção múltipla** e **upload de `.zip`** (expande, com
  proteção zip-slip/zip-bomb).
- **Conferência** — seção "Produção da equipe" (relatório mensal + espaço participativo).
- Planilha de espaço participativo alinhada ao modelo do João (vírgula em IDs, fuso nas datas,
  total de profissionais derivado).

**Contas de teste local** (banco local só): `demo.ibgp`/`demo.camf`, senha `Demo@2026Teste!`.

**Decidido, NÃO implementado (aguarda schema/confirmação):**
- `fornecedor`: 2 campos novos (nome + código internacional) — tabela de contrato das ATIs.
- Edição concorrente do relatório mensal (otimista × pessimista — falta escolher).
- Espaço participativo: coluna `ID_espaço_participativo` virar `id_externo` + `unique_together`
  (deduplicação) — muda schema de tabela no dump.

**⚠️ Não verificado em produção:** se o nginx/gunicorn da VM aceita 40 MB de upload
(`client_max_body_size`). O limite de 40 MB no Django não adianta se o servidor cortar antes.

---

## 🔗 08/10/2026 — Espaço participativo sem plano/atividade no envio + vínculo na Revisão — ✅ FEITO, schema aprovado

**Decisão do Paulo**: a planilha do João é a referência correta, e o fluxo muda — a ATI deixa de
precisar informar plano de trabalho e atividade no envio (viram texto livre, opcionais); o upload
sempre aceita e o espaço nasce **pendente de vínculo**; uma tela de Revisão nova deixa a CAMF
clicar **"Vincular automaticamente"** (heurística por texto) e, quando não resolve, vincular à mão.
"Outras atividades" (secundárias) passam pelo mesmo mecanismo.

### Schema (`ati_acomp.espaco_participativo`) — aprovado explicitamente, migration `0006`

| Campo | Mudança |
|---|---|
| `atividade` | Deixou de ser `NOT NULL` — reverte a decisão P12 de 14/08. `None` = pendente de vínculo. |
| `encaminhamentos` + `demandas` | **Apagados** (decisão do Paulo) |
| `encaminhamento_demandas` | **Novo** — substitui os dois de cima, texto único |
| `plano_bruto`, `atividade_bruta`, `atividades_secundarias_bruto` | **Novos** — texto cru da planilha, só preenchidos enquanto pendente; ficam `None` assim que o vínculo resolve |

### Importador (`portal/espaco_servico.py`) — reestruturado

- `COLUNAS` mudou: `regiao` é **nova e obrigatória** (antes a região vinha indireta, da atividade —
  agora é a ÚNICA forma de saber de quem é o espaço, e é checada contra `instituicao_regiao` da
  conta que está enviando). `plano_bruto`/`atividade_bruta`/`atividades_secundarias` não são mais
  validados no envio — só capturados como texto.
- `preparar(dados, inst)` — **assinatura mudou** (não recebe mais `indice`/`ambiguos`; chamadas
  atualizadas em `portal/espaco.py` e no comando `importar_espaco_participativo`).
- **`vincular_automaticamente(esp)` (novo)** — só roda quando chamado explicitamente (nunca sozinho
  no upload, decisão do Paulo). Heurística: a instituição sai da região (`instituicao_regiao`
  vigente); o plano candidato sai de instituição+região (geralmente 1 ou 2); se houver 2, adivinha
  o tipo pelo texto de `plano_bruto` ("particip" → Participação Informada, "anexo" → Anexo I.1);
  a atividade sai do código antes do `" - "` em `atividade_bruta`, buscado dentro do plano
  resolvido. Mesmo mecanismo pras secundárias (`atividades_secundarias_bruto`, separadas por `;`
  ou `,`). Nunca lança exceção — o que não resolve fica como estava, com mensagem explicando por quê.

### Tela nova — Revisão de vínculo (`portal/revisao_espaco.py`, só `is_staff`)

- `/portal/revisao-espaco/` — lista espaços com `atividade=None`, filtrável por ATI.
- `/portal/revisao-espaco/<id>/` — mostra o texto bruto, botão **"Vincular automaticamente"**
  (`acao=auto`), e formulário manual (`acao=manual`, select de atividade + multi-select de
  secundárias, limitado às atividades da instituição dona do espaço).
- Item novo na sidebar, dentro do bloco `is_staff`, ao lado de "Revisão do relatório mensal".

### Achado e correção à parte: bug de ordenação de migration (pré-existente, não causado por isto)

A migration nova (`ati_acomp.0006`) mudou o resultado do ordenamento topológico do grafo de
migrations e expôs uma fragilidade antiga: `ati_camf.0006_delete_tipo_documento_conta_bancaria`
não tinha dependência explícita garantindo que rodasse DEPOIS de `ati_acomp.0004` (que ainda
referencia aquele model via `conta_bancaria_documento`/`conta_bancaria_extrato`, removidos nessa
mesma migration). Sem a garantia, o SQLite de teste (que reconstrói o banco do zero) podia aplicar
a exclusão antes da criação, e qualquer `AlterField` subsequente quebrava ao tentar recriar a
tabela. **Corrigido** acrescentando a dependência que faltava — não muda nada no MySQL local/
produção (são só metadados de ordem, a migration já estava aplicada nos dois).

**Verificado**: `manage.py test --settings=ati.settings_test` — **182/182** (39 testes em
`test_espaco.py`, reescrito quase por inteiro, + 6 novos em `test_revisao_espaco.py`).
`verificar_telas` — 147 telas ok. `makemigrations --check` — sem pendência.

**Testado end-to-end no banco local (MySQL) de verdade**, não só SQLite: criei um espaço da IBGP
sem plano/atividade pelo portal → apareceu na lista de pendentes da Revisão → abri o detalhe →
cliquei "Vincular automaticamente" sem texto nenhum (ficou pendente, sem erro) → criei outro COM
texto (`"6 - Convite para Conselheiros"`) → vinculação automática resolveu certinho contra a
atividade real da IBGP e limpou o texto bruto.

### O que ficou de fora de propósito

- Geração do `.xlsx`/`.csv` de exemplo não foi redesenhada pra imitar visualmente a planilha nova
  do João (cabeçalhos continuam `snake_case` técnico, como sempre foi neste projeto) — só o
  **conteúdo**/fluxo foi alinhado. Se quiser os cabeçalhos literais em português, é outra tarefa.
- O comando `importar_espaco_participativo` (CAMF, nunca rodou contra dado real) foi adaptado pra
  não quebrar, mas não ganhou nenhuma tela/UX nova — segue uso por linha de comando.
- Revisão em lote (vincular vários de uma vez) não entrou — um por vez, mesma régua do relatório
  mensal.

---

## 🗂️ 08/10/2026 — "Novo Modelo Planilha Espaços Participativos": 3 das 4 divergências corrigidas — ✅ FEITO

**Decisão do Paulo**: a planilha nova do João é a referência correta — o sistema é quem estava
errado nos 3 pontos abaixo (achados na conferência anterior, mesmo dia). Corrigido em
`portal/espaco_servico.py`, sem schema novo, retrocompatível (quem ainda manda no formato antigo
continua funcionando).

| # | O que mudou | Como |
|---|---|---|
| 1 | **Total de profissionais sem coluna própria** | `preparar()`: se `total_profissionais` não vier na linha, soma o detalhe de `Equipe (por função)` em vez de gravar 0. Se vier, o valor informado continua prevalecendo (não força recálculo de quem já manda do jeito antigo). |
| 2 | **"ID Participantes" por vírgula** | `_ids()` agora separa por `;` OU `,` (`re.split(r'[;,]', ...)`) — aceita os dois formatos. Comunidades e Equipe continuam só `;` (a planilha nova também usa `;` nesses dois, não mudou). |
| 3 | **Datas com fuso horário** | `parse_dt()` ganhou um fallback com `datetime.fromisoformat` para ISO 8601 com offset (`-03:00`) ou sufixo `Z` (UTC). Como o projeto usa `USE_TZ=False` (horário local ingênuo em todo o resto do banco), um valor com fuso é convertido para `America/Sao_Paulo` e devolvido sem tzinfo — testei que `12:00Z` vira `09:00` local, não grava a hora UTC crua. |

**Testado**: 6 testes novos em `portal/tests/test_espaco.py` (vírgula, ponto-e-vírgula ainda
funciona, total derivado, total informado prevalece, fuso por offset, fuso `Z`, sem fuso continua
ok). Suíte completa: **167/167**. `verificar_telas` — 147 telas ok. `makemigrations --check` — sem
mudança de schema, como esperado (os 3 pontos eram só normalização de dado).

### ⚠️ O 4º ponto (deduplicação) fica de fora — é schema, preciso da sua confirmação direta

A planilha nova tem uma coluna ("ID_ATI_Local" / "ID único do espaço participativo") que não
corresponde a nada no banco — `espaco_participativo` não tem `id_externo` nem `unique_together`
alguma, diferente de `participante` e das tabelas-filhas. Hoje, subir a mesma planilha duas vezes
cria espaço duplicado, sem aviso. Resolver isso de verdade significa acrescentar uma coluna na
tabela-pai (ela está no dump de produção) — por isso não toquei nela ainda, mesmo com "a planilha é
a correta, o banco está errado" já dito: a regra que você mesmo fixou em 17/09 é que aprovação de
um ponto geral não vale como aval pra mexer em schema — pergunto direto, separado:

**Posso acrescentar `id_externo` (texto, opcional) + `unique_together` em `espaco_participativo`,
pra usar como chave de deduplicação igual já existe em `participante`?**

---

## 📊 08/10/2026 — Tela de Conferência: seção "Produção da equipe" (relatório mensal + espaço participativo) — ✅ FEITA, testada pelo Paulo no navegador

**Pedido do Paulo**: a Conferência (hoje só financeira — rubrica × atividade × contratado) passa a
servir também o supervisor da ATI, mostrando o que a equipe está construindo no relatório mensal e
no espaço participativo, sem precisar abrir tela por tela.

**Decisões tomadas na conversa**: orçamento continua sem rastreio por pessoa (tabela do contrato
das 4 ATIs — regra de ouro nº 6, não se mexe). Espaço participativo também sem rastreio por pessoa
— não por regra de contrato, mas porque o Paulo apontou que `dt_criacao`/`dt_atualizacao` (que já
existiam no model) já respondem "o quê" e "quando" sem precisar de coluna de usuário nova. Relatório
mensal mostra "por quem" de graça, porque `preenchido_por` já existia (ver seção de trilha de
auditoria abaixo) — mas é só "quem salvou por último", não histórico completo.

**Zero schema novo** — só a `conferencia_view` (`portal/views.py`) e o template
(`portal/templates/portal/conferencia.html`) ganharam:
- 3 cartões de estatística: relatórios enviados no mês corrente, quantos marcados "incompleto"
  pela CAMF, espaços participativos cadastrados no mês.
- Tabela "Relatório mensal — atividade recente": região, meta, mês, status, enviado em, por quem,
  atualizado em (20 mais recentes).
- Tabela "Espaço participativo — atividade recente": atividade, região, categoria, criado em,
  atualizado em (20 mais recentes, sem coluna de usuário).

**Verificado**: `manage.py test --settings=ati.settings_test` — 158/158 (sem teste dedicado novo
ainda — a tela foi conferida direto no navegador local pelo Paulo, que confirmou "tá ok").
`makemigrations --check` — nenhuma mudança de schema.

⚠️ **Pendência que ficou**: não escrevi teste automatizado específico pra essa seção (só rodei a
suíte geral, que não cobre as duas tabelas novas). Vale fechar depois, não é bloqueio.

---

## 🕒 08/10/2026 — Trilha de auditoria do relatório mensal (Fase 2) — ✅ FEITA, schema novo aprovado

**Decisão do Paulo**: opção B (uma tabela só, não duas) — loga só `criado`/`enviado`/`revisado`;
"editado" (cada salvar de rascunho) fica de fora de propósito, pra não gerar uma linha por clique.
Tabela nova **aprovada explicitamente** antes da migration (regra de ouro nº 6 do `CLAUDE.md`).

**Tabela**: `camf.registro_entrega_historico` (`camf/models.py`, migration
`0009_registro_entrega_historico`) — `registro_entrega` (FK), `tipo_evento` (choices: criado/
enviado/revisado), `usuario` (FK User), `status_anterior`/`status_novo`/`comentario` (só
preenchidos quando `revisado`), `dt_evento` (auto_now_add). **Imutável por convenção de código**
(só `INSERT`, nunca `UPDATE`/`DELETE` — não tem trigger de banco impondo isso, de propósito, pra
não pesar mais do que o problema pede).

**3 pontos de escrita, cada um dentro da transação que já existia**:
- `portal/relatorio.py:relatorio_novo_view` → `criado`
- `portal/relatorio.py:relatorio_editar_view` (`acao=='enviar'`) → `enviado`
- `portal/revisao.py:revisao_detalhe_view` (POST) → `revisado`, com status antes/depois + comentário

**Exibida** na tela de revisão (`revisao_detalhe.html`), painel "Linha do tempo", acima do
formulário de veredito — a CAMF vê quem criou, quando enviou, e todo histórico de revisões antes
de dar um novo veredito.

**Verificado**: `manage.py test --settings=ati.settings_test` — 160/160 (6 testes novos:
`test_criar_relatorio_grava_historico`, atualização de `test_enviar_trava_edicao`, e 4 em
`test_revisao.py`). `verificar_telas` — 147 telas ok. **Fluxo completo testado end-to-end no banco
local** via Django test client (não só unitário): criar → enviar → revisar, as 3 linhas gravadas
com o usuário certo, conferido também a renderização da linha do tempo na tela real.

**Não testado num navegador real** — só test client. Abrir no `runserver` local antes de produção.

---

## 🔎 08/10/2026 — Módulo de Revisão (CAMF) do relatório mensal — FASE 1 ✅ FEITA

**Implementado** (depois do plano abaixo ser aprovado pelo Paulo, mesmo dia): os 3 arquivos novos
+ os 2 ajustados, exatamente como planejado, zero schema novo.

| O quê | Onde |
|---|---|
| Botão "Enviar relatório" (achado que faltava — ver seção "Achado" abaixo) | `portal/relatorio.py:relatorio_editar_view` (`acao == 'enviar'`), `relatorio_form.html` |
| Lista de revisão | `portal/revisao.py:revisao_lista_view` + `portal/templates/portal/revisao_lista.html` |
| Detalhe + veredito (status/comentário) | `portal/revisao.py:revisao_detalhe_view` + `revisao_detalhe.html` |
| Pré-visualização inline de evidência (imagem/PDF) | `portal/templates/portal/_revisao_evidencia.html` + filtros `e_imagem`/`e_pdf` em `portal/templatetags/portal_extras.py` |
| URLs | `portal/urls.py` — `revisao/` e `revisao/<int:pk>/` |
| Nav | `_base_app.html`, dentro do bloco `is_staff` já existente |
| Testes | `portal/tests/test_revisao.py` (novo, 7 testes) + `EnvioRelatorio` em `test_relatorio.py` (2 testes) |

**Verificado**: `manage.py test --settings=ati.settings_test` — 158/158. `verificar_telas` — 147
telas, nada vazando. **Testado o fluxo completo end-to-end no banco local** (Django test client,
não só unitário): ATI envia → CAMF vê na lista → CAMF abre o detalhe e vê a evidência → CAMF marca
"incompleto" com comentário → `enviado_em` zera sozinho → ATI reabre o relatório e vê o retorno da
CAMF na tela. Ficou um registro de teste no banco local nesse estado (meta 7, NACAB-R3) — serve de
demonstração ao abrir `/portal/revisao/` e `/portal/relatorio/<id>/` no navegador.

**Não verificado num navegador real** — só pelo test client. Abrir no `runserver` local antes de
considerar pronto para produção (mesma régua do `verificar-telas-antes-de-deploy`).

**O que ficou de fora de propósito** (Fase 2, schema novo, não codificada): trilha de auditoria
imutável (quem revisou o quê, toda vez — hoje só guarda o ÚLTIMO veredito) e revisão em lote. Ver
plano completo abaixo, mantido como registro.

---

## 🔎 08/10/2026 — Plano: Módulo de Revisão (CAMF) do relatório mensal — PLANEJADO, NÃO IMPLEMENTADO

**Pedido do Paulo**: "como time da CAMF eu quero acessar o sistema na tela de revisão e acessar os
relatórios mensais e visualizar os arquivos que eles enviaram". Isto fecha a pendência que já estava
registrada desde 06/10 ("B · Módulo de revisão — visualizar a foto/PDF dentro do sistema", seção
mais abaixo neste arquivo) — aquele registro dizia *"Hoje não existe nenhuma tela de revisão... só
pro grupo CAMF"*. Este é o plano completo, pra executar sem parar pra decidir no meio.

### O que já existe e o plano reaproveita (not reconstruir nada)

| Peça | Onde | O que já faz |
|---|---|---|
| `registro_entrega.status` | `camf/models.py:505` | Já existe, 6 valores (`pendente/validado/incompleto/rejeitado/cancelado/excluido_fonte`), **nunca é setado por tela nenhuma hoje** — fica sempre no default `pendente` |
| `registro_entrega.comentario` | `camf/models.py:506` | Campo de texto livre já existe, também nunca usado por tela nenhuma |
| Controle de acesso a arquivo | `portal/arquivos.py:servir_arquivo` | **Já libera qualquer `is_staff`/grupo CAMF pra baixar evidência de QUALQUER ATI** (linha 111: `e_da_camf = request.user.is_superuser or request.user.groups.filter(name='CAMF').exists()`) — **zero mudança necessária aqui**, a CAMF já pode acessar o arquivo de qualquer ATI pela URL, só falta a tela que lista e linka |
| Padrão de tela só-CAMF | `portal/preenchimento.py` | `_exigir_staff()` (404 pra quem não é `is_staff`, não 403 — a tela nem existe pra ATI), módulo próprio, templates em `portal/templates/portal/` |
| Dados organizados por slot de evidência | `portal/relatorio.py:395-406` (dentro de `relatorio_editar_view`) | Já monta `criterios_info` (cada critério com suas evidências), `evidencias_produto_principal`, `evidencias_outras` — é exatamente a estrutura que a tela de revisão precisa, só que hoje só roda pro dono do relatório |
| Nav da sidebar | `portal/templates/portal/_base_app.html:53-56` | Bloco `{% if request.user.is_staff %}` já existe (usado por "Preenchimento das ATIs") — só acrescentar um `<a>` dentro dele |

### ⚠️ Achado que trava o conceito de "enviado" — precisa entrar no escopo

O commit do João (`01ab6ee`, "trava por envio") criou o campo `registro_entrega.enviado_em` e a
checagem `pode_editar = inst is not None and registro.enviado_em is None`
(`portal/relatorio.py:335`) — mas **nada em todo o código escreve em `enviado_em`**. Conferi com
`grep` no projeto inteiro: zero ocorrência de atribuição. Ou seja, hoje `pode_editar` é sempre
`True` na prática — a trava existe no banco e na leitura, mas o botão/ação que a aciona nunca foi
construído. Resultado prático: **não existe hoje uma fronteira real entre "rascunho" e "enviado"**.

Isso importa pro módulo de revisão porque revisar um rascunho que a ATI ainda está editando não faz
sentido — a CAMF validaria algo que pode mudar embaixo dela no minuto seguinte. Por isso a Fase 1
abaixo inclui ligar o botão "Enviar" que falta, não só a tela de revisão.

### Fase 0 — decisões a confirmar com o Paulo antes de codar (nenhuma travou ainda)

1. **Quais dos 6 valores de `status` a CAMF escolhe na revisão?** Minha leitura: `validado`,
   `incompleto`, `rejeitado` são os três que fazem sentido como veredito humano; `pendente` é o
   estado inicial (não se escolhe, é o que já vem); `cancelado`/`excluido_fonte` parecem estados de
   ciclo de vida do dado (a linha inteira saiu de cena), não vereditos de revisão — confirmar.
2. **`incompleto` reabre a edição pra ATI automaticamente?** Proposta (zero schema novo): ao marcar
   `incompleto`, o backend zera `registro.enviado_em` — como `pode_editar` já checa só isso, a ATI
   volta a poder editar sem precisar de nenhum campo novo nem de "janela de complementação" (item 17
   do plano de 28/09, que pode ficar pra depois). `validado`/`rejeitado` mantêm a trava.
3. **O comentário da revisão é um campo só (sobrescreve) ou um histórico (acumula)?** O model só tem
   `comentario`, texto único — a Fase 1 usa ele assim mesmo (sobrescreve a cada revisão). Se precisar
   de histórico completo (quem disse o quê, quando, toda vez que mudou), isso é a Fase 2 (trilha de
   auditoria, schema novo — ver abaixo).
4. **A revisão é por relatório individual, ou dá pra revisar vários de uma vez (seleção em lote)?**
   Proposta: Fase 1 só individual (mais simples, menor risco de erro em massa); lote fica pra
   avaliar depois que a Fase 1 estiver em uso real.

### Fase 1 — MVP, ZERO schema novo (só views/templates/urls, reaproveitando campos que já existem)

**1. Ligar o "Enviar"** (pré-requisito, ver achado acima):
- `portal/relatorio.py:relatorio_editar_view` — novo `acao == 'enviar'`: seta
  `registro.enviado_em = timezone.now()`, salva. Só aparece pra quem já preencheu o mínimo (reusar
  `_campos_faltando`, já existe em `relatorio.py`, pra bloquear envio incompleto).
- `relatorio_form.html` — botão "Enviar relatório" (distinto de "Salvar"), com confirmação (mesmo
  padrão JS de confirm() que já existe pra sair de "Concluída").
- `relatorio_lista_view`/`relatorio_lista.html` — mostrar visualmente o que já foi enviado
  (`enviado_em` preenchido) vs rascunho, no painorama que a ATI já vê.

**2. `portal/revisao.py` (novo módulo, mesmo padrão de `preenchimento.py`)**:
- `_exigir_staff(request)` — reaproveitar literalmente o helper de `preenchimento.py` (mover pra um
  lugar comum, tipo `portal/_acesso.py`, ou duplicar a função de 3 linhas — decisão de estilo, não
  trava nada).
- `revisao_lista_view` — lista todos os `registro_entrega` com `enviado_em` preenchido (os
  rascunhos ficam de fora), com filtros por: ATI/região, período avaliatório, `status` (revisado ×
  pendente), meta. Ordenar pelos mais recentes primeiro (`enviado_em desc`). Cartão/linha mostrando
  região, meta, ATI, data de envio, status atual.
- `revisao_detalhe_view` — reaproveita a MESMA montagem de dados de `relatorio_editar_view` (notas,
  `criterios_info`, `evidencias_produto_principal`, `evidencias_outras`, campos de texto da ATI) mas
  **sempre somente leitura** pros campos da ATI — a única parte editável da tela é o formulário de
  revisão (status + comentário). Sem reabrir pra edição os campos da ATI nessa tela.

**3. Visualização inline do arquivo** (item B do registro de 06/10, abaixo — a exigência "baixar não
é problema, só precisa dar pra visualizar pelo sistema" já estava decidida):
- Imagem: `<img src="{{ ev.arquivo.url }}">` — URL já passa por `servir_arquivo`, que já autentica.
- PDF: `<iframe src="{{ ev.arquivo.url }}">` — abre o visualizador nativo do navegador.
- Nenhum código novo de servidor pra isso — é só template, a URL já funciona.

**4. Formulário de revisão** (POST na própria `revisao_detalhe_view`):
- `status` (select, as 3 opções da decisão 1 da Fase 0) + `comentario` (textarea).
- Se `status == 'incompleto'`: zera `enviado_em` (decisão 2 da Fase 0) e manda mensagem avisando
  que a ATI volta a poder editar.
- `registro.save()` dentro de `transaction.atomic()`, mesmo padrão do resto do app.

**5. URLs** (`portal/urls.py`, mesmo bloco de `preenchimento/`):
```python
path('revisao/', revisao.revisao_lista_view, name='revisao'),
path('revisao/<int:pk>/', revisao.revisao_detalhe_view, name='revisao_detalhe'),
```

**6. Nav**: um `<a>` novo dentro do `{% if request.user.is_staff %}` de `_base_app.html`, ao lado de
"Preenchimento das ATIs".

**7. Testes** (`portal/tests/test_revisao.py`, novo arquivo, mesmo padrão de `test_relatorio.py`):
ATI não acessa (404), CAMF acessa e vê evidência de qualquer ATI, mudar status pra `incompleto`
reabre edição pra ATI (`enviado_em` volta a `None`), mudar pra `validado` mantém travado.

### Fase 2 — trilha de auditoria (schema novo — PRECISA do seu aval antes de migrar)

Item 18 do plano de 28/09 ("Revisão técnica + trilha de auditoria... histórico imutável") pedia
registro de TODA mudança de status/comentário, não só o último. Isso exige tabela nova:

```python
class registro_entrega_revisao(models.Model):
    registro_entrega = models.ForeignKey(registro_entrega, models.CASCADE)
    status_anterior = models.CharField(max_length=20, choices=STATUS_REGISTRO_ENTREGA_CHOICES)
    status_novo = models.CharField(max_length=20, choices=STATUS_REGISTRO_ENTREGA_CHOICES)
    comentario = models.TextField(blank=True, null=True)
    revisado_por = models.ForeignKey(User, models.PROTECT)
    dt_revisao = models.DateTimeField(auto_now_add=True)
```
Imutável por construção (sem `UPDATE`/`DELETE` na aplicação — só `INSERT`). `registro_entrega` NÃO
é uma das tabelas do contrato das 4 ATIs (`lancamento`/`timesheet`/`atividade`/`meta`/`orcamento_*`/
`fornecedor`/`funcionario`), então o risco de regerar pacote é zero — mas é tabela nova mesmo assim,
então **pergunta direta antes de migrar**: *"posso criar a tabela `registro_entrega_revisao`?"*.
Fica pra depois da Fase 1 estar rodando de verdade — não é bloqueio pra começar.

### Fase 3 — melhorias opcionais (avaliar depois de uso real)

- Revisão em lote (decisão 4 da Fase 0, se vier a fazer falta).
- Notificação pra ATI quando o status muda (hoje não há e-mail configurado — mesma pendência já
  registrada em "Esqueci minha senha" mais abaixo neste arquivo).
- Dashboard de pendências de revisão na tela inicial da CAMF.

**Status: plano fechado, nada codificado ainda.** Posso começar pela Fase 1 — ela não tem nenhuma
decisão de schema em aberto, só a Fase 0 (escolha de 3 valores de status, zerar `enviado_em` em
`incompleto`) que são confirmações rápidas, não propostas de tabela.

---

## 📎 08/10/2026 — Seleção múltipla de arquivo no anexo de evidência do relatório mensal — ✅ FEITO

**Pedido do Paulo**: no upload de evidência do relatório mensal, poder selecionar vários arquivos
de uma vez no mesmo diálogo do sistema operacional (como no exemplo que ele mandou, screenshot do
"Abrir arquivo" do Windows) e subir todos juntos, em vez de repetir o anexo um por um.

**O que mudou** (depois do merge da branch do João — ver seção seguinte — que redesenhou o upload
de evidência em 3 "slots": produto principal, critério de qualidade, outros documentos):
- `portal/templates/portal/relatorio_form.html` — os 3 campos `<input type="file" name="arquivo">`
  (produto principal, critério, outros documentos) ganharam o atributo `multiple`. O navegador
  já abre o diálogo em modo de seleção múltipla sozinho, sem JS novo.
- `portal/relatorio.py:_adicionar_evidencia` — trocou `request.FILES.get('arquivo')` (um arquivo)
  por `request.FILES.getlist('arquivo')` (vários). **Tudo ou nada**: valida TODOS os arquivos da
  seleção (extensão + tamanho, mesma `validar_arquivo_evidencia`) antes de gravar qualquer um; se
  um falhar, nenhum é anexado, e o erro nomeia qual arquivo problemático (mesmo padrão do upload
  em lote de espaço participativo). Gravação em `transaction.atomic()`. `tipo`/`criterio`/
  `descricao` do formulário se aplicam a todos os arquivos daquele envio (são do slot, não por
  arquivo — a ATI não escolhe tipo/critério diferente por arquivo numa mesma seleção).

**Verificado**: `manage.py test --settings=ati.settings_test` — 144/144. **Não testado num
navegador real** — não há ferramenta de screenshot neste ambiente; abrir `/portal/relatorio/` local
e tentar selecionar vários arquivos de fato antes do deploy (mesma régua do
`verificar-telas-antes-de-deploy`).

---

## 🗂️ 08/10/2026 — Conferência: "Novo Modelo Planilha Espaços Participativos" × sistema — 3 divergências + 1 gap de deduplicação

**Pergunta do Paulo**: a planilha nova que as ATIs vão preencher
(`documentos-equipe/Novo Modelo Planilha Espaços Participativos.xlsx`, aba "Atributos Mínimos", 20
colunas) está igual ao que o sistema espera hoje (`ati_acomp.espaco_participativo` + o importador em
`portal/espaco_servico.py`, usado tanto pelo upload da ATI quanto pelo comando
`importar_espaco_participativo` da CAMF)? **Investigação, nada corrigido ainda.**

A maior parte bate: categoria, modalidade, município, origem da demanda, comunidades
(`Nome: 12;Outra: 6`), número de participantes, pauta, equipe por função
(`Facilitador: 2;Relatoria: 1`), encaminhamento, demandas levantadas. "Plano de Trabalho", "Nome da
atividade" e "Região" são informativos/deriváveis pela atividade vinculada — não atrapalham se
vierem a mais na planilha (o importador ignora coluna que não reconhece pelo nome).

### 1 · "Número de profissionais da ATI" sumiu da planilha — campo NOT NULL ficaria zerado

O model exige `num_profissionais_ati` (`ati_acomp/models.py:335`, sem `blank`/`null`) e o importador
hoje lê de uma coluna própria, `total_profissionais` (`COLUNAS` em `espaco_servico.py:73-76`). A
planilha nova só tem "Equipe (por função)" — o detalhe por cargo — sem o total agregado. **Se a
planilha nova for adotada sem eu mexer no código, toda linha importada grava 0 nesse campo**
(`_inteiro()` em `preparar()` usa o padrão 0 quando a chave não existe no dict da linha — não há
soma automática do detalhe hoje).

**Decisão pendente**: a planilha volta a ter a coluna do total, ou o importador passa a somar
`Equipe (por função)` sozinho (mudança em `preparar()`, `espaco_servico.py`)?

### 2 · "ID Participantes" — separador diferente do que o código lê

A planilha nova diz explicitamente "separados por vírgula (`,`)". A função `_ids()`
(`espaco_servico.py:125-126`) separa por **ponto e vírgula** (`;`) — mesmo padrão de Comunidades e
Equipe, que na planilha nova continuam usando `;` mesmo. Se a ATI mandar `15378,15359,14184` como a
planilha pede, hoje o sistema entende como **um ID só**: a string inteira vira um
`participante.id_externo` (até 50 caracteres) — não há validação de formato nesse campo, então não
dá erro, só grava errado, silenciosamente.

### 3 · Datas "formato timezone" — parser atual não reconhece fuso

A planilha nova pede data/hora "formato timezone" para início/fim do espaço. `parse_dt()` e
`_FORMATOS_DT` (`espaco_servico.py:129-150`) só reconhecem formatos **sem fuso**
(`2026-05-04 09:00`, `04/05/2026 09:00` etc.). Um valor com offset
(`2026-05-04T09:00:00-03:00`) não bate em nenhum formato da lista — a linha seria rejeitada como
"data em formato não reconhecido", não silenciosamente errada (esse aqui pelo menos dá erro visível).

### 4 · Achado à parte: não há deduplicação de `espaco_participativo` — a 1ª coluna da planilha nova parece resolver isso, mas não está ligada a nada

A primeira coluna da planilha, "ID_ATI_Local" / "ID único do espaço participativo", não corresponde
a nenhum campo do model — `espaco_participativo` não tem `id_externo` nem `unique_together`
nenhum na tabela-pai (diferente de `participante` e de todas as tabelas-filhas, que têm chave de
deduplicação). **Hoje, subir a mesma planilha duas vezes cria espaços duplicados, sem aviso.**
A coluna parece existir exatamente para resolver isso (mesmo padrão de `registro_entrega.id_externo`
+ `origem`), mas o importador não lê nem grava ela em lugar nenhum.

**Status: os 4 pontos são investigação, nada implementado.** Antes de mexer no importador ou no
model, fechar com quem desenhou a planilha nova (provavelmente o João/Bárbara, mesmo fio da
Frente A de 30/09) se a intenção real é: manter o total de profissionais como coluna separada ou
derivar por soma; vírgula ou ponto-e-vírgula nos IDs de participante (padronizar os DOIS lados, não
só o código); formato de data com fuso (e qual fuso — `America/Sao_Paulo` fixo, ou vem na própria
string?); e se `ID_ATI_Local` deve virar `id_externo` + `unique_together` de verdade (muda schema —
precisa aval explícito, é tabela que está no dump de produção).

---

## 📎 08/10/2026 — Evidência do relatório mensal: limite subiu para 40 MB, upload de .zip proposto, edição concorrente levantada

### A · Limite de tamanho da evidência: 25 MB → 40 MB — ✅ FEITO

Pedido direto do Paulo. Mudou `TAMANHO_MAX_EVIDENCIA` em
[`camf/models.py:543`](camf/models.py#L543) (e a mensagem de erro logo abaixo) e a dica de campo em
`portal/templates/portal/relatorio_form.html`. Nenhum teste prendia o valor antigo —
`manage.py test --settings=ati.settings_test` segue 126/126.

⚠️ **Não verificado**: se o Nginx/gunicorn da VM de produção tem `client_max_body_size` (ou
equivalente) configurado abaixo de 40 MB. Isso é configuração de servidor, não está neste repo —
não dá para confirmar sem acessar a VM, e a regra de ouro nº 1 trava isso sem confirmação explícita
do Paulo na conversa. **Conferir antes de contar que 40 MB realmente passa em produção.**

### B · Upload de .zip na evidência (abre e separa os arquivos) — PROPOSTO, NÃO IMPLEMENTADO

**Pergunta do Paulo (08/10)**: dá para a ATI subir um `.zip` com várias evidências e o sistema abrir
sozinho, separando em arquivos individuais? **Hoje não há nada disso** — `validar_arquivo_evidencia`
(`camf/models.py:547-553`) só aceita as extensões de `EXTENSOES_EVIDENCIA` (um arquivo por vez,
`.zip` é recusado) e `_adicionar_evidencia` (`portal/relatorio.py:314-333`) cria uma única
`registro_entrega_evidencia` por submissão.

**Por que a demanda existe**: a reunião de 06/10 já tinha citado lotes `.zip` de 33-42 MB que as ATIs
mandam hoje por fora do sistema (ver item "2 · Tamanho medido" desta seção, 07/10). Aceitar `.zip`
no portal evitaria anexar evidência uma a uma quando a ATI já tem tudo compactado.

**Esboço de implementação, para quando for aprovado:**
1. `EXTENSOES_EVIDENCIA` ganha `'zip'` (ou um conjunto separado só para o campo de lote, para não
   confundir com o upload avulso de uma evidência).
2. Em `_adicionar_evidencia`, se a extensão for `.zip`: abrir com `zipfile.ZipFile` **sem extrair em
   disco antes de validar** — iterar `zf.infolist()`, para cada entrada:
   - rejeitar caminho com `../` ou entrada apontando fora do próprio zip (zip slip) — nunca confiar
     no nome interno do arquivo;
   - validar a extensão de cada entrada individual contra `EXTENSOES_EVIDENCIA` (a mesma lista de
     hoje, sem incluir `.zip` aqui dentro, para não aceitar zip dentro de zip);
   - respeitar `TAMANHO_MAX_EVIDENCIA` por arquivo interno (não só no `.zip` como um todo) e um teto
     razoável de quantidade de arquivos por zip, para não abrir uma zip bomb;
   - criar uma `registro_entrega_evidencia` por arquivo válido dentro do zip, tudo dentro da mesma
     `transaction.atomic()` que já existe — se um arquivo interno falhar a validação, nenhum entra
     (tudo ou nada, mesmo padrão do resto do portal).
3. Mensagem de erro clara dizendo QUAL arquivo dentro do zip falhou e por quê (não só "zip
   rejeitado").
4. Testar com zip vazio, zip com um arquivo não permitido no meio, zip com entrada `../../etc`, zip
   muito grande — mesmo espírito de `portal/tests/test_relatorio.py`.

**Pendência de decisão antes de codificar** (não travei nada, só listei):
- `.zip` dentro de `EXTENSOES_EVIDENCIA` normal, ou um campo de upload **separado** ("lote") ao lado
  do upload avulso de uma evidência? Separado é mais simples de explicar na tela e evita confundir
  zip-de-evidências com evidência-que-por-acaso-é-zip.
- Cada arquivo do zip precisa de `tipo`/`criterio_qualidade_meta` individual (como hoje, um por um),
  ou todos entram como `produto_principal` e a ATI reclassifica depois? Hoje `_adicionar_evidencia`
  pede isso por envio — um zip com 10 arquivos não tem como pedir 10 critérios de uma vez sem UI nova.

**Status: DECIDIDO (o Paulo quer o recurso), esboço técnico acima, NÃO IMPLEMENTADO** — falta
fechar as duas pendências de decisão antes de codificar (regra: documentar e confirmar antes de
implementar schema/funcionalidade nova).

### C · Edição concorrente do relatório mensal (duas pessoas ao mesmo tempo) — INVESTIGADO, PROPOSTA ABERTA

**Pergunta do Paulo (08/10)**: se duas pessoas da mesma ATI abrirem o mesmo relatório mensal
(`registro_entrega`) ao mesmo tempo, tem como tratar? **Hoje não há nenhum tratamento** —
confirmado lendo `portal/relatorio.py`:
- `relatorio_editar_view` busca o registro no banco a cada requisição (`get_object_or_404`), aplica
  os campos do POST (`_aplicar_campos`) e salva (`registro.save()`). Não há `select_for_update`,
  nem campo de versão, nem comparação de "o que eu vi" contra "o que está no banco agora".
- Resultado: se A e B abrem o mesmo relatório, A salva primeiro, B salva depois — **B sobrescreve A
  silenciosamente**, inclusive campos que A tinha preenchido e B nem viu na tela (porque o form de B
  foi montado com o estado de ANTES do save de A). Nenhuma mensagem avisa ninguém disso.
- Mesmo risco existe em qualquer outra tela de edição do portal que segue o mesmo padrão (não é
  específico do relatório mensal) — mas é aqui que o Paulo perguntou, então o escopo inicial é só
  `registro_entrega`.

**Duas formas de resolver — trade-off, não há "a certa":**

| Abordagem | Como funciona | Prós | Contras |
|---|---|---|---|
| **Otimista** (recomendada) | Guarda `dt_atualizacao` (já existe no model) num campo oculto do form ao abrir a tela. Ao salvar, compara com o `dt_atualizacao` atual do banco — se mudou, **recusa o save** e avisa "este relatório foi alterado por outra pessoa desde que você abriu — recarregue e confira antes de salvar de novo". Não trava nada enquanto a pessoa só está digitando. | Simples, não precisa de schema novo (o campo já existe), não deixa ninguém "travado para sempre" se esquecer aba aberta | Quem perde a corrida precisa reabrir e refazer o que tinha digitado (mitigável mostrando os dois lados, mas isso é mais trabalho) |
| **Pessimista** (lock) | Ao abrir a tela de edição, marca o registro como "em edição por fulano, às X" (campo novo tipo `editando_por`/`editando_desde`); outra pessoa que abrir vê aviso e só consegue editar depois do lock expirar ou a pessoa sair | Impede a sobrescrita por completo | Schema novo, precisa de expiração (o quê acontece se a pessoa fechar a aba sem salvar?), mais complexo de acertar sem travar o sistema para todo mundo se o lock "vazar" |

**Minha recomendação**: começar pela otimista — reusa o campo que já existe
(`dt_atualizacao`, `auto_now=True`), é a mesma técnica que o Django já usa internamente em outros
contextos, e o pior caso (perder o que digitou) é raro numa ATI pequena editando relatório mensal,
não um sistema de alta concorrência.

**Esboço de implementação (otimista), para quando for aprovado:**
1. `relatorio_form.html`: campo oculto `dt_atualizacao_vista` = `registro.dt_atualizacao.isoformat()`
   quando `editando=True` (não existe ainda quando é registro novo — não se aplica lá).
2. `relatorio_editar_view`, no POST que não é `evidencia`/`remover_evidencia`: antes de aplicar os
   campos, comparar `request.POST.get('dt_atualizacao_vista')` com `registro.dt_atualizacao` atual
   (buscado de novo, ou dentro da mesma `transaction.atomic()` com `select_for_update()` para
   fechar a janela entre o check e o save). Se diferente: não salva, mostra mensagem de conflito e
   re-renderiza o form com o dado mais recente do banco (não o que a pessoa tinha digitado, para não
   mascarar o que mudou) — ou, melhor, com os dois lados lado a lado, se quiser ir além do mínimo.
3. Testar: duas edições sequenciais simuladas no teste (salvar, pegar `dt_atualizacao`, salvar nos
   dois com o mesmo valor "visto", conferir que o segundo é recusado) — mesmo padrão dos testes já
   existentes em `portal/tests/test_relatorio.py`.

**Status: NÃO IMPLEMENTADO** — é funcionalidade nova (ainda que pequena), documentando aqui antes de
codificar. Falta o Paulo confirmar: (a) otimista está certo, ou quer a pessimista; (b) o aviso de
conflito re-renderiza só com o dado do banco, ou quer tela de "os dois lados"; (c) o escopo fica só
em `registro_entrega` por ora, ou vale estender a outras telas de edição do portal que têm o mesmo
risco.

---

## 🎨 06/10/2026 — Rebrand: verde-petróleo → laranja/branco com a logo real da CAMF — ✅ FEITO

**Decisão do Paulo**: sair do verde-petróleo (acento de 10/09–15/09) para o laranja e o branco,
usando a logo real da CAMF (`identidade_visual/logo_camf.png`, que já existia no repo e nunca
tinha sido usada em tela — até aqui a marca era só o texto "CAMF" em tipo de display, ver nota de
15/09 no `demandas.md` antigo). Em seguida confirmou que **o padrão volta a ser o tema CLARO**
(branco), não só o acento — reverte a decisão de 15/09 de ter o escuro como padrão; o escuro
continua existindo como alternativa (`data-theme="dark"`).

**Cor medida, não "parece laranja"**: amostrada por pixel do PNG da logo —
preenchimento `#E97132`, contorno `#042433` (azul-marinho quase preto), texto branco.
`--accent-strong` (o que carrega texto branco em cima, botão primário) **não é o laranja puro**:
branco sobre `#E97132` dá só 3.06:1 (abaixo do mínimo de 4.5:1 que `test_visual.py` cobra); usei
`#A8470F`, mesma família mais escura, 5.88:1. A SIDEBAR usa o **azul-marinho** do contorno da logo,
não o laranja — laranja de fundo inteiro da navegação cansava visualmente, e marinho+laranja é o
par que a própria logo já usa.

**O que mudou**:
- `portal/static/portal/style.css` — os dois blocos de tokens trocaram de papel: `:root` (sem
  qualificador) agora é o CLARO/laranja e é o que o navegador aplica por padrão;
  `:root[data-theme="dark"]` é a alternativa, com laranja mais claro/vibrante (`#FF8A4C`/`#FFB27A`)
  porque no escuro é o token QUE CARREGA TEXTO ESCURO em cima, o oposto do claro — já tinha essa
  assimetria antes com o verde, só recolorido.
- `identidade_visual/logo_camf.png` (1280×720, muita margem branca) recortado para
  `portal/static/portal/camf-logo.png` (668×620, fundo transparente) — é esse arquivo que as telas
  usam.
- `login.html` (`.login-mark`) e `_base_app.html` (`.brand`, novo `.brand-mark`) passaram a
  renderizar a logo de verdade em vez do texto "CAMF" sozinho.
- `portal/tests/test_visual.py` — os dois testes de contraste (`ContrasteWcag`) trocaram de nome e
  de seletor para refletir a inversão: o que testava `:root {}` como "ESCURO (padrão)" passou a
  testar como "CLARO (padrão)", e vice-versa para `data-theme="dark"`.

**Verificado**: `manage.py test --settings=ati.settings_test` — 126/126 (os 11 de `test_visual.py`
cobertos, incluindo os dois pares de contraste recalculados). `manage.py verificar_telas` — 147
telas renderizadas, nenhuma sintaxe vazando. Os dois arquivos estáticos (`camf-logo.png`,
`style.css`) servem 200 pelo `runserver` local. **Não vi a renderização num navegador real** — não
há ferramenta de screenshot neste ambiente; o Paulo deve abrir `/portal/` localmente antes do
deploy para conferir visualmente (mesma régua do `verificar-telas-antes-de-deploy`).

**Não mudou**: `--good`/`--warn`/`--bad` (pílulas de status) e os neutros do tema escuro (`--paper`,
`--surface` etc.) continuam os mesmos — só o acento, a sidebar e a logo são do rebrand.

---

## ▶️ RETOMAR AQUI — 06/10/2026 — Reunião Poeri/Carlos/Bárbara/Josimara + decisões do Paulo (07/10)

> Origem: reunião de 06/10 (transcrição em [`reuniões/06-10/transcricao.md`](reuniões/06-10/transcricao.md))
> + decisões do Paulo em 07/10, dadas em cima do feedback que eu tirei da reunião. **Nada abaixo foi
> implementado ainda** — é registro de decisão, não código. A seção "28/09" abaixo continua valendo
> e **é alterada por dois itens daqui** (1 e 6) — ver as notas de cada um.

### 1 · Evidência do relatório mensal: Drive link, não upload no banco — REVERTE PARTE DO B6

**Decisão do Paulo (07/10)**: a evidência do relatório mensal (a que a Frente B6 do plano de 30/09
construiu como `FileField` em `registro_entrega_evidencia`, guardada no disco da VM) passa a ser um
**link do Drive**, validado contra uma lista de domínios/padrões permitidos. Exemplo de link válido
que ele deu:
```
https://docs.google.com/spreadsheets/d/11vXSDGhX7Ic0P_PserqbAavZzOMwgsaY/edit?usp=drive_link&ouid=...&rtpof=true&sd=true
```

**Por quê:** ver o item 2 abaixo — o tamanho real dos documentos que as ATIs mandam torna caro
guardar tudo no disco da VM, e o Poeri já tinha levantado isso na reunião (o banco/disco fica mais
caro conforme cresce; o Drive é de graça).

**O que isso desfaz:** a Frente B6 (`demandas.md`, marcada "✅ FEITA em 30/09/2026") deixa de ser a
forma definitiva — o `FileField` + `validar_arquivo_evidencia` (`camf/models.py:543-553`) precisa
ser substituído (ou complementado) por um campo de URL com validação de domínio, no mesmo espírito
da validação que o João já tinha feito no formulário antigo (link tinha que terminar em CAMF/Drive
CAMF).

**Pendência de design que a mudança abre** (ainda sem resposta — não travei nada):
- A lista de domínios/padrões permitidos precisa ser definida (pelo menos `docs.google.com` e
  `drive.google.com`, a julgar pelo exemplo). Ela substitui a antiga regra "link tem que terminar
  em CAMF" — ou convive com ela?
- Com link em vez de upload, **não dá para validar a extensão do arquivo do nosso lado** (o link não
  garante que é PDF/imagem e não Word) — a proibição de Word discutida na reunião de 06/10 vira
  **orientação à ATI**, não trava de sistema, a não ser que o link seja de um Google Doc/Sheets
  nativo (aí não tem "extensão" de qualquer forma).
- Continua valendo ter alguma extração/preview, ou o revisor só vai poder abrir o link?

**Status: DECIDIDO, NÃO IMPLEMENTADO.**

### 1b · 06/10 — Estimativa de custo pedida pelo Poeri — ~US$0/mês neste ciclo, mas é custo adiado

**Pergunta do Poeri**: quanto o upload de arquivo no relatório mensal aumenta de custo. Não há
dado real para medir ainda — `registro_entrega_evidencia` está com **0 linhas** no banco local, o
recurso (B6) só existe desde 30/09 e o primeiro relatório real (setembro) é esperado 21/10.

**Estimativa, com preço real do GCP (`us-east1`, pesquisado em 06/10)**: disco `pd-balanced`
US$0,10/GB/mês, snapshot diário US$0,05/GB/mês só sobre o delta. O disco de 20 GB já tem ~5,5 GB
fixos (SO+swap+venv+banco, medido em `deploy-vm-nova.md`) e só redimensiona ao passar de 70%
(14 GB) — sobram ~8,5 GB de folga. Os 2-4 GB de evidência estimados para o ciclo (linha abaixo)
cabem nessa folga: **custo extra hoje é ~zero**.

**O ponto que importa**: disco do GCP **nunca encolhe** e redimensiona em **saltos do disco
inteiro**, não proporcional ao uso. Ao estourar os 14 GB (evidência + o que já existe de foto de
evento + crescimento normal), o próximo salto é para 40 GB = **+US$2,00/mês (~US$24/ano) para
sempre**, mesmo que só faltasse 1 GB. É exatamente o "sobe de preço em saltos" que o Poeri já
tinha citado de memória — agora com número atrás. Comparado a isso, o link do Drive (decisão 1)
custa **US$0** no GCP, porque usa a cota do Workspace que a CAMF já paga à parte.

**Não verificado**: quanto de `arquivos/` já está ocupado em produção de verdade (fotos de evento
já são reais desde o go-live) — precisa de `df -h`/`du -sh` na VM para o número exato; não
consultei produção sem confirmação explícita do Paulo na conversa (regra de ouro nº 1).

⚠️ **Risco de prazo**: a decisão 1 segue "decidida, não implementada". Se não sair até 21/10, o
primeiro relatório real (setembro) cai no `FileField` antigo — baixo custo agora, mas é o caminho
que a própria decisão de 07/10 descartou.

### 1c · 06/10 (tarde) — REVERTE A DECISÃO 1: fica no disco. Dois itens novos: só foto/PDF, e módulo de revisão sem download

**Decisão do Paulo, depois de ver a estimativa de custo em 1b**: "está tudo certo, não vamos mudar
como funciona" — a evidência **continua no `FileField` em disco** (a forma que o B6 já construiu
em 30/09). **A decisão 1 (link do Drive) fica cancelada.** Não apago o registro dela acima — fica
como histórico de um caminho considerado e descartado, com o raciocínio que levou lá.

**Dois itens novos — ✅ DECISÃO FECHADA em 06/10 (tarde), NÃO IMPLEMENTADOS ainda:**

**A · Restringir o upload a foto + PDF, tirar formato editável — lista final.**
`EXTENSOES_EVIDENCIA` (`camf/models.py:543-544`) hoje aceita `pdf, jpg, jpeg, png, doc, docx, xls,
xlsx, csv, odt, ods, txt`. **Decisão do Paulo (06/10): fica em `jpg, jpeg, png, webp, gif, pdf`.**
Tira os 7 formatos editáveis/planilha (`doc, docx, xls, xlsx, csv, odt, ods, txt`) e **não entra
HEIC/HEIF** (formato nativo do iPhone) — eu tinha levantado como pendência porque HEIC não abre
inline em Chrome/Edge no Windows, só no Safari; ficou de fora por decisão explícita, não esquecido.
Se uma ATI mandar foto de iPhone sem converter, o upload é recusado e a tela precisa dizer
claramente "exporte como JPEG" (iPhone faz isso nativamente ao compartilhar/enviar por e-mail) —
nenhuma conversão automática no servidor por ora.

Por que cada formato da lista, pra não ficar "porque sim":
| extensão | por quê |
|---|---|
| `jpg`/`jpeg` | o padrão universal de foto — toda câmera, todo celular Android, iPhone quando exporta |
| `png` | print de tela, foto com transparência/texto sobreposto — comum em captura de WhatsApp/documento |
| `webp` | formato que Android e navegadores modernos geram por padrão às vezes; recusar causaria erro confuso pra quem nem escolheu o formato |
| `gif` | baixo risco incluir (é imagem, abre igual às outras); mantido mais por completude que por necessidade real |
| `pdf` | comprovante/relatório escaneado ou exportado — o outro tipo de evidência, além de foto |

**B · Módulo de revisão (CAMF) — visualizar a foto/PDF dentro do sistema. Baixar NÃO é problema.**
**Confirmado pelo Paulo (06/10): podem baixar o PDF sem problema — a exigência é só que consigam
visualizar pelo sistema.** Isso fecha a ressalva que eu tinha levantado (não dava pra impedir
download de verdade) — deixa de ser uma limitação a aceitar e vira não-requisito. Simplifica a
implementação: não precisa se preocupar em esconder link, suprimir toolbar do visualizador de PDF
nem nada equivalente — só **exibir** inline é suficiente, baixar por cima é aceitável.

Hoje não existe nenhuma tela de revisão — `portal/relatorio.py` só tem a tela de preenchimento da
ATI (`relatorio_lista_view`/`relatorio_novo_view`/`relatorio_editar_view`), ninguém do lado da CAMF
abre as evidências ainda. Precisa de uma tela nova, só pro grupo CAMF (mesmo padrão de
`is_staff`/grupo que o resto do portal usa), que liste as evidências de um registro e exiba cada
uma inline:
- **Imagem**: `<img src="...">` aponta pra URL autenticada de `portal/arquivos.py` — exibe
  diretamente, nenhum código novo de servidor.
- **PDF**: `<iframe>`/`<embed>` com a mesma URL abre o visualizador nativo do navegador dentro da
  página. `servir_arquivo` **já não força `Content-Disposition: attachment` hoje** — não precisa
  mudar nada lá, só construir a tela que usa a URL em vez de expor um link cru de "baixar".

**Escopo técnico, pra quando for implementar** (registrado aqui, não feito): view nova (provável
`portal/revisao.py`, no padrão dos outros módulos do app), rota só acessível a `is_staff`/grupo
CAMF, template com lista de `registro_entrega_evidencia` + painel/modal de visualização por
`<img>`/`<iframe>`, sem link de download na tela.

### 2 · Tamanho medido dos documentos reais — dá o número por trás da decisão 1

Medido em `documentos-equipe/` (os documentos reais que já recebemos das ATIs — planos de trabalho,
ofícios, uma planilha de espaço participativo):

| | |
|---|---|
| Tamanho total da pasta | **181 MB**, 137 arquivos |
| Arquivos > 1 MB | 27 arquivos, somando **145,6 MB** |
| Maior PDF individual (fora os `.zip` de lote) | **7,08 MB** (`3.2_REVISÃO_2026_Plano de Trabalho_Anexo 1.1_R5 (2).pdf`) |
| Média dos PDFs de plano de trabalho | **3,2 MB** (18 arquivos) |
| Maiores arquivos (lotes `.zip`, mencionados na reunião) | **41,8 MB** e **33,4 MB** |
| Planilha de espaço participativo de exemplo (`Cópia de EP_CAMF-202605 - Consolidado.xlsx`) | **1,9 MB** |
| Banco local hoje (`monitoramento_ati_2025_2027`, 90 tabelas, sem evidência nenhuma ainda) | **9,1 MB** |

**Leitura**: um ciclo de relatório mensal com ~20 metas por ATI, evidência média de 2-3 MB por meta,
12 meses, 4 ATIs, fica da ordem de **2-3 GB só de evidência "normal"** (fora os lotes de certificado,
que já ficaram resolvidos por fora do sistema, via Drive + observação, decisão da reunião de 06/10).
Isso é pequeno para o Drive (de graça) e caro de sustentar crescendo no disco da VM, que é pago por
tier e, segundo o Poeri, sobe de preço em saltos. **Esse número é o que sustenta a decisão 1.**

### 3 · Fornecedor — dois campos novos (nome + código internacional)

**Decisão do Paulo (07/10)**: ao contrário do que eu tinha sugerido (reusar o `cnpj` existente, que
já aceita alfanumérico e é opcional), a decisão foi **criar dois campos novos** em
`ati_acomp.fornecedor`: nome da empresa internacional e código internacional dela (o "Código Fiscal"/
"ND" que o Poeri mencionou — substitui o CNPJ para quem não tem CNPJ brasileiro, ex.: comprar da
Microsoft via invoice).

⚠️ **`fornecedor` é uma das tabelas do contrato por script com as 4 ATIs** (regra de ouro do CLAUDE.md
da raiz — junto com `atividade`, `meta`, `orcamento_*`, `funcionario`, `timesheet`). Toda coluna nova
nela significa: regerar os 4 pacotes (`planilhas_exemplos/`, `exemplo_orc.sql` quando aplicável,
DOCX/PDF) e avisar as 4 ATIs, principalmente o Rodrigo (NACAB), que foi quem pediu.

**Status: DECIDIDO, NÃO IMPLEMENTADO.**

### 4 · Limite de vagas por equipe — não é item de sistema, resolvido

A pergunta do Poeri sobre "código de vaga" era só para confirmar que bate com o plano de trabalho —
**não é pedido de validação automática no sistema**. O Carlos confere isso manualmente quando o dump
completo (com o dado real do NACAB já carregado) chegar para ele. **Removido da lista de pendências.**

### 5 · Identidade visual do portal — quem decide é o Poeri, o João implementa

Registrando por escrito o que foi dito na reunião: a diretriz visual é **fundo branco, laranja só
como destaque** (botões, item selecionado, ícones), **nunca "negativo"/tela escura** — motivo dado:
evitar problema na hora de imprimir relatório e manter a identidade simples que a CAMF já usa (preto
e branco + laranja de destaque, do jeito que já é todo o material institucional). Logo da CAMF existe
em PNG/JPEG, mas não há mais nenhum outro material de identidade visual formal.

⚠️ A seção de 10/09 deste mesmo arquivo registra que "o portal tem **tema escuro** e a barra lateral
recolhe" como já entregue — contradiz a diretriz acima.

### ✅ RESOLVIDO em 07/10/2026 pelo Paulo

**"A opção correta é laranja e branco, sem verde-petróleo."** Não é mais pendência de confirmação
com o João — é mudança que ele já deve aplicar. Referência oficial: **<https://camf.org.br/>**,
apontada pelo próprio Paulo como a página institucional que deve servir de base para a escolha das
cores. Detalhe técnico completo (paleta encontrada no CSS do site, pontos de partida de hex,
pendência de conferir o tom exato) está em [`system_design.md`](system_design.md), seção
"RESOLVIDO (07/10/2026)".

**Status: decisão fechada — laranja+branco substitui verde-petróleo e tema escuro em todo o
sistema. Implementação é do João.**

### 6 · Script de "realizado" (acompanhamento) — resolvido, sem lacuna

Esclarecimento do Paulo: quando ele disse ao Poeri "já tem" sobre o script do realizado, a referência
era o caminho pelo **portal** — a ATI entra no sistema e usa a planilha de exemplo em Excel (as que
foram geradas nesta sessão, em `dumps/{ADAI,Guaicuy,IBGP,NACAB}/planilhas_exemplos/Acompanhamento/`)
ou o upload/CRUD direto na tela. **Não é necessário** criar um `exemplo_acomp_modelo.sql` equivalente
ao `exemplo_orc_modelo.sql` — o caminho SQL avulso era só uma hipótese minha, descartada. Removido da
lista de pendências.

---

## ▶️ RETOMAR AQUI — 28/09/2026 — Demanda do finalístico (relatório mensal + espaço participativo)

> Origem: reunião de 28/09 com **João** (finalístico) e **Bárbara** (relacionamento CAMF↔ATIs).
> Transcrição em [`reuniões/28-09/finalistico.md`](reuniões/28-09/finalistico.md). É o começo de
> trazer o lado **finalístico** (a Fase 4 — hoje no Apps Script do João) para dentro do portal
> Django. Hoje o portal só tem o financeiro. O item da IBGP (25/09, logo abaixo) **continua
> aberto** — esta seção não o substitui.

### Prazos combinados
- **29/09 (terça)** e **quarta**: validar/remontar as telas com João e Bárbara.
- **até sexta**: telas montadas, rodando com dado real, testadas.
- **05/10**: pronto para a Bárbara **apresentar às ATIs** nas reuniões de status — **06/10
  (DAI/IBGP)** e **08/10 (Guaicuy/NACAB)**.
- **21/10**: próxima entrega de relatório mensal das ATIs (o de setembro) — a Bárbara quer que já
  venha **pelo banco**.

### Estado (28/09)
- ✅ **Protótipos** de relatório mensal e espaço participativo — feitos como Artifacts para validar
  amanhã (links abaixo). **São maquetes de validação, não implementação no Django ainda** (decisão
  do Paulo, 28/09). A implementação só vem depois da revisão desta seção.
- Base dos protótipos: design system do portal + a **regra da Irla** (`reflexões.csv`, matriz
  status × prazo de quais campos abrem) + as colunas discutidas na reunião.
- Arquivos-fonte do finalístico em [`documentos-equipe/relatorio_mensal/`](documentos-equipe/relatorio_mensal/):
  `integração avaliação ATIs.xlsx - reflexões.csv` (regra de campos por status), `Dicionário Metas
  R1 e R2 ...xlsx`, `Monitoramento Metas Termo Aditivo - ATIs.xlsx`, `Cópia de EP_CAMF-202605 -
  Consolidado.xlsx` (exemplo de espaço participativo).

> **Protótipos (Artifacts, publicados 28/09):**
> - Relatório mensal: <https://claude.ai/artifact/JHE8BRzDNSx5Y3toRpgEr9>
> - Espaço participativo: <https://claude.ai/artifact/7tz2vykPYtsqdGPARqGgR1>

**Feedback do Paulo (28/09) — a aplicar nos protótipos:**
- **Espaço participativo**: a tela precisa oferecer um **modelo de exemplo em XLSX e em CSV** para a
  ATI baixar antes de subir (mostrar o formato certo das colunas). No protótipo, o botão vem com
  prévia inline das colunas de exemplo — no artifact o download não funciona (a sandbox bloqueia),
  mas no portal Django real vira download de arquivo.

### As duas telas — mudanças a aplicar

**Espaço participativo (cadastro)**
1. Entrada principal vira **upload de CSV**; manual só como reserva.
2. **Função da equipe/profissional**: dropdown de valores pré-carregados (não texto livre) — fonte:
   "Adicionário".
3. **Origem da demanda → obrigatório** (era opcional).
4. **Encaminhamento → obrigatório** (era opcional); **demandas levantadas → opcional**; os dois são
   colunas separadas (conceitos diferentes: encaminhamento é da reunião; demanda é da pessoa
   atingida).
5. **Pauta** segue obrigatório.
6. **Participante por ID único, não por nome.** A identificação nominal vem de uma **planilha de
   IDs únicos separada** (ID + nome + comunidade), sem dado sensível (nada de raça/gênero/telefone/
   CPF).
7. Comunidade: aceitar várias (as ATIs mandam tudo numa coluna; o cruzamento vem da planilha de IDs
   únicos).

**Relatório mensal (formulário por meta/mês)**
8. **Campos abrem/fecham conforme status × prazo** (regra da Irla — ver `reflexões.csv`):
   - *Não iniciada + Dentro do prazo*: nada abre.
   - *Não iniciada + Atenção*: só **justificativa** (+ necessidade de acompanhamento CAMF).
   - *Em andamento* (qualquer prazo): espaço participativo (sim→IDs de agenda), metodologia,
     desafios, estratégias, próximos passos (+ acompanhamento CAMF).
   - *Concluída*: tudo acima **+ data de entrega (primeiro campo)** + critérios de qualidade
     atendidos + quantidade de metas aplicadas (se quantitativa) + documentação. *Dentro do prazo*
     fecha "próximos passos" e "acompanhamento".
9. **Data de entrega é o primeiro campo quando concluída** (data real, não a de hoje); calcula a
   nota de prazo contra a data prevista. Evidências têm que corroborar essa data.
10. Na meta: **selecionar atividades do plano de trabalho** vinculadas **+ selecionar espaços
    participativos** já cadastrados vinculados à atividade (cruzamento pelos IDs de agenda).
11. **Evidências vão para o banco (não Drive), segmentadas por critério de qualidade**: produto
    principal + cada critério em campo/aba de upload separado. Cada meta só mostra os critérios que
    se aplicam a ela.
12. **Trocar o campo "link" (Drive) por upload de arquivo no banco.**
13. **Diferenciar o tipo de documento** no upload (produto × relatório × critério).
14. (A avaliar, sugestão do João) **Dropdown no topo para escolher a meta** em vez de listar todas
    do anexo; e não mostrar metas sem prazo naquele trimestre.
15. **Botão de gerar DOCX/PDF** (modelo da Ayla) — mensal e o trimestral (= consolidação dos
    mensais).

### Regras de negócio novas (transversais — schema/funcionalidade, NÃO implementar antes de revisão)
16. **Bloqueio por período**: preenchimento abre e **fecha em datas**; passou, trava.
17. **Complementação** só dentro do período avaliatório, **até a data limite de entrega da ATI**
    (15 dias úteis após fechar o trimestre) — vem da **coluna E da planilha da Cássia** (⚠️ datas em
    formato americano). Depois disso, fechado → ATI solicita reabertura.
18. **Revisão técnica + trilha de auditoria** (portar do sistema do João): o técnico da CAMF revisa
    o envio, ajusta nota, muda status (validado→incompleto), gravando tudo num histórico imutável
    (o `HISTORICO_REVISOES`). Meta em "incompleto" volta visível para a ATI complementar.
19. **Pré-preenchimento pela CAMF**: subir metas e atividades do plano de trabalho (o de-para
    meta↔atividade); a ATI só seleciona/detalha. Vale para finalístico **e** financeiro. É o mesmo
    modelo do item 3b (a CAMF monta, a ATI confere e envia pelo portal).

> ⚠️ Os itens **11, 16, 17, 18** são schema/funcionalidade nova de verdade. O **espaço participativo
> já tem tabelas** no `ati_acomp` (reestruturado em 13/08: `espaco_participativo` + `participante` +
> detalhes) — a tela de cadastro provavelmente senta nelas; conferir antes de propor tabela nova.
> A Fase 4 (`registro_entrega`, `meta_padrao_monitoramento`) também já tem schema — o relatório
> mensal deve reaproveitá-lo.

### Dependências (travam a implementação real — Paulo depende de receber)
- **Planilhas finais aprovadas** de cada ATI: metas, atividades, orçamento (as ORC). João + Bárbara
  + Cássia vão caçar as versões finais. João sugeriu **meta+atividade numa planilha única**.
- **Planilha da Cássia** (datas do período avaliatório — coluna E = data limite de entrega).
- **Dicionário de metas** (produto principal + critérios por meta) — versões R1R2 e R3/R4/R5.
- **Adicionário** (lista de funções/cargos para o dropdown de profissional).

### Decisões pendentes (institucionais, não código)
- **Drive × banco**: Poeri quer tudo no Drive; João e Bárbara querem tudo no banco (mais controle/
  segurança), com download de planilha permitido. A alinhar.
- Se as ATIs entregam a **planilha de espaço participativo junto com o relatório mensal** (a alinhar
  na reunião de 05/10). Se sim, dá para pré-carregar os espaços no relatório; se não, entrada manual
  do espaço dentro do relatório mensal.

---

## 🏗️ Plano de implementação — finalístico no Django (30/09/2026)

> **Para a próxima sessão que for implementar.** Escrito depois de João e Bárbara **aprovarem os
> protótipos** (28/09). Ler antes: este arquivo (a seção 28/09 acima), o `CLAUDE.md` do projeto e o
> `system_design.md`. Trabalhar **só no banco local** (`localhost:3307`, `SELECT DATABASE()` antes de
> escrever). Cada mudança de schema abaixo é **proposta** — confirmar com o Paulo antes de migrar,
> na forma "posso criar a tabela/coluna X?" (lição de 17/09).

### 🔒 Fronteira de risco
As tabelas do **contrato das ATIs** (`lancamento`, `timesheet`, `atividade`, `meta`,
`orcamento_*`, `fornecedor`, `funcionario`) **não se tocam** — a janela de schema delas fechou em
28/09 (dado real da IBGP). Tudo o que este plano acrescenta vive nas tabelas **finalísticas/CAMF**
(`camf.*` de monitoramento) e nas de **espaço participativo** (`ati_acomp.espaco_participativo*`),
que a ATI popula pelo portal, não por script SQL. Mesmo assim, `espaco_participativo` está no dump —
tratar mudança nela com o mesmo cuidado.

### O que JÁ existe (reaproveitar, não reconstruir)
- **Espaço participativo — schema completo** (`ati_acomp/models.py`): `espaco_participativo`
  (atividade principal, categoria, modalidade, região, `dt_inicio`/`dt_fim` com hora, município,
  nº participantes, nº profissionais, `pauta`, `encaminhamentos`, `demandas`, `origem_demanda`,
  observação) + `_comunidade` (nº pessoas por comunidade) + `_atividade` (secundárias) +
  `_profissional` (função+quantidade, `funcao` é texto livre) + `participante` (ID único por
  instituição) + `_participante`. Comando `importar_espaco_participativo` já existe.
- **Fase 4 — schema e catálogo** (`camf/models.py`): `meta_padrao_monitoramento`
  (chave `grupo_plano_trabalho`+`codigo`, peso, `indica_quantitativa`, M:N com critérios),
  `criterio_qualidade_meta` (6 critérios), `meta_padrao_monitoramento_criterio`,
  `meta_regra_quantidade` (schema pronto, **vazio**), `registro_entrega` (id_externo/origem, meta,
  região, datas, as 3 notas + nota_item/sem_pesquisa, status de 6 valores, comentário). Comando
  `seed_monitoramento_catalogo` já popula 46 metas + 6 critérios.
- **Máquina do portal** reaproveitável: `portal/tabelas.py` (registro de tabelas → CRUD/grade/upload
  genéricos), `portal/importador.py` (import CSV/SQL com validação), `portal/exemplos.py` +
  `exemplo_download_view` (**modelo XLSX/CSV para baixar** — atende o feedback do Paulo de graça),
  `portal/grade.py` (colar do Excel), `portal/seguranca.py` (validação de envio), `portal/ids_bloco.py`
  (id livre no bloco da ATI), `preenchimento.py` (tela só-CAMF). Base de template: `_base_app.html`.

### Frente A — Espaço participativo (a mais barata; quase só portal)

> ✅ **FEITA em 30/09/2026 (banco local, sem schema novo).** 115 testes (11 novos), 144 telas ok,
> `makemigrations --check` = "No changes detected". O que entrou:
> - **Serviço compartilhado** `portal/espaco_servico.py` — a normalização (comunidade/equipe/
>   participante: string → linhas) e a gravação (pai + filhas) num lugar só. **O comando
>   `importar_espaco_participativo` foi refatorado para consumir dele** (a dedup que o item 1 pediu).
> - **Telas da ATI** (`portal/espaco.py` + 3 templates): lista, **upload de planilha CSV/Excel**
>   (forma principal, tudo-ou-nada) e **formulário manual** (reserva). Item no menu "Finalístico".
>   Região travada pela conta (sai da atividade escolhida); registrar só com conta de ATI.
> - **Modelo de exemplo CSV + XLSX** para baixar (item 2 / feedback de 28/09) — download de arquivo.
> - Itens 3 e 4: **opção (a)** — `funcao` e `origem_demanda` seguem texto no banco; a UI oferece
>   **lista fixa** (função por `datalist`, origem por `select`). **Nenhuma tabela nova.**
>
> **Duas decisões minhas, para você conferir** (não são schema, não travei):
> - **Não registrei `espaco_participativo` em `tabelas.py`** (o item 1 dizia "avaliar"): aquela
>   máquina é "1 linha da tela = 1 linha no banco", e o espaço é pai + 4 filhas com strings
>   agregadas — não encaixa. Fluxo dedicado, reaproveitando o parser de arquivo do `seguranca.py`.
> - **O `id` do `espaco_participativo` passou a sair no bloco da ATI** (regra de 25/09), inclusive
>   no comando — que antes usava auto-increment. As filhas cascateiam do pai, seguem auto-increment.
>
> Falta (fora de Frente A): as obrigatoriedades estritas de 28/09 (encaminhamento obrigatório etc.)
> ficaram como estão no banco — são regra de UI e entram quando você validar. Próximo: **Frente B**.

1. **Views/URLs/templates de portal** para a ATI (região travada pela conta): tela de **upload CSV**
   (forma principal) + **registro manual** (reserva). Avaliar registrar `espaco_participativo` em
   `tabelas.py` para herdar upload/exemplo/grade prontos; a normalização de comunidade/profissional/
   participante (strings → linhas) já está no `importar_espaco_participativo` — mover a lógica para
   um serviço que a view e o comando compartilhem.
2. **Modelo de exemplo XLSX + CSV para baixar** (feedback do Paulo, 28/09), via `exemplos.py`.
3. **Dropdown de função** do profissional: hoje `espaco_participativo_profissional.funcao` é texto
   livre. Duas opções — (a) manter texto e só oferecer uma lista fixa na UI (fonte: "Adicionário");
   (b) ⚠️ **proposta**: criar catálogo `funcao_profissional` e trocar a FK. Preferir (a) por ora.
4. `origem_demanda` é texto; o protótipo usa dropdown. Manter texto + lista fixa na UI, ou ⚠️
   **proposta** de virar catálogo se os valores se estabilizarem (o próprio db_comment já prevê isso).

### Frente B — Relatório mensal (a maior; toca schema finalístico)

> ✅ **FEITA em 30/09/2026 (banco LOCAL).** Você aprovou a forma do schema por AskUserQuestion:
> **alargar `registro_entrega` + 3 tabelas novas**. Tudo em `camf.*` (monitoramento), **fora do
> contrato das ATIs**, e as tabelas estavam **vazias** — migration barata. 126 testes (11 novos),
> 147 telas ok, `makemigrations --check` limpo, mapa de arquivos e grupos ok. **Nada foi para a
> VM** — para subir é `pull` + `migrate camf` + `seed_monitoramento_catalogo` +
> `seed_grupos_permissoes` + `collectstatic` + `restart`.
>
> - **B5** (item 5): 9 colunas em `registro_entrega` — `situacao_execucao` (o eixo que faltava no
>   plano) + `situacao_prazo` + justificativa/metodologia/desafios/estrategias/proximos_passos +
>   `necessita_acomp_camf`/`acomp_camf_descricao`. Visibilidade (matriz da Irla, `reflexões.csv`)
>   é da aplicação — [`camf/monitoramento_regras.py`](../monitoramento-ati-2025-2027/camf/monitoramento_regras.py) + JS na tela.
> - **B6** (itens 11–13): `registro_entrega_evidencia` (FileField + tipo + critério), **evidência
>   no banco, por critério**. Registrada no mapa de `portal/arquivos.py` com a **ATI como dona**
>   (baixa a dela; a outra ATI recebe 404; a CAMF baixa tudo). `link_url` do Drive **mantido como
>   legado**. Validação de extensão + 25 MB. **Responde direto à sua pergunta sobre subir/guardar/
>   baixar documento**: a infra de arquivo já existia (`arquivos/` é a pasta gravável na VM, com
>   snapshot; acesso controlado registro-a-registro). A revisão (Frente C) senta sobre esse mesmo
>   controle de acesso.
> - **B7** (item 10): `registro_entrega_atividade` e `registro_entrega_espaco` (M:N — os "IDs de
>   agenda" que o João quer cruzar).
> - **B8**: `meta_regra_quantidade` populada — **324 faixas** transcritas de `REVISAO_V2_CATALOGO.gs`,
>   no `seed_monitoramento_catalogo` (idempotente).
> - **B9**: cálculo de nota — pesos 35/35/15|70/0/15 (com pesquisa, teto 8,5) e /30 (sem, teto 10);
>   nota de **quantidade** pela faixa da região; **qualidade** pela fração de critérios com evidência.
> - **B10**: telas — lista, formulário por meta/mês com **campos dinâmicos** (status×prazo), vínculos
>   de atividade e espaço, upload de evidência por critério, **prévia de nota**. Menu "Relatório mensal".
>
> **Decisões minhas para você conferir:** (a) `registro_entrega.id` fica em auto-increment (é
> monitoramento/CAMF, não vai no dump por bloco); (b) a **nota de prazo é entrada** (`nota_prazo`)
> — a régua automática de prazo e a **pergunta J5 (÷2/÷3)** seguem em aberto, então não inventei a
> fórmula; (c) Meta 18 (PADRAO) é quantitativa sem faixa na fonte — fica sem régua, como no João.
>
> **Fora desta entrega, por ordem:** **B13** (gerar DOCX/PDF) e **Frente C** (período/bloqueio +
> revisão técnica). A obrigatoriedade estrita dos campos de 28/09 é regra de UI e entra com a Frente C.

5. ⚠️ **Campos por status × prazo (regra da Irla).** `registro_entrega` só tem `comentario`. Propor
   acrescentar os campos finalísticos separados: `justificativa`, `metodologia`, `desafios`,
   `estrategias`, `proximos_passos`, `necessita_acomp_camf` (bool) + `acomp_camf_descricao`, e
   `situacao_prazo` (dentro/atenção/atraso). A visibilidade (matriz do `reflexões.csv`) é da
   aplicação, não do banco. Alternativa a discutir: tabela-filha `registro_entrega_detalhe` em vez
   de alargar a tabela central.
6. ⚠️ **Evidências por critério de qualidade.** Não existe tabela de arquivo ligada ao registro.
   Propor `registro_entrega_evidencia` (FK registro + tipo: "produto principal" ou FK
   `criterio_qualidade_meta` + arquivo/`FileField` + descrição), no padrão de `conta_bancaria_documento`
   / `evento_documento`. Substitui o `link_url` do Drive (mantê-lo como legado/opcional).
7. ⚠️ **Vínculos do registro.** Propor `registro_entrega_atividade` (atividades do plano ligadas à
   meta) e `registro_entrega_espaco` (os "IDs de agenda" → `espaco_participativo`, o cruzamento que
   o João quer). São M:N novas.
8. **Preencher `meta_regra_quantidade`** (~300 linhas, de `METAS_QUANTITATIVAS_REVISAO_V2_` no
   `REVISAO_V2_CATALOGO.gs`) — trabalho mecânico, necessário para a nota de quantidade. Estender o
   `seed_monitoramento_catalogo`.
9. **Cálculo de nota** (serviço, não schema): pesos 35/35/15 ou 70/0/15 (com pesquisa) e 35/35/30 /
   70/0/30 (sem), conforme `indica_quantitativa`; teto 8,5 (`nota_item`) e 10 (`nota_item_sem_pesquisa`).
   Regra exata em `explicação/monitoramento.md`. Pendência aberta: pergunta J5 (÷2/÷3 dos Quadros 7/8).
10. **Views/URLs/templates**: formulário por meta/mês (região travada, mês, plano→metas), campos
    dinâmicos, evidências por critério, seleção de atividades e espaços, prévia de nota, síntese
    geral, botão gerar documento.

### Frente C — Regras transversais (schema finalístico + lógica)
11. ⚠️ **Bloqueio por período + complementação.** Precisa das **datas do período avaliatório por
    região/meta** (planilha da Cássia, coluna E = data-limite de entrega). Propor tabela
    `periodo_avaliatorio` (região, trimestre, dt_fim_trimestre, dt_limite_entrega) e uma checagem na
    view que abre/tranca o envio e permite complementação só até a data-limite.
12. ⚠️ **Revisão técnica + trilha de auditoria** (portar do sistema do João: `REVISOES` +
    `HISTORICO_REVISOES`). Propor: estado de revisão no próprio `registro_entrega` (o técnico ajusta
    nota/status validado→incompleto) + tabela append-only `registro_entrega_revisao` (quem, quando,
    campo, de→para, comentário). Meta "incompleto" reabre para complementação.
13. **Gerar DOCX/PDF** (modelo da Ayla): `python-docx`/`reportlab` já estão no `requirements.txt` e
    há precedente (`gerar_docx_ati`). Mensal e trimestral (consolidação).

### Frente D — Pré-preenchimento (bloqueado por dependência)
14. Subir metas/atividades do plano de trabalho de cada ATI para a ATI só selecionar/detalhar —
    finalístico e financeiro. **Depende das planilhas finais** (Cássia/João/Bárbara). Comando no
    estilo `popular_nacab_orc_v2`. Só começa quando as planilhas chegarem.

### Ordem sugerida
Frente A inteira (entrega visível rápida, quase sem schema) → B5–B8 (schema + catálogo) → B9–B10
(nota + telas) → C11–C12 (prazo + revisão) → B13/D14 conforme as planilhas chegarem. **Cada item ⚠️
é um portão de confirmação com o Paulo antes de migrar.** Depois de cada migration: `manage.py test
--settings=ati.settings_test` e `verificar_telas`.

---

## 🔌 Guia — conectar o banco de produção ao DBeaver (e ao Claude) — 28/09/2026

Objetivo: você abre o banco de produção **novo** no DBeaver, e eu consigo consultar — **somente leitura**.

> ⚠️ **Regra de ouro nº 1 + LGPD.** É a produção **nova**: VM `monitoramento-ati-2025`, zona
> `us-east1-c`, projeto `monitoramento-453421`, banco `monitoramento_ati_2025_2027`, domínio
> `monitoramento2025.camf.org.br`. O MySQL escuta **só em `127.0.0.1`** dentro da VM — da sua
> máquina só dá para chegar por **túnel SSH**. Tem CPF, salário e dado de pessoa atingida.
> **Eu só rodo `SELECT`**; nenhum `INSERT/UPDATE/DELETE/ALTER` sem você aprovar por comando, nesta
> conversa. E hoje `ati_orc`/`ati_acomp` estão **vazias** em produção — o dado do finalístico ainda
> não está lá.

### Passo 1 — abrir o túnel SSH (uma janela de terminal, deixar aberta)
```bash
gcloud config set project monitoramento-453421
gcloud compute ssh monitoramento-ati-2025 --zone=us-east1-c -- -N -L 13306:localhost:3306
```
- Liga a porta local **13306** ao MySQL da VM (`127.0.0.1:3306` lá dentro).
- **13306 de propósito**: a **3307 já é o seu MySQL local de dev**, não dá para reusar.
- `-N` = só encaminha, não abre shell. Enquanto a janela ficar aberta, o túnel vive; fechou, caiu.

### Passo 2 — pegar usuário/senha do banco de produção (sem colar em comando)
A credencial está no `.env` da VM. Noutra janela:
```bash
gcloud compute ssh monitoramento-ati-2025 --zone=us-east1-c
sudo grep -E 'DB_USER|DB_NAME' /opt/monitoramento/app/.env   # NÃO imprima DB_PASSWORD na tela
```
- Para a senha, abra o `.env` você mesmo e **copie direto para o DBeaver** — nunca por um comando
  com senha em texto puro (o classificador de segurança bloqueia, e é bom que bloqueie).

### Passo 3 — DBeaver
- Nova conexão → **MySQL**. Host `127.0.0.1`, Porta `13306`, Database `monitoramento_ati_2025_2027`.
- Usuário/senha: os do `.env`.
- **Aba SSH do DBeaver: deixe desligada** — o túnel do Passo 1 já faz esse papel. (Alternativa: usar
  a aba SSH do próprio DBeaver em vez do Passo 1, aí não precisa do terminal aberto. Escolha um dos
  dois, não os dois.)
- Test Connection → deve conectar.

### Passo 4 — me conectar (somente leitura)
Da mais segura para a mais simples:

**A (recomendada) — criar um usuário só-leitura para mim.** Você roda uma vez, no DBeaver como admin:
```sql
CREATE USER 'leitura_claude'@'127.0.0.1' IDENTIFIED BY '<senha forte>';
GRANT SELECT ON monitoramento_ati_2025_2027.* TO 'leitura_claude'@'127.0.0.1';
```
Assim, mesmo que eu erre um comando, o banco **recusa qualquer escrita**. (É um `GRANT` — escrita em
produção — então é você que roda, com sua confirmação.)

**B — usar o usuário do app, e eu só rodo `SELECT`.** Mais simples, menos rede de proteção.

Na minha máquina (a mesma que roda o túnel), guardo a credencial num **`--login-path`** do MySQL,
que não deixa senha em texto puro (o `mysql_config_editor` pergunta a senha interativamente):
```bash
mysql_config_editor set --login-path=camf_prod --host=127.0.0.1 --port=13306 --user=leitura_claude --password
```
Depois consulto com `mysql --login-path=camf_prod -e "SELECT ..."` — sem senha visível em comando.

### Passo 5 — o "vai" separado
Escrever este guia é o que foi pedido agora. **Conectar de verdade é um passo à parte**: quando o
túnel estiver aberto e o `login-path` pronto, me diga *"pode consultar produção"* — e mesmo aí eu só
leio.

---

## 📌 25/09/2026 — IBGP começa a carregar (contexto ainda vigente)

> **A IBGP começa a carregar na segunda, 28/09**, e ainda não enviou nada. O que está abaixo
> precisa estar no ar **antes** disso. Registro completo da decisão em
> [`historico/.../demandas.md`](historico/monitoramento-ati-2025-2027/demandas.md), seção de 25/09.

### Decisões do Paulo em 25/09 (tarde): o que fecha das pendências antigas

| Pendência | Decisão |
|---|---|
| **Homologação** (22/09) | **Não haverá fase de teste.** As ATIs carregam direto, e o que subir é dado real. Por isso **o `limpar_homologacao` não será escrito** e não há data de corte a anunciar. A proteção é a validação do envio, que recusa arquivo errado antes de gravar (ver o item 2) |
| **Grupo CAMF na VM + as 9 pessoas** (17/09) | **Feito pelo Paulo.** Sai da lista |
| **Grupo "CAMF - consulta"** (17/09) | **Não será criado.** Existe só o grupo `CAMF`, com acesso a tudo |
| **Espaço participativo** | conversa com o João marcada; ver o item 4 |

> ⚠️ **Consequência da primeira decisão**: a **janela de schema fecha na segunda**, no primeiro
> carregamento da IBGP. A partir daí, mudar coluna das tabelas das ATIs deixa de ser barato: tem
> dado real, e o pacote das 4 ATIs precisa ser regerado.

### Estado

| | |
|---|---|
| **GitHub** | **`be11b23`**, enviado em 25/09 com o aval do Paulo |
| **VM** | **`be11b23` — em dia desde 25/09**, atualizada pelo Paulo. Conferido de fora: rota nova 302, exportação sem login 302, CSS servido com as 26 regras novas. Os avisos de `admin/js/cancel.js` no `collectstatic` são do `django-admin-interface` e já existiam |
| **Suíte** | **104 testes** (15 novos) · `verificar_telas`: 135 telas ok |
| **Schema** | **nada muda**: sem migration, sem coluna nova, `lancamento` intocada |
| **VM** | ainda em `fb27c9d`. O deploy leva junto o `93d870c` (lançamento sem conta), que estava pendente |

### 1 · Tela nova: "Preenchimento das ATIs"

Protótipo validado: <https://claude.ai/artifact/WSXYnZJ4nRtk2LZKEMRy9V>

| Decisão do Paulo (25/09) | Como ficou |
|---|---|
| Quem vê | qualquer conta **`is_staff`**. A ATI recebe 404 e não vê o item no menu |
| Visão geral | **só a lista das 13 tabelas**, sem prévia: linhas, última alteração, linhas fora do bloco |
| Uma tabela | as linhas da ATI escolhida, busca, 50 por página |
| Exportar | **CSV e Excel**, com os mesmos filtros da tela |
| Bloco de ID | cartão com o total de linhas **fora do bloco**, e a contagem por tabela |

O dono de cada linha vem da cadeia de FKs (plano, atividade ou funcionário → instituição), **não do
id**. Por isso a tela acerta mesmo que um id caia fora do bloco, e é esse caso que o cartão acusa.
Filtro de plano: 5 tabelas não se dividem por plano (fornecedor, funcionário e as de folha); nelas a
tela avisa e mostra tudo da ATI.

### 2 · Furo corrigido: linha sem `id` gravava fora do bloco

Simulador da validação: <https://claude.ai/artifact/CoJYT31upY9VaRhGR72SUK>

**A validação de envio já existia e continua igual**: recusa `ALTER`, `DROP`, `DELETE` e outros 19
comandos, aceita só `INSERT` na tabela certa, confere dono, duplicidade e tipos, e só grava com zero
erros, tudo ou nada. O script da ATI **nunca é executado**: o sistema lê os valores e grava pelo
Django.

**O furo**: o bloco só era conferido quando a linha trazia `id`. Sem `id`, o MySQL dava 1, 2, 3…, ou
um número dentro do bloco de outra ATI. Caíam nisso a **grade**, o **formulário** e o **CSV/Excel
sem a coluna `id`**.

**Decisão do Paulo**: o portal atribui sozinho o próximo id livre do bloco da ATI. **Só no portal.**
O admin do Django fica como está: *"ninguém vai criar ou incrementar as tabelas pelo Django"*.
De quebra, o `id` informado passa a ser conferido pelo bloco **da ATI dona da linha**. Antes, uma
conta da CAMF aceitava `id=77`.

### 3 · Para subir: `push` feito, falta a VM

Procedimento completo em
[`atualizar-o-sistema-na-vm.md`](historico/monitoramento-ati-2025-2027/explicação/atualizar-o-sistema-na-vm.md).
**Sem `cd`**: a pasta da aplicação não é legível pelo usuário comum. Tudo com caminho absoluto.

```bash
gcloud config set project monitoramento-453421
gcloud compute ssh monitoramento-ati-2025 --zone=us-east1-c

sudo -H -u monitoramento git -C /opt/monitoramento/app pull
sudo -H -u monitoramento git -C /opt/monitoramento/app log -1 --oneline   # tem que ser be11b23
sudo -H -u monitoramento /opt/monitoramento/app/venv/bin/python /opt/monitoramento/app/manage.py collectstatic --noinput
sudo systemctl restart monitoramento
```

Sem `migrate` e sem `pip install`: não há migration nem dependência nova, então não precisa de
backup extra. **`collectstatic` é obrigatório**: o CSS mudou.

**Conferir**:
- `sudo systemctl is-active monitoramento` → `active`;
- `curl -s -o /dev/null -w "%{http_code}\n" https://monitoramento2025.camf.org.br/portal/preenchimento/`
  → **302** (a rota nova existe e manda para o login; antes da atualização dava 404);
- no navegador: entrar com conta da CAMF, abrir "Preenchimento das ATIs" e baixar um Excel.

### 3b · Planilhas de meta e atividade montadas a partir dos planos de trabalho

**Decisão do Paulo (25/09)**: a CAMF monta as planilhas e **a ATI confere e envia pelo portal**.
Nada é gravado em produção pela CAMF: evita a colisão com o envio da própria ATI.

| ATI | Situação |
|---|---|
| **ADAI** | ✅ **Pronta**: `~/Documents/dumps/ADAI/ADAI_metas_atividades_V7/` → `1_ati_orc_meta.xlsx` e `2_ati_orc_atividade.xlsx`. 24 metas + 24 atividades (Anexo I.1: 17 · PI: 7), ids 1.000.001–1.000.024. **Validada pelo próprio importador do portal** no banco local, em transação desfeita: 48 linhas aceitas, zero erro |
| **IBGP** | ✅ **Pronta**: `~/Documents/dumps/IBGP/IBGP_metas_atividades_rev08/`. 23 metas + 101 atividades (Anexo I.1: 17 metas / 56 atividades `A1.1`…`A17.5` · PI: 6 / 45 `PI.1.1`…`PI.6.9`), ids 5.000.001+. Fonte: `Plano de Trabalho anexo I.1 rev08.pdf` e `..._Participacao_Informada _rev8.pdf`, de 31/07/2026. **Validada pelo importador do portal** em transação desfeita: 124 linhas aceitas, zero erro |

**Achados no plano da IBGP que ela precisa confirmar** (anotados na aba `origem`):
- **não há meta de gestão no quadro** (vai até a 16), mas o cronograma tem `A17.1`–`A17.5` "Gestão do
  Projeto". Criei a **meta 17 "Gestão do Projeto"**, como a da ADAI, marcada "não consta do quadro";
- o Quadro 2 põe as `A16.x` sob o número "15" e as `A17.x` sob "16": liguei pelo conteúdo às metas 16 e 17;
- **18 atividades têm descrição repetida dentro do plano** (ex.: "Impressão de material informativo"
  4 vezes no PI; `PI.6.4` e `PI.6.5` idênticas). O banco recusa descrição repetida no mesmo plano,
  então o código foi acrescentado ao fim ("… (PI.2.4)");
- `PI.3.1` sai corrompida do PDF e foi limpa; alguns erros de digitação óbvios corrigidos
  ("Produçaõ", "participção", "Diponibilização");
- a classificação não está no plano: "Fim" para as atividades de meta, "Gestão" para `A17.x`;
- o quadro de metas do PI é **imagem** no PDF: as 6 metas foram lidas da imagem. Batem palavra por
  palavra com as metas 1–6 do PI da ADAI, o que confirma a separação feita na planilha da ADAI.

**Datas** (IBGP e ADAI): o plano da IBGP diz explicitamente que a execução física começa em
**maio/2026** e que o **18º mês é agosto/2027** — confirma a janela 01/05/2026–31/08/2027 usada nas duas.

**Fonte da ADAI**: PT Anexo I.1 V7 e PT-PI V7, de 08/07/2026. Metas vêm do Anexo 2 (Plano
Operacional); atividades e códigos (`I.1-ATV1`…, `PI-ATV1`…), do Anexo 4, Tabela 3;
classificação, da Tabela 4.

**O que a ADAI precisa conferir** (está escrito na aba `origem` de cada arquivo):
- **datas**: o cronograma não traz mês do calendário, então todas as atividades vão de
  01/05/2026 (vigência do plano revisado) a 31/08/2027 (mês 18);
- **situação**: todas "Planejada";
- **4 metas passam de 300 caracteres** (I.1 meta 7; PI metas 2, 4 e 5): a descrição foi cortada
  e o texto inteiro está em `observacao`;
- as metas do PI vêm de uma coluna corrida no PDF: **a separação entre uma meta e outra foi
  feita pelo sentido do texto**.

### 4 · 🔮 Demanda futura: as ATIs preencherem o espaço participativo pelo portal

**Status: depende da validação do João. Reunião do Paulo com ele na sexta, 02/10/2026.** Nada
será implementado antes disso.

**Protótipo para mostrar ao João**: <https://claude.ai/artifact/RR9tt379V7qGhxm5zXXJY7>. É um
formulário navegável: a ATI (no exemplo, a NACAB) registra um espaço por vez. Cada campo traz uma
nota com a decisão de agosto que o sustenta, e dá para desligar as notas. No fim há 8 perguntas
para ele responder.

**O caminho combinado:**
1. O Paulo mostra o protótipo ao João e anota as respostas das 8 perguntas.
2. **Se o João validar**: registro as respostas aqui, e só depois implemento a tela no portal para
   as ATIs.
3. **Se não validar**: o Paulo traz o que precisa mudar, eu ajusto o protótipo, e voltamos ao 1.

**O que já existe e o que falta:**

| | |
|---|---|
| **Tabelas** | já existem desde 14/08: `espaco_participativo` e as 4 de apoio (comunidade, atividade secundária, equipe, participante). Estão vazias |
| **Catálogos** | 13 categorias e 78 comunidades, todas vindas da planilha da NACAB |
| **Tela no portal** | não existe. Hoje só dá para lançar pelo admin |
| **Schema** | o protótipo segue o modelo atual. **Só muda se a resposta do João pedir**; aí entra no plano antes de qualquer migration |
| **Id** | se for implementado, entra na mesma regra de 25/09: id automático no bloco da ATI |

**As 8 perguntas** (detalhe no protótipo): quais campos são obrigatórios · se as 13 categorias
bastam para as 4 ATIs · se a soma das comunidades pode ser menor que o total · se "quem fez o
quê" é obrigatório · se a origem da demanda vira lista fechada · se a ATI tem os IDs das pessoas
na hora de registrar · **se precisa de envio por planilha além do formulário** (a NACAB teve 390
espaços) · quem na CAMF confere esses registros.

---

## ▶️ RETOMAR AQUI — 22/09/2026

> **Sessão nova: leia esta seção antes de responder.** A novidade é uma **demanda nova das ATIs**
> (ambiente de homologação) e um **defeito corrigido** que ainda não subiu para a VM. O painel de
> 17/09 continua logo abaixo e o que ficou pendente dele **ainda está pendente**.

### Estado

| | |
|---|---|
| **No ar** | `monitoramento2025.camf.org.br` · VM `monitoramento-ati-2025` · zona `us-east1-c` |
| **GitHub** | **`93d870c`** |
| **VM** | `fb27c9d` — **um commit atrás**, precisa de `pull` + `restart` |
| **Suíte** | **89 testes** (eram 86), ~4 s |
| **Janela de schema** | ABERTA — as tabelas das ATIs seguem com **0 linhas**. Fecha no primeiro carregamento que der certo |

---

### 🆕 Demanda nova — as ATIs querem um ambiente de homologação

**A proposta do Paulo**: dar acesso ao sistema que já está no ar e deixar que elas carreguem —
isso já serve de homologação, sem montar um segundo ambiente. **A ordem que ele quer** é
orçamento → conta bancária → acompanhamento.

#### O parecer, conferido no código

**A ordem está certa, e é a única que funciona.** Não é preferência, é dependência:
`lancamento.atividade` e `timesheet.atividade` são obrigatórias, e `atividade` nasce em `ati_orc`.
Acompanhamento antes de orçamento é impossível. E **conta bancária não está no caminho crítico**:
não há nenhuma referência a ela em `ati_orc`, ela é opcional em `lancamento` desde 14/09, e a ATI
nem consegue cadastrá-la — é passo da CAMF, em paralelo (ver a seção atualizada em
[`historico/.../demandas.md`](historico/monitoramento-ati-2025-2027/demandas.md)).

**Usar produção como homologação é defensável aqui**, e por razões medidas, não por conveniência:

- **Conta de ATI não alcança dado de ninguém.** Os 4 usuários de ATI não têm `is_staff` — o admin
  do Django está fechado para eles, zero exceção (`portal/views.py:37`). O escopo é por
  instituição em `instituicoes_do_usuario`, e o grupo `ATI` só tem permissão nos 25 models de
  `ati_orc`/`ati_acomp`. Os 4.688 relatos e os funcionários da CAMF com CPF e salário estão fora
  de alcance. **O argumento LGPD contra não se aplica.**
- **O laço de homologação quase não deixa rastro.** O upload é transacional e o parser de
  `portal/seguranca.py` só aceita `INSERT` reconhecido — toda tentativa errada volta como erro e
  não grava linha nenhuma. Só o carregamento **bem-sucedido** deixa dado, e um carregamento
  bem-sucedido do plano real é o que se quer em produção de qualquer jeito.
- **Não há deriva entre ambientes** — o modo clássico de homologação falhar (staging num commit
  diferente do de produção) não existe se não há staging.

#### O que custa, e o que fazer antes de abrir

**A janela de schema fecha.** Hoje as tabelas das ATIs estão com 0 linhas — foi isso que permitiu
desfazer o `lancamento.tipo` por inteiro em 17/09. No primeiro carregamento bem-sucedido isso
acaba. E a ironia a encarar: **homologação é justamente quando se descobre que uma coluna está
errada**, e é o mesmo momento que tira a liberdade de consertar barato. Não é motivo para não
fazer — é motivo para fazer **agora**, e para tratar o retorno das ATIs como a **última chance**
de mexer no schema.

**Colisão de `unique_together` é o que vai doer.** Meta/atividade de teste que grave e não seja
apagada faz o carregamento real colidir depois. Daí os três itens abaixo:

1. **Cadastrar as contas bancárias das 4 ATIs** — não bloqueia o orçamento, mas tira você do
   caminho crítico do acompanhamento.
2. **Escrever um `limpar_homologacao`**, no molde do `limpar_seed_demo`: apaga por bloco de ID
   (1/2/4/5) e por data de criação anterior a um corte. Os blocos de milhão são o que torna isso
   seguro — dá para zerar a ATI X sem encostar na Y. Vai precisar de `--forcar-em-producao` pelo
   `_guarda_producao`, o que está **correto**: decisão consciente, não acidente.
   **Oferta em aberto, o Paulo ainda não respondeu.**
3. **Declarar a data de corte por escrito às 4 ATIs**: *"tudo que subir até DD/MM é homologação e
   será apagado; a partir de DD/MM vale"*. Sem essa frase, daqui a um mês não se distingue teste
   de real.

**A alternativa descartada por ora**: segunda instância na mesma VM (banco `..._homolog`,
subdomínio, gunicorn e cert próprios), que daria um `DROP DATABASE` como botão de reset. Custa
meio dia, dobra o que precisa de patch e de deploy, e compra pouco — o comando do item 2 resolve
quase o mesmo por bem menos. Vale reabrir **se** as ATIs pedirem para testar algo destrutivo, o
que o portal hoje não permite.

---

### 🔴 Para subir na VM — 1 commit

**`93d870c` — lançamento sem conta bancária parava de aparecer na tela.** Só código: **sem
`migrate`, sem `collectstatic`**, mas **precisa de `restart`**, porque `portal/tabelas.py` é lido
na subida do processo.

```bash
sudo -H -u monitoramento git -C /opt/monitoramento/app pull
sudo systemctl restart monitoramento
```

O escopo de `lancamento` era `conta_bancaria__plano__instituicao`, e isso quebrou em 14/09 quando
a conta virou opcional: o filtro é INNER JOIN, então com a conta nula **o lançamento gravava e
sumia** — da listagem, do editar e do apagar, para a ATI e para a CAMF, sem erro na tela. Passou a
escopar por `atividade__plano__instituicao`, que é obrigatória e dá o mesmo dono. Detalhe completo
e os 3 testes novos em
[`historico/.../demandas.md`](historico/monitoramento-ati-2025-2027/demandas.md).

> **Isto é pré-requisito da homologação**, não higiene: sem ele, a primeira ATI que mandar
> lançamento sem conta vai dizer que o sistema perdeu o lançamento dela.

### 🟠 Continua pendente de 17/09

1. **Rodar o `seed_grupos_permissoes` na VM** — o `adicionar_ao_grupo_camf` já existe no repo.
2. **Colocar as 9 pessoas da CAMF no grupo.**

---

## Registro — fim de 17/09/2026

> **Sessão nova: leia esta seção inteira antes de responder.** As três coisas que o Paulo deixou
> pendentes estão em **"🔴 Para amanhã"**, e há **duas regras novas** que mudam como se trabalha
> aqui — a do `lancamento` e a do grupo `CAMF`.

### Estado medido no fim do dia

| | |
|---|---|
| **No ar** | `monitoramento2025.camf.org.br` · VM `monitoramento-ati-2025` · zona `us-east1-c` |
| **GitHub** | `fb27c9d` |
| **VM** | `fb27c9d` — **em dia**, e com o SO atualizado em 17/09 |
| **Banco local** | 87 tabelas · `ati_acomp_lancamento` com **16 colunas** |
| **Suíte** | `manage.py test --settings=ati.settings_test` → **86 testes, ~3 s** |
| **Janela de schema** | ABERTA: `meta`, `atividade`, `orcamento_*`, `lancamento`, `timesheet`, `conta_bancaria` = **0 linhas** |
| **Grupos** | `CAMF` 332 permissões / **11 usuários** · `ATI` 75 / 4 usuários |
| **Planos zerados** | 6, 7, 12, 13 (Guaicuy) — **de propósito** |
| **Patch do SO** | rotina mensal feita em **17/09**; próxima em **outubro/2026** |

---

## 🔴 Para amanhã — três coisas, em ordem de quem espera

### 1 · Rodar o `seed_grupos_permissoes` na VM

É o único passo que falta do trabalho de hoje. **Não precisa de `migrate`, `collectstatic` nem
`restart`** — permissão é dado, não código.

```bash
sudo -H -u monitoramento git -C /opt/monitoramento/app pull
sudo -H -u monitoramento /opt/monitoramento/app/venv/bin/python /opt/monitoramento/app/manage.py seed_grupos_permissoes
```

Vai imprimir *"Grupo CAMF estava com 312 de 332 permissões"*, listar as 20 que entraram, e no fim
dizer quem está em cada grupo.

### 2 · Colocar as 9 pessoas da CAMF no grupo

O grupo está pronto e **vazio**. `/admin/auth/user/` → a pessoa → **Permissões** → **Grupos** →
`CAMF` → Salvar.

```
amanda.carolino · barbara.cunha · caroline.mendonca · cassia.ferreira · heloisa.gomes
joaopedro.real · jordania.torquette · josimara.magalhaes · richard.almeida
```

> **Oferta em aberto**, o Paulo não respondeu: escrever um comando `adicionar_ao_grupo_camf` que
> faz os nove de uma vez e lista o resultado. Nove pessoas × cinco campos no admin é onde se erra.

### ✅ 3 · `apt upgrade` + reboot — FEITO em 17/09, e o teste que importava passou

**A rotina mensal de patch do SO foi executada.** 15 pacotes: bibliotecas `krb5` (atualização de
segurança), `netplan`, `base-files` e as ferramentas do `apt`. **Nenhum MySQL, nginx ou kernel** —
e nenhuma pergunta sobre arquivo de configuração, que era o risco (sobrescrever `/etc/netplan/` e
a VM não voltar na rede).

O `/var/run/reboot-required.pkgs` dizia **`libc6`**: a biblioteca C havia sido atualizada antes, e
todo processo em execução usava a versão velha em memória. Só o reboot resolve.

> ### 🎯 O TESTE QUE ESSA ROTINA EXISTE PARA FAZER — e ele passou
>
> **A VM reiniciou e o sistema voltou SOZINHO, pela primeira vez com dado real e as ATIs usando.**
> Em 08/09 esse teste passou com o banco vazio; agora passou valendo.
>
> ```
> up 1 min  ·  monitoramento active  ·  mysql active  ·  nginx active
> sem pendencia de reboot  ·  "0 updates can be applied immediately"
> ```
>
> E pelo lado de fora, depois do boot:
>
> ```
> portal              -> 200      arquivos/qualquer.jpg    -> 302   (nunca 200)
> admin               -> 200      _arquivos_internos/...   -> 404   (interno ao nginx)
> pagina inexistente  -> 404      CSS com hash: md5 == repositorio
> certificado valido ate 09/12/2026
> ```
>
> O md5 do CSS servido bate com o do repositório: `collectstatic` e manifesto sobreviveram ao
> reboot.

**Backup feito antes, à mão**: `monitoramento_20260917_141235.sql.gz`, 170.146 bytes, **87
tabelas** — e esse número confirma de passagem que produção e local têm o mesmo schema.

**Próxima rotina: outubro/2026.** Sobra `1 additional security update` via ESM Apps, que exige
habilitar o Ubuntu Pro — decisão institucional, não técnica, e ainda não tomada.

#### Duas armadilhas de operação que valem registro

1. **Rodar `gcloud compute ssh` de dentro da VM.** Aconteceu em 15/09 e em 17/09: a VM tenta
   conectar em si mesma e começa a gerar chave SSH. Inofensivo, mas confunde. **`hostname` antes
   de tudo**: `cloudshell` → precisa do `gcloud compute ssh`; `monitoramento-ati-2025` → já chegou.

2. **Rodar os `check` na Cloud Shell depois do reboot.** A sessão SSH cai com o reinício, e os
   comandos voltam a rodar no container da Cloud Shell. Em 17/09 isso deu leitura falsa: `uptime`
   mostrou `up 3:56` (o da Cloud Shell) e o `systemctl` respondeu *"System has not been booted
   with systemd (PID 1)"* — ela não tem systemd.

   **`Connection closed by <ip> port 22` até uns 90 segundos depois do reboot é normal**, não
   falha: o `sshd` ainda não subiu.

   O teste que funciona de qualquer lugar, e prova mais que o `systemctl`, é o `curl` no portal:
   **200 significa que a VM bootou, o MySQL subiu, o gunicorn subiu e o nginx subiu — sozinhos.**

O banner de login da VM mostra:

```
6 updates can be applied immediately.
1 additional security update can be applied with ESM Apps.
*** System restart required ***
```

O **`System restart required`** apareceu em 17/09 e muda a natureza da tarefa: parte do que já está
instalado só passa a valer depois do reboot. Derruba o portal por um ou dois minutos — por isso fim
do dia, e combinando antes.

---

## ⛔ DUAS REGRAS NOVAS — leia antes de propor qualquer coisa

### 🔴 `ati_acomp_lancamento` não se toca

**Decisão do Paulo, 17/09**: *"essa tabela é muito sensível e as ATIs não vão aceitar isso"*.

Não acrescentar, remover nem afrouxar coluna dessa tabela sem ele aprovar **aquela coluna
especificamente, por escrito**. Ela é o contrato com as quatro ATIs: elas montam script SQL contra
ela, e cada coluna nova é retrabalho do lado delas + regerar os 4 pacotes.

**O que aconteceu, para não repetir**: ele respondeu *"vamos registrar transferência entre contas e
a chave única pode enfraquecer"* — que eram as duas perguntas que eu havia listado como portão da
proposta de 14/09. Eu tratei como aprovação da proposta inteira, implementei `tipo` +
`conta_bancaria_destino`, e ele mandou desfazer no mesmo dia. **Responder a uma pergunta técnica
sobre um assunto não é aval para mexer no schema.**

O mesmo cuidado, em menor grau, vale para as outras tabelas que a ATI popula por script:
`atividade`, `meta`, `orcamento_rubrica`, `orcamento_atividade`, `fornecedor`, `funcionario`,
`timesheet`.

### 🟠 O grupo `CAMF` envelhece — re-semeie depois de toda migration que crie modelo

O `seed_grupos_permissoes` dá as permissões que existem **no momento em que roda**. Modelo novo
depois disso não entra sozinho — diferente de superusuário, que tem tudo por definição.

Em 17/09 o grupo estava com **312 de 332** porque ninguém o rodou desde agosto. É falta silenciosa:
o grupo continua funcionando, só vai ficando incompleto.

```bash
manage.py seed_grupos_permissoes --check    # sai 1 se estiver velho — vai no checklist de deploy
```

⚠️ E *"todas as permissões"* inclui as do app `auth`: **quem está no grupo pode se tornar
superusuário**. É o que foi pedido, e está na docstring do comando.

---

## ✅ O que foi feito em 17/09

| | |
|---|---|
| **Deploy** | `712e0e6` → `c89233c`. Conferido em produção: lançamento com **16 colunas**, **87** tabelas, catálogo órfão **0**, portal **200** |
| **Pacotes das 4 ATIs** | regerados por inteiro e **ENVIADOS**. Dump `estrutura_atualizada_17_09_2026_<ATI>.sql`, PDF e DOCX de 17/09, `exemplo_orc.sql` e as 8 planilhas |
| **Permissões órfãs** | 6 content types / 24 permissões, limpos |
| **Grupo CAMF** | completado para 332, com `--check` e 6 testes novos |
| **`lancamento.tipo`** | implementado e **desfeito** no mesmo dia — ver a regra acima |
| **`atividade.meta`** | continua **obrigatória**; a CAMF vai criar uma meta para as atividades sem meta. Decisão do chefe do Paulo, acatada |
| **Valores do Termo** | ficam em `0,00` por decisão explícita — "por enquanto" |
| **RH** | **fora da fila** por decisão do Paulo ("ignorar o rh") |

### O que os pacotes enviados garantem, conferido por script

Não foi olhado, foi medido — 19 itens por dump, 11 por DOCX, e uma comparação **coluna por coluna**
contra o banco:

```
as 76 tabelas do dump batem com o banco, coluna por coluna
ati_acomp_lancamento: 16 colunas no dump == 16 no banco
os planos de cada ATI e SÓ os dela   Guaicuy [6,7,12,13] · NACAB [4,5] · IBGP [8,9] · ADAI [10,11]
nenhuma outra ATI nomeada · nenhum plano de outra ATI · nenhuma FK pendurada
nenhum DROP executável · nenhuma linha de auth_user · nenhum CPF · nenhum hash de senha
o exemplo_orc só cita colunas que existem no banco
```

Os arquivos de **25/08** foram para `_substituidos/` nas quatro pastas (3 por pasta): descreviam o
schema antigo e estavam com nome parecido na mesma pasta de onde se anexa.

### Achados do dia que valem lembrar

1. **A docstring do `gerar_dump_ati` mentia**: dizia que `plano`, `regiao` e `instituicao` "nunca
   entram com dado", quando o bloco `CADASTRO_BASE_SQL` manda exatamente essas quatro, filtradas.
   Foi ela que me fez ler o comando errado. Corrigida.
2. **Uma FK pendurada no dump**, medida: `ati_camf_funcionario_camf` → `auth_user`. O restore
   passava com `FOREIGN_KEY_CHECKS=0`, mas a constraint ficava apontando para o vazio. O
   `auth_user` passou a ir com **estrutura apenas** — nenhuma linha.
3. **Armadilha de Python**: `ForeignKey(conta_bancaria, ...)` dentro da classe `lancamento` não
   funciona — o nome já é o CAMPO definido acima. Consequência de os modelos terem nome em
   minúsculas. Vai por string.
4. **Quatro erros do meu próprio verificador de dump**, e o mais instrutivo: eu procurava
   `DROP TABLE` no arquivo inteiro, e a linha 25 do cabeçalho é a frase *"não há DROP TABLE em
   lugar nenhum deste arquivo"*. O teste acusava a própria frase que garante o contrário.

---

## Decidido e feito em 17/09

### ⛔ `lancamento.tipo` — IMPLEMENTADO E DESFEITO no mesmo dia

**Decisão do Paulo, 17/09**: *"essa tabela é muito sensível e as ATIs não vão aceitar isso, não
vamos registrar transferência entre contas então"*.

Revertido por inteiro: migration `ati_acomp 0005` desaplicada e apagada, as 2 colunas fora, as 4
que eu havia afrouxado de volta à obrigatoriedade, o `clean()` removido, os 21 testes apagados, e
os 4 pacotes das ATIs regerados sem nada disso. A tabela voltou de 18 para 16 colunas. Reversão
limpa porque `ati_acomp_lancamento` tem 0 linhas.

> ### 🔴 A REGRA QUE FICA — leia antes de propor qualquer coluna
>
> **`ati_acomp_lancamento` não se altera sem aval explícito e específico do Paulo para AQUELA
> coluna.** Ela é o contrato com as quatro ATIs: elas montam script SQL contra essa tabela, e cada
> coluna nova é retrabalho do lado delas, além de exigir regerar os 4 pacotes.
>
> **O que eu li errado**: o Paulo respondeu *"vamos registrar transferência entre contas e a chave
> única pode enfraquecer"* — que eram literalmente as duas perguntas que eu havia listado como
> portão da proposta de 14/09. Tratei como aprovação da proposta inteira. **Era resposta às
> perguntas, não aval para mexer no schema.** Responder a uma pergunta técnica sobre um assunto
> não é aprovação da mudança.

**O problema do RH volta para a fila**, e agora com uma restrição: a solução **não pode tocar em
`lancamento`**. O caminho que sobra é registrar a folha **só em `funcionario_pagamento`**, sem
lançamento nenhum — o sistema não concilia saldo de conta (as tabelas de extrato saíram em 15/09),
então talvez a folha não precise aparecer como lançamento. A discutir, sem prazo.

<details>
<summary>O que a versão desfeita fazia (registro, não proposta)</summary>


Respondidas as duas perguntas que travavam isto desde 14/09: **registrar transferência entre
contas SIM**, e **a chave única pode enfraquecer SIM**.

```
custo total = Σ lançamentos de tipo "despesa"  +  Σ funcionario_pagamento
```

Substitui a atividade falsa "RH" + rubrica `4.999.999` do ciclo anterior. Três tipos:

| tipo | atividade | fornecedor | conta de destino |
|---|---|---|---|
| `despesa` (padrão) | **exigida** | **exigido** | proibida |
| `folha` | **proibida** | dispensado | proibida |
| `transferencia` | **proibida** | proibido | **exigida** |

**Duas escolhas minhas que fogem da proposta escrita de 14/09**, e valem revisão:

1. **`CharField` com choices, não tabela de catálogo.** É o padrão que o projeto já usa
   (`plano.tipo_plano`, `conta_bancaria.finalidade`), e com `db_default='despesa'` **script que
   não menciona a coluna continua funcionando**. Com catálogo, cada ATI teria de consultar um id
   novo.
2. **Folha e transferência são PROIBIDAS de apontar atividade** — a proposta dizia só "não
   exigida". Se a folha puder carregar atividade, alguém preenche, e o realizado daquela
   atividade passa a incluir a folha inteira: o total global fica certo, mas o valor **por
   atividade** fica errado. É julgamento meu; tirar é uma linha.

**A transferência vai em UMA linha**, origem e destino. Duas linhas deixariam a transferência pela
metade se alguém lançasse só um lado. O custo — somar saldo exige olhar duas colunas — é aceitável
porque o sistema não calcula saldo de conta.

</details>

### ✅ `atividade.meta` CONTINUA obrigatória

Decisão do chefe do Paulo: a CAMF vai criar uma meta específica para as atividades que o plano
declara sem meta vinculada, em vez de afrouxar a FK. **Acatado, nenhuma mudança de schema.**
Deixa de ser pendência, e não espera mais a Josimara.

### ✅ Permissões órfãs limpas

`remove_stale_contenttypes`: eram **6 content types com 24 permissões** — não só as de 15/09;
`atividade_padrao`, `categoria_atividade` e `evento_atividade_padrao` eram de agosto. Agora zero.

### ✅ Pacotes das 4 ATIs regerados por inteiro

Em `~/Documents/dumps/<ATI>/`: dump, PDF, DOCX, `exemplo_orc.sql` e as 8 planilhas — todos com o
schema final de hoje.

```
estrutura_atualizada_17_09_2026_<ATI>.sql
Banco_Dados_2025-2027_documentacao_<ATI>_20260917.pdf / .docx
```

**Conferidos por script**: 19 itens por dump e 11 por DOCX, nenhuma falha. Os dumps já vêm com os
planos da ATI (Guaicuy com 6, 7, 12, 13), sem nenhum dado de outra assessoria, sem DROP, sem
credencial. O DOCX cita os 3 tipos, marca as remoções, imprime o bloco certo e **não** nomeia
outra ATI, pessoa da CAMF ou a gambiarra da rubrica 4.999.999.

> 🔔 O lembrete do `CLAUDE.md` continua valendo: **abra o `.docx` e leia** antes de mandar.

---

## ❓ O que ainda depende do Paulo

### 1 · Os quatro `valor_contratado` do Termo do Guaicuy

Planos **6, 7, 12 e 13** seguem em `0,00`. Cada par tem de fechar com `23.795.228,50` (Anexo I.1)
e `15.065.000,00` (Participação Informada). **Se não fechar, o número que estava no banco está
errado** — e isso é achado, não detalhe.

### 2 · As 9 pessoas da CAMF: qual grupo

O grupo `CAMF` tem **zero usuários**, e as nove não estão em grupo nenhum — entram no admin e veem
um admin **vazio**.

⚠️ **Não é vínculo de instituição que elas precisam**: `usuario_instituicao` RESTRINGE a pessoa a
uma ATI. O caminho é `/admin/auth/user/` → a pessoa → **Grupos** → `CAMF`.

**A decisão**: o grupo CAMF é amplo — 336 permissões, **84 de apagar**, e 12 do app `auth` (quem
entra pode criar e editar usuários). Para a Bárbara e a Josimara faz sentido; para quem só
consulta, é mais poder que o necessário. **Oferta pendente**: crio um `CAMF - consulta` só de
leitura.

Nomes: amanda.carolino · barbara.cunha · caroline.mendonca · cassia.ferreira · heloisa.gomes ·
joaopedro.real · jordania.torquette · josimara.magalhaes · richard.almeida

### 3 · Enviar os pacotes

O e-mail e o `AJUSTES_20260915_Guaicuy.md` estão escritos e **não enviados**. O documento de
ajustes precisa de um parágrafo sobre o `lancamento.tipo`, que não existia quando eu o escrevi.

### 4 · Operacional

| | |
|---|---|
| **`apt upgrade` na VM** | **fim do dia** — reinicia MySQL e nginx |
| **Conta de portal da ADAI** | as outras três já têm |
| **`demo.ibgp` / `demo.guaicuy`** | trocar por contas nominais |
| **8 contas com a senha padrão** | inclui `paulo` e `admin`. Risco aceito em 08/09 |
| **"Esqueci minha senha"** | falta SMTP, endereço remetente e o e-mail do Rodrigo e da Sarah. ⚠️ Não anunciar antes de funcionar |

---

## O que foi feito em 15/09 — o dia inteiro

### 🔀 O Guaicuy passou de 2 para 4 planos

Reaberta pelo Paulo e **revertida** a decisão de 14/09 de não fazer. O que mudou não foi opinião,
foram dois fatos que eu não havia medido:

1. Os documentos aprovados do Guaicuy **são quatro**, em
   `documentos-equipe/Planos 2025-2027 - Paraopeba/`, com revisões próprias (Anexo I.1 na 3.2,
   Participação Informada na 3.1).
2. **As chaves únicas colidiam.** `meta` é (**plano**, codigo_local), `atividade` é
   (**plano**, descricao), `orcamento_rubrica` é (**plano**, ano, mes, nivel_3). As metas de R4 e
   R5 usam a MESMA numeração (5, 6, 7, 10, 11, 12, 14, 16, 18), então duas "Meta 7" no mesmo plano
   colidem. E a linha de orçamento colide **sem alternativa**: obrigaria a somar R4 + R5, perdendo
   a separação por região que o Termo exige.

> **A regra que ficou, e vale para todas**: `plano` = **um documento de plano de trabalho
> aprovado**. IBGP, ADAI e NACAB seguem com 2 porque têm uma região. Não é exceção para o Guaicuy.

**Os ids, confirmados pelo Paulo no admin de produção** (o id vai IMPRESSO no pacote da ATI):

| id | plano | região |
|---|---|---|
| 6 | Anexo I.1 — Guaicuy | **R4** (era "R4/R5") |
| 7 | Participação Informada — Guaicuy | **R4** (era "R4/R5") |
| **12** | Anexo I.1 — Guaicuy | **R5** (novo) |
| **13** | Participação Informada — Guaicuy | **R5** (novo) |

`valor_contratado` está **`0,00` nos quatro, de propósito** — ver a pergunta 1 na seção de
pendências.

O comando `manage.py seed_planos` garante esses quatro em qualquer ambiente, é idempotente e
**nunca sobrescreve `valor_contratado` de plano que já existe** — quando os valores do Termo forem
preenchidos, rodar de novo não apaga.

### 🗑️ Três tabelas e uma coluna apagadas

| o que saiu | linhas que tinha | migration |
|---|---|---|
| `ati_acomp_conta_bancaria_documento` | 0 | `ati_acomp 0004` |
| `ati_acomp_conta_bancaria_extrato` | 0 | `ati_acomp 0004` |
| `ati_camf_tipo_documento_conta_bancaria` | 2 (do seed) | `ati_camf 0006` |
| coluna `ati_acomp_timesheet.indica_rateio_padrao` | 0 com valor 1 | `ati_acomp 0004` |

**`ati_acomp_conta_bancaria` CONTINUA.** Saiu a maquinaria de extrato em volta dela, não ela.

**Sobre o termo "órfã", que eu usei mal**: auditar por "tabela sem FK de entrada" lista **38 dos 77
modelos** — e quase todos são de FOLHA (`lancamento`, `timesheet`, `orcamento_rubrica`), que não
têm entrada porque são o FIM da cadeia. Isso é normal. O critério que identifica catálogo
abandonado é **sem entrada E sem saída**, e por ele havia **exatamente uma**: a
`tipo_documento_conta_bancaria`.

#### 🔧 Correção de fato importante

Eu escrevi no commit e no documento que vai para as ATIs que essas tabelas "nunca foram usadas,
nem no banco antigo nem no novo". **Medi o banco antigo (`monitoramento_ati`, a cópia local da
produção anterior) e é falso:**

| | linhas no banco antigo |
|---|---|
| `conta_bancaria_documento` | **94** |
| `conta_bancaria_extrato` | **2.586** (jan a out/2023) |
| `timesheet` com `indica_rateio_padrao = 1` | **65.484** de 181.716 — **36%** |

A decisão de remover **continua**, confirmada pelo Paulo: *"elas foram pouco utilizadas e isso são
dados de 2023, ninguém utiliza mais"*. Zero uso em 2025/2026, zero linha no banco novo.

O que mudou é a **justificativa escrita**, e ela importa porque vai impressa no documento da ATI —
a NACAB e o Guaicuy operavam em 2023 e sabem que usaram. Corrigido em `ati_acomp/models.py`,
`_dicionario_tabelas.py` e no "o que sumiu" do `gerar_pdf_ati.py`.

### 🔒 `plano.regiao` e a trava que os 4 planos exigem

`plano.regiao` (FK, nula) entrou nas migrations `ati_camf` 0004 + 0005. Paga por si em dois lugares:

1. **`orcamento_rubrica` se prende a PLANO, não a atividade.** Sem região no plano, o eixo rubrica
   do orçamento não podia ser agrupado por região de forma alguma — e é contra o Termo por região
   que a EY concilia.
2. Com 4 planos da mesma instituição, mandar a atividade no plano errado **não é pego** pela
   validação por instituição (o plano errado é da mesma ATI). A atividade nasceria na região errada
   **em silêncio**.

`atividade.clean()` agora recusa região que contradiz a do plano. Testado nos dois caminhos — o
modelo e o importador. `plano` é tabela que a CAMF popula, então a coluna **não muda script de
ATI**. A migration 0005 preencheu os 10 planos, zero nulos.

### 🐞 Três bugs de tela vistos em produção — pelo Paulo, não por mim

**1 · Comentários `{# #}` renderizados na tela — SEGUNDA vez.** Oito ocorrências em 6 templates; a
do `_lista_tabela.html` aparecia em TODAS as telas de tabela. **Eu havia corrigido três disso em
14/09 e escrito a lição no commit, e repeti no dia seguinte.**

A correção que importa não foi remover as oito — foi criar a trava e torná-la obrigatória:
`manage.py verificar_telas` (118 telas, 2 perfis) e o teste equivalente na suíte. **Testados com o
erro injetado de propósito**: pegam e saem com código 1.

**2 · Usuário da CAMF via "ADAI" como instituição.** `instituicao_atual` era `insts.first()`, e
para superusuário isso devolve a primeira em ordem alfabética. Decisão do Paulo: quem é `is_staff`
**não mostra instituição nenhuma**. `is_staff` é o divisor certo, medido nas 30 contas — os 4
superusuários e as 9 pessoas da equipe CAMF têm; os 4 usuários de ATI não têm, zero exceção.

**3 · O mesmo bug, mais grave, na importação — ninguém tinha visto.** `inst_padrao =
str(insts.first().id)` fazia a planilha de um usuário da CAMF nascer atribuída à ADAI **em
silêncio**. Agora só preenche sozinho quando o usuário tem UMA instituição.

### 🎨 O visual: tema escuro e menos "cara de IA"

Tema escuro por padrão, sidebar recolhível (o `«`, funcionando **também no desktop**, com a
preferência lembrada por `localStorage` só acima de 761px), botões de ação só com ícone, cartões
lado a lado.

O Paulo apontou o "sombreado de outra cor" e os cantos arredondados, e pediu que eu pesquisasse.
A pesquisa confirmou o que ele viu sozinho: faixa colorida na lateral de cartão é *"quase tão
confiável como sinal de design gerado por IA quanto travessão em texto de IA"* — era literalmente
o `.stat-card::before` de 3px. O que saiu: a faixa, o raio de 16px (→ 2px), a sombra difusa, os
3 gradientes, as cápsulas de 999px. **Ficou de propósito** a fonte de título com serifa.

**Contraste medido, não olhado**: o escuro passa nos 21 pares WCAG; o **claro, que era o padrão até
hoje, falhava em 5** (4,07 a 4,35:1) — assim desde 10/09. Corrigido com 3 tokens escurecidos.

Achado lateral: **mensagem de erro apareceria VERDE** — o template imprime `{{ message.tags }}` e
as tags do Django são em inglês (`error`), enquanto o CSS estilizava `.erro`. Latente, porque
nenhuma view manda `messages.error` ainda.

### ✅ Suíte de testes — 72 verificações

```bash
manage.py test --settings=ati.settings_test      # ~6 segundos
```

**Não é TDD** (TDD é o teste antes do código, e o sistema já existia): é suíte de **regressão** —
cada teste corresponde a um defeito real. Passou a ser **Passo 0 obrigatório** do procedimento de
deploy, antes do `git push`.

| arquivo | n | o que trava |
|---|---|---|
| `test_telas.py` | 7 | sintaxe de template na tela (2×), faixa de dev, exemplos das 13 tabelas |
| `test_escopo.py` | 10 | ATI vendo dado de outra; CAMF com nome de ATI; tela sem login |
| `test_importacao.py` | 10 | FK de outra instituição; região × plano; id fora do bloco |
| `test_seguranca.py` | 12 | injeção de SQL nas 2 camadas; arquivo sem login; mapa de arquivos |
| `test_senha.py` | 8 | troca sem senha atual; sessão perdida; recuperação não anunciada |
| `test_regras.py` | 14 | meta obrigatória; chave do timesheet; conta opcional; removidas |
| `test_visual.py` | 11 | sem gradiente/faixa/canto; contraste WCAG; `{# #}` na fonte |

Roda em **SQLite em memória** porque criar banco de teste no MySQL exige privilégio que o usuário
do projeto não tem, e **ninguém tem a senha do `root` do MySQL local**. O que essa escolha NÃO
prova está escrito em `ati/settings_test.py`. Se a senha aparecer,
`conceder_banco_de_teste.py` resolve.

⚠️ **NUNCA apontar o banco de teste para `monitoramento_ati`**: é a cópia local da produção
ANTIGA, 157 tabelas e 181 mil linhas de timesheet. O runner faz `DROP DATABASE` no banco indicado.

### 📦 Exemplos das 4 ATIs regerados — e um risco que eu mesmo havia criado

`exemplo_orc.sql` + as 8 planilhas + o `COMO_PREENCHER.md`, para **GUAICUY, NACAB, IBGP e ADAI**,
em `~/Documents/dumps/<ATI>/`.

**O risco consertado**: os geradores escolhiam `plano_id` e `regiao_id` de forma INDEPENDENTE — o
plano era `planos[0]`, a região era `regioes[0]`. Com a trava de 15/09 (`atividade.clean()` recusa
região que contradiga o plano), bastava a ordenação mudar para **o exemplo que a CAMF envia ser
recusado pelo próprio sistema**. Agora a região sai do plano daquela linha, nos três geradores.

E a instrução escrita estava **errada** para ATI de mais de uma região: dizia *"escolha a da
atividade"*, o que valia com um plano cobrindo R4+R5. Com um plano por região é falso — seguir a
instrução antiga produziria script recusado. Agora ela é montada a partir dos planos e lista os
pares (plano 6 → R4, plano 12 → R5...).

**Conferido**: a linha de exemplo das 4 ATIs passa por `validar_e_preparar`, e a região bate com a
do plano nas quatro.

Dois detalhes de leitura também corrigidos: o cabeçalho dizia "no dump enviado em agosto/2026"
(data cravada, já desatualizada) e o valor contratado do Guaicuy saía como `R$ 0,00` — que num
documento externo lê-se como defeito. Agora é "a preencher"; a NACAB, que tem valor real, segue
mostrando o valor.

### 📄 Documento de ajustes e e-mail do Guaicuy — escritos, NÃO enviados

`~/Documents/dumps/GUAICUY/EMAIL_20260915_Guaicuy.md` — o texto do e-mail, com a tabela dos 4
planos e as duas perguntas.



`~/Documents/dumps/GUAICUY/AJUSTES_20260915_Guaicuy.md`

Sete seções: os 4 planos e por que eram necessários, as 2 validações novas, o que deixou de
existir, a conta opcional, as competências (202501 a 202712), o que não mudou, e o que eles
recebem em seguida.

Conferido contra o código e o banco: **25 verificações, nenhuma falha** — bloco 4 e a faixa
4.000.001–4.999.999, os 4 ids, as 3 chaves únicas, e nenhuma outra ATI, pessoa da CAMF, e-mail ou
referência interna no texto.

**Falta**: o Paulo ler e enviar. E decidir se quer em `.docx`.

---

## ❓ O que depende de resposta do Paulo — é o que ele quer discutir

### 1 · Os quatro `valor_contratado` do Termo do Guaicuy

Os 4 planos estão com `0,00`. Os valores por região saem do **Termo**, e cada par tem de fechar
com o que estava antes:

| tipo | soma das duas regiões |
|---|---|
| Anexo I.1 | `23.795.228,50` |
| Participação Informada | `15.065.000,00` |

**Se não fechar, o número que estava no banco está errado** — e isso é um achado, não um detalhe.
Zero foi escolhido de propósito: é visivelmente "falta preencher", enquanto a soma repetida nos
dois planos de um tipo pareceria correta e dobraria o contratado.

### 2 · RH: `tipo_lancamento` — DUAS perguntas, e é o que mais bloqueia

O Guaicuy quer lançar folha. Hoje `lancamento` exige `atividade`, e folha não tem atividade. A
solução é um catálogo `tipo_lancamento` (Despesa · Folha · Transferência) e `lancamento.atividade`
virar opcional, exigida só quando o tipo é Despesa.

> **(a) Registrar transferência entre contas?** O Higor move dinheiro para uma conta centralizadora
> e paga de lá. É movimento bancário real: lançada como despesa infla o total; não lançada, a conta
> não fecha.
>
> **(b) A chave única de `lancamento` pode enfraquecer?** Com `atividade` nula, o MySQL trata NULL
> como distinto — duas folhas idênticas não colidiriam. É o mesmo custo que a conta bancária
> opcional já trouxe em 14/09.

### 3 · `atividade.meta` pode ser opcional? — **Josimara volta 23/09**

O plano aprovado do Guaicuy declara *"Não possui meta vinculada"* nas atividades **17 e 20**, nos
dois planos. Mas `atividade.meta` é `NOT NULL`, pela regra da Josimara (06/08/2026), necessária
para o rollup de custo por meta.

**A pergunta não é técnica: é se o sistema pode recusar o que a CAMF aprovou.** Ou a regra cede, ou
aquelas atividades precisam de uma meta.

### 4 · As 9 pessoas da CAMF: grupo, e qual grupo

Elas têm `is_staff` mas **zero permissões e zero grupos** — entram no admin e veem um admin
**vazio**. E, no portal, veriam um portal vazio.

⚠️ **Não é vínculo de instituição que elas precisam.** `usuario_instituicao` **restringe** a pessoa
a uma ATI — é o mecanismo dos usuários de ATI. O que a equipe da CAMF precisa é o grupo **`CAMF`**,
que já existe com **336 permissões e zero usuários**, e é o que `instituicoes_do_usuario` reconhece
para devolver todas as instituições.

Onde: `/admin/auth/user/` → a pessoa → **Permissões** → **Grupos** → mover `CAMF`.

> **A decisão**: o grupo CAMF é **amplo** — 336 permissões, das quais **84 de apagar**, e 12 do app
> `auth`, ou seja quem entra nele pode **criar e editar usuários e grupos**. Para a Bárbara e a
> Josimara faz sentido. Para quem só consulta, é mais poder que o necessário.
>
> **Oferta pendente**: criar um grupo `CAMF - consulta` só com permissão de ver.

Nomes: amanda.carolino · barbara.cunha · caroline.mendonca · cassia.ferreira · heloisa.gomes ·
joaopedro.real · jordania.torquette · josimara.magalhaes · richard.almeida

### 5 · Permissões órfãs no grupo CAMF

O grupo ainda tem permissões apontando para os modelos apagados hoje
(`delete_conta_bancaria_documento` e as outras). São órfãs de ContentType, inofensivas mas sujas.
`manage.py remove_stale_contenttypes` limpa — **mas ele também apaga permissões**, então convém
rodar com o Paulo sabendo, não de surpresa.

### 6 · O pacote das 4 ATIs precisa ser regerado

O schema mudou. O pacote do Guaicuy é de **25/08** e os ids de plano vão impressos nele. O Paulo
adiou isso em 14/09 ("se eu precisar eu te falo"), mas agora há motivo concreto: os 4 planos.

Quando for: **abrir o `.docx` e LER** (é o item do checklist que só o Paulo faz) e conferir o bloco
impresso — ADAI 1 · NACAB 2 · Guaicuy 4 · IBGP 5.

### 7 · Operacional, sem decisão pendente

| | |
|---|---|
| **`apt upgrade` na VM** | **no fim do dia** — pode reiniciar MySQL e nginx, e com o sistema em uso isso derruba quem está logado |
| **Conta de portal da ADAI** | as outras três ATIs já têm |
| **`demo.ibgp` / `demo.guaicuy`** | trocar por contas nominais |
| **8 contas com a senha padrão** | inclui `paulo` e `admin`. Risco aceito e registrado em 08/09 |
| **"Esqueci minha senha"** | falta SMTP (relay do Workspace pelo IP, ou senha de app), endereço remetente, e o e-mail real do Rodrigo e da Sarah. ⚠️ **Não anunciar antes de funcionar**: o Django diz "enviamos um e-mail" mesmo quando o endereço não existe |

---

## ✅ Suíte de testes — 71 verificações, e o que ela corrige de processo

Pedido do Paulo em 15/09: *"quero que crie testes para testar todo o nosso sistema antes de subir
ele para o AR"*.

```bash
manage.py test --settings=ati.settings_test     # ~6 segundos
```

**Uma correção de termo**: isto não é TDD. TDD é escrever o teste antes do código, e o sistema já
existia. É uma **suíte de regressão** — cada teste corresponde a um defeito que este sistema teve
de verdade. Daqui para frente dá para fazer TDD de verdade.

| arquivo | testes | o que trava |
|---|---|---|
| `test_telas.py` | 7 | sintaxe de template na tela (aconteceu 2x), faixa de dev, exemplos das 13 tabelas |
| `test_escopo.py` | 10 | uma ATI vendo dado de outra; a CAMF com nome de ATI; tela sem login |
| `test_importacao.py` | 10 | FK de outra instituição; região contradizendo o plano; id fora do bloco |
| `test_seguranca.py` | 12 | injeção de SQL nas duas camadas; arquivo sem login; mapa de arquivos |
| `test_senha.py` | 8 | troca sem senha atual; sessão perdida; "esqueci minha senha" não anunciado |
| `test_regras.py` | 13 | meta obrigatória; chave do timesheet; conta opcional; tabelas removidas |
| `test_visual.py` | 11 | sem gradiente/faixa/canto grande; contraste WCAG dos 2 temas; `{# #}` na fonte |

### Três coisas que a própria escrita da suíte revelou

1. **A validação de bloco de id é resolvida pelo NOME da instituição** (`BLOCOS[nome.upper()]`).
   Meu cenário usava nomes fictícios, e por isso a checagem era **silenciosamente pulada** — os
   testes de bloco não testavam nada. O cenário passou a usar NACAB e Guaicuy, os nomes reais.
   Efeito colateral bom: se alguém mudar os blocos sem decisão, os testes acusam.
2. **Não se pode apontar o banco de teste para `monitoramento_ati`**, ainda que o usuário tenha
   permissão total nele: é a cópia local da produção ANTIGA (157 tabelas, 181 mil linhas de
   timesheet). O runner faz `DROP DATABASE` no banco que lhe indicam.
3. **A suíte roda em SQLite em memória**, porque criar banco de teste no MySQL exige privilégio
   que o usuário do projeto não tem, e ninguém tem a senha do `root`. O que essa escolha não prova
   está escrito em `ati/settings_test.py`. Se a senha aparecer,
   `conceder_banco_de_teste.py` resolve.

### 🔧 Correção de fato — o que eu afirmei sobre as tabelas removidas estava errado

Eu escrevi, no commit e no documento que vai para as ATIs, que `conta_bancaria_documento`,
`conta_bancaria_extrato` e `timesheet.indica_rateio_padrao` "nunca foram usadas, nem no banco
antigo nem no novo". **Medi o banco antigo e é falso:**

| | linhas no banco antigo |
|---|---|
| `conta_bancaria_documento` | **94** |
| `conta_bancaria_extrato` | **2.586** (jan a out/2023) |
| `timesheet` com `indica_rateio_padrao = 1` | **65.484** de 181.716 — **36%** |

**A decisão de remover continua**, confirmada pelo Paulo: *"elas foram pouco utilizadas e isso são
dados de 2023, ninguém utiliza mais"*. Zero uso em 2025/2026 e zero linha no banco novo.

O que muda é a **justificativa escrita**, e ela importa porque vai impressa no documento que a ATI
recebe: a NACAB e o Guaicuy operavam em 2023 e sabem que usaram. Ler "nunca foram usadas" num
documento da CAMF destruiria a confiança no resto do texto. Corrigido em `ati_acomp/models.py`,
`_dicionario_tabelas.py` e no "o que sumiu" do `gerar_pdf_ati.py`.

---

## 🚀 O deploy que falta — é DIFERENTE dos anteriores

Os deploys de 08–14/09 eram só código. **Este mexe no schema de produção**: apaga 2 tabelas, apaga
1 coluna e acrescenta 1 coluna com migration de dado.

| # | passo | por quê |
|---|---|---|
| 1 | **Backup do banco ANTES** | é o primeiro deploy com `migrate` destrutivo. O backup automático das 3h15 não serve: ele é de antes das mudanças que o Paulo fez no admin hoje |
| 2 | `git pull` | traz os dois commits |
| 3 | `migrate` | aplica `ati_acomp` 0004 e `ati_camf` 0004 + 0005 |
| 4 | **`collectstatic` — OBRIGATÓRIO** | é ele que gera o nome com hash. Sem rodar, o `{% static %}` aponta para arquivo inexistente e o portal sobe **sem CSS nenhum** |
| 5 | `restart` do gunicorn | |
| 6 | **Conferir que os 10 planos têm região** | a 0005 lê o nome do plano. Se o Paulo digitou algo fora do padrão `(R4)`, aquele plano fica com região NULA — e a trava de contradição **não se aplica** a ele (falha aberta, por segurança) |

### 📄 Depois do deploy: o documento de ajustes do Guaicuy

Combinado com o Paulo. Tem de explicar, na linguagem de quem monta o script:

- os **4 planos** e os **4 ids** (6, 7, 12, 13), e qual é de qual região
- que `indica_rateio_padrao` **saiu** do timesheet — script que mande a coluna vai falhar
- que `conta_bancaria_documento` e `conta_bancaria_extrato` **não existem mais**
- que `conta_bancaria` em `lancamento` virou **opcional** (14/09)
- que a região da atividade agora é **recusada** se contradisser a do plano
- que a região só aceita as da própria ATI (R4 e R5, no caso dele)

> ⚠️ O Higor **não montou script nenhum ainda** (confirmado pelo Paulo em 15/09). É por isso que dá
> para mudar o schema agora sem script de ajuste — a janela fecha no dia em que ele carregar.

---

### ✅ DESTRAVADO em 14/09 — as contas bancárias já não bloqueiam

`lancamento.conta_bancaria` virou **opcional** (migration `ati_acomp` 0003). Antes era `NOT NULL`
com zero contas cadastradas, o que impedia qualquer ATI de enviar um único lançamento. O cadastro
continua valendo para quem quiser o vínculo, mas deixou de travar.

> ⚠️ O custo: o campo está na chave única de 9 colunas de `lancamento`. Com ele nulo, o MySQL trata
> NULL como distinto — dois lançamentos idênticos **sem conta** não colidem. Para esses, o que
> diferencia é `num_documento` + `competencia` + `valor_lancamento` + `descricao`.

### ⚖️ "Esqueci minha senha" — não funciona hoje, e precisa de 3 decisões

O Paulo quer o fluxo: senha padrão inicial → a pessoa entra → clica em "esqueci minha senha" →
recebe e-mail → troca. **Hoje isso falharia em silêncio**, por duas causas independentes:

| | |
|---|---|
| **Nenhum envio de e-mail configurado** | não há `EMAIL_*` no `settings.py`; o Django tentaria SMTP em `localhost:25`, que não existe na VM |
| **As contas de ATI não têm e-mail** | `rodrigo.nacab`, `sarah.nacab`, `demo.ibgp`, `demo.guaicuy` — todas vazias. 7 contas ativas sem e-mail |

> ⚠️ **Por que "em silêncio" é o pior caso**: o `PasswordResetView` do Django diz *"enviamos um
> e-mail"* **mesmo quando o endereço não existe** — de propósito, para não revelar quais contas
> existem. O Rodrigo veria a mensagem de sucesso e nunca receberia nada. Sem erro na tela dele,
> sem erro visível.

**As três decisões que faltam:**

| # | decisão | opções |
|---|---|---|
| 1 | **Como enviar e-mail** | **(a)** relay do Google Workspace autorizando o **IP da VM** (`34.24.223.86`) — nenhuma senha guardada no servidor, aproveita o IP fixo; **(b)** conta + senha de app, mais rápido mas guarda senha no `.env` |
| 2 | **Endereço remetente** | sugestão: criar `nao-responda@camf.org.br` — quem recebe entende que não deve responder, e não mistura com caixa de pessoa |
| 3 | **O e-mail real do Rodrigo e da Sarah** | não há como inferir; sem isso no `auth_user` o fluxo não tem destino |

### 🟠 O resto

| | |
|---|---|
| **Conta de portal da ADAI** | as outras três têm; e trocar `demo.ibgp`/`demo.guaicuy` por nominais |
| **Enviar os 4 pacotes às ATIs** | prontos; blocos de ID conferidos em 14/09 (ADAI 1 · NACAB 2 · Guaicuy 4 · IBGP 5) e batendo com `blocos.py`. **Falta só abrir o `.docx` e LER** — é o item do checklist que só o Paulo faz |
| **`apt upgrade` na VM** | 6 atualizações pendentes. Rodar no fim do dia: pode reiniciar MySQL/nginx |
| **Resposta da Bárbara** | se Camila, Bruno e Thaís precisam de acesso ao sistema. Se sim, tropeça na lista de ids chumbada em `camf/admin.py` — e agora são 3 pessoas de uma vez |
| **Senhas padrão** | 8 contas, `paulo` e `admin` (superusuário) entre elas. Decisão do Paulo: trocar depois, pelo admin. Agora há o "Minha senha" no portal para as contas de ATI |
| **Colar-do-Excel no navegador** | segue como o único ponto do portal sem teste automatizado |

### ⚠️ Não commitado ainda

O cache-busting e o "Minha senha" estão **só na máquina do Paulo**. Precisa de `commit` + `push` +
`git pull` na VM — e, desta vez, o `collectstatic` é **obrigatório**, porque é ele que gera os
nomes com hash. Ver
[`atualizar-o-sistema-na-vm.md`](historico/monitoramento-ati-2025-2027/explicação/atualizar-o-sistema-na-vm.md).

---

## 🗣️ 14/09/2026 — Reunião com o Guaicuy: o que muda no schema

Transcrição em [`reuniões/14-09/reuniao.md`](reuniões/14-09/reuniao.md). Presentes pelo Guaicuy:
Thiago de Azevedo Morais, Marcus Lepesqueur, Higor Gomes Pereira, Julia, Veronica, Sara. Pela
CAMF: Paulo e Carlos.

---

### 🔴 1 · "Não possui meta vinculada" está ESCRITO no plano aprovado

O Thiago avisou que a atividade que mais gera custo não tem meta. Fui conferir nos PDFs — e o
**plano de trabalho aprovado** declara isso, literalmente, na tabela de atividades:

```
N/A  Não possui meta vinculada  N/A  17  Gestão do projeto                          Em andamento  01/05/26  30/05/27
N/A  Não possui meta vinculada  N/A  20  Realizar atividades de apoio à governança  Em andamento  01/05/26  31/03/27
                                         do Anexo 1.1
```

**Nos dois planos, R4 e R5.** São pelo menos **duas** atividades, não uma.

**Portanto não é falha de mapeamento do Guaicuy.** Minha hipótese — de que a meta existisse no
plano e eles não tivessem ligado — **está descartada**. A CAMF aprovou um plano que contém
atividades sem meta.

E `atividade.meta` é **NOT NULL**: essas atividades não entram no banco.

> ⚠️ **A meta-placeholder ("Sem meta") resolve o sintoma e estraga o número.** Todo o desenho
> existe para responder *"quanto custou a meta X"*. Uma meta artificial concentrando a atividade
> de maior custo torna essa resposta grande e inútil — e a Conferência passaria a exibir, na tela,
> uma meta que não existe no Termo.

**Decisão necessária** (não é técnica — é de quem define a regra):

| caminho | consequência |
|---|---|
| `atividade.meta` vira **opcional** | o banco deixa de garantir "uma atividade, uma meta". A regra vira de processo, não de integridade |
| A CAMF **exige** meta para tudo | o Guaicuy precisa alterar o plano aprovado, ou a atividade 20 fica fora do banco |

A Josimara é categórica segundo o Carlos (*"tem que ter a meta e tem que ter atividade"*), e volta
**23/09**. É com ela e a Bárbara.

---

### 🟠 2 · RH contado duas vezes — e a causa raiz é a mesma da atividade 20

**Como era** (explicado pelo Marcus, 45:01): a folha é paga **agregada** (um pagamento de
R$ 500-600 mil), mas o detalhe por pessoa vai em `funcionario_pagamento`. Somar os dois conta duas
vezes. O Max resolveu criando uma **atividade falsa "RH"** e a rubrica `4.999.999`, para os
relatórios filtrarem.

**Por que a gambiarra existiu:** `lancamento.atividade` é **NOT NULL**. Uma folha de pagamento não
pertence a *uma* atividade — a atividade falsa existia só para preencher o campo obrigatório.

> 🔎 **É o mesmo defeito da atividade 20**, por outro caminho: uma chave estrangeira obrigatória
> que a realidade nem sempre tem. `lancamento.atividade` e `atividade.meta` sofrem do mesmo mal.

**Decisão do Paulo em 14/09**: a solução do Max é ruim, e o RH deve subir para o banco
normalmente. **Proposta de modelagem:**

**a) Catálogo `tipo_lancamento`** (da CAMF, como os outros), com no mínimo:

| tipo | exige atividade? | entra na soma de custo? |
|---|---|---|
| **Despesa** | ✅ sim | ✅ sim |
| **Folha de pagamento** | ❌ não — o detalhe está em `funcionario_pagamento` | ❌ não (senão duplica) |
| **Transferência entre contas** | ❌ não | ❌ **não é despesa** |

> O terceiro tipo ninguém pediu, mas o Higor descreveu (36:22): *"Eu transfiro o dinheiro de todas
> as contas pra uma conta única e faço o pagamento"*. Essa transferência é movimento bancário real.
> Lançada como despesa, infla o total; não lançada, a conta não fecha.

**b) `lancamento.atividade` passa a aceitar nulo**, exigida só quando `tipo = Despesa` (validação
no `clean()`, não só no banco).

**c) A ligação folha ↔ detalhe já existe e não precisa de coluna nova**: `lancamento.competencia`
(AAAAMM) casa com `funcionario_pagamento.ano` + `mes`.

**d) A regra de relatório vira explícita:**

```
custo total = Σ lançamentos de tipo "Despesa"  +  Σ funcionario_pagamento
```

em vez de *"filtrar fora a rubrica 4.999.999"*, que é conhecimento que mora na cabeça de quem
sobrou.

> ⚠️ **O custo a pesar**: `atividade` está na chave única de `lancamento`. Com ela nula, o MySQL
> trata NULL como distinto — duas folhas idênticas não colidiriam. A proteção contra duplicata
> enfraquece justamente nas linhas mais difíceis de conferir a olho. Mitigação: para tipo ≠
> Despesa, apoiar-se em `num_documento` + `competencia` + `valor_lancamento`.

---

### ✅ 3 · `conta_bancaria` FICA — saem só as sub-tabelas

**Decisão do Paulo em 14/09**, revendo a de mais cedo. A tabela e o vínculo com `lancamento`
permanecem; saem apenas:

| sai | por quê |
|---|---|
| `conta_bancaria_documento` | anexar extrato em PDF/XLS — o Carlos (1:04:37): *"o Max queria... mas isso nunca foi feito"* |
| `conta_bancaria_extrato` | as linhas de extrato, idem |

Também sai a referência a `conta_bancaria_documento` em `portal/arquivos.py`.

**Por que manter a tabela principal**: o Higor **preenche** a conta em cada lançamento, e agora tem
**4 contas** (uma por projeto × região). Se a EY perguntar de qual conta saiu o pagamento, o dado
existe. O que nunca serviu foi a maquinaria de extrato.

> Isto também **mantém de pé** o item "cadastrar as contas bancárias" como bloqueio: `lancamento.
> conta_bancaria` continua NOT NULL, então nenhuma ATI envia lançamento antes de a CAMF cadastrar.

---

### 🟢 4 · Os 4 planos do Guaicuy — três argumentos novos da reunião

1. **Marcus**: *"tecnicamente não são um plano, são dois planos... eles têm orçamento próprio...
   fica tecnicamente mais correto criar os quatro planos"*
2. **Marcus**: *"cada um deles tem a vinculação da conta bancária"* — e o Higor confirmou: **já são
   4 contas**, uma por projeto × região. **Com 2 planos, duas contas dividem o mesmo plano: o
   modelo já não representa a realidade deles**
3. **Thiago**: *"agora a gente separou nosso sistema nas duas regiões mesmo, então a gente vai
   sempre entregar uma tabela da R5 e da R4"*

**A preocupação do Higor com o trabalho foi respondida pelo próprio Marcus** (59:08): *"todas as
tabelas elas são vinculadas à atividade... não facilita juntar os planos"* — exatamente a medição
que eu tinha feito (9 das 13 tabelas chegam ao plano pela atividade).

> O Higor falou em "seis planos"; **o Paulo confirmou em 14/09 que ele se confundiu — são quatro**.

**Continua pendente**: os valores contratados por região. Os PDFs dos Planos de Trabalho repetem o
global; se existirem separados, é no Termo.

---

### ✅ 5 · Níveis de rubrica — fica como está

O Higor perguntou se, tendo **um** nível só no plano deles, preenchem como `nivel_3`. O Carlos
confirmou que o banco antigo era assim e que eles mandavam 1 e 2 em branco.

**Decisão do Paulo em 14/09: mantém `nivel_3` obrigatório**, 1 e 2 opcionais. O modelo está certo
— `nivel_3` é a folha, e quem tem um nível só tem a folha. O que confunde é o **nome**; a
documentação já explica como "o nível mais específico que você tiver".

---

### 📌 6 · Anotado para discutir com o João (não decidir agora)

| tema | quem levantou |
|---|---|
| **Atividade principal × secundária** no espaço participativo | Marcus: *"não vejo sentido... cria uma complexidade que eu não sei qual que é o ganho"*. Thiago: eles rateiam horas **igualmente** entre atividades, então hierarquizar **contradiz o timesheet** |
| **Categoria de espaço participativo** é interna do Guaicuy e **pode mudar em um ou dois meses** | risco de o catálogo da CAMF sair de sincronia. Catálogo da CAMF (e a ATI mapeia) ou acompanha cada ATI? Não dá para as duas |
| **Demanda / origem da demanda** e **comunidade** são **dados novos** que o Guaicuy não coleta | e a comunidade que eles têm é a **da pessoa atingida**, não a do local da atividade — significados diferentes |
| **Atividade concluída que volta a "em execução"** | acontece (Thiago, 25:06). O modelo permite, mas **não há histórico**: não se sabe quando concluiu nem quando reabriu |
| **Atividade com duas metas** existiu no passado | Marcus: *"para trás a gente teve"*. Como o preenchimento começa em maio/2026, pode não importar — confirmar |
| **Espaços participativos inter-regionais** | o Guaicuy já resolveu separando o sistema deles em R4/R5 |

---

### ⚠️ Um ponto não técnico, mas registrado

O Carlos alertou (1:11:00) que o Higor falou em *"prestação de contas"* e que isso precisa ser
corrigido sempre: **a CAMF monitora, não audita** — auditoria é papel da EY. É sensível
politicamente, e vale a mesma linguagem em documento e em reunião.

---

## 🎨 14/09/2026 — Redesenho visual dos templates (referência aprovada pelo Paulo)

O Paulo mandou duas telas de referência (um sistema de gestão de clínica, "PsicoManager") pedindo
que a **base, as cores e a disposição** sejam aproveitadas — e que os itens de menu sejam
adaptados com juízo ao nosso domínio, não copiados.

### O que se extrai da referência

| dimensão | o que a referência faz | o que aproveitar aqui |
|---|---|---|
| **Tema** | escuro por padrão — fundo quase preto azulado, sidebar um tom mais escura que o conteúdo | O `style.css` **já tem modo escuro completo**, com tokens. O que muda é o padrão: hoje ele segue o sistema operacional; a referência assume escuro |
| **Acento** | ciano/turquesa para item ativo, links e ações | Nosso `--accent` é um verde-petróleo (`#1F6F63`) e no escuro vira `#56C2AB` — **já é da mesma família**. Não precisa trocar de cor, precisa usar com mais contraste |
| **Sidebar** | ícone + rótulo, item ativo com fundo e cor de acento, **botão « de recolher** no topo | Nossa sidebar já é ícone + rótulo. Falta o **recolher** |
| **Conteúdo** | **cartões** lado a lado, cantos arredondados, fundo um tom acima do fundo da página | Já temos `.panel` e `.stat-card`. Falta usar **grade de cartões** em vez de painéis empilhados de largura cheia |
| **Barra superior** | marca + busca | Nossa topbar tem título + usuário. A **busca** não existe e faria sentido |
| **Micro-componentes** | etiqueta de hora em pílula, avatar circular colorido, botões de ação pequenos, **pílulas de filtro** (`Todos` · `Agendamentos` · `Cadastros`) | Já temos `.pill` com 4 variantes e `.avatar`. As **pílulas de filtro** são o que falta, e servem direto nas listagens |

### 🔑 O botão « de recolher resolve um problema nosso

A referência tem um **«** no topo da sidebar que a recolhe. Isso é melhor que a gaveta que eu fiz
em 10/09, por dois motivos:

1. **Funciona no desktop também** — hoje o recolher só existe abaixo de 760px, e numa tela de
   grade com 43 colunas (`funcionario_custo`) recuperar 232px de largura importa de verdade.
2. **É um controle visível**, não um comportamento que só aparece em tela estreita.

### Os itens de menu — adaptação, não cópia

A referência usa `Painel · Clientes · Agenda · Financeiro · Relatórios · Marketing · Minha clínica
· Configuração`. Nada disso serve aqui. Mas a **estrutura** serve: um painel, depois os domínios,
depois as ferramentas.

**E há um problema real na nossa navegação de hoje**, que o redesenho deve resolver:

```
MEU TRABALHO
  Atividades & orçamento     ← fala de orçamento
  Orçamento                  ← também fala de orçamento
```

Dois itens diferentes com "orçamento" no nome. Quem chega não sabe qual abrir — e são coisas
distintas: o primeiro é **leitura** (o que a CAMF populou), o segundo é **preenchimento** (as 4
tabelas do grupo `orc`). Proposta a discutir:

| hoje | proposta |
|---|---|
| Visão geral | **Painel** |
| Atividades & orçamento | **Plano de trabalho** (leitura: metas, atividades, rubricas) |
| Orçamento | **Planejado** (as 4 tabelas de `ati_orc`) |
| Acompanhamento | **Executado** (as 2 de `ati_acomp`) |
| RH | **Equipe** (as 7 de RH) |
| Conferência | **Conferência** |
| Enviar planilha ou script | **Enviar dados** |

"Planejado / Executado" é o vocabulário que a documentação do IBGP já usa para explicar o banco —
alinhar a tela com o documento reduz o que a ATI precisa traduzir.

### O que NÃO vem da referência

- **Nenhuma biblioteca nova.** A decisão de 10/09 continua: componentes no `style.css`, sem
  Tailwind/DaisyUI. A referência é inspiração visual, não stack.
- **A paleta não é substituída.** O verde-petróleo é a cor da CAMF no sistema; trocar por ciano
  seria adotar a identidade de outro produto.
- **Modo claro continua existindo.** A referência é só escura; nosso CSS atende os dois, e quem
  trabalha com planilha o dia inteiro costuma preferir claro. O que muda é o **padrão**.

### ✅ Decisões do Paulo, 14/09

| # | decisão |
|---|---|
| 1 | **Escuro por padrão.** Deixa de seguir o sistema operacional |
| 2 | **Os nomes de menu continuam os atuais.** A proposta de renomear foi recusada |
| 3 | **Sem barra de busca.** "Não serve para nada" |

> A ambiguidade entre *"Atividades & orçamento"* e *"Orçamento"* fica como aspereza conhecida, por
> decisão. Se alguma ATI perguntar qual é qual, é o sinal de revisitar.

### O plano de execução, em ordem

**Fase A · O tema escuro por padrão** (o menor esforço com o maior efeito visual)

O `style.css` já tem a paleta escura inteira, hoje atrás de
`@media (prefers-color-scheme: dark)`. A mudança é de **estrutura do CSS**, não de cor:

1. Os tokens escuros passam para o `:root` (viram o padrão)
2. Os claros vão para `:root[data-theme="light"]` e para `@media (prefers-color-scheme: light)`
3. O `body` ganha fundo explícito — hoje ele herda, e é o que faz a tela "piscar" branco ao carregar

> ⚠️ **Conferir contraste depois de inverter.** A paleta escura foi desenhada como alternativa,
> não como padrão — cor que passa no claro pode falhar no escuro. Os pontos a checar: `.pill` nas
> 4 variantes, `.empty-row`, `.field-hint`, a `.sub`, e o `.dif-difere` da Conferência.

**Fase B · Cartões em vez de painéis de largura cheia**

A referência dispõe o conteúdo em **cartões lado a lado**; hoje o portal empilha `.panel` de
largura total. O `.stat-grid` já faz isso nos 4 indicadores — falta estender ao resto, com uma
grade que quebre para uma coluna em tela estreita.

**Fase C · O botão « de recolher a sidebar**

Substitui a gaveta de 10/09, que só existe abaixo de 760px. O recolher funciona **também no
desktop** — e numa grade de 43 colunas (`funcionario_custo`) recuperar 232px importa.

Continua em CSS puro (checkbox + `:checked`), pelo mesmo motivo de antes: navegação não deve
depender de JS ter carregado. E resolve a reclamação do checkbox aparecendo, porque o controle
passa a ser **o próprio «**, visível e com rótulo.

**Fase D · Botões de ação menores**

Pedido do Paulo: `Preencher em grade` e `Enviar planilha ou script` do tamanho do `Novo`. Os três
já são `btn-sm`; o que os alarga é o ícone + rótulo. Proposta: **só o ícone**, com `title` e
`aria-label`. Mantém a fileira compacta e não perde acessibilidade.

**Fase E · Pílulas de filtro**

O único componente da referência que não temos e que serve direto: as pílulas
(`Todos` · `Agendamentos` · `Cadastros`) viram filtro por plano ou por competência nas listagens.
Depende do HTMX para não recarregar a página inteira — fica por último.

### O que NÃO muda

- **Nenhuma biblioteca nova** — decisão de 10/09 mantida
- **A paleta é a nossa** — o verde-petróleo é a cor do sistema; o ciano da referência não entra
- **O modo claro continua existindo**, só deixa de ser o padrão

---

## 🐞 14/09/2026 — Três defeitos de tela relatados pelo Paulo

### 1 · Comentário interno vazando NA TELA — ✅ corrigido em 14/09

A ATI via, no meio da tela de Orçamento, um parágrafo de anotação interna:
*"Barra de abas das tabelas do grupo atual. Compartilhada pelas duas listagens..."*

**Causa:** o `{# ... #}` do Django é comentário de **uma linha só**. Num bloco multi-linha ele não
fecha, e o texto inteiro é renderizado. Para multi-linha existe `{% comment %}...{% endcomment %}`.

Eram **três** ocorrências: `_abas_tabela.html` e `enviar.html` (anteriores, do commit `fa897cd`) e
`alterar_senha.html` (minha, de hoje, ainda não publicada). As três corrigidas e verificadas — o
texto não aparece mais na renderização.

> É a mesma classe de problema das lições do `.docx`: nota escrita de dentro para fora, aparecendo
> para quem está de fora.

### 2 · Checkbox solto no topo · botões grandes demais · botão de menu que não funciona

Os três têm **a mesma causa**, e não é código: o navegador está com o `style.css` **antigo** em
cache. Sem as regras novas:

| sintoma | regra que falta |
|---|---|
| checkbox aparece | `.menu-toggle` (que o esconde) |
| botões enormes com texto quebrado | `.ic-btn` (que dimensiona o SVG em 14px) |
| botão ☰ visível no desktop e sem efeito | `.menu-btn { display:none }` acima de 760px, e `.menu-toggle:checked ~ ...` |

**Servidor conferido**: entrega 25.798 bytes com as regras. **`Ctrl+Shift+R` deve resolver** — e se
não resolver, o diagnóstico está errado e precisa ser reaberto.

O conserto definitivo (`ManifestStaticFilesStorage`, nome com hash) está **feito e não publicado**.

> ⚠️ **Independente do cache**, o Paulo pediu que os botões `Preencher em grade` e `Enviar planilha
> ou script` fiquem **do tamanho do `Novo`**. Os três já são `btn-sm`; o que os deixa maiores é o
> ícone SVG. Entra no redesenho — provavelmente só o ícone, sem rótulo, com `title`.

---

## 📄 14/09/2026 — Os PDFs do Guaicuy NÃO confirmam valor por região

Pedido do Paulo: verificar `documentos-equipe` e `documentos-orcamento`. Feito — e o resultado
**contraria** o que ele supôs.

Existem **4 planos de trabalho** em `documentos-orcamento/Guacuy/`, um por tipo × região — o que é
argumento a favor de 4 planos no banco. Mas os **valores**:

| documento | maior valor encontrado |
|---|---|
| Part. Informada **R4** | `R$ 15.065.000,00` |
| Part. Informada **R5** | `R$ 15.065.000,00` — **o mesmo** |
| Anexo 1.1 **R4** | `R$ 23.795.228,50` |
| Anexo 1.1 **R5** | `R$ 23.795.228,50` — **o mesmo** |

**A decisão de 18/08 estava certa sobre estes documentos**: R4 e R5 repetem o mesmo total global.
Não há valor contratado por região neles.

E o contexto do Anexo 1.1 é revelador: *"reforçando os valores acima mencionados que serão
**divididos entre as ATIs**. Diante deste montante, fica determinado o valor máximo de
R$ 23.795.228,50"*. Ou seja: esse número é a **fatia do Guaicuy** num bolo maior, e cobre R4+R5.

> ⚠️ **A distinção que importa**: se a divisão entre R4 e R5 é **alocação interna do Guaicuy** e
> não valor contratado, então `plano.valor_contratado` por região registraria um número que
> **ninguém contratou** — e a tela de Conferência passaria a checar contra ele. Isso é pior que
> não checar.

**O que ainda pode existir**: os PDFs acima são os *Planos de Trabalho*. O **Termo de Compromisso**
(e o Aditivo de 16/07/2025) é outro documento, e não está nessas duas pastas. Se o valor por região
existe, é lá.

**O que procurar**: dois números que somem `23.795.228,50`, e dois que somem `15.065.000,00`.

> Valores por região que aparecem nos PDFs e **não** são o global — podem ser por meta ou por
> período, vale conferir de onde vêm: **R4** → 1.208.939,51 (4×), 1.698.646,00, 5.519.623,00 ·
> **R5** → 2.360.310,49 (2×), 1.180.155,25 (2×), 3.296.693,91, 1.573.540,33

---

## 🧩 14/09/2026 — Três mudanças de schema (conversa com o Guaicuy)

Levantadas pelo Guaicuy, confirmadas com o Carlos. **Analisadas com o banco na mão**, não por
opinião. As três exigem migration e regeração dos 4 pacotes das ATIs — vale fazer numa passada só.

> ⏳ **A janela para mexer no schema está aberta AGORA e fecha sozinha.** `ati_orc_atividade` tem
> **0 linhas** — nenhuma ATI carregou dado ainda. No dia em que a primeira carregar, cada uma
> destas mudanças passa a exigir script de ajuste e migração de dado real. A NACAB já restaurou o
> banco, então ela já recebe script; as outras três, não.

---

### 1 · Remover `conta_bancaria` — ✅ APROVADO pelo Paulo em 14/09

**Fato apurado:** `conta_bancaria` **não está entre as 13 tabelas que a ATI preenche**. Ela nunca
enviou isso — é a CAMF que cadastra. O Guaicuy diz que não usa; o Carlos confirmou que o time
financeiro também não.

**O que depende dela:**

| depende | como |
|---|---|
| `conta_bancaria_documento` | CASCADE — os PDF/XLS de extrato |
| `conta_bancaria_extrato` | CASCADE — as linhas de extrato |
| **`lancamento.conta_bancaria`** | **NOT NULL**, PROTECT, e dentro da chave única de 9 campos |

**🔑 Por que isto é mais que simplificação:** `lancamento.conta_bancaria` ser NOT NULL significa
que **nenhuma ATI consegue enviar um único lançamento enquanto a CAMF não cadastrar contas**. É
exatamente por isso que "cadastrar as contas bancárias" está há dias como o único item que impede
o uso do sistema. Remover a coluna **elimina o bloqueio** em vez de resolvê-lo.

**Custo:** baixo. 3 tabelas removidas, 1 FK removida, e a chave única de `lancamento` passa de 9
para 8 campos. Também sai a referência em `portal/arquivos.py` (a entrega autenticada de arquivos).

> **A única consequência a pesar**: hoje dois pagamentos idênticos em **contas diferentes** são
> linhas distintas. Sem a conta, colidiriam. Com zero contas em uso é irrelevante — mas é a
> pergunta que a EY faria, e a resposta é essa.

**Falta confirmar** (só o Paulo pode — é o banco da VM antiga, e a regra de ouro nº 1 proíbe tocar
produção sem autorização nesta conversa):

```sql
SELECT COUNT(*) FROM ati_acomp_conta_bancaria;
SELECT COUNT(*), MIN(competencia), MAX(competencia) FROM ati_acomp_lancamento;
SELECT COUNT(*), MIN(dt_lancamento), MAX(dt_lancamento) FROM ati_acomp_conta_bancaria_extrato;
```

Se o `MAX(competencia)` parar em 2023, está provado que o fluxo morreu e nunca voltou.

> **Nota**: a "coluna de conta bancária em `atividade`" que o Paulo mencionou **não existe** no
> schema novo — conferidos os 16 campos. Se estava no antigo, já não veio.

---

### 2 · Guaicuy: 4 planos, e a região sai de `atividade` e vai para `plano`

#### A premissa da decisão de 18/08 caiu

O `cadastrar_atis_2025_2027.py` registra:

> *"Guaicuy — Decisão do Paulo: 2 planos com o valor global, **não 4 por região**. Os PDFs de R4 e
> R5 trazem o mesmo total, então **não há como separar por região a partir deles**."*

A decisão não foi preferência — foi **falta de dado**. Em 14/09 o Paulo confirmou: **o Termo tem
valor contratado separado por região.** A premissa caiu, e é a condição para revisitar.

#### Por que hoje o modelo não consegue representar o contrato

`plano.valor_contratado` é um número só (Anexo I.1 = R$ 23.795.228,50 para R4+R5). A tela de
Conferência compara a soma do orçamento contra esse número — então ela **só sabe checar R4+R5
juntas**. Se R4 estiver R$ 500 mil acima e R5 R$ 500 mil abaixo, a conferência diz **"bate"**. E
está errada.

Isso não é inconveniência de preenchimento: é o modelo não conseguindo expressar o contrato.

#### O retrabalho, medido — NÃO é 2×

Só **4 das 13 tabelas** têm `plano` direto. As outras 9 chegam via `atividade`, e cada atividade
pertence a um plano só — então não multiplicam.

| tabela | multiplicador |
|---|---|
| `orcamento_rubrica` | **até 2×** — chaveada por `(plano, ano, mes, nivel_3)` |
| `rateio_planejado` | **até 2×** — quem atua nas duas regiões vira 2 linhas |
| `meta` | 1× se as metas já são por região; 2× se a mesma vale para as duas |
| `atividade` | **1×** — cada atividade vai para um plano só |
| as outras 9 | **1×** |

E o contra-argumento à preocupação com o trabalho do Guaicuy: se R4 e R5 têm valores separados no
Termo, então **hoje eles já calculam os dois e somam** para preencher uma linha. Separar **remove**
a etapa de somar. Dobram as linhas, não o raciocínio.

#### ⚖️ A modelagem: MOVER a região, não duplicar

O Paulo propôs acrescentar `regiao` a `plano` **e manter** em `atividade`, usando o plano para
pré-preencher o campo no portal. **Recomendo diferente: mover.**

**Se todo plano pertence a uma região** (que é o que a separação do Guaicuy estabelece), então
`atividade.regiao` passa a ser **derivável** de `atividade.plano.regiao`. Duas colunas guardando o
mesmo fato é exatamente o que a auditoria de 25/08 removeu (`indica_gestao` duplicava
`classificacao_atividade`).

E é pior que redundante: **pode discordar de si mesmo.** Uma atividade no plano de R4 com
`regiao = R5` seria aceita pelo banco, e ninguém pegaria. Aí *"quanto custou a R5"* passa a ter
duas respostas, dependendo de contar por plano ou por região da atividade.

**O ganho de tirar:**

| | |
|---|---|
| NACAB, IBGP, ADAI | têm **uma região só**. Para elas o campo tem uma única resposta possível, digitada linha a linha. **Desaparece** |
| Guaicuy | escolhe a região **uma vez**, ao escolher o plano — não em cada atividade |
| O portal | o problema de pré-preencher **deixa de existir**, em vez de ser automatizado |
| A Conferência | passa a checar cada região contra o contrato dela |

> **A melhor forma de um campo se preencher sozinho corretamente é não existir.**

**O que pesa contra, honestamente:**

1. **Atividade que sirva às duas regiões** teria de ser desdobrada em duas — mas é a mesma regra
   que já vale para "uma atividade, uma meta". Coerente com o desenho existente.
2. **Granularidade abaixo da atividade** (uma reunião que aconteceu noutra região) **não se perde**:
   `espaco_participativo` tem `regiao` própria.
3. **Contrato futuro com um plano cobrindo várias regiões** não caberia. Se acontecer, é mudança de
   schema motivada por mudança de contrato — legítima.

#### Falta ter em mãos

Os **valores contratados por região** do Termo. E vale conferir se somam o que está hoje:
R4 + R5 = R$ 23.795.228,50 (Anexo I.1) e R$ 15.065.000,00 (Participação Informada).

---

### 3 · Remover `indica_rateio_padrao` de `timesheet` — ✅ aprovado pelo Paulo em 14/09

**Ninguém lê.** No sistema **antigo** a coluna aparece em **exatamente um lugar**: a definição do
modelo. Nenhum relatório, nenhuma exportação, nenhum filtro. Foi criada e nunca consumida. No
sistema novo, todas as referências existem *porque ela existe* — o filtro do admin, a coluna do
formulário, a linha na documentação que vai para a ATI.

**E ela descreve um estado que o schema não permite.** O dicionário diz: *"Marca que as horas
seguem o rateio padrão **em vez de apontamento individual**"*. Mas **`timesheet.atividade` é
NOT NULL** — toda linha obriga a nomear uma atividade. As horas estão *sempre* apontadas
individualmente. A coluna afirma um estado impossível na tabela onde vive.

**E o default é 0**, e o script real do Guaicuy não preenche a coluna: na prática é sempre 0.

O raciocínio do Paulo — *"se todo funcionário é rateado, e mesmo os que não são eu lanço 100% na
tabela de rateio"* — é exato: `rateio_planejado` descreve o rateio por completo. Mesmo caso do
`indica_gestao` e do `indica_cancelado`, removidos em 25/08.

---

### O que precisa acontecer, e em que ordem

| # | | de quem |
|---|---|---|
| 1 | Rodar as 3 consultas no banco antigo (fecha o `conta_bancaria` com prova) | Paulo |
| 2 | Obter os valores contratados por região do Termo do Guaicuy | Paulo / Guaicuy |
| 3 | Implementar as 3 numa **migration só** | eu, com o aval |
| 4 | **Regerar os 4 pacotes** das ATIs + script de ajuste para a NACAB (já restaurou) | eu |
| 5 | Reler os `.docx` antes de enviar | Paulo — é o item do checklist que só ele faz |

---

## 📅 11/09/2026 — DIA DE SUBIR PARA USO REAL

**Decidido pelo Paulo em 10/09.** O sistema já está tecnicamente no ar desde 10/09; **amanhã ele
passa a ser usado**, o que muda o que "produção" significa na prática.

### Antes de liberar, o que ainda falta

| # | o quê | quem |
|---|---|---|
| 1 | **`commit` + `push` + `git pull` na VM** — as melhorias de template de 10/09 estão só na máquina do Paulo. Enquanto não subirem, o portal em produção continua mostrando `ambiente de desenvolvimento` e o `C` no lugar da marca | Paulo |
| 2 | **Cadastrar as contas bancárias.** Não existe **nenhuma** `conta_bancaria` — sem isso nenhuma ATI consegue enviar lançamento | CAMF, pelo admin |
| 3 | **Conta de portal da ADAI**, e trocar `demo.ibgp`/`demo.guaicuy` por contas nominais | Paulo, pelo admin |
| 4 | **6 atualizações do Ubuntu** pendentes na VM | Paulo |

> 🟡 **Risco aceito e registrado**: 8 contas com a senha padrão, `paulo` e `admin` entre elas
> (superusuário). Decisão do Paulo em 08/09: trocar depois, pelo Django admin. Com o sistema em uso
> real a partir de amanhã, isto sobe de prioridade — ver
> [`quem-ve-o-que-permissoes.md`](reuniões/03-09/quem-ve-o-que-permissoes.md).

### 🛡️ Injeção de SQL — auditado em 10/09/2026, véspera da subida

**Resposta: sim, o sistema está protegido.** E não por confiança no ORM: foi testado com ataque.

**Por que a pergunta é séria aqui**: este sistema tem uma superfície incomum — ele **aceita upload
de script SQL** das ATIs. É a única porta por onde texto SQL entra, e é onde a injeção seria real.

**O que a auditoria verificou:**

| camada | achado |
|---|---|
| **SQL cru no código web** | **nenhum.** Não há `cursor.execute`, `.raw()`, `.extra()` nem `RawSQL` em `portal/`. Todos os `cursor()` do projeto estão em comandos de `manage.py` e em migrations, que só rodam por linha de comando |
| **O texto SQL enviado** | **nunca é executado.** `portal/seguranca.py` extrai os valores literais dos `INSERT` com parser conservador e grava pelo ORM (`Model(**kwargs)` + `full_clean()` + `save()`) |
| **Nome de coluna do arquivo** | é procurado num mapa construído do próprio model. Desconhecido → recusado. A chave do kwarg vem de `campo.attname` — **nunca da string do arquivo** |
| **A grade (colar-do-Excel)** | segura por construção, não por validação: `{c.attname: post.get(f'c-{i}-{c.attname}') for c in colunas}` **itera as colunas do model** e procura no POST. Campo extra no POST nunca é lido |

**O teste de ataque — 14 payloads:**

`INSERT` emendado com `DROP` · `DROP` escondido em comentário · `UPDATE` · `DELETE` ·
fechar a string e emendar comando · subconsulta no valor · `UNION` para ler `auth_user` ·
expressão embutida na lista de colunas · coluna inexistente · `LOAD_FILE('/etc/passwd')` ·
`INTO OUTFILE` · `information_schema` · escrever direto em `auth_user` · empilhar
`TRUNCATE` + `GRANT`.

**Resultado: 13 bloqueados no parser; o 14º (coluna inexistente) bloqueado na camada do ORM**
(`coluna "is_superuser" não existe nesta tabela`). Banco intacto: 90 tabelas, 30 usuários, 4.688
relatos, antes e depois.

E o teste complementar: o valor `1' OR '1'='1` foi gravado **como texto literal**, byte por byte,
na coluna `descricao` — não interpretado. (Gravado dentro de transação desfeita; nada permaneceu.)

> **O que a auditoria NÃO cobre**, para não haver leitura otimista: ela trata de injeção de SQL.
> Os riscos aceitos por decisão continuam de pé — sem limite de tentativas de senha (03/09) e
> Django parado na 5.1.7 (03/09).
>
> Reproduzir: os scripts estão no scratchpad da sessão de 10/09 (`testa_injecao.py` e
> `testa_injecao2.py`). Vale rerodar depois de qualquer mudança em `portal/seguranca.py` ou
> `portal/importador.py`.

---

## ✅ 10/09/2026 — O SISTEMA ESTÁ NO AR

**https://monitoramento2025.camf.org.br** — VM `monitoramento-ati-2025`, zona `us-east1-c`,
IP fixo `34.24.223.86`, projeto `monitoramento-453421`.

Feito no deploy de 08–10/09: VM, MySQL 8 fechado para a rede, código, `.env`, 90 tabelas, carga da
CAMF (30 tabelas / 7.664 linhas), grupos CAMF e ATI, gunicorn no systemd, nginx com estáticos,
subdomínio no cPanel da hosting.com, certificado Let's Encrypt com renovação automática, HSTS.

Testado: o sistema **volta sozinho** depois de desligar e ligar a VM.

### ✅ Backup: duas camadas rodando, e a restauração testada

| | |
|---|---|
| **Snapshot diário do disco** | 6h, retenção 30 dias. Pega a máquina inteira |
| **`mysqldump` diário para o bucket** | 3h15, `gs://camf-backup-monitoramento-2025`, 14 dias no disco local |

**A restauração foi testada de ponta a ponta** em 10/09: o `.sql.gz` foi restaurado num banco
descartável e devolveu **90 tabelas · 30 usuários · 4.688 relatos · 2.694 CBOs** — idêntico ao
banco de verdade. Backup que nunca foi restaurado não é backup; este foi.

> **O susto do "dump truncado" não existia.** Eu escrevi um tamanho de exemplo (1,1 MB) numa
> mensagem, ele foi colado de volta no terminal como se fosse saída de comando, e eu calibrei uma
> trava de tamanho mínimo nesse número inventado — que então passou a barrar backup bom. O tamanho
> correto é ~165 KB, e a prova é que o dump com o aviso de `PROCESS` e o dump com
> `--no-tablespaces` têm **165.742 bytes exatos** os dois. A trava hoje verifica **conteúdo**
> (conta as tabelas contra o banco vivo), não tamanho.

---

## 🎨 Telas do portal — decidido em 10/09/2026, em andamento

### ⚖️ As decisões, tomadas

| | |
|---|---|
| **Tailwind / DaisyUI / Preline** | ❌ **não entram.** Ver o raciocínio abaixo |
| **Componentes** | escritos à mão no `style.css` que já existe, com os tokens dele |
| **HTMX + Alpine.js** | ✅ sim, **self-hosted** em `portal/static/portal/` — são dois arquivos `.js`, sem build |
| **A marca** | "CAMF" por extenso. Não há logo em arquivo |

**Por que sem Tailwind:** o DaisyUI existe para resolver a poluição de classes que o *Tailwind*
cria (`class="bg-blue-500 hover:bg-blue-700 text-white font-bold py-2 px-4 rounded"`). Este
projeto não tem essa dor — ele não usa Tailwind. Adotar Tailwind para depois adotar DaisyUI para
consertar o Tailwind seria dar duas voltas para chegar em `class="btn btn-primary"`, que o
`style.css` **já tem**. E o custo era real: Node na máquina do Paulo (não estava instalado) e uma
etapa de build antes de cada commit, num deploy que hoje não tem build nenhum.

**O HTMX e o Alpine são independentes dessa decisão** — não precisam de ferramenta, e são eles que
dão a fluidez de aplicação moderna que o Paulo quer.

### ✅ Feito em 10/09

**A faixa de "ambiente de desenvolvimento" saiu de produção.** Estava chumbada em `login.html:10`
e `_base_app.html:10`, dizendo à ATI que o sistema era ambiente de teste. Virou condicional a
`DEBUG` — ainda serve em desenvolvimento, agora que existe produção de verdade para confundir.
Testado nas duas direções, nas 7 telas.

> Não usei o `django.template.context_processors.debug`: ele só define `debug` quando o IP está em
> `INTERNAL_IPS`, que este projeto não configura — seria sempre falso, até em desenvolvimento. A
> variável `ambiente_dev` vem do `portal/context_processors.py`.

**O placeholder `C` saiu.** Na sidebar o quadradinho era redundante com o texto ao lado (que já
diz CAMF) e foi removido; no login virou assinatura tipográfica. O `.brand-mark` saiu do CSS.

**🔴 A navegação em celular voltou a existir.** Este era o defeito mais grave da interface, e não
estava no plano original:

```css
@media (max-width: 760px) { .sidebar { display: none; } }
```

A sidebar guarda os **7 links** do portal, e não havia botão de menu em lugar nenhum. Quem abria o
portal no celular logava, caía no painel e **não conseguia ir para nenhuma outra tela** — só
digitando URL na mão.

Agora a sidebar vira gaveta, com botão na topbar e véu para fechar tocando fora. **Em CSS puro, de
propósito**: navegação é o elemento mais crítico da interface, e fazê-la depender de JS ter
carregado troca um bug por uma fragilidade. O checkbox é escondido por CSS e não por `hidden`,
para continuar acessível por teclado e leitor de tela.

### 🔧 Correções ao diagnóstico que eu mesmo havia escrito aqui

Registrado porque errei três vezes lendo `grep` cru em vez de medir:

| eu havia escrito | o que a auditoria mostrou |
|---|---|
| "as 16 telas não compartilham vocabulário de componente" | **falso.** Existe: `btn`, `panel`, `pill`, `field`, `stat-card`, `table-wrap`, `tab-bar`, `page-head`, `form-actions` |
| "classes usadas sem estilo nenhum" | **96 das 100** classes usadas têm regra. As 4 restantes são ganchos de JS/form (`.gnum`, `.grade-form`) ou detalhe (`.gcol-aviso`, `.form-section-title`) |
| "números precisam de formato brasileiro" | **já estão certos.** `LANGUAGE_CODE='pt-br'` resolve; testado: `7.496.024,58` |

O `style.css` tem 311 linhas, sistema de tokens completo e **modo escuro funcionando**. A paleta é
boa. O problema não era o CSS.

### ▶️ O que falta

**Precisa de você:** dizer **quais telas** e **o que nelas** está ruim. As três hipóteses que eu
levantei de fora caíram na medição; o que sobra é aparência, e eu não vejo a renderização. Abrir
uma tela e apontar ("esta tabela fica ilegível", "este formulário é confuso") vale mais que
qualquer auditoria que eu faça no código.

**Independente disso, três coisas com valor claro:**

1. **HTMX + Alpine self-hosted.** Baixar os dois para `portal/static/portal/` e usar onde ganham:
   - `crud_confirmar_exclusao.html` (19 linhas) é uma **página inteira** para uma pergunta de
     sim/não. Devia ser um modal — é o caso do Alpine.
   - Filtros de `atividades`, `orcamento`, `acompanhamento`, `rh` recarregando a página inteira
     para trocar um filtro — é o caso do HTMX.
   - `upload.html`: progresso e resultado sem sair da tela.
2. **Os ícones SVG inline do `_base_app.html`** saírem para `{% include %}`. Hoje cada um é uma
   linha de ~400 caracteres no meio da navegação, e isso é o que faz o template ser difícil de
   ler e de mexer.
3. **Estado vazio com texto útil** ("nenhuma meta cadastrada — comece por aqui") em vez de tabela
   vazia. O `.empty-row` existe e é usado 7 vezes; o que falta é o texto ajudar.

**Depois, e só com teste antes:**

4. **A grade por HTMX**, salvando linha a linha. O ganho é medido: o `settings.py` registra
   **34.400 campos num único POST** (`funcionario_custo`, 43 colunas × 800 linhas), que é a razão
   de o `DATA_UPLOAD_MAX_NUMBER_FIELDS` ter ido a 50.000.
   > 🔴 **O `grade.js` implementa o colar-do-Excel, o único ponto do sistema sem teste
   > automatizado.** Antes de mexer nele precisa existir um teste que cole um bloco de células e
   > confira o que foi gravado — senão a gente troca aparência por perda silenciosa de dado.

### Higiene, achada no caminho

- `THOUSAND_SEPARATOR=('.',)` no `settings.py` — a vírgula sobrando fez virar **tupla** em vez de
  string. Está **inerte** (a localização pt-BR tem precedência), mas é um caractere para consertar.
- Cinco classes definidas no CSS e usadas em lugar nenhum: `.col-texto`, `.erro`, `.errorlist`,
  `.is-warn`, `.select-tabela`.

### Outras pendências do sistema

1. **Senhas** — 8 contas com a senha padrão, incluindo `paulo` e `admin` (superusuário). Decisão do
   Paulo em 08/09: trocar depois, pelo Django admin. Ver
   [`quem-ve-o-que-permissoes.md`](reuniões/03-09/quem-ve-o-que-permissoes.md).
2. **Cadastrar as contas bancárias** — não existe nenhuma, e sem elas nenhuma ATI envia lançamento.
3. **Conta de portal da ADAI**, e trocar `demo.ibgp` / `demo.guaicuy` por contas nominais.
4. **Commitar a correção do `exemplo_orc_modelo.sql`** (04/09) e dar `git pull` na VM.
5. **Checklist de aceite** — 14 itens em
   [`deploy-vm-nova.md`](historico/monitoramento-ati-2025-2027/explicação/deploy-vm-nova.md);
   os itens 10 (reinício), 8 (HTTPS) e 9 (estáticos) já passaram no deploy.
6. **Governança do domínio** — o `camf.org.br` está no cPanel de uma conta de terceiro, e o
   contato do registrante é `max@camf.org.br`, de quem já saiu da CAMF.

---

# Demandas — painel geral

> **Este é o painel do que está ABERTO agora**, no nível do workspace inteiro. Ele aponta para
> baixo: o detalhe de cada item vive no `demandas.md` do projeto correspondente, que continua
> sendo a fonte da verdade técnica.
>
> Leia [`CLAUDE.md`](CLAUDE.md) primeiro se você é uma sessão nova.
>
> **Só entra aqui o que está ABERTO.** Tudo que foi executado sai deste arquivo — o registro
> completo até 19/08 ficou em [`demandas-historico-ate-19-08.md`](demandas-historico-ate-19-08.md)
> e no log datado de `historico/monitoramento-ati-2025-2027/demandas.md`.
>
> **Atualizado**: 2026-08-31

---

## 🔔 LEMBRETE OBRIGATÓRIO — antes de enviar qualquer coisa às ATIs

**Se o Paulo disser que vai enviar arquivos para uma ATI, ou pedir para gerá-los, LEMBRE-O de LER
o dump e os documentos antes de mandar.** Não é formalidade:

- O `.docx` é o único entregável **feito para ser lido por fora** — e já aconteceu de o gerador
  escrever de dentro para fora, contando história interna da CAMF que a ATI não precisa saber. As
  correções que o Paulo fez à mão em 17/08 estão em
  [`reuniões/17-08/licoes-docx.md`](reuniões/17-08/licoes-docx.md).
- O **bloco de ID** vai impresso no documento. IBGP e ADAI nunca receberam nada — se o bloco
  estiver errado, a ATI monta o script inteiro na faixa errada.
- O dump leva o **cadastro base daquela ATI**. Os ids de plano precisam bater com o que ela vai
  referenciar.

Checklist mínimo, a ser lembrado toda vez:

1. **Abrir o `.docx` e ler** — não só gerar.
2. Conferir o bloco de ID impresso: **ADAI 1 · NACAB 2 · Guaicuy 4 · IBGP 5**.
3. Conferir os ids de plano do documento contra o banco.
4. Conferir que o `exemplo_orc.sql` da pasta usa o bloco daquela ATI.

---

## ▶️ Retomar aqui (31/08) — CUSTO APROVADO, O DEPLOY DESTRAVOU

O projeto está em <https://github.com/paulolima-camf/monitoramento-ati-2025-2027> (privado), na
`main`, em dia com o `origin`. Último commit: `c4f2e28` (25/08).

> 🎯 **O custo da VM foi APROVADO em 31/08.** O deploy deixa de estar bloqueado e passa a ser a
> frente ativa. Nada do ciclo 2025-2027 está no ar ainda; a produção de hoje é o **banco antigo**,
> na VM antiga, que **não será atualizada**.

**Decidido em 21/08: VM NOVA no Google Cloud.** O Render caiu por não ter MySQL gerenciado, e VM
separada (em vez de dividir a atual) por isolamento — o sistema antigo roda como root e aquela
máquina não será atualizada.

| # | O que falta | De quem depende |
|---|---|---|
| 0 | ✅ **Arquivos enviados protegidos** — feito em 03/09. View autenticada + `X-Accel-Redirect`; a ATI não baixa o de outra, nem o de domínio da CAMF. Ver [`revisao-seguranca-antes-do-deploy.md`](reuniões/03-09/revisao-seguranca-antes-do-deploy.md) | — |
| 1 | 🔴 **Proteger a VM ANTIGA contra perda** — hoje ela não tem backup nenhum, o disco está marcado para ser apagado junto com a instância e não há proteção contra exclusão. Passo a passo em [`reuniões/31-08/backup-vm-antiga-passo-a-passo.md`](reuniões/31-08/backup-vm-antiga-passo-a-passo.md). **Minutos, custo desprezível, e é o único risco de perda irreversível hoje** | Você |
| 2 | **Executar o deploy na VM nova** — procedimento em [`deploy-vm-nova.md`](historico/monitoramento-ati-2025-2027/explicação/deploy-vm-nova.md), 12 passos do `gcloud create` ao backup testado. **Destravado desde 31/08.** Falta decidir o subdomínio (item 3) antes do passo 9 | Você + eu |
| 3 | **Criar o subdomínio da VM nova** — decidido em 03/09: subdomínio NOVO, sem tocar no `monitoramentoati` da VM antiga. Custo zero. Passo a passo em [`dominio-da-vm-nova-passo-a-passo.md`](reuniões/03-09/dominio-da-vm-nova-passo-a-passo.md) — reservar o IP fixo, criar o registro A no cPanel da A2 Hosting, e só então o certbot | Você |
| 4 | **Definir quem faz o patch do SO** da VM nova. É o maior risco da escolha por VM. Se ficar "para quando der", não é feito | Você + gestão |
| 5 | **Cadastrar as contas bancárias** — não existe nenhuma `conta_bancaria`, e sem ela nenhuma ATI envia lançamento. Cadastro da CAMF, pelo admin | Você |
| 6 | **Contas de portal** — `demo.ibgp` e `demo.guaicuy` criadas em 04/09 para as reuniões (grupo ATI + vínculo, escopo testado). **Falta a ADAI**, e falta trocar as `demo.*` pelas nominais depois das reuniões. Como fazer: [`quem-ve-o-que-permissoes.md`](reuniões/03-09/quem-ve-o-que-permissoes.md) | Você, pelo admin |
| 6b | 🔴 **Trocar a senha de `paulo` e `admin`** — os dois são SUPERUSUÁRIO e estão com a senha padrão `Camf@2026!`. Sem limite de tentativa (decisão sua) e com o endereço descobrível pelo log público de certificados, a senha é a única barreira. `python manage.py changepassword paulo` | Você |
| 7 | **Enviar as 4 pastas às ATIs** — pacotes prontos e conferidos desde 25/08. ⚠️ passar pelo checklist do lembrete acima. **Delegado a outra pessoa, já cobrada (31/08)** | Outra pessoa |
| 8 | **Perguntar à Josi**: `classificacao_atividade` e `classificacao_rh` são o mesmo eixo? Se forem, vale unificar os catálogos. Ver [a auditoria](historico/monitoramento-ati-2025-2027/explicação/auditoria-campos-redundantes.md) | Você + Josi |
| 9 | **Testar o colar-do-Excel no navegador** | Depois do deploy |
| 10 | **NACAB adiciona `codigo_atividade`** — destrava as 390 linhas paradas | NACAB |
| 11 | **NACAB preenche os 8 `.xlsx` de orçamento** — em `~/Documents/dumps/NACAB/NACAB_exemplos/`. Quando voltarem preenchidos, subir **na ordem numerada** | NACAB |

### O que foi feito em 25/08 e não estava registrado aqui

Nove commits. O painel tinha parado antes de seis deles.

| | |
|---|---|
| **Auditoria dos 19 booleanos do schema** | [`auditoria-campos-redundantes.md`](historico/monitoramento-ati-2025-2027/explicação/auditoria-campos-redundantes.md). Quatro achados; três corrigidos, um mantido de propósito |
| **`indica_gestao` removido** | duplicava `classificacao_atividade` e podia contradizê-la |
| **`classificacao_indicador` virou catálogo** | era `IntegerField` com o significado só num comentário de banco, duplicado em duas tabelas |
| **`indica_cancelado` virou `situacao_evento`** | o booleano se chamava "Cancelada / Arquivada" — dois estados num campo só |
| **`classificacao_atividade` ganhou "Apoio e fim" e "Apoio e Gestão"** | veio da conversa com a NACAB: `MF00` é "Apoio e fim", valor que só existia no catálogo de RH |
| **`indica_ausencia_produto`/`_indicador` mantidos, com trava** | "declaro que não gera produto" ≠ "ainda não preenchi"; `clean()` impede a contradição |
| **Id fora do bloco passou a ser recusado no envio** | escrever `19` na coluna `id` era aceito e nascia fora do bloco da ATI, em silêncio |
| **Gate do espaço participativo ficou preciso** | só barra código ambíguo que a planilha realmente usa — repetir `MF00`/`MG00` entre planos é normal |
| **`COMMENT` interno saiu do dump das ATIs** | 13 por arquivo, com número de decisão, data de reunião e a lista das quatro assessorias |
| **Pacotes das 4 ATIs regerados** | e a NACAB ganhou script de ajuste + documento com os dois caminhos (ajustar ou restaurar limpo) |
| **Uma pasta por ATI** | `~/Documents/dumps/<ATI>/`, com `<ATI>_exemplos/` dentro. Registrado no README |

### 🔑 Contas de portal criadas em 21/08

Para a demonstração ao vivo com a NACAB:

| Usuário | Instituição | Senha inicial |
|---|---|---|
| `rodrigo.nacab` | NACAB | `Camf@2026!` |
| `sarah.nacab` | NACAB | `Camf@2026!` |

Ambas no grupo **ATI** e vinculadas em `usuario_instituicao`. Testado: login pela tela, escopo
correto (veem NACAB, não veem as outras).

> ⚠️ **Trocar essa senha** antes de uso real — é a senha padrão da equipe, e agora está em duas
> contas de ATI.
>
> **Guaicuy, IBGP e ADAI não têm conta.** Três passos no admin, por pessoa: criar o usuário
> (`is_staff` **não** é necessário — o portal tem login próprio), pôr no grupo `ATI`, e vincular em
> *Usuário ↔ Instituição*. É o vínculo que define o que a pessoa enxerga.

---

## 📁 Onde está cada coisa

| O quê | Caminho |
|---|---|
| **Entregáveis das 4 ATIs** | `~/Documents/dumps/{NACAB,GUAICUY,IBGP,ADAI}/` — dump, PDF, DOCX, `exemplo_orc.sql` |
| **Script de ajuste cnpj/cep** | `~/Documents/dumps/NACAB/ajuste_2026-08_cnpj_cep_texto.sql` — já enviado |
| **Modelos de orçamento da NACAB** | `~/Documents/dumps/NACAB/NACAB_exemplos/` — 8 `.xlsx` + `COMO_PREENCHER.md`. Uma pasta por ATI desde 25/08 |
| **Diagramas** | `~/Documents/dumps/NACAB/` — `.drawio` (resumo e colunas) e `.md` em Mermaid |
| **Material da reunião de 21/08** | [`reuniões/21-08/explicacao.md`](reuniões/21-08/explicacao.md) e [`email-orcamento-vm.md`](reuniões/21-08/email-orcamento-vm.md) |
| **Credenciais do banco local** | [`CLAUDE.md`](CLAUDE.md), seção "Credenciais" · fonte da verdade é o `.env` do projeto |
| **Repositório** | <https://github.com/paulolima-camf/monitoramento-ati-2025-2027> |

### Comandos que geram esses arquivos

```
gerar_dump_ati          --ati NOME --saida PASTA
gerar_pdf_ati           --ati NOME --bloco-id N --saida PASTA
gerar_docx_ati          --ati NOME --bloco-id N --saida PASTA
gerar_exemplo_orc_ati   --ati NOME --saida PASTA
gerar_exemplos_orcamento --ati NOME --saida PASTA      # os 8 .xlsx
gerar_diagrama_drawio   --saida PASTA [--modo colunas]
gerar_diagrama_er       --saida PASTA [--escopo orc|acomp|tudo]
importar_camf_do_antigo [--dry-run]
```

Todos servem às quatro ATIs trocando o `--ati`: bloco, planos e regiões saem do banco.

---

### 📅 Reunião com a NACAB — 21/08, 11h (Rodrigo)

Material em [`reuniões/21-08/explicacao.md`](reuniões/21-08/explicacao.md): o banco explicado do
zero, o que mudou desde 17/08, roteiro de 30 min e as perguntas a levar. O assunto principal é a
coluna `codigo_atividade`.

**Depois da reunião**: a transcrição vira um `demandas.md` novo com o que foi decidido, e daí
partimos para o deploy.

### 📦 Modelos de orçamento entregues à NACAB (21/08)

Pedido deles na reunião. Em `~/Documents/dumps/NACAB/NACAB_exemplos/`: `.xlsx` numerados na ordem de
carga, mais o `COMO_PREENCHER.md`. Gerados por
`manage.py gerar_exemplos_orcamento --ati NACAB --saida ...` — serve para as outras três ATIs
trocando o `--ati`.

São **8 arquivos**, todos de `ati_orc`: os 4 do orçamento do plano (meta, atividade, orçamento por
rubrica, orçamento por atividade) e os 4 do RH planejado (funcionário, custo, rateio,
planejamento). Numerados na ordem de carga.

> ⚠️ **Quando voltarem preenchidos**, subir **na ordem numerada**: cada um depende do anterior. Os
> ids têm que estar no **bloco 2** (2.000.001–2.999.999) — o importador aceita `id` vindo do
> arquivo, e é assim que o dado não cai em auto-increment.

#### Três bugs que o teste de ponta a ponta pegou (21/08)

Gerar o arquivo não bastava: subi os 8 pelo portal, como a ATI faria. Três falharam, e os três
teriam falhado na mão deles.

| # | O que acontecia | Correção |
|---|---|---|
| 1 | A nota *"estas linhas são exemplo"* que eu tinha posto na aba `dados` era lida como **registro** — o importador lê toda linha preenchida. Dava `"id" inválido` | Aviso movido para a aba de instruções, e o texto agora explica que nada pode ficar solto ali |
| 2 | Os três `indica_*` de `atividade` saíam vazios, e são booleanos que não aceitam nulo | Vão explícitos como `0` |
| 3 | `funcionario_custo` tem ~30 campos de folha obrigatórios que ficavam em branco | Numérico obrigatório sem valor no exemplo entra como `0.00`/`0` automaticamente |

> **A lição, para a próxima ATI:** modelo de planilha só está pronto depois de ser **subido pelo
> caminho real**. Os três problemas são invisíveis olhando o arquivo — só aparecem no import.

---

## ✅ Bug 1 — os exemplos do PORTAL não voltavam a subir · CORRIGIDO EM 24/08

**Encontrado em 21/08, ao investigar se os mesmos problemas dos modelos da NACAB existiam no
portal. Existiam, e em escala maior.**

Teste: baixar o exemplo `.xlsx` de cada tabela pelo próprio portal e subir de volta, que é
exatamente o que uma ATI faria. **9 das 13 falhavam.**

```
OK     meta, orcamento_rubrica, fornecedor, funcionario
FALHA  atividade, orcamento_atividade, funcionario_custo, rateio_planejado,
       planejamento_atividade, funcionario_cargo, funcionario_pagamento,
       timesheet, lancamento
```

São dois defeitos distintos:

**(a) As FKs apontam para ids que não existem.** O exemplo usa `9000001` como valor de
`meta_id`, `funcionario_id`, `atividade_id` — um número ilustrativo do bloco 9, que não existe em
banco nenhum. Erro: *"meta (id=9000001) não existe ou não é da sua instituição"*. Falha alto, o
que é chato mas seguro.

**(b) Não existe coluna `id`.** Este é o grave, porque falha **em silêncio**: sem `id` no arquivo,
o banco atribui por auto-increment, e numa base nova isso começa em 1 — **fora do bloco de milhão
da ATI**. O dado entra sem erro nenhum e vai para a faixa errada.

### O que foi feito (24/08)

Tudo em [`exemplos.py`](monitoramento-ati-2025-2027/portal/exemplos.py):

- **`id` virou a primeira coluna** dos três formatos (CSV, XLSX e SQL), com o **próximo id livre**
  do bloco da ATI — não o começo fixo do bloco. Quem baixa depois de já ter carregado dado não
  recebe "id duplicado".
- **FK deixou de ser número inventado.** Resolve contra o banco, nesta ordem: registro da própria
  ATI (pela mesma regra de escopo que o formulário usa), catálogo da CAMF, e só então o bloco —
  e nesse último caso o número é justamente o que ela vai usar quando criar o pai.
- **Aviso novo na tela de envio**: quando uma FK obrigatória não tem nenhuma opção disponível para
  a ATI, a tela diz isso *antes*, em vez de deixar a pessoa descobrir pelo erro de validação.

**Verificado pelo caminho real, que era o que faltava:** as 13 planilhas baixadas e reenviadas
pelo importador, na ordem de carga, dentro de uma transação desfeita — **12 de 13 gravam** com id
no bloco 2. A 13ª é `lancamento`, e não é defeito de código: não existe `conta_bancaria`
cadastrada (item 7 da tabela lá em cima). Pelo navegador, logado como `rodrigo.nacab`, as 13 telas
de envio e os 39 downloads respondem 200. Os 8 `.xlsx` da pasta `NACAB_exemplos` também sobem,
8 de 8, com as duas linhas de exemplo cada.

---

## ✅ Bug 2 — o dump levava o `AUTO_INCREMENT` do banco local · CORRIGIDO EM 24/08

**Encontrado em 21/08. Afetava os arquivos já gerados, e eles ainda não tinham sido enviados a
IBGP e ADAI — deu tempo.**

O `mysqldump` inclui o contador de auto-increment de cada tabela no `CREATE TABLE`. Como o dump é
gerado a partir do banco local — onde eu rodei testes —, esses contadores vão junto: são **61
ocorrências** por arquivo.

O problema não é o contador em si, é **de quem ele é**:

| Dump | `AUTO_INCREMENT` em `ati_orc_meta` | Bloco da ATI |
|---|---|---|
| ADAI | 2000011 | **1** ❌ |
| IBGP | 2000010 | **5** ❌ |
| Guaicuy | 2000010 | **4** ❌ |

Todos carregam contador na faixa **2**, que é da NACAB — resíduo dos meus testes. Se qualquer uma
dessas três deixar o banco escolher um id, ele nasce **dentro do bloco da NACAB**. É precisamente
a colisão que o esquema de blocos existe para impedir.

### O que foi feito (24/08)

`re.subn(r" AUTO_INCREMENT=\d+", "", ...)` no pós-processamento do `gerar_dump_ati`, no mesmo
ponto onde já se troca `CREATE TABLE` por `CREATE TABLE IF NOT EXISTS`. A palavra-chave
`AUTO_INCREMENT` da coluna `id` continua onde tem que estar; só o contador saiu.

**Os 4 pacotes foram regerados e conferidos por script**: `0` DROP, `0` `AUTO_INCREMENT=`, e todo
id de exemplo impresso no `.docx` e no `exemplo_orc.sql` dentro do bloco certo. As versões antigas
foram para `_substituidos/` dentro de cada pasta — na hora de enviar não há dois arquivos
parecidos para escolher.

### De quebra: uma única tabela de blocos

A troca IBGP↔ADAI de 18/08 aconteceu porque o mapa de blocos estava escrito à mão em vários
lugares. Agora existe
[`blocos.py`](monitoramento-ati-2025-2027/ati_camf/blocos.py) e mais nenhum: os comandos
que tinham cópia própria importam de lá. E nos geradores de PDF e DOCX o `--bloco-id` **deixou de
ter `2` como padrão** — rodar `--ati IBGP` sem passar o bloco imprimia bloco 2 no documento da
IBGP, que é exatamente o erro de 18/08 esperando para acontecer de novo.

> Sem contador no `CREATE TABLE`, o MySQL começa do 1 — o que continua sendo errado para a ATI,
> mas **erra alto**: o id 1 destoa e é percebido. O contador na faixa de outra ATI erra baixo, e
> ninguém nota.

---

## 🚀 Deploy — procedimento escrito em 25/08, execução aguardando o custo

O passo a passo está em
[`deploy-vm-nova.md`](historico/monitoramento-ati-2025-2027/explicação/deploy-vm-nova.md):
criar a VM (`e2-small`, `us-east1-c`, Ubuntu 24.04), endurecer o SO, MySQL 8 escutando
só em `127.0.0.1`, código com usuário de serviço sem shell, `migrate`, **carga inicial**, grupos e
permissões, gunicorn em socket no systemd, nginx + certbot, backup diário com cópia em bucket, e
um checklist de aceite de 12 itens — incluindo **restaurar um backup de verdade** antes de dizer
que está no ar.

Três coisas que saíram desse trabalho e já estão no código:

| | |
|---|---|
| **`gerar_dump_producao`** | O comando que produz a carga inicial: 28 tabelas, 7.652 linhas — catálogo, cadastro base e o domínio da CAMF (24 funcionários, 9 objetivos, 4.688 relatos), tudo com os **ids originais** e o hash de senha preservado. **Recusa gerar** se houver dado em `ati_orc` ou `ati_acomp`: o planejado e o executado são da ATI |
| **`USAR_HTTPS` no `settings.py`** | Redirecionamento, cookie seguro e HSTS, ligados por variável. Sem isso o site subiria aceitando HTTP puro, e a sessão de quem vê CPF e salário trafegaria em claro. `manage.py check --deploy` com as variáveis de produção sai limpo, com uma ressalva documentada (`X_FRAME_OPTIONS`) |
| **O que fica de fora da carga** | `auth_group`, `auth_permission` e `django_content_type` são criadas pelo `migrate` no destino, com a numeração de lá. Mandar as daqui por cima é como uma pessoa acaba com a permissão de outra |

> ⚠️ **Nunca executar deploy sem confirmação explícita do Paulo na conversa.** O documento é
> preparação, não autorização.

### A decisão, para registro

**Nada do ciclo 2025-2027 está em produção.** Toda menção a "produção" em documento anterior a
19/08 é ao **banco antigo** (`monitoramento-ati`, VM atual do GCP). Essa VM **não será
atualizada** — o projeto novo sobe em ambiente próprio.

> ⚠️ **Nunca executar deploy sem confirmação explícita do Paulo na conversa.**

| | **VM nova no GCP** ✅ escolhida | Render |
|---|---|---|
| **Banco** | MySQL 8 instalado por você — o mesmo que as ATIs usam | ⚠️ **Não tem MySQL gerenciado.** Ou PostgreSQL (muda o dump que as ATIs recebem), ou um MySQL externo |
| **Estático** | `collectstatic` + nginx | `whitenoise` no requirements e no middleware |
| **Falta no código** | nada além do procedimento | `whitenoise` e um `build.sh` com `collectstatic` + `migrate` |

**O ponto que provavelmente decide**: as ATIs recebem dump MySQL e mandam script MySQL. Ir para
PostgreSQL significaria manter dois dialetos — o do sistema e o que a ATI usa.

A comparação completa (segurança, configuração, custo, usabilidade) está na seção
**"Deploy — Render × Google Cloud"** do [`CLAUDE.md`](CLAUDE.md).

### O que já está pronto

- `migrate` do zero **testado**: banco vazio → 77 tabelas, 4 migrations.
- Nenhum segredo no código; sem `SECRET_KEY` o Django recusa subir, explicando o que falta.
- `DEBUG=False` por padrão; `ALLOWED_HOSTS` e `CSRF_TRUSTED_ORIGINS` vindos do ambiente.
- `.env.example` com todas as chaves e `README.md` com o passo a passo.

### ⚠️ Senha da VM antiga

A senha `a%Sj38mH!`, que estava no `settings.py` e foi trocada no banco local em 19/08,
**continua válida na VM antiga** — e vai continuar, porque aquela VM não será atualizada. O
ambiente novo nasce com credencial própria, gerada na hora do deploy.

---

## ✅ Receita: resolvido — usar `indica_dispendio = 0`

Achado da reunião com o Rodrigo (12/08). O banco só comporta lançamento de **despesa**, e a NACAB
precisa **excluir as receitas** antes de mandar o script — receita acontece de verdade:
adiantamento de campo devolvido, empréstimo entre regiões, e o próprio depósito das parcelas.

**A consequência é recorrente**, segundo o Carlos: quase todo mês o comparativo do realizado com o
apurado pela Ernst & Young diverge, e alguém precisa perguntar a que se refere cada diferença.

> **Verificado em 17/08**: `lancamento` **já tem** o booleano `indica_dispendio`, e ele faz parte
> da chave única. Registrar receita como `indica_dispendio = 0` **já é possível hoje, sem mudar
> nada no banco** — é estrutura existente e provavelmente subutilizada.

> ✅ **Confirmado pela Josi em 21/08.** O campo resolve: receita entra como `indica_dispendio = 0`.
> **Nada muda no banco** — a estrutura já existia e estava subutilizada.
>
> O que falta é combinar com as ATIs que passem a mandar a receita assim, em vez de excluí-la do
> script. Está nas perguntas da reunião de 21/08.

---

## Combinados de processo com a NACAB

- **Reunião semanal fixa** (15-30 min) — ✅ **marcada para as 11h**, a partir de 21/08. Manhã e
  não segunda, como o Rodrigo pediu.
- **Reunião com o financeiro da NACAB** — o Rodrigo não tem acesso a dado de orçamento, só
  transmite. Ele vai articular internamente.
- **Envio por pasta no Drive** em vez de e-mail — já existe uma compartilhada; formalizar o uso.
  O Rodrigo levantou que e-mail é inseguro para dado sensível, e tem razão.

Detalhe em [`reuniões/reuniao_nacab_12_08_2026/resultado.md`](reuniões/reuniao_nacab_12_08_2026/resultado.md).

---

## Dívidas técnicas conhecidas

| Item | Descrição | Urgência |
|---|---|---|
| Conexão do DBeaver ao MySQL 8 | Depois de trocar a senha do usuário, o cache do `caching_sha2_password` esvazia e o DBeaver recusa com *"Public Key Retrieval is not allowed"*. Resolve-se com `allowPublicKeyRetrieval=true` nas *Driver properties*. Passo a passo em [`diagrama-er-no-dbeaver.md`](historico/monitoramento-ati-2025-2027/explicação/diagrama-er-no-dbeaver.md) | resolvido, registrado |
| Vazamento de metadado no `list_filter` | A sidebar de filtros do admin ainda lista nomes de plano de outras instituições. Dado não vaza, metadado sim. | Antes de dar login para mais gente além da NACAB |
| Valor "Anexo II" isolado | `ANEXO_CHOICES` não tem valor exato para o eixo "Anexos I.3 e II" do plano Remanescente — usamos `anexo_i3_i4` como aproximação. | Baixa |
| `atividade` guarda `plano` **e** `meta` | Redundância aceita (decisão de 19/08). Nada garante que os dois concordem; a proposta registrada é uma FK composta. Ver `system_design.md`. | Baixa |
| Colar-do-Excel sem teste de navegador | O teste cobre o POST que ele gera, não o evento `paste`. | Junto com o deploy |

---

## Orçamento das outras 3 ATIs — quem preenche é a ATI

**Decisão do Paulo, 18/08**: preencher o orçamento é **responsabilidade da ATI**, não da CAMF.
Guaicuy, IBGP e ADAI recebem o dump com o cadastro base e preenchem pelo portal ou por script, a
partir do `exemplo_orc.sql` da pasta delas.

> A NACAB é a exceção histórica — o `ati_orc` dela foi populado pela CAMF a partir das planilhas
> oficiais, antes dessa decisão. **Não replicar** para as outras.

Se um dia a CAMF precisar popular alguma: o fluxo é subir o documento em `documentos-orcamento/` e
pedir explicitamente, que eu gero o management command no estilo do `popular_nacab_orc_v2`. Nada
automático.

---

## Fase 4 — absorver o sistema do João

**Ideia futura, sem data** (confirmado em 2026-08-12).

Trazer o `Sistema-CAMF-Final-stico` (Apps Script + Sheets) para dentro do Django: catálogo de
metas, critérios de qualidade, regras de quantidade, registro de entregas, revisão técnica com
trilha de auditoria, cálculo de notas trimestrais.

O João continua tocando o sistema dele normalmente. Proposta de schema esboçada em
`historico/monitoramento-ati-2025-2027/demandas.md`, seção "Fase 4".

---

## Ainda útil receber

- **Arquivo consolidado** do espaço participativo — o que temos só tem NACAB, então não dá para
  saber quais colunas são "do Guaicuy".
- **`.docx` do guia de leitura** do João, em PDF ou `.md`.

---

## Perguntas institucionais em aberto

Centralizadas em [`monitoramento-ati/reuniões/perguntas.md`](historico/monitoramento-ati-2025-2027/reuniao/perguntas.md)
— não duplicadas aqui. São perguntas que só a liderança da CAMF pode responder (Ofícios Conjuntos
das IJs, versão R1/R2 do Modelo de Avaliação, fórmula de nota).
