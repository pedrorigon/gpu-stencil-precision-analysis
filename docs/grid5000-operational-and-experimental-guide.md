# Validação do estudo no Grid’5000

O ReproHPC fornece o perfil `grid5000/lille`, integração com OAR, inspeção da alocação, implantação da imagem e publicação. O projeto define o [smoke em Chuc](../validations/grid5000-smoke/README.md), [perfil de implantação](../validations/_config/grid5000.json) e [receita Debian 13](../validations/grid5000-smoke/provision-debian13.sh).

Use o gateway ou alias SSH de sua conta e confirme permissões, nó e imagem ao planejar a validação. A receita prepara CUDA e runtime no nó da alocação `deploy`. O ReproHPC apresenta o plano em `experiment deploy`. A DEC-079 autoriza o aceite inicial da A100. O uso científico exige verificar os caminhos e os controles do desenho no sítio. [DEC-079](06-decisoes-e-pendencias.md) · [Manual do ReproHPC](../reprohpc/README.md) · [Documentação do Grid’5000](https://www.grid5000.fr/w/Grid5000:User_Guide)
