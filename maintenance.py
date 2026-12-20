"""Run on a sparse checkout of main. Inventory Git paths, never the sparse disk."""
import argparse
import io
import json
import os
import subprocess
import time
import zipfile
from pathlib import Path

from generator import write_module, files_x_folder, step
from is_even_from_2026 import _member, _lookup, MAX_SOURCE, MAX_INNER

ROOT = Path("is_even_from_2026/number_modules")


def path_for(index):
    return ROOT / str(index // files_x_folder) / f"{index * step}.zip"


def audit(path):
    start = int(path.stem)
    with zipfile.ZipFile(path) as outer:
        data = outer.read(_member(outer, path.name, MAX_INNER))
    with zipfile.ZipFile(io.BytesIO(data)) as inner:
        with inner.open(_member(inner, path.stem + ".py", MAX_SOURCE)) as src:
            if src.readline(257).strip() != b"def is_even(number: int) -> bool:":
                raise ValueError(f"Unexpected header in {path}")
            for n in range(start, start + step):
                expected = f"if number == {n}: return {n % 2 == 0}".encode()
                if src.readline(257).strip() != expected:
                    raise ValueError(f"Invalid entry {n} in {path}")
            if src.read(257).strip() or src.read(1):
                raise ValueError(f"Unexpected trailing data in {path}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--generate", action="store_true")
    parser.add_argument("--offset", type=int)
    args = parser.parse_args()
    names = subprocess.check_output(
        ["git", "ls-tree", "-r", "--name-only", "HEAD", "--", str(ROOT)], text=True)
    indices = set()
    misplaced = {}
    duplicates = 0
    for name in names.splitlines():
        p = Path(name)
        if p.suffix != ".zip":
            continue
        index = int(p.stem) // step
        if index < 0 or not p.parent.name.isdigit() or p.name != path_for(index).name:
            raise ValueError(f"Unexpected archive path {p}")
        if index in indices:
            duplicates += 1
        if p == path_for(index):
            misplaced.pop(index, None)
        elif index not in indices:
            misplaced[index] = p.parent.name
        indices.add(index)
    del names
    Path("is_even_from_2026/locations.json").write_text(json.dumps(misplaced, sort_keys=True) + "\n")

    def actual(i):
        return ROOT / misplaced[i] / path_for(i).name if i in misplaced else path_for(i)

    ordered = sorted(indices)
    if not ordered:
        raise ValueError("No archives in Git tree")
    cursor = Path(".audit-offset")
    offset = args.offset if args.offset is not None else int(cursor.read_text() if cursor.exists() else 0)
    if not 0 <= offset < len(ordered):
        raise ValueError("Offset outside inventory")
    sample = ordered[offset:offset + 8]
    paths = [str(actual(i)) for i in sample]
    subprocess.run(["git", "sparse-checkout", "add", "--stdin"],
                   input="".join("/" + p + "\n" for p in paths), text=True, check=True)
    for i in sample:
        audit(actual(i))
    if args.offset is None:
        cursor.write_text(str((offset + len(sample)) % len(ordered)) + "\n")
    first = next(i for i in range(len(indices) + 1) if i not in indices)
    # Rebuild only the 78 known gaps within the original inventory.
    repairs = 78 if (os.getenv("GITHUB_EVENT_NAME") == "push"
                     and len(indices) == 456000 and max(indices) == 456077) else 0
    additions = []
    for _ in range(repairs or int(args.generate and len(indices) < 500000)):
        if repairs and first >= 456078:
            break
        new = path_for(first)
        write_module((first * step, step, new.parent))
        audit(new)
        additions.append(str(new))
        indices.add(first)
        while first in indices:
            first += 1
    if additions:
        subprocess.run(["git", "add", "--sparse", "--", *additions], check=True)
    summary = [
        f"**{len(indices):,} archives** · {len(indices)*step:,} indexed nonnegative integers",
        f"First missing integer: {first*step:,} · Missing blocks below maximum: {max(indices)+1-len(indices):,}",
        f"Alternate locations: {len(misplaced):,} · Duplicate paths: {duplicates:,}",
        f"Last audit: {len(sample)} existing archives passed (inventory offset {offset:,}).",
    ]
    readme = Path("README.md")
    before, rest = readme.read_text(encoding="utf-8").split("<!-- stats -->")
    _, after = rest.split("<!-- /stats -->")
    readme.write_text(before + "<!-- stats -->\n" + "\n\n".join(summary)
                      + "\n<!-- /stats -->" + after, encoding="utf-8")
    start = sample[0] * step
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as out:
        print("\n\n".join(summary), file=out)
        print("\n| Integer | Lookup (ms) |\n|---:|---:|", file=out)
        for n in (start, start + step // 2, start + step - 1):
            t = time.perf_counter()
            result = _lookup(actual(sample[0]), start, n)
            elapsed = (time.perf_counter() - t) * 1000
            if result != (n % 2 == 0):
                raise ValueError(n)
            print(f"| {n} | {elapsed:.2f} |", file=out)


if __name__ == "__main__":
    main()
