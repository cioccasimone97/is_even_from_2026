import argparse
import os
import subprocess
import tempfile
import zipfile
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from pathlib import Path

from is_even_from_2026 import locations
from is_even_from_2026.config_generator import step, files_to_generate, files_x_folder

BASE = Path(__file__).resolve().parent / "is_even_from_2026" / "number_modules"


def missing_modules(base, count, width, per_folder):
    """Fill holes before extending coverage, using only one directory at a time."""
    folder = 0
    while count > 0:
        directory = base / str(folder)
        try:
            with os.scandir(directory) as entries:
                present = {entry.name for entry in entries if entry.name.endswith(".zip")
                           and entry.is_file() and entry.stat().st_size > 0}
        except FileNotFoundError:
            present = set()
        for offset in range(per_folder):
            start = (folder * per_folder + offset) * width
            if f"{start}.zip" not in present:
                other = locations().get(str(start // width))
                if other and other.isdigit() and (base / other / f"{start}.zip").is_file():
                    continue
                yield start, width, directory
                count -= 1
                if not count:
                    return
        folder += 1


def write_module(task):
    """Stream both compression layers and publish only a completed archive."""
    start, width, directory = task
    directory.mkdir(parents=True, exist_ok=True)
    name = f"{start}.zip"
    tmp = tempfile.NamedTemporaryFile(dir=directory, suffix=".part", delete=False)
    try:
        with tmp, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as outer:
            with outer.open(name, "w") as stream:
                with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as inner:
                    with inner.open(f"{start}.py", "w") as source:
                        source.write(b"def is_even(number: int) -> bool:\n")
                        end = start + width
                        for first in range(start, end, 4096):
                            chunk = "".join(
                                f"    if number == {i}: return {i % 2 == 0}\n"
                                for i in range(first, min(first + 4096, end))
                            )
                            source.write(chunk.encode("ascii"))
        os.replace(tmp.name, directory / name)
    finally:
        Path(tmp.name).unlink(missing_ok=True)
    return start


def generate_progressive_modules(do_commit=False):
    from tqdm import tqdm

    tasks = missing_modules(BASE, files_to_generate, step, files_x_folder)
    workers = min(8, os.cpu_count() or 1)
    last = -1
    with ProcessPoolExecutor(max_workers=workers) as pool, tqdm(total=files_to_generate) as bar:
        pending = set()
        while True:
            while len(pending) < 2 * workers:
                task = next(tasks, None)
                if task is None:
                    break
                pending.add(pool.submit(write_module, task))
            if not pending:
                break
            done, pending = wait(pending, return_when=FIRST_COMPLETED)
            for future in done:
                last = max(last, future.result())
                bar.update(1)
    if do_commit and last >= 0:
        git_automatic_push(last)


def git_automatic_push(max_val):
    """Handles Git synchronization."""
    commit_message = f"Update: {max_val}"
    try:
        print("\n--- 🤖 Starting Git synchronization ---")
        subprocess.run(["git", "add", "--", "is_even_from_2026/number_modules/*/*.zip"], check=True)
        subprocess.run(["git", "commit", "-m", commit_message], check=True)
        subprocess.run(["git", "push"], check=True)
        print("✅ Repository updated successfully!")
    except subprocess.CalledProcessError as e:
        print(f"❌ Git error: {e}")

if __name__ == "__main__":
    os.system('cls' if os.name == 'nt' else 'clear')
    parser = argparse.ArgumentParser(description="High-performance IsEven Module Generator")
    parser.add_argument("--commit", action="store_true", help="Push to Git after generation")
    args = parser.parse_args()
    
    generate_progressive_modules(do_commit=args.commit)
