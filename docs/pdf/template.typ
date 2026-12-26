// Pandoc template: turns the Markdown sources into Typst documents. With ``brief`` in the metadata,
// the document has neither cover nor table of contents, and its chapters share the pages.
// Only fonts embedded in Typst are used, so the output is identical everywhere.
#let accent = rgb("#1f4e79")
#let muted = rgb("#5b6673")
#let horizontalrule = line(length: 100%, stroke: 0.5pt + luma(200))

// No creation date: the same source must always produce the same file.
#set document(title: "$title$", author: "$author$", date: none)
#set page(paper: "a4", margin: (x: 2.3cm, top: 2.6cm, bottom: 2.4cm))
#set text(font: "Libertinus Serif", size: 10.5pt, lang: "es", region: "ES")
#set par(justify: true, leading: 0.68em, spacing: 1.05em)

$if(brief)$$else$
// Cover
#page(margin: (x: 2.8cm, y: 3cm))[
  #rect(width: 100%, height: 5pt, fill: accent)
  #v(1fr)
  #text(size: 34pt, weight: "bold", fill: accent)[$title$]
  #v(0.2em)
  #text(size: 16pt, fill: muted)[$subtitle$]
  #v(2em)
  #text(size: 12pt)[$kind$]
  #v(2fr)
  #grid(columns: (auto, 1fr), column-gutter: 1.5em, row-gutter: 0.8em,
    text(fill: muted)[Versión], [$version$],
    text(fill: muted)[Estado], [$status$],
    text(fill: muted)[Fecha], [$date$],
  )
  #v(2em)
  #line(length: 100%, stroke: 0.5pt + muted)
  #text(size: 9pt, fill: muted)[$disclaimer$]
]
$endif$

#set page(
  header: context {
    set text(size: 8.5pt, fill: muted)
    grid(columns: (1fr, auto), [$title$ · $kind$], [v$version$])
    v(-0.5em)
    line(length: 100%, stroke: 0.4pt + luma(200))
  },
  footer: context align(center, text(size: 9pt, fill: muted, counter(page).display())),
)

$if(brief)$
#text(size: 21pt, weight: "bold", fill: accent)[#par(justify: false)[$subtitle$]]
#line(length: 100%, stroke: 1.5pt + accent)
#set image(width: 64%)
$else$
// Table of contents
#show outline.entry.where(level: 1): it => { v(0.7em, weak: true); strong(it) }
#outline(title: text(fill: accent)[Índice], depth: 2, indent: 1.4em)
$endif$

// Headings
$if(brief)$$else$
#set heading(numbering: "1.1")
$endif$
// Keep each percentage and its sign on the same line.
#show regex("\d[\d.,]* %"): box

#show heading: set text(fill: accent)
#show heading: set par(justify: false)
$if(brief)$
#show heading.where(level: 1): it => { set text(size: 14pt); block(above: 1.6em, below: 0.8em, it) }
$else$
#show heading.where(level: 1): it => {
  pagebreak(weak: true)
  set text(size: 21pt)
  block(below: 1em, it)
}
$endif$
#show heading.where(level: 2): it => { set text(size: 14pt); block(above: 1.7em, below: 0.8em, it) }
#show heading.where(level: 3): it => { set text(size: 11.5pt); block(above: 1.4em, below: 0.7em, it) }

// Code, tables, figures, links and quotes
#show raw: set text(font: "DejaVu Sans Mono", size: 8.3pt)
#show raw.where(block: true): it => block(
  width: 100%, fill: luma(247), stroke: (left: 2pt + accent), inset: 9pt, it,
)
#set table(
  stroke: (x, y) => (bottom: 0.5pt + luma(205)),
  fill: (x, y) => if y == 0 { accent },
  inset: 6pt,
)
#show table: set text(size: 9.2pt)
#show table: set par(justify: false)
#show table: set align(left)
#show table.cell.where(y: 0): set text(fill: white, weight: "bold")
#show figure.where(kind: table): set block(breakable: true)
// Limits tall diagrams so that they share the page with the text that introduces them.
#let max-figure-height = 15.5cm
#show figure.where(kind: image): it => layout(size => {
  let too-tall = measure(it.body, width: size.width).height > max-figure-height
  set image(height: max-figure-height) if too-tall
  align(center, block(breakable: false, above: 1.4em, below: 1.4em, it.body + it.caption))
})
#show figure.caption: set text(size: 9pt, fill: muted)
#show link: set text(fill: accent)
#show quote.where(block: true): it => block(
  width: 100%, fill: rgb("#eef4fa"), stroke: (left: 2pt + accent), inset: 10pt, it.body,
)

$body$
$if(brief)$

#line(length: 100%, stroke: 0.5pt + muted)
#text(size: 9pt, fill: muted)[$disclaimer$ $date$.]
$endif$
