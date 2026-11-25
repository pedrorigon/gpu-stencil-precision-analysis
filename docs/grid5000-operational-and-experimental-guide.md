# Validação do estudo no Grid’5000

O ReproHPC fornece o perfil `grid5000/lille`, integração com OAR, inspeção da alocação, implantação da imagem e publicação. O projeto define o [smoke em Chuc](../validations/grid5000-smoke/README.md), [perfil de implantação](../validations/_config/grid5000.json) e [receita Debian 13](../validations/grid5000-smoke/provision-debian13.sh).

Use o gateway ou alias SSH de sua conta e confirme as permissões, o nó e a imagem disponível quando planejar a validação. A receita do estudo prepara a pilha CUDA e o runtime no nó de uma alocação `deploy`. O plano de implantação usa `reprohpc experiment deploy`. A validação em campo depende de autorização específica. [Manual do ReproHPC](../reprohpc/README.md) · [Documentação do Grid’5000](https://www.grid5000.fr/w/Grid5000:User_Guide)
