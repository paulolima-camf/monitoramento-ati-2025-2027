// PDF do "Relatório do Mês" — visão ATI. Montado por portal/relatorio_pdf.py.
//
// Todo o conteúdo chega como JSON em sys.inputs.dados e entra no documento como TEXTO, nunca
// como marcação: o que a ATI digitou (com #, *, $, _) sai literal. Não troque `txt(...)` por
// `eval(...)` nem monte marcação concatenando strings.
//
// Cores da tela: azul-escuro #0B2436 nos títulos, laranja #A8470F como acento, cinzas nos
// rótulos. A cor nunca é a única pista — todo estado está escrito ("Não preenchida", "Rascunho").

#let d = json(bytes(sys.inputs.dados))

#let azul = rgb("#0B2436")
#let acento = rgb("#A8470F")
#let cinza = rgb("#5B6670")
#let linha-clara = luma(205)
#let fundo-vazio = luma(242)

#set document(title: d.titulo, author: d.autor)
#set text(lang: "pt", region: "br", font: "Libertinus Serif", size: 10.5pt)
#set par(justify: false, leading: 0.6em)
#set page(
  paper: "a4",
  margin: (x: 2cm, top: 2cm, bottom: 2.2cm),
  footer: context {
    set text(size: 8.5pt, fill: cinza)
    grid(columns: (1fr, auto), d.rodape,
      [Página #counter(page).display() de #counter(page).final().first()])
  },
)

#show heading: set text(fill: azul)
#show heading.where(level: 1): set text(size: 17pt)
#show heading.where(level: 2): set text(size: 13pt)
#show heading.where(level: 3): set text(size: 12pt)

// Texto livre com quebras de linha: cada linha vira texto puro, unidas por quebra de linha.
#let txt(s) = s.split("\n").map(p => [#p]).join(linebreak())

#let rotulo(r) = text(size: 8pt, fill: cinza, tracking: 0.05em, weight: "bold", upper(r))

// Rótulo em caixa alta pequena e o conteúdo embaixo. O rótulo é "sticky": nunca fica sozinho
// no pé da página, separado do texto.
#let campo(r, corpo) = {
  block(sticky: true, above: 9pt, below: 3pt, rotulo(r))
  block(above: 0pt, below: 4pt, corpo)
}
#let campo-txt(r, s) = if s != none and s != "" { campo(r, txt(s)) }
#let arquivos(lista) = list(..lista.map(a => [#a]))

#let etiqueta(e) = box(stroke: 0.7pt + acento, inset: (x: 4pt, y: 2pt), outset: (y: 1pt),
  text(size: 8.5pt, fill: acento, weight: "bold", e))

#let quadro-tracejado(corpo) = block(width: 100%, inset: 10pt, above: 8pt,
  stroke: (paint: cinza, thickness: 0.6pt, dash: "dashed"), text(fill: cinza, corpo))

// ------------------------------------------------------------------------------ cabeçalho

#grid(
  columns: if d.logo != "" { (1fr, auto) } else { (1fr,) },
  column-gutter: 12pt,
  align: (left + horizon, right + horizon),
  heading(level: 1)[#d.titulo],
  ..if d.logo != "" { (image(d.logo, height: 1.2cm, alt: "Logotipo da CAMF"),) } else { () },
)
#text(fill: cinza)[Plano de Trabalho: #d.plano · Gerado em #d.gerado_em]
// Só nos PDFs de demonstração (gerados com dado fictício): o portal nunca preenche este campo.
#let aviso = d.at("aviso", default: "")
#if aviso != "" { block(above: 6pt, text(fill: acento, weight: "bold")[#aviso]) }

#block(width: 100%, inset: 10pt, above: 12pt, below: 14pt, stroke: 0.8pt + azul)[
  #text(fill: azul, weight: "bold")[Prazo do trimestre] \
  #d.trimestre fecha em #d.trimestre_fim. Prazo final para enviar: *#d.prazo_limite*. \
  #text(fill: acento, weight: "bold")[#d.prazo_texto.]
  #if d.trimestre_de_teste [ \ Período de teste: este trimestre é avaliado pelo sistema anterior.]
]

// ------------------------------------------------------------------------------ quadro resumo

#heading(level: 2)[Quadro Resumo]

#{
  set text(size: 9pt)
  table(
    columns: (1.2cm, 1fr, 2.8cm, 2.1cm, 2.3cm, 2.4cm, 1.9cm),
    stroke: 0.5pt + linha-clara,
    inset: (x: 4pt, y: 4pt),
    table.header(
      ..([ID Meta], [Meta], [Produto], [Data prevista], [Execução], [Esp. Participativos],
         [Evidências]).map(c => table.cell(fill: azul, text(size: 8pt, fill: white, weight: "bold", c))),
    ),
    ..d.metas.map(m => {
      let f = if m.estado == "nao_preenchida" { fundo-vazio } else { none }
      let execucao = if m.estado == "nao_preenchida" { [*Não preenchida*] } else {
        [#m.execucao \ #text(size: 7.5pt, fill: cinza)[#m.estado_texto]]
      }
      let vazio = m.estado == "nao_preenchida"
      (
        table.cell(fill: f)[#m.codigo],
        table.cell(fill: f)[#m.descricao_curta],
        table.cell(fill: f)[#m.produto],
        table.cell(fill: f)[#m.data_prevista],
        table.cell(fill: f, execucao),
        table.cell(fill: f)[#if vazio [—] else [#m.espacos]],
        table.cell(fill: f)[#if vazio [—] else [#m.evidencias]],
      )
    }).flatten(),
  )
}

#text(size: 8.5pt, fill: cinza)[
  _Data prevista_ é a data do cronograma da meta; meta de prazo relativo aparece como "Sem data
  prevista", seguida da regra do prazo. _Não preenchida_: a ATI ainda não registrou nada nesta meta no mês — linha em fundo
  cinza. _Rascunho_: preenchida, mas ainda não enviada à CAMF.
]

// ------------------------------------------------------------------------------ fichas

#pagebreak(weak: true)
#heading(level: 2)[Fichas completas]

#for f in d.fichas {
  // Faixa da atividade + título: um bloco só, inquebrável e preso ao que vem depois — o título
  // da ficha nunca fica sozinho no pé da página.
  block(breakable: false, sticky: true, above: 16pt, below: 6pt, width: 100%, {
    line(length: 100%, stroke: 0.6pt + linha-clara)
    v(3pt)
    set text(size: 9pt)
    if f.atividade_codigo != "" or f.atividade_descricao != "" {
      [#rotulo("ID Atividade") #h(4pt) #f.atividade_codigo #h(10pt) #rotulo("Atividade Plano") #h(4pt) #f.atividade_descricao]
    }
    if f.outras_atividades.len() > 0 {
      [\ #rotulo("Outras Atividades") #h(4pt) #f.outras_atividades.join("; ")]
    }
    v(2pt)
    set text(size: 10.5pt)
    heading(level: 3)[Meta #f.codigo #if f.etiqueta != "" [#h(6pt) #etiqueta(f.etiqueta)]]
  })

  campo("Descrição da meta", txt(f.descricao))

  if f.estado == "nao_preenchida" {
    quadro-tracejado[Nenhum campo preenchido ainda neste mês.]
  } else if not f.mostrar_conteudo {
    campo("Situação do envio", [#f.estado_texto])
    quadro-tracejado[A ficha ainda não foi enviada à CAMF. O conteúdo aparece neste PDF depois do envio.]
  } else {
    // Contexto da Entrega
    campo("Data prevista", [#f.data_prevista])
    campo-txt("Processo decisório", f.processo)
    campo-txt("Observação da meta", f.nota_redundancia)
    campo("Situação do envio", [#f.estado_texto])
    campo-txt("Histórico", f.origem)

    // Execução e acompanhamento
    campo-txt("Execução", f.execucao)
    campo-txt("Situação em relação ao prazo", f.situacao_prazo)
    campo-txt("Justificativa", f.justificativa)
    if f.sem_demanda { campo("Sem demanda no mês", [Declaração de sem demanda marcada pela ATI.]) }
    if f.espacos.len() > 0 {
      campo("Espaços participativos", {
        list(..f.espacos.map(e => [#e.id — #e.data — #e.local — #e.participantes participantes]))
        if f.espacos_trimestre.len() > 0 [
          Soma do #f.espacos_trimestre.label: #f.espacos_trimestre.quantidade espaços,
          #f.espacos_trimestre.participantes participantes.
        ]
      })
    }
    campo-txt("Metodologia", f.metodologia)
    campo-txt("Desafios e dificuldades", f.desafios)
    campo-txt("Estratégias adotadas", f.estrategias)
    campo-txt("Próximos passos", f.proximos_passos)
    campo("Necessita acompanhamento da CAMF", txt(f.acompanhamento))

    // Entrega e evidências — só existe quando a meta está Concluída
    if f.concluida {
      if f.produto != "" or f.arquivos_produto.len() > 0 {
        campo("Produto principal", {
          if f.produto != "" [#f.produto]
          if f.arquivos_produto.len() > 0 { arquivos(f.arquivos_produto) }
        })
      }
      if f.criterios.len() > 0 {
        campo("Critérios de qualidade", list(..f.criterios.map(c => {
          [#c.nome]
          if c.arquivos.len() > 0 [: #c.arquivos.join("; ")] else [: nenhum arquivo anexado]
        })))
      }
      campo-txt("Data de entrega (real)", f.dt_entrega)
      campo-txt("Quantidade aplicada", f.quantidade)
    }
    campo-txt("Comentário sobre entregas e evidências", f.comentario_entrega)
    if f.outros_arquivos.len() > 0 { campo("Outros documentos", arquivos(f.outros_arquivos)) }
  }
}
