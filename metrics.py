"""단계별 경과 시간과 앱 프로세스 트리의 관측 최대 RSS."""
from contextlib import contextmanager
from dataclasses import dataclass
from threading import Event, Thread
from time import monotonic

import psutil


@dataclass
class Stage:
    name: str
    started: float
    peak: int = 0
    seconds: float | None = None
    failed: bool = False
    skipped: bool = False
    note: str = ""

    def line(self):
        if self.skipped:
            return f"{self.name}   생략"
        duration = monotonic()-self.started if self.seconds is None else self.seconds
        memory = f"{self.peak / 1048576:,.1f} MiB" if self.peak else "측정 불가"
        return f"{self.name}   {duration:.2f}s   {memory}" + ("   실패" if self.failed else "")


def tree_rss():
    root = psutil.Process()
    try:
        processes = [root, *root.children(recursive=True)]
    except psutil.Error:
        processes = [root]
    total = 0
    for proc in processes:
        try:
            total += proc.memory_info().rss
        except psutil.Error:
            continue
    return total


class Profile:
    def __init__(self):
        self.rows = []

    def skip(self,name):
        self.rows.append(Stage(name,monotonic(),seconds=0,skipped=True))

    @contextmanager
    def stage(self, name):
        row = Stage(name, monotonic())
        self.rows.append(row)
        done = Event()

        def sample():
            row.peak = max(row.peak, tree_rss())

        def poll():
            while not done.wait(.1):
                sample()

        sample()
        watcher = Thread(target=poll,daemon=True)
        watcher.start()
        try:
            yield row
        except Exception:
            row.failed = True
            raise
        finally:
            row.seconds = monotonic()-row.started
            done.set()
            watcher.join()
            sample()

    def summary(self):
        if not self.rows:
            return ""
        return "[단계별 시간 / 최대 RAM]\n" + "\n".join(r.line() + ("\n  "+r.note if r.note else "") for r in self.rows)
