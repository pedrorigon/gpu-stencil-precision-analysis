## Codecs de armazenamento, escala e arredondamento em `src/hotspot3d/hotspot3d_codec.cuh`, `src/common/minifloat.hpp` e `src/common/lowbit_float.hpp`

**Purpose:** Definir a representação `U`, decodificação, atualização quantizada, escolha de faixa e política de arredondamento das 32 estratégias estendidas.

### `fp_range` / `SoftFpCodec`

**Inputs & Assumptions:**
- `fp_range(lo,hi,fmt_max)` recebe limites físicos e maior finito do formato; centraliza em `(lo+hi)/2`, calcula desvio e escolhe `lsb` potência de dois (`hotspot3d_codec.cuh:L49-L58`).
- `SoftFpCodec<E,M,SR>` usa layout `FpLayout<E,M,None>`, guarda o código em `uint8_t` e não tem conversor CUDA nativo (`L60-L77`).

**Outputs & Effects:**
- `value` decodifica código, `diff` subtrai valor do centro, `step` codifica `vm+delta`; host expõe a mesma faixa, conversão e indicador de saturação (`L62-L77`).

**Invariants:**
- O código de low-bit ocupa sempre um byte (`L60-L62`), embora `kBits` seja 4–7 (`L64-L68`).
- `saturated` compara magnitude com `L::kMaxCode` (`L73-L76`).

**Open Questions:**
- [PENDENTE] O intervalo inicial com `fp_range` e o `slack` do chamador precisam ser confrontados com todas as evoluções de fonte/malha; nenhuma verificação online de overflow além da saturação é feita (`hotspot3d_main.cu:L590-L600`).

---

### `HwFpCodec<L,SR>` / `HwFp<L>`

**Inputs & Assumptions:**
- `HwFp` usa palavras de 16 bits para FP16/BF16 e bytes para FP8, com leitura CUDA e RN nativo (`hotspot3d_codec.cuh:L79-L101`).
- Para SR, `step` e `to_units` chamam `stencil::fp_encode<L,true>`; para RN, `HwFp<L>::rn` (`L103-L118`).

**Outputs & Effects:**
- FP16/BF16/FP8 decodificam para float e escrevem no formato correspondente; FP8 depende do construtor CUDA para saturação ao maior finito (`L92-L100`).

**Invariants:**
- O codec de incremento usa float nas operações, não a aritmética interna do formato de armazenamento (`L108-L116`, `delta_update` em `L195-L210`).

**Open Questions:**
- [PENDENTE] `HwFp<LayoutE4M3/E5M2>` valida conversão CUDA somente para valores aleatórios/padrões cobertos em `minifloat_check`; não há teste separado de todas as faixas com escalas do HotSpot3D (`tests/numerical/minifloat_check.cu:L218-L301`).

---

### `FixedCodec<B,SR>`

**Inputs & Assumptions:**
- `U` é `uint8_t`, `uint16_t` ou `uint32_t` conforme B; `kMax` é `2^B-1` inclusive para B=32 (`hotspot3d_codec.cuh:L120-L126`).
- `value` interpreta unidades como float; `diff` calcula diferença com subtração modular e cast para `int32_t` (`L127-L130`).

**Outputs & Effects:**
- `step` separa piso e fração do delta, soma a `m`, aplica RN-even ou SR, clampa em `[0,kMax]` e retorna `U` (`L131-L139`).
- `make_range` usa offset `lo` e resolução uniforme `(hi-lo)/kMax`; `to_units` repete RN/SR e clamp para a entrada (`L141-L158`).

**Invariants:**
- A soma em unidades inteiras preserva diferenças representáveis exatamente antes da conversão de `delta` para float; a saída nunca excede `[0,kMax]` por construção (`L131-L139`).

**Open Questions:**
- [PENDENTE] Valores fora da faixa ou deltas que cruzam mais de `2^31` unidades não são uma entrada declarada; o cast de diferença para `int32_t` não tem pré-condição explicitamente checada (`L127-L130`).

---

### `F32DeltaCodec<SR>`

**Inputs & Assumptions:**
- Estado e potência são `float`; `step` calcula `s=vm+delta` e não usa `m` para quantizar além da soma (`hotspot3d_codec.cuh:L160-L170`).

**Outputs & Effects:**
- RN retorna `s`; SR calcula erro de TwoSum, fração de ULP e pode escolher `bits±1`, mantendo o resultado próximo do incremento exato (`L169-L187`).
- Host `make_range` é identidade e não marca saturação (`L189-L193`).

**Open Questions:**
- [PENDENTE] A equivalência entre a decomposição de erro no host/device e o comportamento sob FMA não é demonstrada sem inspeção de PTX; o teste CPU/GPU sem FMA é a verificação disponível (`tests/correctness/test_hotspot3d_cpu_bitwise.py:L24-L36`).

---

### `MiniFloat::encode/decode`, `ScaleCodec` e `fp_encode/fp_decode`

**Inputs & Assumptions:**
- `FmtInfo` define bits, expoente, mantissa e especiais para F16/BF16/E4M3/E5M2 (`src/common/minifloat.hpp:L18-L38`).
- A tabela `MiniFloat` enumera códigos finitos não negativos e decodifica sinal/especiais (`L49-L82`).

**Outputs & Effects:**
- `encode` aplica RN-even; `satfinite=true` escolhe maior finito em overflow, enquanto `false` produz infinito/NaN conforme o formato (`L84-L109`).
- `ScaleCodec` representa `x=(stored*inv_scale)+offset`; `make_scale_codec` escolhe offset central e escala potência de dois para uma fração do maior finito (`L127-L147`).
- `fp_encode` converte float para layouts low-bit, trata subnormais do formato, escolhe RN-even/SR e satura código acima de `kMaxCode` (`src/common/lowbit_float.hpp:L85-L109`); `fp_decode` reconstrói float, incluindo subnormais (`L111-L123`).

**Cross-Function Dependencies:**
- `hotspot3d_formats.hpp::encode/decode` usa `MiniFloat` para a preparação host (`L51-L94`).
- `hotspot3d_codec.cuh` usa `fp_encode/fp_decode` para codecs de incremento (`L68-L77`, `L103-L118`).
- `tests/numerical/minifloat_check.cu` verifica a tabela, conversões CUDA, padrões e SR (`L73-L117`, `L218-L301`).

**Open Questions:**
- [PENDENTE] A política de subnormais/flush dos tipos CUDA em cada arquitetura é representada pela tabela e conversores, mas não há teste de desempenho ou de flags de compilação fora dos casos da suíte (`tests/numerical/minifloat_check.cu:L218-L301`).

