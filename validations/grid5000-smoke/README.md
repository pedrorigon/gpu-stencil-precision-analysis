# Grid’5000 smoke

Validação técnica do fluxo com uma GPU, alocação OAR de implantação e quatro tratamentos FP32/FP64. O [manifesto](experiment.json) fixa a seleção. O [perfil](../_config/grid5000.json) adapta caminhos e conta à instalação do estudo. O [guia de campo](../../docs/grid5000-operational-and-experimental-guide.md) descreve a responsabilidade do ReproHPC e desta receita.

A conferência local usa a resposta OAR simulada para montar o plano de implantação. A DEC-079 autoriza o aceite inicial da A100. Verificar admissão, nó, imagem, janela e controles do sítio antes de aplicar o plano. Registrar ambiente, worker, binários, controles e resultados verificados. [DEC-079](../../docs/06-decisoes-e-pendencias.md)
