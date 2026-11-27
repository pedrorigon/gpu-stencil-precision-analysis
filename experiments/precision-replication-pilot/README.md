# Piloto R5 para dimensionamento

**[PROPOSTA]** Depois da validação de campo, fixar um alvo e um único nó. O desenho prevê 108 ensaios em seis blocos atômicos, dois por alocação. São necessárias ao menos três alocações com esses dois blocos elegíveis em cada aplicação, sob a mesma trava de GPU.

Conferir o desenho com `reprohpc experiment design experiments/precision-replication-pilot`. Planejar duração com `reprohpc experiment plan`, `--target`, `--node`, o perfil PCAD e `--estimate`. Quando houver um smoke nativo verificado da mesma família, usar `--from-run` para estimar o tempo dos ensaios e as margens operacionais. A DEC-079 autoriza a coleta após o aceite de campo, inclusive a verificação dos clocks gráfico e de memória sob carga. [Perfil PCAD](../_config/pcad.json) · [DEC-079](../../docs/06-decisoes-e-pendencias.md)

Depois da coleta, usar `analysis/finalize.py` com a execução exata. Comparar `modelo_ajustes.csv`, `modelo_componentes_variancia.csv` e `regra_sessoes.csv`. A decisão sobre \(J\), \(K\) e a semente confirmatória volta ao pré-registro do estudo e registra a diferença frente às 20 execuções da Etapa 1. [Pré-registro do piloto](../../lab-notebook/precision-replication-pilot/preregistration.qmd) · [Caderno](../../lab-notebook/precision-replication-pilot/index.qmd)
