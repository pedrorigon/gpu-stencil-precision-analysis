#pragma once
#include "json_writer.hpp"
#include <climits>
namespace stencil {
struct StoreCounters {
    unsigned long long stores=0,nonfinite=0,clipped=0,zeroed=0,stalled=0;
    int max_exponent=INT_MIN;
};
struct NumericDiagnostics {StoreCounters field[2];};
inline void write_diagnostics(JsonWriter& w,const NumericDiagnostics& d,bool two_fields) {
    w.begin_object("numerical_diagnostics");w.kv("scope","time_step_state_conversion; excludes_source_injection_and_intermediate_operation_overflow");
    for(int i=0;i<(two_fields?2:1);++i) {
        const auto& c=d.field[i];w.begin_object(two_fields?(i?"q":"p"):"temperature");
        w.kv("stores",c.stores);w.kv("nonfinite_before_store",c.nonfinite);w.kv("out_of_range_before_store",c.clipped);
        w.kv("nonzero_rounded_to_zero",c.zeroed);w.kv("nonzero_update_rounded_away",c.stalled);
        if(c.max_exponent==INT_MIN)w.kv_null("max_binary_exponent_before_store");else w.kv("max_binary_exponent_before_store",c.max_exponent);
        w.end_object();
    }
    w.end_object();
}
} // namespace stencil
