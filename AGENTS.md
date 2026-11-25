# Instruções persistentes para agentes — GPU Stencil Precision Analysis

## Missão
Trabalho Final da disciplina **Análise de Desempenho (INF01146), PPGC/UFRGS**, professor Lucas M. Schnorr. Investigar, **por medição em GPUs NVIDIA reais**, o compromisso entre desempenho, recursos e fidelidade numérica de estratégias de precisão nas aplicações **Fletcher** (ondas) e **HotSpot3D** (difusão térmica), baseadas em stencil 3D.

Este repositório foi inicialmente preparado como **pacote documental**; não pressupor que existam aplicações compiladas, variantes FP64, dados experimentais ou testes executados.

## Ordem de autoridade e leitura
1. `docs/references/oficiais/descricao-trabalho.pdf`: regras e rubricas oficiais da disciplina.
2. `docs/references/oficiais/etapa-1-atualizada.pdf`: **versão vigente** da proposta apresentada; não usar a versão antiga.
3. `docs/references/aulas/` e URLs listados em `docs/03-fundamentacao-metodologica.md`: conteúdo efetivamente ensinado.
4. `docs/01-requisitos-e-avaliacao.md` a `docs/05-metricas-e-validacao.md`: síntese operacional rastreável.
5. `docs/06-decisoes-e-pendencias.md`: decisões tomadas, dúvidas e estado verificado.

**Em conflito**, não substituir silenciosamente os documentos oficiais por recomendações; apontar o conflito e propor resolução. Separar sempre **[OFICIAL]**, **[ETAPA 1]**, **[AULA]**, **[PROPOSTA]**, **[VALIDADO]** e **[PENDENTE]**. Resumos não revogam fontes primárias.

## Como proceder em cada tarefa
- Ler apenas documentos relevantes à solicitação; **antes de decisões de alto impacto**, confirmar no PDF original ou código-fonte.
- Inspecionar estado do repositório, versões, plataformas disponíveis e implementação real antes de prometer viabilidade.
- Explicitar objetivo, hipótese, método, riscos, teste e critério de aceitação.
- Não implementar mudanças grandes na física, algoritmos, esquemas numéricos, políticas de arredondamento ou parâmetros experimentais sem justificativa explícita.
- Distinguir `precision_storage`, `precision_compute`, `precision_accumulation`, formatos de entrada e conversões. Não chamar armazenamento FP8 de aritmética FP8.
- Não confundir suporte teórico/throughput Tensor Core com desempenho real de stencil escalar.
- Validar saídas e condições de contorno **antes** de comparar performance. FP64 é **referência computacional**, não verdade física exata.
- Medir intervalos e sincronizações consistentes; separar tempo total, kernels e transferências; considerar sobreposição e sobrecarga da instrumentação.
- Planejar experimentos por código, com fatores/níveis explícitos, replicações e aleatorização; evitar OFAT como substituto genérico de DoE.
- Preservar dados brutos, erros, falhas, sementes, ordem, código, hashes, metadados e controles de hardware/software. Nunca inventar medições nem excluir outliers automaticamente.
- Separar **Fase 1: controle/coleta** e **Fase 2: análise posterior reproduzível**. Cálculos, tabelas e gráficos devem ser programáticos e auditáveis.
- Não declarar significância, causalidade, ganhos ou aprovação de testes sem evidência.
- Evitar modificações externas destrutivas e commits automáticos sem solicitação. Se alguma validação não puder ocorrer, documentar a limitação.

- For ReproHPC work, omit co-author attribution and `Co-authored-by` trailers from commits in both repositories.

## Procedimento de conclusão
Ao finalizar trabalho técnico, informar: (1) mudanças e arquivos; (2) testes realmente executados; (3) resultados verificados; (4) o que segue pendente; (5) decisões a registrar. Atualizar `docs/06-decisoes-e-pendencias.md` quando houver mudança real.

## Mapas
- Requisitos oficiais e notas: `docs/01-requisitos-e-avaliacao.md`
- Objeto, objetivos e escopo da Etapa 1: `docs/02-proposta-cientifica.md`
- 13 aulas e sua aplicação metodológica: `docs/03-fundamentacao-metodologica.md`
- Marcos/entregáveis Etapa 2: `docs/04-plano-etapa-2.md`
- Definições instrumentais, erros e validação: `docs/05-metricas-e-validacao.md`
