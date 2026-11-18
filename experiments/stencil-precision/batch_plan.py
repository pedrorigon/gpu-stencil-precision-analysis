"""Map an immutable native stencil design to consecutive ReproHPC blocks."""

import csv
from dataclasses import dataclass
from io import StringIO
from itertools import groupby


@dataclass(frozen=True)
class Batch:
    replicate: int
    first: int
    last: int

    @property
    def selector(self) -> str:
        return f"{self.first}..{self.last}"


def batches(design: str, metadata: dict, max_rows: int | None) -> list[Batch]:
    rows = list(csv.DictReader(StringIO(design)))
    if metadata["schema"] not in ("unified_stencil_experiment/1", "unified_stencil_experiment/2"):
        raise ValueError("The ReproHPC stencil adapter requires a unified design")
    if not rows or len(rows) != metadata["n_runs"]:
        raise ValueError("Native design does not match the declared row count")
    orders = [int(row["run_order"]) for row in rows]
    if orders != list(range(1, len(rows) + 1)):
        raise ValueError("Native design must have consecutive run_order values")
    if max_rows is not None and max_rows < 1:
        raise ValueError("--batch-rows must be a positive number")
    result = []
    replicates = []
    for replicate, members in groupby(rows, key=lambda row: int(row["replicate"])):
        replicates.append(replicate)
        orders = [int(row["run_order"]) for row in members]
        stride = max_rows or len(orders)
        for index in range(0, len(orders), stride):
            result.append(Batch(replicate, orders[index], orders[min(index + stride, len(orders)) - 1]))
    if replicates != list(range(1, metadata["replicates"] + 1)):
        raise ValueError("Native replicates must be ordered and contiguous")
    return result
