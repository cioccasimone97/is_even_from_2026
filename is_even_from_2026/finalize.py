"""Restartable directory promotion under the generator lock."""
import json
from uuid import uuid4

from .catalog import Catalog
from .layout import FINAL, PENDING, Layout, balanced
from .inventory import Inventory
from .migration import migrate_group
from .session import save


def finalize(layout, backup):
    root = layout.root
    journal = root / PENDING
    if (root / FINAL).exists():
        return
    if not journal.exists():
        catalog = Catalog.scan(layout, indexed=False)
        catalog.validate()
        if catalog.last < 0 or next(catalog.groups(), None) is not None:
            return
        if catalog.holes:
            raise ValueError("Coverage gaps prevent finalization. Fill gaps before retrying.")
        groups, remainder = divmod(catalog.units, 5)
        tail = list(range(groups * 5, groups * 5 + remainder))
        if sorted(catalog.old.folders) != tail or len(catalog.new.folders) != groups:
            raise ValueError("Unresolved legacy groups prevent finalization")
        state = {"groups": groups, "tail": [catalog.old.folders[i] for i in tail]}
        save(journal, state)
    else:
        state = json.loads(journal.read_text())

    modern = balanced(layout)
    group, tail = state["groups"], state["tail"]
    if tail and not state.get("tail_ready"):
        paths = []
        for offset, folder in enumerate(tail):
            if not folder.isdecimal():
                raise ValueError("Invalid source folder")
            path = root / folder / layout.canonical(group * 5 + offset).name
            if path.exists():
                paths.append(path)
        migrate_group(layout, modern, (group, paths), backup, len(tail) * layout.width)
        state["tail_ready"] = True
        save(journal, state)

    # Move whole folders, never merge two populated directories.
    if modern.root.exists():
        for directory in sorted(modern.root.iterdir()):
            if directory.is_symlink():
                raise ValueError(f"Unexpected link: {directory}")
            if directory.name.startswith(".inventory.sqlite") and directory.is_file():
                dest = backup.parent / "old-index" / uuid4().hex
                dest.parent.mkdir(parents=True, exist_ok=True)
                directory.rename(dest)
                continue
            if not directory.name.isdecimal() or not directory.is_dir():
                raise ValueError(f"Unexpected staging entry: {directory}")
            for part in directory.glob("parity-*.part"):
                if not part.is_file() or part.is_symlink():
                    raise ValueError(f"Unexpected temporary file: {part}")
                leftover = backup.parent / "interrupted" / uuid4().hex / part.name
                leftover.parent.mkdir(parents=True, exist_ok=True)
                part.rename(leftover)
            dest = root / directory.name
            if dest.exists():
                dest.rmdir()  # succeeds only if empty
            directory.rename(dest)
        modern.root.rmdir()
    flat_layout = Layout(root, modern.width, modern.per_folder)
    inventory = Inventory.scan(flat_layout)
    if (inventory.holes or inventory.duplicates or inventory.alternate_locations()
            or len(inventory.folders) != group + bool(tail)):
        raise ValueError("Unexpected final coverage. Keep the migration journal for recovery.")
    journal.rename(root / FINAL)
    print(f"Finalized {len(inventory.folders)} V4 archives in {root}", flush=True)
