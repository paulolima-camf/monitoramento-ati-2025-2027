-- =============================================================================================
--  MODELO DE ENVIO — ORÇAMENTO (ati_orc)
--  Monitoramento ATI · CAMF · ciclo 2025-2027
-- =============================================================================================
--
--  Este arquivo é um MODELO com valores de exemplo. Substitua os placeholders pelos dados reais
--  da sua ATI e devolva para a CAMF. Nada aqui é dado real — os valores foram inventados para
--  mostrar o formato.
--
--  COMO USAR
--    1. Restaure primeiro o dump que veio junto (monitoramento_ati_2025_2027_estrutura_*.sql).
--       Ele já traz TODOS os catálogos preenchidos — você não precisa criar nenhum deles.
--    2. Troque os placeholders <ENTRE_CHEVRONS> pelos seus valores.
--    3. Rode este arquivo contra o banco e confira com as queries do final.
--
--  A ORDEM DOS BLOCOS IMPORTA. Cada bloco depende do anterior por chave estrangeira:
--
--        meta  ->  atividade  ->  orcamento_atividade
--                      |
--                      +-------->  planejamento_atividade
--        funcionario  ->  funcionario_custo
--                     ->  rateio_planejado
--        (orcamento_rubrica depende só do plano)
--
--  Rodar fora de ordem gera erro de constraint.
--
-- ---------------------------------------------------------------------------------------------
--  OS SEUS IDs (confira no banco depois de restaurar o dump)
-- ---------------------------------------------------------------------------------------------
--
--    SELECT id, nome, tipo FROM ati_camf_instituicao;
--    SELECT id, instituicao_id, nome, tipo_plano FROM ati_camf_plano;
--
--  Para a {{ATI}}, no dump que acompanha este arquivo:
--
--    instituicao_id = {{INST}}    {{ATI}}
{{LINHAS_PLANO}}
--    regiao_id      = {{REGIAO}}    {{REGIAO_ROTULO}}
--
-- ---------------------------------------------------------------------------------------------
--  A FAIXA DE IDs DA SUA ATI  ⚠️  LEIA ANTES DE GERAR QUALQUER id
-- ---------------------------------------------------------------------------------------------
--
--  Cada ATI tem um BLOCO DE MILHÃO reservado. Todo id que você gerar precisa estar dentro dele:
--
--        ADAI     bloco 1  ->  1000001, 1000002, ...
--        NACAB    bloco 2  ->  2000001, 2000002, ...
--        Guaicuy  bloco 4  ->  4000001, 4000002, ...
--        IBGP     bloco 5  ->  5000001, 5000002, ...
--
--  NUNCA use AUTO_INCREMENT nestas tabelas — informe o id explicitamente, sempre. Se duas ATIs
--  deixarem o banco escolher, os blocos se misturam e não há como separar depois.
--
--  Este modelo já vem com o bloco {{B}} ({{ATI}}) nos exemplos — é o bloco da sua ATI.
--
-- =============================================================================================


-- =============================================================================================
--  BLOCO 1 · METAS
-- =============================================================================================
--  As metas do seu plano de trabalho, com a numeração EXATA que está no seu documento.
--
--  codigo_local: aceita texto — '4', 'MA07', 'PI-2'. Use o que está no seu plano, sem traduzir.
--  Chave única: (plano_id, codigo_local) — não repita o mesmo código dentro do mesmo plano.
--
--  ⚠️ A numeração é LOCAL ao seu plano. A meta 1 da sua ATI não é a meta 1 de outra — a CAMF não
--     compara metas entre ATIs pelo número.

INSERT INTO ati_orc_meta
  (id, plano_id, codigo_local, descricao, observacao, dt_criacao, dt_atualizacao)
VALUES
  ({{B}}000001, {{PLANO}}, '<CODIGO_META>', '<DESCRICAO DA META, COMO ESTA NO PLANO DE TRABALHO>',
   NULL, NOW(), NOW()),
  ({{B}}000002, {{PLANO}}, '<CODIGO_META>', '<DESCRICAO DA META>', NULL, NOW(), NOW());


-- =============================================================================================
--  BLOCO 2 · ATIVIDADES
-- =============================================================================================
--  As atividades que cumprem as metas acima.
--
--  ⚠️ REGRA DE OURO: uma atividade pertence a UMA meta só. meta_id é obrigatório — sem ele a
--     atividade não entra. É o que permite responder "quanto custou a meta 7?".
--
--  Chave única: (plano_id, descricao)
--
--  FKs que JÁ VÊM PREENCHIDAS no dump (não crie, só referencie):
--
--    situacao_atividade_id       1=Planejada  2=Em execução  3=Finalizada  4=Outro
--    classificacao_atividade_id  1=Fim        2=Apoio        3=Gestão
--    regiao_id                   1=R1  2=R2  3=R3  4=R4  5=R5   (opcional)
--
--    ⚠️  SE VOCÊ PREENCHER `regiao_id`, ELE TEM DE SER A REGIÃO DO `plano_id` DA MESMA LINHA.
--        O sistema recusa a contradição e diz qual é a região de cada um. As regiões dos seus
--        planos estão listadas no cabeçalho deste arquivo, ao lado de cada `plano_id`.
--        Pode deixar em branco: com um plano por região, a região é dedutível do plano.
--
--  codigo: opcional no banco, mas MANDE SEMPRE — é como a CAMF liga a atividade ao seu plano,
--          e é o mesmo código que pedimos no arquivo de espaço participativo.

INSERT INTO ati_orc_atividade
  (id, plano_id, meta_id, regiao_id, codigo, dt_inicio, dt_fim,
   descricao, descricao_metodologica,
   situacao_atividade_id, classificacao_atividade_id,
   indica_ausencia_produto, indica_ausencia_indicador,
   observacao, dt_criacao, dt_atualizacao)
VALUES
  ({{B}}000001, {{PLANO}}, {{B}}000001, {{REGIAO}}, '<CODIGO_ATIVIDADE>', '2026-05-01', '2027-05-31',
   '<DESCRICAO DA ATIVIDADE>', '<COMO A ATIVIDADE E EXECUTADA — opcional, pode ser NULL>',
   1, 1,
   0, 0,
   NULL, NOW(), NOW()),

  ({{B}}000002, {{PLANO}}, {{B}}000002, {{REGIAO}}, '<CODIGO_ATIVIDADE>', '2026-05-01', '2027-05-31',
   '<DESCRICAO DA ATIVIDADE>', NULL,
   1, 2,
   0, 0,
   NULL, NOW(), NOW()),

  -- Atividade de gestão: o que a marca como tal é classificacao_atividade_id = 3
  -- (1 = Fim, 2 = Apoio, 3 = Gestão). Não há coluna booleana para isso.
  ({{B}}000003, {{PLANO}}, {{B}}000001, {{REGIAO}}, '<CODIGO_ATIVIDADE>', '2026-05-01', '2027-05-31',
   '<DESCRICAO DA ATIVIDADE DE GESTAO>', NULL,
   1, 3,
   1, 1,
   NULL, NOW(), NOW());


-- =============================================================================================
--  BLOCO 3 · ORÇAMENTO POR RUBRICA  (o orçamento do PLANO, por tipo de despesa)
-- =============================================================================================
--  ⚠️ GRANULARIDADE MENSAL. Era semestre no ciclo anterior — agora é ano + mês. Nenhum script no
--     formato antigo roda aqui sem edição. Motivo: a Ernst & Young confere mês a mês.
--
--  Chave única: (plano_id, ano, mes, nivel_3)
--
--  nivel_1 / nivel_2 / nivel_3  = a SUA taxonomia de rubrica, como você a chama.
--                                 Só nivel_3 é obrigatório e entra na chave única.
--  rubrica_padrao_id            = a classificação da CAMF que corresponde à sua rubrica.
--                                 É o que permite comparar ATIs que usam nomes diferentes.
--
--  Rubricas da CAMF que já vêm no dump (SELECT id, nome FROM ati_camf_rubrica_padrao):
--     1 Alimentação            10 Proventos líquido      18 Outros
--     2 Espaços Participativos 11 Benefícios a empregados 19 Fundo de reserva
--     3 Material permanente    12 Provisão temporária     20 Provisionamento rescisão - saldo
--     4 Consultorias           14 Provisionamento rescisão 21 Descontos empregados
--     5 Material de Consumo    15 COFINS s/ aplicação     99 Total RH
--     6 Serviços               16 Proventos bruto        100 Serviços Terceirizados
--     8 Transporte             17 Encargos patronal      101 Despesas Intercorrentes
--     9 Viagens                 7 Encargos empregado+patronal
--
--  ⚠️ Uma linha POR MÊS. O exemplo abaixo mostra 3 meses de uma rubrica; o seu arquivo terá uma
--     linha para cada mês de vigência, para cada rubrica.

INSERT INTO ati_orc_orcamento_rubrica
  (id, plano_id, ano, mes, nivel_1, nivel_2, nivel_3,
   rubrica_padrao_id, valor, valor_nao_alocado_atividades, observacao,
   dt_criacao, dt_atualizacao)
VALUES
  ({{B}}000001, {{PLANO}}, 2026, 5, '<NIVEL_1>', '<NIVEL_2>', '<NOME DA SUA RUBRICA>',
   6, 10000.00, 0.00, NULL, NOW(), NOW()),
  ({{B}}000002, {{PLANO}}, 2026, 6, '<NIVEL_1>', '<NIVEL_2>', '<NOME DA SUA RUBRICA>',
   6, 10000.00, 0.00, NULL, NOW(), NOW()),
  ({{B}}000003, {{PLANO}}, 2026, 7, '<NIVEL_1>', '<NIVEL_2>', '<NOME DA SUA RUBRICA>',
   6, 10000.00, 0.00, NULL, NOW(), NOW()),

  -- Outra rubrica, mesmo mês
  ({{B}}000004, {{PLANO}}, 2026, 5, 'PESSOAL', '<NIVEL_2>', '<NOME DA SUA RUBRICA DE PESSOAL>',
   16, 45000.00, 0.00, NULL, NOW(), NOW());


-- =============================================================================================
--  BLOCO 4 · ORÇAMENTO POR ATIVIDADE  (o MESMO dinheiro, visto por atividade)
-- =============================================================================================
--  ⚠️ ESTA TABELA E A ANTERIOR DESCREVEM O MESMO ORÇAMENTO. Uma o vê por tipo de despesa, a outra
--     por atividade. Cada uma soma o valor contratado do plano. SOMAR AS DUAS CONTA EM DOBRO.
--
--  Chave única: (atividade_id, rubrica_padrao_id, ano, mes)
--
--  Se o seu plano dá o total por atividade/mês SEM quebrar por rubrica, use uma rubrica genérica
--  (18 = Outros) e registre isso na observação — fica explícito que o detalhamento está por fazer.

INSERT INTO ati_orc_orcamento_atividade
  (id, ano, mes, atividade_id, rubrica_padrao_id, valor, observacao,
   dt_criacao, dt_atualizacao)
VALUES
  ({{B}}000001, 2026, 5, {{B}}000001, 6, 3000.00, NULL, NOW(), NOW()),
  ({{B}}000002, 2026, 6, {{B}}000001, 6, 3000.00, NULL, NOW(), NOW()),
  ({{B}}000003, 2026, 5, {{B}}000002, 6, 4000.00, NULL, NOW(), NOW()),

  -- Sem quebra por rubrica no plano: usa "Outros" e explica na observação
  ({{B}}000004, 2026, 5, {{B}}000003, 18, 2500.00,
   '<Plano nao detalha por rubrica — valor total da atividade no mes>', NOW(), NOW());


-- =============================================================================================
--  BLOCO 5 · FUNCIONÁRIOS
-- =============================================================================================
--  A pessoa. ⚠️ O banco NÃO guarda nome de funcionário, de propósito — só o código interno que a
--  sua ATI já usa.
--
--  Chave única: (instituicao_id, identificador)
--
--  tipo_demissao_id: OPCIONAL, só para quem foi desligado. O catálogo JÁ VEM no dump:
--     1 Sem justa causa - aviso indenizado    5 Justa causa
--     2 Sem justa causa - aviso trabalhado    6 Acordo entre empregador e empregado
--     3 Pedido de demissão - aviso trabalhado 7..9 (ver SELECT abaixo)
--     4 Pedido de demissão - aviso dispensado
--     SELECT id, nome FROM ati_camf_tipo_demissao;
--
--  saldo_anterior_*: o que veio do ciclo anterior. Se não houver, mande 0.00 (não deixe NULL).

INSERT INTO ati_orc_funcionario
  (id, instituicao_id, identificador, dt_contratacao, dt_demissao, tipo_demissao_id,
   saldo_anterior_13, saldo_anterior_ferias, saldo_anterior_rescisao, saldo_anterior_total,
   observacao, dt_criacao, dt_atualizacao)
VALUES
  -- Funcionário ativo: dt_demissao e tipo_demissao ficam NULL
  ({{B}}000001, {{INST}}, '<CODIGO_INTERNO_DA_PESSOA>', '2026-05-04', NULL, NULL,
   0.00, 0.00, 0.00, 0.00, NULL, NOW(), NOW()),

  -- Funcionário desligado: preencher data E tipo
  ({{B}}000002, {{INST}}, '<CODIGO_INTERNO_DA_PESSOA>', '2026-05-04', '2026-11-30', 1,
   0.00, 0.00, 0.00, 0.00, NULL, NOW(), NOW());


-- =============================================================================================
--  BLOCO 6 · CUSTO PLANEJADO DE CADA PESSOA, POR MÊS
-- =============================================================================================
--  Uma linha por funcionário/mês, com a folha PLANEJADA. O par realizado é
--  ati_acomp_funcionario_pagamento, que você já envia hoje.
--
--  Chave única: (funcionario_id, ano, mes)
--
--  FKs que JÁ VÊM no dump:
--    cargo_padrao_id      SELECT id, nome FROM ati_camf_cargo_padrao;       (23 cargos)
--    cbo_id               SELECT id, cbo, nome FROM ati_camf_cbo;           (2.694 códigos)
--    classificacao_rh_id  1=Fim 2=Apoio 3=Gestão 4=Apoio e fim 5=Apoio e Gestão
--
--  cargo: o nome do cargo como VOCÊ o chama (texto livre).
--  perc_atuacao_acordo: quanto do tempo da pessoa é dedicado ao acordo (0 a 100).
--
--  ⚠️ São ~40 colunas de folha. Todas NOT NULL — mande 0.00 no que não se aplica, nunca NULL.

INSERT INTO ati_orc_funcionario_custo
  (id, funcionario_id, ano, mes, carga_horaria, cargo, indica_chefia,
   cargo_padrao_id, cbo_id, perc_atuacao_acordo, departamento, equipe, classificacao_rh_id,
   salario_base_bruto, gratificacao_comissao_bruto, outros_proventos_bruto, total_proventos_bruto,
   inss_empregado, irrf, plano_odontologico_empregado, plano_saude_empregado,
   seguro_vida_empregado, vale_alimentacao_empregado, vale_transporte_empregado,
   outros_descontos_empregado, total_proventos_liquido,
   plano_odontologico_empresa, plano_saude_empresa, seguro_vida_empresa,
   vale_alimentacao_empresa, vale_transporte_empresa, outros_descontos_empresa,
   inss_patronal, inss_terceiros, inss_rat, fgts, multa_fgts, pis_folha,
   total_proventos_salario, n13_salario_bruto_com_encargos, n_1_3_ferias_bruto_com_encargos,
   aviso_previo_proporcional, aviso_previo_bruto_com_encargos,
   observacao, dt_criacao, dt_atualizacao)
VALUES
  ({{B}}000001, {{B}}000001, 2026, 5, 220, '<NOME DO CARGO NA SUA ATI>', 0,
   2, 715, 100.00, '<DEPARTAMENTO>', '<EQUIPE>', 1,
   5000.00, 0.00, 0.00, 5000.00,
   550.00, 120.00, 0.00, 0.00,
   0.00, 0.00, 0.00,
   0.00, 4330.00,
   0.00, 0.00, 0.00,
   400.00, 200.00, 0.00,
   1000.00, 290.00, 100.00, 400.00, 0.00, 50.00,
   5000.00, 416.67, 138.89,
   0.00, 0.00,
   NULL, NOW(), NOW());


-- =============================================================================================
--  BLOCO 7 · RATEIO DE RH ENTRE OS PLANOS
-- =============================================================================================
--  Quanto de cada pessoa é de cada plano. Fixo para o ciclo — se mudar de verdade, edite a linha.
--
--  Chave única: (funcionario_id, plano_id)
--
--  ⚠️ OS PERCENTUAIS PODEM NÃO SOMAR 100%. O que falta normalmente é a fatia do plano "Processo",
--     financiado por processo judicial à parte, que a CAMF não acompanha.
--     Exemplo real: 62% Anexo I.1 + 8% Remanescente + 30% Processo.
--     NÃO "corrija" para fechar em 100.

INSERT INTO ati_orc_rateio_planejado
  (id, funcionario_id, plano_id, percentual, observacao, dt_criacao, dt_atualizacao)
VALUES
  ({{B}}000001, {{B}}000001, 4, 62.00, NULL, NOW(), NOW()),
  ({{B}}000002, {{B}}000001, 5,  8.00, '<Restante no plano Processo, fora do escopo da CAMF>',
   NOW(), NOW());


-- =============================================================================================
--  BLOCO 8 · HORAS PLANEJADAS POR ATIVIDADE  (opcional neste primeiro envio)
-- =============================================================================================
--  Carga horária prevista de cada pessoa em cada atividade, por mês. O par realizado é o
--  timesheet, que você já envia.
--
--  Chave única: (atividade_id, funcionario_id, ano, mes)
--
--  Se você não trabalha com esse planejamento hoje, PODE DEIXAR ESTE BLOCO DE FORA — combine com
--  a CAMF. Não é obrigatório no primeiro envio.

INSERT INTO ati_orc_planejamento_atividade
  (id, atividade_id, funcionario_id, ano, mes, carga_horaria, observacao,
   dt_criacao, dt_atualizacao)
VALUES
  ({{B}}000001, {{B}}000001, {{B}}000001, 2026, 5, 40.00, NULL, NOW(), NOW());


-- =============================================================================================
--  CONFERÊNCIA — rode depois de carregar
-- =============================================================================================

-- 1) Toda meta tem atividade? Meta com 0 pode ser meta sem execução prevista — ou vínculo faltando.
SELECT m.codigo_local, m.descricao, COUNT(a.id) AS qtd_atividades
FROM ati_orc_meta m
LEFT JOIN ati_orc_atividade a ON a.meta_id = m.id
WHERE m.plano_id = {{PLANO}}
GROUP BY m.id, m.codigo_local, m.descricao
ORDER BY m.codigo_local;

-- 2) A soma das rubricas bate com o valor contratado do plano?
SELECT p.nome,
       p.valor_contratado,
       SUM(o.valor)                        AS soma_rubricas,
       p.valor_contratado - SUM(o.valor)   AS diferenca
FROM ati_camf_plano p
JOIN ati_orc_orcamento_rubrica o ON o.plano_id = p.id
WHERE p.id = {{PLANO}}
GROUP BY p.id, p.nome, p.valor_contratado;

-- 3) A soma por atividade bate com a soma por rubrica? (devem dar o mesmo total)
SELECT
  (SELECT SUM(valor) FROM ati_orc_orcamento_rubrica WHERE plano_id = {{PLANO}})            AS por_rubrica,
  (SELECT SUM(oa.valor) FROM ati_orc_orcamento_atividade oa
     JOIN ati_orc_atividade a ON a.id = oa.atividade_id
    WHERE a.plano_id = {{PLANO}})                                                          AS por_atividade;

-- 4) Todos os ids estão dentro do bloco da sua ATI? (troque {{B}}000001/{{B}}999999 pelo seu bloco)
SELECT 'atividade' AS tabela, COUNT(*) AS fora_do_bloco
  FROM ati_orc_atividade
 WHERE plano_id = {{PLANO}} AND (id < {{B}}000001 OR id > {{B}}999999)
UNION ALL
SELECT 'meta', COUNT(*) FROM ati_orc_meta
 WHERE plano_id = {{PLANO}} AND (id < {{B}}000001 OR id > {{B}}999999)
UNION ALL
SELECT 'funcionario', COUNT(*) FROM ati_orc_funcionario
 WHERE instituicao_id = {{INST}} AND (id < {{B}}000001 OR id > {{B}}999999);
-- Todas as linhas devem retornar 0.


-- =============================================================================================
--  DÚVIDAS
-- =============================================================================================
--  Qualquer dúvida sobre um campo específico, fale com a coordenação de TI da CAMF. A
--  documentação completa (o que cada tabela e cada coluna significa) está no PDF que acompanha
--  este arquivo — blocos 5 e 6.
-- =============================================================================================
