# Relatório final da Etapa 3. Da raiz do repositório:
#   nix develop .#report --command make -C report-etapa3
# "analise" refaz dados, figuras, tabelas e números a partir das entradas versionadas; "pdf" compila o texto; "slides" refaz as
# figuras e os números dos slides e os compila com XeLaTeX (lê tabelas/numeros.tex, gerado por "analise").
.PHONY: all analise pdf slides limpa
all: analise pdf slides
analise:
	cd .. && REPORT_DIR=report-etapa3 Rscript report-etapa3/R/principal.R
pdf:
	latexmk relatorio.tex
slides:
	cd .. && REPORT_DIR=report-etapa3 Rscript report-etapa3/slides/figuras.R
	cd slides && latexmk -xelatex -interaction=nonstopmode -halt-on-error slides.tex
limpa:
	latexmk -c relatorio.tex
	cd slides && latexmk -c slides.tex
