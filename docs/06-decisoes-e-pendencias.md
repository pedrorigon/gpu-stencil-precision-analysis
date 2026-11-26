# 06 — Decisões e pendências

**[OFICIAL]** As exigências de Análise de Desempenho são as do [enunciado](references/oficiais/descricao-trabalho.pdf). O método deve permitir auditoria de conclusões pelo código, dados e cadernos. **[ETAPA 1]** A [proposta vigente](references/oficiais/etapa-1-atualizada.pdf) declara 20 repetições por configuração, IC de 95% e tratamento descritivo de atípicos por Tukey. A escolha final de réplicas pelo piloto e a emenda do modelo ficam justificadas no pré-registro. **[AULA]** Blocos, replicação e aleatorização orientam o desenho. [Fundamentação](03-fundamentacao-metodologica.md)

## Decisões vigentes

| Decisão | Consequência para as próximas coletas |
|---|---|
| DEC-003, 004 e 018 | Preservar os baselines originais, a correção de buffers do HotSpot3D, as políticas numéricas e o ambiente CUDA/Nix |
| DEC-026 e 041 | Binários e fonte com revisão verificada. Uma tentativa válida por linha na estimativa principal. Tentativas adicionais, falhas, desfechos tipados e censura permanecem auditáveis |
| DEC-046 | Adequação no domínio físico do Fletcher, em p e q, com razão por plano ≤ 0,1. Erro absoluto máximo ≤ 0,001 K no HotSpot3D |
| DEC-049 e 050 | Identidade separada de estratégia e implementação. κ integra o protocolo descritivo de discretização |
| DEC-058, 063, 065 e 072 | ReproHPC gerencia alocação, controles, calibração, checkpoints e publicação. Telemetria do framework a 0,5 s e instrumentação nativa a 20 ms têm papéis distintos |
| DEC-073 e 075 | Blocos atômicos dentro de sessões. Q1 é estimativa, H2b e H3 HotSpot3D são confirmatórias, H4 e os desfechos são descritivos. As oito decisões estão no pré-registro |
| DEC-076 | Validação de campo em uma alocação, seguida de preparação R5. LFS com verificação de encerramento, revisão, protocolo e cota |
| DEC-077 | Nova série científica integrada. Catálogo único, submódulo na raiz, derivados em Git comum e pacotes brutos elegíveis no próprio layout de brutos. O diário mantém pré-registros, saídas calculadas e revisão humana |

Referências [Métricas e adequação](05-metricas-e-validacao.md) · [Emenda](09-emenda-blocos-atomicos.md) · [Pré-registro](../lab-notebook/precision-tradeoff/preregistration.qmd) · [Custódia](campanhas.md)

## Estado e pendências

- **[VALIDADO]** O gitlink do ReproHPC fixa a revisão `32422697cf47420570285a862942c9f1b0e48a11`, que integra o HPCAtlas pelo contrato de alocação v1. Passaram 47 testes do HPCAtlas e 482 do ReproHPC. A validação da alocação usou escalonadores simulados e consultas de leitura. [Interface de alocação](reprohpc-integration.md)
- **[VALIDADO]** Os três geradores CSV reproduzem byte a byte os desenhos correspondentes. Os resultados de teste local servem à validação de software.
- **[VALIDADO]** O build completo de CUDA 12.9 para SM 86 concluiu. Passaram 148 testes Python/R de integração e análise e 10 casos CTest executáveis sem GPU, incluindo inspeção de PTX e hashes dos originais. O Quarto renderizou o índice, os dois cadernos e os dois pré-registros com Pandoc 3.8.3. A renderização parametrizada foi conferida com uma edição parcial sintética, figura incorporada e pré-registro intacto.
- **[PENDENTE]** Os casos CTest que executam kernels ficaram sem validação neste host por falta de driver NVIDIA utilizável. O aceite científico continua vinculado a medições em hardware real.
- **[PENDENTE]** Aceite sob os controles reais de Tupi ou Grace. Conferir a trava gráfica e de memória caso a política do nó as exija antes de aceitar qualquer linha. [Protocolo de campo](../validations/field-acceptance.md)
- **[PENDENTE]** Executar o piloto R5 em um nó, obter as componentes de variância e registrar \(J\), \(K\) e a semente confirmatória. [Diário R5](../lab-notebook/precision-replication-pilot/index.qmd)
- **[PENDENTE]** Completar a adequação espacial e a validação M1 de energia. P2.3 (colunas estruturais) e P3.4 (controles AMD) seguem adiados. [Plano de execução](11-plano-execucao-pesquisa.md)

A série atual começa sem dados de pesquisa anteriores. As decisões detalhadas e a documentação substituída estão no histórico do Git em `bf05c4e`.

## Registro de uma decisão

Para cada alteração metodológica, registrar data, responsável, fonte, justificativa, hipótese ou requisito afetado, critério, teste realizado e consequência para o pré-registro. Registros de dificuldade trazem evidência, diagnóstico e teste de regressão. Os resultados e conclusões de cada nova investigação ficam no diário.
