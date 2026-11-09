## Testes e oráculos do HotSpot3D (contexto de validação)

### `test_hotspot3d_analytic.py`

**Purpose:** Verificar propriedades da discretização sem chamar a referência CPU do binário para FP32/FP64.

**Inputs & Assumptions:**
- Lê `params` do `result.json`, converte `cc,ce,cn,ct,stepDivCap` para `Fraction` e calcula a recorrência uniforme (`tests/correctness/test_hotspot3d_analytic.py:L29-L33`, `L35-L63`).
- Para balanço global usa `math.fsum` sobre potência/estado e a identidade de conservação dos fluxos internos (`L64-L92`).

**Outputs & Effects:**
- Exige campo uniforme (`min==max`), erro limitado em relação à recorrência exata, distinção de passo e resíduo global dentro de `10u` (`L54-L62`, `L82-L92`).

**Cross-Function Dependencies:**
- `Test.hotspot` executa o binário e lê JSON (`tests/testlib.py:L42-L49`), mas o cálculo de referência do teste é independente do `cpu_reference_*`.

**Open Questions:**
- [PENDENTE] Os testes analíticos não incluem FP16/BF16/FP8 ou qualquer estratégia delta/q/Ozaki; suas propriedades específicas dependem dos testes compartilhados de CPU/GPU (`tests/correctness/test_hotspot3d_analytic.py:L37-L44`).

---

### `test_hotspot3d_cpu_bitwise.py`

**Purpose:** Comparar GPU e referência CPU em builds com e sem FMA.

**Inputs & Assumptions:**
- Executa `hotspot3d_nofma` com `--cpu-check` para várias formas, contornos e `steps=0..10` (`tests/correctness/test_hotspot3d_cpu_bitwise.py:L21-L32`).
- Build de produção é tolerado em até `4*steps` ULP para FP32/FP64 (`L33-L36`).
- Estratégias mistas são exigidas bit a bit no build sem FMA (`L37-L45`).

**Outputs & Effects:**
- `cpu_check.bitwise_equal`, contagem de mismatch, erro absoluto e ULP são extraídos do próprio `run` (`src/hotspot3d/hotspot3d_main.cu:L785-L809`).

**Oracle relationship:**
- O CPU oracle chama as mesmas funções de referência que compartilham `hotspot3d_formats.hpp`/`hotspot3d_codec.cuh` com o kernel (`hotspot3d_main.cu:L792-L796`). Isto valida equivalência de percurso e representação sob `-fmad=false`, mas não constitui uma implementação numérica independente.

**Open Questions:**
- [PENDENTE] A cobertura não compara cada estratégia contra uma referência algébrica independente nem valida diretamente a política de FMA no build de produção.

---

### `test_hotspot3d_extended.py`

**Purpose:** Cobrir codecs d/dsr, low-bit, q e Ozaki em uma malha pequena e em uma carga longa.

**Inputs & Assumptions:**
- Enumera 31 ids `d/dsr` mais `oz64`, executa com `--cpu-check`, repete sem check e com aquecimento (`tests/correctness/test_hotspot3d_extended.py:L21-L46`).
- Compara estados finais a FP64 por `stencil_compare` e testa limiares q32d/fp32d (`L29-L51`).

**Outputs & Effects:**
- Verifica finitude, determinismo, bytes por célula, pilha do kernel, SR versus RN, q16 SR, Ozaki e PTX sem `.f64` (`L31-L89`).

**Oracle relationship:**
- Igualdade GPU/CPU e determinismo usam o mesmo codec e `delta_update`/`ozaki_update` em ambos os lados (`src/hotspot3d_main.cu:L792-L806`, `tests/correctness/test_hotspot3d_extended.py:L33-L42`).
- A comparação FP64, o teste de faixa q e a busca de instrução FP64 são verificações separadas do espelhamento (`L47-L83`).

**Open Questions:**
- [PENDENTE] As métricas pass/fail escolhidas (por exemplo `q32d <1e-3 K` e SR melhor que RN em uma carga) não caracterizam todos os regimes de malha, dt ou fonte (`L49-L67`).

---

### `minifloat_check.cu`

**Purpose:** Validar a tabela de formatos, conversões CUDA e partes do esquema Ozaki em nível de biblioteca.

**Inputs & Assumptions:**
- `check_lowbit` confronta `fp_encode` com a tabela `MiniFloat` em 2e6 valores; `check_decode_all` percorre todos os códigos finitos (`tests/numerical/minifloat_check.cu:L73-L99`).
- `check_stochastic` testa média sem viés com hash determinístico (`L101-L117`).
- `check_ozaki` calcula soma em `__int128` a partir da mesma decomposição de fatias e exige erro ≤1 ULP, além de checar fatias inteiras (`L119-L157`).

**Outputs & Effects:**
- Kernels CUDA codificam/decodificam FP16/BF16/E4M3/E5M2 e os resultados são comparados com `MiniFloat` host para padrões aleatórios e completos (`L218-L301`).

**Open Questions:**
- [PENDENTE] A verificação de Ozaki reutiliza `ozaki_fixed` para construir o valor exato; a independência é parcial (independe da soma FP32/inteira do kernel, mas compartilha a mesma decomposição).

---

### `test_hotspot3d_modes.py` e `test_hotspot3d_sanitizer.py`

`test_hotspot3d_modes.py` verifica determinismo entre benchmark/validate/eventos/aquecimento, checkpoints, metadados de precisão, bytes e falhas (`tests/correctness/test_hotspot3d_modes.py:L17-L90`). `test_hotspot3d_sanitizer.py` executa memcheck/initcheck em subset de formatos, grades não divisíveis e `nz=2` (`tests/correctness/test_hotspot3d_sanitizer.py:L18-L26`). Nenhum dos dois fornece oracle físico independente para os 42 modos.

