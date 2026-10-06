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

## ✅ RESOLVIDO (07/10/2026): laranja e branco, sem verde-petróleo, sem tema escuro

Havia um conflito registrado aqui entre o plano de 10/09/2026 (tema escuro por padrão,
verde-petróleo como cor da marca, "sem logo em arquivo") e a fala do Poeri em 06/10 (fundo branco
sempre, laranja só como destaque). **O Paulo decidiu por escrito em 07/10: a opção correta é
laranja e branco, sem verde-petróleo** — e pediu para o João já aplicar essa mudança, não é mais
pendência de confirmação.

**A referência oficial é <https://camf.org.br/>** — o próprio Paulo apontou que essa é a página
institucional e que ela deve servir de base para a escolha das cores, não um produto de referência
externo. Conferido em 07/10:
- A página roda em WordPress (tema "Skylark"), **fundo claro/branco**, visual limpo e corporativo —
  nenhum traço de tema escuro.
- O CSS da página declara a paleta padrão de cores do editor WordPress (Gutenberg), que inclui
  `--wp--preset--color--luminous-vivid-orange: #ff6900` e
  `--wp--preset--color--luminous-vivid-amber: #fcb900` — as duas tonalidades de laranja/âmbar
  disponíveis no site. **Isto é a paleta padrão do WordPress, não uma cor exclusiva da CAMF** —
  então o laranja exato usado nos elementos visíveis do site (botões, links, destaques) pode ser
  um desses dois, os dois, ou uma variação. Antes de cravar o hex definitivo no `style.css`, abra
  `camf.org.br` com o DevTools do navegador e inspecione um botão/destaque real da página — não
  assuma só pela lista de presets.
- Isso bate com a logo (`identidade_visual/logo_camf.png`): círculo laranja, texto branco,
  contorno preto — visualmente próximo de `#E07B39`/`#FF6900`, a confirmar o tom exato.

**Decisão final, sem pendência de confirmação:**

| | Valor |
|---|---|
| **Fundo** | Branco/claro, sempre. **Tema escuro sai do padrão** — se o João quiser manter como opção secundária por algum motivo técnico, perguntar ao Paulo antes, mas não é mais a decisão institucional |
| **Cor de destaque** | Laranja — ponto de partida: `#FF6900` (laranja vívido do WordPress) ou `#FCB900` (âmbar), **confirmar contra o DevTools de camf.org.br** e contra a logo antes de fixar |
| **Cor de marca no sistema** | Laranja substitui o verde-petróleo em toda referência à identidade da CAMF (cabeçalho, botão primário, item selecionado, ícone ativo) |
| **Texto** | Preto sobre branco |
| **Logo** | `identidade_visual/logo_camf.png` — usar no cabeçalho do portal, do jeito que já aparece nos PDFs/DOCX gerados pelo sistema |

**Urgência**: isto não é mais "pendência a resolver depois" — é mudança que o João já deve começar
a aplicar.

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

- **Tom exato do laranja (hex)** — ponto de partida `#FF6900`/`#FCB900` (ver seção acima), mas
  ainda não conferido pixel a pixel contra o que está de fato renderizado em camf.org.br nem
  contra a logo. Inspecionar com DevTools antes de fixar no `style.css`.
- O `style.css` atual tem a paleta inteira em verde-petróleo, incluindo o modo escuro atrás de
  `@media (prefers-color-scheme: dark)` (ver `demandas.md`, trecho "🎨 O visual", 10/09) — é
  trabalho de troca de token, não de reescrever componente por componente, mas precisa decidir se
  o bloco inteiro do tema escuro é removido ou só deixa de ser o padrão.
