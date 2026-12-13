# Origem e conferência da classe acmart 2.14

O enunciado da disciplina (§5.1) pede o *Primary Article Template — LaTeX
(2.14; published June 6, 2025)*, usando o `sample-acmsmall.tex` do pacote
`https://portalparts.acm.org/hippo/latex_templates/acmart-primary.zip`.

## De onde vêm os arquivos

O portal da ACM responde HTTP 403 a clientes automáticos (testado em 11/12/2026 nos dois endereços oficiais,
`portalparts.acm.org/hippo/latex_templates/acmart-primary.zip` e
`www.acm.org/binaries/content/assets/publications/consolidated-tex-template/acmart-primary.zip`). Por isso, os
arquivos vêm da distribuição oficial do pacote `acmart` no CTAN, na mesma versão, pelo espelho git do TeX Live:

- `https://git.texlive.info/texlive`, commit `026aa7acd76146a5d8dbfd5c620c39e70ce1e258` ("acmart (31may25)", de
  31/05/2025, a atualização do TeX Live que trouxe a versão 2.14; a seguinte, de 22/08/2025, já é outra versão);
- `Master/texmf-dist/tex/latex/acmart/acmart.cls`, que declara
  `\ProvidesClass{acmart}[2025/05/30 v2.14 Typesetting articles for the Association for Computing Machinery]`;
- `Master/texmf-dist/bibtex/bst/acmart/ACM-Reference-Format.bst`;
- `Master/texmf-dist/doc/latex/acmart/samples/sample-acmsmall.tex`.

| Arquivo | SHA-256 |
|---|---|
| `acmart.cls` | `c8fbf6a083bd6a25b6b7ef0c026411f8d0ad7f253fa3b7b0b4817a9d81840618` |
| `ACM-Reference-Format.bst` | `ee0d9fd846b95ca8b9b7721e8d9aaa066c64c9e7a61284c6315cfbb844794a39` |
| `sample-acmsmall.tex` | `9b6b04e02f80d70f007b2a210708d4902649747065b507161a76a7d3e0025c77` |

## Conferência independente

- **Fonte do autor do pacote.** A primeira versão destes arquivos foi gerada por `docstrip` a partir do `acmart.dtx`
  do repositório do autor (`https://github.com/borisveytsman/acmart`, commit
  `e95a605018acb53aaf8d247874570511d9f4436c`, que declara a v2.14; o repositório só tem tags a partir da v2.15). O
  `ACM-Reference-Format.bst` é idêntico byte a byte ao do TeX Live. A classe e o exemplo diferem dele apenas na
  codificação de nove caracteres não ASCII (o `docstrip` local escreveu `é` como `^^c3^^a9`); o conteúdo é o mesmo.
  Os arquivos do TeX Live substituíram os gerados, para ficarem idênticos aos distribuídos.
- **Exemplo oficial compilado.** O `sample-acmsmall.tex` acima, compilado com esta classe no shell `report`, sai com 11
  páginas de 486 × 720 pt (6,75 × 10 pol.) e as fontes Linux Libertine, Linux Biolinum, Inconsolata e Libertine Math.
  O relatório sai com o mesmo tamanho de página e as mesmas famílias de fonte no texto; as demais fontes do PDF vêm das
  figuras.
- **Artigos publicados no mesmo formato.** Em 12/12/2026, o PDF foi comparado com dois artigos da ACM em `acmsmall`,
  obtidos do arXiv: *Algorithm 1019* (ACM TOMS 48, 1, 2021; arXiv 2007.03576) e *Bean* (PACMPL 9, PLDI, 2025; arXiv
  2501.14550). Os três têm páginas de 486 × 720 pt, Linux Libertine no texto, Linux Biolinum nos títulos, Libertine Math nas
  equações, resumo sem título, "CCS Concepts", palavras-chave, legenda "Fig. N." abaixo da figura e legenda da tabela acima.
- **Regras escritas no próprio `sample-acmsmall.tex`.** Conferidas uma a uma em 12/12/2026: sem `\vspace` nem mudança de
  margens, entrelinha ou listas; `\paragraph` no lugar de negrito simulando título; título e resumo em inglês num artigo em
  outra língua (`\translatedtitle`, `translatedabstract`); bloco `CCSXML`; `\midrule` só entre cabeçalho e dados; legenda e
  `\Description` em toda figura; referências com nomes completos, páginas e DOI. Ficam como opção do autor o e-mail, que o
  exemplo recomenda "whenever possible", e os dados de periódico, que não existem num trabalho de disciplina. O título
  e o resumo em inglês saíram a pedido do autor em 12/12/2026: o exemplo os pede "as a rule", e o enunciado aceita o
  relatório só em português; com isso, a classe passou a carregar só `language=brazilian`.
- **Uso do template.** O relatório segue a estrutura do `sample-acmsmall.tex`: `\documentclass` com `acmsmall`, título,
  autor e afiliação, resumo, conceitos CCS, palavras-chave, `\maketitle`, seções, agradecimentos no ambiente `acks`,
  referências no `ACM-Reference-Format` (numéricas, como no exemplo), `\Description` em toda figura e apêndices. As
  opções acrescentadas são documentadas pelo guia do `acmart.dtx`: `nonacm` ("Use the class typesetting options for a
  non-ACM document, which will not include the conference/journal header and footers"), adequada a um relatório que
  não é publicação da ACM e não tem formulário de direitos; `screen`, que colore os links; e `language=brazilian`, porque o
  enunciado permite o relatório em português.
- **Reconferência em 13/12/2026.** O portal da ACM continuou respondendo 403. Os três arquivos, baixados de novo do espelho
  git do TeX Live no mesmo commit, são idênticos byte a byte aos desta pasta. O CTAN já distribui a v2.22 (25/11/2026), mas
  o enunciado fixa a 2.14. O `sample-acmsmall.tex` compilado com esta classe e o relatório foram comparados página a página
  (título, tabelas, figura e referências): mesmo tamanho de página, mesmas fontes no texto, mesmo bloco de título, resumo,
  CCS Concepts, palavras-chave, títulos de seção, legendas, cabeçalhos e formato das referências. As diferenças vêm só de
  `nonacm`, `printacmref=false` e `\setcopyright{none}` (sem o bloco ACM Reference Format, sem o de direitos autorais e sem o
  rodapé do periódico, com o fólio só com o número da página), de `screen` (links coloridos) e do português (Palavras-chave,
  Tabela, Agradecimentos, Referências). Os dois artigos acima, baixados de novo, confirmam a página de abertura. O
  *Algorithm 1019*, feito com a acmart 1.80, usa títulos de seção em maiúsculas; a 2.14, como mostra o exemplo, usa caixa
  mista, assim como o *Bean* e o relatório. Os artigos publicados também usam outras fontes nas figuras (no *Algorithm 1019*,
  Arimo, DejaVu Sans e Liberation Sans), como as figuras em R do relatório (TeX Gyre Heros). A imagem do exemplo
  (`sample-franklin.png`) não pôde ser baixada, porque o espelho passou a pedir uma verificação anti-robô para arquivos
  binários; com o espaço da figura em branco, o exemplo saiu com 10 páginas.

Para conferir contra o zip oficial, baixe-o num navegador e compare os SHA-256 dos três arquivos com a tabela acima.
A classe segue a LaTeX Project Public License.
