# Design system do protótipo `portal_ati_prototipo`

> Referência técnica: como o Artifact "Portal da ATI — Monitoramento CAMF"
> (`https://claude.ai/code/artifact/ab217e18-c0b8-4be0-84fa-fb47bd1d1e5e`) foi construído. Guardado
> em 2026-08-11 pra virar o ponto de partida de **todos os próximos templates/protótipos** deste
> projeto — mapas visuais (`orcamento.md`, `atividade.md` etc.) e futuras telas do portal (Fase 2).
> Um único arquivo HTML autocontido (CSS inline em `<style>`, JS vanilla inline em `<script>`, sem
> dependência externa) — é assim que todo Artifact deste projeto deve ser construído daqui pra
> frente, pra poder ser publicado como Artifact sem CDN/build step.

## Paleta de cores (tokens CSS, `:root`)

Tema claro (padrão) + tema escuro via `@media (prefers-color-scheme: dark)` e
`:root[data-theme="dark"]` (pra respeitar o toggle manual do viewer de Artifacts). Todas as cores
vivem em `var(--nome)` — nunca hex direto nos componentes.

| Token | Claro | Escuro | Uso |
|---|---|---|---|
| `--ink` | `#17231F` | `#EAEAE4` | texto principal |
| `--ink-soft` | `#3C463F` | `#C4CBC5` | texto secundário forte (labels) |
| `--paper` | `#F5F3EE` | `#10160F` | fundo da página |
| `--surface` | `#FFFFFF` | `#171F1B` | fundo de cards/painéis |
| `--surface-2` | `#EFEDE6` | `#1E2822` | fundo hover/alternado |
| `--line` / `--line-soft` | `#DDD9CE` / `#E9E6DD` | `#2B352F` / `#232D27` | bordas |
| `--muted` | `#6B7570` | `#93A098` | texto auxiliar |
| `--accent` / `--accent-strong` | `#1F6F63` / `#123F38` | `#56C2AB` / `#56C2AB` | cor de marca (verde) |
| `--accent-soft` | `#DCEAE6` | `#1B322D` | fundo suave de destaque |
| `--on-accent` | `#F5FBF9` | `#0B1512` | texto sobre fundo de accent |
| `--good` / `--good-soft` | `#2E7D46` / `#E3F1E6` | `#6FCF8C` / `#16281C` | status positivo |
| `--warn` / `--warn-soft` | `#9A6B0A` / `#FBF0DA` | `#E3B04B` / `#2E2612` | status atenção |
| `--bad` / `--bad-soft` | `#B3261E` / `#FBE7E5` | `#F0918B` / `#331B1A` | status erro |
| `--shadow` | sombra dupla suave | mais escura/forte | cards, side-panel |
| `--radius` | `10px` | — | raio padrão de cards/painéis |

Paleta de identidade (verde institucional) — não é o verde genérico do Claude, foi escolhido pra
esse protótipo especificamente ("CAMF"/Guaicuy). Pode trocar o matiz mantendo a mesma estrutura de
tokens em futuros templates.

## Tipografia

- `--font-display`: `'Iowan Old Style', 'Palatino Linotype', 'Book Antiqua', Georgia, serif` — só
  em `h1/h2/h3`, marca (`.brand-text`), valores de destaque (`.stat-value`), título de página
  (`.topbar-title`). Dá o ar "institucional/editorial".
- `--font-body`: pilha system-ui padrão — todo o resto (parágrafos, tabelas, inputs, botões).
- Tamanho base do body: `15px`, `line-height: 1.5`.

## Estrutura de página (top→bottom)

1. **`.proto-badge`** — badge fixo no canto superior direito avisando "Protótipo navegável — sem
   persistência real". Usar em qualquer protótipo não-funcional pra deixar claro que é maquete.
2. **Tela de login** (`.login-screen` + `.login-card`) — grid centralizado, fundo com
   `radial-gradient` sutil usando `--accent-soft`. Card branco com `.login-mark` (quadrado com
   inicial da marca), campos pré-preenchidos (protótipo não exige digitar nada pra navegar).
3. **App shell** (`.app-shell`) — grid de duas colunas fixas: sidebar (`232px`) + conteúdo (`1fr`).
   Colapsa pra coluna única em telas < 760px (`.sidebar { display: none }` no mobile — é só
   protótipo desktop).
   - **Sidebar** (`.sidebar`): fundo sólido `--accent-strong`, marca no topo, nav agrupada por
     seção com `.nav-label` (uppercase, pequeno, discreto) + `.nav-item` (ícone unicode + texto,
     estado `.active`).
   - **Topbar** (`.topbar`): título da página à esquerda (troca via JS conforme navegação),
     usuário/avatar/logout à direita.
   - **Content** (`.content`): onde cada "página" (`<section class="page">`) vive, uma visível por
     vez (`.hidden` nas outras).

## Componentes reutilizáveis (classes)

- **`.stat-grid` / `.stat-card`** — cards de métrica no topo do dashboard, grid responsivo
  (`auto-fit, minmax(180px,1fr)`), com label pequeno, valor grande em fonte display, delta opcional
  colorido.
- **`.panel` / `.panel-head` / `.panel-body`** — card genérico de conteúdo (usado pra tabelas,
  listas, blocos de ação). Empilhamento com `.panel + .panel { margin-top: 18px }`.
- **`table.data`** — tabela padrão: header uppercase pequeno cinza, linhas com hover, sem borda
  externa (só linha inferior por row). Sempre dentro de `.table-wrap` (`overflow-x:auto`) pra não
  quebrar layout em tabelas largas.
- **`.pill`** — badge de status arredondado com ponto colorido (`::before`), variantes
  `pill-good`/`pill-warn`/`pill-muted`/`pill-accent`.
- **`.btn`** — base comum; variantes `btn-primary` (fundo accent-strong), `btn-secondary` (outline),
  `btn-ghost` (transparente, texto accent), `btn-sm`/`btn-block` como modificadores de tamanho.
- **`.overlay` + `.side-panel`** — painel lateral deslizante (formulário de criar/editar), cobre a
  tela com overlay escuro semitransparente, fecha ao clicar fora ou no X. Estrutura fixa: header
  (título+subtítulo+fechar) / body scrollável / footer (cancelar+salvar). Construído 100% via JS
  (`openPanel(title, sub, bodyNode, onSave)` — função genérica reaproveitada por todo formulário).
- **`.tab-bar` / `.tab-btn`** — abas simples por sublinhado, controladas por `setupTabGroup(barId,
  panelPrefix)` (função genérica: qualquer grupo de abas vira `data-tab="x"` + painel
  `id="prefix-x"`).
- **`.dropzone`** — upload de arquivo por arrastar-e-soltar ou clique, com estado `.drag` no
  hover/dragover. `setupDropzone(zoneId, inputId, onFile)` genérico — usado pra CSV e SQL nesse
  protótipo, reaproveitável pra qualquer upload futuro.
- **`.code-box`** — bloco de prévia de código/texto (fonte monoespaçada, scroll, `pre-wrap`).
- **`.detect-grid` / `.detect-item`** — mini-cards de "o que detectamos no arquivo" (linhas,
  colunas, separador, tabela alvo) — parsing feito no client, sem backend.
- **`.toast`** — notificação temporária centralizada embaixo, some sozinha depois de ~2.6s.
- **`.mini-table`** — tabela compacta dentro de formulário (ex.: linhas de orçamento por rubrica),
  com botão "+ adicionar linha" (`.add-row-link`) que clona a linha via JS.

## Padrão de JS (vanilla, sem framework)

- `$`/`$all` — wrappers curtos de `querySelector`/`querySelectorAll`.
- `el(tag, attrs, children)` — helper de criação de elemento (aceita `class`, `html` p/
  `innerHTML`, resto vira atributo) — evita template strings gigantes de HTML.
- **Estado em memória**: um objeto `data = { atividades: [...], funcionarios: [...], ... }` no
  topo do `<script>`, populado com dado de exemplo realista (nomes, IDs no bloco real 4.000.000+,
  valores em R$). Cada entidade tem uma função `renderX()` que limpa e redesenha a tabela a partir
  de `data.x` — sem virtual DOM, só re-render bruto (aceitável na escala de um protótipo).
  **Nada persiste** (recarregar a página reseta) — é assumido e comunicado (`.proto-badge`).
- **Navegação**: `goTo(page)` esconde todas as `.page`, mostra a escolhida, atualiza título/subtítulo
  da topbar e o estado `.active` da sidebar. Sem router de verdade — é tudo `id`/`data-page` +
  `classList.toggle`.
- **Formulários**: cada botão "+ Novo X" monta o corpo do formulário na hora (função que retorna um
  `<div>` com `field()`s), chama `openPanel(...)`, e o `onSave` faz validação mínima (campo
  obrigatório vazio → `toast()` de erro) antes de dar `data.x.push(...)` + `renderX()` +
  `closePanel()`.
- **Upload CSV**: `parseCsv` faz split ingênuo por linha e detecta separador (`;` vs `,`) olhando só
  a primeira linha; mostra preview das primeiras linhas numa tabela + card de contagem de
  linhas/colunas.
- **Upload SQL**: regex simples (`/INSERT INTO\s+([`\w.]+)/i`) pra extrair nome da tabela e
  banco-alvo do script, confere se o prefixo bate com `monitoramento_ati_2025_2027.` antes de
  habilitar o botão de confirmar — reflete a regra real de segurança que o Carlos descreveu (nunca
  rodar script contra o banco errado).

## O que reaproveitar em templates futuros

1. **O bloco `<style>` inteiro de tokens + reset** (`:root` + dark mode + `* { box-sizing }` +
   tipografia base) — copiar como ponto de partida, só trocar a paleta de accent se fizer sentido
   pro contexto (ex.: um mapa de dados pode usar uma cor diferente da do portal).
2. **Os componentes de card/tabela/pill/botão** — já cobrem a maioria das necessidades de mostrar
   dado tabular com status (exatamente o que os mapas de `orcamento.md`/`atividade.md` precisam).
3. **O padrão de "protótipo navegável" com dado fake em memória** — bom pra qualquer maquete que
   precise parecer real sem precisar de backend.
4. Não precisa reaproveitar a lógica de parsing de CSV/SQL a menos que o próximo template também
   seja um formulário de upload — é específica do caso de uso do portal.
