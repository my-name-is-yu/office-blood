"""A small process that starts programs and measures them. One JSON request per line on stdin:
{"argv", "timeout", "cwd"}; one JSON answer per line on stdout: {"status", "wall", "cpu", "rss", "stderr"}.

It is separate because Linux carries the peak memory of the parent over to a new process: measured from the scorer itself,
every program would seem to use as much memory as the scorer.
"""
import json
import os
import resource
import select
import signal
import sys
import tempfile
import time

GUARD = 12 << 30        # address space; far above any limit that is scored, only there to protect the machine


def run(argv, timeout, cwd):
    err = tempfile.TemporaryFile()
    start = time.monotonic()
    pid = os.fork()
    if pid == 0:
        try:
            os.setsid()
            resource.setrlimit(resource.RLIMIT_AS, (GUARD, GUARD))
            resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
            null = os.open(os.devnull, os.O_RDWR)
            os.dup2(null, 0)
            os.dup2(null, 1)
            os.dup2(err.fileno(), 2)
            if cwd:
                os.chdir(cwd)
            os.execvp(argv[0], argv)
        except BaseException as e:
            os.write(2, str(e).encode())
        os._exit(127)
    fd = os.pidfd_open(pid)
    poll = select.poll()
    poll.register(fd, select.POLLIN)
    late = not poll.poll(timeout * 1000)
    if late:
        try:
            os.killpg(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    _, status, usage = os.wait4(pid, 0)
    wall = time.monotonic() - start
    os.close(fd)
    size = err.seek(0, 2)
    err.seek(max(0, size - 4000))
    text = err.read().decode("utf-8", "replace")
    err.close()
    code = "timeout" if late else os.waitstatus_to_exitcode(status)
    return {"status": code, "wall": wall, "cpu": usage.ru_utime + usage.ru_stime, "rss": usage.ru_maxrss / 1024, "stderr": text}


if __name__ == "__main__":
    for line in sys.stdin:
        q = json.loads(line)
        sys.stdout.write(json.dumps(run(q["argv"], q["timeout"], q.get("cwd"))) + "\n")
        sys.stdout.flush()
