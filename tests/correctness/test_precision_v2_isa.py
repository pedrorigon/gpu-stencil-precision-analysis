"""Prove backend selection and real MMA instructions in emitted PTX."""
import os
import re
import sys
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from testlib import ROOT,Test

t=Test("test_precision_v2_isa")
flags=("-fmad=false","-DUSE_CUDA","-I"+os.path.join(ROOT,"applications/fletcher/backends/cuda"),
       "-I"+os.path.join(ROOT,"applications/fletcher/include"),"-I"+os.path.join(ROOT,"applications/fletcher"),"-I"+os.path.join(ROOT,"applications/common"))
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
                             ("Tc16v9","mma.sync.aligned.m16n8k16.row.col.f32.f16.f16.f32","kernel_propagate_integer_tensor"),
                             ("Tc16v10","mma.sync.aligned.m16n8k16.row.col.f32.f16.f16.f32","kernel_propagate_integer_tensor"),
                             ("Tci8fp64v4","mma.sync.aligned.m16n8k32.row.col.s32.s8.s8.s32",None),
                             ("Tci8fp64v5","mma.sync.aligned.m16n8k32.row.col.s32.s8.s8.s32",None),
                             ("Fp16nd",".f16", "mma.sync")):
    ptx=t.device_ptx("applications/fletcher/backends/cuda/cuda_driver.cpp",*flags,"-DFLETCHER_PRECISION="+policy)
    with open(os.path.join(t.out,policy+".ptx"),"w") as f:f.write(ptx)
    t.check(op in ptx,policy+": intended instruction emitted")
    if forbidden:t.check(forbidden not in ptx,policy+": no unrelated computational backend")
    version=re.search(r"v(\d+)$",policy)
    if version:  # DEC-048: só o kernel da versão pedida no código do dispositivo (nome inteiro, sem confundir v1 com v10)
        kernel=("kernel_propagate_integer_tensor_v" if policy.startswith("Tci8") else "kernel_propagate_tensor_v")+version.group(1)
        t.check(set(re.findall(r"kernel_propagate_(?:integer_)?tensor_v\d+",ptx))=={kernel},policy+": only its version kernel emitted")
    if policy in ("Tc16","Tc16v2","Tc16v3","Tc16v4","Tc16v5","Tc16v6","Tc16v7","Tc16v8","Tc16v9","Tc16v10","Tcbf16x9","Fp16nd"):
        t.check(not any(op in ptx for op in ("add.rn.f64","mul.rn.f64","fma.rn.f64")),policy+": no native FP64 arithmetic in device path")
t.finish()
