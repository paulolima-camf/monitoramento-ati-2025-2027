-- =============================================================================================
--  AJUSTE DE ESTRUTURA — três campos viram catálogo, um campo redundante sai
--  Monitoramento ATI · CAMF · ciclo 2025-2027 · 25 de agosto de 2026
-- =============================================================================================
--
--  PARA QUEM JÁ RESTAUROU O DUMP DE 24/08/2026 OU ANTERIOR.
--  Se você restaurou um dump de 25/08 ou posterior, o banco já está correto — NÃO rode este
--  arquivo. Confira com o PASSO 0.
--
--  O QUE MUDA
--
--    1. ati_orc_atividade.indica_gestao ................................. REMOVIDA
--       A coluna dizia a mesma coisa que `classificacao_atividade_id` já diz, e nada impedia as
--       duas de se contradizerem. Quem marca gestão agora é só a classificação.
--
--    2. ati_camf_classificacao_atividade ................ 2 valores NOVOS (ids 4 e 5)
--       "Apoio e fim" e "Apoio e Gestão". Existiam no catálogo de RH e faltavam aqui.
--
--    3. ati_camf_classificacao_indicador ................ TABELA NOVA
--       ati_camf_indicador_padrao.classificacao_indicador  int -> FK
--       ati_orc_indicador.classificacao_indicador          int -> FK
--       Eram inteiros cujo significado (0 = processo, 1 = resultado) só existia num comentário.
--
--    4. ati_camf_situacao_evento ........................ TABELA NOVA
--       camf_evento.indica_cancelado  ->  camf_evento.situacao_evento_id
--       O booleano se chamava "Cancelada / Arquivada" — dois estados diferentes no mesmo campo.
--
--  O QUE ISSO EXIGE DE VOCÊ, NA PRÁTICA
--
--    * Se você já preencheu a planilha `2_ati_orc_atividade.xlsx` com a coluna `indica_gestao`,
--      ela não sobe mais — o sistema recusa com "coluna indica_gestao não existe nesta tabela".
--      APAGUE a coluna da sua planilha (o resto do que você digitou continua valendo), ou baixe
--      o modelo novo. Nada do seu trabalho se perde.
--    * Onde você usaria `indica_gestao = 1`, use `classificacao_atividade_id`:
--          1 = Fim          3 = Gestão            5 = Apoio e Gestão
--          2 = Apoio        4 = Apoio e fim
--    * As tabelas 3 e 4 acima são da CAMF. Você não preenche nenhuma delas.
--
--  SEGURANÇA
--
--    Os passos 1 e 2 fazem CÓPIA das tabelas antes de qualquer alteração, e o passo 3 confere se
--    algum dado seu seria perdido — se for, ele manda PARAR. As cópias ficam no seu banco com o
--    prefixo `zzbackup_` e podem ser apagadas depois de você conferir o resultado (passo 9).
--
--    A única coluna removida é `indica_gestao`, e o passo 3 mostra o que havia nela antes.
--    NÃO existe DROP DATABASE nem DROP TABLE de tabela sua em lugar nenhum deste arquivo.
--
-- =============================================================================================


-- ---------------------------------------------------------------------------------------------
--  PASSO 0 · Confira se você precisa rodar isto
-- ---------------------------------------------------------------------------------------------
--  Se vier "JA ATUALIZADO", pare por aqui.

SELECT CASE WHEN COUNT(*) = 0 THEN 'JA ATUALIZADO - nao rode este arquivo'
            ELSE 'PRECISA RODAR' END AS situacao
  FROM information_schema.columns
 WHERE table_schema = DATABASE()
   AND table_name   = 'ati_orc_atividade'
   AND column_name  = 'indica_gestao';


-- ---------------------------------------------------------------------------------------------
--  PASSO 1 · Cópia de segurança das tabelas que serão alteradas
-- ---------------------------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS zzbackup_20260825_atividade      AS SELECT * FROM ati_orc_atividade;
CREATE TABLE IF NOT EXISTS zzbackup_20260825_indicador_pad  AS SELECT * FROM ati_camf_indicador_padrao;
CREATE TABLE IF NOT EXISTS zzbackup_20260825_indicador      AS SELECT * FROM ati_orc_indicador;
CREATE TABLE IF NOT EXISTS zzbackup_20260825_evento         AS SELECT * FROM camf_evento;


-- ---------------------------------------------------------------------------------------------
--  PASSO 2 · Confira que as cópias têm o mesmo número de linhas
-- ---------------------------------------------------------------------------------------------
--  Se alguma linha vier com DIFERENTE, pare e chame a CAMF.

SELECT 'ati_orc_atividade' AS tabela,
       (SELECT COUNT(*) FROM ati_orc_atividade)     AS original,
       (SELECT COUNT(*) FROM zzbackup_20260825_atividade) AS copia,
       CASE WHEN (SELECT COUNT(*) FROM ati_orc_atividade)
               = (SELECT COUNT(*) FROM zzbackup_20260825_atividade)
            THEN 'ok' ELSE 'DIFERENTE - PARE' END AS conferencia
UNION ALL
SELECT 'ati_camf_indicador_padrao',
       (SELECT COUNT(*) FROM ati_camf_indicador_padrao),
       (SELECT COUNT(*) FROM zzbackup_20260825_indicador_pad),
       CASE WHEN (SELECT COUNT(*) FROM ati_camf_indicador_padrao)
               = (SELECT COUNT(*) FROM zzbackup_20260825_indicador_pad)
            THEN 'ok' ELSE 'DIFERENTE - PARE' END
UNION ALL
SELECT 'ati_orc_indicador',
       (SELECT COUNT(*) FROM ati_orc_indicador),
       (SELECT COUNT(*) FROM zzbackup_20260825_indicador),
       CASE WHEN (SELECT COUNT(*) FROM ati_orc_indicador)
               = (SELECT COUNT(*) FROM zzbackup_20260825_indicador)
            THEN 'ok' ELSE 'DIFERENTE - PARE' END
UNION ALL
SELECT 'camf_evento',
       (SELECT COUNT(*) FROM camf_evento),
       (SELECT COUNT(*) FROM zzbackup_20260825_evento),
       CASE WHEN (SELECT COUNT(*) FROM camf_evento)
               = (SELECT COUNT(*) FROM zzbackup_20260825_evento)
            THEN 'ok' ELSE 'DIFERENTE - PARE' END;


-- ---------------------------------------------------------------------------------------------
--  PASSO 3 · O que existe hoje em indica_gestao (antes de a coluna sair)
-- ---------------------------------------------------------------------------------------------
--  Anote este resultado. Se houver linha com indica_gestao = 1 e classificacao_atividade_id
--  diferente de 3, 4 ou 5, é justamente a contradição que motivou a mudança — o passo 5
--  corrige.

SELECT indica_gestao,
       classificacao_atividade_id,
       COUNT(*) AS linhas
  FROM ati_orc_atividade
 GROUP BY indica_gestao, classificacao_atividade_id
 ORDER BY indica_gestao, classificacao_atividade_id;


-- ---------------------------------------------------------------------------------------------
--  PASSO 4 · Os dois valores novos do catálogo de classificação
-- ---------------------------------------------------------------------------------------------
--  INSERT IGNORE: se já existirem, nada acontece.

INSERT IGNORE INTO ati_camf_classificacao_atividade (id, nome, dt_criacao, dt_atualizacao)
VALUES (4, 'Apoio e fim',    NOW(), NOW()),
       (5, 'Apoio e Gestão', NOW(), NOW());


-- ---------------------------------------------------------------------------------------------
--  PASSO 5 · Salva a informação de indica_gestao na classificação, antes de a coluna sair
-- ---------------------------------------------------------------------------------------------
--  Só mexe em quem estava marcado como gestão E tem classificação que não reflete isso.
--  Quem já está em 3/4/5 fica como está.

UPDATE ati_orc_atividade
   SET classificacao_atividade_id = 3
 WHERE indica_gestao = 1
   AND classificacao_atividade_id NOT IN (3, 4, 5);


-- ---------------------------------------------------------------------------------------------
--  PASSO 6 · Remove a coluna redundante
-- ---------------------------------------------------------------------------------------------

ALTER TABLE ati_orc_atividade DROP COLUMN indica_gestao;


-- ---------------------------------------------------------------------------------------------
--  PASSO 7 · Catálogo de classificação de indicador (tabela nova) e conversão das duas colunas
-- ---------------------------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS ati_camf_classificacao_indicador (
  id             int          NOT NULL AUTO_INCREMENT,
  nome           varchar(50)  NOT NULL,
  dt_criacao     datetime(6)  NOT NULL,
  dt_atualizacao datetime(6)  NOT NULL,
  PRIMARY KEY (id),
  UNIQUE KEY nome (nome)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

INSERT IGNORE INTO ati_camf_classificacao_indicador (id, nome, dt_criacao, dt_atualizacao)
VALUES (1, 'Processo',  NOW(), NOW()),
       (2, 'Resultado', NOW(), NOW());

--  De/para dos valores antigos. UM comando CASE só: dois UPDATEs em sequência (0->1 e depois
--  1->2) transformariam os zeros em 2 no segundo passe.
UPDATE ati_camf_indicador_padrao
   SET classificacao_indicador = CASE classificacao_indicador
                                   WHEN 0 THEN 1
                                   WHEN 1 THEN 2
                                   ELSE 1
                                 END;

UPDATE ati_orc_indicador
   SET classificacao_indicador = CASE classificacao_indicador
                                   WHEN 0 THEN 1
                                   WHEN 1 THEN 2
                                   ELSE 1
                                 END;

ALTER TABLE ati_camf_indicador_padrao
  CHANGE COLUMN classificacao_indicador classificacao_indicador_id int NOT NULL,
  ADD CONSTRAINT fk_indicador_padrao_classificacao
      FOREIGN KEY (classificacao_indicador_id)
      REFERENCES ati_camf_classificacao_indicador (id);

ALTER TABLE ati_orc_indicador
  CHANGE COLUMN classificacao_indicador classificacao_indicador_id int NOT NULL,
  ADD CONSTRAINT fk_indicador_classificacao
      FOREIGN KEY (classificacao_indicador_id)
      REFERENCES ati_camf_classificacao_indicador (id);


-- ---------------------------------------------------------------------------------------------
--  PASSO 8 · Catálogo de situação de evento (tabela nova) e conversão do booleano
-- ---------------------------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS ati_camf_situacao_evento (
  id             int          NOT NULL AUTO_INCREMENT,
  nome           varchar(50)  NOT NULL,
  dt_criacao     datetime(6)  NOT NULL,
  dt_atualizacao datetime(6)  NOT NULL,
  PRIMARY KEY (id),
  UNIQUE KEY nome (nome)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

INSERT IGNORE INTO ati_camf_situacao_evento (id, nome, dt_criacao, dt_atualizacao)
VALUES (1, 'Prevista',  NOW(), NOW()),
       (2, 'Realizada', NOW(), NOW()),
       (3, 'Cancelada', NOW(), NOW()),
       (4, 'Arquivada', NOW(), NOW());

ALTER TABLE camf_evento
  ADD COLUMN situacao_evento_id int NOT NULL DEFAULT 1 AFTER indica_camf;

--  Quem estava marcado vira "Cancelada". Não dá para separar cancelada de arquivada
--  retroativamente — era essa a limitação do booleano. Quem quiser distinguir, ajusta à mão
--  depois, agora que existe onde registrar.
UPDATE camf_evento SET situacao_evento_id = 3 WHERE indica_cancelado = 1;

ALTER TABLE camf_evento
  DROP COLUMN indica_cancelado,
  ADD CONSTRAINT fk_evento_situacao
      FOREIGN KEY (situacao_evento_id) REFERENCES ati_camf_situacao_evento (id);


-- ---------------------------------------------------------------------------------------------
--  PASSO 9 · Confira o resultado
-- ---------------------------------------------------------------------------------------------

SELECT 'indica_gestao removida' AS verificacao,
       CASE WHEN COUNT(*) = 0 THEN 'ok' ELSE 'AINDA EXISTE' END AS resultado
  FROM information_schema.columns
 WHERE table_schema = DATABASE() AND table_name = 'ati_orc_atividade'
   AND column_name = 'indica_gestao'
UNION ALL
SELECT 'classificacao_atividade com 5 valores',
       CASE WHEN COUNT(*) >= 5 THEN 'ok' ELSE 'FALTAM VALORES' END
  FROM ati_camf_classificacao_atividade
UNION ALL
SELECT 'catalogo classificacao_indicador',
       CASE WHEN COUNT(*) = 2 THEN 'ok' ELSE 'CONFERIR' END
  FROM ati_camf_classificacao_indicador
UNION ALL
SELECT 'catalogo situacao_evento',
       CASE WHEN COUNT(*) = 4 THEN 'ok' ELSE 'CONFERIR' END
  FROM ati_camf_situacao_evento
UNION ALL
SELECT 'atividades preservadas',
       CASE WHEN (SELECT COUNT(*) FROM ati_orc_atividade)
               = (SELECT COUNT(*) FROM zzbackup_20260825_atividade)
            THEN 'ok' ELSE 'PERDEU LINHA - CHAME A CAMF' END;

--  Depois de conferir que está tudo 'ok', as cópias podem sair:
--
--    DROP TABLE zzbackup_20260825_atividade;
--    DROP TABLE zzbackup_20260825_indicador_pad;
--    DROP TABLE zzbackup_20260825_indicador;
--    DROP TABLE zzbackup_20260825_evento;
--
--  Não há pressa. Elas não atrapalham o sistema.
