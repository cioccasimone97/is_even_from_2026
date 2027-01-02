"""Mixed inventory. Indices always refer to legacy million-number units."""
import json
from dataclasses import dataclass

from .archive import audit, inner_zip, BLOCK, V4
from .inventory import Inventory
from .layout import DEFAULT, balanced, FINAL, PENDING


@dataclass
class Catalog:
    old: Inventory
    new: Inventory
    partial: int = 0

    @classmethod
    def scan(cls, layout=DEFAULT, indexed=True):
        if (layout.root / PENDING).exists():
            raise RuntimeError("Resume interrupted finalization with generator.py --migrate")
        if (layout.root / FINAL).is_file():
            new = Inventory.scan(balanced(layout), indexed=indexed)
            state = json.loads((layout.root / FINAL).read_text())
            partial = 0
            index = state["groups"]
            if state["tail"] and index in new.folders:
                path = new.path(index)
                with path.open("rb") as stream, inner_zip(stream, int(path.stem)) as inner:
                    size = len(inner.infolist()) * BLOCK
                    if inner.comment != V4 or size not in (
                            len(state["tail"]) * layout.width, new.layout.width):
                        raise ValueError(f"Unexpected V4 tail: {path}")
                    if size < new.layout.width:
                        if index != max(new.folders):
                            raise ValueError("Incomplete interior V4 archive")
                        partial = size // layout.width
            return cls(Inventory(layout), new, partial)
        return cls(Inventory.scan(layout, indexed=indexed),
                   Inventory.scan(balanced(layout), indexed=indexed))

    def validate(self, *, realign=False):
        if self.old.duplicates or self.new.duplicates:
            raise ValueError("Duplicate archive paths. Resolve conflicts before writing.")
        if not realign and self.new.alternate_locations():
            raise ValueError("Unexpected V4 folder. Restore canonical paths before writing.")

    @property
    def last(self):
        return max(max(self.old.folders, default=-1),
                   5 * max(self.new.folders, default=-1) + (self.partial or 5) - 1)

    @property
    def units(self):
        return 5 * len(self.new.folders) - (5 - (self.partial or 5)) + sum(
            i // 5 not in self.new.folders for i in self.old.folders)

    @property
    def holes(self):
        return self.last + 1 - self.units

    def archives(self):
        last_group = self.last // 5
        for group in range(last_group + 1):
            if group in self.new.folders:
                width = self.new.layout.width
                if self.partial and group == last_group:
                    width = self.partial * self.old.layout.width
                yield self.new.path(group), width
            else:
                for i in range(group * 5, group * 5 + 5):
                    if i in self.old.folders:
                        yield self.old.path(i), self.old.layout.width

    def tasks(self, count, gaps_only=False):
        """Fill old groups without migrating them. Fresh groups are always V4."""
        group = 0
        last = self.last
        while count and (not gaps_only or group * 5 <= last):
            if self.partial and group == last // 5 and not gaps_only:
                layout = self.new.layout
                yield group * layout.width, layout.width, layout.canonical(group).parent
                count -= 1
            if group not in self.new.folders:
                indices = range(group * 5, group * 5 + 5)
                missing = [i for i in indices if i not in self.old.folders]
                if len(missing) == 5:
                    layout = self.new.layout
                    yield group * layout.width, layout.width, layout.canonical(group).parent
                    count -= 1
                else:
                    layout = self.old.layout
                    for i in missing:
                        if not count or (gaps_only and i > last):
                            return
                        yield i * layout.width, layout.width, layout.canonical(i).parent
                        count -= 1
            group += 1

    def groups(self):
        for group in range(self.last // 5 + 1):
            present = [i for i in range(group * 5, group * 5 + 5)
                       if i in self.old.folders]
            if len(present) == 5 or (present and group in self.new.folders):
                yield group, present

    def migrations(self):
        for group, present in self.groups():
            yield group, [self.old.path(i) for i in present]

    def moves(self):
        for inventory in (self.old, self.new):
            for i in inventory.alternate_locations():
                yield inventory, i, inventory.path(i), inventory.layout.canonical(i)

    def align(self):
        """Move misplaced archives without replacing existing files."""
        self.validate(realign=True)
        for inventory, i, src, dest in self.moves():
            if dest.exists():
                raise FileExistsError(dest)
            dest.parent.mkdir(parents=True, exist_ok=True)
            src.rename(dest)
            inventory.folders[i] = dest.parent.name


def verify(item):
    path, width = item
    audit(path, width)
