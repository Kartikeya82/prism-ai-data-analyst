"""Whether Spark can run here, and why not if it cannot. Nothing here imports pyspark.

Spark 4 needs a 64-bit Java 17 or later. The answer is worked out once and kept; `reset()` clears it
(the user installed Java, or a test changed the environment). Prism never installs anything itself:
the reason names the commands to run.

state: "missing" (PySpark or Java is not there), "off" (usable, no session yet), "starting" (a
session is being created), "ready", "failed" (a session could not be created).
"""

import glob
import importlib.util
import os
import re
import shutil
import subprocess
import threading

MIN_JAVA = 17
INSTALL_JAVA = "winget install EclipseAdoptium.Temurin.17.JDK"
INSTALL_PYSPARK = "pip install -r requirements-spark.txt"

_lock = threading.Lock()
_found: dict | None = None
_state = {"state": "off", "reason": None}


def _java() -> tuple[str | None, str | None]:
    """The java executable to use, and why none was found."""
    home = os.environ.get("JAVA_HOME")
    if home:
        candidate = os.path.join(home, "bin", "java.exe" if os.name == "nt" else "java")
        if os.path.isfile(candidate):
            return candidate, None
        problem = f"JAVA_HOME points to {home}, which has no java"
    else:
        problem = "JAVA_HOME is not set"
    # A JDK installed after the shell started (or with JAVA_HOME left stale) is found where winget puts it.
    for jdk in sorted(glob.glob(r"C:\Program Files\Eclipse Adoptium\jdk-*"), reverse=True):
        candidate = os.path.join(jdk, "bin", "java.exe")
        if os.path.isfile(candidate):
            return candidate, None
    found = shutil.which("java")
    return (found, None) if found else (None, problem)


def _check() -> dict:
    if importlib.util.find_spec("pyspark") is None:
        return {
            "state": "missing",
            "reason": f"PySpark is not installed (run: {INSTALL_PYSPARK}). Prism stays on DuckDB.",
        }
    if os.environ.get("PRISM_SPARK_REMOTE"):  # the cluster has its own Java; this side is a client
        if importlib.util.find_spec("grpc") is None:
            return {
                "state": "missing",
                "reason": f"The Spark Connect client needs grpcio (run: {INSTALL_PYSPARK}).",
            }
        return {"state": "off", "reason": None, "java": None, "java_version": 17}
    java, problem = _java()
    if java is None:
        return {
            "state": "missing",
            "reason": f"Java {MIN_JAVA} (64-bit) was not found: {problem}. Install it with "
            f"`{INSTALL_JAVA}`. Prism stays on DuckDB.",
        }
    try:
        shown = subprocess.run([java, "-version"], capture_output=True, text=True, timeout=20)
        text = shown.stderr + shown.stdout
    except (OSError, subprocess.SubprocessError) as error:
        return {
            "state": "missing",
            "reason": f"Java could not be run ({error}). Prism stays on DuckDB.",
        }
    version = re.search(r'version "(\d+)(?:\.(\d+))?', text)
    major = int(version[1]) if version else 0
    if major == 1 and version and version[2]:  # "1.8.0" is Java 8
        major = int(version[2])
    if major < MIN_JAVA or "64-Bit" not in text:
        what = f"Java {major}" if major else "an unknown Java"
        bits = "" if "64-Bit" in text else " (not 64-bit)"
        return {
            "state": "missing",
            "reason": f"Spark needs Java {MIN_JAVA} or later, 64-bit; found {what}{bits} at {java}. "
            f"Install it with `{INSTALL_JAVA}` and point JAVA_HOME at it. Prism stays on DuckDB.",
        }
    return {"state": "off", "reason": None, "java": java, "java_version": major}  # java: not shown


def status() -> dict:
    """{"state", "reason", ...}: what a person is told about Spark."""
    global _found
    with _lock:
        if _found is None:
            _found = _check()
        if _found["state"] == "missing":
            return {k: v for k, v in _found.items() if k in ("state", "reason")}
        return {
            "state": _state["state"],
            "reason": _state["reason"],
            "java_version": _found["java_version"],
        }


def available() -> bool:
    return status()["state"] != "missing"


def set_state(state: str, reason: str | None = None) -> None:
    with _lock:
        _state.update(state=state, reason=reason)


def reset() -> None:
    """Forget what was found (Java was installed, or a test changed the environment)."""
    global _found
    with _lock:
        _found = None
        _state.update(state="off", reason=None)
