# Relatório final da Etapa 3: caminhos das entradas, catálogo das estratégias com nome legível, classe do estado e
# unidade de cálculo, rótulos das cargas e o tema das figuras, o mesmo do relatório da Etapa 2 (analysis/theme.R: TeX
# Gyre Heros, Okabe–Ito, vírgula decimal). Fase 2 da metodologia (aula 10): tudo sai dos dados por código.
suppressPackageStartupMessages({
  library(dplyr)
  library(tidyr)
  library(readr)
  library(purrr)
  library(stringr)
  library(tibble)
  library(jsonlite)
  library(ggplot2)
  library(scales)
})

REL <- normalizePath(Sys.getenv("REPORT_DIR", "report-etapa3"), mustWork = TRUE)
ROOT <- normalizePath(file.path(REL, ".."), mustWork = TRUE)

# Utilidades e regras de aceitação registradas da análise do fatorial (as mesmas da edição do E3).
source(file.path(ROOT, "analysis", "factorial", "R", "util.R"))
source(file.path(ROOT, "analysis", "factorial", "R", "accuracy.R"))
fix_locale()

# Figuras na largura do texto do acmsmall (394 pt = 5,45 pol.), com a fonte das figuras da Etapa 2.
Sys.setenv(STENCIL_FIG_W2 = Sys.getenv("STENCIL_FIG_W2", "5.45"))
source(file.path(ROOT, "analysis", "theme.R"))
LARGURA <- FIG_W2

# ---- Entradas ------------------------------------------------------------------------------------------------------------
EDICAO <- file.path(ROOT, "experiments-results", "precision-strategies-e3", "analyses",
                    "6cf618419360da60ce59b9dba561a6857fbe682c44f13495729d74730ee03ec7")
PLANO <- file.path(ROOT, "experiments", "precision-strategies-e3", "analysis-plan.json")
# Fidelidade do E3 (passo de validação, pré-registro §4): uma parte das tarefas em cada nó; brutos no Git LFS.
FIDELIDADE <- file.path(ROOT, "validations", "raw-output", "etapa3-dev",
                        c("tupi4/fid-tupi4-844146-4", "tupi5/fid-tupi5-844147-2", "tupi6/fid-tupi6-844148-2"))
GH200 <- file.path(ROOT, "validations", "results", "etapa3-gh200")
# Brutos do fatorial da GH200 (Git LFS): o inventário da GPU (JSON) e o tempo de cada execução (runs.csv).
GH200_BRUTOS <- file.path(ROOT, "validations", "raw-output", "etapa3-dev", "gh200", "run-2085441")
SAIDA_DADOS <- file.path(REL, "dados")
SAIDA_FIGURAS <- file.path(REL, "figuras")
SAIDA_TABELAS <- file.path(REL, "tabelas")
options(stencil.fig_dir = SAIDA_FIGURAS)

le_csv <- function(path) read_csv(path, col_types = cols(.default = col_character()), progress = FALSE)

# ---- Integridade das entradas ------------------------------------------------------------------------------------------
# Cada entrada é conferida contra o manifesto que a acompanha antes da análise: as tabelas da edição do E3 e da validação
# da GH200 (outputs*.sha256), os brutos da fidelidade e da GH200 (MANIFEST.sha256, só os arquivos lidos) e o runs_all.csv
# contra o hash gravado no snapshot da edição. Um hash diferente interrompe o relatório.
MANIFESTOS <- list(
  list(arquivo = file.path(EDICAO, "e3", "outputs.sha256"), filtro = NULL),
  list(arquivo = file.path(EDICAO, "factorial", "outputs.sha256"), filtro = NULL),
  list(arquivo = file.path(GH200, "outputs.sha256"), filtro = NULL),
  list(arquivo = file.path(GH200, "outputs_fidelidade.sha256"), filtro = NULL),
  list(arquivo = file.path(FIDELIDADE[1], "MANIFEST.sha256"), filtro = "fidelity/summary\\.csv$"),
  list(arquivo = file.path(FIDELIDADE[2], "MANIFEST.sha256"), filtro = "fidelity/summary\\.csv$"),
  list(arquivo = file.path(FIDELIDADE[3], "MANIFEST.sha256"), filtro = "fidelity/summary\\.csv$"),
  list(arquivo = file.path(GH200_BRUTOS, "hydra-1", "MANIFEST.sha256"), filtro = "factorial/(runs/.*\\.json|runs\\.csv)$"),
  list(arquivo = file.path(GH200_BRUTOS, "hydra-2", "MANIFEST.sha256"), filtro = "factorial/(runs/.*\\.json|runs\\.csv)$"),
  list(arquivo = file.path(GH200_BRUTOS, "hydra-3", "MANIFEST.sha256"), filtro = "factorial/(runs/.*\\.json|runs\\.csv)$"),
  list(arquivo = file.path(GH200_BRUTOS, "hydra-4", "MANIFEST.sha256"), filtro = "factorial/(runs/.*\\.json|runs\\.csv)$"),
  # Amostras de campo das rodadas de validação das estratégias (figuras dos estados)
  list(arquivo = file.path(ROOT, "validations", "raw-output", "etapa3-dev", "tupi1", "e3a-843694-4", "MANIFEST.sha256"), filtro = "fields/.*(manifest\\.json|\\.bin)$"),
  list(arquivo = file.path(ROOT, "validations", "raw-output", "etapa3-dev", "tupi1", "e3b-843694-5", "MANIFEST.sha256"), filtro = "fields/.*(manifest\\.json|\\.bin)$"),
  list(arquivo = file.path(ROOT, "validations", "raw-output", "etapa3-dev", "tupi1", "e3c-843694-6", "MANIFEST.sha256"), filtro = "fields/.*(manifest\\.json|\\.bin)$"))

confere_manifesto <- function(manifesto, filtro = NULL) {
  m <- read.table(manifesto, col.names = c("sha256", "arquivo"), colClasses = "character", quote = "", comment.char = "")
  if (!is.null(filtro)) m <- m[grepl(filtro, m$arquivo), , drop = FALSE]
  if (nrow(m) == 0) stop("Manifesto sem os arquivos esperados: ", manifesto)
  caminhos <- file.path(dirname(manifesto), sub("^\\./", "", m$arquivo))
  obtidos <- vapply(caminhos, sha256_file, character(1), USE.NAMES = FALSE)
  if (any(obtidos != m$sha256)) stop("Hash diferente do manifesto ", manifesto, ": ",
                                     paste(head(m$arquivo[obtidos != m$sha256], 5), collapse = ", "))
  nrow(m)
}

confere_entradas <- function() {
  n <- vapply(MANIFESTOS, function(x) confere_manifesto(x$arquivo, x$filtro), numeric(1))
  snap <- jsonlite::fromJSON(file.path(EDICAO, "snapshot.json"), simplifyVector = FALSE)
  procura <- function(x, chave) {
    if (!is.list(x)) return(NULL)
    if (!is.null(x[[chave]]) && is.character(x[[chave]])) return(x[[chave]])
    for (y in x) { r <- procura(y, chave); if (!is.null(r)) return(r) }
    NULL
  }
  esperado <- procura(snap, "native/runs_all.csv")
  if (is.null(esperado) || sha256_file(file.path(EDICAO, "native", "runs_all.csv")) != esperado)
    stop("runs_all.csv não confere com o snapshot da edição")
  message(sprintf("entradas conferidas: %d arquivos em %d manifestos e o runs_all.csv da edição", sum(n), length(n)))
  invisible(TRUE)
}

# ---- Aplicações e cargas ------------------------------------------------------------------------------------------------
APLICACOES <- c(fletcher = "Fletcher", hotspot3d = "HotSpot3D")

# Rótulo da carga: Fletcher pelo lado nominal do domínio (N³; as células incluem a borda absorvente), HotSpot3D pela grade.
rotulo_carga <- function(workload_id) {
  fl <- str_match(workload_id, "fl-tti-c(\\d+)-")[, 2]
  hs <- str_match(workload_id, "hs3d-(\\d+)x(\\d+)x(\\d+)-")
  ifelse(!is.na(fl), paste0(fl, "³"), paste0(hs[, 2], "²×", hs[, 4]))
}
# Identificador da carga a partir do nome curto do passo de validação ("c120", "1024x1024x8").
carga_de_validacao <- function(application, load) {
  ifelse(application == "fletcher", paste0("fl-tti-", load, "-a16-t0.5"), paste0("hs3d-", load, "-s5000"))
}

# ---- Catálogo ------------------------------------------------------------------------------------------------------------
# Família do projeto experimental, nome legível (no estilo da Etapa 2: formato + forma + arredondamento), classe do estado
# guardado e unidade que faz a aritmética. Classe e unidade vêm do contrato numérico de cada estratégia.
FAMILIAS <- c("Referência", "FP32 e formulações", "Cálculo em 16 bits", "Precisão mista", "Aritmética inteira",
              "Aritmética emulada", "Tensor Cores", "Emulação de precisão maior")
CLASSES <- c("FP64 e emulações", "32 bits", "16 bits", "Emulados de 19 a 28 bits")
UNIDADES <- c("CUDA Cores", "Tensor Cores", "Emulação em software")
CATALOGO <- tribble(
  ~application, ~precision, ~familia, ~classe, ~unidade, ~nome,
  "hotspot3d", "fp64", 1, 1, 1, "FP64",
  "hotspot3d", "fp32", 2, 2, 1, "FP32",
  "hotspot3d", "fp32d", 2, 2, 1, "FP32 + Inc",
  "hotspot3d", "fp32dsr", 2, 2, 1, "FP32 + Inc + SR",
  "hotspot3d", "fp32dc", 2, 2, 1, "FP32 + Inc centrado",
  "hotspot3d", "fp16c", 3, 3, 1, "FP16 + Inc centrado comp.",
  "hotspot3d", "fp16res", 4, 2, 1, "FP16 + resíduo FP16",
  "hotspot3d", "fp16wsr", 4, 3, 1, "FP16 + soma FP32 + SR",
  "hotspot3d", "bf16wsr", 4, 3, 1, "BF16 + soma FP32 + SR",
  "hotspot3d", "fp16t32", 4, 2, 1, "Tend. FP16, estado FP32",
  "hotspot3d", "bf16t32", 4, 2, 1, "Tend. BF16, estado FP32",
  "hotspot3d", "i32q24", 5, 2, 1, "Q24 em 32 bits",
  "hotspot3d", "i16q12sr", 5, 3, 1, "Q12 em 16 bits + SR",
  "hotspot3d", "i16q12", 5, 3, 1, "Q12 em 16 bits",
  "hotspot3d", "emue8m10", 6, 4, 3, "E8M10 emulado",
  "hotspot3d", "emue8m13", 6, 4, 3, "E8M13 emulado",
  "hotspot3d", "emue8m16", 6, 4, 3, "E8M16 emulado",
  "hotspot3d", "emue8m19", 6, 4, 3, "E8M19 emulado",
  "hotspot3d", "emufp16sr", 6, 3, 3, "FP16 emulado + SR",
  "hotspot3d", "emubf16sr", 6, 3, 3, "BF16 emulado + SR",
  "hotspot3d", "emup16", 6, 3, 3, "Posit(16,1) emulado",
  "hotspot3d", "tc16", 7, 3, 2, "TC FP16",
  "hotspot3d", "tc16h", 7, 3, 2, "TC FP16, acum. FP16",
  "hotspot3d", "tctf32", 7, 2, 2, "TC TF32",
  "hotspot3d", "tcbf16x9", 8, 2, 2, "TC BF16×9",
  "hotspot3d", "tctf32x3", 8, 2, 2, "TC 3×TF32",
  "hotspot3d", "oz64", 8, 1, 3, "FP64 + Emu (Ozaki)",
  "hotspot3d", "dw32", 8, 1, 3, "FP64 + Emu (2×FP32)",
  "hotspot3d", "tci8fp64", 8, 1, 2, "FP64 por INT8 (TC)",
  "hotspot3d", "tci8crt", 8, 1, 2, "FP64 por INT8 + CRT (TC)",
  "hotspot3d", "dp4afp64", 8, 1, 3, "FP64 por INT8 (DP4A)",
  "fletcher", "fp64", 1, 1, 1, "FP64",
  "fletcher", "fp32", 2, 2, 1, "FP32",
  "fletcher", "tc32control", 2, 2, 1, "FP32 em tiles do TC",
  "fletcher", "fp32diff", 2, 2, 1, "FP32 em diferenças",
  "fletcher", "fp32nd", 2, 2, 1, "FP32 adimensional",
  "fletcher", "bf16", 3, 3, 1, "BF16 em diferenças",
  "fletcher", "fp16nd", 3, 3, 1, "FP16 adimensional",
  "fletcher", "bf16nd", 3, 3, 1, "BF16 adimensional",
  "fletcher", "fp16ndsr", 4, 3, 1, "FP16 adim. + soma FP32 + SR",
  "fletcher", "fp16t32", 4, 2, 1, "Tend. FP16, estado FP32",
  "fletcher", "bf16t32", 4, 2, 1, "Tend. BF16, estado FP32",
  "fletcher", "fp16ndk", 4, 2, 1, "FP16 adim. + Kahan",
  "fletcher", "i32q24", 5, 2, 1, "Q24 em 32 bits",
  "fletcher", "emue6m9", 6, 3, 3, "E6M9 emulado",
  "fletcher", "emue8m10", 6, 4, 3, "E8M10 emulado",
  "fletcher", "emue8m13", 6, 4, 3, "E8M13 emulado",
  "fletcher", "emue8m16", 6, 4, 3, "E8M16 emulado",
  "fletcher", "emue8m19", 6, 4, 3, "E8M19 emulado",
  "fletcher", "emup16", 6, 3, 3, "Posit(16,1) emulado",
  "fletcher", "tc16", 7, 3, 2, "TC FP16",
  "fletcher", "tc16h", 7, 3, 2, "TC FP16, acum. FP16",
  "fletcher", "tcs16", 7, 3, 3, "Aritm. do TC FP16 em CUDA Cores",
  "fletcher", "tcbf16", 7, 3, 2, "TC BF16",
  "fletcher", "tcsbf16", 7, 3, 3, "Aritm. do TC BF16 em CUDA Cores",
  "fletcher", "tctf32", 7, 2, 2, "TC TF32",
  "fletcher", "bfp16tc16", 7, 3, 2, "TC FP16 + escala por bloco",
  "fletcher", "tcbf16x3", 8, 2, 2, "TC BF16×3",
  "fletcher", "tcbf16x6", 8, 2, 2, "TC BF16×6",
  "fletcher", "tcbf16x9", 8, 2, 2, "TC BF16×9",
  "fletcher", "tctf32x3", 8, 2, 2, "TC 3×TF32",
  "fletcher", "dw32", 8, 1, 3, "FP64 + Emu (2×FP32)",
  "fletcher", "tci8fp64", 8, 1, 2, "FP64 por INT8 (TC)",
  "fletcher", "tci8crt", 8, 1, 2, "FP64 por INT8 + CRT (TC)",
  "fletcher", "dp4afp64", 8, 1, 3, "FP64 por INT8 (DP4A)") %>%
  mutate(familia = factor(FAMILIAS[familia], levels = FAMILIAS),
         classe = factor(CLASSES[classe], levels = CLASSES),
         unidade = factor(UNIDADES[unidade], levels = UNIDADES),
         ordem = row_number())

# Cores da Etapa 2 por classe (cA a cD do pré-relatório; Okabe–Ito) e forma preenchível por unidade; o anel branco em
# volta de cada marcador separa os que se sobrepõem.
CORES_CLASSE <- setNames(c("#0072B2", "#D55E00", "#009E73", "#E69F00"), CLASSES)
FORMAS_UNIDADE <- setNames(c(21, 24, 22), UNIDADES)
# Divergente para razões em log: azul = mais rápida, vermelho = mais lenta, cinza claro no 1.
DIVERGENTE <- c(rapida = "#2370cd", neutro = "#efefef", lenta = "#c8393a")
CORES_ARQ <- c("RTX 4090" = "#0072B2", "GH200" = "#D55E00")

# Rótulos numéricos em português.
br <- function(x, digits = 2) formatC(x, format = "f", digits = digits, decimal.mark = ",", big.mark = ".")
br_sig <- function(x, sig = 2) {
  out <- formatC(signif(x, sig), format = "fg", digits = sig, decimal.mark = ",", big.mark = ".", flag = "#")
  sub("[,.]$", "", trimws(out))
}
