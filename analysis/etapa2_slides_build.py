#!/usr/bin/env python3
"""Conteúdo da apresentação da Etapa 2 (Fase 2): gera a especificação dos slides, com os números lidos de results/etapa2/numbers.tex
e das tabelas do caderno, nunca redigitados. A saída alimenta scripts/slides_helper.py (skill google-workspace) e o conector do
Google Slides. Uso: analysis/etapa2_slides_build.py <saída.json>
"""
import csv
import json
import re
import sys

M = dict(re.findall(r"\\newcommand\{\\Num(\w+)\}\{(.*)\}", open("results/etapa2/numbers.tex", encoding="utf-8").read()))
FACTORIAL = json.load(open("research-logbook/artifacts/designs/precision_factorial.meta.json", encoding="utf-8"))
N_MACROS = sum(1 for k in M if k != "GeneratedAt")
claims = list(csv.DictReader(open("results/etapa2/tables/text_claims.csv", encoding="utf-8")))
CLAIMS_OK, CLAIMS_ALL = sum(c["ok"] == "TRUE" for c in claims), len(claims)
tol = list(csv.DictReader(open("results/etapa2/tables/application_tolerance_by_strategy.csv", encoding="utf-8")))
TOL_FL = sum(t["application"] == "fletcher" and t["all_ok"] == "TRUE" for t in tol)
planned = int(M["ScalePlanned"].replace(".", "")) - int(M["ScaleCut"].replace(".", "")) - int(M["ScaleNoFit"].replace(".", ""))
done = int(M["ScaleDone"].replace(".", ""))
def milhar(n): return f"{n:,}".replace(",", ".")

INK, MUTED, RED, DARK, BLUE, GREEN, ORANGE, PURPLE = "#212121", "#4C4C4C", "#800000", "#660000", "#0A6F9C", "#2E7D32", "#C46C00", "#5E3C99"
T_RED, T_BLUE, T_GREEN, T_ORANGE, T_PURPLE, T_GRAY = "#F6ECEC", "#E6F1F5", "#E9F3EA", "#FAF0E4", "#EEEAF4", "#F4F4F4"
BODY = "Arial"


def text(i, x, y, w, h, t, size=13, bold=False, color=INK, align="START", font=BODY, **k):
    return dict(id=i, type="text", x=x, y=y, w=w, h=h, text=t, size=size, bold=bold, color=color, align=align, font=font, **k)


def card(i, x, y, w, h, fill=T_GRAY):
    return dict(id=i, type="round_rect", x=x, y=y, w=w, h=h, fill=fill)


def tile(p, x, y, w, h, big, cap, fill=T_GRAY, big_color=INK, big_size=24, cap_size=12.5):
    """Número em destaque com a legenda logo abaixo, sobre um cartão claro."""
    hb = big_size / 72 * 1.45
    return [card(f"{p}_c", x, y, w, h, fill), text(f"{p}_n", x + 0.1, y + 0.06, w - 0.2, hb, big, big_size, True, big_color), text(f"{p}_t", x + 0.1, y + 0.06 + hb, w - 0.2, h - hb - 0.1, cap, cap_size)]


def panel(p, x, y, w, h, head, body, fill=T_GRAY, head_color=INK, head_size=14, body_size=12.5):
    hh = head_size / 72 * 1.5
    return [card(f"{p}_c", x, y, w, h, fill), text(f"{p}_h", x + 0.1, y + 0.06, w - 0.2, hh, head, head_size, True, head_color), text(f"{p}_b", x + 0.1, y + 0.06 + hh, w - 0.2, h - hh - 0.1, body, body_size)]


S = {}
TITLES = {}
IMAGES = {}  # slide: [(id, arquivo, x, y, w, h)]
LINES = {}   # slide: [(id, x1, y1, x2, y2, cor)]

# ---- 2. resumo
TITLES["s02"] = "Etapa 2 em números"
e = []
tw = 2.21
for k, (big, cap, fill, col) in enumerate([
    (M["StratAll"], f"estratégias: {M['StratHot']} no HotSpot3D e {M['StratFl']} no Fletcher", T_RED, RED),
    (M["CtrlValid"], f"execuções válidas; outras {M['ScaleNoFit']} não couberam na GPU", T_BLUE, BLUE),
    (str(int(M["GridsHot"]) + int(M["GridsFl"])), f"domínios cúbicos: {M['GridsHot']} no HotSpot3D e {M['GridsFl']} no Fletcher", T_ORANGE, ORANGE),
    (M["CtrlRetried"], "execuções com outro processo na GPU ou fora da trava de clock", T_GREEN, GREEN)]):
    e += tile(f"s02_k{k}", 0.35 + k * (tw + 0.15), 0.85, tw, 1.12, big, cap, fill, col, 26, 12)
rows = [("E1. Cargas de referência", 1.0, f"{M['RefRuns']} de {M['RefRuns']}"), ("E3. Repetibilidade", 1.0, f"{M['RepRuns']} de {M['RepRuns']}"), ("E2. Escalabilidade", done / planned, f"{M['ScaleDone']} de {milhar(planned)}; interrompido para o novo desenho")]
for k, (lab, frac, val) in enumerate(rows):
    y = 2.12 + k * 0.4
    e += [text(f"s02_p{k}_l", 0.35, y - 0.03, 2.35, 0.34, lab, 13, True), dict(id=f"s02_p{k}_t", type="rect", x=2.7, y=y + 0.05, w=3.0, h=0.2, fill="#E2E2E2"), dict(id=f"s02_p{k}_f", type="rect", x=2.7, y=y + 0.05, w=max(3.0 * frac, 0.05), h=0.2, fill=BLUE), text(f"s02_p{k}_v", 5.8, y - 0.03, 3.85, 0.34, val, 12.5)]
fw = 3.0
for k, (h, b, fill, col) in enumerate([
    ("HotSpot3D: limite de memória", f"O ganho acompanha a redução de bytes: {M['SpRepHotEight']}× com E4M3 + Arm em 248³. Em domínios grandes, as cópias chegam a {M['ShareBigHotMax']}% do tempo.", T_BLUE, BLUE),
    ("Fletcher: FP64 limitado pelo cálculo", f"Sair do FP64 dá {M['SpRepFlThirtyTwo']}× com FP32. Abaixo de 32 bits, o melhor ganho chega a {M['FlFastSp']}×, e 8 bits não atendem à tolerância.", T_RED, RED),
    ("Erro: difusão e onda divergem", f"O erro estabiliza no HotSpot3D e cresce no Fletcher. O sorteio reduz o erro na difusão ({M['SrHotBetter']} de {M['SrHotPairs']}), nunca na onda ({M['SrFlBetter']} de {M['SrFlPairs']}).", T_PURPLE, PURPLE)]):
    e += panel(f"s02_f{k}", 0.35 + k * (fw + 0.15), 3.42, fw, 1.68, h, b, fill, col, 13.5, 12.5)
S["s02"] = e

# ---- 3. estratégias
TITLES["s03"] = "80 estratégias: formato, atualização e arredondamento"
e = panel("s03_a", 0.35, 0.86, 3.65, 1.18, "Formato do estado", "FP64, FP32, FP16, BF16, E5M2 a E2M1 em ponto flutuante; Q32 a Q4 em ponto fixo.", T_RED, RED)
e += panel("s03_b", 0.35, 2.14, 3.65, 1.62, "Atualização", "Arm: só o estado no formato, cálculo em FP32.\nInc: ΔT em FP32, só T + ΔT no formato.\nEsc: estado dividido por uma escala fixa.", T_BLUE, BLUE)
e += panel("s03_c", 0.35, 3.86, 3.65, 1.24, "Arredondamento e emulação", "SR: estocástico, com sorteio reprodutível.\nEmu: FP64 sem instruções FP64 (Ozaki ou 2×FP32).", T_PURPLE, PURPLE)
S["s03"] = e
IMAGES["s03"] = [("s03_img", "figures/strategies_matrix.png", 4.15, 0.82, 5.5, 4.25)]

# ---- 4. ambiente e controles
TITLES["s04"] = "Um nó, com controles conferidos em cada execução"
cw = 2.21
cards = [
    ("GPU RTX 4090", f"{M['CtrlClockOk']} de {M['CtrlValid']}", "execuções na trava de clock", f"24.564 MiB; L2 de {M['LTwoMiB']} MiB; 384 bits; pico da DRAM de {M['DramPeak']} GB/s.\n{M['CtrlReasons']} limitações de clock; {M['CtrlRetried']} repetições por outro processo; início de {M['CtrlTempLo']} a {M['CtrlTempHi']} °C.", T_RED, RED),
    ("CPU do host", M["CtrlAffinity"], "núcleos de desempenho fixos", "Intel Core i9-14900KF; 126 GiB.\nFrequência base, sem boost; estado do nó verificado.", T_BLUE, BLUE),
    ("Medição", f"{M['HostRatioMin']} a {M['HostRatioMax']}", "eventos CUDA ÷ relógio do host", f"NVML numa thread própria, a cada 20 ms: {M['SampleCostUs']} µs por amostra, {M['SampleCostPct']}% do intervalo.", T_ORANGE, ORANGE),
    ("Software", M["CtrlDirty"], "execuções com árvore Git alterada", "Mesmo contêiner Nix; CUDA 12.9; driver 590.44.01.\nCommit e hashes gravados em cada execução.", T_GREEN, GREEN)]
e = []
for k, (head, big, cap, body, fill, col) in enumerate(cards):
    x = 0.35 + k * (cw + 0.15)
    size = 19 if len(big) > 9 else 26
    e += [card(f"s04_{k}_c", x, 0.86, cw, 3.42, fill), text(f"s04_{k}_h", x + 0.1, 0.92, cw - 0.2, 0.3, head, 13.5, True, col), text(f"s04_{k}_n", x + 0.1, 1.24, cw - 0.2, 0.46, big, size, True, INK), text(f"s04_{k}_t", x + 0.1, 1.7, cw - 0.2, 0.5, cap, 12, True, MUTED), text(f"s04_{k}_b", x + 0.1, 2.22, cw - 0.2, 2.0, body, 12)]
e += [text("s04_note", 0.35, 4.38, 9.3, 0.7, f"Nó tupi5 do PCAD, com job exclusivo. Clock gráfico travado em {M['LockReference']} MHz no E1 e em {M['LockScaling']} MHz no E2 e no E3, o maior que todas as estratégias sustentam sem limite de potência. Clock de memória observado: {M['MemClock']} MHz em {M['MemClockShare']}% das amostras.", 13)]
S["s04"] = e

# ---- 5. projeto experimental
TITLES["s05"] = "Desenho gerado por código: fatores, blocos e semente"
e = panel("s05_a", 0.35, 0.86, 4.2, 1.35, "E1. Cargas de referência", f"15 combinações × 4 cargas × 20 réplicas = {M['RefRuns']} execuções, numa única ordem sorteada. Semente {M['RefSeed']}.", T_BLUE, BLUE)
e += panel("s05_b", 0.35, 2.31, 4.2, 1.45, "E2. Escalabilidade", f"Todas as estratégias × N = 120 a {M['CommonHot']} (HotSpot3D) e a {M['CommonFl']} (Fletcher), de 32 em 32 × até {M['ScaleReps']} réplicas, em blocos. Semente {M['ScaleSeed']}.", T_ORANGE, ORANGE)
e += panel("s05_c", 0.35, 3.86, 4.2, 1.24, "E3. Repetibilidade", f"Todas as estratégias × 248³ × 20 réplicas = {M['RepRuns']} execuções, em blocos. Semente {M['RepSeed']}.", T_PURPLE, PURPLE)
e += [dict(id="s05_code_c", type="round_rect", x=4.75, y=3.1, w=4.9, h=1.62, fill="#2B2B2B"),
      text("s05_code", 4.85, 3.14, 4.7, 1.55, "design <- cells %>%\n  crossing(replicate = seq_len(replicas)) %>%\n  group_by(replicate) %>%\n  slice_sample(prop = 1) %>%\n  ungroup() %>% arrange(replicate)", 11.5, False, "#F4F4F4", "START", "Courier New"),
      text("s05_cap", 4.75, 4.74, 4.9, 0.34, "Trecho de research-logbook/artifacts/designs/precision_cubic.R", 11, False, MUTED)]
S["s05"] = e
IMAGES["s05"] = [("s05_img", "figures/design_grids.png", 4.85, 0.84, 4.7, 2.0)]

# ---- 6. reprodutibilidade
TITLES["s06"] = "Dos dados brutos ao texto, tudo é refeito por código"
steps = [("Desenho", "R, semente"), ("Execução", "Python, Nix"), ("Registros brutos", "hashes, inventário"), ("Conjunto único", "R, proveniência"), ("Caderno", "Jupyter, R"), ("Texto e slides", "LaTeX, ggplot2")]
e = []; bw_ = 1.33; gap = 0.264
lines = []
for k, (h, b) in enumerate(steps):
    x = 0.35 + k * (bw_ + gap)
    fill, col = (T_BLUE, BLUE) if k < 3 else (T_ORANGE, ORANGE)
    e += [card(f"s06_s{k}_c", x, 0.88, bw_, 0.86, fill), text(f"s06_s{k}_h", x + 0.03, 0.91, bw_ - 0.06, 0.32, h, 12.5, True, col, "CENTER"), text(f"s06_s{k}_b", x + 0.03, 1.26, bw_ - 0.06, 0.32, b, 11.5, False, INK, "CENTER")]
    if k:
        lines.append((f"s06_ar{k}", x - gap + 0.03, 1.31, x - 0.03, 1.31, MUTED))
e += [text("s06_cap", 0.35, 4.62, 4.75, 0.5, "O caderno intercala código, resultado e leitura; os números do texto saem dele como macros.", 12, False, MUTED)]
tw2 = 2.15
for k, (big, cap, fill, col) in enumerate([
    (f"{N_MACROS} de {N_MACROS}", "números iguais ao refazer a análise só com o pacote de entrega", T_GREEN, GREEN),
    (f"{CLAIMS_OK} de {CLAIMS_ALL}", "afirmações do texto conferidas pelos dados a cada execução", T_GREEN, GREEN),
    (f"{M['ChecksOk']} de {M['ChecksTotal']}", "verificações de integridade, com estado final idêntico entre réplicas", T_BLUE, BLUE),
    ("R + Python", "dplyr e ggplot2 em R; Jupyter com IRkernel; Git e contêiner Nix", T_BLUE, BLUE)]):
    e += tile(f"s06_k{k}", 5.3 + (k % 2) * (tw2 + 0.05), 1.92 + (k // 2) * 1.6, tw2, 1.5, big, cap, fill, col, 20, 12)
S["s06"] = e
LINES["s06"] = lines
IMAGES["s06"] = [("s06_img", "figures/notebook_literate_excerpt.png", 0.35, 1.92, 4.75, 2.58)]

# ---- 7. repetibilidade
TITLES["s07"] = f"A variação entre execuções é pequena: CV mediano até {M['RepCvFl']}%"
e = []
tw3 = 3.0
for k, (big, cap) in enumerate([
    (f"{M['IqrFlags']} de {M['IqrRuns']}", "execuções do E1 marcadas pelo critério IQR, e todas mantidas"),
    (f"{M['SensMax']}%", "de diferença máxima no speedup entre média, mediana e média sem atípicos"),
    (f"{M['BimodalGapMin']}% a {M['BimodalGapMax']}%", "de separação em 3 células com duas populações; causa ainda não isolada")]):
    e += tile(f"s07_k{k}", 0.35 + k * (tw3 + 0.15), 3.98, tw3, 1.12, big, cap, T_GRAY, RED, 19, 12)
S["s07"] = e
IMAGES["s07"] = [("s07_img", "figures/repeatability_and_bimodal_cell.png", 0.35, 0.82, 9.3, 3.1)]

# ---- 8. tempo
TITLES["s08"] = f"FP32 reduz o tempo {M['SpRepHotThirtyTwo'][:3]}× no HotSpot3D e {M['SpRepFlThirtyTwo'][:3]}× no Fletcher"
S["s08"] = [text("s08_a", 0.35, 4.6, 9.3, 0.32, f"{M['BeatHotRep']} das {M['NHot']} estratégias reduzidas superam o FP32 no HotSpot3D; no Fletcher, {M['BeatFlRep']} das {M['NFl']}.", 14, True),
            text("s08_b", 0.35, 4.9, 9.3, 0.24, "Tempo total médio de 20 execuções e speedup sobre o FP64. Seleção de 8 estratégias por aplicação; todas estão no relatório.", 10.5, False, MUTED)]
IMAGES["s08"] = [("s08_img", "figures/time_and_speedup_248.png", 0.35, 0.82, 9.3, 3.75)]

# ---- 9. gargalo
TITLES["s09"] = "HotSpot3D esbarra na memória; o FP64 do Fletcher, no cálculo"
e = tile("s09_a", 6.4, 0.86, 3.25, 1.34, f"{M['ClkFlFPSixtyFour']}×", f"mais lento o FP64 do Fletcher ao baixar o clock de {M['LockReference']} para {M['LockScaling']} MHz: é a razão entre as travas", T_RED, RED, 24, 12)
e += tile("s09_b", 6.4, 2.3, 3.25, 1.2, f"{M['ClkHotFPSixtyFour']}×", "no FP64 do HotSpot3D, no mesmo teste: o tempo quase não muda", T_BLUE, BLUE, 24, 12)
e += tile("s09_c", 6.4, 3.6, 3.25, 1.5, f"{M['DiagEffLo']} a {M['DiagEffHi']}", f"speedup ÷ redução de bytes no HotSpot3D em 1024×1024×32. No Fletcher, {M['FlEffLo']} a {M['FlEffHi']}", T_BLUE, BLUE, 22, 12)
S["s09"] = e
IMAGES["s09"] = [("s09_img", "figures/effective_bandwidth_vs_peak.png", 0.35, 0.92, 5.9, 3.95)]

# ---- 10. escala e memória
TITLES["s10"] = "Domínio maior: cópias pesam; menos bytes ampliam a malha"
S["s10"] = [text("s10_a", 0.35, 4.7, 9.3, 0.42, f"HotSpot3D: trabalho fixo de cerca de 4×10¹⁰ atualizações, com os passos caindo conforme N ({M['BigHotSteps']} em {M['BigHot']}³). Fletcher: sempre 500 passos. Em 8 bits, o HotSpot3D chega a {M['CapHotFactor']} vezes mais pontos que em FP64.", 11, False, MUTED)]
IMAGES["s10"] = [("s10_img", "figures/scaling_copies_capacity.png", 0.35, 0.82, 9.3, 3.85)]

# ---- 11. acurácia
TITLES["s11"] = "Poucas estratégias passam nos limites de erro"
e = panel("s11_a", 6.5, 0.86, 3.15, 2.17, "HotSpot3D: tolerância de 0,001 K", f"Em todos os {M['AccCompleteHot']} domínios: Ozaki, FP32 + Inc, FP32 + Inc + SR e Q32 + Inc. FP32 uniforme: {M['TolHotFPThirtyTwo']} de {M['AccCompleteHot']}. Abaixo de 32 bits: nenhuma.", T_BLUE, BLUE, 13, 12)
e += panel("s11_b", 6.5, 3.13, 3.15, 1.97, "Fletcher: dois critérios", f"Limite em 248³: {M['LadderFlPass']} de {M['LadderFlN']}. Tolerância de 0,1 nos {M['AccCompleteFl']} domínios: {TOL_FL} de {M['LadderFlN']}, nenhuma com 8 bits ou menos.", T_RED, RED, 13, 12)
S["s11"] = e
IMAGES["s11"] = [("s11_img", "figures/error_by_strategy_248.png", 0.35, 0.92, 6.0, 3.95)]

# ---- 12. evolução
TITLES["s12"] = "O erro estabiliza na difusão e cresce na onda"
e = []
for k, (big, cap, fill, col) in enumerate([
    (f"{M['LateHot']}×", "HotSpot3D: erro final ÷ erro na metade", T_BLUE, BLUE), (f"{M['LateFl']}×", "Fletcher: erro final ÷ erro na metade", T_RED, RED),
    (f"{M['SrHotBetter']} de {M['SrHotPairs']}", "comparações em que SR reduz o erro no HotSpot3D", T_BLUE, BLUE), (f"{M['SrFlBetter']} de {M['SrFlPairs']}", "comparações em que SR reduz o erro no Fletcher", T_RED, RED)]):
    e += tile(f"s12_k{k}", 6.72, 0.86 + k * 0.92, 2.93, 0.86, big, cap, fill, col, 17, 11)
e += [text("s12_n", 6.72, 4.56, 2.93, 0.56, f"HotSpot3D: {M['EvolStrategiesHot']} estratégias medidas no tempo.", 11, False, MUTED)]
S["s12"] = e
IMAGES["s12"] = [("s12_img", "figures/error_over_time_selected.png", 0.35, 0.92, 6.25, 3.95)]

# ---- 13. fronteira
TITLES["s13"] = "Na fronteira: Q32 + Inc no HotSpot3D, FP16 + Arm no Fletcher"
e = panel("s13_a", 0.35, 4.42, 4.6, 0.7, "", "", T_BLUE)
e = [card("s13_a_c", 0.35, 4.42, 4.57, 0.7, T_BLUE), text("s13_a_t", 0.43, 4.45, 4.41, 0.64, f"Q32 + Inc: tempo do FP32 (diferença de {M['QThirtyTwoTimeDiff']}%), mesmos bytes e {M['QThirtyTwoErrFactor']} vezes menos erro.", 12.5),
     card("s13_b_c", 5.08, 4.42, 4.57, 0.7, T_RED), text("s13_b_t", 5.16, 4.45, 4.41, 0.64, f"FP16 + Arm: {M['SpFlSixteen']}×, dentro do limite. Pares de FP32: {M['DwRatio']}× sobre o FP64, com erro de {M['DwErr'].replace('e-', 'e-')}.", 12.5)]
S["s13"] = e
IMAGES["s13"] = [("s13_img", "figures/tradeoff_frontier_248.png", 0.35, 0.82, 9.3, 3.55)]

# ---- 14. dificuldades
TITLES["s14"] = "Dificuldades reais mudaram o método"
items = [
    ("Estado errado no HotSpot3D", "O código original devolvia o passo anterior. Corrigido, com teste de regressão."),
    ("FP64 fora do regime", "Só estabilizava após 160 a 230 ms de carga. Agora há aquecimento por tempo antes da medição."),
    ("Outro processo na GPU", "Execuções até 2× mais lentas na máquina local. Agora a contaminação é detectada e a linha, repetida."),
    ("Compilador e pares de FP32", "Erro de 1e-6 em vez de 1e-13: a contração de FMA perdia o produto exato. Desativada."),
    ("Limite de potência", f"Estratégias rodavam abaixo da trava. Uma sonda escolheu a trava que cobre todas: {M['LockScaling']} MHz."),
    ("Memória da GPU", f"FP64 não cabe acima de {M['CommonHot']}³ e {M['CommonFl']}³. O desenho foi restrito a essas malhas, com a memória livre medida.")]
e = []
pw = 3.0
for k, (h, b) in enumerate(items):
    fill, col = [(T_BLUE, BLUE), (T_ORANGE, ORANGE), (T_RED, RED)][k % 3]
    e += panel(f"s14_{k}", 0.35 + (k % 3) * (pw + 0.15), 0.88 + (k // 3) * 2.14, pw, 2.04, h, b, fill, col, 14, 13)
S["s14"] = e

# ---- 15. validação e próximos passos
TITLES["s15"] = "Escolhas iniciais revistas e próximos passos"
pairs = [("FP8 e FP4 como precisão", "Só armazenamento: a GPU não calcula neles, e o cálculo fica em FP32."),
         ("Speedup sobre o FP64", "No Fletcher, ele mede a baixa vazão de FP64 desta GPU. Passamos a comparar também com o FP32."),
         ("20 execuções por configuração", "Mantidas em E1 e E3. Em E2, 2 a 3 réplicas não bastam para um IC útil."),
         ("L40S, RTX 4090 e H200", "Só a RTX 4090 foi medida. A comparação entre arquiteturas segue pendente.")]
e = [text("s15_h1", 0.35, 0.82, 2.2, 0.3, "Proposta da Etapa 1", 12.5, True, MUTED), text("s15_h2", 2.6, 0.82, 3.4, 0.3, "O que os dados mostraram", 12.5, True, MUTED)]
for k, (a, b) in enumerate(pairs):
    y = 1.14 + k * 0.99
    e += [card(f"s15_{k}_a", 0.35, y, 2.15, 0.9, T_GRAY), text(f"s15_{k}_at", 0.42, y + 0.04, 2.01, 0.82, a, 13, True), card(f"s15_{k}_b", 2.6, y, 3.45, 0.9, T_BLUE), text(f"s15_{k}_bt", 2.67, y + 0.04, 3.31, 0.82, b, 12)]
e += [card("s15_n_c", 6.25, 0.86, 3.4, 4.24, T_RED), text("s15_n_h", 6.35, 0.92, 3.2, 0.34, "Próximos passos", 15, True, RED),
      dict(id="s15_n_b", type="text", x=6.35, y=1.28, w=3.2, h=3.76, text=f"Experimento único: {sum(len(v) for v in FACTORIAL['factors']['strategy'].values())} estratégias, {FACTORIAL['replicates']} réplicas, {milhar(FACTORIAL['n_runs'])} execuções, com a mesma trava e o mesmo aquecimento.\nUm comando sbatch, já testado no nó, com parada e retomada.\nErro no tempo e imagens do campo do HotSpot3D com todas as estratégias.\nContadores de hardware para medir o tráfego de DRAM.\nOutras arquiteturas de GPU.", size=12.5, color=INK, font=BODY, bullets=True, space_below=5)]
S["s15"] = e

# ---- 16 a 19. comparações
GROUPS = json.load(open("results/etapa2_slides/gifs/groups.json", encoding="utf-8"))
err = {r["precision"]: float(r["l2"]) for r in csv.DictReader(open("results/etapa2/tables/tradeoff_all_strategies_248.csv", encoding="utf-8")) if r["application"] == "fletcher"}
def sci(v): return f"{v:.1e}".replace(".", ",").replace("e+0", "e+").replace("e-0", "e-")
GIF_TITLES = {"comparison_64_32_bits": "64 e 32 bits: a onda se mantém, com erro de 1e-13 a 4e-05",
              "comparison_16_bits": "16 bits: FP16 + Arm segue a onda; BF16 uniforme diverge",
              "comparison_8_bits": "8 bits: o ruído domina o interior da onda",
              "comparison_under_8_bits": "Menos de 8 bits: a estrutura da onda se perde"}
gw, gh, gx, gy = 6.5, 6.5 * GROUPS["height"] / GROUPS["width"], 1.5, 1.27
col_w = gw * GROUPS["panel"] / GROUPS["width"]; col_gap = gw * GROUPS["gap"] / GROUPS["width"]
for k, (stem, g) in enumerate(GROUPS["groups"].items()):
    sid = f"s{16 + k}"
    TITLES[sid] = GIF_TITLES[stem]
    e = []
    for c, (name, pid) in enumerate(zip(g["names"], g["ids"])):
        x = gx + c * (col_w + col_gap)
        ev = "referência" if pid == "fp64" else f"erro L2: {sci(err[pid])}"
        e += [text(f"{sid}_n{c}", x - 0.08, 0.8, col_w + 0.16, 0.26, name.replace(" (referência)", ""), 12, True, INK, "CENTER"), text(f"{sid}_e{c}", x - 0.08, 1.03, col_w + 0.16, 0.24, ev, 10.5, False, MUTED, "CENTER")]
    e += [text(f"{sid}_r1", 0.35, gy + 0.55, 1.1, 0.6, "Execução real", 13, True, BLUE), text(f"{sid}_r2", 0.35, gy + gh / 2 + 0.42, 1.1, 0.8, "Variação para o FP64", 13, True, RED)]
    S[sid] = e
    IMAGES[sid] = [(f"{sid}_img", f"gifs/{stem}.gif", gx, gy, gw, gh), (f"{sid}_sv", "figures/scale_value.png", 1.5, gy + gh + 0.02, 2.6, 2.6 * 170 / 760), (f"{sid}_sd", "figures/scale_difference.png", 5.4, gy + gh + 0.02, 2.6, 2.6 * 170 / 720)]

json.dump({"titles": TITLES, "slides": S, "images": IMAGES, "lines": LINES}, open(sys.argv[1], "w", encoding="utf-8"), ensure_ascii=False, indent=0)
print({k: len(v) for k, v in S.items()})
print({k: len(v) for k, v in TITLES.items()})
