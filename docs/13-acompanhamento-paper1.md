# 13 — Acompanhamento do Paper 1

Fonte única do estado do Paper 1 (DEC-080). O [plano](11-plano-execucao-pesquisa.md) define fases, validações V e experimentos X. As [decisões e o registro de evidências](06-decisoes-e-pendencias.md) guardam o histórico. Atualizar esta tabela ao concluir etapas, iniciar frentes ou encontrar bloqueios.

Status: **concluído e validado**, **aguardando validação**, **em andamento**, **pendente**, **bloqueado** ou **aguardando aprovação**.

**Situação em 28/11/2026, 00h20.** Nenhuma evidência científica foi produzida até aqui. Tudo o que existe é desenvolvimento e validação. A primeira frente científica possível é numérica (X1 e X2), porque não depende da trava de clocks.

| Etapa macro | Subetapa | Atividade | Status | Evidências produzidas | Próximo passo |
|---|---|---|---|---|---|
| M0 Planejamento | Programa e plano | DEC-078, DEC-079, [plano](11-plano-execucao-pesquisa.md), [programa](12-programa-cientifico-mestrado.md), matriz de cobertura | concluído e validado | `3c82c1a` | Atualizar a matriz a cada evidência |
| M0 | Governança | DEC-080: fases, códigos V/X, critérios G1–G7, este acompanhamento | concluído e validado | Plano, [validações](../validations/index.qmd), [diário](../lab-notebook/index.qmd) | — |
| M1 Desenvolvimento | Infraestrutura | Correções do ReproHPC (afinidade, escrita delimitada, trava pareada, readback, preparo por aplicação) | concluído e validado | 495 testes do ReproHPC; smoke v4 18/18 | — |
| M1 | Infraestrutura | Sondas de clock sem campos finais (`bf02639`) | aguardando validação | Testes locais | V12 no `tupi2` |
| M1 | Análise em R | Motivo da adequação indeterminada; perda na soma vs. na escrita | concluído e validado | `bb4750a`; 170 testes | — |
| M1 | Análise | Finalização de execuções congeladas depois da realocação | concluído e validado | `3b428a7`; teste de regressão; V06 finalizada | — |
| M1 | Ferramentas | HPCAtlas: Grid'5000 invisível com acesso não renovado | concluído e validado | `e153613`, `88e8144`, `4e76d8a`; 133 + 500 testes; estado real: 951 nós marcados em cache, 535 acessíveis após reverificação | — |
| M1 | Ferramentas | Executor de encadeamentos no nó alocado, sem VS Code | concluído e validado | `3dc81e5`, `0795690`; fila `queue-v06-v07` em `841694` concluiu V06 sem sessão local | Usar em V07, V12 e V11 |
| M1 | Estratégias novas | A1, A2, B1, C1, C2, C4 | pendente | — | Priorizar pelo experimento que habilitam |
| M1 | Tensor Cores | Auditoria do estado da arte e ablação `tc16faces` | em andamento | [Auditoria](precision-implementation.md#auditoria-de-tensorização-do-paper-1); `tc16faces` mais lento | V10: coalescência, mapeamento, 2:4 |
| M2 Ambiente | Tupi (RTX 4090) | V02 smoke nativo completo | concluído e validado | `841694.31`: 18/18, recibos idênticos em duas cópias, trava gráfica 2.490 MHz | — |
| M2 | Tupi | V12 trava pareada memória + gráfico | bloqueado | `gpu_control` recusa 10.501 MHz em `tupi2/4/6` | Consulta do responsável ao PCAD |
| M2 | Grace (L40S) | V18 smoke `841690` | pendente | Na fila | Verificar a trava de memória no recibo |
| M2 | A100 | V03 aceite no `chuc-4` (OAR `2253875`) | pendente | Janela de 07h55 a 09h55 de 28/11 | Coletar recibos |
| M2 | H200 | V19 aceite no `chicoree` | pendente | — | Planejar janela `exotic` |
| M2 | Custódia | V16 duas cópias verificadas | em andamento | V05, V06, V08, V09 e V02: recibos idênticos local × PCAD | V07, A100 e Grace |
| M3 Validação numérica | Corretude | V15, 31 testes CUDA | em andamento | SM89 aprovado (`.17`, `.31`) | SM80, ARM64 e SM90 |
| M3 | Referências | V05 refinamento horizontal | concluído e validado | Oráculo analítico; ordem 1,0001 e 1,9981 | — |
| M3 | Referências | V06 refinamento temporal | concluído e validado | `841694.39`; HotSpot ordem 1,0000; Fletcher 1,19 (`p`, `q`); edição `755153c2` | Conferir fonte e correção `4^k` do Fletcher (ordem abaixo de 2) |
| M3 | Triagem | V07 adequação nas cargas âncora | em andamento | `841694.40` desde 23h56 de 27/11, orçamento de 3 h | Buscar, atestar e finalizar |
| M3 | Instrumentação | V08 sonda de incrementos | concluído e validado | 40/40; zero armazenamentos divergentes | Base do X2 |
| M4 Desempenho | Perfil | V09 harness Nsight | concluído e validado | 10/10; controle `fp32mixed` reproduz o tráfego do FP32 | Base do X3 |
| M4 | Baselines | V11 forma de bloco | em andamento | HotSpot: `128×1` FP64 −34,9% na malha pequena | Rodar a triagem do Fletcher |
| M5 Método | Piloto | V13 R5 | bloqueado | Plano congelado | Trava pareada |
| M5 | Energia | V14 M1 | pendente | — | Depois do aceite |
| M6 Ciência | X1–X8 | Experimentos do Paper 1 | pendente | Nenhuma evidência científica | Critérios G1–G7 |
| M7 Síntese | Artigo e artefato | — | pendente | — | — |
