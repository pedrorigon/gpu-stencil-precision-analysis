#pragma once
#include "json_writer.hpp"
#include <climits>
namespace stencil {
struct StoreCounters {
    unsigned long long stores=0,nonfinite=0,clipped=0,zeroed=0,stalled=0;
    int max_exponent=INT_MIN;
};
// field[2] e field[3]: incremento de meio passo do leapfrog incremental do Fletcher (C1), p e q.
struct NumericDiagnostics {StoreCounters field[4];};
inline void write_store_counters(JsonWriter& w,const char* name,const StoreCounters& c) {
    w.begin_object(name);
    w.kv("stores",c.stores);w.kv("nonfinite_before_store",c.nonfinite);w.kv("out_of_range_before_store",c.clipped);
    w.kv("nonzero_rounded_to_zero",c.zeroed);w.kv("nonzero_update_rounded_away",c.stalled);
    if(c.max_exponent==INT_MIN)w.kv_null("max_binary_exponent_before_store");else w.kv("max_binary_exponent_before_store",c.max_exponent);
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
        write_store_counters(w,"p",d.field[0]);write_store_counters(w,"q",d.field[1]);
        if(increments){write_store_counters(w,"increment_p",d.field[2]);write_store_counters(w,"increment_q",d.field[3]);}
    }
    else {
        write_store_counters(w,"temperature",d.field[0]);
        if(second)write_store_counters(w,second,d.field[1]);
    }
    w.end_object();
}
} // namespace stencil
