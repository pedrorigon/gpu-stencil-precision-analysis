# Registro de campanhas e custódia dos dados brutos

Este registro responde, para cada campanha, onde estão os dados brutos, quantas cópias verificadas existem e para que a evidência pode ser usada. Ele cobre o requisito de custódia (§13.3 e §17.1 do padrão metodológico; P0.3 do roteiro da auditoria). Cada linha aponta para o registro do caderno de laboratório, que tem os detalhes da coleta. **NV** marca o que não foi verificado; não é ausência de dados.

## Política em vigor e pendência

- **[VALIDADO] Layout (DEC-058, D4).** Brutos de execuções do ReproHPC ficam em `experiments-raw-output/<experimento>/<nó>/<execução>/`, **fora do Git** (`.gitignore`); análises derivadas ficam em `experiments-results/<experimento>/<nó>/<execução>/<análise>/`, versionadas. Cada publicação tem recibo SHA-256 e manifesto; `reprohpc experiment fetch` copia e reconfere os recibos na chegada.
- **[DECIDIDO, usuário em 25/11/2026, DEC-075] Brutos nunca entram no Git comum,** por falta de espaço. A DEC-015, que previa versionar a parte em texto de `data/raw/` e nunca foi aplicada, fica substituída. Os resultados derivados (`experiments-results/`, cerca de 1 MB hoje) continuam no Git comum.
- **[PENDENTE, escolha do usuário] Git LFS para brutos pesados.** O GitHub aceita Git LFS, e a pergunta é se ele cabe. Fatos, conferidos em 25/11/2026:
  - O plano Pro inclui 10 GiB de armazenamento LFS e 10 GiB de banda por mês, o mesmo que o Free. O excedente é medido e cobrado. Com orçamento zero, o LFS fica bloqueado até o mês seguinte.
  - A banda conta a cada download (clone ou fetch), na conta do dono do repositório. Um clone de uma campanha de 10 GiB gasta a banda do mês.
  - Objetos LFS removidos do histórico continuam contando na cota. A única limpeza por conta própria é apagar e recriar o repositório.

  Tamanhos conhecidos: as cópias históricas do `5e4cb1e` e do `58f44a5` têm 16 e 33 GiB, e cada uma deixou 52 GiB de estados no nó. Uma execução do `publication-smoke` tem cerca de 20 MiB, e uma do `precision-tradeoff` deve ficar entre 0,5 e 3 GiB por nó (270 ensaios de 2 a 12 MiB).

  **Recomendação:**
  1. Não versionar `experiments-raw-output/` em LFS: um `git add` inteiro consumiria a cota de forma irreversível.
  2. Para campanhas científicas encerradas e verificadas que caibam na cota, um arquivo comprimido por execução numa pasta dedicada (por exemplo, `raw-archive/<experimento>/<execução>.tar.zst` com o SHA-256 ao lado) é viável em LFS. Nas máquinas que não precisam dele, inclusive o clone do PCAD, configurar `lfs.fetchexclude`.
  3. Para as campanhas históricas grandes e o arquivamento final, usar um repositório de dados com DOI, como o Zenodo (até 50 GB por registro), com o pacote RO-Crate do `reprohpc campaign export` (P3.2).
  4. Em qualquer caso, manter duas cópias verificadas de trabalho (PCAD e estação, ou disco externo).

  A opção 2 precisa do `git-lfs`, que não está instalado nesta estação e pode entrar pelo flake. Ela só é configurada se o usuário confirmar, porque implica custo e upload. [Cotas do GitHub](https://docs.github.com/billing/managing-billing-for-git-large-file-storage/about-billing-for-git-large-file-storage) · [Remoção de objetos LFS](https://docs.github.com/en/repositories/working-with-files/managing-large-files/removing-files-from-git-large-file-storage)
- **[PROPOSTA] Duas cópias verificadas por campanha científica.** Uma no armazenamento do PCAD (`results_dir` do perfil de implantação) e uma na estação de análise, cada uma conferida pelo recibo. Em cada host, `reprohpc results EXECUÇÃO --attest` lista os recibos verificados ali e o SHA-256 de cada um; a mesma lista nos dois hosts comprova as duas cópias. O hash da lista entra na coluna "Cópias" abaixo.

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
| Validação consolidada ([EXP-20261124-02](../research-logbook/experiments/EXP-20261124-02-reprohpc-consolidated-validation.md), [EXP-20261125-01](../research-logbook/experiments/EXP-20261125-01-reprohpc-field-validation.md)) | 24–25/11 | operacional | PCAD, se os jobs rodaram | — | Estado desconhecido; PCAD inacessível |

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
