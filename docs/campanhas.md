# Registro de campanhas e custódia dos dados brutos

Este registro responde, para cada campanha, onde estão os dados brutos, quantas cópias verificadas existem e para que a evidência pode ser usada. Ele cobre o requisito de custódia (§13.3 e §17.1 do padrão metodológico; P0.3 do roteiro da auditoria). Cada linha aponta para o registro do caderno de laboratório, que tem os detalhes da coleta. **NV** marca o que não foi verificado; não é ausência de dados.

## Política em vigor

- **[VALIDADO] Layout (DEC-058, D4).** Brutos de experimentos ficam em `experiments-raw-output/<experimento>/<nó>/<execução>/`; análises derivadas ficam em `experiments-results/<experimento>/<nó>/<execução>/<análise>/`, versionadas. Cada publicação tem recibo SHA-256 e manifesto. `reprohpc experiment fetch` copia e reconfere os recibos na chegada.
- **[DECIDIDO, usuário em 25/11/2026, DEC-075] Brutos nunca entram no Git comum,** por falta de espaço. A DEC-015, que previa versionar a parte em texto de `data/raw/` e nunca foi aplicada, fica substituída. Os resultados derivados (`experiments-results/`, cerca de 1 MB hoje) continuam no Git comum.
- **[DECIDIDO, DEC-076]** Git LFS recebe somente execuções encerradas de experimentos registrados como científicos, sob `raw-archive/<experimento>/<nó>/<execução>.tar.zst`. A soma SHA-256 fica ao lado em Git comum. Validações têm brutos em `validations-raw-output/`, logs fora do Git e resultados derivados selecionados em `validations-results/`. O piloto R5 é exploratório. Os caminhos antigos nas evidências e seus hashes registram o que foi coletado naquelas revisões.
- **[PROPOSTA] Duas cópias verificadas por campanha científica.** Uma no armazenamento do PCAD (`results_dir` do perfil de implantação) e uma na estação de análise, cada uma conferida pelo recibo. Em cada host, `reprohpc results EXECUÇÃO --attest` lista os recibos verificados ali e o SHA-256 de cada um; a mesma lista nos dois hosts comprova as duas cópias. O hash da lista entra na coluna "Cópias" abaixo.

## Preparação e publicação LFS

```bash
nix develop .#controller
python3 tools/archive_raw.py "$RUN"
python3 tools/archive_raw.py "$RUN" --publish --usage "$ACCOUNT_STORAGE_RECEIPT"
```

A primeira chamada verifica as publicações e calcula tamanho e SHA-256 localmente. A publicação exige que o limite superior atual de bytes da conta mais o tamanho integral do novo objeto caiba em **9.000.000.000 bytes**. A margem é de 1 GB decimal sobre o teto de 10 GB solicitado. O GitHub Pro tem limite de 2 GB por arquivo LFS e cotas de 10 GB de armazenamento e banda por mês. Cada download consome banda da conta proprietária. [Cota incluída](https://docs.github.com/en/billing/reference/product-usage-included) · [Limite por arquivo](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-git-large-file-storage) · [Cobrança](https://docs.github.com/en/billing/concepts/product-billing/git-lfs)

O relatório de faturamento por período soma o consumo por hora e o armazenamento mensal acumulado reinicia no começo do ciclo. Para publicar, use uma evidência verificável e atual de um **limite superior de bytes armazenados em toda a conta** incluindo objetos antigos ou envios em trânsito. O responsável pelo faturamento registra a evidência num JSON local com os campos `account`, `scope: "account"`, `metric: "stored_bytes_upper_bound"`, `bytes` (inteiro arredondado para cima), `verified_at` (ISO 8601 com fuso) e `source` (referência da evidência). A validade é de 15 minutos. Se a fonte disponível informar apenas consumo acumulado, se omitir repositórios ou se houver uploads concorrentes fora da estimativa, a publicação aguarda uma fonte que sustente o limite. Um relatório vazio, a soma dos ponteiros do repositório e o uso de um único repositório são insuficientes. [API de faturamento](https://docs.github.com/en/rest/billing/usage#get-billing-usage-report-for-a-user) · [Cálculo do armazenamento](https://docs.github.com/en/billing/concepts/product-billing/git-lfs#how-use-of-git-lfs-is-measured)

O script compara a conta ao destino de `origin`, verifica a cota novamente antes de enviar e publica um commit contendo só o ponteiro e a soma SHA-256. Ele usa a identidade Git do operador e um índice temporário. Atualize o checkout normalmente após uma publicação. No PCAD, `GIT_LFS_SKIP_SMUDGE=1` evita buscar os arquivos durante checkout. Para os históricos com 16–33 GiB, a custódia continua nas cópias verificadas e o arquivamento final previsto usa RO-Crate e um repositório de dados com DOI.

## Campanhas

| Campanha (registro) | Período | Natureza | Brutos documentados em | Cópias verificadas | Estado |
|---|---|---|---|---|---|
| Estudo padronizado e validações v2 ([EXP-20261108-01](../research-logbook/experiments/EXP-20261108-01-estudo-padronizado.md), [EXP-20261112-01](../research-logbook/experiments/EXP-20261112-01-validacao-estrategias.qmd)) | 08–12/11 | exploratória | `data/raw/` da estação de então; derivados em `results/precision-v2-20261109`, `results/processed` | NV | Derivados versionados sem os brutos correspondentes nesta estação |
| Conferência do critério ([EXP-20261113-01](../research-logbook/experiments/EXP-20261113-01-criterio-dominio.md)) | 13/11 | exploratória | job 837807 no PCAD | NV | — |
| Fatorial `5e4cb1e` na grace1 ([DEC-045 e pendências do `docs/06`](06-decisoes-e-pendencias.md)) | até 10/11 | exploratória | só no SSD local da grace1, segundo o `docs/06`: sem `raw.tar` nem `COPIA_FINAL.txt` no `/home` | **nenhuma** | Cópia avulsa proposta no `docs/06`, não registrada como feita |
| Fatorial `d285fc3`, coorte histórica da DEC-047 ([EXP-20261116-01](../research-logbook/experiments/EXP-20261116-01-fatorial-d285fc3.md)) | a partir de 16/11 | científica (plano `docs/09` fixado antes) | PCAD: cadeias na tupi6 e na grace2, com cópia final ao `/home` ao fim de cada campanha (DEC-047) | **NV, prioridade** | Coleta pendente na última atualização (17/11) |
| Versões Tensor Core ([EXP-20261116-02](../research-logbook/experiments/EXP-20261116-02-kernels-tensor-core.md)) | 16/11 | exploratória | PCAD, Tupi | NV | Grace pendente |
| Refinamento FP64 ([EXP-20261117-01](../research-logbook/experiments/EXP-20261117-01-refinamento-dec050.md)) | 17/11 | exploratória | `results/tmp` (estação) e job 838455 | NV | Job interrompido por falha de serialização |
| Validações do ReproHPC ([EXP-20261117-02](../research-logbook/experiments/EXP-20261117-02-reprohpc-migration.md) a [EXP-20261118-04](../research-logbook/experiments/EXP-20261118-04-reprohpc-phase0-acceptance.md)) | 17–18/11 | operacional | `experiments-raw-output/publication-smoke/tupi4/` na estação de análise de então (fora do Git); análises em `experiments-results/publication-smoke/` | uma cópia verificada na estação (255 arquivos, EXP-20261118-04); a do PCAD, NV | Fase 0 aceita |
| Sobrecarga da telemetria ([EXP-20261118-05](../research-logbook/experiments/EXP-20261118-05-telemetry-overhead.md)) | 18/11 | exploratória registrada (DEC-063) | `experiments-raw-output/telemetry-overhead/tupi5/` na estação de análise de então | uma cópia na estação; a do PCAD, NV | Decisão tomada: 0,5 s equivalente |
| Validação consolidada ([EXP-20261124-02](../research-logbook/experiments/EXP-20261124-02-reprohpc-consolidated-validation.md), [EXP-20261125-01](../research-logbook/experiments/EXP-20261125-01-reprohpc-field-validation.md)) | 24–25/11 | operacional | PCAD, recibo da sessão 0001 na Tupi | NV | Job 840490 falhou antes da coleta e o 840491 pulou a execução. Nenhum job encontrado para a tentativa Grace |

A estação Linux atual não tem `experiments-raw-output/` nem `data/raw/`. Os registros de 17 e 18/11 se referem à estação de análise usada então: os `analysis.json` antigos têm caminhos de macOS. Os brutos dessas campanhas estão nessa estação e no PCAD, sem cópia nesta máquina.

## Como fechar uma linha

1. No PCAD, sem carga no frontend: listar as execuções e rodar `reprohpc results EXECUÇÃO --attest` para cada uma.
2. Copiar com `reprohpc experiment fetch DIR --target T`, que reconfere os recibos, ou, para campanhas anteriores ao ReproHPC, com `rsync` seguido de `sha256sum -c` sobre o `MANIFEST.sha256` da campanha.
3. Rodar `--attest` na cópia e comparar as listas. Registrar aqui o hash da lista, a data e os dois locais.
4. Para a coorte `d285fc3`: confirmar se a coleta terminou, consolidar e fazer as duas cópias antes de qualquer reanálise.

## Arquivamento final (P3.2)

Para uma campanha científica registrada, o ReproHPC mantém uma cadeia de eventos com hash (`reprohpc campaign`):

1. **Ao registrar o protocolo:** `reprohpc campaign init CAMPANHA CONFIG`, com a configuração congelada do alvo (`reprohpc configure` ou `experiment plan`). A definição guarda o plano, o `trials_sha256` e o hash científico.
2. **Emenda antes de novos dados:** `reprohpc campaign amend CAMPANHA CONFIG --reason "…"`.
3. **A cada execução verificada:** `reprohpc campaign record CAMPANHA EXECUÇÃO`. Execuções com plano ou hash científico diferentes da definição selecionada são recusadas.
4. **Arquivamento:** `reprohpc campaign export CAMPANHA --into DIR` escreve eventos, grafo W3C PROV, inventário de sessões, índice HTML e metadados RO-Crate 1.1 com o SHA-256 de cada arquivo. O pacote, com os brutos verificados, vai para um repositório de dados com DOI (por exemplo, Zenodo), escolhido pelo usuário. **[PENDENTE]** Depende do registro do `precision-tradeoff` e da escolha do repositório.
