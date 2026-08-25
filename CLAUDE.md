# monitoramento-ati-2025-2027

> **Este é o projeto ativo.** Django novo, criado do zero em 2026-08-06 a partir do repositório
> de referência `..\monitoramento-ati\` (cópia do sistema que roda em produção hoje, no Google
> Cloud). O repo de referência existe só pra consulta — schema antigo, `admin.py` original,
> histórico de reuniões e documentos institucionais completos. **Todo trabalho de implementação
> do ciclo 2025-2027 acontece aqui.** Se você é uma sessão nova do Claude Code, este arquivo (e
> [`demandas.md`](demandas.md), na mesma pasta) é o ponto de partida — leia os dois antes de
> mexer em qualquer coisa.
>
> **Nível acima (criado 2026-08-12)**: `..\CLAUDE.md` é o mapa do workspace inteiro (os 4
> projetos, glossário, regras de ouro, quem é quem) e `..\demandas.md` é o painel do que está
> aberto em todas as frentes. Se você chegou direto aqui, tudo bem — este arquivo é
> auto-suficiente pro trabalho de implementação. O painel da raiz serve pra saber **qual frente
> tem prioridade** e pras demandas que não são só deste projeto.

## Contexto institucional

A CAMF fiscaliza as ATIs (Assessorias Técnicas Independentes) que executam planos de trabalho
financiados com recursos do acordo de reparação de Brumadinho (Vale → governo → planos
distribuídos às ATIs). Este sistema é a ferramenta de acompanhamento desse trabalho: cada ATI
tem `plano`(s) de trabalho, que se desdobram em atividades, orçamento por rubrica, indicadores
(metas), produtos, RH/folha de pagamento, contas bancárias/lançamentos financeiros e eventos.

Ciclo modelado por este projeto: **2025-2027** (Termo de Compromisso assinado início de
março/2026, vigência de 18 meses, execução física de maio/2026 a agosto/2027, encerramento
formal setembro/2027). Ver `demandas.md` para o levantamento detalhado do que esse ciclo muda em
relação ao anterior — é a base de toda decisão de schema tomada aqui.

Internamente a CAMF se refere aos planos por número de versão, não só por ano — cuidado pra não
confundir: "Plano de Trabalho 05/06" é o(s) ciclo(s) anterior(es), "07/08" é o ciclo atual (o que
este projeto chama de "2025-2027"). **Decidido com Josi (2026-08-06): não usar essa numeração
"7"/"8" em lugar nenhum do schema** — não são conceitos oficiais da CAMF, só apelido informal do
Carlos. Usar diretamente os nomes oficiais dos tipos de plano ("Anexo I.1", "Participação
Informada", "Processo" — ver `tipo_plano` em `ati_camf.plano`).

## Pessoas e papéis (confirmado em reunião, 2026-08-05)

- **Você (Paulo)** — TI do Instituto GPACC/CAMF, responsável por resolver a estrutura do banco
  de dados. Está aprendendo a usar Claude Code e Git durante esse processo.
- **Carlos** — pessoa que hoje roda manualmente os scripts SQL das ATIs em produção via DBeaver.
  **Vai sair da CAMF** — combinado que você assume essa responsabilidade até lá (ver "Prazo
  crítico" abaixo).
- **João Pedro Guimarães Vila Real** — time "finalístico" (acompanhamento de metas/atividades),
  não é da área técnica. Cuida do acompanhamento de Regiões 1 e 2 (IBGP e DAI). Criou por conta
  própria, sem apoio de TI, um sistema paralelo de monitoramento de metas em Google
  Forms + Sheets (ver seção própria abaixo) e scripts em Python/Jupyter para consolidar dados de
  "espaços participativos". Tem opinião formada sobre o banco de dados atual (ver abaixo).
- **Bárbara El-Dine Breguez Cunha** — coordena o relacionamento CAMF↔ATIs, conduz as reuniões de
  alinhamento e avaliação com as ATIs.
- **Poeri do Carmo Mário** — liderança da CAMF, toma decisões institucionais e interpreta
  orientações das IJs (Instituições de Justiça) quando há ambiguidade. Deu aval institucional
  pra este projeto (ver "Decisão sobre banco novo" abaixo).
- **Josimara Sampaio Magalhães ("Josi") e Heloisa Silva de Oliveira Gomes** — equipe **CAMF**.
  Josi é quem mais entende de plano de trabalho na CAMF — quem João indicou pra tirar dúvidas
  sobre isso, e quem conduz a revisão técnica detalhada dos planos das ATIs. Fonte direta de
  várias decisões de schema deste projeto (regra "atividade pertence a uma única meta", rateio
  de RH por ATI, etc. — ver `demandas.md`).
- **Luciana Panta e Marcela Avelar Pedrosa Rocha** — equipe do **IBGP** (ATI da Região 1).
- **Karina Morais, Ian Coelho de Souza Almeida, César Augusto Fernandes Silva, André Cavalcante,
  Thiago Pinho, Bruna Amorim** — equipe da **DAI/ADAI** (ATI da Região 2).
- **Max** — ex-coordenador de TI da CAMF que desenhou o schema do repositório de referência.
  Saiu antes deste projeto; o consenso (João e você) é que o trabalho dele ficou
  incompleto/mal-estruturado em alguns pontos (ver crítica ao schema herdado, no
  `CLAUDE.md` do repo de referência) — um dos motivos concretos pra este projeto nascer do zero
  em vez de herdar as tabelas antigas.

## Prazo crítico — cumprido, e a premissa estava errada

Durante quase todo o projeto o driver de prioridade foi "o banco precisa estar pronto até o Carlos
sair da CAMF, em 17/08/2026". **Ele não saiu — tirou férias** (corrigido pelo Paulo em 21/08/2026).

O prazo cumpriu o papel de organizar a construção, e o banco ficou pronto. Mas não vale mais como
urgência: o Carlos segue na CAMF e continua rodando os scripts. A passagem do processo para o
Paulo deixou de ser um corte com data e virou transição normal.

## Como este projeto nasceu (pivô importante, 2026-08-06)

O trabalho começou dentro do repositório de referência (`..\monitoramento-ati\`), inclusive
chegando a restaurar um dump de produção localmente e começar a portar migrations. No meio do
caminho, ficou claro (confirmado explicitamente pelo usuário) que **aquele repositório é só uma
cópia de referência do sistema em produção** — não o lugar onde a implementação do ciclo
2025-2027 deveria acontecer. Poeri já tinha dado aval institucional pra isso: *"criar um novo
banco de dados ou apenas melhorar o atual. Copiar o atual e gerar um novo conjunto de arquivos
que comecem com as ATIs atuais e respectivos planos de trabalho vigentes. Já pode deixar o
espaço para outros planos de trabalho também, se você achar que faz sentido."*

Decisão tomada: **projeto Django novo, do zero**, em pasta irmã, com os models "limpos" (cortando
o que era claramente cruft do schema herdado) e as mudanças da Fase 1 já embutidas desde o
primeiro migration — não um `ALTER TABLE` em cima do schema antigo. Ver "Estado da implementação"
abaixo pro que já foi feito.

## Stack e deploy

- Django 5.1.7, Python 3.12 (venv em `venv/`, gitignored).
- MySQL 8.0 local (dev) / MariaDB em produção (mesma VM que roda o `monitoramento-ati` antigo —
  ver infra abaixo). Banco local: `monitoramento_ati_2025_2027`, porta 3307 (mesmo servidor
  MySQL local usado pelo repo de referência, banco diferente).
- `mysqlclient==2.2.7` (wheel pronto pra Windows, ver notas do repo de referência sobre por que
  não a 2.0.3 original).
- Admin do Django é a interface principal (não há frontend próprio, por ora — ver Fases em
  `demandas.md`). Mesmo stack de customização do admin herdado do repo de referência:
  `django-admin-interface`, `django-colorfield`, `django-admin-list-filter-dropdown`,
  `django-horizontal-list-filter`, `django-admin-inline-paginator`, `django-import-export`,
  `django_middleware_global_request`.
- **Modelo operacional atual (sem mudança nesse ciclo, Fase 1)**: as ATIs enviam scripts SQL que
  são rodados diretamente em produção via DBeaver (fora do Django) — só que agora apontando pro
  banco novo. Josi e o financeiro continuam com esse processo por enquanto; telas de upload no
  Django ficam pra Fase 2 (ver `demandas.md`).

## Apps e responsabilidades

Mesma divisão de apps do repo de referência (decidido no `/grill-me`: tabelas novas entram nos
apps existentes, por tema — sem app novo dedicado ao ciclo). **`ati_exporta`, `relatorio` e
`teste`** do repo de referência **não foram portados** — eram views/relatórios sobre o schema
antigo (granularidade semestral, sem os campos novos), ou scratch não usado. Recriar como
views/relatórios novos quando fizer sentido, não antes.

- **`ati_camf`** — catálogo/base: `instituicao` (+ novo campo `tipo`: ATI/Entidade
  Gestora/Outro), `regiao` (**novo**, catálogo fixo R1-R5), `instituicao_regiao` (**novo**,
  vínculo instituição↔região com vigência `dt_inicio`/`dt_fim`), `plano` (+ novo campo
  `tipo_plano`: Anexo I.1/Participação Informada/Processo), `plano_parcela`, `atividade_padrao`,
  `categoria_atividade`, `classificacao_atividade`, `situacao_atividade`, `categoria_espaco_participativo`
  (**novo**, Fase 3 — catálogo de categoria de espaço participativo: Conselho, Comissão, Visita
  Técnica etc., distinto de `categoria_atividade`), `indicador_padrao`,
  `produto_padrao` (**sem** os 4 booleanos `indica_anexo_i1/i2/i3_i4/ii` do schema herdado —
  cortados de propósito, ver "Crítica ao schema herdado" abaixo), `rubrica_padrao`, `cargo_padrao`,
  `cbo`, `classificacao_rh`, `tipo_evento`, `classificacao_evento`, `tipo_documento_evento`,
  `tipo_ocorrencia_evento`, `funcionario_camf`, `estados`/`bancos`/`competencias` (listas fixas,
  `competencias` gerado 2025-01 a 2027-12).
- **`ati_orc`** — orçamento e atividades por plano: `atividade` (**sem** os booleanos de anexo do
  schema herdado — o tipo de plano já vem de `atividade.plano.tipo_plano`; + FK `meta`
  obrigatória), `meta` (**novo**, mínima: `plano` + `codigo_local` + `descricao` — sem
  comparação entre ATIs ainda, isso é Fase 4), `rateio_planejado` (**novo**:
  `funcionario`+`plano`+`percentual`, fixo por plano, sem histórico embutido), `indicador`,
  `indicador_atividade`, `produto`, `produto_atividade`, `funcionario`, `funcionario_custo`,
  `planejamento_atividade`, `orcamento_atividade`/`orcamento_rubrica` (granularidade **ano+mês**,
  não mais ano+semestre), `detalhe_atividade`, `detalhe_atividade_rubrica`.
- **`ati_acomp`** — execução financeira e RH: `conta_bancaria` (+ novo campo `finalidade`:
  operacional/fundo de reserva/reserva trabalhista) + `conta_bancaria_documento` +
  `conta_bancaria_extrato`, `fornecedor`, `funcionario_pagamento`/`funcionario_pagamento_detalhe`,
  `funcionario_cargo`, `lancamento`, `timesheet` (deixou de ser opcional nesse ciclo — exigência
  formal da CAMF), `detalhe_atividade_comunidade`, `detalhe_atividade_grupo_social`,
  `espaco_participativo` + `participante` + `espaco_participativo_participante` (**novo, Fase 3,
  2026-08-07** — modelo oficial do Apêndice B do "Modelo de Avaliação e Orientações — CAMF",
  nunca implementado antes; ver `demandas.md`, Fase 3, pro detalhe e pra relação com `camf.evento`,
  que não é a mesma coisa). **As tabelas `atividade202301`/`lancamento202301`/`atividade_ati202301`
  do repo de referência (padrão de versionamento por sufixo de ciclo) foram cortadas** —
  específicas de um ciclo anterior, sem sentido num projeto que já nasce escopado ao 2025-2027.
- **`camf`** — o que a própria CAMF registra ao acompanhar as ATIs: `comunidade`, `grupo_social`
  + `classificacao_grupo_social`, `evento` (+ documentos, ocorrências, instituições/funcionários
  participantes), `atividade_avaliacao`, `plano_avaliacao`, `avaliacao_desempenho_ati`
  (**novo**: nota trimestral → desconto automático no repasse), `objetivo_camf` +
  `objetivo_camf_relatorio`. As views `view_relatorio_camf`/`view_evento_camf` do repo de
  referência não foram portadas (mesma lógica do corte do `ati_exporta`).

## Padrão de versionamento entre ciclos (para referência, não replicado aqui)

O schema herdado tinha um precedente de versionamento por ciclo: tabelas paralelas com sufixo
(`atividade202301`, `lancamento202301`, `atividade_ati202301`) em vez de alterar as tabelas
originais. **Este projeto não segue esse padrão** — nasce com um schema limpo escopado
inteiramente ao ciclo 2025-2027; se um ciclo futuro exigir mudança incompatível, decidir de novo
nesse momento (banco novo de novo é uma opção válida, dado o aval institucional já registrado).

## O que o ciclo 2025-2027 muda (resumo — detalhe completo em `demandas.md`)

- Cada ATI/região tem **dois planos de trabalho separados**: "Participação Informada" e "Anexo
  I.1", cada um com orçamento, cronograma de repasses e conta bancária próprios. Existe também um
  terceiro plano, "Processo" (financiado por processo judicial à parte), fora do escopo detalhado
  deste projeto — só referenciável em `rateio_planejado`.
- Anexo I.1 introduz uma **estrutura de governança formal** (Conselhos/Setores Locais →
  Regionais → Inter-regionais → Assembleia Geral); Participação Informada tem sua própria
  estrutura, mais antiga/orgânica (Comissões → Instâncias Locais → Instância Regional). São
  **duas hierarquias paralelas**, não uma — uma mesma pessoa pode participar das duas ao mesmo
  tempo. Nenhuma delas está modelada ainda (Fase 3/4, ver `demandas.md`).
- Metas/indicadores ganham campos novos: peso (%), fonte de dados primária, fatores de risco,
  "entrega correspondente da Entidade Gestora" — tudo isso vive hoje **fora do banco**, no
  "dicionário de metas" pessoal do João (Google Sheets); não modelado ainda (Fase 4).
- Orçamento detalhado **mês a mês** (18 meses) — já implementado (`orcamento_rubrica`/
  `orcamento_atividade` usam `ano`+`mes`).
- RH tem **rateio planejado por cargo entre os dois planos** — já implementado
  (`rateio_planejado`).
- O vínculo instituição↔região **não é mais fixo** — já implementado (`instituicao_regiao` com
  vigência).
- Prestação de contas trimestral; auditoria externa por Ernst & Young; repasses em 6 parcelas
  trimestrais (30/15/15/15/15/10%); avaliação de desempenho trimestral gera desconto automático
  no repasse — já implementado (`avaliacao_desempenho_ati`).

## Contexto operacional (confirmado em reuniões com João/CAMF, 2026-08-05/06)

Ver o `CLAUDE.md` do repo de referência (`..\monitoramento-ati\CLAUDE.md`) para o levantamento
completo — não duplicado aqui porque não muda nada de código, só contexto de negócio. Pontos
mais relevantes pra este projeto especificamente:

- **"Sistema de monitoramento" de metas** (Google Form + Sheets do João) é 100% externo ao banco
  hoje. As tabelas `indicador`/`indicador_padrao` deste projeto continuam existindo mas ainda
  não capturam o "dicionário de metas" completo — isso é Fase 4.
- **"Espaços participativos"** (granularidade abaixo de "atividade": reunião de conselho,
  comissão, visita técnica etc.) não têm implementação real em lugar nenhum hoje, nem no sistema
  do João — só um modelo oficial de planilha nunca implementado (Apêndice B). `evento`/
  `evento_atividade`/`evento_comunidade` (app `camf`) cobrem boa parte do conceito, mas falta
  **participante único rastreável** (hoje só `num_pessoas` agregado). Prioridade #2, depois do
  banco pronto pra receber os scripts das ATIs (Fase 3). **`evento` e "espaço participativo" não
  são sinônimos** (esclarecido por João, 2026-08-06, pendente confirmação com Bárbara): boa parte
  dos eventos que a CAMF acompanha **são** espaços participativos, mas a correlação não dá pra
  cruzar automaticamente (ATIs só atribuem o ID único do espaço na sistematização posterior) — no
  Modelo de Avaliação da CAMF, `evento` funciona como uma qualificação por amostragem ("a ATI
  realiza X espaços/mês, a CAMF acompanha Y"), não como a fonte completa de espaços realizados.
  Ver `demandas.md`, Fase 3, para o detalhe completo.
- **Timesheet deixou de ser opcional** — CAMF pediu formalmente que os planos tratem o
  preenchimento como obrigatório.

## Crítica ao schema herdado (por que este projeto corta o que corta)

João, que acompanhou a criação do banco do repo de referência, foi direto: *"eu acho aquele banco
de dados que foi gerado... mal feito"*. Apontou um erro concreto de modelagem do Max: o "eixo" do
plano de trabalho (Anexo I.1, I.2, I.3/I.4, II) virou **uma coluna booleana por anexo**
(`indica_anexo_i1`, `indica_anexo_i2`, `indica_anexo_i3_i4`, `indica_anexo_ii`, em
`ati_orc.atividade` e `ati_camf.produto_padrao`) **em vez de uma única coluna/FK "eixo"**. Esse
projeto corrige isso desde o primeiro migration: `plano.tipo_plano` é a fonte única de verdade
pro tipo de plano; nenhum booleano paralelo foi portado.

## Infraestrutura de produção (mesma do repo de referência — nada muda aqui ainda)

- Produção roda numa VM do Google Cloud (Compute Engine), hostname `monitoramento-ati`, IP
  público `34.23.115.242`. Django e o banco (MariaDB) rodam na mesma VM, só em `localhost:3306`
  por dentro dela.
- Código-fonte do sistema **atual** em produção fica em `/root/monitoramentoati/`. Quando este
  projeto novo for pra produção (Fase 1, passo 8 — **NUNCA sem confirmação explícita do usuário
  na conversa**, ver `demandas.md`), a forma exata de deploy (mesma VM? path novo? processo
  gunicorn separado?) ainda precisa ser decidida — não presumir.
- Acesso à VM: SSH via navegador (Console do Google Cloud) ou chave local `chave_gcp.pem`
  (funciona com DBeaver, **não** com o `ssh.exe` nativo do Windows — ver detalhes no repo de
  referência se precisar abrir túnel via linha de comando).
- Duas formas de acessar: túnel SSH do DBeaver (mesma configuração já usada pro banco antigo,
  apontando pra um banco novo quando ele existir em produção) ou SSH direto.

## Ambiente de desenvolvimento local

- **Banco**: MySQL Server 8.0 local (Windows), serviço `MySQL80`, porta **3307**. Banco
  `monitoramento_ati_2025_2027` (criado 2026-08-06, mesmo servidor local do repo de referência,
  mas banco separado — o banco `monitoramento_ati` do repo de referência continua intocado).
  Usuário `monitoramento_ati`. **A senha não fica aqui**: este arquivo é versionado, e o valor
  que estava escrito neste ponto era o mesmo do sistema antigo — que continua válido na VM antiga
  de propósito. Foi trocada em 19/08/2026; a nova está no `.env` (não versionado) e, para consulta
  humana, no `CLAUDE.md` da raiz do workspace, que não é repositório.
- **Python**: venv em `venv/` (gitignored), Python 3.12, dependências de `requirements.txt`
  (mesma lista limpa do repo de referência, + `reportlab`/`Unidecode`/`pillow` que já vinham
  nela). Instalado e testado com sucesso em 2026-08-06.
- **Config de banco por variável de ambiente**: `ati/settings.py` lê `DB_HOST`, `DB_PORT`,
  `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `SECRET_KEY`, `DEBUG` de `os.environ` (via
  `python-dotenv`, carregando `.env` na raiz), com os valores acima como *default*. O `.env`
  local (gitignored) só tem `DB_PORT=3307`.
- **Rodando**: `venv\Scripts\python.exe manage.py runserver` sobe em `http://127.0.0.1:8000/`.
  Testado em 2026-08-06: `manage.py check` limpo, `makemigrations` gerou uma migration `0001`
  por app sem nenhum erro de dependência (diferente do repo de referência, que tinha 2 bugs reais
  de migration — ver lá se curioso), `migrate` aplicou tudo com sucesso no banco local, servidor
  respondeu 200 na tela de login do admin. Superusuário `Camf` já criado (2026-08-06) — login em
  `/admin/` funcional.

## Observações de segurança (mesmas do repo de referência, ainda não endereçadas aqui)

- `ati/settings.py` tem uma `SECRET_KEY` nova (gerada 2026-08-06, diferente da do repo de
  referência) mas ainda em texto puro no código, com fallback de ambiente. `DEBUG` e
  `ALLOWED_HOSTS = ['*']` também seguem o padrão permissivo do repo de referência — ok pra dev
  local, revisar antes de produção real.
- **Nunca** rodar comando (Bash/PowerShell) com senha em texto puro embutida — mesmo motivo do
  repo de referência (classificador de segurança do Claude Code bloqueia de propósito). Usar
  `--login-path` do MySQL ou pedir pro usuário rodar interativamente.

## Estado da implementação (atualizado a cada sessão)

### Concluído

- [x] Projeto Django scaffolded, `models.py`/`admin.py` dos 4 apps com corte de cruft + campos
      novos da Fase 1, migrations rodadas do zero sem bugs de dependência.
- [x] Smoke test local (`check`/`runserver`/admin) e superusuário (`Camf`) funcionando.
- [x] Repositório GitHub criado (`github.com/paulolima-camf/monitoramento-ati-2025-2027`,
      privado), código versionado, histórico de commits documentando cada decisão.
- [x] Seed de demonstração (`python manage.py seed_demo`) — catálogo com valores reais de
      produção + exemplo completo do Instituto Guaicuy (R4/R5), cobrindo todas as adições da
      Fase 1. Idempotente.
- [x] `apresentacao.md` escrito — material de apoio pra explicar o sistema/mudanças a superiores.
- [x] **Validado com scripts SQL reais de uma ATI (Guaicuy)** — usuário subiu um lote real de 12
      scripts (2 remessas, set/2025, formato que a própria ATI já usa hoje contra produção). 8 de
      12 (`fornecedor`, `funcionario`, `funcionario_cargo`, `funcionario_pagamento`) rodaram com
      sucesso contra o banco novo **sem editar nada além do nome do banco** no cabeçalho.
      **Concluído 2026-08-07.**
- [x] **Achado crítico corrigido**: `default=` do Django não gerava `DEFAULT` real na coluna
      MySQL — quebraria silenciosamente qualquer script real de ATI que omitisse uma coluna com
      valor padrão (comportamento comum). Corrigido com `db_default=` (Django 5.1+) em 66 campos,
      nos 4 apps (migrations `0002_*`). Confirmado corrigido re-rodando o script que tinha
      falhado.
- [x] **Regra de separação de IDs por ATI — confirmada por completo (2026-08-07)**. Perguntamos
      pro usuário (pergunta C1 do `perguntas.md`) e ele confirmou: a regra existe e está *dentro*
      do próprio banco de produção — não como uma tabela de configuração separada (procuramos,
      não existe nenhuma tabela do tipo "faixa_id"/"config"), mas como um **padrão consistente
      embutido nos IDs de verdade**, em 5 tabelas diferentes que a ATI popula via script
      (confirmado consultando o espelho local de produção, só leitura):

      | Instituição | `atividade` | `fornecedor` | `funcionario` | `lancamento` | `timesheet` |
      |---|---|---|---|---|---|
      | Aedas (id=1, fora do ciclo 2025-2027) | 1-2999 | 1-999999 | 1-299 | 1-18404 | (não usava) |
      | NACAB (id=3) | 2.000.001-2.003.999 | 2.000.001-2.999.999 | 2.000.001-2.010.001 | 2.000.001-2.009.151 | 2.000.001-2.120.478 |
      | Guaicuy (id=2) | 4.000.001-4.005.999 | 4.000.035-4.999.999 | 4.000.001-4.200.387 | 4.054.376-4.108.513 | 4.000.001-4.089.158 |

      Ou seja: cada ATI tem um **bloco de milhão inteiro reservado** (NACAB = bloco 2, Guaicuy =
      bloco 4, sem fórmula simples ligando o bloco ao `instituicao_id`), usado em todas as
      tabelas onde ela é quem manda dado via script. Tabelas que a própria CAMF cria diretamente
      (`plano`, `conta_bancaria` — poucas linhas, baixo volume) **não** seguem esse padrão, usam
      auto-increment comum. **IBGP/ADAI (ATIs novas do ciclo 2025-2027) ainda não têm bloco
      conhecido** — não existe dado delas em produção ainda pra derivar da mesma forma; só o
      Carlos provavelmente sabe se já reservou algo (esse ponto específico da C1 continua em
      aberto — perguntar na reunião se possível).

      **Bug real corrigido**: os funcionários fictícios do `seed_demo` tinham caído sem querer
      dentro do bloco real do Guaicuy (auto_increment continuou de onde parei a importação real)
      — corrigido com IDs explícitos numa faixa dedicada (9.000.000+), fora de qualquer bloco
      real conhecido. Importa pra qualquer trabalho futuro de importação/tradução de script:
      **nunca deixar dado de uma ATI (real ou fictício/demo) cair em auto-increment comum**.
- [x] Ao trazer dado real de produção pro banco de dev, usar só uma **amostra pequena** (não a
      tabela inteira) — preferência confirmada do usuário, registrada na memória também.

- [x] **`timesheet`/`lancamento` do ciclo 2025-2027 validados** — os scripts reais originais
      (ciclo 2023-2025) não rodavam por causa de FK pro plano antigo, não por schema. Construímos
      um exemplo no mesmo formato exato que a ATI usa (mesmas colunas, mesma faixa de ID
      4.000.000+), apontando pra atividade/conta bancária do ciclo novo (Guaicuy/Anexo I.1, já
      criadas pelo `seed_demo`) — rodou sem erro. **As 6 tabelas do fluxo real de ATI estão
      provadas.** **Concluído 2026-08-07.** SQL de exemplo documentado em `demandas.md`, Decisão 4.

### ✅ Validação com Josi e Carlos — aconteceu (2026-08-07), trouxe correção de escopo

A reunião de validação aconteceu de verdade (transcrição completa em
`..\monitoramento-ati\reuniões\reuniao_prototipo.md`). Reação geral positiva — mas o resultado
não foi um "pode ir pra produção": **o Poeri quer só o banco de ORÇAMENTO primeiro**, não
qualquer script rodando. Isso muda o que "primeira entrega" significa: as 6 tabelas que já
validamos (`fornecedor`, `funcionario`, `funcionario_cargo`, `funcionario_pagamento`,
`timesheet`, `lancamento`) são exatamente as que o Carlos disse que **não** são a prioridade
agora ("isso vem tranquilo depois"). As tabelas de **orçamento** (`atividade`, `meta`,
`orcamento_atividade`, `orcamento_rubrica` — candidatas, não confirmadas) ainda não foram
testadas com script real nenhum.

### ✅ Sessão prática com o Carlos — aconteceu (2026-08-08), síntese em `resultado_reuniao_carlos.md`

A sessão prática combinada na reunião de 2026-08-07 aconteceu de verdade (transcrição completa em
`reuniao_carlos_paulo.md`, síntese processada em `resultado_reuniao_carlos.md`). Confirmou a
lista final de tabelas ORC (`atividade`, `meta`, `orcamento_atividade`, `orcamento_rubrica`,
`rateio_planejado`, `funcionario`, `funcionario_custo`, `planejamento_atividade` — `indicador`/
`indicador_atividade` confirmados não usados), e trouxe um achado estrutural real: `Participação
Informada` referencia anexos específicos (1.2/1.3/1.3+1.4), e `plano.tipo_plano` sozinho não
bastava. **Implementado**: campo novo `atividade.eixo` (catálogo de 7 valores, opcional) — ver
`demandas.md`, Decisão 5. Blocos de ID pra IBGP (6) e ADAI (8) decididos ao vivo pelo Carlos,
substituindo a sugestão anterior (bloco 1/3).

**Achado importante sobre o processo real**: as ATIs mantêm um espelho do banco da CAMF (só com
dado da própria instituição) e consultam ele pra saber que ID usar ao montar um script — confirma
que a correção dos catálogos pequenos (realinhar IDs com produção) era necessária de verdade.

**Confirmado que ainda não existe nenhum script real de orçamento** — nenhuma ATI mandou um
ainda, então o schema (incluindo o campo `eixo` novo) segue sem teste prático.

### 🎯 Próximo passo real: reunião com o Rodrigo (NACAB), 2026-08-09 9h

Primeira validação com quem de fato escreve o script numa ATI — não só com o Carlos (que roda o
script pra CAMF, mas não é quem monta). Perguntas específicas em `perguntas.md`, seção "Pro
Rodrigo" (marcada como mais urgente): o que exatamente o espelho de banco da NACAB contém, se a
lista de tabelas bate do lado de quem escreve, e se já existe algum rascunho de script de
orçamento pro ciclo novo.

Outros resultados já processados: dump do banco enviado pro Carlos testar localmente (pedido
dele); página visual publicada explicando meta↔atividade pro Guaicuy (confirmado como a maior
dúvida das ATIs); `conta_bancaria_extrato`/`conta_bancaria_documento` confirmadas como baixa
prioridade (nunca usadas de verdade, Max tentou e desistiu); controle de acesso por ATI preparado
no schema (`usuario_instituicao`, grupos de permissão — ver `system_design.md`), telas de fato
ainda não (Fase 2).

Ver `demandas.md` (checklist "Fase 1", itens 13-24 e Decisão 5) para o detalhe completo de cada
achado.

### ✅ `ati_orc` da NACAB repopulado das planilhas oficiais + Decisão 6 (2026-08-12)

O usuário entregou as **planilhas oficiais de 31/07/2026** (`..\documentos-orcamento\NACAB\`) —
fonte muito melhor que os PDFs de 2025 usados antes. `ati_orc` da NACAB foi **substituído
inteiro** (`manage.py popular_nacab_orc_v2`, só no banco local).

- **Placeholders `PENDENTE`: 33 → 0.** A planilha de atividades traz a coluna `META` preenchida —
  o vínculo atividade↔meta é documental agora, não deduzido. Era a limitação mais séria do
  trabalho anterior.
- Valores corrigidos: Anexo I.1 R$ 20,8mi → **R$ 13,9mi**; Remanescente R$ 6,5mi → **R$ 1,96mi**;
  período 22 → **13 meses** (mai/2026–mai/2027). O dado antigo não estava errado, estava
  desatualizado.
- Atividades passaram a usar os **códigos reais da NACAB** (`MA04`, `MR01`, `MF00`, `MG00`) no
  lugar dos `1A`/`1R` que tínhamos inventado lendo PDF.
- `orcamento_rubrica` 418 → **1.090** linhas; `orcamento_atividade` 2 → **275**. Somas batendo ao
  centavo com o `valor_contratado`.
- **Decisão 6** (migration `ati_orc/0006`): removido o `unique=True` global de
  `atividade.descricao`, que impedia duas ATIs de terem atividades com o mesmo nome. Ver
  `demandas.md`, Decisão 6, e `system_design.md`.
- **Nenhuma outra mudança de schema foi necessária** — confirmado com o usuário que cada ATI
  presta contas na taxonomia de rubrica dela, então o desenho `nivel_1/2/3` + `rubrica_padrao`
  está correto como está. Ver `system_design.md`, "Duas tabelas de orçamento descrevem o MESMO
  dinheiro".

O que **continua sendo aproximação**, por decisão explícita do usuário — quem corrige é a própria
NACAB ao receber o dump: `atividade_padrao`/`categoria_atividade`/`classificacao_atividade` (a
planilha só diz "Atividade para realização da meta N"), e o vínculo `MR0N`→meta N do plano
Remanescente (hipótese pela numeração; não há planilha de metas equivalente à do Anexo I.1).

### ✅ As 17 decisões da reunião de 13/08 — implementadas (2026-08-14)

Executado o `..\reuniões\13-08\plano-implementacao.md` inteiro. Detalhe completo em
`demandas.md`, **Decisão 7**. Resumo do que mudou no schema:

- **Saíram**: `atividade.anexo`, `ati_orc.atividade.categoria_atividade`/`.atividade_padrao`,
  os catálogos `ati_camf.categoria_atividade`/`.atividade_padrao`, `camf.evento_atividade_padrao`
  e `timesheet.produto_padrao`. A **meta** passa a ser a única classificação da atividade.
- **`timesheet`**: chave única agora é `(funcionario, dt_timesheet, atividade)` — uma linha por
  pessoa/dia/atividade. Continua protegendo contra duplicata.
- **`espaco_participativo` reestruturado**: `dt_inicio`+`dt_fim` com hora, 4 campos de texto novos,
  e 3 tabelas de detalhe (`_comunidade` com nº de pessoas, `_atividade` M:N das secundárias,
  `_profissional` com função+quantidade). A FK direta `atividade` virou **atividade principal**,
  obrigatória.
- **`camf.comunidade` virou catálogo reutilizável**: `plano` opcional, chave única
  `(nome, municipio)`. 78 linhas, populadas da planilha do João.
- **`produto`/`produto_padrao`/`indicador` ficaram intactos** — o usuário popula à mão. **"Produto"
  = entrega de relatório ou compromisso firmado, não objeto físico.**
- **O `seed_demo` do Guaicuy foi apagado do banco** (`manage.py limpar_seed_demo`, reversível).
  O banco tem exatamente **2 planos**: os dois reais da NACAB.

**Comandos novos**: `seed_espaco_participativo_catalogo`, `importar_espaco_participativo`,
`limpar_seed_demo`, `gerar_dump_ati`, `gerar_pdf_ati`. O `popular_nacab_orc` (v1) foi **apagado**
— superado pelo v2.

**Entregáveis em `~/Documents/dumps/`** (fora do repositório, `*.sql` é gitignored): o dump de
estrutura + 17 catálogos (zero dado de ATI, auditado) e o **PDF de 20 páginas** pro Rodrigo —
6 blocos + apêndice, sendo os blocos 5 e 6 o dicionário de `ati_orc` e `ati_acomp` **coluna a
coluna** (109 colunas), em ordem de importância da mudança. O texto do dicionário vive em
`ati_camf/management/commands/_dicionario_tabelas.py`, separado do gerador de layout.

> `produto_padrao` **não será populado por enquanto** (decisão do usuário, 14/08). A tabela segue
> no schema e no dump com as 3 linhas atuais, e o PDF avisa a ATI que `produto`/`indicador` estão
> em stand-by e não devem ser preenchidos até o finalístico fechar o formato.

### ⚠️ O banco local hoje é a prévia do dump — não é ambiente de trabalho

Desde 14/08 (`manage.py seed_igual_ao_dump --confirmar`), o banco local contém **exatamente** o
que o dump da NACAB leva: os 17 catálogos da CAMF + o cadastro base dela (instituição id=3 e
Cáritas id=6, planos ids 4 e 5, as 5 regiões). **`ati_orc` e `ati_acomp` estão VAZIOS.**

Foi pedido do usuário, para ele conferir visualmente o que vai ser enviado. Antes de concluir
qualquer coisa a partir de "a tabela X está vazia", saiba que isso é intencional, não é bug e não
é estado de meio de trabalho.

**Para voltar a ter o orçamento real da NACAB**: `manage.py popular_nacab_orc_v2` (lê as planilhas
oficiais de 31/07, idempotente). Para o exemplo fictício do Guaicuy: `manage.py seed_demo`.

> 🔴 **O que trava o espaço participativo**: `atividade` é obrigatória, mas a planilha atual só
> tem `atividade_plano` em 18% das linhas, como texto livre do ciclo **anterior**. As 390 linhas
> **não foram importadas** — seria inventar o vínculo. O PDF pede formalmente a coluna
> `codigo_atividade`; quando o arquivo novo chegar, `importar_espaco_participativo` roda.

### Trabalho autônomo enquanto o Carlos não confirma o resto (2026-08-07, usuário fora)

Usuário pediu pra avançar sozinho no que não depende da confirmação dele nem do Carlos, sem parar
pra perguntar. Feito nessa sessão (cada passo em commit separado):
- Cadastro manual pelo admin testado nas 5 tabelas novas da Fase 1 (`meta`, `rateio_planejado`,
  `regiao`, `instituicao_regiao`, `avaliacao_desempenho_ati`) — só tinham dado do `seed_demo`
  antes. Sem bugs.
- **Fase 3 (espaços participativos) implementada**: `ati_acomp.espaco_participativo` +
  `ati_acomp.participante` + `ati_acomp.espaco_participativo_participante` +
  `ati_camf.categoria_espaco_participativo` — modelo oficial do Apêndice B, nunca implementado
  antes. Testado ponta a ponta pelo admin. Ver `demandas.md`, Fase 3, pro schema completo.
- Smoke-test amplo: os 74 models registrados no admin (changelist + tela de adicionar) retornam
  200 — nada quebrou com as migrations novas.
- **Deliberadamente NÃO implementado**: a estrutura de governança paralela (Decisão 2, item 1 —
  conselho/setor/conselheiro do Anexo I.1, comissão/instância da Participação Informada). As
  fontes disponíveis se contradizem sobre quantos níveis tem a hierarquia do Anexo I.1 (2 ou 4,
  dependendo do documento) e não há regimento lido linha a linha — implementar seria chutar
  estrutura institucional formal. Precisa de Josi/Bárbara ou do regimento oficial antes de
  codificar, não é elegível pra decisão autônoma. Ver `demandas.md`, Decisão 2 item 1.

## Como trabalhar neste projeto

- [`demandas.md`](demandas.md) — escopo, ordem de construção (Fases 1-4) e o log completo de
  decisões de arquitetura (por que cada tabela/campo existe do jeito que existe). Checar antes
  de propor tabela/coluna nova — a decisão já pode ter sido tomada e registrada lá.
- [`system_design.md`](system_design.md) — convenções técnicas que se repetem pelo projeto
  (`on_delete`, `db_default`, blocos de ID, alinhamento de catálogo com produção, fronteiras
  entre apps). Complementa `demandas.md`: lá é "o que decidimos construir", aqui é "como
  construímos". Checar antes de repetir um padrão já estabelecido.
- **Documentação por domínio** (o que cada tabela representa, campos, relações — com mapa visual
  publicado como Artifact linkado no topo de cada um), pasta [`explicação/`](explicação/):
  [`orcamento.md`](explicação/orcamento.md) (`ati_orc` — o que a ATI planeja),
  [`atividade.md`](explicação/atividade.md) (`ati_acomp` — o que de fato aconteceu),
  [`espacoparticipativo.md`](explicação/espacoparticipativo.md) (Fase 3),
  [`monitoramento.md`](explicação/monitoramento.md) (Fase 4, não implementada).
- Pasta [`reuniao/`](reuniao/) — documentos de apoio pra reuniões com CAMF (superiores, Josi,
  Carlos, ATIs) e as transcrições/sínteses já realizadas:
  [`apresentacao.md`](reuniao/apresentacao.md) é o discurso pra apresentar o sistema;
  [`perguntas.md`](reuniao/perguntas.md) é o roteiro de perguntas pra descobrir o que falta saber
  (prioriza quem tem reunião marcada — ver seção do topo); [`explicacao.md`](reuniao/explicacao.md)
  é pro próprio usuário entender o trabalho técnico em linguagem simples, não pra mostrar a
  terceiros. Atualizar os 3 conforme o projeto avança, não deixar ficarem desatualizados antes da
  próxima reunião.
- **Reuniões realizadas** (mesma pasta `reuniao/`): transcrição bruta em
  `reuniao_<pessoa>_<contexto>.md` (ex.: [`reuniao_carlos_paulo.md`](reuniao/reuniao_carlos_paulo.md)),
  síntese processada em `resultado_reuniao_<pessoa>.md` (ex.:
  [`resultado_reuniao_carlos.md`](reuniao/resultado_reuniao_carlos.md)) — a síntese é o que vale
  ler primeiro, a transcrição é referência se precisar do detalhe/citação exata.
- [`exemplo_envio/`](exemplo_envio/) — scripts SQL **reais** que uma ATI já mandou (dado real,
  gitignored por `*.sql`, nunca sobe pro GitHub) — referência de formato real, não fictício.
- Perguntas institucionais em aberto (que só o diretor do projeto pode responder) continuam em
  `..\monitoramento-ati\reuniões\perguntas.md`, no repo de referência — algumas foram carregadas
  também pro [`reuniao/perguntas.md`](reuniao/perguntas.md) deste projeto, específicas das
  reuniões com Josi/Carlos/ATIs.
- Prioridade atual: deixar a **estrutura de banco** pronta pra virar o processo do Carlos
  (script SQL das ATIs → produção); refinar admin/UX vem depois.
- **Nunca** rodar comando com senha em texto puro embutida (ver "Observações de segurança").
- **Nunca** tocar em produção (banco ou deploy) sem confirmação explícita do usuário nesta
  conversa específica — independente do que o checklist em `demandas.md` mostrar como concluído.
