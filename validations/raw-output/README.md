# Brutos de validação

As validações guardam brutos em `<validação>/<nó>/<execução>/` (DEC-080), em duas cópias verificadas. Uma execução cujos arquivos conferem com os manifestos SHA-256 dela pode ser selada em `<validação>/<nó>/<execução>.tar.zst`, com o SHA-256 ao lado (DEC-104). O pacote selado usa Git LFS e fica fora da hidratação padrão. [Política de custódia](../../docs/campanhas.md)
