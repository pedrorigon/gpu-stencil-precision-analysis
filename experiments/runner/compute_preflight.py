#!/usr/bin/env python3
"""Identifica a alocação, a GPU e o build para o smoke de portabilidade de R4."""
import argparse
import csv
import os
from pathlib import Path
import re

import common as C
from preflight import check_job, Report, run
import strategy_registry as V


def allocation(scheduler, node):
    slurm = os.environ.get("SLURM_JOB_ID")
    oar = os.environ.get("OAR_JOB_ID")
    if scheduler == "auto":
        if bool(slurm) == bool(oar):
            raise ValueError("indique uma alocação Slurm ou OAR, ou selecione standalone em máquina dedicada")
        scheduler = "slurm" if slurm else "oar"
    if scheduler == "slurm":
        report = Report()
        job = check_job(report, node)
        if report.blocks:
            raise ValueError("alocação Slurm incompatível com o nó")
        return dict(job, scheduler=scheduler)
    if scheduler == "oar":
        nodefile = os.environ.get("OAR_NODEFILE")
        if not oar or not nodefile:
            raise ValueError("reserve o nó pelo OAR e obtenha OAR_JOB_ID e OAR_NODEFILE da sessão")
        hosts = {h.split(".", 1)[0] for h in Path(nodefile).read_text().split()}
        if node not in hosts:
            raise ValueError(f"o nó {node} está fora da alocação OAR {oar}")
        return {"scheduler": scheduler, "job": oar, "hosts": sorted(hosts)}
    if slurm or oar:
        raise ValueError("use o escalonador da alocação em andamento")
    return {"scheduler": "standalone"}


def gpu_identity(device, expected):
    code, text = run(["nvidia-smi", "-i", str(device), "--query-gpu=name,uuid,compute_cap,driver_version",
                      "--format=csv,noheader"])
    if code != 0:
        raise ValueError(f"consulta da GPU falhou: {text.strip()}")
    name, uuid, capability, driver = next(csv.reader(text.splitlines(), skipinitialspace=True))
    if not re.search(rf"\b{re.escape(expected['model'])}\b", name) or capability.replace(".", "") != str(expected["sm"]):
        raise ValueError(f"GPU {name} ({capability}) incompatível com {expected['model']} sm_{expected['sm']}")
    return {"model": name, "uuid": uuid, "compute_capability": int(capability.replace(".", "")), "driver": driver}


def build_identity(directory, sm, cuda):
    cache = (directory / "CMakeCache.txt").read_text()
    architectures = re.search(r"^CMAKE_CUDA_ARCHITECTURES:[^=]+=([^\n]+)", cache, re.MULTILINE)
    if not architectures or not re.search(rf"(^|;){sm}(-real)?(;|$)", architectures[1]):
        raise ValueError(f"build sem código de máquina para sm_{sm}")
    compiler_files = sorted(directory.glob("CMakeFiles/*/CMakeCUDACompiler.cmake"))
    versions = {match[1] for file in compiler_files
                if (match := re.search(r'set\(CMAKE_CUDA_COMPILER_VERSION "([^"]+)"\)', file.read_text()))}
    if len(versions) != 1 or next(iter(versions)).split(".")[:2] != cuda.split("."):
        raise ValueError(f"build exige CUDA {cuda}, encontrado {', '.join(sorted(versions)) or 'indisponível'}")
    built = C.build_git_info(directory)
    if not built or built["dirty"] or built["commit"] != C.git_state()["commit"]:
        raise ValueError("build exige metadados de uma árvore limpa no commit atual")
    return {"git": built, "cuda_version": versions.pop(), "cuda_architectures": architectures[1].split(";")}


def strategy_targets(sm):
    _, implementations = V.indexes()
    return [
        {"application": app, "strategy_id": strategy["id"], "implementation_id": implementation,
         "minimum_compute_capability": binary["minimum_compute_capability"],
         "meets_minimum_cc": sm >= binary["minimum_compute_capability"]}
        for (app, implementation), (strategy, binary) in implementations.items()
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", required=True, type=Path)
    parser.add_argument("--scheduler", choices=("auto", "slurm", "oar", "standalone"), default="auto")
    parser.add_argument("--build-dir", type=Path, help="verifica o build feito na imagem CUDA do projeto")
    parser.add_argument("--report", required=True, type=Path)
    args = parser.parse_args()
    node = C.node_name()
    try:
        platform = C.load_json(args.platform)
        target = platform["portability"]
        job = allocation(args.scheduler, node)
        gpu = gpu_identity(platform["device"], target)
        built = build_identity(args.build_dir, target["sm"], target["cuda"]) if args.build_dir else None
        V.verify_legacy()
        C.write_json(args.report, {
            "schema": "stencil_compute_preflight/1", "time_utc": C.utcnow(), "node": node, "allocation": job,
            "gpu": gpu, "build": built, "git": C.git_state(), "platform_sha256": C.sha256(args.platform),
            "catalog_sha256": C.sha256(V.CATALOG), "strategy_targets": strategy_targets(target["sm"]),
        })
    except (OSError, ValueError, KeyError, StopIteration) as error:
        parser.exit(1, f"verificação de portabilidade: {error}\n")
    print(args.report)


if __name__ == "__main__":
    main()
