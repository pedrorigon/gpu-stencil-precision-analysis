// stencil_compare: compara um estado (candidato) com uma referência, ambos arrays binários crus
// little-endian (float32 ou float64), e emite as métricas de acurácia em JSON (docs/05, seção 4).
// Processa em blocos para suportar arrays maiores que a memória disponível.
//
// Uso: stencil_compare --reference F --reference-dtype f64 --candidate F --candidate-dtype f32
//                      [--shape nx,ny,nz] [--output metrics.json]
// Código de saída: 0 se a comparação foi feita (independentemente do erro), 2 uso inválido, 4 E/S.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <limits>
#include <string>
#include <type_traits>
#include <vector>

#include "float_compare.hpp"
#include "json_writer.hpp"

namespace {

using stencil::JsonWriter;

struct Args {
    std::string ref_path, ref_dtype, cand_path, cand_dtype, output;
    long long nx = -1, ny = -1, nz = -1;
};

[[noreturn]] void usage(const char* msg) {
    std::fprintf(stderr, "stencil_compare: %s\n", msg);
    std::fprintf(stderr,
                 "uso: stencil_compare --reference F --reference-dtype f32|f64 --candidate F "
                 "--candidate-dtype f32|f64 [--shape nx,ny,nz] [--output arquivo.json]\n");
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

template <typename R, typename C>
int compare(const Args& a, long long n) {
    std::FILE* fr = std::fopen(a.ref_path.c_str(), "rb");
    std::FILE* fc = std::fopen(a.cand_path.c_str(), "rb");
    if (!fr || !fc) { std::fprintf(stderr, "stencil_compare: falha ao abrir arquivos\n"); return 4; }

    const std::size_t chunk = 1u << 20;
    std::vector<R> rbuf(chunk);
    std::vector<C> cbuf(chunk);
    stencil::NeumaierSum ref2, diff2, absdiff;
    UlpStats ulp;
    long long nonfinite_ref = 0, nonfinite_cand = 0, compared = 0, bit_identical = 0;
    double max_abs = -1.0;
    long long argmax = -1;
    double ref_at_max = 0, cand_at_max = 0;

    for (long long off = 0; off < n; off += static_cast<long long>(chunk)) {
        const std::size_t m = static_cast<std::size_t>(std::min<long long>(chunk, n - off));
        if (std::fread(rbuf.data(), sizeof(R), m, fr) != m || std::fread(cbuf.data(), sizeof(C), m, fc) != m) {
            std::fprintf(stderr, "stencil_compare: leitura incompleta\n");
            return 4;
        }
        for (std::size_t i = 0; i < m; ++i) {
            const R rv = rbuf[i];
            const C cv = cbuf[i];
            if (std::is_same<R, C>::value && stencil::same_bits(rv, static_cast<R>(cv))) ++bit_identical;
            const bool rf = std::isfinite(static_cast<double>(rv)), cf = std::isfinite(static_cast<double>(cv));
            if (!rf) ++nonfinite_ref;
            if (!cf) ++nonfinite_cand;
            if (!rf || !cf) continue;
            ++compared;
            const double r = static_cast<double>(rv), c = static_cast<double>(cv);
            const double d = c - r;
            ref2.add(r * r);
            diff2.add(d * d);
            absdiff.add(std::fabs(d));
            if (std::fabs(d) > max_abs) {
                max_abs = std::fabs(d);
                argmax = off + static_cast<long long>(i);
                ref_at_max = r;
                cand_at_max = c;
            }
            // ULP no formato do candidato: referência arredondada para C.
            const C rr = static_cast<C>(rv);
            if (std::isfinite(static_cast<double>(rr))) ulp.add(stencil::ulp_distance(cv, rr));
        }
    }
    std::fclose(fr);
    std::fclose(fc);

    JsonWriter w;
    w.begin_object();
    w.kv("schema", "stencil_compare/1");
    w.begin_object("reference");
    w.kv("path", a.ref_path);
    w.kv("dtype", a.ref_dtype);
    w.end_object();
    w.begin_object("candidate");
    w.kv("path", a.cand_path);
    w.kv("dtype", a.cand_dtype);
    w.end_object();
    w.kv("n", n);
    w.kv("n_compared", compared);
    w.kv("nonfinite_reference", nonfinite_ref);
    w.kv("nonfinite_candidate", nonfinite_cand);
    if (std::is_same<R, C>::value) {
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
    w.kv("mean_abs_error", compared ? absdiff.value() / static_cast<double>(compared) : 0.0);
    w.kv("rmse", compared ? std::sqrt(diff2.value() / static_cast<double>(compared)) : 0.0);
    w.kv("ulp_format", a.cand_dtype);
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
        if (k == "--reference") a.ref_path = next();
        else if (k == "--reference-dtype") a.ref_dtype = next();
        else if (k == "--candidate") a.cand_path = next();
        else if (k == "--candidate-dtype") a.cand_dtype = next();
        else if (k == "--output") a.output = next();
        else if (k == "--shape") {
            if (std::sscanf(next().c_str(), "%lld,%lld,%lld", &a.nx, &a.ny, &a.nz) != 3) usage("--shape nx,ny,nz");
        } else usage(("opção desconhecida: " + k).c_str());
    }
    auto esize = [](const std::string& d) -> std::size_t { return d == "f32" ? 4 : d == "f64" ? 8 : 0; };
    if (a.ref_path.empty() || a.cand_path.empty() || !esize(a.ref_dtype) || !esize(a.cand_dtype))
        usage("argumentos obrigatórios ausentes ou dtype inválido");
    const long long nr = element_count(a.ref_path, esize(a.ref_dtype));
    const long long nc = element_count(a.cand_path, esize(a.cand_dtype));
    if (nr < 0 || nc < 0) { std::fprintf(stderr, "stencil_compare: arquivo inexistente ou tamanho inválido\n"); return 4; }
    if (nr != nc) { std::fprintf(stderr, "stencil_compare: contagens diferentes (%lld vs %lld)\n", nr, nc); return 2; }
    if (a.nx > 0 && a.nx * a.ny * a.nz != nr) usage("--shape incompatível com o tamanho do arquivo");
    const bool rf = a.ref_dtype == "f32", cf = a.cand_dtype == "f32";
    if (rf && cf) return compare<float, float>(a, nr);
    if (rf && !cf) return compare<float, double>(a, nr);
    if (!rf && cf) return compare<double, float>(a, nr);
    return compare<double, double>(a, nr);
}
