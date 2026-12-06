"""Console output and complete per-stage logs for local validation.

The console shows one line per stage plus a bounded failure tail; the complete output of every
stage is kept in a private log. Nothing here accumulates unbounded output in memory: the tail is
a fixed-size deque of truncated lines and negative-fixture evidence is matched while streaming.
"""

from collections import deque
import re
import sys
import time

TAIL_LINES = 80
LINE_LIMIT = 2048
CHUNK = 65536
OVERLAP = 512

NEGATIVE_MARKER = "contains the following disallowed paths:"
_FIXTURE = r"/nix/store/[a-z0-9]{32}-nixos-opt-pgo-fixture"
# A name is complete only before a delimiter that has actually been read, or at the true end of the
# stream (see Evidence.close); the end of one chunk is not the end of the output.
NEGATIVE_PATH = re.compile(_FIXTURE + r"(?=\s)")
NEGATIVE_END = re.compile(_FIXTURE + r"\Z")


class Evidence:
    """Streaming matcher for the negative stock-contamination fixture."""

    def __init__(self):
        self.marker = False
        self.fixture = False
        self._carry = ""

    def feed(self, text):
        window = self._carry + text
        self.marker = self.marker or NEGATIVE_MARKER in window
        self.fixture = self.fixture or NEGATIVE_PATH.search(window) is not None
        self._carry = window[-OVERLAP:]

    def close(self):
        """Mark the real end of the stream so a fixture name at the very end counts."""
        self.fixture = self.fixture or NEGATIVE_END.search(self._carry) is not None


def truncate(line):
    line = line.rstrip("\n")
    if len(line) > LINE_LIMIT:
        return (
            line[:LINE_LIMIT]
            + f"... [{len(line) - LINE_LIMIT} more characters in the log]"
        )
    return line


def chunks(stream):
    """Yield bounded pieces so one enormous line cannot exhaust memory."""
    while True:
        piece = stream.readline(CHUNK)
        if not piece:
            return
        yield piece


class StageRecorder:
    """Write one stage's output to its log, keep a bounded tail, and optionally echo it."""

    def __init__(self, name, log_path, verbose, evidence=False, out=None):
        self.name = name
        self.log_path = log_path
        self.verbose = verbose
        self.out = out or sys.stdout
        self.tail = deque(maxlen=TAIL_LINES)
        self.evidence = Evidence() if evidence else None
        self._partial = ""

    def consume(self, stream, log):
        for piece in chunks(stream):
            log.write(piece)
            if self.evidence is not None:
                self.evidence.feed(piece)
            if self.verbose:
                self.out.write(piece)
            self._partial += piece
            while "\n" in self._partial:
                line, self._partial = self._partial.split("\n", 1)
                self.tail.append(truncate(line))
            if len(self._partial) > LINE_LIMIT * 2:
                self._partial = self._partial[: LINE_LIMIT * 2]
        if self.evidence is not None:
            self.evidence.close()
        if self._partial:
            self.tail.append(truncate(self._partial))
            self._partial = ""

    def failure_report(self):
        lines = [f"--- last {len(self.tail)} lines of {self.name} ---", *self.tail]
        lines.append(f"--- full log: {self.log_path} ---")
        return "\n".join(lines)


def announce(name, out=None):
    (out or sys.stdout).write(f"[stage] {name}: start\n")
    (out or sys.stdout).flush()
    return time.monotonic()


def finish(name, started, result, out=None):
    out = out or sys.stdout
    out.write(f"[stage] {name}: {result} in {time.monotonic() - started:.1f}s\n")
    out.flush()
