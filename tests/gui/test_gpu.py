import subprocess
from types import SimpleNamespace

from wcr.gui.gpu import Gpu, GpuReader


def runner(stdout="", code=0, exc=None):
    def run(*args, **kwargs):
        if exc:
            raise exc
        return SimpleNamespace(stdout=stdout, returncode=code)
    return run


def test_one_gpu():
    info = GpuReader(runner("NVIDIA GeForce RTX 4050 Laptop GPU, 586, 6141\n")).read()
    assert info.available
    assert info.gpus == (Gpu("NVIDIA GeForce RTX 4050 Laptop GPU", 586, 6141),)
    assert 0.09 < info.gpus[0].used_fraction < 0.1


def test_two_gpus():
    info = GpuReader(runner("A, 1, 10\nB, 2, 20\n")).read()
    assert [g.name for g in info.gpus] == ["A", "B"]


def test_no_gpu_cases_never_raise():
    for r in (runner(exc=FileNotFoundError()), runner(code=9),
              runner(exc=subprocess.TimeoutExpired("nvidia-smi", 3)), runner("garbage\n")):
        assert not GpuReader(r).read().available
