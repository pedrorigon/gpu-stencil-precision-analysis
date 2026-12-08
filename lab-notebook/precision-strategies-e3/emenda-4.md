# Emenda 4 ao pré-registro do fatorial de tempo da Etapa 3

**[REGISTRADA em 08/12/2026, durante o bloco 1]** Este registro cita o [pré-registro](preregistration.qmd), que não
muda. As execuções em curso gravaram o SHA-256 dele na revisão `5025528` (tag `e3-emenda-3`), e a finalização confere
esse hash. Pelo mesmo motivo, a definição `experiments/precision-strategies-e3` também não muda.

## Mudança

O `tupi5` sai do fatorial de tempo. A definição continua a mesma (5 blocos de 517 configurações) e roda inteira no
`tupi4` e no `tupi6`. São 2 × 5 = 10 réplicas, em vez de 15. Você aprovou a recomendação em 08/12.

## Motivo

- **A falha:** a primeira sessão da emenda 3 no `tupi5` (execução `0c88f0fa…`) mediu as linhas 1 a 5 sem problema. A
  linha 6, HotSpot3D `fp16wsr` em 1024²×4, foi invalidada nas 3 tentativas por desaceleração térmica por software.
  - A máscara de eventos foi 36: limite de potência por software, que o orçamento aceita, mais desaceleração térmica,
    que a DEC-081 invalida.
  - O ReproHPC também registrou violação da trava (`gpu_clock_mhz`) e encerrou o bloco atômico (`row_failed`).
- **A placa, não a linha:** a linha começou a 48 °C e chegou a 77 °C em cerca de 2,5 s. No `tupi6`, a mesma linha foi
  de 47 °C a 69 °C, sem evento.
- **Já era visível antes:** no teste de nós de 08/12, sem trava, o `tupi5` ficou de 4 a 8 °C acima dos outros nós nas
  cargas do HotSpot3D (73 a 76 °C contra 66 a 69 °C). Os contadores da NVML da placa somam 83 min de desaceleração
  térmica por software e 19 min por hardware.
- **Sem contorno:**
  - esperar a GPU esfriar antes da linha não resolve, porque ela já começou fria;
  - o ReproHPC não aceita como desfecho terminal uma linha com violação de controle;
  - cada bloco tem 245 linhas do HotSpot3D.

  O bloco do `tupi5` não fecharia.

## Precisão

Pela regra de sessões do X6, com os componentes do `tupi2`, o nó como sessão e 5 blocos por nó, a meia-largura
prevista do IC de 95% da razão fica assim:

| Aplicação | 3 nós | 2 nós |
|---|---|---|
| Fletcher | 0,118% | 0,145% |
| HotSpot3D | 0,130% | 0,160% |

Os valores com 3 nós saem da mesma conta. Com 2 nós, a meia-largura continua mais de 30 vezes abaixo da SESOI de 5%.
Com 2 nós, a concordância da ordenação entre nós (τ de Kendall, §6 do pré-registro) compara um único par.

## Dados do `tupi5`

As execuções do `tupi5` ficam preservadas com os seus recibos e fora da análise. O nó continua alocado.
