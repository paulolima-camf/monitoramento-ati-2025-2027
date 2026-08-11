# Reunião com o Carlos — terça-feira de manhã (~9h)

Roteiro só pra essa sessão prática — objetivo é rodar os scripts de orçamento juntos e sair com
respostas às perguntas abaixo. Pra perguntas de outras pessoas (Josi, Bárbara) ou que não
dependem do Carlos especificamente, ver [`perguntas.md`](perguntas.md) — esse aqui é só o recorte
do que precisa ser resolvido **com o Carlos, nessa reunião, antes do dia 17/08**.

Ordem sugerida: primeiro o bloco 🎯 (sem essas respostas a Fase 1 não fecha), depois o resto.

---

## 🎯 Bloco crítico — sem isso, orçamento não avança

### 1. Lista exata das tabelas de ORC que as ATIs mandam

Já em `perguntas.md` (C2). Candidatas: `atividade`, `meta`, `orcamento_atividade`,
`orcamento_rubrica`. Prováveis "não": `produto`, `produto_atividade`, `indicador`,
`indicador_atividade`. **Confirmar a lista exata.**

**Resposta:**
os scripts que a ATI envia estão em exemplo_envio

### 2. Como a ATI escreve `meta_id` em `atividade`? (achado novo, 2026-08-07)

**Contexto**: comparei nosso `ati_orc.atividade` com a tabela real de produção — a diferença
principal é que adicionamos `meta_id`, **obrigatório**, sem equivalente na tabela antiga. A ATI
nunca precisou informar isso antes.

**Pergunta**: como a ATI vai saber (e escrever no script) qual `meta_id` cada atividade pertence?
Ela vai consultar a tabela `ati_orc.meta` antes de montar o script? Isso precisa estar documentado
em algum lugar que a ATI acesse, ou é você quem vai preencher essa parte depois que a ATI manda o
resto?

**Resposta:**


### 3. Orçamento mensal (`mes`) em vez de semestral (`semestre`) — como isso muda o script?

**Contexto**: `orcamento_atividade` e `orcamento_rubrica` trocaram `semestre` por `mes` neste
ciclo (orçamento agora é mês a mês, não mais em blocos de 6 meses). **Isso significa que
literalmente nenhum script no formato antigo vai rodar contra o banco novo** — a coluna
`semestre` não existe mais.

**Pergunta**: como a ATI vai reportar isso na prática? Ela já tem o orçamento quebrado por mês
internamente (e é só uma questão de o script ter 12 linhas por rubrica em vez de 2), ou isso é
uma mudança de processo que ainda precisa ser combinada com as ATIs? Existe algum script de
exemplo, mesmo que rascunho, no formato novo?

**Resposta:**
Isso é um processo que vai ser combinado com as ATIs

### 4. Catálogos pequenos (cargo, CBO, categoria de atividade, rubrica...) — ✅ já corrigido, mas confirmar processo

**Contexto**: achado sério (ver `orcamento.md`, seção "Comparação com o schema de produção"):
nossos catálogos pequenos (`cargo_padrao`, `cbo`, `categoria_atividade`, `rubrica_padrao` etc.)
não tinham os mesmos números de ID que produção — um script real que referencia esses catálogos
por número podia gravar dado errado silenciosamente no banco novo, sem dar erro nenhum. **Já
corrigido em 2026-08-07**: os 11 catálogos foram recarregados com os IDs reais de produção.

**Pergunta (ainda vale confirmar)**: quando você recebe um script de uma ATI que referencia esses
catálogos por ID numérico, de onde vem esse número — a ATI consulta o banco de produção antes de
montar o script? Isso confirma que a correção que já fizemos é suficiente, e ajuda a saber se
precisamos repetir esse processo toda vez que um catálogo novo for criado (ex.: se algum dia
mudar algo em produção, precisamos re-sincronizar).

**Resposta:**

---

## Bloco importante — não trava a Fase 1, mas evita retrabalho

### 5. Campo `indicador.meta` virou `meta_valor` no banco novo — foi proposital?

**Contexto**: não achei nenhum comentário explicando essa mudança de nome. Um script real com
`INSERT INTO ati_orc_indicador (...,meta,...)` vai falhar contra o banco novo por causa disso.

**Pergunta**: você sabe se isso foi decisão de alguém, ou parece esquecimento? Se não houver
motivo forte, provavelmente vamos renomear de volta pra `meta` (compatibilidade).

**Resposta:**
Foi escolha

### 6. Bloco de ID pra IBGP e ADAI

Já em `perguntas.md` (C1). Nossa sugestão: **IBGP = bloco 1 (1.000.001–1.999.999), ADAI = bloco 3
(3.000.001–3.999.999)** — os dois blocos livres mais baixos, sem risco de colisão com dado real
existente (NACAB=2, Guaicuy=4). Confirmar se faz sentido ou se você já tinha outra coisa em mente.

**Resposta:**

### 7. Já existe (ou está sendo preparado) algum script de orçamento pro ciclo 2025-2027?

Já em `perguntas.md` (C3) — reforçando aqui porque é o próximo teste real que queremos fazer
assim que existir.

**Resposta:**

### 8. Passo manual em volta do script (antes/depois de rodar)

Já em `perguntas.md` (C4) — menos urgente, mas ajuda a desenhar a Fase 2 (telas de upload) depois.

**Resposta:**

### 9. Timesheet — `indica_rateio_padrao` com default invertido — ✅ já corrigido, mas confirmar o significado

**Contexto**: comparando `ati_acomp.timesheet` com produção, o campo `indica_rateio_padrao` tinha
`DEFAULT 1` aqui contra `DEFAULT 0` em produção. Confirmei com o script real do Guaicuy
(`exemplo_envio/`) que ele não preenche essa coluna — então era um bug real, não hipótese.
**Corrigido em 2026-08-08** (`default=0`, migration aplicada).

**Pergunta (só pra confirmar entendimento, não trava mais nada)**: o que esse campo significa na
prática — o que muda quando um timesheet "é rateio padrão" vs. quando não é?

**Resposta:**

---

## Depois da reunião

Voltar aqui, preencher as respostas, e avisar o Claude Code pra incorporar tudo em
`orcamento.md`, `demandas.md` e `perguntas.md`.
