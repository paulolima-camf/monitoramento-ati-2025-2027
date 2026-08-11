# Demandas — ciclo 2025-2027

Documento de trabalho para escopo e ordem de construção deste projeto. Decisões de arquitetura
foram estressadas via skill `/grill-me` antes de implementar (log completo no fim deste
documento). Histórico de descoberta (reuniões, leitura de ofícios/planos) foi feito no repo de
referência `..\monitoramento-ati\` — este documento é a versão já **decidida**, não o processo de
descoberta em si.

## 🚨 Prazo crítico (confirmado em reunião, 2026-08-05; data exata confirmada 2026-08-07)

O Carlos (hoje responsável por rodar manualmente os scripts SQL das ATIs em produção) **sai da
CAMF em 17/08/2026** (confirmado pelo usuário). Combinado com Poeri (liderança CAMF): você assume
essa responsabilidade. Isso é o driver real de prioridade agora, mais até que qualquer decisão de
arquitetura "perfeita" — precisamos de algo funcional pra essa transição antes dessa data.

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

- [x] **1.** Criar projeto Django novo (`monitoramento-ati-2025-2027`), scaffold de
      `manage.py`/`settings.py`/`.env`/`.gitignore`/`venv`, apontando pro banco local
      `monitoramento_ati_2025_2027` (mesmo servidor MySQL local, porta 3307). **Concluído
      2026-08-06.**
- [x] **2.** Escrever os `models.py` dos 4 apps — cortando cruft (booleanos de anexo, tabelas
      `*202301`, apps `ati_exporta`/`relatorio`/`teste`) e adicionando os campos/tabelas novas da
      Fase 1 (ver Decisão 2 acima). **Concluído 2026-08-06.**
- [x] **3.** Adaptar `admin.py` dos 4 apps pros models novos/alterados (registro básico de todos
      os models, inclusive os novos). **Concluído 2026-08-06** — falta ainda customizar
      `list_display`/filtros/busca dos models novos (ver item 6 abaixo).
- [x] **4.** Gerar e rodar as migrations. **Concluído 2026-08-06** — `makemigrations` gerou um
      `0001_initial` limpo por app, sem nenhum erro de dependência; `migrate` aplicou tudo com
      sucesso no banco local.
- [x] **5.** Testar localmente: `manage.py check` limpo, `runserver` sobe, `/admin/login/`
      responde 200, todos os 67 models aparecem registrados no admin. **Concluído 2026-08-06.**
- [x] **6.** Criar superusuário local (`Camf`, via script direto no ORM pra não expor senha em
      comando de terminal). **Concluído 2026-08-06.**
- [x] **7.** Testar cadastro manual e refinar admin — item ficou obsoleto/duplicado, superado
      pelos itens 12 (cadastro manual testado nas 5 tabelas novas) e 13 (refinamento completo do
      admin.py nos 4 apps), ambos já concluídos. Marcando como fechado aqui só pra não deixar um
      `[ ]` órfão no meio do checklist.
- [x] **8.** Repositório GitHub criado pelo usuário
      (`https://github.com/paulolima-camf/monitoramento-ati-2025-2027`) — remote adicionado e
      primeiro commit (`a28353a`) enviado com sucesso pra `main`. **Concluído 2026-08-06.**
- [x] **9.** Validar com scripts SQL reais de uma ATI (Guaicuy) — 8 de 12 scripts (4 de 6
      tabelas: `fornecedor`, `funcionario`, `funcionario_cargo`, `funcionario_pagamento`)
      rodaram sem edição além do nome do banco. Achado crítico corrigido (`db_default` em 66
      campos). **Concluído 2026-08-07.** Detalhe completo na Decisão 4 abaixo.
- [x] **10.** Fazer a parte financeira/timesheet (`lancamento`/`timesheet`) funcionar de ponta a
      ponta contra `atividade`/`conta_bancaria` do **ciclo 2025-2027** (não do ciclo antigo, que
      foi o que bloqueou esses 2 scripts). Script de exemplo no mesmo formato real que a ATI usa
      hoje, apontando pra IDs do ciclo novo — rodou sem erro. **Concluído 2026-08-07.** Ver
      Decisão 4 pro detalhe.
- [x] **11. Validação com Josi e Carlos — aconteceu (2026-08-07)**, ver
      `..\monitoramento-ati\reuniões\reuniao_prototipo.md` pra transcrição completa. Reação geral
      positiva (gostaram dos filtros, da facilidade comparado a SQL puro, das proteções contra
      exclusão), mas **trouxe uma correção de escopo importante — ver item 13 abaixo.** Próximo
      passo real não é mais "validação genérica", é a sessão prática de terça-feira com o Carlos
      (item 14).
- [x] **Cadastro manual pelo admin testado nas 5 tabelas novas da Fase 1** (`meta`,
      `rateio_planejado`, `regiao`, `instituicao_regiao`, `avaliacao_desempenho_ati`) — antes só
      tinham dado do `seed_demo` (criado direto via ORM, nunca passou pelo formulário real).
      Simulado via `Client` de teste do Django autenticado como `Camf` (GET da página de
      adicionar → POST dos dados → GET da página de editar do registro criado), reproduzindo o
      fluxo real de clique. **4 das 5 passaram de primeira**; `meta` só falhou porque o dado de
      teste tinha 11 caracteres num campo de 10 (`codigo_local`) — não é bug, é limite de campo
      correto fazendo seu trabalho. Corrigido o dado de teste, revalidado com sucesso. **Nenhum
      bug de admin encontrado** — os 5 formulários (add/edit, autocomplete de FK, inline de
      `atividade` dentro de `meta`) funcionam ponta a ponta. Registros de teste removidos depois
      da validação (não é dado de demonstração permanente — isso é papel do `seed_demo`).
      **Concluído 2026-08-07.**
- [x] **Refinar `admin.py` nos 4 apps** (todos os 67 models, não só os novos) — `list_display`,
      `list_filter` (dropdown), `search_fields`, `autocomplete_fields` nas FKs de maior volume,
      `date_hierarchy`, inlines pai→filho (instituição↔região/plano, plano↔parcela,
      meta↔atividade, atividade↔indicador/produto/orçamento, funcionário↔rateio/custo, conta
      bancária↔extrato), identidade visual "CAMF — Monitoramento das ATIs" no topo. Testado: 71
      páginas de listagem + 18 de adicionar/editar (com dado real, todos os inlines) retornando
      200, autocomplete funcionando. **Concluído 2026-08-07.**
- [x] 🎯 **13. Correção de escopo (achado na reunião de 2026-08-07)**: o Poeri quer **só o banco
      de orçamento primeiro** — não "qualquer script rodando". Das tabelas de `ati_orc`, só 5-6
      são as que as ATIs de fato mandam (o próprio Carlos não sabia de cabeça quais exatamente —
      ver `perguntas.md`, C5). **Isso muda o que "primeira entrega" significa**: o que já validamos
      com script real (Decisão 4 — `fornecedor`, `funcionario`, `funcionario_cargo`,
      `funcionario_pagamento`, mais o exemplo de `timesheet`/`lancamento`) é exatamente o que
      Carlos disse que **não** é a prioridade agora ("isso vem tranquilo depois"). As tabelas de
      **orçamento** (`atividade`, `meta`, `orcamento_atividade`, `orcamento_rubrica` — candidatas,
      a confirmar exatamente quais com o Carlos) ainda **não foram testadas com script real
      nenhum** — é isso que vira o gate de verdade da Fase 1, não o que já testamos.
- [x] **14. Sessão prática com o Carlos — realizada em 2026-08-08.** Transcrição completa em
      `reuniao_carlos_paulo.md`. Foi além do combinado: confirmou a lista final de tabelas ORC,
      resolveu 8 das 9 perguntas do roteiro (`reuniao_carlos_perguntas.md`), e trouxe um achado
      estrutural novo que virou a **Decisão 5** (campo `eixo` em `atividade`) — ver detalhe lá e
      no bloco "🎯 Próximos passos — entrega de ORC" logo abaixo do checklist.
- [x] **15. Dump do banco enviado pro Carlos testar localmente** — pedido dele na reunião
      (`Se você quiser me mandar depois o dump, só pra eu testar, rodar aqui`). Gerado em
      2026-08-07 (`mysqldump --single-transaction --routines --triggers`, 78 tabelas), guardado
      fora do repositório (`Documentos\teste\dumps\`, gitignored por padrão — nunca versionar
      dump). Contém uma amostra pequena de dado real (10 funcionários do Guaicuy, importados como
      exemplo) misturada com dado fictício do `seed_demo` — avisar o Carlos disso ao entregar.
- [x] **16. Página de apoio pro Guaicuy (meta↔atividade)** — o Carlos confirmou que essa é **a
      maior dúvida das ATIs**, principalmente o Guaicuy/YQI, sobre como escrever o script.
      Publicada página visual (Artifact) explicando com diagrama + exemplo de SQL real, incluindo
      o porquê de `atividade` ter duas colunas de vínculo (`plano_id` e `meta_id`) e perguntas
      comuns. Escopo: só Guaicuy por ora (não genérico pras 4 ATIs ainda) — replicar quando
      surgir a mesma dúvida nas outras.
- [~] **17. Requisito futuro (Fase 2/3): controle de acesso por ATI — schema preparado
      (2026-08-07), aplicação nas telas ainda não.**
      Levantado pela Josi na reunião de 2026-08-07: cada ATI só deveria ver/editar o próprio
      dado, nunca de outra — inclusive por preocupação de privacidade (mesmo sem nome, dá pra
      inferir quem é quem cruzando cargo+salário dentro da mesma instituição). Hoje só existe o
      usuário `Camf` (superusuário, vê tudo) porque é a CAMF quem roda os scripts pelas ATIs — não
      é urgente enquanto isso continuar assim. **Já implementado**: modelo `usuario_instituicao`
      (M:N, vários usuários por ATI), grupos "CAMF"/"ATI" com permissões base, e uma mixin de
      admin (`InstituicaoScopedAdminMixin`) pronta pra filtrar queryset por instituição — ver
      `system_design.md`. **Falta**: aplicar a mixin modelo a modelo nos `ModelAdmin` relevantes —
      só faz sentido fazer isso quando as ATIs começarem a usar o admin diretamente (Fase 2).
- [x] **18. `conta_bancaria_extrato`/`conta_bancaria_documento` — confirmado baixa prioridade.**
      Josi confirmou na reunião: essas 2 tabelas foram tentadas pelo Max (ex-TI) mas nunca usadas
      de verdade — hoje o financeiro só usa a aba de `lancamento` mesmo; extrato bancário chega
      em PDF por fora e é lançado manualmente ali. **Decisão**: manter as 2 tabelas no schema (não
      custa nada, remover exigiria migration por pouco ganho), mas não investir tempo refinando
      admin/testes nelas — não são o caminho real usado.
- [x] **19. Correção dos catálogos pequenos com IDs de produção** — aplicada em 2026-08-07/08 com
      autorização do usuário (`import_catalogo_producao`, 11 catálogos). Confirmado necessária na
      reunião de 2026-08-08: as ATIs consultam um **espelho do nosso banco** (só com dado da
      própria instituição) pra saber que ID usar ao escrever script — ver Decisão 4, achado 2.
- [x] **20. Campo `eixo` em `atividade` — implementado 2026-08-08.** Achado da sessão prática com
      o Carlos: `plano.tipo_plano` não é granular o suficiente pra Participação Informada, que
      referencia anexos específicos (1.2/1.3/1.3+1.4). Ver **Decisão 5** abaixo pro detalhe
      completo.
- [x] **21. Lista final de tabelas ORC confirmada (2026-08-08)** — `atividade`, `meta`,
      `orcamento_atividade`, `orcamento_rubrica`, `rateio_planejado`, `funcionario`,
      `funcionario_custo`, `planejamento_atividade` (achado — não estava na lista de candidatas
      antes). Não usadas: `indicador`, `indicador_atividade`. Ver bloco "🎯 Próximos passos —
      entrega de ORC" abaixo.
- [x] **22. Bloco de ID pra IBGP e ADAI — decidido pelo Carlos (2026-08-08): bloco 6 (IBGP), bloco
      8 (ADAI)**. Substitui a sugestão anterior (bloco 1/3) — nunca usada de fato. Atualizado em
      `perguntas.md`, C1.
- [ ] 🎯 **23. Reunião com o Rodrigo (NACAB) — amanhã, 2026-08-09, 9h.** Primeira validação com
      quem de fato escreve o script numa ATI (não só com o Carlos). Pauta: confirmar o conteúdo do
      espelho de banco que a ATI usa pra montar script (item 19), e validar a lista de tabelas ORC
      (item 21) do ponto de vista de quem escreve. **Esse é o próximo passo real do projeto
      agora.**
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

## Decisão 5 — campo `eixo` em `atividade` [IMPLEMENTADA — 2026-08-08]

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
8), só que granular o bastante: `atividade.eixo`, `CharField` com `choices`, **opcional**
(atividades de Anexo I.1 normalmente não precisam preencher, já que o plano inteiro já é esse
anexo — só relevante pra atividades de Participação Informada que precisam apontar o anexo
específico). Catálogo de 7 valores, reaproveitando a Nota Técnica 001/2024 que já estava
documentada desde 2026-08-06 como "referência caso precise expandir":

```python
EIXO_CHOICES = [
    ('anexo_i1', 'Anexo I.1'),
    ('anexo_i2', 'Anexo I.2'),
    ('anexo_i3', 'Anexo I.3'),
    ('anexo_i3_i4', 'Anexo I.3 e I.4'),
    ('gestao', 'Gestão'),
    ('participacao_informada', 'Participação Informada'),
    ('pct', 'PCT'),
]
```

Implementado em `ati_orc/models.py`, migration `0004_atividade_eixo`, testado no admin
(changelist + tela de adicionar, campo aparece corretamente). Ver `orcamento.md` e o mapa visual
de `ati_orc` (Artifact) pro detalhe de campo.

### O que ainda não está resolvido

- Não confirmamos com a Josi se o catálogo de 7 valores está completo/correto pro uso real — ele
  veio de uma Nota Técnica, não de uma validação direta com quem escreve os planos. Ainda é a
  pergunta J1 em `perguntas.md` (schema faz sentido pra você?).
- Não decidimos se `eixo` deveria também aparecer em `orcamento_atividade`/`orcamento_rubrica`
  diretamente (pra facilitar a consulta trimestral "quanto foi gasto no anexo X") ou se um filtro
  via `atividade.eixo` já resolve o caso de uso do Carlos. Por ora, ficou só em `atividade`
  (mais simples, expande depois se a consulta trimestral precisar).

## 🎯 Próximos passos — entrega de ORC (atualizado 2026-08-08)

O que falta, em ordem, pra fechar a Fase 1 (banco de orçamento pronto pra assumir o processo do
Carlos):

1. **Reunião com o Rodrigo (NACAB), amanhã 2026-08-09 9h** — validar com quem escreve o script de
   verdade numa ATI (não só com o Carlos). Confirmar o conteúdo do espelho de banco da ATI
   (pergunta em aberto — nem o Carlos sabe exatamente o que tem lá) e a lista final de tabelas ORC.
2. **Confirmar com a Josi** o catálogo de 7 valores de `eixo` e se a estrutura geral de `meta`
   ainda faz sentido pra ela (perguntas J1, `perguntas.md`) — pendente desde 2026-08-05.
3. **Confirmar o processo de população de `ati_orc.meta`** — quem cadastra (provavelmente Josi, a
   partir do plano de trabalho oficial) e quando, já que precisa existir **antes** da ATI
   referenciar `meta_id` num script de `atividade`.
4. **Testar as 8 tabelas ORC confirmadas com script real**, assim que alguma ATI mandar um (item
   23 do checklist — nenhuma mandou ainda, confirmado pelo Carlos em 2026-08-08).
5. **Decidir se `eixo` precisa se propagar pra `orcamento_atividade`/`orcamento_rubrica`** (ver
   Decisão 5, "o que ainda não está resolvido") — só depois que a consulta trimestral por anexo
   for desenhada de verdade com a CAMF.
6. Só depois disso, considerar produção (item 25 do checklist — nunca sem confirmação explícita).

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
