-- =============================================================================================
--  AJUSTE DE ESTRUTURA — ati_acomp_fornecedor: cnpj e cep viram TEXTO
--  Monitoramento ATI · CAMF · ciclo 2025-2027 · agosto/2026
-- =============================================================================================
--
--  PARA QUEM JÁ RESTAUROU UM DUMP ANTERIOR A 19/08/2026.
--  Se você restaurou o dump de 19/08 ou posterior, o banco já está correto — NÃO precisa rodar
--  este arquivo. Confira antes com a consulta do PASSO 0.
--
--  O QUE MUDA E POR QUÊ
--    ati_acomp_fornecedor.cnpj   bigint  ->  varchar(14)
--    ati_acomp_fornecedor.cep    int     ->  varchar(8)
--
--    1. O CNPJ é ALFANUMÉRICO desde 2026: os 12 primeiros caracteres passam a aceitar letras
--       (só os 2 dígitos verificadores continuam numéricos). Em coluna numérica, o formato novo
--       simplesmente não entra.
--    2. Nunca se faz conta com CNPJ, CPF ou CEP — são identificadores, não quantidades.
--    3. Como número, o ZERO À ESQUERDA SE PERDE: o CEP 01310-100 vira 1310100, e o CNPJ
--       01.234.567/0001-89 vira 1234567000189. Este script repõe esses zeros (PASSO 3).
--
--  ESTE ARQUIVO NÃO APAGA NADA. Não há DROP em lugar nenhum. Ele altera o tipo de duas colunas
--  e corrige os valores; nenhuma linha é removida.
--
--  RECOMENDAÇÃO: rode com o banco em backup, como qualquer alteração de estrutura. Se puder,
--  rode primeiro num banco de teste.
--
-- =============================================================================================


-- ---------------------------------------------------------------------------------------------
--  PASSO 0 · Confira se você precisa rodar isto
-- ---------------------------------------------------------------------------------------------
--  Se as duas linhas já vierem como varchar, PARE — seu banco já está atualizado.

SELECT table_name, column_name, column_type
  FROM information_schema.columns
 WHERE table_schema = DATABASE()
   AND table_name   = 'ati_acomp_fornecedor'
   AND column_name IN ('cnpj', 'cep');


-- ---------------------------------------------------------------------------------------------
--  PASSO 1 · Retrato do ANTES (guarde o resultado para conferir no fim)
-- ---------------------------------------------------------------------------------------------

SELECT COUNT(*)                                              AS total_fornecedores,
       SUM(CASE WHEN LENGTH(cnpj) < 14 THEN 1 ELSE 0 END)    AS cnpj_com_menos_de_14,
       SUM(CASE WHEN LENGTH(cep)  < 8  THEN 1 ELSE 0 END)    AS cep_com_menos_de_8
  FROM ati_acomp_fornecedor;

--  As duas últimas colunas são as linhas que PERDERAM zero à esquerda enquanto o campo era
--  numérico. O PASSO 3 repõe. Se der 0 nas duas, não havia nada a corrigir.


-- ---------------------------------------------------------------------------------------------
--  PASSO 2 · Mudar o tipo das colunas
-- ---------------------------------------------------------------------------------------------
--  O MySQL converte os números existentes em texto automaticamente. Nada é perdido aqui — os
--  zeros à esquerda já tinham sido perdidos antes, na carga.

ALTER TABLE ati_acomp_fornecedor
  MODIFY COLUMN cnpj VARCHAR(14) NOT NULL
    COMMENT 'CNPJ (14, alfanumérico desde 2026) ou CPF (11). Sem pontuação.';

ALTER TABLE ati_acomp_fornecedor
  MODIFY COLUMN cep VARCHAR(8) NOT NULL
    COMMENT 'CEP, 8 dígitos, com o zero à esquerda quando houver.';


-- ---------------------------------------------------------------------------------------------
--  PASSO 3 · Repor os zeros à esquerda
-- ---------------------------------------------------------------------------------------------

--  3.1 · CEP — sempre 8 dígitos. Não há ambiguidade.
UPDATE ati_acomp_fornecedor
   SET cep = LPAD(cep, 8, '0')
 WHERE cep REGEXP '^[0-9]+$'
   AND LENGTH(cep) < 8;

--  3.2 · CNPJ / CPF — aqui existe uma AMBIGUIDADE que o banco não resolve sozinho.
--
--    O campo guarda CNPJ (14 dígitos) ou CPF (11). Depois de passar por uma coluna numérica,
--    um valor de 13 dígitos pode ser um CNPJ que perdeu 1 zero — mas um valor de 10 pode ser
--    um CPF que perdeu 1 zero. A regra abaixo usa o comprimento:
--
--        12, 13 ou 14 dígitos  ->  é CNPJ   ->  completa com zeros até 14
--        11 ou menos           ->  é CPF    ->  completa com zeros até 11
--
--    Ela acerta em todo caso real, porque não existe CPF com mais de 11 dígitos. Ainda assim,
--    o PASSO 4 lista o que foi alterado para você conferir.

UPDATE ati_acomp_fornecedor
   SET cnpj = LPAD(cnpj, 14, '0')
 WHERE cnpj REGEXP '^[0-9]+$'
   AND LENGTH(cnpj) BETWEEN 12 AND 13;

UPDATE ati_acomp_fornecedor
   SET cnpj = LPAD(cnpj, 11, '0')
 WHERE cnpj REGEXP '^[0-9]+$'
   AND LENGTH(cnpj) < 11;


-- ---------------------------------------------------------------------------------------------
--  PASSO 4 · Conferência
-- ---------------------------------------------------------------------------------------------

--  4.1 · O tipo mudou? (as duas linhas devem dizer varchar)
SELECT column_name, column_type
  FROM information_schema.columns
 WHERE table_schema = DATABASE()
   AND table_name   = 'ati_acomp_fornecedor'
   AND column_name IN ('cnpj', 'cep');

--  4.2 · Sobrou algum valor com comprimento inválido? (deve vir VAZIO)
SELECT id, nome, cnpj, LENGTH(cnpj) AS tam_cnpj, cep, LENGTH(cep) AS tam_cep
  FROM ati_acomp_fornecedor
 WHERE LENGTH(cep) <> 8
    OR LENGTH(cnpj) NOT IN (11, 14)
 ORDER BY id;

--  Se aparecer alguma linha aqui, é um cadastro que já estava errado antes — vale conferir
--  contra a nota fiscal ou o documento de origem, porque o dado correto não está no banco.

--  4.3 · Nenhum fornecedor foi perdido — compare com o total do PASSO 1
SELECT COUNT(*) AS total_fornecedores FROM ati_acomp_fornecedor;

--  4.4 · A chave única (instituicao, cnpj) continua válida? (deve vir VAZIO)
--  Em tese, repor zeros poderia fazer dois cadastros distintos virarem o mesmo CNPJ.
SELECT instituicao_id, cnpj, COUNT(*) AS repetido
  FROM ati_acomp_fornecedor
 GROUP BY instituicao_id, cnpj
HAVING COUNT(*) > 1;


-- =============================================================================================
--  DEPOIS DE RODAR
--    Nos seus próximos scripts, mande os dois valores ENTRE ASPAS:
--
--        INSERT INTO ati_acomp_fornecedor (id, instituicao_id, cnpj, nome, cidade,
--                                          sigla_estado, cep, dt_criacao, dt_atualizacao)
--        VALUES (2000001, 3, '12345678000199', 'Grafica Regional Ltda',
--                'Paraopeba', 'MG', '35774000', NOW(), NOW());
--
--    Sem as aspas o MySQL até aceita, mas o zero à esquerda se perde de novo.
--
--  Dúvidas: coordenação de TI da CAMF.
-- =============================================================================================
