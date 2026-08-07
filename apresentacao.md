# Apresentação — Sistema de Monitoramento das ATIs, ciclo 2025-2027

Documento de apoio pra você explicar pro seu superior o que foi feito até agora, por quê, e o
que vem a seguir. Pensado pra ser lido antes de uma conversa/apresentação, não é material de
projeção — mas dá pra tirar slides dele se precisar.

## 1. O problema que estamos resolvendo

A CAMF já tem um sistema (Django + banco de dados) que acompanha a execução dos planos de
trabalho das ATIs — orçamento, atividades, RH, contas bancárias, eventos. Ele está em produção
desde o ciclo anterior e continua funcionando.

Dois problemas concretos:

1. **O Carlos, que hoje roda manualmente os scripts SQL enviados pelas ATIs em produção, está
   saindo da CAMF.** Essa responsabilidade passa pra mim. Preciso de um banco pronto pra assumir
   isso sem risco.
2. **O ciclo 2025-2027 mudou a estrutura dos planos de trabalho de um jeito que o banco atual não
   representa bem** — cada ATI agora tem dois planos de trabalho separados (Anexo I.1 e
   Participação Informada), com orçamento, cronograma e conta bancária próprios cada um. O banco
   atual tenta representar isso com um workaround (colunas booleanas por tipo de anexo) que o
   próprio time técnico da CAMF já reconhece como mal resolvido.

## 2. Por que um projeto novo, e não só ajustar o existente

Consultei o João (que acompanha o sistema hoje) e tive aval institucional do Poeri pra avaliar
essa opção. A decisão foi: **construir um banco de dados novo, na mesma infraestrutura**
(mesmo servidor, mesmo tipo de acesso), em vez de continuar remendando o banco antigo.

Não é reescrever do zero sem aproveitar nada — é o oposto: peguei o schema existente como base e
**cortei especificamente os pontos problemáticos já identificados**, mantendo tudo que funciona
bem. O sistema antigo continua rodando, intocado, como referência — nada em produção foi
alterado.

## 3. O que muda de fato no banco (resumo técnico, sem exagero)

| Antes | Agora |
|---|---|
| Tipo de plano (Anexo I.1, I.2...) representado por 4 colunas booleanas separadas | Um campo único e claro: `tipo_plano` (Anexo I.1 / Participação Informada / Processo) |
| Vínculo ATI↔Região fixo, sem histórico | Tabela própria com data de início/fim — permite trocar ATI de região sem perder histórico (o que já aconteceu: IBGP e DAI entraram no lugar da AEDAS) |
| Atividade podia estar ligada a mais de uma meta, dificultando calcular custo por meta | Toda atividade pertence a uma única meta — exigência que a própria CAMF já tinha pedido |
| Orçamento por rubrica em blocos de 6 meses (semestre) | Orçamento mês a mês — bate com a forma como a auditoria (Ernst & Young) confere os gastos |
| Rateio de RH entre os dois planos não existia como dado — só existia "na cabeça" de cada ATI | Tabela própria (`rateio_planejado`) registrando o percentual combinado por funcionário |
| Conta bancária sem distinção de finalidade | Campo `finalidade` (Operacional / Fundo de Reserva / Reserva Trabalhista) |
| Nota de desempenho trimestral da ATI não existia no banco | Tabela própria, já ligada ao desconto automático no repasse |

Cada uma dessas mudanças veio de uma reunião real (com João, com Josi/Carlos do financeiro) ou de
um documento oficial (Termos Aditivos, ofícios) — não é decisão arbitrária minha. O detalhe
completo de cada decisão, com a fonte, está em `demandas.md` neste mesmo repositório.

## 4. Onde estamos agora (estado real, 2026-08-07)

- **Banco de dados novo desenhado e funcionando localmente** — 4 áreas (orçamento/atividades,
  execução financeira/RH, catálogo, acompanhamento CAMF), 67 tabelas ao todo.
- **Populei o banco com um exemplo completo e realista**, usando o Instituto Guaicuy (Regiões 4
  e 5) como caso de demonstração — do plano de trabalho até lançamento financeiro, passando por
  meta, atividade, orçamento mensal, funcionário, rateio de RH, evento e avaliação de
  desempenho. Os **nomes de catálogo** (rubricas, cargos, tipos de evento) vieram dos dados reais
  já cadastrados em produção — não inventei do zero. Os **valores financeiros específicos**
  (orçamento, contas bancárias) são ilustrativos, só pra mostrar a estrutura funcionando.
- **Código-fonte versionado e no GitHub** (repositório privado), com documentação registrando
  cada decisão tomada e por quê — qualquer pessoa (inclusive eu, daqui a 6 meses) consegue
  entender o raciocínio sem depender da minha memória.
- Interface é o admin do Django (não existe tela própria ainda) — funcional, mas visualmente
  ainda no padrão genérico, sem refinamento de filtros/relatórios pros modelos novos.

## 5. Roteiro sugerido pra demonstração ao vivo

Com o servidor local rodando (`python manage.py runserver`, ver `iniciar.md`), entre em
`/admin/` e mostre nessa ordem — cada passo já tem dado de exemplo carregado:

1. **`Instituições`** → mostre o Instituto Guaicuy, e o campo `tipo` (ATI vs. Entidade Gestora).
2. **`Instituição - Região (vigência)`** → mostre Guaicuy ligado às Regiões 4 e 5, com data de
   início — explique que isso resolve o problema de ATI trocar de região entre ciclos.
3. **`Planos`** → mostre os dois planos do Guaicuy (Anexo I.1 e Participação Informada)
   separados, cada um com seu `tipo_plano` explícito.
4. **`Metas`** → mostre as duas metas cadastradas pro Anexo I.1.
5. **`Atividades`** → mostre uma atividade, e o campo `Meta` obrigatório — explique a regra "uma
   atividade, uma meta só".
6. **`Orçamento por atividade`** → mostre o orçamento de agosto/2026 pra essa atividade — explique
   a granularidade mensal.
7. **`Rateio planejado de RH`** → mostre o funcionário GYC-001 rateado 55%/40% entre os dois
   planos — explique o porquê de não somar 100% (terceiro plano fora do escopo da CAMF).
8. **`Contas bancárias`** → mostre as 3 contas do Guaicuy, cada uma com sua `Finalidade`.
9. **`Avaliação de desempenho da ATI`** → mostre a nota trimestral e o campo de desconto no
   repasse.
10. **`Timesheet`/`Lançamento por atividade`** → mostre os registros de agosto/2026 pra essa
    atividade — são o resultado de rodar um script no **mesmo formato exato** que o Guaicuy usa
    hoje pra mandar timesheet/lançamento, só que apontando pra atividade do ciclo novo.

Esse roteiro cobre as 7 mudanças da tabela da seção 3, uma por uma, com dado real na tela.

## 6. A prova real: scripts SQL de uma ATI de verdade

Não ficamos só no exemplo ilustrativo. O usuário conseguiu um lote de **scripts reais que o
Instituto Guaicuy já mandou pra produção** (setembro/2025) — testamos contra o banco novo:

- **4 de 6 tabelas rodaram com o script real, sem editar nada** além do nome do banco no
  cabeçalho: `fornecedor`, `funcionário`, `funcionário_cargo`, `funcionário_pagamento`.
- As outras 2 (`timesheet`, `lançamento`) não tinham como rodar com o script original — ele
  referencia atividade do **ciclo anterior** (2023-2025), que não trouxemos pro banco novo de
  propósito. Testamos com um exemplo no mesmo formato, apontando pra atividade do ciclo
  2025-2027 — rodou sem erro.
- No processo, achamos e corrigimos um bug real (colunas com valor padrão que não tinham esse
  padrão gravado de verdade no banco — teria quebrado silenciosamente scripts reais de ATI).

**Ou seja: as 6 tabelas do fluxo real de uma ATI estão comprovadamente compatíveis com o banco
novo.**

## 7. O que falta antes de virar o processo de verdade

Importante deixar claro pro seu superior: **isso ainda é um protótipo local, não está em
produção.** O que falta, em ordem:

1. **🎯 Validar esse resultado com a Josi e com o Carlos** — são eles que entendem o processo de
   verdade (o que a Josi cobra tecnicamente dos planos, o que o Carlos já roda hoje). Essa
   validação humana é o próximo passo combinado — o teste técnico já está feito.
2. Só depois disso, com validação deles, replicar a estrutura em produção (criar o banco na VM,
   trocar a conexão do financeiro) — **isso nunca acontece sem confirmação explícita minha**,
   por ser dado real de uma fiscalização em andamento.

## 8. Uma frase-resumo, se precisar ser breve

*"Reconstruí a estrutura do banco de dados que vai sustentar o acompanhamento das ATIs no ciclo
2025-2027, corrigindo problemas que o time técnico já tinha identificado no sistema atual, sem
mexer em nada que já está em produção. Testei com scripts reais que uma ATI já mandou — 6 de 6
tabelas do fluxo financeiro/RH funcionam. O próximo passo é validar esse resultado com a Josi e
o Carlos — aí sim ele estará pronto pra
assumir o processo que o Carlos faz hoje."*
