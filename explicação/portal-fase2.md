# Portal — `ati_orc` e a grade tipo planilha (Fase 2)

> **Escrito em 2026-08-18**, junto com a Fase 2 do plano de execução (`..\..\demandas.md`).
> Este arquivo é referenciado direto pelo código: `portal/tabelas.py` aponta para cá na linha em
> que o `funcionario_custo` recebe `grade=None`.

## Por que a Fase 2 existe

IBGP e ADAI **não têm equipe de TI** e não vão escrever SQL — precisam preencher o orçamento pela
tela. E o portal, até 17/08, editava **uma linha por vez**: inviável para as ~1.088 linhas de
`orcamento_rubrica` de um plano.

---

## As 13 tabelas cobertas

| Grupo | Tabela | Grade |
|---|---|---|
| `orc` | `meta` | genérica |
| `orc` | `atividade` | genérica |
| `orc` | `orcamento_rubrica` | **mês a mês** |
| `orc` | `orcamento_atividade` | **mês a mês** |
| `orc` | `funcionario_custo` | **nenhuma** — ver decisão abaixo |
| `orc` | `rateio_planejado` | genérica |
| `orc` | `planejamento_atividade` | **mês a mês** |
| `acomp` | `fornecedor`, `funcionario`, `funcionario_cargo`, `funcionario_pagamento`, `timesheet`, `lancamento` | genérica (já existiam) |

As 7 de `ati_orc` foram acrescentadas na ordem de dependência: `meta` → `atividade` (depende de
meta) → `orcamento_rubrica` (depende só do plano) → `orcamento_atividade` (depende de atividade) →
`funcionario_custo` e `rateio_planejado` (dependem de funcionário) → `planejamento_atividade`
(depende de atividade e funcionário).

Todas com o mesmo contrato das 6 originais: escopo por instituição (`instituicao_lookup`), FKs
restritas à ATI logada (`fk_restritas`), exemplo para download e o parser conservador de arquivo.

> **A garantia que não pode ser quebrada**: o texto enviado **nunca** é executado como SQL.
> `portal/seguranca.py` faz o parse do `INSERT` e extrai valores; nada vai para o cursor como
> script. Vale igualmente para as tabelas novas.

---

## A grade mês a mês

O caso que justifica a fase inteira. Uma linha **na tela** é `rubrica + um valor por mês do ciclo`;
o salvamento explode isso em **uma linha no banco por mês preenchido**. É como o plano de trabalho
já é montado, e é o que torna 1.088 linhas viáveis: ~90 linhas de tela em vez de 1.088.

Configurado por `GradeMeses` em `portal/tabelas.py`:

| Tabela | `campos_chave` | `campo_valor` | `defaults` |
|---|---|---|---|
| `orcamento_rubrica` | plano, nível 1, nível 2, nível 3, rubrica padrão | `valor` | `valor_nao_alocado_atividades = 0` |
| `orcamento_atividade` | atividade, rubrica padrão | `valor` | — |
| `planejamento_atividade` | atividade, funcionário | (ver `tabelas.py`) | — |

O motor está em `portal/grade.py`, separado das tabelas de propósito:

- `colunas_grade()` — descreve as colunas; FK vira `<select>` já filtrado pela ATI logada (a pessoa
  escolhe "Serviços", não digita `6`). Acima de um limite de opções o `<select>` degrada para campo
  de ID, para não travar o navegador (o `cbo` tem 2.694 linhas).
- `normalizar_decimal()` — `"R$ 12.500,00"`, `"12.500,00"` e `"12500.00"` chegam ao mesmo valor.
- `intervalo_de_meses()` / `rotulo_intervalo()` — o intervalo é **escolhido pela ATI**, não fixo:
  o padrão de tela é mai/2026 a ago/2027, mas a NACAB, por Termo Aditivo, vai de mai/26 a mai/27.
- `ler_grade_meses()` — a explosão. Trata os três casos de linha parcial: vazia (ignora), com chave
  e sem nenhum mês (erro), com mês e sem chave (erro).
- `origens` — `(idx_da_linha_na_tela, 'm-2026-5')`. É o que permite devolver o erro **na célula do
  mês**, não numa lista genérica no fim.

Templates: `grade.html`, `grade_meses.html` e `_celula_grade.html`. JS vanilla em
`static/portal/grade.js` (adicionar/remover linha, colar TSV do Excel) — **sem CDN e sem build
step**, como todo o resto do projeto. Rota: `t/<slug>/grade/`.

Salvamento em **uma transação**: ou entra tudo, ou nada.

---

## Decisão: `funcionario_custo` não tem grade

**`grade=None`.** A tabela tem ~40 colunas de folha de pagamento (salário base, gratificações,
INSS, FGTS, benefícios, provisões...). Uma grade com 40 colunas exige rolagem horizontal
permanente e fica ilegível — a pessoa perde de vista qual linha está editando, que é justamente o
problema que a grade deveria resolver.

Para essa tabela ficam os dois caminhos que já funcionam:

1. **Upload** (`.xlsx`, `.csv` ou `.sql`) — o caminho principal, porque a folha nasce no sistema de
   RH da ATI e sai de lá em planilha.
2. **Formulário linha a linha** — para correção pontual de um mês.

> Se um dia a grade for pedida aqui, o caminho é uma grade **mês a mês** com um subconjunto
> pequeno de colunas (salário base + carga horária, por exemplo) e o resto por upload. Não tente
> renderizar as 40.

---

## Excel (`.xlsx`) no upload

As ATIs vivem em Excel e o plano de trabalho chega em `.xlsx`. Pedir conversão para CSV era atrito
desnecessário, e `openpyxl` já era dependência do projeto.

- `seguranca.extrair_linhas_xlsx()` — lê com `read_only=True, data_only=True` e devolve linhas no
  **mesmo formato do CSV**, então o resto do pipeline não mudou. `data_only=True` significa que
  fórmulas entram pelo **último valor calculado pelo Excel**, não são reavaliadas: nada é executado.
- `exemplos.gerar_exemplo_xlsx()` — o mesmo exemplo do CSV, em `.xlsx`, para download.
- `views.py` detecta o formato pela **extensão**, não pela aba escolhida: mandar um `.xlsx` pela aba
  de CSV era o erro mais provável do usuário, e agora simplesmente funciona.

---

## O que ainda não foi verificado

O critério de aceite da Fase 2 — criar, com o login `nacab` e sem escrever SQL, 3 metas, 3
atividades e 2 rubricas × 12 meses (24 linhas no banco), com o colar-do-Excel funcionando e as
somas batendo na tela de conferência — **ainda não foi exercitado de ponta a ponta.** A Fase 2 foi
interrompida duas vezes por erro de infraestrutura (queda de conexão e limite de sessão) antes do
teste. O código está escrito e as views estão roteadas, mas **nem o teste funcional nem o
`manage.py check` foram rodados sobre o código do portal** — é o primeiro passo de quem retomar.
