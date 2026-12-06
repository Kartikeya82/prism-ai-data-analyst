"""Runs a function in a separate process with a time limit.

Limits differ by system. Everywhere: the time limit, and network connections made from Python are
refused (best effort: compiled extensions can bypass it). Only where the `resource` module exists
(Linux, macOS): the memory limit. On Windows there is no memory limit.
"""

import io
import multiprocessing
import os
import socket
import time
from collections.abc import Callable
from contextlib import redirect_stderr, redirect_stdout
from typing import Any, TypedDict

try:
    import resource
except ImportError:  # Windows
    resource = None

TIMEOUT_SECONDS = 60
MEMORY_BYTES = 2 * 1024**3

if resource:
    # The limit counts reserved address space, not memory in use. Left alone, these libraries
    # reserve more for every processor core, so on a large machine a small query would hit it.
    # Set here because a new process reads them as it starts.
    os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    os.environ.setdefault("MKL_NUM_THREADS", "1")
    os.environ.setdefault("NUMEXPR_NUM_THREADS", "1")
    os.environ.setdefault("MALLOC_ARENA_MAX", "2")
    os.environ.setdefault("ARROW_DEFAULT_MEMORY_POOL", "system")


class ExecutionError(Exception):
    """The function failed in the sandbox."""


class ExecutionTimeout(ExecutionError):
    pass


class ExecutionMemoryExceeded(ExecutionError):
    pass


class SandboxResult(TypedDict):
    result: Any
    stdout: str
    stderr: str
    seconds: float


def run(fn: Callable, *args, timeout: float = TIMEOUT_SECONDS) -> SandboxResult:
    """`fn(*args)` in a new process. `fn` and `args` must be picklable."""
    context = multiprocessing.get_context("spawn")  # forking a threaded server is unsafe
    receiver, sender = context.Pipe(duplex=False)
    process = context.Process(target=_child, args=(sender, fn, args), daemon=True)
    started = time.monotonic()
    process.start()
    sender.close()
    try:
        if not receiver.poll(timeout):
            raise ExecutionTimeout(f"It ran for more than {timeout:g} seconds and was stopped.")
        try:
            status, value, out, err = receiver.recv()
        except EOFError:
            process.join(5)
            if process.exitcode == -9:  # how Linux ends a process that has run out of memory
                raise _out_of_memory() from None
            raise ExecutionError("The process stopped unexpectedly.") from None
    finally:
        if process.is_alive():
            process.terminate()
        process.join()
        receiver.close()
    if status == "memory":
        raise _out_of_memory()
    if status == "error":
        raise ExecutionError(value)
    return {"result": value, "stdout": out, "stderr": err, "seconds": time.monotonic() - started}


def _out_of_memory() -> ExecutionMemoryExceeded:
    return ExecutionMemoryExceeded("It used more memory than allowed and was stopped.")


def _refuse_network(*args, **kwargs):
    raise PermissionError("Network access is disabled in the sandbox.")


def _child(sender, fn, args) -> None:
    if resource:
        resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    socket.socket.connect = socket.socket.connect_ex = socket.getaddrinfo = _refuse_network
    out, err = io.StringIO(), io.StringIO()
    try:
        with redirect_stdout(out), redirect_stderr(err):
            value = fn(*args)
        sender.send(("ok", value, out.getvalue(), err.getvalue()))
    except MemoryError:
        sender.send(("memory", None, "", ""))
    except Exception as error:
        sender.send(("error", f"{type(error).__name__}: {error}", "", ""))
