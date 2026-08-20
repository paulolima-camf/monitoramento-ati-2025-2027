# Resultado da sessão prática com o Carlos — 2026-08-08 (atualizado 2026-08-09)

> Transcrição completa: [`reuniao_carlos_paulo.md`](reuniao_carlos_paulo.md). Roteiro de
> perguntas original (com as respostas incorporadas): [`reuniao_carlos_perguntas.md`](reuniao_carlos_perguntas.md).
> Este documento é a síntese final — já incorpora correções que o usuário fez em 2026-08-09 depois
> de revisar a primeira versão (marcadas onde relevante).

## Resumo em uma frase

A reunião confirmou a lista de tabelas de orçamento, resolveu praticamente todas as dúvidas
técnicas em aberto, e revelou um problema real de schema (anexo dentro de Participação Informada)
que já foi corrigido — e a prioridade mudou: em vez de esperar as ATIs mandarem script, **é a
CAMF quem vai popular `ati_orc.meta`/`atividade`** a partir dos planos de trabalho oficiais, pra
facilitar o trabalho delas.

## O que mudou no schema

### `atividade.anexo` — campo novo

`plano.tipo_plano` (Anexo I.1 / Participação Informada / Processo) não é granular o suficiente.
O Carlos explicou que atividades de Participação Informada frequentemente se referem a um anexo
específico (1.2, 1.3, 1.3+1.4), e a CAMF faz **análise trimestral de orçamento por anexo**,
inclusive dentro de Participação Informada. Sem esse campo, essa pergunta não tinha como ser
respondida pelo banco.

Implementado como campo único (não voltamos aos 4 booleanos que já tinham sido cortados — essa
parte da correção original continua certa), opcional, com os 7 valores da Nota Técnica 001/2024
(Anexo I.1, I.2, I.3, I.3 e I.4, Gestão, Participação Informada, PCT) — **catálogo confirmado
correto pelo usuário em 2026-08-09**, não é mais pendência. Campo nomeado `anexo` (não `eixo`,
como na primeira versão desta síntese — corrigido a pedido do usuário, nome mais direto).

### `atividade.regiao` — campo novo (correção do usuário, 2026-08-09)

Na reunião, o Carlos sugeriu em algum momento que `plano` deveria representar região. O usuário
**não concordou** com essa ideia — `plano` continua representando `tipo_plano` (Anexo I.1/
Participação Informada/Processo), sem mudança. Em vez disso, foi criado um campo **separado**
`regiao` (FK pro catálogo `ati_camf.regiao`, já existente) diretamente em `atividade` — dá acesso
direto à região (R1-R5) sem precisar resolver a cadeia `atividade → plano → instituição →
instituicao_regiao` (que tem vigência e é mais indireta). `anexo` e `regiao` são dois eixos de
classificação independentes, ambos direto na atividade.

### Blocos de ID pra IBGP e ADAI — decisão final, região como critério

Decidido ao vivo na reunião — **IBGP = bloco 6, ADAI = bloco 8** — mas o usuário pediu (2026-08-09)
pra verificar com dado real e propôs uma regra mais limpa: **o número do bloco segue o número da
região da ATI**. Verificamos direto no banco espelho de produção restaurado localmente (conectado
no DBeaver do usuário), cruzando bloco de ID com `instituicao_id` nas tabelas
`ati_acomp_fornecedor` e `ati_orc_funcionario`:

| Instituição | `instituicao_id` | Bloco confirmado | Região |
|---|---|---|---|
| Aedas | 1 | bloco 0 (< 1.000.000) | R1/R2 (antiga) |
| Guaicuy | 2 | bloco 4 (4.000.000-4.999.999) | R4/R5 |
| NACAB | 3 | bloco 2 (2.000.000-2.999.999) — **só esse bloco**, nenhum dado no 3 | R3 |

Isso **corrige** o que o Carlos disse de cabeça na reunião (que a NACAB usaria dois blocos) — o
dado real mostra só um bloco por ATI. Blocos 1, 3, 5, 6, 7, 8, 9+ estão **todos livres**.

**A regra "bloco = região" não bate com o histórico** (NACAB é R3 mas está no bloco 2 — o Carlos
confirmou que foi só "a próxima faixa disponível na época", nunca foi uma fórmula) — não dá pra
corrigir isso agora sem migrar todo o dado real da NACAB, custo alto pra zero ganho. **Decisão
final pras ATIs novas**:
- **IBGP = bloco 1** — é Região 1, bate com a regra nova, sem conflito (bloco 1 está livre).
- **ADAI = bloco 5** — é Região 2, mas bloco 2 já é da NACAB (dado real, colidiria). Optamos pelo
  próximo bloco livre (5, logo depois do bloco 4 da Guaicuy) em vez de forçar a regra região=bloco
  onde ela não cabe. Substitui tanto a sugestão original do Carlos (bloco 8) quanto a primeira
  tentativa de aplicar "bloco = região" (que teria colidido).

## O que entendi sobre como o processo funciona de verdade

### As ATIs têm um espelho do nosso banco — mas é estático, nunca atualiza (correção do usuário)

O Carlos revelou que cada ATI mantém uma cópia (espelho) do banco de dados da CAMF, só com os
dados da própria instituição, consultada antes de montar um script. **O usuário já sabia a
resposta completa pra isso** (não precisa perguntar pro Rodrigo): as ATIs baixaram um dump **uma
vez, no início**, e **nunca atualizam** — não é sincronização automática nem periódica, é uma
cópia estática e cada vez mais desatualizada. Plano pra reunião de amanhã: explicar essa situação
pro Rodrigo e **oferecer a oportunidade de espelhar o banco novo** quando as tabelas de ORC
estiverem populadas.

### As metas não são criadas pela ATI — e é a CAMF quem vai populá-las

Confirmado: as metas vêm prontas do plano de trabalho oficial — a ATI só aloca atividades a metas
que já existem, nunca cria uma meta nova. Isso valida o desenho de `ati_orc.meta` (chave única por
plano, não global). **Confirmado quem popula (usuário, 2026-08-09)**: é a própria CAMF (o usuário)
quem cadastra `ati_orc.meta` a partir dos planos de trabalho oficiais — não é algo que se espera
que a ATI mande por script. Os planos de trabalho das 4 ATIs já estão localizados (ver "Próximo
passo" abaixo) — essa é a prioridade agora, não esperar script de ninguém.

### O orçamento das ATIs já é mensal

A mudança de `semestre` pra `mes` não é problema — o Carlos confirmou que o orçamento que as ATIs
montam internamente já é mensal. A mudança é só de formato do script, não de processo.

### `indicador.meta_valor` foi renomeado de propósito

Não é bug — o usuário explicou ao vivo por que precisou de um nome diferente do `meta` original
(pra não colidir com a nova tabela `ati_orc.meta`), e o Carlos confirmou que não vê problema.

## Lista final de tabelas ORC

Confirmada indo tabela por tabela no admin com o Carlos:

**Usadas de verdade**: `atividade`, `meta`, `orcamento_atividade`, `orcamento_rubrica`,
`rateio_planejado`, `funcionario`, `funcionario_custo`, `planejamento_atividade` (esse último foi
achado durante a reunião — não estava na lista de candidatas antes).

**Confirmado não usadas**: `indicador`, `indicador_atividade` — só a NACAB preencheu uma vez, em
2023, não é obrigatório.

**Uso incerto**: `produto`, `produto_atividade` — mantidas no schema por segurança.

## O que aprendi sobre o portal (Fase 2, não implementar ainda)

Mostrei o protótipo do portal de upload (`portal_ati_prototipo`) e o Carlos deu um feedback que
muda o desenho da Fase 2:

- **ATIs antigas (Guaicuy, NACAB) devem continuar mandando script** — não faz sentido forçar
  migração pra quem já tem processo rodando.
- **ATIs novas (IBGP principalmente, tem menos estrutura de TI que a ADAI)** são o público real
  do portal self-service.
- **Validação em tempo real é obrigatória** — erro tem que aparecer na hora, não falhar
  silenciosamente.
- **Precisa de um fluxo de correção, mas restrito**: cenário real do Carlos — a CAMF cruza os
  lançamentos com o relatório mensal da Ernst & Young (auditoria) e às vezes acha divergência
  (erro material, tipo R$800 lançado como R$8.000). Hoje isso vira um novo script de correção. No
  portal, a ideia é permitir editar só alguns campos (descrição, fornecedor, valor, rubrica) —
  **nunca a data de pagamento**, travada pelo prazo de envio (dia 25 do mês seguinte).

## O que ainda não sabemos

- Se `anexo` vai precisar se propagar pra `orcamento_atividade`/`orcamento_rubrica` também, ou se
  filtrar por `atividade.anexo` já resolve a consulta trimestral da CAMF.
- O conteúdo exato do plano de trabalho de cada ATI ainda não foi lido linha a linha pelo Claude —
  os arquivos estão localizados (ver abaixo), falta extrair as metas de fato.

## Próximo passo — populamos o banco, não esperamos a ATI

**Prioridade mudou (usuário, 2026-08-09)**: em vez de esperar as ATIs mandarem script de
orçamento, a CAMF vai popular `ati_orc.meta` (e possivelmente `atividade`) diretamente, usando os
planos de trabalho oficiais como fonte. Documentos já localizados no repositório de referência,
`documentos-equipe\Planos 2025-2027 - Paraopeba\`:

- **IBGP** (R1): `Plano de Trabalho anexo I.1 rev08.pdf` + `Plano_de_Trabalho_Participacao_Informada _rev8.pdf`
- **NACAB** (R3): `ATI Paraopeba Nacab_Plano_Anexo I.1_2025.pdf` + `ATI Paraopeba
  Nacab_Remanescente Acordo_2025.pdf` — **conferido em 2026-08-12, direto na pasta**: são os
  únicos 2 documentos de plano da NACAB, nenhuma revisão mais recente encontrada (a pasta
  `Ajustado_Pós_Revisão_METAS\` não tem nada da NACAB — corrige a linha anterior desta síntese,
  que agrupava errado "Guaicuy + NACAB" nessa pasta).
- **Guaicuy** (R4/R5, revisão mais recente): pasta `Ajustado_Pós_Revisão_METAS\`,
  `3.2_REVISÃO_2026_Plano de Trabalho_Anexo 1.1_R4 (2).pdf` + `_R5 (2).pdf`, `3.1_REVISÃO_2026_Plano
  de Trabalho_Part Informada_R4 (1) (2).pdf` + `_R5 (1) (2).pdf` — Guaicuy sozinha cobre as duas
  regiões, R4 e R5, um plano pra cada.
- **ADAI** (R2): também em `Ajustado_Pós_Revisão_METAS\`, `20260708_ADAI_PT-I.1_V7.pdf` +
  `20260708_ADAI_PT-PI_V7.pdf`

Todos já têm texto extraído (subpasta `_txt\`, mesmo nome com `.txt`) — não precisa reabrir PDF.

Reunião com o Rodrigo (NACAB) marcada pra **2026-08-12** (amanhã, confirmado pelo usuário em
2026-08-11/12), com foco em: explicar a situação do
espelho (já sabemos a resposta, não é mais pergunta aberta) e validar a lista de tabelas ORC do
ponto de vista de quem escreve o script. Perguntas atualizadas em `perguntas.md`.
**Plano pra essa reunião (usuário, 2026-08-12)**: chegar com o `ati_orc` da NACAB já populado e
um login funcional pra ela, pra mostrar algo concreto rodando — ver `demandas.md`, "🎯 Próximos
passos — entrega de ORC".
