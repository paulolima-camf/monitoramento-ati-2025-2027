# Histórico — checklist Fase 1 (itens concluídos)

> **Arquivado em 2026-08-12.** Estes são os itens 1-23 do "Checklist de implementação — Fase 1",
> todos concluídos, movidos para cá para deixar o [`demandas.md`](demandas.md) enxuto e focado no
> que está aberto. **Nada foi deletado** — o registro completo de cada passo, com datas e
> achados, está preservado abaixo exatamente como estava.
>
> Os itens **24** (requisitos da Fase 2) e **25** (produção) continuam abertos e permanecem em
> [`demandas.md`](demandas.md).
>
> Para o que está aberto agora, ver [`demandas.md`](demandas.md) (deste projeto) ou
> `..\demandas.md` (painel do workspace inteiro).

---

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
      estrutural novo que virou a **Decisão 5** (campos `anexo`/`regiao` em `atividade`) — ver detalhe lá e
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
- [x] **20. Campo `atividade.anexo` — implementado 2026-08-08, renomeado de `eixo` pra `anexo` em
      2026-08-09 a pedido do usuário.** Achado da sessão prática com o Carlos: `plano.tipo_plano`
      não é granular o suficiente pra Participação Informada, que referencia anexos específicos
      (1.2/1.3/1.3+1.4). Ver **Decisão 5** abaixo pro detalhe completo.
- [x] **20b. Campo `atividade.regiao` — implementado 2026-08-09, novo, a pedido do usuário.** Na
      reunião o Carlos sugeriu que `plano` deveria representar região — o usuário **rejeitou**
      essa ideia (`plano` continua sendo `tipo_plano`) e pediu um campo separado. FK pra
      `ati_camf.regiao`, direto em `atividade`, opcional. Ver **Decisão 5** abaixo.
- [x] **21. Lista final de tabelas ORC confirmada (2026-08-08)** — `atividade`, `meta`,
      `orcamento_atividade`, `orcamento_rubrica`, `rateio_planejado`, `funcionario`,
      `funcionario_custo`, `planejamento_atividade` (achado — não estava na lista de candidatas
      antes). Não usadas: `indicador`, `indicador_atividade`. Ver bloco "🎯 Próximos passos —
      entrega de ORC" abaixo.
- [x] **22. Bloco de ID pra IBGP e ADAI — decisão final (2026-08-09): bloco 1 (IBGP), bloco 5
      (ADAI)**. Carlos tinha sugerido bloco 6/8 na reunião de 2026-08-08, mas o usuário pediu pra
      verificar com dado real no banco espelho local antes de usar de verdade. Confirmado por
      query direta (cruzando bloco de ID com `instituicao_id`): Aedas=bloco 0, NACAB=bloco 2
      (só esse, ao contrário do que o Carlos lembrava), Guaicuy=bloco 4. Regra adotada: bloco =
      número da região, onde não colide com dado real — IBGP (Região 1) = bloco 1 sem conflito;
      ADAI (Região 2) colidiria com o bloco 2 da NACAB, então ficou com o bloco 5 (confirmado pelo
      usuário). Atualizado em `perguntas.md`, C1, e em `resultado_reuniao_carlos.md`.
- [x] **23. Reunião com o Rodrigo (NACAB) — 2026-08-09, 9h.** Pauta ajustada: menos "o que tem no
      espelho" (o usuário já sabia a resposta — dump estático, nunca sincroniza, ver
      `perguntas.md` R1), mais explicar a situação pro Rodrigo, oferecer espelhar o banco novo
      quando ORC estiver populado, e validar a lista de tabelas ORC (item 21) do ponto de vista de
      quem escreve o script.
