Fase A (antes de ler interpretações), 2026-12-07

Recalculo independente a partir dos brutos (raw_trials.csv): grade_em idêntica aos brutos (296/296); inclinações, IC e vereditos da H4 idênticos à tabela; estatísticas da H3 idênticas.
Nenhuma exclusão disparou (0 saturação, 0 não finitos, estagnação RN máx 3%, piso nunca).

H4:
- Fletcher estado RN: -1.004 [-1.058,-0.949] (c376), -1.002 [-1.044,-0.960] (c184). Com L2: -1.01. Sólido, mas determinístico: IC = falta de ajuste.
- HS3D estado SR: -0.980 [-0.994,-0.966] (1024), -0.910 [-0.935,-0.885] (512). Curvatura significativa (coef. quadrático por semente 0.013 [0.010,0.017]; 0.026 [0.020,0.033]); inclinação local em 512 cai a -0.66 em M=9-10.
- HS3D incremento SR: -0.988 [-1.010,-0.966] (1024), -1.002 [-1.022,-0.983] (512). Limpo.
- HS3D incremento RN: -0.574 [-1.56,0.41] (1024), -2.00 [-3.18,-0.83] (512). Não monótono (M=10 > M=9 nos dois). Sem M=9 em 512: -1.77 [-2.19,-1.35] (fora da faixa). Sem dedup em 1024: -0.668 [-1.52,0.18].

H3: 0/25 fora em todas; mediana log2 ~ -0.002; rho estimado em células equilibradas -0.10..+0.085. Poder: regra registrada confirmaria com rho=0.5; tendência linear nunca dispara (span max 0.25 com rho=1). Métrica DEC-046 (razão por plano) segue quadratura pior: |log2| até 0.36, 12%/4% fora.

Desenho/construto:
- c376 = c184 numa caixa maior (mesmo dx, dt, fonte, meio homogêneo, horizonte); evolução idêntica no início.
- HS3D 1024: T 1240-1335 K, lsb 0.125 (512: 372-418 K, lsb 0.03125). Transição SR do incremento em 1024 fora/na borda da janela (M=7 atende em 4/5 sementes).
- "Estado" HS3D inclui potência e condição inicial no formato; codificação centrada no meio de faixa invariante teórica; erro inicial enorme (512 K em E5M1), amortecido; erro final ainda caindo em t=5000 -> adequação depende do horizonte.
- Coeficientes do Fletcher: não monotonia é da métrica razão por plano; em L2 a série é monótona com inclinação ~ -1.
- Faixa ±0.2 definida depois da V20 (V20 -0.85 conhecido), dita "da teoria" sem derivação.
- Janela RN do incremento 6..10 (1 acima da transição), contra a regra "3 abaixo a 3 acima".
- Sem regra de agregação da H4.

Procedimento:
- Mudanças de código de análise (79d84bc: dedup e determinismo; rótulo confirmatory) feitas durante a coleta (checkpoints 1-3 publicados antes); não mudam vereditos.
- Determinismo: código compara erros; verifiquei SHA-256 idêntico (ambas as repetições na sessão 1).
- Sessão 2 reutilizou o preparo da sessão 1 (CTest não repetido).
