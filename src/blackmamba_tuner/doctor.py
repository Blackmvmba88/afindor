from __future__ import annotations

import argparse
import json
import os
import plistlib
import subprocess
from pathlib import Path
from time import monotonic, sleep, time

LABEL = "com.blackmamba.guitar-tuner"
DEFAULT_RUNTIME = Path(__file__).resolve().parents[2] / "runtime"


def _configuration() -> tuple[str, Path, Path]:
    agent = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
    runtime = DEFAULT_RUNTIME
    if agent.is_file():
        working_directory = plistlib.loads(agent.read_bytes()).get("WorkingDirectory")
        if working_directory:
            runtime = Path(working_directory) / "runtime"
    return f"gui/{os.getuid()}/{LABEL}", runtime, agent


def _launchctl(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["launchctl", *arguments], capture_output=True, text=True, check=False)


def _pid(service: str) -> int | None:
    for line in _launchctl("print", service).stdout.splitlines():
        if line.strip().startswith("pid = "):
            return int(line.rsplit("=", 1)[1])
    return None


def _status(runtime: Path, service: str) -> dict:
    path = runtime / "status.json"
    try:
        if time() - path.stat().st_mtime <= 4:
            state = json.loads(path.read_text())
            if state.get("running") and state.get("pid") == _pid(service):
                return state
    except (OSError, ValueError):
        pass
    return {}


def _open(service: str, runtime: Path) -> None:
    runtime.mkdir(parents=True, exist_ok=True)
    (runtime / "show-request").touch()
    result = _launchctl("kickstart", service)
    if result.returncode:
        (runtime / "show-request").unlink(missing_ok=True)
        raise RuntimeError(result.stderr.strip())


def _stop(service: str, runtime: Path) -> None:
    if _pid(service) is None:
        return
    request = runtime / "quit-request"
    request.touch()
    deadline = monotonic() + 8
    while monotonic() < deadline:
        if _pid(service) is None:
            return
        sleep(0.2)
    request.unlink(missing_ok=True)
    raise RuntimeError("El afinador no confirmó el cierre en 8 segundos.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Comprueba el afinador residente en macOS.")
    parser.add_argument("action", choices=("status", "open", "stop", "restart"), nargs="?",
                        default="status")
    action = parser.parse_args().action
    service, runtime, agent = _configuration()
    if _launchctl("print", service).returncode:
        parser.exit(1, f"Servicio sin cargar. Archivo esperado: {agent}\n")
    try:
        if action in ("stop", "restart"):
            _stop(service, runtime)
            print("Cierre confirmado.")
        if action in ("open", "restart"):
            _open(service, runtime)
            deadline = monotonic() + 6
            while monotonic() < deadline and not _status(runtime, service).get("running"):
                sleep(0.2)
    except (OSError, RuntimeError) as exc:
        parser.exit(1, f"{exc}\n")

    state = _status(runtime, service)
    print(f"Servicio registrado: {service}")
    if state:
        print(f"Proceso: {state['pid']}")
        print(f"Micrófono activo: {'sí' if state['microphone_active'] else 'no'}")
        print(f"Muestras en búfer: {state['audio_samples']}")
        print(f"Estado: {state['status']}")
        return 0
    print("Sin confirmación de un proceso activo.")
    return int(action in ("open", "restart"))


if __name__ == "__main__":
    raise SystemExit(main())
