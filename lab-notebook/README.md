# Diário científico em Quarto

O [índice](index.qmd) ordena os experimentos científicos. As validações têm site próprio em [validations/](../validations/index.qmd) (DEC-080). Copie os dois [_templates](_templates/) para um diretório com o ID do experimento. Documente motivação, pergunta, hipóteses, fatores, desenho, condições de aceitação e plano de análise em `preregistration.qmd`. Prepare em `index.qmd` os chunks R que consumirão os dados declarados.

Quando o protocolo for registrado, a definição ReproHPC e a revisão Git identificam o pré-registro. O caderno de acompanhamento recebe emendas datadas, interpretação e a próxima pergunta. Use um link para a edição de análise revisada e registre responsável, data, ressalvas e avaliação das hipóteses.

## Renderizar antes da coleta

```bash
nix develop .#controller
quarto render lab-notebook
```

## Atualizar a partir de dados verificados

Depois de `reprohpc experiment fetch` ou da restauração de um pacote selado, use as execuções exatas:

```bash
python3 analysis/finalize.py experiments/precision-tradeoff --run "$RUN_TUPI" --run "$RUN_GRACE"
python3 analysis/finalize.py validations/precision-replication-pilot --run "$R5_RUN"
```

Para buscar uma execução antes da análise, use `--target`, `--execution` e `--deployment` ou `--from`. Uma cadeia de campanha por alvo pode receber o evento de execução com `--campaign TARGET=DIRETÓRIO`. O controlador lê o inventário de publicações e gera os diagnósticos declarados para execuções encerradas. A síntese lê os recibos de `experiments-raw-output/` (ou `validations/raw-output/`), confere os derivados em `experiments-results/` (ou `validations/results/`) e mantém toda linha do plano na reconciliação de cobertura. A lista de alvos vem do protocolo. R5 exige uma execução em um único nó.

A síntese é identificada pelos hashes dos recibos, fontes, plano de análise e ambiente. Ela gera um `snapshot.json` e, quando há dados elegíveis, tabelas e gráficos em R. Coletas parciais podem gerar QA. A evidência confirmatória fica indeterminada enquanto faltam alvos, desfechos ou métricas previstas. O HTML registra o manifesto de entrada e a cobertura, preservando os mesmos arquivos QMD. A interpretação permanece sob revisão humana.

Cada renderização finalizada fica em `lab-notebook/_site/<experimento>/<sha256>/` ou `validations/_site/<validação>/<sha256>/`. Uma repetição com a mesma identidade verifica os artefatos existentes. A edição em HTML é local. [Parâmetros do Quarto](https://quarto.org/docs/computations/parameters.html) · [Custódia](../docs/campanhas.md)
