#pragma once
#include "json_writer.hpp"
#include "lowbit_float.hpp"
#include <string>
namespace stencil {
struct NumericContract {
    std::string logical,storage,operands,product,accumulation,model;
    std::string backend,kernel,rounding="nearest",quantization="state_store",model_transform="identity";
    std::string domain="finite_values",source_rounding="nearest";
    std::string model_input="fp32",setup="host_fp32";
    int storage_bits=0,minimum_cc=0;
    bool tensor=false,storage_only=false;
};
inline void write_numeric_contract(JsonWriter& w,const NumericContract& c) {
    w.begin_object("numerical_contract");
    w.kv("version",kNumericContractVersion);w.kv("logical_precision",c.logical);
    w.kv("storage_format",c.storage);w.kv("storage_bits_per_value",c.storage_bits);
    w.kv("operand_precision",c.operands);w.kv("product_precision",c.product);
    w.kv("accumulation_precision",c.accumulation);w.kv("model_precision",c.model);
    w.kv("model_input_precision",c.model_input);w.kv("parameter_setup_precision",c.setup);
    w.kv("backend",c.backend);w.kv("kernel",c.kernel);w.kv("uses_tensor_cores",c.tensor);
    w.kv("storage_only_reduction",c.storage_only);w.kv("minimum_compute_capability",c.minimum_cc);
    w.kv("rounding",c.rounding);w.kv("source_rounding",c.source_rounding);
    w.kv("quantization_points",c.quantization);w.kv("model_transform",c.model_transform);w.kv("domain",c.domain);
    w.end_object();
}
} // namespace stencil
