# Validações técnicas

| Validação | Finalidade | Linhas |
|---|---|---:|
| [publication-smoke/](publication-smoke/experiment.json) | Construção leve, calibração, recibos, checkpoints e retomada | 4 |
| [native-stencil-smoke/](native-stencil-smoke/experiment.json) | Build e CTest completos, uma réplica atômica com matriz de tratamentos em tamanho real, FP64 e métricas | 18 |
| [grid5000-smoke/](grid5000-smoke/README.md) | Verificar implantação OAR e a pilha de execução em Lille | 4 |
| [controller-overhead/](controller-overhead/README.md) | Medir overhead de instrumentação, controlador e checkpoints com comparação bloqueada | Depende do desenho |

O [protocolo integrado de campo](field-acceptance.md) governa a próxima alocação PCAD. Os perfis em `_config/` apontam as validações para `.reprohpc/validations/raw` e `.reprohpc/validations/results`. As definições registram `automation_validation_only` e sua evidência fica fora da série científica.
