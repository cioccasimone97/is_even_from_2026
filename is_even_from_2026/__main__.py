"""Command line entry point."""
import argparse
import sys
from pathlib import Path

from . import is_even_many
from .inventory import Inventory, check_checkout


def main():
    parser = argparse.ArgumentParser(prog="python -m is_even_from_2026")
    parser.add_argument("command", choices=["check", "stats", "repair", "generate", "audit", "benchmark"])
    parser.add_argument("args", nargs=argparse.REMAINDER)
    opts = parser.parse_args()
    if opts.command == "check":
        check = argparse.ArgumentParser(prog=parser.prog + " check")
        check.add_argument("numbers", type=int, nargs="+")
        check.add_argument("--fetch", action="store_true")
        args = check.parse_args(opts.args)
        for n, result in zip(args.numbers, is_even_many(args.numbers, fetch=args.fetch)):
            print(f"{n}: {result}")
        return
    root = Path(__file__).resolve().parent.parent
    if not (root / "generator.py").is_file() or not (root / "maintenance.py").is_file():
        parser.error("Maintenance commands require the project checkout")
    if opts.command == "stats":
        if opts.args:
            parser.error("stats takes no arguments")
        check_checkout()
        inventory = Inventory.scan()
        print(f"Archives: {len(inventory.folders)}, gaps: {inventory.holes}, "
              f"duplicates: {inventory.duplicates}")
        return
    sys.argv[1:] = opts.args
    if opts.command == "benchmark":
        import prova
        return prova.main()
    if opts.command == "audit":
        import maintenance
        return maintenance.main()
    import generator
    if opts.command == "repair":
        sys.argv.append("--gaps-only")
    return generator.main()


if __name__ == "__main__":
    raise SystemExit(main())
