# Gera tudo o que o relatório da Etapa 3 lê: análises (dados/), figuras (figuras/), tabelas e números (tabelas/).
# Uso, da raiz do repositório: nix develop .#report --command make -C report-etapa3
Sys.setenv(REPORT_DIR = Sys.getenv("REPORT_DIR", "report-etapa3"))
for (f in c("comum.R", "analises.R", "figuras.R", "curvas.R", "campos.R", "outros.R", "evolucao.R", "tabelas.R")) source(file.path(Sys.getenv("REPORT_DIR"), "R", f))
confere_entradas()
res <- roda_analises()
rod <- carrega_rodadas()
grava_analises(res)
fig <- roda_figuras(res, rod)
roda_campos(res)
roda_evolucao()
extra <- roda_outros(res)
roda_tabelas(res, rod, c(extra, fig$numeros), fig$dec)
message("relatório: dados, figuras e tabelas em ", REL)
