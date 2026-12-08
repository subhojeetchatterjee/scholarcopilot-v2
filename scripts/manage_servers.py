import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
STATE_DIR = ROOT / ".server-state"
SERVICES: dict[str, dict[str, Any]] = {
    "backend": {
        "host": "127.0.0.1",
        "port": 8000,
        "url": "http://127.0.0.1:8000/health",
        "command": ["-m", "uvicorn", "app.main:app", "--reload", "--app-dir", "backend", "--port", "8000"],
        "marker": "uvicorn app.main:app",
        "cwd": ROOT,
    },
    "frontend": {
        "host": "127.0.0.1",
        "port": 3000,
        "url": "http://127.0.0.1:3000/signin",
        "command": ["run", "dev", "--", "--hostname", "127.0.0.1"],
        "marker": "run dev",
        "cwd": ROOT / "frontend",
    },
}


def _python_executable() -> str:
    local_python = ROOT / ".venv" / "bin" / "python"
    return str(local_python) if local_python.is_file() else sys.executable


def _pid_path(name: str) -> Path:
    return STATE_DIR / f"{name}.json"


def _process_start_time(pid: int) -> str | None:
    try:
        result = subprocess.run(
            ["ps", "-p", str(pid), "-o", "lstart="],
            check=True,
            capture_output=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return result.stdout.strip() or None


def _process_command(pid: int) -> str | None:
    try:
        result = subprocess.run(
            ["ps", "-p", str(pid), "-o", "command="],
            check=True,
            capture_output=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return result.stdout.strip() or None


def _load_owned_process(name: str) -> dict[str, Any] | None:
    path = _pid_path(name)
    if not path.exists():
        return None
    try:
        process = json.loads(path.read_text())
        pid = int(process["pid"])
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
        path.unlink(missing_ok=True)
        return None

    start_time = _process_start_time(pid)
    command = _process_command(pid)
    if (
        start_time is None
        or start_time != process.get("start_time")
        or command is None
        or process.get("marker") not in command
    ):
        if start_time is None:
            path.unlink(missing_ok=True)
            return None
        raise RuntimeError(
            f"Stored PID for {name} no longer matches the original server. "
            f"Not touching process {pid}; inspect {path} before removing it."
        )
    return process


def _is_ready(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=2) as response:
            return response.status == 200
    except (OSError, urllib.error.URLError):
        return False


def _port_is_open(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


def _terminate_process_group(pid: int) -> None:
    try:
        os.killpg(pid, signal.SIGTERM)
    except ProcessLookupError:
        return

    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        try:
            os.killpg(pid, 0)
        except ProcessLookupError:
            return
        time.sleep(0.25)

    try:
        os.killpg(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def _tail(path: Path, lines: int = 20) -> str:
    try:
        return "\n".join(path.read_text(errors="replace").splitlines()[-lines:])
    except OSError:
        return ""


def _start_service(name: str) -> tuple[bool, int | None]:
    service = SERVICES[name]
    existing = _load_owned_process(name)
    if existing is not None:
        if _is_ready(service["url"]):
            print(f"{name.capitalize()} is already running (PID {existing['pid']}).")
            return False, None
        raise RuntimeError(
            f"{name.capitalize()} process (PID {existing['pid']}) exists but is not responding. "
            "Run ./stop.sh, inspect its log, then try again."
        )

    if _port_is_open(service["host"], service["port"]):
        raise RuntimeError(
            f"Port {service['port']} is already in use by a server not managed by these scripts."
        )

    log_path = STATE_DIR / f"{name}.log"
    command = (
        [_python_executable(), *service["command"]]
        if name == "backend"
        else ["npm", *service["command"]]
    )
    with log_path.open("ab") as log_file:
        process = subprocess.Popen(
            command,
            cwd=service["cwd"],
            stdin=subprocess.DEVNULL,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )

    start_time = _process_start_time(process.pid)
    if start_time is None:
        _terminate_process_group(process.pid)
        raise RuntimeError(f"Could not identify the started {name} process.")
    _pid_path(name).write_text(
        json.dumps(
            {
                "pid": process.pid,
                "start_time": start_time,
                "marker": service["marker"],
            }
        )
    )

    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        if _is_ready(service["url"]):
            print(f"{name.capitalize()} started: {service['url']} (PID {process.pid})")
            print(f"Log: {log_path}")
            return True, process.pid
        if process.poll() is not None:
            _terminate_process_group(process.pid)
            _pid_path(name).unlink(missing_ok=True)
            raise RuntimeError(
                f"{name.capitalize()} exited during startup. Check {log_path}.\n{_tail(log_path)}"
            )
        time.sleep(1)

    _terminate_process_group(process.pid)
    _pid_path(name).unlink(missing_ok=True)
    raise RuntimeError(
        f"{name.capitalize()} did not become ready within 60 seconds. Check {log_path}."
    )


def _stop_service(name: str) -> None:
    process = _load_owned_process(name)
    if process is None:
        print(f"{name.capitalize()} is not running under these scripts.")
        return

    pid = int(process["pid"])
    _terminate_process_group(pid)
    _pid_path(name).unlink(missing_ok=True)
    print(f"Stopped {name.capitalize()}.")


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in {"start", "stop"}:
        print("Usage: manage_servers.py {start|stop}", file=sys.stderr)
        return 2

    STATE_DIR.mkdir(exist_ok=True)
    if sys.argv[1] == "stop":
        for name in reversed(SERVICES):
            try:
                _stop_service(name)
            except RuntimeError as error:
                print(error, file=sys.stderr)
                return 1
        return 0

    if shutil.which("npm") is None:
        print("npm is required but was not found on PATH.", file=sys.stderr)
        return 1
    try:
        subprocess.run(
            [_python_executable(), "-c", "import uvicorn"],
            cwd=ROOT,
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError) as error:
        print(
            "Uvicorn is unavailable in the selected Python. Create/activate .venv "
            "and install backend/requirements.txt first.",
            file=sys.stderr,
        )
        if isinstance(error, subprocess.CalledProcessError):
            print(error.stderr.strip(), file=sys.stderr)
        return 1

    started: list[str] = []
    try:
        for name in SERVICES:
            did_start, _ = _start_service(name)
            if did_start:
                started.append(name)
    except (OSError, RuntimeError) as error:
        print(error, file=sys.stderr)
        for name in reversed(started):
            _stop_service(name)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
