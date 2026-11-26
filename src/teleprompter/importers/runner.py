"""Import in einem Hilfsprozess mit Zeit- und Speichergrenze (PLAN § 6.1)."""

from __future__ import annotations

import multiprocessing
import sys
from pathlib import Path

from ..core import project
from ..core.model import Document
from .safety import DEFAULT_LIMITS, ImportFailure


def _limit_memory(limit: int) -> None:
    """Windows-Job-Objekt: Der Hilfsprozess darf höchstens ``limit`` Bytes belegen."""
    if sys.platform != "win32":
        try:
            import resource

            resource.setrlimit(resource.RLIMIT_AS, (limit * 2, limit * 2))
        except (ImportError, ValueError, OSError):
            pass
        return
    import ctypes
    from ctypes import wintypes

    class BasicLimits(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class IoCounters(ctypes.Structure):
        _fields_ = [(name, ctypes.c_uint64) for name in "abcdef"]

    class ExtendedLimits(ctypes.Structure):
        _fields_ = [
            ("Basic", BasicLimits),
            ("Io", IoCounters),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.SetInformationJobObject.argtypes = [
        wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
    ]
    kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    job = kernel32.CreateJobObjectW(None, None)
    if not job:
        return
    limits = ExtendedLimits()
    limits.Basic.LimitFlags = 0x00000100  # JOB_OBJECT_LIMIT_PROCESS_MEMORY
    limits.ProcessMemoryLimit = limit
    if kernel32.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
        kernel32.AssignProcessToJobObject(job, kernel32.GetCurrentProcess())


def _worker(path: str, options: dict, connection, memory: int) -> None:
    try:
        _limit_memory(memory)
        from ..security.egress import install_guard
        from .registry import load_in_process

        install_guard()
        document = load_in_process(path, options)
        connection.send(("ok", project.to_dict(document)))
    except ImportFailure as error:
        connection.send(("error", (error.code, error.message)))
    except MemoryError:
        connection.send(("error", ("memory", "Die Datei braucht beim Lesen zu viel Speicher.")))
    except BaseException as error:  # alles melden, nichts nach außen durchreichen
        # Modulnamen sind unbedenklich und zeigen sofort ein unvollständiges Paket.
        detail = type(error).__name__
        if isinstance(error, ImportError) and error.name:
            detail += f": {error.name}"
        connection.send(("error", ("corrupt", f"Die Datei konnte nicht gelesen werden ({detail}).")))
    finally:
        connection.close()


def import_file(
    path: Path | str,
    options: dict | None = None,
    timeout: float = DEFAULT_LIMITS.timeout_seconds,
    worker=_worker,
) -> Document:
    context = multiprocessing.get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    process = context.Process(
        target=worker,
        args=(str(path), options or {}, sender, DEFAULT_LIMITS.memory_bytes),
        daemon=True,
    )
    process.start()
    sender.close()
    try:
        if not receiver.poll(timeout):
            raise ImportFailure("timeout", "Das Lesen der Datei hat zu lange gedauert.")
        try:
            status, payload = receiver.recv()
        except EOFError as error:
            raise ImportFailure(
                "crashed", "Beim Lesen der Datei ist der Hilfsprozess abgebrochen."
            ) from error
    finally:
        receiver.close()
        process.join(2)
        if process.is_alive():
            process.kill()
            process.join(5)
    if status == "ok":
        return project.from_dict(payload)
    raise ImportFailure(*payload)
