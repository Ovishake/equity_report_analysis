"""Read the NVIDIA GPU(s) with nvidia-smi. No GPU, no driver or a timeout = an empty list."""
from __future__ import annotations

import logging
import subprocess
from dataclasses import dataclass
from typing import Callable

log = logging.getLogger(__name__)

QUERY = ["nvidia-smi", "--query-gpu=name,memory.used,memory.total", "--format=csv,noheader,nounits"]


@dataclass(frozen=True)
class Gpu:
    name: str
    memory_used_mib: int
    memory_total_mib: int

    @property
    def used_fraction(self) -> float:
        return self.memory_used_mib / self.memory_total_mib if self.memory_total_mib else 0.0


@dataclass(frozen=True)
class GpuInfo:
    gpus: tuple[Gpu, ...] = ()

    @property
    def available(self) -> bool:
        return bool(self.gpus)


class GpuReader:
    """Usage: GpuReader().read().gpus"""

    def __init__(self, run: Callable = subprocess.run, timeout: float = 3.0):
        self.run = run
        self.timeout = timeout
        self._warned = False

    def read(self) -> GpuInfo:
        try:
            out = self.run(QUERY, capture_output=True, text=True, timeout=self.timeout, check=False)
        except (FileNotFoundError, PermissionError, OSError, subprocess.TimeoutExpired) as e:
            return self._none(type(e).__name__)
        if out.returncode != 0:
            return self._none(f"exit {out.returncode}")
        gpus = []
        for line in out.stdout.strip().splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) != 3:
                continue
            try:
                gpus.append(Gpu(parts[0], int(float(parts[1])), int(float(parts[2]))))
            except ValueError:
                continue
        if not gpus:
            return self._none("no rows")
        return GpuInfo(tuple(gpus))

    def _none(self, reason: str) -> GpuInfo:
        if not self._warned:   # log once, the panel refreshes every few seconds
            log.info("no nvidia gpu detected", extra={"reason": reason})
            self._warned = True
        return GpuInfo()
