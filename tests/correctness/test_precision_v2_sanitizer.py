"""Memory, initialization, shared-memory races and barrier validation for new backends."""
import os
import re
import shutil
import sys
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from testlib import Test

t=Test("test_precision_v2_sanitizer")
cs=os.path.join(os.environ.get("CUDA_BIN_DIR",""),"compute-sanitizer")
cs=cs if os.access(cs,os.X_OK) else shutil.which("compute-sanitizer")
if not cs:sys.exit(77)
clean=re.compile(r"ERROR SUMMARY: 0 errors|RACECHECK SUMMARY: 0 hazards displayed \(0 errors, 0 warnings\)")
for app,precisions in (("fletcher",("fp16ndsr","i16q12sr","tc16","tcbf16x9","bfp8tc16","tci8fp64","tci8crt","tc16v2","tci8fp64v2","tc16v3","tc16v4","tc16v5","tc16v6","tci8fp64v3","tc16v7","tc16v8","tc16v9","tc16v10","tci8fp64v4","tci8fp64v5")),
                       ("hotspot3d",("fp16c","fp16res","i16q12sr","tc16","tcbf16x9","tci8fp64","tci8crt","fp32t2","fp32t4","fp32dt4"))):
    for p in precisions:
        for tool in ("memcheck","initcheck","racecheck","synccheck"):
            out=os.path.join(t.out,f"{app}-{p}-{tool}")
            if app=="fletcher":
                cmd=[t.exe(f"fletcher_{p}/fletcher_CUDA"),"TTI",13,9,7,2,12.5,12.5,12.5,.001,.005,32,8,
                     "--mode","validate","--save-q","--diagnostics","--output-dir",out,"--nvml-interval-ms",0]
            else:
                cmd=[t.exe("hotspot3d_nofma"),"--precision",p,"--nx",19,"--ny",17,"--nz",7,"--steps",5,
                     "--mode","validate","--diagnostics","--output-dir",out,"--nvml-interval-ms",0,"--warmup-launches",0]
            r=t.run([cs,"--tool",tool,"--error-exitcode",9,*cmd],expect=None)
            os.makedirs(out,exist_ok=True)
            with open(out+"/sanitizer.txt","w") as f:f.write(r.stdout+"\n"+r.stderr)
            t.check(r.returncode==0 and clean.search(r.stdout+"\n"+r.stderr),f"{app} {p} {tool}")
t.finish()
