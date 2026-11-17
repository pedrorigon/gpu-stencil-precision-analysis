"""Prove backend selection and real MMA instructions in emitted PTX."""
import os
import sys
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from testlib import ROOT,Test

t=Test("test_precision_v2_isa")
flags=("-fmad=false","-DUSE_CUDA","-I"+os.path.join(ROOT,"src/fletcher/backends/cuda"),
       "-I"+os.path.join(ROOT,"src/fletcher/include"),"-I"+os.path.join(ROOT,"src/fletcher"),"-I"+os.path.join(ROOT,"src/common"))
for policy,op,forbidden in (("Tc16","mma.sync.aligned.m16n8k16.row.col.f32.f16.f16.f32","kernel_propagate_integer_tensor"),
                             ("Tcbf16x9","mma.sync.aligned.m16n8k16.row.col.f32.bf16.bf16.f32","kernel_propagate_integer_tensor"),
                             ("Tci8fp64","mma.sync.aligned.m16n8k32.row.col.s32.s8.s8.s32",None),
                             ("Tci8crt","mma.sync.aligned.m16n8k32.row.col.s32.s8.s8.s32",None),
                             ("Tc16v2","mma.sync.aligned.m16n8k16.row.col.f32.f16.f16.f32","kernel_propagate_integer_tensor"),
                             ("Tci8fp64v2","mma.sync.aligned.m16n8k32.row.col.s32.s8.s8.s32",None),
                             ("Tc16v3","mma.sync.aligned.m16n8k16.row.col.f32.f16.f16.f32","kernel_propagate_integer_tensor"),
                             ("Tc16v4","mma.sync.aligned.m16n8k16.row.col.f32.f16.f16.f32","kernel_propagate_integer_tensor"),
                             ("Tc16v5","mma.sync.aligned.m16n8k16.row.col.f32.f16.f16.f32","kernel_propagate_integer_tensor"),
                             ("Tc16v6","mma.sync.aligned.m16n8k16.row.col.f32.f16.f16.f32","kernel_propagate_integer_tensor"),
                             ("Tci8fp64v3","mma.sync.aligned.m16n8k32.row.col.s32.s8.s8.s32",None),
                             ("Tc16v7","mma.sync.aligned.m16n8k16.row.col.f32.f16.f16.f32","kernel_propagate_integer_tensor"),
                             ("Tc16v8","mma.sync.aligned.m16n8k16.row.col.f32.f16.f16.f32","kernel_propagate_integer_tensor"),
                             ("Fp16nd",".f16", "mma.sync")):
    ptx=t.device_ptx("src/fletcher/backends/cuda/cuda_driver.cpp",*flags,"-DFLETCHER_PRECISION="+policy)
    with open(os.path.join(t.out,policy+".ptx"),"w") as f:f.write(ptx)
    t.check(op in ptx,policy+": intended instruction emitted")
    if forbidden:t.check(forbidden not in ptx,policy+": no unrelated computational backend")
    if policy[-2:] in ("v2","v3","v4","v5","v6","v7","v8"):  # DEC-048: só o kernel da versão pedida no código do dispositivo
        kernel=("kernel_propagate_integer_tensor_" if policy.startswith("Tci8") else "kernel_propagate_tensor_")+policy[-2:]
        others=[k for k in [f"kernel_propagate_tensor_v{v}" for v in range(2,9)]+[f"kernel_propagate_integer_tensor_v{v}" for v in (2,3)]
                if k!=kernel]
        t.check(kernel in ptx and not any(k in ptx for k in others),policy+": only its version kernel emitted")
    if policy in ("Tc16","Tc16v2","Tc16v3","Tc16v4","Tc16v5","Tc16v6","Tc16v7","Tc16v8","Tcbf16x9","Fp16nd"):
        t.check(not any(op in ptx for op in ("add.rn.f64","mul.rn.f64","fma.rn.f64")),policy+": no native FP64 arithmetic in device path")
t.finish()
