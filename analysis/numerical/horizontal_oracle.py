"""Check the E2b manufactured solution against discrete and continuous models."""

import argparse
from array import array
import csv
from decimal import Decimal, localcontext
import json
import math
from pathlib import Path
import sys

from reprohpc.api import require, sha256


LEVEL_INPUTS = {
    "time-0": "inputs", "time-1": "inputs", "time-2": "inputs",
    "space-1": "inputs-space-1", "space-2": "inputs-space-2",
}
INITIAL_MEAN = 325.0
INITIAL_AMPLITUDE = 10.0


def read_inputs(directory, expected, checksums, layers):
    temperature, power = (directory / name for name in ("temperature.txt", "power.txt"))
    require(sha256(temperature) == checksums["temp_file"] and sha256(power) == checksums["power_file"],
            f"Manufactured input hashes differ: {directory}")
    sample_count = len(expected) * layers
    with power.open() as stream:
        values = [float(line) for line in stream]
    require(len(values) == sample_count and all(value == 0.0 for value in values),
            f"Expected zero power at every cell: {directory}")
    with temperature.open() as stream:
        samples = [float(line) for line in stream]
    require(len(samples) == sample_count and all(
        abs(sample - expected[index // layers]) <= 4 * math.ulp(INITIAL_MEAN)
        for index, sample in enumerate(samples)), f"Unexpected manufactured temperature: {directory}")


def discrete_mode(parameters, theta_x, theta_y, steps):
    with localcontext() as context:
        context.prec = 42
        ce, cn, ct, cc, ambient = (Decimal.from_float(float(parameters[key]))
                                    for key in ("ce", "cn", "ct", "cc", "amb_temp"))
        constant = cc + 2 * (ce + cn + ct)
        equilibrium = ct * ambient / (1 - constant)
        wave = cc + 2 * (ce * Decimal.from_float(math.cos(theta_x))
                         + cn * Decimal.from_float(math.cos(theta_y)) + ct)
        mean = equilibrium + (Decimal(INITIAL_MEAN) - equilibrium) * constant**steps
        return float(mean), float(Decimal(INITIAL_AMPLITUDE) * wave**steps)


def errors(state, mode, mean, amplitude):
    predicted = [mean + amplitude * value for value in mode]
    residuals = [abs(value - predicted[index % len(mode)]) for index, value in enumerate(state)]
    return max(residuals), math.sqrt(math.fsum(value**2 for value in residuals) / len(residuals))


def check_level(root, name, level):
    directory = root / name
    result = json.loads((directory / "result.json").read_text())
    config, parameters = result["config"], result["params"]
    nx, ny, nz, steps = (config[key] for key in ("nx", "ny", "nz", "steps"))
    require(result["status"] == "ok" and config["precision"] == "fp64" and config["input"] == "rodinia"
            and config["numerical_contract"] == level["contract"]
            and level["contract"]["kernel"] == "hotspot_opt1_kernel" and nx == ny > 0 and nz == 4,
            f"Unexpected FP64 contract: {directory}")
    state_path = directory / "final_state.bin"
    metadata = level["states"]["temperature"]
    descriptor = json.loads(state_path.with_suffix(".json").read_text())
    require(sys.byteorder == descriptor["endianness"] == "little" and descriptor["dtype"] == "f64"
            and (descriptor["nx"], descriptor["ny"], descriptor["nz"], descriptor["step"]) == (nx, ny, nz, steps)
            and descriptor == metadata["descriptor"] and sha256(state_path) == metadata["sha256"],
            f"State hash or descriptor differs: {directory}")
    state = array("d")
    state.frombytes(state_path.read_bytes())
    require(len(state) == nx * ny * nz and all(map(math.isfinite, state)), f"Invalid FP64 state: {directory}")

    theta_x, theta_y = 2 * math.pi / nx, math.pi / ny
    x = [math.cos(theta_x * (i + 0.5)) for i in range(nx)]
    y = [math.cos(theta_y * (j + 0.5)) for j in range(ny)]
    mode = [cx * cy for cy in y for cx in x]
    read_inputs(root / LEVEL_INPUTS[name], [INITIAL_MEAN + INITIAL_AMPLITUDE * value for value in mode],
                level["input_sha256"], nz)
    discrete_max, discrete_rmse = errors(state, mode, *discrete_mode(parameters, theta_x, theta_y, steps))

    dt, ce, cn, ct, ambient = (parameters[key] for key in ("dt", "ce", "cn", "ct", "amb_temp"))
    require(dt == level["dt"] and steps == level["steps"] and min(dt, ce, cn, ct) > 0,
            f"Incompatible step or weights: {directory}")
    continuous_mean = ambient + (INITIAL_MEAN - ambient) * math.exp(-steps * ct)
    continuous_amplitude = INITIAL_AMPLITUDE * math.exp(-steps * (ct + ce * theta_x**2 + cn * theta_y**2))
    continuous_max, continuous_rmse = errors(state, mode, continuous_mean, continuous_amplitude)
    return dict(level=name, nx=nx, ny=ny, nz=nz, steps=steps, dt_s=dt, horizon_s=steps * dt,
                discrete_max_abs_k=discrete_max, discrete_rmse_k=discrete_rmse,
                continuous_max_abs_k=continuous_max, continuous_rmse_k=continuous_rmse,
                diffusivity_x_m2_s=ce * parameters["dx"]**2 / dt,
                diffusivity_y_m2_s=cn * parameters["dy"]**2 / dt, ambient_rate_s=ct / dt)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("refinement", type=Path, help="Verified E2b refinement directory")
    root = parser.parse_args().refinement
    evidence = json.loads((root / "refinement.json").read_text())
    workload, = evidence["workloads"]
    require(evidence["schema"] == "stencil_refinement/1"
            and workload["workload_id"] == "hs3d-horizontal-24x24x4-s5000"
            and workload["space_scope"] == "horizontal_fixed_layers", "Expected the E2b manufactured case")
    rows = [check_level(root, name, level) for name, level in zip(
        LEVEL_INPUTS, workload["time"] + workload["space"], strict=True)]
    for quantity in ("horizon_s", "diffusivity_x_m2_s", "diffusivity_y_m2_s", "ambient_rate_s"):
        require(all(math.isclose(row[quantity], rows[0][quantity], rel_tol=1e-12) for row in rows),
                f"Different continuous problem across levels: {quantity}")
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    main()
