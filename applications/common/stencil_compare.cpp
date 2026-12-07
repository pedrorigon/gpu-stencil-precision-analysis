// stencil_compare: compara um estado (candidato) com uma referência, ambos arrays binários crus
// little-endian, e emite as métricas de acurácia em JSON (docs/05, seção 4). Formatos: f64, f32, f16, bf16,
// e4m3 e e5m2, cada lado com escala e deslocamento opcionais (valor = armazenado / scale + offset): o FP8
// do HotSpot3D grava os seus no descritor do estado; na estimativa do erro de truncamento do Fletcher a
// referência com dt/2 entra com escala 4 (DEC-024). Processa em blocos para arrays maiores que a memória.
//
// Uso: stencil_compare --reference F --reference-dtype f64 --candidate F --candidate-dtype f32
//                      [--candidate-scale S --candidate-offset O] [--reference-scale S --reference-offset O]
//                      [--shape nx,ny,nz [--interior-border B]] [--output metrics.json]
// Código de saída: 0 se a comparação foi feita (independentemente do erro), 2 uso inválido, 4 E/S.
//
// ULP: no formato do candidato, com a referência arredondada para esse formato (RN; com a mesma escala e
// deslocamento do candidato e, em FP8, a mesma saturação). Erros absolutos e L2 em valores decodificados.
// Com --shape, também o critério do comparador do Fletcher (scripts/compare_fp.py do original): erro absoluto
// relativo ao máximo acumulado de |referência| ao longo dos planos z (max_abs_error_rel_running_plane_max).
// Com --interior-border B, o mesmo critério só no domínio físico, sem as B células de cada face (no Fletcher, a
// camada absorvente e o halo): max_abs_error_rel_running_plane_max_interior (DEC-046).
// A DEC-050 usa a norma L2 do erro no domínio físico e registra também RMSE e média assinada.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <limits>
#include <memory>
#include <string>
#include <vector>

#include "float_compare.hpp"
#include "json_writer.hpp"
#include "minifloat.hpp"

namespace {

using stencil::Fmt;
using stencil::JsonWriter;

struct Side {
    std::string path, dtype;
    Fmt fmt = Fmt::F64;
    double scale = 1.0, offset = 0.0;
    std::unique_ptr<stencil::MiniFloat> mf;  // formatos de 8 e 16 bits

    std::size_t esize() const { return stencil::fmt_info(fmt).bytes; }
    std::uint64_t bits_at(const unsigned char* p) const {
        std::uint64_t b = 0;
        std::memcpy(&b, p, esize());  // little-endian
        return b;
    }
    bool plain() const { return scale == 1.0 && offset == 0.0; }
    // Valor decodificado (armazenado / scale + offset). Em 32/64 bits, em double; em 8/16 bits, como a
    // aplicação: em float, com 1/scale exato (potência de 2).
    double value(std::uint64_t b) const {
        switch (fmt) {
            case Fmt::F64: { double d; std::memcpy(&d, &b, 8); return plain() ? d : d / scale + offset; }
            case Fmt::F32: { float f; std::memcpy(&f, &b, 4); return plain() ? f : f / scale + offset; }
            default: {
                const double v = mf->decode(static_cast<std::uint32_t>(b));
                if (plain()) return v;
                return static_cast<float>(v) * static_cast<float>(1.0 / scale) + static_cast<float>(offset);
            }
        }
    }
};

struct Args {
    Side ref, cand;
    std::string output;
    long long nx = -1, ny = -1, nz = -1;
    long long border = 0;  // --interior-border: células excluídas de cada face no critério do domínio físico
};

bool inside(long long v, long long n, long long border) { return v >= border && v < n - border; }

// compare_fp.py do Fletcher: em cada plano z, |a - b| é comparado com max_error vezes o maior |referência| visto até
// esse plano, inclusive (iniciado em 1e-15). O estado passa nesse critério se e somente se o valor devolvido (o pior
// |a - b| / máximo acumulado dos planos [first, last)) for <= max_error (0,1 no original).
double running_plane_worst(const std::vector<double>& ref, const std::vector<double>& diff, std::size_t first,
                           std::size_t last) {
    double running = 1.0e-15, worst = 0.0;
    for (std::size_t k = first; k < last; ++k) {
        running = std::max(running, ref[k]);
        worst = std::max(worst, diff[k] / running);
    }
    return worst;
}

[[noreturn]] void usage(const char* msg) {
    std::fprintf(stderr, "stencil_compare: %s\n", msg);
    std::fprintf(stderr,
                 "uso: stencil_compare --reference F --reference-dtype D --candidate F --candidate-dtype D\n"
                 "                     [--candidate-scale S --candidate-offset O] [--reference-scale S --reference-offset O]\n"
                 "                     [--shape nx,ny,nz [--interior-border B]] [--output arquivo.json]\n"
                 "                     (D: f64 f32 f16 bf16 e4m3 e5m2;\n"
                 "                     valor = armazenado / S + O)\n");
    std::exit(2);
}

long long element_count(const std::string& path, std::size_t esize) {
    std::FILE* f = std::fopen(path.c_str(), "rb");
    if (!f) return -1;
    std::fseek(f, 0, SEEK_END);
    const long long bytes = std::ftell(f);
    std::fclose(f);
    if (bytes < 0 || bytes % static_cast<long long>(esize) != 0) return -1;
    return bytes / static_cast<long long>(esize);
}

// Histograma de distâncias ULP: contagem exata para 0..EXACT-1 e baldes log2 acima disso.
constexpr std::uint64_t EXACT = 4096;

struct UlpStats {
    std::vector<unsigned long long> exact = std::vector<unsigned long long>(EXACT, 0);
    std::vector<unsigned long long> log2bins = std::vector<unsigned long long>(65, 0);
    stencil::NeumaierSum sum;
    std::uint64_t max = 0;
    unsigned long long n = 0;
    void add(std::uint64_t d) {
        if (d < EXACT) ++exact[d];
        else ++log2bins[63 - __builtin_clzll(d)];
        sum.add(static_cast<double>(d));
        if (d > max) max = d;
        ++n;
    }
    // Percentil q (0..1) pelo método do menor valor com frequência acumulada >= q*n.
    std::uint64_t percentile(double q, bool& exact_value) const {
        const double target = q * static_cast<double>(n);
        unsigned long long acc = 0;
        for (std::uint64_t d = 0; d < EXACT; ++d) {
            acc += exact[d];
            if (static_cast<double>(acc) >= target && acc > 0) { exact_value = true; return d; }
        }
        for (int b = 0; b < 65; ++b) {
            acc += log2bins[b];
            if (static_cast<double>(acc) >= target && acc > 0) { exact_value = false; return 1ull << b; }
        }
        exact_value = true;
        return max;
    }
};

// Distância ULP entre o candidato (bits) e a referência (valor decodificado), no formato do candidato.
// Devolve false se a referência arredondada não for finita.
bool ulp_to_reference(const Side& c, std::uint64_t cbits, double r, std::uint64_t& out) {
    switch (c.fmt) {
        case Fmt::F64: {
            const double rr = c.plain() ? r : (r - c.offset) * c.scale;
            if (!std::isfinite(rr)) return false;
            double cv; std::memcpy(&cv, &cbits, 8);
            out = stencil::ulp_distance(cv, rr);
            return true;
        }
        case Fmt::F32: {
            const float rr = static_cast<float>(c.plain() ? r : (r - c.offset) * c.scale);
            if (!std::isfinite(rr)) return false;
            float cv; std::memcpy(&cv, &cbits, 4);
            out = stencil::ulp_distance(cv, rr);
            return true;
        }
        default: {
            const bool sat = c.fmt == Fmt::E4M3 || c.fmt == Fmt::E5M2;  // conversão do armazenamento FP8
            const std::uint32_t rb = c.mf->encode((r - c.offset) * c.scale, sat);
            if (!c.mf->is_finite(rb)) return false;
            out = c.mf->ulp_distance(static_cast<std::uint32_t>(cbits), rb);
            return true;
        }
    }
}

int compare(const Args& a, long long n) {
    std::FILE* fr = std::fopen(a.ref.path.c_str(), "rb");
    std::FILE* fc = std::fopen(a.cand.path.c_str(), "rb");
    if (!fr || !fc) { std::fprintf(stderr, "stencil_compare: falha ao abrir arquivos\n"); return 4; }

    const std::size_t chunk = 1u << 20, re = a.ref.esize(), ce = a.cand.esize();
    std::vector<unsigned char> rbuf(chunk * re), cbuf(chunk * ce);
    const bool same_encoding = a.ref.fmt == a.cand.fmt && a.ref.scale == a.cand.scale && a.ref.offset == a.cand.offset;
    // cand2 e cross: norma do candidato e produto com a referência, para a razão de amplitude ‖c‖/‖r‖ e a correlação
    // c·r / (‖c‖ ‖r‖); o erro L2 relativo se decompõe em (A - 1)² + 2 A (1 - ρ) (X2, DEC-095).
    stencil::NeumaierSum ref2, diff2, absdiff, signed_diff, cand2, cross;
    UlpStats ulp;
    long long nonfinite_ref = 0, nonfinite_cand = 0, compared = 0, bit_identical = 0;
    double max_abs = -1.0, ref_max_abs = 0.0;
    long long argmax = -1;
    double ref_at_max = 0, cand_at_max = 0;
    // Por plano z (com --shape): máximos de |referência| e de |diferença|, para o critério do Fletcher.
    const long long plane = a.nx > 0 ? a.nx * a.ny : 0;
    std::vector<double> plane_ref(plane ? static_cast<std::size_t>(a.nz) : 0, 0.0), plane_diff(plane_ref);
    // Os mesmos máximos só com os pontos do domínio físico (com --interior-border).
    const long long border = plane ? a.border : 0;
    std::vector<double> inner_ref(border ? static_cast<std::size_t>(a.nz) : 0, 0.0), inner_diff(inner_ref);
    stencil::NeumaierSum inner_ref2, inner_diff2, inner_signed_diff, inner_cand2, inner_cross;
    long long compared_inner = 0;

    for (long long off = 0; off < n; off += static_cast<long long>(chunk)) {
        const std::size_t m = static_cast<std::size_t>(std::min<long long>(chunk, n - off));
        if (std::fread(rbuf.data(), re, m, fr) != m || std::fread(cbuf.data(), ce, m, fc) != m) {
            std::fprintf(stderr, "stencil_compare: leitura incompleta\n");
            return 4;
        }
        for (std::size_t i = 0; i < m; ++i) {
            const std::uint64_t rb = a.ref.bits_at(&rbuf[i * re]), cb = a.cand.bits_at(&cbuf[i * ce]);
            if (same_encoding && rb == cb) ++bit_identical;
            const double r = a.ref.value(rb), c = a.cand.value(cb);
            const bool rf = std::isfinite(r), cf = std::isfinite(c);
            if (!rf) ++nonfinite_ref;
            if (!cf) ++nonfinite_cand;
            if (!rf || !cf) continue;
            ++compared;
            const double d = c - r;
            ref_max_abs = std::max(ref_max_abs, std::fabs(r));
            if (plane) {
                const long long index = off + static_cast<long long>(i);
                const std::size_t k = static_cast<std::size_t>(index / plane);
                plane_ref[k] = std::max(plane_ref[k], std::fabs(r));
                plane_diff[k] = std::max(plane_diff[k], std::fabs(d));
                if (border && inside(index % a.nx, a.nx, border) && inside((index / a.nx) % a.ny, a.ny, border)
                    && inside(index / plane, a.nz, border)) {
                    inner_ref[k] = std::max(inner_ref[k], std::fabs(r));
                    inner_diff[k] = std::max(inner_diff[k], std::fabs(d));
                    inner_ref2.add(r * r);
                    inner_diff2.add(d * d);
                    inner_signed_diff.add(d);
                    inner_cand2.add(c * c);
                    inner_cross.add(c * r);
                    ++compared_inner;
                }
            }
            ref2.add(r * r);
            diff2.add(d * d);
            cand2.add(c * c);
            cross.add(c * r);
            absdiff.add(std::fabs(d));
            signed_diff.add(d);
            if (std::fabs(d) > max_abs) {
                max_abs = std::fabs(d);
                argmax = off + static_cast<long long>(i);
                ref_at_max = r;
                cand_at_max = c;
            }
            std::uint64_t u = 0;
            if (ulp_to_reference(a.cand, cb, r, u)) ulp.add(u);
        }
    }
    std::fclose(fr);
    std::fclose(fc);

    JsonWriter w;
    w.begin_object();
    w.kv("schema", "stencil_compare/1");
    for (const Side* s : {&a.ref, &a.cand}) {
        w.begin_object(s == &a.ref ? "reference" : "candidate");
        w.kv("path", s->path);
        w.kv("dtype", s->dtype);
        if (!s->plain()) {
            w.kv("scale", s->scale);
            w.kv("offset", s->offset);
        }
        w.end_object();
    }
    w.kv("n", n);
    w.kv("n_compared", compared);
    w.kv("nonfinite_reference", nonfinite_ref);
    w.kv("nonfinite_candidate", nonfinite_cand);
    if (same_encoding) {
        w.kv("bitwise_identical_count", bit_identical);
        w.kv("bitwise_equal", bit_identical == n);
    } else {
        w.kv_null("bitwise_identical_count");
        w.kv_null("bitwise_equal");
    }
    const double ref_norm = std::sqrt(ref2.value()), diff_norm = std::sqrt(diff2.value());
    w.kv("reference_l2_norm", ref_norm);
    w.kv("diff_l2_norm", diff_norm);
    if (ref_norm > 0.0) w.kv("relative_l2_error", diff_norm / ref_norm);
    else w.kv_null("relative_l2_error");  // denominador nulo: ver diff_l2_norm (DEC-010)
    const auto amplitude_and_correlation = [&w](const char* suffix, double cand_norm, double reference_norm,
                                                double product) {
        const std::string tail(suffix);
        w.kv(("candidate_l2_norm" + tail).c_str(), cand_norm);
        if (reference_norm > 0.0) w.kv(("amplitude_ratio" + tail).c_str(), cand_norm / reference_norm);
        else w.kv_null(("amplitude_ratio" + tail).c_str());
        if (reference_norm > 0.0 && cand_norm > 0.0)
            w.kv(("correlation" + tail).c_str(), product / (cand_norm * reference_norm));
        else w.kv_null(("correlation" + tail).c_str());
    };
    amplitude_and_correlation("", std::sqrt(cand2.value()), ref_norm, cross.value());
    w.kv("max_abs_error", compared ? max_abs : std::numeric_limits<double>::quiet_NaN());
    w.kv("max_abs_error_index", argmax);
    if (argmax >= 0 && a.nx > 0 && a.ny > 0) {
        w.begin_array("max_abs_error_xyz");
        w.value(static_cast<long long>(argmax % a.nx));
        w.value(static_cast<long long>((argmax / a.nx) % a.ny));
        w.value(static_cast<long long>(argmax / (a.nx * a.ny)));
        w.end_array();
    }
    w.kv("reference_at_max", ref_at_max);
    w.kv("candidate_at_max", cand_at_max);
    w.kv("reference_max_abs", ref_max_abs);
    if (compared && ref_max_abs > 0.0) w.kv("max_abs_error_rel_reference_max", max_abs / ref_max_abs);
    else w.kv_null("max_abs_error_rel_reference_max");
    if (plane) {
        // Elementos não finitos ficam de fora dos dois critérios (contados acima).
        const double worst = running_plane_worst(plane_ref, plane_diff, 0, plane_ref.size());
        w.kv("max_abs_error_rel_running_plane_max", compared ? worst : std::numeric_limits<double>::quiet_NaN());
    }
    if (border) {
        // Na borda, a referência tem valores ínfimos que um formato reduzido zera (razão 1) ou que o ruído do SR
        // multiplica por até 1e13 (DEC-045): no domínio físico, o critério mede a onda simulada.
        const double worst = running_plane_worst(inner_ref, inner_diff, static_cast<std::size_t>(border),
                                                 static_cast<std::size_t>(a.nz - border));
        w.kv("interior_border", border);
        w.kv("n_compared_interior", compared_inner);
        w.kv("max_abs_error_rel_running_plane_max_interior",
             compared_inner ? worst : std::numeric_limits<double>::quiet_NaN());
        const double ref_inner_norm = std::sqrt(inner_ref2.value());
        const double diff_inner_norm = std::sqrt(inner_diff2.value());
        w.kv("reference_l2_norm_interior", ref_inner_norm);
        w.kv("diff_l2_norm_interior", diff_inner_norm);
        if (ref_inner_norm > 0.0) w.kv("relative_l2_error_interior", diff_inner_norm / ref_inner_norm);
        else w.kv_null("relative_l2_error_interior");
        amplitude_and_correlation("_interior", std::sqrt(inner_cand2.value()), ref_inner_norm, inner_cross.value());
        if (compared_inner) {
            w.kv("rmse_interior", diff_inner_norm / std::sqrt(static_cast<double>(compared_inner)));
            w.kv("mean_signed_error_interior", inner_signed_diff.value() / static_cast<double>(compared_inner));
        } else {
            w.kv_null("rmse_interior");
            w.kv_null("mean_signed_error_interior");
        }
    }
    // Nada comparado (todos os elementos não finitos) não é erro zero: null, como max_abs_error (DEC-041, M6).
    w.kv("mean_abs_error", compared ? absdiff.value() / static_cast<double>(compared) : std::numeric_limits<double>::quiet_NaN());
    w.kv("mean_signed_error", compared ? signed_diff.value() / static_cast<double>(compared) : std::numeric_limits<double>::quiet_NaN());
    w.kv("rmse", compared ? std::sqrt(diff2.value() / static_cast<double>(compared)) : std::numeric_limits<double>::quiet_NaN());
    w.kv("ulp_format", a.cand.dtype);
    w.kv("ulp_n", static_cast<long long>(ulp.n));
    w.kv("ulp_zero_count", static_cast<long long>(ulp.exact[0]));
    w.kv("ulp_max", static_cast<unsigned long long>(ulp.max));
    w.kv("ulp_mean", ulp.n ? ulp.sum.value() / static_cast<double>(ulp.n) : 0.0);
    bool e50 = true, e95 = true, e99 = true;
    w.kv("ulp_p50", static_cast<unsigned long long>(ulp.percentile(0.50, e50)));
    w.kv("ulp_p95", static_cast<unsigned long long>(ulp.percentile(0.95, e95)));
    w.kv("ulp_p99", static_cast<unsigned long long>(ulp.percentile(0.99, e99)));
    w.kv("ulp_percentiles_exact", e50 && e95 && e99);
    w.begin_array("ulp_histogram");  // pares [limite_inferior, contagem], só baldes não vazios
    for (std::uint64_t d = 0; d < EXACT; ++d)
        if (ulp.exact[d]) {
            w.begin_array();
            w.value(static_cast<long long>(d));
            w.value(static_cast<long long>(ulp.exact[d]));
            w.end_array();
        }
    for (int b = 0; b < 65; ++b)
        if (ulp.log2bins[b]) {
            w.begin_array();
            w.value(static_cast<double>(1ull << b));
            w.value(static_cast<long long>(ulp.log2bins[b]));
            w.end_array();
        }
    w.end_array();
    w.end_object();

    if (a.output.empty()) {
        std::printf("%s\n", w.str().c_str());
    } else if (!w.write_file(a.output)) {
        std::fprintf(stderr, "stencil_compare: falha ao escrever %s\n", a.output.c_str());
        return 4;
    }
    return 0;
}

}  // namespace

int main(int argc, char** argv) {
    Args a;
    for (int i = 1; i < argc; ++i) {
        const std::string k = argv[i];
        auto next = [&]() -> std::string {
            if (i + 1 >= argc) usage(("falta valor para " + k).c_str());
            return argv[++i];
        };
        auto number = [&]() -> double {
            const std::string v = next();
            char* end = nullptr;
            const double d = std::strtod(v.c_str(), &end);
            if (end == v.c_str() || *end) usage(("número inválido em " + k).c_str());
            return d;
        };
        if (k == "--reference") a.ref.path = next();
        else if (k == "--reference-dtype") a.ref.dtype = next();
        else if (k == "--reference-scale") a.ref.scale = number();
        else if (k == "--reference-offset") a.ref.offset = number();
        else if (k == "--candidate") a.cand.path = next();
        else if (k == "--candidate-dtype") a.cand.dtype = next();
        else if (k == "--candidate-scale") a.cand.scale = number();
        else if (k == "--candidate-offset") a.cand.offset = number();
        else if (k == "--output") a.output = next();
        else if (k == "--shape") {
            if (std::sscanf(next().c_str(), "%lld,%lld,%lld", &a.nx, &a.ny, &a.nz) != 3) usage("--shape nx,ny,nz");
        } else if (k == "--interior-border") {
            if (std::sscanf(next().c_str(), "%lld", &a.border) != 1 || a.border < 0) usage("--interior-border B, B >= 0");
        } else usage(("opção desconhecida: " + k).c_str());
    }
    if (a.border > 0 && (a.nx <= 0 || 2 * a.border >= std::min({a.nx, a.ny, a.nz})))
        usage("--interior-border exige --shape e um domínio interno não vazio");
    if (a.ref.path.empty() || a.cand.path.empty()) usage("argumentos obrigatórios ausentes");
    for (Side* s : {&a.ref, &a.cand}) {
        if (!stencil::parse_fmt(s->dtype, s->fmt)) usage("dtype inválido");
        if (!(s->scale > 0) || !std::isfinite(s->scale) || !std::isfinite(s->offset))
            usage("escala deve ser finita e > 0 e deslocamento finito");
        if (stencil::is_minifloat(s->fmt)) s->mf = std::make_unique<stencil::MiniFloat>(s->fmt);
    }
    const long long nr = element_count(a.ref.path, a.ref.esize());
    const long long nc = element_count(a.cand.path, a.cand.esize());
    if (nr < 0 || nc < 0) { std::fprintf(stderr, "stencil_compare: arquivo inexistente ou tamanho inválido\n"); return 4; }
    if (nr != nc) { std::fprintf(stderr, "stencil_compare: contagens diferentes (%lld vs %lld)\n", nr, nc); return 2; }
    if (a.nx > 0 && a.nx * a.ny * a.nz != nr) usage("--shape incompatível com o tamanho do arquivo");
    return compare(a, nr);
}
