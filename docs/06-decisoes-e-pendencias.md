# 06 — Registro de decisões, riscos e pendências

> **Natureza:** documento vivo, voltado a distinguir o que foi **apresentado**, **proposto**, **validado** ou **não realizado**.  
> **Não é um relato de experimentos já executados.** Preencher decisões apenas com evidências e identificação de quem as aprovou.

## Convenções de estado
- **APRESENTADO:** consta no PDF atualizado da Etapa 1.
- **PROPOSTO:** sugestão ainda não aprovada/executada.
- **PENDENTE:** exige decisão, verificação ou experimento.
- **VALIDADO:** acompanhado de teste, artefato, logs e aprovação humana.
- **SUBSTITUÍDO:** histórico preservado, decisão atual apontada.

## 1. Estado inicial factual (criação do pacote documental)
| Item | Estado | Evidência/observação |
|---|---|---|
| Repositório GitHub | **INFORMADO PELO USUÁRIO** | Nome `gpu-stencil-precision-analysis`; usuário informou ter criado/clonado, não houve inspeção local desta cópia |
| Contexto científico e rubrica | **DOCUMENTADO** | Enunciado e slides atualizados copiados em `references/oficiais/` |
| Materiais das aulas | **DOCUMENTADOS** | PDFs acessíveis das aulas 1–11 e 13; URLs das aulas 4, 6, 10, 12, 13 indexados em `docs/03` |
| Escolha por medição e aplicações | **APRESENTADO** | Etapa 1 slides 4–8 |
| Implementações das precisões | **NÃO VERIFICADO/REALIZADO NESTE PACOTE** | Os documentos não constituem código funcional |
| Reserva/acesso às GPUs | **NÃO VERIFICADO** | Não assumir disponibilidade, privilégios ou versões |
| FP32/FP64 validado | **NÃO REALIZADO NESTE PACOTE** | Exigir testes independentes |
| Resultados de tempo, erro ou memória | **INEXISTENTES NESTE PACOTE** | Não há benchmark medido |
| DoE executado | **NÃO REALIZADO** | Exemplo de código no plano é apenas ilustrativo |
| Documento literário executável | **NÃO REALIZADO** | A produzir durante desenvolvimento técnico |

## 2. Decisões apresentadas na Etapa 1 (não confundidas com validação)
| ID | Item apresentado | Status |
|---|---|---|
| E1-01 | Aplicações Fletcher e HotSpot3D | APRESENTADO |
| E1-02 | Medição em GPUs L40S, RTX 4090, H200* | APRESENTADO; H200 condicionada |
| E1-03 | Referência FP64 nativa/emulada | APRESENTADO; implementação pendente |
| E1-04 | FP32, BF16, FP16, FP8 e FP4** | APRESENTADO; FP4 condicional |
| E1-05 | Tempo total, kernels, cópia, throughput, speedup | APRESENTADO; janelas pendentes |
| E1-06 | Memória pico, redução, GPU utilization por NVML | APRESENTADO; instrumentação pendente |
| E1-07 | L2 relativo, distância ULP, erro máximo e evolução temporal | APRESENTADO; protocolo pendente |
| E1-08 | 20 execuções independentes, IQR e IC95% Student | APRESENTADO; independência real a verificar |
| E1-09 | Nix, controle CPU/GPU, warm-up e metadados | APRESENTADO; viabilidade a verificar |

`*` conforme disponibilidade Grid'5000. `**` se houver suporte adequado.

## 3. Pendências técnicas numeradas

### DEC-001 — Versões-fonte e variantes de ambas as aplicações
**Status:** PENDENTE.  
**Problema:** referências são URLs de repositório, não commits imutáveis.  
**Alternativas:** submódulos fixados, vendorização com licença, scripts de checkout com SHA.  
**Critério:** implementação original identificável, compilação reproduzível, código licenciado apropriadamente.  
**Evidência esperada:** commits SHAs, hash de fonte, build logs, testes.

### DEC-002 — Referência FP64 nativa versus emulada
**Status:** PENDENTE.  
**Problema:** as variantes de código citadas na análise preliminar usam `float` em partes centrais. “FP64” não fica pronto apenas selecionando GPU.  
**Alternativas:** reimplementação consistente com `double` (preferencialmente nativa); emulação por software identificada como categoria distinta.  
**Critério:** fidelidade à mesma discretização e condições; testes de CPU/checkpoints, resultados finitos, análise de erro.  
**Risco:** FP64 emulada pode distorcer comparação temporal e não deve ser agrupada silenciosamente com FP64 nativa.

### DEC-003 — Corretude do buffer final no HotSpot3D
**Status:** HIPÓTESE TÉCNICA A TESTAR.  
**Origem:** inspeção anterior do `cuda/hotspot3D/opt1.cu` da versão pública apontou troca `tIn_d ↔ tOut_d` a cada timestep seguida de cópia do ponteiro `tOut_d`. Isso **pode** copiar o estado anterior.  
**Teste:** casos de 1 e 2 timesteps, saída GPU × CPU e inspeção de qual buffer contém o último estado; checar outras implementações/correções antes de alterar.  
**Evidência:** commit/trecho, saída, diagnóstico e teste de regressão.  
**Não afirmar bug confirmado sem executar/validar.**

### DEC-004 — Tipos numéricos e políticas de conversão
**Status:** PENDENTE.  
**Critério:** especificar separadamente armazenamento, cálculo e acumulação, tipos de coeficientes, FMA, arredondamento e tratamento de subnormais. FP8/FP4 podem requerer quantização explícita; Tensor Core throughput não garante vantagem para stencil.

### DEC-005 — Matriz de GPU × estratégia
**Status:** PENDENTE.  
**Critério:** confirmar CC, GPU, CUDA/driver, biblioteca, permissões e instruções efetivas; marcar inviável separadamente de “testado e lento”. Não presumir FP4 nativa em Ada/Hopper.

### DEC-006 — Workloads e parâmetros físicos
**Status:** PENDENTE.  
**Critério:** testar 1/2 timesteps para corretude; selecionar grids representativos e com duração adequada; especificar coeficientes/contornos, tamanhos e hash. Modelo TTI é específico do Fletcher, quando pertinente.

### DEC-007 — Delimitação e método dos tempos
**Status:** PENDENTE.  
**Critério:** escopo `T_total`, eventos, cópias, streams, sincronizações, tempo de análise numérica separado; considerar instrumentação e sobreposição.

### DEC-008 — NVML e estabilidade da plataforma
**Status:** PENDENTE.  
**Critério:** registrar janela/amostragem/valores, recursos compartilhados, idle memory, clocks e temperatura; identificar o que pode ser configurado legalmente/sem privilégios. Não inferir ocupação de SM da NVML.

### DEC-009 — DoE e inferência estatística
**Status:** PENDENTE.  
**Critério:** selecionar fatores/níveis e blocos de aleatorização, registrar semente, diferenciação entre piloto e 20 repetições, avaliar independência/pseudorreplicação e construir IC do contraste relevante.

### DEC-010 — Comparação de acurácia
**Status:** PENDENTE.  
**Critério:** referenciar mesma malha, timestep e grandeza; definir ULP por formato, política de `NaN`, `Inf`, zeros, conversões, checkpoints, tratamento de denominador nulo de L2 e propriedades físicas.

### DEC-011 — Publicação e licença dos PDFs das aulas
**Status:** PENDENTE DE AVALIAÇÃO HUMANA.  
**Problema:** os slides foram fornecidos pelo usuário para consulta; disponibilizar material de terceiros em GitHub público pode exigir permissão/licença.  
**Proposta:** manter cópias locais no ZIP, **ignorar `references/aulas/**/*.pdf` no Git por padrão** até verificar direito de redistribuição; os docs preservam nomes e links de proveniência.

## 4. Propostas operacionais ainda não aprovadas
- Começar HotSpot3D FP32/FP64 em uma GPU disponível, usar dois workloads válidos, três replicações somente para piloto (12 execuções). **Não substitui 20 da proposta**.
- R/tidyverse para gerador de DoE e R Markdown para análise; ferramentas exemplificativas coerentes com aulas, não impostas pelo professor.
- Separar fase de coleta e análise em diretórios específicos quando a implementação começar; a estrutura técnica ainda será decidida.

## 5. Modelo para adicionar uma decisão
```markdown
### DEC-012 — Título
Status: PENDENTE | PROPOSTO | VALIDADO | SUBSTITUÍDO
Data e responsável pela decisão:
Contexto / fonte (PDF, aula, issue, código):
Hipótese ou necessidade:
Alternativas e consequências:
Decisão e justificativa:
Critério de aceitação:
Teste realizado e logs/evidências:
Impacto na Etapa 1, rubrica e artigos:
```

## 6. Dificuldades e soluções — ledger (inicialmente vazio)
Nenhum experimento foi realizado na geração deste pacote. **Não listar dificuldades fictícias para preencher DIFF.** Quando surgirem, registrar: ID, data, descrição, evidência da falha, diagnóstico, hipóteses descartadas, solução (ou pendência), teste de regressão e consequência metodológica.

## 7. Como manter este arquivo
- Toda decisão importante deve ser assinada/aprovada por humano.
- Atualizar estado quando mudar; não apagar histórico. Referenciar commits e dados reais.
- Se uma decisão contrariar algo declarado na Etapa 1, explicar a mudança e sua motivação científica.
