#pragma once
#include "json_writer.hpp"
#include <climits>
namespace stencil {
struct StoreCounters {
    unsigned long long stores=0,nonfinite=0,clipped=0,zeroed=0,stalled=0;
    int max_exponent=INT_MIN;
};
// [X2, H1] Perda das atualizações contra |δ|/gap, nas escritas dos formatos lógicos escolhidos na execução: δ = valor
// antes da escrita - valor corrente; gap = distância do valor corrente ao vizinho representável no sentido de δ, no
// formato da escrita (fp_directional_gap_rt). Uma faixa abaixo de 2^-12, uma por oitava até 2^4 e uma acima. Com RN, a
// escrita perde δ quando |δ|/gap < 1/2 (num empate em 1/2, conforme a paridade); com SR, com probabilidade 1 - |δ|/gap
// quando |δ|/gap < 1. `saturated` conta δ para fora do maior finito, sem vizinho, onde a escrita repete o valor.
struct GapHistogram {
    static constexpr int kMinLog2 = -12, kMaxLog2 = 4, kBins = kMaxLog2 - kMinLog2 + 2;
    unsigned long long attempts[kBins] = {}, lost[kBins] = {};
    unsigned long long saturated = 0, predicted_lost_nearest = 0;
    // Soma de 1 - |δ|/gap nas tentativas com |δ|/gap < 1, em ponto fixo Q16 com arredondamento ao mais próximo: a soma
    // inteira não depende da ordem das operações atômicas, e o resultado se repete bit a bit.
    unsigned long long expected_lost_stochastic_q16 = 0;
};
// field[2] e field[3]: incremento de meio passo do leapfrog incremental do Fletcher (C1), p e q. gap[k] acompanha
// field[k] quando a escrita é num formato lógico.
struct NumericDiagnostics {StoreCounters field[4]; GapHistogram gap[4];};
inline void write_gap_histogram(JsonWriter& w,const GapHistogram& g) {
    w.begin_object("update_gap");
    w.begin_array("log2_edges");
    for(int e=GapHistogram::kMinLog2;e<=GapHistogram::kMaxLog2;++e)w.value(static_cast<long long>(e));
    w.end_array();
    w.begin_array("attempts");for(unsigned long long v:g.attempts)w.value(static_cast<long long>(v));w.end_array();
    w.begin_array("lost");for(unsigned long long v:g.lost)w.value(static_cast<long long>(v));w.end_array();
    w.kv("saturated",g.saturated);w.kv("predicted_lost_nearest",g.predicted_lost_nearest);
    w.kv("expected_lost_stochastic",static_cast<double>(g.expected_lost_stochastic_q16)/65536.0);
    w.end_object();
}
// O histograma só aparece quando a escrita foi observada nele (formatos lógicos).
inline void write_store_counters(JsonWriter& w,const char* name,const StoreCounters& c,const GapHistogram* g=nullptr) {
    w.begin_object(name);
    w.kv("stores",c.stores);w.kv("nonfinite_before_store",c.nonfinite);w.kv("out_of_range_before_store",c.clipped);
    w.kv("nonzero_rounded_to_zero",c.zeroed);w.kv("nonzero_update_rounded_away",c.stalled);
    if(c.max_exponent==INT_MIN)w.kv_null("max_binary_exponent_before_store");else w.kv("max_binary_exponent_before_store",c.max_exponent);
    if(g) {
        unsigned long long seen=g->saturated;
        for(unsigned long long v:g->attempts)seen+=v;
        if(seen)write_gap_histogram(w,*g);
    }
    w.end_object();
}
// Fletcher: p and q. HotSpot3D: the temperature and, when a runtime format rounds the increment, the increment
// conversion in field[1] (raw increment against the rounded one; "current" is zero, so a lost update is a zeroed one).
// Fletcher incremental (C1, increments): also the half-step increment u of p and q, in field[2] and field[3] ("current" is
// the previous u, so a lost update is an increment of u rounded away).
inline void write_diagnostics(JsonWriter& w,const NumericDiagnostics& d,bool two_fields,const char* second=nullptr,
                              bool increments=false) {
    w.begin_object("numerical_diagnostics");
    w.kv("scope",second||increments?"time_step_state_conversion and increment_conversion; excludes_source_injection_and_intermediate_operation_overflow"
                       :"time_step_state_conversion; excludes_source_injection_and_intermediate_operation_overflow");
    if(two_fields){
        write_store_counters(w,"p",d.field[0],&d.gap[0]);write_store_counters(w,"q",d.field[1],&d.gap[1]);
        if(increments){
            write_store_counters(w,"increment_p",d.field[2],&d.gap[2]);
            write_store_counters(w,"increment_q",d.field[3],&d.gap[3]);
        }
    }
    else {
        write_store_counters(w,"temperature",d.field[0],&d.gap[0]);
        if(second)write_store_counters(w,second,d.field[1],&d.gap[1]);
    }
    w.end_object();
}
} // namespace stencil
