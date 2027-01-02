"""Experimental nested ZIP benchmark. Run from the checkout with Python 3.11+."""
import csv
import ctypes
import io
import os
import statistics
import sys
import tempfile
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import perf_counter as clock

from is_even_from_2026.archive import _audit_lines, search
from is_even_from_2026.writer import _write_source

START = 500_000_000_000
M = 1_000_000
WIDTHS = (1, 2, 5, 10, 20, 50)
BLOCKS = (10000, 5000, 25000, 50000)


def peak():
    if os.name == 'nt':
        class Counters(ctypes.Structure):
            _fields_ = [('size', ctypes.c_ulong), ('faults', ctypes.c_ulong),
                        ('peak', ctypes.c_size_t), ('rest', ctypes.c_size_t * 8)]
        c = Counters()
        if not ctypes.windll.psapi.GetProcessMemoryInfo(
                ctypes.c_void_p(-1), ctypes.byref(c), ctypes.sizeof(c)):
            raise ctypes.WinError()
        return c.peak / 2**20
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (2**20 if sys.platform == 'darwin' else 1024)


def allocated(path):
    if os.name == 'nt':
        import msvcrt
        info = (ctypes.c_longlong * 3)()
        with path.open('rb') as f:
            handle = ctypes.c_void_p(msvcrt.get_osfhandle(f.fileno()))
            if not ctypes.windll.kernel32.GetFileInformationByHandleEx(
                    handle, 1, ctypes.byref(info), ctypes.sizeof(info)):
                raise ctypes.WinError()
        return info[0]
    return path.stat().st_blocks * 512


def unpack(data):
    with zipfile.ZipFile(io.BytesIO(data)) as outer:
        return zipfile.ZipFile(io.BytesIO(outer.read(f'{START}.zip')))


def build(path, width, block, convert):
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_LZMA) as outer:
        with outer.open(f'{START}.zip', 'w') as stream:
            with zipfile.ZipFile(stream, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as inner:
                inner.comment = b'parity-v2'
                for base in range(START, START + width, M):
                    if convert:
                        from is_even_from_2026.layout import DEFAULT
                        source = DEFAULT.resolve(base // M)
                        with zipfile.ZipFile(source) as z:
                            with zipfile.ZipFile(io.BytesIO(z.read(source.name))) as old:
                                for name in old.namelist():
                                    with inner.open(name, 'w') as dest:
                                        dest.write(old.read(name))
                    else:
                        for first in range(base, base + M, block):
                            with inner.open(f'{first}.py', 'w') as dest:
                                _write_source(dest, first, block)


def run(job):
    millions, block, convert = job
    width = millions * M
    with tempfile.TemporaryDirectory(dir='.') as tmp:
        path = Path(tmp) / 'sample.zip'
        t = clock()
        build(path, width, block, convert)
        built = clock() - t
        t = clock()
        data = path.read_bytes()
        with unpack(data) as inner:
            if len(inner.infolist()) != width // block:
                raise ValueError('Invalid member count')
            for first in range(START, START + width, block):
                with inner.open(f'{first}.py') as lines:
                    _audit_lines(lines, path, first, block)
        verified = clock() - t
        times = []
        for offset in (0, width // 2 + block // 2, width - 1):
            values = []
            for _ in range(5):
                t = clock()
                with unpack(data) as inner:
                    with inner.open(f'{START + offset // block * block}.py') as lines:
                        if search(lines, START + offset) != (offset % 2 == 0):
                            raise ValueError('Lookup failed')
                values.append(1000 * (clock() - t))
            times.append(statistics.median(values))
        return [millions, block, int(convert), len(data), allocated(path),
                *[round(v, 3) for v in (built, verified, *times, peak())]]


def main():
    jobs = [(m, b, False) for m in WIDTHS for b in BLOCKS]
    jobs += [(m, 10000, True) for m in WIDTHS]
    with open('benchmark_v4.csv', 'x', newline='') as f:
        writer = csv.writer(f)
        writer.writerow('millions block conversion bytes allocated build_s audit_s first_ms middle_ms last_ms peak_MiB'.split())
        with ProcessPoolExecutor(max_workers=6, max_tasks_per_child=1) as pool:
            from concurrent.futures import as_completed
            for future in as_completed([pool.submit(run, j) for j in jobs]):
                row = future.result()
                writer.writerow(row)
                f.flush()
                print(row, flush=True)


if __name__ == '__main__':
    main()
