"""Numerical/backend contracts and non-cubic boundary cases (DEC-034)."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from testlib import Test, same_bytes

t = Test("test_precision_v2")
records = []

def fletcher(p, tag=None, extra=()):
    out = os.path.join(t.out, tag or "f-" + p)
    binary = "fletcher" if p == "fp32" else "fletcher_" + p
    t.run([t.exe(binary + "/fletcher_CUDA"), "TTI", 24, 20, 18, 4, 12.5, 12.5, 12.5,
           .001, .08, 32, 8, "--output-dir", out, "--mode", "validate", "--save-q",
           "--nvml-interval-ms", 0, *extra])
    r = json.load(open(out + "/result.json"))
    r["_dir"] = out
    return r

ref = fletcher("fp64")
# DEC-046: com h = 12,5 e dt = 0,001, os coeficientes adimensionais do meio (0,0108 a 0,0852) viram 0 em E2M1 e o v2sz
# (0,0108) vira 0 em E3M2; essas políticas recusam a carga com código 6, antes de alocar na GPU.
for p in ("emufp6", "emufp4"):
    out = os.path.join(t.out, "f-" + p)
    r = t.run([t.exe("fletcher_" + p + "/fletcher_CUDA"), "TTI", 24, 20, 18, 4, 12.5, 12.5, 12.5, .001, .08, 32, 8,
               "--output-dir", out, "--mode", "validate", "--save-q", "--nvml-interval-ms", 0], expect=6)
    t.check("domain_unsupported" in r.stderr, p + ": a coefficient of the medium rounds to 0, domain_unsupported (code 6)")
for p in ("fp32", "bf16", "bf16legacy", "bf16diff", "fp32nd", "fp16nd", "i16q12", "i32q24", "bfp16tc16", "bfp8tc16", "tc32control", "tc16", "tcbf16", "tcbf16x9", "tci8fp64", "tci8crt", "dp4afp64", "emue4m3", "emue5m2"):
    a = fletcher(p)
    e = t.compare(ref["_dir"] + "/final_state.bin", "f64", a["_dir"] + "/final_state.bin", a["output"]["dtype"])
    qerr=t.compare(ref["_dir"]+"/final_state_q.bin","f64",a["_dir"]+"/final_state_q.bin",a["output"]["dtype"])
    nc = a["config"]["numerical_contract"]
    t.check(e["nonfinite_candidate"] == 0 and nc["version"] == 2, p + ": finite state and numerical contract")
    t.check(os.path.getsize(a["_dir"] + "/final_state_q.bin") == os.path.getsize(a["_dir"] + "/final_state.bin"), p + ": q exported")
    if p == "tc32control":
        t.check(e["relative_l2_error"] < .002, "tensor layout FP32 control agrees with FP64")
        t.check(not nc["uses_tensor_cores"] and nc["product_precision"] == "fp32" and
                nc["quantization_points"] == "fp32_operations_and_state_store",
                "scalar tensor-layout control declares FP32 arithmetic without MMA")
    if p in ("tci8fp64", "tci8crt", "dp4afp64"):
        t.check(max(e["relative_l2_error"],qerr["relative_l2_error"]) < 1e-11, p + ": FP64 reconstruction agrees with computational reference")
    if p == "tcbf16x9":
        t.check(e["relative_l2_error"] < .002, "three-component BF16 emulation agrees with FP64 at FP32 scale")
    records.append({"application": "fletcher", "precision": p, "errors": e, "q_errors":qerr, "contract": nc})
    print(p, e["relative_l2_error"], "local bytes", a["build"]["kernel_local_bytes"], flush=True)

# DEC-048: as versões novas dos kernels de Tensor Core só reorganizam a memória compartilhada, a divisão, a ordem das
# leituras, as fases, as linhas calculadas e os registradores; p e q finais têm de ser os das versões 1, byte a byte, nesta malha com
# blocos parciais nos três eixos (de 8 e de 6 pontos).
for v1, v2, kernel in (("tc16", "tc16v2", "kernel_propagate_tensor_v2"),
                       ("tci8fp64", "tci8fp64v2", "kernel_propagate_integer_tensor_v2"),
                       ("tc16", "tc16v3", "kernel_propagate_tensor_v3"),
                       ("tc16", "tc16v4", "kernel_propagate_tensor_v4"),
                       ("tc16", "tc16v5", "kernel_propagate_tensor_v5"),
                       ("tc16", "tc16v6", "kernel_propagate_tensor_v6"),
                       ("tci8fp64", "tci8fp64v3", "kernel_propagate_integer_tensor_v3"),
                       ("tc16", "tc16v7", "kernel_propagate_tensor_v7"),
                       ("tc16", "tc16v8", "kernel_propagate_tensor_v8"),
                       ("tc16", "tc16v9", "kernel_propagate_tensor_v9"),
                       ("tc16", "tc16v10", "kernel_propagate_tensor_v10"),
                       ("tci8fp64", "tci8fp64v4", "kernel_propagate_integer_tensor_v4"),
                       ("tci8fp64", "tci8fp64v5", "kernel_propagate_integer_tensor_v5")):
    b = fletcher(v2)
    t.check(b["config"]["numerical_contract"]["kernel"] == kernel, f"{v2}: {kernel} ran")
    for name in ("final_state.bin", "final_state_q.bin"):
        t.check(same_bytes(os.path.join(t.out, "f-" + v1, name), os.path.join(b["_dir"], name)), f"{v2}: {name} bitwise equals {v1}")

for p in ("fp64", "fp32", "fp32d", "fp32t2", "fp32t4", "fp32dt2", "fp32dt4", "fp16c", "bf16c", "i16q12", "i32q24", "i16q12sr", "fp16res", "tc16", "tcbf16", "tcbf16x9", "tci8fp64", "tci8crt", "dp4afp64", "emue4m3", "emue5m2", "emufp6", "emufp4"):
    out = os.path.join(t.out, "h-" + p)
    t.run([t.exe("hotspot3d_nofma"), "--precision", p, "--nx", 19, "--ny", 17, "--nz", 7,
           "--steps", 13, "--output-dir", out, "--cpu-check", "--nvml-interval-ms", 0])
    r = json.load(open(out + "/result.json"))
    nc = r["config"]["numerical_contract"]
    t.check(r["output"]["nonfinite_count"] == 0, "hotspot " + p + ": finite partial tile / boundary case")
    if not nc["uses_tensor_cores"] and p!="dp4afp64":
        t.check(r["cpu_check"]["bitwise_equal"], "hotspot " + p + ": CPU/GPU arithmetic agrees")
    if p in ("tci8fp64", "tci8crt", "dp4afp64"):
        e = t.compare(os.path.join(t.out, "h-fp64/final_state.bin"), "f64", out+"/final_state.bin", "f64")
        t.check(e["max_abs_error"] < 1e-9, "hotspot " + p + ": FP64 reconstruction")
    records.append({"application": "hotspot3d", "precision": p, "cpu_check": r["cpu_check"], "contract": nc})
    if p in ("fp32t2","fp32t4","fp32dt2","fp32dt4"):
        control="fp32d" if "dt" in p else "fp32"
        t.check(same_bytes(out+"/final_state.bin",os.path.join(t.out,"h-"+control,"final_state.bin")),p+": temporal fusion bitwise equals conventional control")

for p in ("fp32", "fp32t2", "fp32t4", "fp32dt2", "fp32dt4", "fp16c", "fp16res", "i16q12sr", "tc16", "tci8fp64", "tci8crt"):
    control=os.path.join(t.out,"h-"+p)
    g=os.path.join(t.out,"h-graph-"+p)
    t.run([t.exe("hotspot3d_nofma"),"--precision",p,"--nx",19,"--ny",17,"--nz",7,"--steps",13,
           "--output-dir",g,"--cuda-graph","--nvml-interval-ms",0])
    t.check(same_bytes(control+"/final_state.bin",g+"/final_state.bin"),"hotspot "+p+": complete graph equivalence")

# Checkpoints must interrupt a fused tile at exactly the requested physical step.
for p in ("fp32t4","fp32dt4"):
    a=t.hotspot("sample-"+p,"--precision",p,"--nx",19,"--ny",17,"--nz",7,"--steps",13,
                "--mode","validate","--state-every",3,"--state-stride",2,"--checkpoint-every",5,"--diagnostics",exe="hotspot3d_nofma")
    t.check(same_bytes(a["_dir"]+"/final_state.bin",os.path.join(t.out,"h-"+p,"final_state.bin")),p+": sampling preserves fused state")
    m=json.load(open(a["_dir"]+"/states/manifest.json"))
    t.check(m["steps"]==[0,3,6,9,12,13],p+": exact sampling steps including tail")
    t.check(a["numerical_diagnostics"]["temperature"]["stores"]==19*17*7*13,p+": physical update count excludes redundant halos")

for p in ("fp32", "fp16ndsr", "i16q12sr", "tc16", "bfp16tc16", "bfp8tc16", "tci8fp64", "tci8crt"):
    a=fletcher(p,"graph-control-"+p,extra=("--diagnostics", "--rounding-seed", 987654321))
    g=fletcher(p,"graph-"+p,extra=("--diagnostics", "--rounding-seed", 987654321,"--cuda-graph"))
    t.check(all(same_bytes(a["_dir"]+"/"+f,g["_dir"]+"/"+f) for f in ("final_state.bin","final_state_q.bin")),p+": complete p/q graph equivalence")
    t.check(a["numerical_diagnostics"]==g["numerical_diagnostics"],p+": graph diagnostic counters")
    t.check(a["numerical_diagnostics"]["p"]["stores"]==a["config"]["cell_updates"],p+": counts every update")
for p in ("fp16ndsr","i16q12sr"):
    a=fletcher(p,"seed-a-"+p,extra=("--rounding-seed",111))
    b=fletcher(p,"seed-b-"+p,extra=("--rounding-seed",112))
    w=fletcher(p,"seed-warm-"+p,extra=("--rounding-seed",111,"--warmup-ms",10))
    t.check(not same_bytes(a["_dir"]+"/final_state.bin",b["_dir"]+"/final_state.bin"),p+": independent rounding seeds")
    t.check(same_bytes(a["_dir"]+"/final_state.bin",w["_dir"]+"/final_state.bin"),p+": warmup preserves seeded state")

for p,kwargs in (("oz64",("--t0",-1)),("oz64",("--t0",1024)),("oz64",("--power-value",-1))):
    t.hotspot("domain-"+str(len(records))+"-"+str(kwargs[-1]),"--precision",p,"--nx",8,"--ny",8,"--nz",2,"--steps",1,
              "--input","uniform","--t0",330,"--power-value",.5,*kwargs,expect=6)
    t.check(True,"oz64: out-of-domain input rejected explicitly")
for bad in ("nan","inf","1.5","-1","18446744073709551616"):
    r=t.run([t.exe("hotspot3d"),"--precision","fp32d","--nx",8,"--ny",8,"--nz",2,"--steps",1,"--output-dir",os.path.join(t.out,"bad-seed"),"--rounding-seed",bad],expect=None)
    t.check(r.returncode==2,"invalid SR seed rejected: "+bad)
if float(ref["device"]["compute_capability"])<8.9:
    t.hotspot("unsupported-fp8", "--precision","tce4m3","--nx",8,"--ny",8,"--nz",2,"--steps",1,expect=5)
    t.check(True,"FP8 MMA explicitly unavailable below SM89")

json.dump(records, open(t.out + "/numerical-evidence.json", "w"), indent=2)
t.finish()
