# Investigação de precisão — 09/11/2026

O documento principal é [relatorio.md](relatorio.md). Este diretório registra a investigação anterior à autorização
de implementação. A evolução posterior está no [relatório de implementação e validação](../../results/precision-v2-20261109/relatorio-implementacao.md).

O relatório reúne a investigação das 38 estratégias Fletcher e 42 HotSpot3D, os diagnósticos demonstrados,
as hipóteses ainda abertas e o projeto de estratégias computacionais convencionais e Tensor Core.
**Os fontes dos benchmarks, testes e runners foram preservados. As correções são propostas.**

- `dados/`: métricas novas dos 3.800 planos xz; dados por estratégia; verificações aritméticas;
  hashes antes/depois; auditoria dos GIFs e fontes primárias.
- `figuras/`: sete visualizações derivadas dos dados ou da análise matemática; o diagrama de matricização é uma proposta.
- `contexto/`: dossiês e registros por função com os contratos observados nos fontes.

As métricas do plano não substituem as do campo completo. O exportador Fletcher grava somente `p`.
Os tempos vêm da campanha de variabilidade com 20 repetições, não dos checkpoints instrumentados.

O teste host direto de `fp_encode` foi compilado a partir da entrada padrão, incluindo o header original, sem salvar
ou modificar um fonte do projeto. Seu conteúdo essencial para cada layout foi:

```cpp
using L = stencil::FpLayout<E, M, Specials>;
float unit = stencil::fp_decode<L>(1u);
float y = unit / 1024.0f;
auto result = stencil::fp_encode<L, true>(y, 0u);
// SR exige result=1 para este sorteio; o código atual retorna 0 antes do sorteio.
```

As demais verificações no host foram calculadas programaticamente com Python/NumPy e comparadas com a matemática
dos níveis representáveis, seguindo as definições da seção 15. Não são novos ensaios de desempenho GPU.

Na entrega inicial, o diretório permaneceu somente no workspace, ignorado por uma regra local em `.git/info/exclude`.
Sua publicação foi autorizada depois pelo usuário. O pacote versionado contém o relatório em Markdown, figuras,
dados e fontes da investigação; o PDF renderizado não faz parte desta publicação. As afirmações de preservação
dos fontes acima se referem à etapa da investigação, antes da implementação registrada na DEC-034.
