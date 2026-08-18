# Planos de trabalho 2025-2027 — de onde vem cada valor contratado

> **Escrito em 2026-08-18**, junto com o cadastro das 3 ATIs que faltavam no banco (Fase 3 do
> plano de execução em `..\..\demandas.md`). Este documento existe por um motivo específico:
> **`ati_camf.plano` não tem coluna `observacao`**, então a proveniência de cada valor não cabe
> no banco. Ela mora aqui.
>
> Não criar essa coluna foi decisão deliberada: uma coluna nova em `plano` apareceria no apêndice
> do `.docx` que vai para as ATIs e quebraria o critério de diff-zero da Fase 1.

O cadastro é feito por `manage.py cadastrar_atis_2025_2027` (idempotente). Os mesmos textos de
origem estão repetidos no docstring do comando — quem for reexecutar não precisa vir até aqui.

---

## Os 8 planos no banco

| id | Instituição | Plano | `tipo_plano` | `valor_contratado` |
|---|---|---|---|---|
| 4 | NACAB (3) | Anexo I.1 - NACAB (R3) 2025-2027 | `anexo_i1` | 13.918.612,41 |
| 5 | NACAB (3) | Remanescente Acordo - NACAB (R3) 2025-2027 | `participacao_informada` | 1.963.610,49 |
| 6 | Guaicuy (2) | Anexo I.1 - Guaicuy (R4/R5) 2025-2027 | `anexo_i1` | 23.795.228,50 |
| 7 | Guaicuy (2) | Participação Informada - Guaicuy (R4/R5) 2025-2027 | `participacao_informada` | 15.065.000,00 |
| 8 | IBGP (4) | Anexo I.1 - IBGP (R1) 2025-2027 | `anexo_i1` | 7.496.024,58 |
| 9 | IBGP (4) | Participação Informada - IBGP (R1) 2025-2027 | `participacao_informada` | 3.601.629,78 |
| 10 | ADAI (5) | Anexo I.1 - ADAI (R2) 2025-2027 | `anexo_i1` | 7.918.104,06 |
| 11 | ADAI (5) | Participação Informada - ADAI (R2) 2025-2027 | `participacao_informada` | 3.652.077,82 |

Os ids 4 e 5 (NACAB) já existiam — vieram do `popular_nacab_orc_v2`, que lê as planilhas oficiais
de 31/07/2026. Os ids 6 a 11 nasceram em 18/08/2026, por auto-increment: `plano` é tabela que a
própria CAMF cria, **não** usa bloco de ID por ATI.

---

## IBGP — valor literal no plano

Os dois valores estão escritos no próprio plano do Anexo I.1, **página 48**:

> *"os quais totalizam R$ 7.496.024,58 destinados ao Anexo I.1 e R$ 3.601.629,78 ao projeto de
> Participação Informada"*

Confirmado em dois outros pontos: na **pág. 65** do mesmo documento e na **pág. 55** do plano de
Participação Informada, onde aparece como "montante global".

**Fonte**: `documentos-orcamento/IBGP/Plano de Trabalho anexo I.1 rev08.pdf` e
`Plano_de_Trabalho_Participacao_Informada _rev8.pdf`.

> ⚠️ Os PDFs do IBGP têm o **mesmo nome de arquivo** de documentos que já existiam em
> `documentos-equipe/Planos 2025-2027 - Paraopeba/`. Os que valem são os de
> `documentos-orcamento/IBGP/`.

Nada aqui é conta nossa: os dois números estão escritos, e somam o teto do contrato.

---

## ADAI — um valor literal, o outro por subtração

O plano da ADAI declara o **teto**:

> *"valor total máximo disponibilizado de R$ 11.570.181,88"*

e diz que a Participação Informada — **R$ 3.652.077,82** — representa **32%** do total.

A subtração dá o Anexo I.1:

```
11.570.181,88 − 3.652.077,82 = 7.918.104,06
```

Esse valor **também aparece no documento**, então a subtração é confirmação, não inferência.
Conferindo o percentual: 3.652.077,82 / 11.570.181,88 = 31,56%, que arredonda para os 32%
declarados.

**Fonte**: `documentos-orcamento/ADAI/20260708_ADAI_PT-I.1_V7.pdf` e
`20260708_ADAI_PT-PI_V7.pdf`.

---

## Guaicuy — 2 planos com valor global, não 4 por região

**Decisão do Paulo, 18/08/2026.** O Guaicuy é a única ATI com **duas regiões** (R4 e R5), e os
PDFs vêm separados por região — mas **os PDFs de R4 e R5 trazem o mesmo total**. Não há como
separar o contratado por região a partir deles.

Então ficam **2 planos** (um por tipo, cobrindo R4+R5), com o valor global:

- Anexo I.1 — **R$ 23.795.228,50**
- Participação Informada — **R$ 15.065.000,00**

A região de cada atividade não se perde: fica em **`ati_orc.atividade.regiao`**, FK que já existe
no schema desde 2026-08-09.

**Fonte**: `documentos-orcamento/Guacuy/` (a pasta chama-se `Guacuy`, sem o "i") —
`3.2_REVISÃO_2026_Plano de Trabalho_Anexo 1.1_R4 (2).pdf` / `_R5 (2).pdf` e
`3.1_REVISÃO_2026_Plano de Trabalho_Part Informada_R4 (1) (2).pdf` / `_R5 (1) (2).pdf`.

### Por que isso é diferente do ciclo anterior

No ciclo anterior o Guaicuy tinha **um plano por região**, com valores diferentes (R4 = 15,75 mi,
R5 = 30,75 mi). Se um dia a CAMF precisar voltar a separar o contratado por região, aí sim vira
4 planos — é mudança de dado, não de schema.

---

## O que NÃO foi cadastrado, e por quê

**Só `instituicao`, `instituicao_regiao` e `plano`.** Nada de `meta`, `atividade` nem
`orcamento_*` para Guaicuy, IBGP e ADAI.

Decisão do Paulo em 18/08/2026: **preencher o orçamento é responsabilidade da ATI.** Elas farão
isso pelo portal (Fase 2) ou por script SQL, a partir do `exemplo_orc.sql` que acompanha o dump
de cada uma.

A NACAB é a **exceção histórica** — o `ati_orc` dela foi populado pela CAMF a partir das
planilhas oficiais de 31/07, antes dessa decisão (`popular_nacab_orc_v2`). Não replicar.

---

## Nome e ID das instituições — de onde vieram

| id | Nome | Fonte |
|---|---|---|
| 2 | Guaicuy | Backup de produção `monitoramento-ati/backup_monitoramento_ati_2026-08-07.sql.gz`, linha literal do `INSERT INTO ati_camf_instituicao` |
| 3 | NACAB | Mesmo backup (já estava no banco local) |
| 4 | IBGP | `seed_demo.py` deste projeto — **não existe em produção ainda** |
| 5 | ADAI | `seed_demo.py` deste projeto — **não existe em produção ainda** |
| 6 | Cáritas Brasileira Regional Minas Gerais | Entidade Gestora, já estava no banco local |

Em produção o nome do Guaicuy é **"Guaicuy"**, sem o "Instituto". Usamos exatamente esse, para o
id e o nome baterem com o espelho que a própria ATI consulta.

**Aedas (id=1) não foi recriada** — fora do ciclo 2025-2027.

`perc_inss_terceiros = 0.0580` para as três, igual a Guaicuy e NACAB em produção (a Aedas é a
única com 0,0450, e está fora).

`instituicao_regiao.dt_inicio` é `NOT NULL`, então precisava de um valor: usamos os mesmos do
`seed_demo.py` — **2025-08-01** para o Guaicuy (coerente com a linha da NACAB que já estava no
banco) e **2026-03-05** para IBGP e ADAI, data do Termo de Compromisso que as trouxe para o ciclo.
São datas de vigência do vínculo, não valores financeiros; se a CAMF tiver a data exata em
documento, é só corrigir.
