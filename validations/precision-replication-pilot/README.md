# Piloto R5 para dimensionamento

**[REGISTRADO em 03/12/2026]** Depois da validação de campo, fixar um alvo e um único nó. O desenho prevê 108 ensaios em seis blocos atômicos, dois por alocação. São necessárias ao menos três alocações com esses dois blocos elegíveis em cada aplicação, sob a mesma trava de GPU. Pela emenda de 03/12/2026, o piloto mede sob o orçamento de potência (DEC-081), com as formas de bloco ajustadas da GPU (DEC-083), e as três alocações seguem em cadeia no mesmo nó (`--chain 3 --dependency-chain`). Cada execução, no `tupi2` e no `grace2`, começa quando a tabela de formas da sua GPU estiver congelada pelo V11b.

**Emenda em 04/12/2026, depois da coleta no `grace2` (DEC-086).** A invariante de tempo da §8 do plano de análise
passa a comparar a mesma simulação: `kernel_region_s ≤ time_total_s`. Antes, a mediana das repetições
(`kernel_time_per_sim_s`) era comparada com `time_total_s`, que mede só a primeira repetição. Sob o orçamento de
potência, a primeira repetição do HotSpot3D nas cargas limitadas rodou de 6 a 10% mais rápido que a mediana. A regra
anterior excluiu 19 das 108 linhas válidas do `grace2`, e o HotSpot3D ficou sem regra de sessões. A análise do `grace2`
é refeita num snapshot novo, e o snapshot `1fcac04f…` fica preservado. A emenda vale para o `tupi2` e para os X.

**Emenda 2 em 04/12/2026, depois da parada no `tupi2` (Slurm `843004`, DEC-087).** O protocolo aceita uma linha
abaixo do teto quando uma amostra carregada vizinha está limitada por potência. No nono ensaio da execução
`75037110…`, uma amostra ficou 45 MHz abaixo do teto, duas leituras depois da amostra limitada, e a sessão parou. A
NVML calcula a potência como média de cerca de 1 s, e o limitador reage a essa média. A vizinhança passa de uma para
duas leituras, cerca de 1 s com o monitor a 0,5 s. As outras proteções não mudam: nenhum evento térmico, de
desaceleração ou de freio, nenhum clock acima do teto, memória travada e o mesmo limite de potência. A execução parada
fica preservada no PCAD, com oito ensaios válidos num bloco incompleto, e não entra no dimensionamento. O R5 do `tupi2`
roda numa execução nova da mesma definição, com o ReproHPC `dfdc23a` ou posterior. A execução do `grace2` não muda,
porque a regra só amplia a aceitação.

**Emenda 3 em 04/12/2026, depois da análise do `tupi2` (DEC-088).** A regra de sessões da energia passa a exigir a
mesma cobertura do tempo, e um bloco que perdeu linhas de energia pela regra da DEC-084 continua no ajuste com as linhas
elegíveis. No `tupi2`, cinco dos 108 ensaios passaram de 2% entre contador e integral. O viés é sistemático: o contador
ficou acima da integral em todos os ensaios, com mediana de +1,19%. Pela cobertura anterior, que exigia blocos
completos de energia elegível, a energia desse nó ficava sem regra. A análise do `tupi2` é refeita num snapshot novo,
e o snapshot `23caeefb…` fica preservado. O `grace2` não muda, porque todos os seus blocos tinham energia elegível.

**Decisão em 04/12/2026 (DEC-089).** O estudo confirmatório usa, em cada nó, 7 alocações com 2 blocos cada, e a
semente de ordem 20261204. Os números e a justificativa estão no [pré-registro](../../lab-notebook/precision-tradeoff/preregistration.qmd).

Conferir o desenho com `reprohpc experiment design validations/precision-replication-pilot`. Planejar duração com `reprohpc experiment plan`, `--target`, `--node`, o perfil PCAD e `--estimate`. Quando houver um smoke nativo verificado da mesma família, usar `--from-run` para estimar o tempo dos ensaios e as margens operacionais. A DEC-079 autoriza a coleta após o aceite de campo, inclusive a verificação dos clocks gráfico e de memória sob carga. [Perfil PCAD](../_config/pcad.json) · [DEC-079](../../docs/06-decisoes-e-pendencias.md)

Depois da coleta, usar `analysis/finalize.py` com a execução exata. Comparar `modelo_ajustes.csv`, `modelo_componentes_variancia.csv` e `regra_sessoes.csv`. A decisão sobre \(J\), \(K\) e a semente confirmatória volta ao pré-registro do estudo e registra a diferença frente às 20 execuções da Etapa 1. [Protocolo do piloto](protocolo.qmd) · [Caderno](index.qmd)
