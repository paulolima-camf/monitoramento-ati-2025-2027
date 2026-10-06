# System design — identidade visual do portal

> **Este arquivo é sobre VISUAL** (cor, tipografia, logo, "cara" das telas) — para o João (e o
> Claude dele) trabalharem no redesenho do portal. **Não confundir** com o `system_design.md` de
> convenções **técnicas de backend** (models, migrations, bloco de ID), que mora só no workspace
> local do Paulo (`Projetos/historico/monitoramento-ati-2025-2027/system_design.md`) e não foi
> trazido para o repo. Nomes iguais, assuntos diferentes — se precisar do técnico, peça ao Paulo.
>
> Leia também o [`demandas.md`](demandas.md) desta mesma pasta, seção **"06/10/2026", item 5**
> ("Identidade visual do portal") — é de lá que a diretriz abaixo vem.

---

## ⚠️ Há um conflito entre duas decisões — leia isto antes de desenhar qualquer coisa

Este repositório tem **dois planos visuais diferentes**, de datas diferentes, que se contradizem.
Ninguém decidiu ainda qual vale — é a primeira coisa a resolver com o Poeri antes de codificar.

| | **Decisão de 10/09/2026** (já parcialmente implementada) | **Decisão de 06/10/2026** (Poeri, mais recente) |
|---|---|---|
| **Tema** | **Escuro por padrão**, com claro como alternativa (`prefers-color-scheme`) | **Nunca escuro/"negativo"** — fundo branco sempre |
| **Cor da marca** | **Verde-petróleo** ("é a cor da CAMF no sistema") | **Laranja**, só como destaque (botão, item selecionado, ícone) — é a cor que está no logo e em todo material institucional já impresso |
| **Logo** | "Não há logo em arquivo" — a marca era só o texto "CAMF" | **Existe**, em PNG — está em [`identidade_visual/logo_camf.png`](identidade_visual/logo_camf.png) |
| **Motivo dado** | Inspiração num produto de referência (visual mais moderno) | Simplicidade institucional + problema de imprimir fundo escuro em relatório |
| **Quem decidiu** | Paulo, sozinho, por critério técnico/estético | **Poeri** (liderança da CAMF), em reunião, explicitamente dizendo que a decisão de visual é dele |

**Por que a de 06/10 provavelmente prevalece**: é mais recente, veio de quem tem autoridade
institucional sobre a identidade da CAMF (Poeri), e tem uma logo real para comprovar a cor — o
círculo laranja com "CAMF" em branco. Mas **isso não foi confirmado por escrito com o João nem
re-aprovado formalmente** — a reunião de 06/10 só registrou a fala do Poeri; não houve uma sessão
de design revisando o tema escuro já no ar.

**O que fazer**: antes de qualquer CSS novo, confirmar com o Poeri (ou com o Paulo, que estava na
reunião) se:
1. O tema escuro sai de vez, ou fica como opção secundária (toggle), com o claro = laranja+branco
   virando o padrão.
2. Se a cor de marca no sistema muda de verde-petróleo para laranja, ou se as duas convivem (ex.:
   laranja só nos elementos que remetem à identidade institucional — logo, cabeçalho — e
   verde-petróleo continua nos componentes internos do sistema).

---

## O que NÃO está em conflito — pode seguir

### Sem framework de CSS novo
`Tailwind`, `DaisyUI`, `Preline` — **não entram**. Decisão de 10/09, não contestada em 06/10.
Componentes continuam escritos à mão no `portal/static/portal/style.css`, com os tokens de cor que
já existem lá (hoje em verde — trocar o token, não reescrever o componente, se a cor mudar).

**Por quê**: o projeto não usa Tailwind, então adotar Tailwind só para depois adotar DaisyUI por
cima dele seria dar duas voltas para chegar onde o `style.css` já consegue chegar direto
(`class="btn btn-primary"` já existe como padrão de nomenclatura no CSS atual). Custo real evitado:
Node.js na máquina de quem builda, e uma etapa de build antes de cada commit — hoje o deploy não
tem build nenhum.

### HTMX + Alpine.js, self-hosted
Os dois ficam — independem da discussão de cor. `portal/static/portal/` (dois arquivos `.js`, sem
build, sem CDN). Usados onde ganham fluidez sem reescrever a aplicação:
- Modais de confirmação (hoje são páginas inteiras para um sim/não).
- Filtros de listagem (`atividades`, `orçamento`, `acompanhamento`, `rh`) sem recarregar a página.
- Upload com progresso/resultado sem sair da tela.
- A grade (colar do Excel) salvando linha a linha — **com teste antes**, é o único ponto do
  sistema hoje sem teste automatizado.

### Evitar "cara de IA" nas telas
Regra de bom senso, válida nos dois cenários (claro ou escuro, laranja ou verde): **sem faixa
colorida no topo, sem canto muito arredondado, sem sombra difusa, sem gradiente**. Telas simples,
funcionais, que pareçam feitas por quem entende o domínio — não um template genérico gerado por IA.

### Ícones SVG inline fora do template principal
Hoje cada ícone é uma linha de ~400 caracteres dentro de `_base_app.html`, dificultando leitura do
template. Mover para `{% include %}` próprio — independe de cor/tema.

---

## A logo

[`identidade_visual/logo_camf.png`](identidade_visual/logo_camf.png) — círculo laranja (aprox.
`#E07B39`, **conferir o tom exato no arquivo fonte antes de fixar no CSS** — não cravei o hex de
olho) com contorno preto fino e "CAMF" em branco, negrito, centralizado. Fundo transparente.

[`identidade_visual/logo_camf.pptx`](identidade_visual/logo_camf.pptx) — mesma logo em
apresentação, pode ter variações de tamanho/corte úteis para recortar em outras resoluções.

**Uso esperado**: aparece no cabeçalho de todo relatório PDF/DOCX que o sistema já gera
(`gerar_pdf_ati`, `gerar_docx_ati`). Se o portal ganhar a logo no cabeçalho das telas, é este
arquivo que deve ser usado — hoje o portal usa só o texto "CAMF".

**Não há mais nenhum outro material de identidade visual formal** da CAMF (sem manual de marca,
sem paleta estendida, sem tipografia definida) — confirmado pelo Poeri em 06/10: *"a gente fez tudo
da maneira mais simples possível"*. Qualquer elemento visual além do que está documentado aqui é
interpretação, não diretriz oficial — vale checar antes de assumir.

---

## Pendências abertas (não travar o trabalho nelas, mas não esquecer)

- [`demandas.md`](demandas.md), seção 06/10, item 5: resolver o conflito desta página com o Poeri
  antes de generalizar a mudança de cor pelo sistema inteiro.
- Tom exato do laranja (hex) — hoje só visto no PNG, não documentado em nenhum design token.
- Se o tema escuro vira opcional, decidir o rótulo/local do toggle (hoje salvo em `localStorage`,
  por decisão de 10/09 — ver `demandas.md`, trecho "🎨 O visual").
