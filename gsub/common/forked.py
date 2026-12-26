"""Work done in parts by forked processes. multiprocessing.Pool waits for ever when the system kills a worker for want of memory;
here the part is done again with one process fewer, and if it dies alone, that is an error."""

import gc
import multiprocessing as mp
import os
import sys
from multiprocessing.connection import wait


def _run(fn, part, pipe):
    pipe.send(fn(part))
    pipe.close()


def forked(fn, parts, procs=None):
    """-> fn(0), fn(1) ... fn(parts - 1), in this order; fn may read what the parent holds"""
    procs = procs or int(os.environ.get("PROCS") or 4)
    ctx = mp.get_context("fork")
    gc.freeze()  # else each child copies the data only by looking for garbage
    todo, running, done, turn = list(range(parts)), {}, {}, 0
    try:
        while turn < parts:
            while todo and len(running) < procs:
                k = todo.pop(0)
                here, there = ctx.Pipe(duplex=False)
                p = ctx.Process(target=_run, args=(fn, k, there), daemon=True)
                p.start()
                there.close()
                running[here] = k, p, procs == 1
            for pipe in wait(list(running)):
                k, p, single = running.pop(pipe)
                try:
                    done[k] = pipe.recv()
                    p.join()
                except EOFError:
                    p.join()
                    if single or p.exitcode > 0:  # an error of its own, printed above, or no memory even alone
                        raise RuntimeError(f"part {k} failed (exit code {p.exitcode})") from None
                    procs = max(1, procs - 1)
                    print(f"part {k} was killed (out of memory?); going on with {procs} processes", file=sys.stderr, flush=True)
                    todo.insert(0, k)
                pipe.close()
            while turn in done:
                yield done.pop(turn)
                turn += 1
    finally:
        for _, p, _ in running.values():
            p.terminate()
