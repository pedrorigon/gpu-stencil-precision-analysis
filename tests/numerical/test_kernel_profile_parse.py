"""Leitura da página raw do Nsight Compute em CSV (applications/shared/stencil/kernel_profile.py; DEC-027).

Exemplo no formato documentado do `ncu --import <rel> --csv --page raw --print-units base`: cabeçalho, linha de
unidades (coluna ID vazia) e uma linha por lançamento, com separador de milhar nos números. Valida só o leitor:
a saída real depende de acesso aos contadores de desempenho da GPU, indisponível na máquina de desenvolvimento.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                                "applications", "shared", "stencil"))
from testlib import Test  # noqa: E402
import kernel_profile as K  # noqa: E402

t = Test("test_kernel_profile_parse")
sample = (
    '"ID","Process ID","Process Name","Kernel Name","dram__bytes_read.sum","dram__bytes_write.sum",'
    '"lts__t_sector_hit_rate.pct","launch__registers_per_thread"\n'
    '"","","","","byte","byte","%","register/thread"\n'
    '"0","4242","hotspot3d","void hotspot_opt1_kernel<float>(...)","1,048,576","524,288","87.5","32"\n'
    '"1","4242","hotspot3d","void hotspot_opt1_kernel<float>(...)","1,048,000","524,300","87.25","32"\n')
rows, units = K.parse_raw_csv(sample)
t.check(len(rows) == 2 and units.get("dram__bytes_read.sum") == "byte" and "ID" not in units,
        "linha de unidades separada das linhas de lançamento")
t.check(K.number(rows[0]["dram__bytes_read.sum"]) == 1048576.0 and K.number(rows[1]["lts__t_sector_hit_rate.pct"]) == 87.25
        and K.number("n/a") == "n/a", "números com separador de milhar e valores não numéricos preservados")
t.check(K.parse_raw_csv("==ERROR== ERR_NVGPUCTRPERM\n") == ([], {}), "saída sem relatório: nenhuma linha")
t.finish()
