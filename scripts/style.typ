#set page(paper: "a4", margin: (x: 18mm, y: 18mm), numbering: "1", header: [金庸与武侠小说 · 孔庆东十讲 #h(1fr) 资料重排版])
#set text(lang: "zh", font: ("Noto Serif CJK SC", "Noto Serif SC"), size: 10pt)
#set par(justify: true, leading: 0.52em)
#show heading: set text(fill: rgb("155c52"))
#show heading.where(level: 1): it => {
  pagebreak(weak: true)
  block(it)
}
#show heading.where(level: 2): set block(above: 11pt, below: 5pt)
#show heading.where(level: 3): set block(above: 7pt, below: 4pt)
#show quote: set text(fill: rgb("9c3923"))
#outline(title: [目录], depth: 2)
