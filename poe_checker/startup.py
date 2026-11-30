"""시작 진단 — 창이 뜨지 않거나 멈출 때 원인을 파일로 남긴다.

`console=False`(창 전용) 빌드에서는 화면에 아무것도 찍히지 않아, 실행 직후
멈추면 어디서 멈췄는지 알 수 없다. 이 모듈은 각 단계의 시각을
`%APPDATA%\\PoE-Patch-Starter-Checker\\logs\\startup.log` 에 남기고,
멈춘 것으로 보이면 모든 스레드의 호출 스택까지 그 파일에 덤프한다.
"""
from __future__ import annotations

import faulthandler
import json
import os
import sys
import threading
import time
import traceback
from pathlib import Path

_T0 = time.monotonic()
_LOCK = threading.Lock()
MAX_LOG_BYTES = 512 * 1024


def user_dir() -> Path:
    """사용자 데이터 폴더(라이브러리·로그·UI 상태)."""
    base = os.environ.get("POE_CHECKER_HOME")
    if base:
        return Path(base)
    if os.name == "nt":
        return Path(os.environ.get("APPDATA", Path.home())) / "PoE-Patch-Starter-Checker"
    return Path.home() / ".poe-patch-starter-checker"


def log_path() -> Path:
    return user_dir() / "logs" / "startup.log"


def ui_state_path() -> Path:
    return user_dir() / "ui-state.json"


def elapsed() -> float:
    return time.monotonic() - _T0


class StartupLog:
    """단계별 시각을 한 줄씩 덧붙이는 진단 로그."""

    def __init__(self, path: Path | None = None, *, reset: bool = False):
        self.path = Path(path) if path else log_path()
        self.enabled = True
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if reset and self.path.exists() and self.path.stat().st_size > MAX_LOG_BYTES:
                self.path.write_text("", encoding="utf-8")
        except OSError:
            self.enabled = False

    def write(self, message: str, **fields) -> None:
        if not self.enabled:
            return
        extra = " ".join(f"{key}={value}" for key, value in fields.items() if value not in (None, ""))
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        line = f"{stamp} +{elapsed():6.2f}s {message}"
        if extra:
            line += f"  {extra}"
        try:
            with _LOCK:
                with self.path.open("a", encoding="utf-8") as fp:
                    fp.write(line + "\n")
        except OSError:
            self.enabled = False

    def exception(self, message: str, exc: BaseException | None = None) -> None:
        detail = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)) if exc else ""
        self.write(message + ("\n" + detail if detail else ""))

    def dump_threads(self, reason: str) -> Path | None:
        """모든 스레드의 스택을 로그에 남긴다(멈춤 원인 추적용)."""
        self.write(f"스레드 스택 덤프: {reason}  threads={threading.active_count()}")
        if not self.enabled:
            return None
        try:
            with _LOCK:
                with self.path.open("a", encoding="utf-8") as fp:
                    fp.write(f"--- thread dump ({reason}) ---\n")
                    faulthandler.dump_traceback(file=fp, all_threads=True)
                    fp.write("--- end dump ---\n")
            return self.path
        except (OSError, RuntimeError, ValueError):
            return None


LOG = StartupLog()


def read_ui_state() -> dict:
    try:
        data = json.loads(ui_state_path().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def write_ui_state(**updates) -> None:
    data = read_ui_state()
    data.update({key: value for key, value in updates.items() if value is not None})
    data["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    try:
        path = ui_state_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass


def native_failed_recently(hours: float = 12.0) -> bool:
    """직전 실행에서 네이티브 창이 멈춰 브라우저로 넘어갔는지."""
    stamp = str(read_ui_state().get("native_failed_at") or "")
    if not stamp:
        return False
    try:
        moment = time.mktime(time.strptime(stamp[:19], "%Y-%m-%dT%H:%M:%S"))
    except ValueError:
        return False
    return (time.time() - moment) < hours * 3600


def note_native_failure(reason: str) -> None:
    write_ui_state(native_failed_at=time.strftime("%Y-%m-%dT%H:%M:%S"), native_failed_reason=reason)


def clear_native_failure() -> None:
    data = read_ui_state()
    if data.pop("native_failed_at", None) is not None or data.pop("native_failed_reason", None) is not None:
        try:
            ui_state_path().write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass


def install_excepthook(log: StartupLog | None = None) -> None:
    """창 전용 빌드에서 조용히 사라지는 예외를 로그에 남긴다."""
    target = log or LOG

    def _hook(exc_type, exc, tb):
        target.write("처리되지 않은 예외: " + "".join(
            traceback.format_exception(exc_type, exc, tb)).strip().replace("\n", "\n    "))

    sys.excepthook = _hook
    if hasattr(threading, "excepthook"):
        def _thread_hook(args):
            target.write("스레드 예외: " + "".join(
                traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback)).strip())

        threading.excepthook = _thread_hook
