# 01 — Requisitos oficiais e avaliação do Trabalho Final

> **Classificação:** [OFICIAL] salvo quando marcado como [INTERPRETAÇÃO/PROPOSTA].  
> **Fonte primária:** [`../references/oficiais/descricao-trabalho.pdf`](../references/oficiais/descricao-trabalho.pdf), seções 1–7.  
> **Regra:** havendo divergência entre este resumo e o PDF, prevalece o PDF. Não converter recomendação do grupo em requisito do professor.

## 1. Natureza do Trabalho Final (seção 1)
O Trabalho Final (TF) exige **análise de desempenho de um objeto computacional**, empregando **medição ou simulação**, a fim de identificar, quantificar e interpretar fatores que influenciam seu desempenho. Três etapas, **todas com apresentação para a turma**, nas datas do cronograma. Grupos de até três integrantes e composição definida para o semestre. Participação ativa dos colegas nas aulas de apresentação também é considerada.

| Etapa | Nome | Peso na nota do TF |
|---|---|---:|
| 1 | Proposta | 10 |
| 2 | Parcial | 20 |
| 3 | Final com relatório | 70 |

A avaliação das etapas é **subjetiva** de acordo com os critérios da seção 7, material entregue e efetiva demonstração de conhecimento na apresentação. Não há garantia matemática de nota máxima por checklist.

## 2. Etapa 1 — Proposta (seção 2)
Requisitos mínimos: caracterizar precisamente objeto computacional e adequação de complexidade; escolher e justificar simulação ou medição, com ambiente/ferramentas/métricas; definir métricas e como registrá-las/calculá-las. A apresentação **atualizada** que já foi feita está em [`../references/oficiais/etapa-1-atualizada.pdf`](../references/oficiais/etapa-1-atualizada.pdf).

| Setor | Código | Descrição oficial resumida | Peso |
|---|---|---|---:|
| Grupo | DESC | Descrição do objeto e adequação da complexidade | 1.0 |
| Grupo | CHOI | Método e justificativa | 1.0 |
| Grupo | METR | Métricas e registro/cálculo | 2.0 |
| Professor | PRES | Qualidade da apresentação | 2.0 |
| Professor | OPIN | Complexidade, originalidade, organização | 4.0 |

## 3. Etapa 2 — Parcial (seções 3 e 3.1)
### Objetivo oficial
**Mostrar progresso efetivo da análise e validar os métodos aplicados**, inclusive discutindo a adequação das escolhas iniciais. Requisitos mínimos:
1. **Descrição do ambiente** de teste/simulação;
2. **Resultados preliminares**, por gráficos/tabelas das métricas principais, analisando tendências, gargalos e comparações;
3. **Dificuldades encontradas e soluções desenvolvidas**.

### Rubrica integral (20 pontos)
| Setor | Critério | Descrição do documento | Peso |
|---|---|---|---:|
| Grupo | DESC | Descrição do ambiente de teste ou simulação | 1.0 |
| Grupo | RESULTS | Resultados preliminares com gráficos e tabelas | 2.0 |
| Grupo | DIFF | Dificuldades encontradas e soluções desenvolvidas | 1.0 |
| Aplicação | REPRO | Aspectos de reprodutibilidade dos experimentos | 2.0 |
| Aplicação | DOE | Projeto experimental (**código de design**) | 2.0 |
| Aplicação | LITERAL | Programação literal (**análise e interpretação**) | 2.0 |
| Aplicação | BOAS | Boas práticas de controle experimental | 2.0 |
| Aplicação | DSBOX | Ferramentas modernas de ciência de dados | 2.0 |
| Professor | PRES | Qualidade da apresentação | 2.0 |
| Professor | OPIN | Opinião geral sobre progresso e validação | 4.0 |
| **Total** | | | **20.0** |

### [PROPOSTA] Evidências para demonstrar os critérios
| Critério | Evidência que a equipe deve tentar apresentar |
|---|---|
| DESC | Inventário e logs de GPU, CPU, driver, CUDA, compilador, Nix/dependências, clocks, afinidade, workloads e flags |
| RESULTS | Tabelas/figuras derivadas de dados brutos, com métodos e incertezas, ao menos em um subconjunto viável |
| DIFF | Registro de erro real → hipótese → teste → solução/limitação, com comandos e provas; não inventar dificuldades |
| REPRO | Repositório versionado, código de execução, dados, notebooks, caderno, manifestos e hashes |
| DOE | Código gerador do desenho, semente, fatores, níveis, replicações e ordem de execução |
| LITERAL | Documento executável (R Markdown/Jupyter/Org) intercalando código, resultado e interpretação humana |
| BOAS | Controle e registro de plataforma, warm-up, isolamento de recursos, efeitos de instrumentação e aleatorização |
| DSBOX | Dados tabulares bem organizados, transformação por código, estatística e visualização reproduzível |
| PRES | Slides com roteiro científico, figuras legíveis, unidades e limites |
| OPIN | Coerência entre proposta, resultados realmente obtidos e revisão crítica das escolhas |

**Atenção:** o documento oficial não exige todas as seis precisões implementadas já na Etapa 2; exige **progresso real** e **resultados preliminares**. Uma Etapa 2 só documental, sem resultados, não atende RESULTS.

## 4. Etapa 3 — Final (seções 4 e 4.1)
Requisitos mínimos: descrição detalhada de ambiente/ferramentas/métodos; resultados finais com comparações; discussão crítica, validação e limitações; conclusões e recomendações de melhoria de desempenho e implicações práticas.

| Setor | Critério | Descrição | Peso |
|---|---|---|---:|
| Grupo | DESC | Ambiente, ferramentas, métodos detalhados | 2.0 |
| Grupo | RESUL | Resultados finais e análise | 6.0 |
| Grupo | DISC | Discussão crítica e limitações | 2.0 |
| Grupo | CONCL | Conclusões e recomendações | 4.0 |
| Aplicação | REPRO | Cadernos, scripts, código | 4.0 |
| Aplicação | DOE | Código que gera o projeto | 4.0 |
| Aplicação | LIT | Programação literal com interpretação | 4.0 |
| Aplicação | BOAS | Controle experimental | 4.0 |
| Aplicação | DSBOX | Ferramentas modernas de Ciência de Dados | 4.0 |
| Aplicação | ARTE | Visualizações científicas | 4.0 |
| Aplicação | STAT | Estatísticas, sumários, comparação de alternativas | 4.0 |
| Aplicação | MODEL | Modelos lineares, análise quantitativa | 2.0 |
| Relatório | REV | Contextualização e introdução | 4.0 |
| Relatório | FORM | Formato/estilo (template ACM) | 2.0 |
| Relatório | RELAT | Qualidade geral do relato | 6.0 |
| Professor | APRES | Qualidade da apresentação final | 4.0 |
| Professor | OPIN | Trabalho, organização e complexidade | 10.0 |
| **Total** | | | **70.0** |

Não antecipar itens da Etapa 3 como obrigação específica da Etapa 2, mas **construir artefatos reutilizáveis** que suportem a etapa final.

## 5. Requisitos transversais (seção 5)
### 5.1 Relatório final
Usar **ACM Primary Article Template — LaTeX (2.14, publicado em 06/06/2025)**, arquivo `sample-acmsmall.tex` do pacote indicado pelo enunciado. Idioma permitido: português, inglês, francês ou espanhol. Escrever de modo técnico-científico claro e conciso. Este formato é exigência para **relatório final**, não é formato obrigatório de todas as notas de laboratório.

### 5.2 Reprodutibilidade
Versionar e usar ferramentas modernas para executar observações e análises; qualquer conclusão deve ser **auditável** por cadernos desde projeto experimental até análise de dados. Arquivos brutos, código e procedência das figuras precisam ser recuperáveis.

### 5.3 IA — documentação obrigatória
O uso de IA é permitido, mas **nas apresentações e no relatório final** deve ser declarado de forma transparente, abrangendo no mínimo, de forma não exaustiva:
1. identificação do agente/ferramenta;
2. modo de uso e grau de autonomia;
3. dados fornecidos;
4. fluxo de prompt, revisão humana, integração e critérios de aceitar/rejeitar/editar;
5. verificação e validação **por humanos** da corretude, reprodutibilidade e ausência de erros conceituais/implementação;
6. seções, códigos e resultados produzidos total ou parcialmente com assistência de IA.

Registrar ocorrências relevantes em [`07-registro-de-uso-ia.md`](07-registro-de-uso-ia.md); isso não substitui a apresentação da declaração nos slides e relatório.

## 6. Entrega e integridade (seção 6)
- O **diretório de trabalho versionado** centraliza todos os arquivos necessários à avaliação (scripts, cadernos, código-fonte, slides, texto etc.). Estrutura é livre.
- **Submissão:** enviar arquivo **`.tgz` contendo a integralidade do diretório de trabalho**, no Moodle, conforme orientações e cronograma.
- Submissão implica declaração de autoria, atribuição correta a fontes públicas consultadas e ciência de regras contra plágio.
- Este ZIP inicial de contexto **não é a submissão `.tgz` da Etapa 2**.

## 7. Referências operacionais
- Critérios de cada marco: [`04-plano-etapa-2.md`](04-plano-etapa-2.md).
- Definições propostas na Etapa 1: [`02-proposta-cientifica.md`](02-proposta-cientifica.md).
- Registro de IA: [`07-registro-de-uso-ia.md`](07-registro-de-uso-ia.md).

### Não afirmado pelo enunciado
Não foram especificados: comandos de implementação, ferramenta única obrigatória de análise, quantidade fixa de slides, obrigatoriedade de CUDA Events/NVML/R em particular, ou limite estatístico universal. Esses aspectos são decisões técnicas do grupo a fundamentar nas aulas.
