"""Google Drive 연동 — 생성한 AI 가이드를 **Google Docs 문서로** 만든다.

설계 원칙
  · OAuth 클라이언트 ID/Secret 과 토큰은 **사용자 폴더에만** 둔다. 소스·git·`.exe` 에는 절대 넣지 않는다.
  · 외부 라이브러리 없이 표준 라이브러리(`urllib`, `http.server`)만 쓴다 — Windows `.exe` 빌드를
    가볍게 유지하고, requirements 를 늘리지 않기 위해서다.
  · 데스크톱 앱용 OAuth 클라이언트의 **loopback 흐름**(127.0.0.1 임의 포트) + PKCE(S256) 를 쓴다.
  · 시크릿·토큰·인증 코드는 화면·오류 문구·로그로 내보내지 않는다. 오류는 한국어 한 줄로만 돌려준다.
  · 업로드 권한은 `drive.file` 만 받는다 — 이 앱이 만든 파일만 만질 수 있다.

파일
  `%APPDATA%\\PoE-Patch-Starter-Checker\\google_client.json`  (리눅스 `~/.poe-patch-starter-checker/google_client.json`)
  `%APPDATA%\\PoE-Patch-Starter-Checker\\google_token.json`
"""
from __future__ import annotations

import base64
import hashlib
import html
import json
import os
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable

from . import startup

CLIENT_NAME = "google_client.json"
TOKEN_NAME = "google_token.json"
AUTH_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
REVOKE_ENDPOINT = "https://oauth2.googleapis.com/revoke"
USERINFO_ENDPOINT = "https://www.googleapis.com/oauth2/v3/userinfo"
DRIVE_FILES = "https://www.googleapis.com/drive/v3/files"
UPLOAD_FILES = "https://www.googleapis.com/upload/drive/v3/files"
SCOPES = (
    "https://www.googleapis.com/auth/drive.file",
    "https://www.googleapis.com/auth/userinfo.email",
)
DOCS_MIME = "application/vnd.google-apps.document"
FOLDER_MIME = "application/vnd.google-apps.folder"
REQUEST_TIMEOUT = 60
CONNECT_TIMEOUT = 180
_CONNECT_LOCK = threading.Lock()

HELP_STEPS = (
    "① https://console.cloud.google.com 접속 → 새 프로젝트 만들기(이름은 아무거나).",
    "② 왼쪽 메뉴 「API 및 서비스」 → 「라이브러리」 → 'Google Drive API' 검색 → 사용 설정.",
    "③ 「API 및 서비스」 → 「OAuth 동의 화면」 → 외부 → 앱 이름·지원 이메일 입력 → 「테스트 사용자」에 본인 Gmail 추가.",
    "④ 「사용자 인증 정보」 → 「사용자 인증 정보 만들기」 → 「OAuth 클라이언트 ID」 → 애플리케이션 유형 「데스크톱 앱」.",
    "⑤ 만들어진 클라이언트의 「JSON 다운로드」 → 아래 「client_secret.json 불러오기」로 그 파일을 고른다.",
)


class DriveError(RuntimeError):
    """화면에 그대로 보여 줄 수 있는 오류(토큰·시크릿 미포함)."""

    def __init__(self, message: str, *, status: int = 400, needs_auth: bool = False):
        super().__init__(message)
        self.status = status
        self.needs_auth = needs_auth


# ---------------------------------------------------------------------------
# 경로 · 저장
# ---------------------------------------------------------------------------

def client_path() -> Path:
    return startup.user_dir() / CLIENT_NAME


def token_path() -> Path:
    return startup.user_dir() / TOKEN_NAME


def _read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_private(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    tmp.replace(path)


def _clean(value: Any) -> str:
    return re.sub(r"\s+", "", str(value or ""))


def mask_client(client_id: str) -> str:
    cid = _clean(client_id)
    if not cid:
        return ""
    if "@" in cid:
        head, _, tail = cid.partition("@")
        return f"{head[:2]}…@{tail}"
    if len(cid) <= 24:
        return cid
    return f"{cid[:14]}…{cid[-18:]}"


# ---------------------------------------------------------------------------
# OAuth 클라이언트 설정
# ---------------------------------------------------------------------------

def load_client() -> dict:
    data = _read_json(client_path())
    client_id = _clean(data.get("client_id"))
    secret = _clean(data.get("client_secret"))
    return {
        "client_id": client_id,
        "client_secret": secret,
        "project_id": str(data.get("project_id") or ""),
        "saved_at": str(data.get("saved_at") or ""),
        "configured": bool(client_id and secret),
    }


def _extract_client(payload: dict) -> tuple[str, str, str]:
    """client_secret.json(웹/설치형) 또는 직접 입력 → (id, secret, project)."""
    block = payload.get("installed") or payload.get("web") or payload
    if not isinstance(block, dict):
        raise DriveError("client_secret.json 형식이 올바르지 않습니다.")
    client_id = _clean(block.get("client_id") or payload.get("client_id"))
    secret = _clean(block.get("client_secret") or payload.get("client_secret"))
    project = str(block.get("project_id") or payload.get("project_id") or "")
    return client_id, secret, project


def _validate_client(client_id: str, secret: str) -> None:
    if not client_id:
        raise DriveError("OAuth 클라이언트 ID가 비어 있습니다.")
    if not client_id.endswith(".apps.googleusercontent.com"):
        raise DriveError("OAuth 클라이언트 ID는 '….apps.googleusercontent.com' 으로 끝나야 합니다.")
    if len(secret) < 8:
        raise DriveError("OAuth 클라이언트 보안 비밀번호가 비어 있거나 너무 짧습니다.")


def save_client(*, text: str = "", client_id: str = "", client_secret: str = "") -> dict:
    """client_secret.json 내용(붙여넣기/파일) 또는 ID·Secret 직접 입력을 저장한다."""
    if (text or "").strip():
        try:
            payload = json.loads(text)
        except json.JSONDecodeError as exc:
            raise DriveError("JSON 파일을 읽지 못했습니다. client_secret.json 파일을 그대로 선택해 주세요.") from exc
        if not isinstance(payload, dict):
            raise DriveError("JSON 형식이 올바르지 않습니다.")
        client_id, client_secret, project = _extract_client(payload)
    else:
        project = ""
    client_id, client_secret = _clean(client_id), _clean(client_secret)
    _validate_client(client_id, client_secret)
    _write_private(client_path(), {
        "client_id": client_id,
        "client_secret": client_secret,
        "project_id": project,
        "saved_at": datetime.now().isoformat(timespec="seconds"),
    })
    return status()


def clear_client() -> bool:
    try:
        client_path().unlink()
        return True
    except OSError:
        return False


# ---------------------------------------------------------------------------
# 토큰
# ---------------------------------------------------------------------------

def load_token() -> dict:
    data = _read_json(token_path())
    return {
        "access_token": str(data.get("access_token") or ""),
        "refresh_token": str(data.get("refresh_token") or ""),
        "expiry": str(data.get("expiry") or ""),
        "email": str(data.get("email") or ""),
        "scope": str(data.get("scope") or ""),
        "folder_id": str(data.get("folder_id") or ""),
        "folder_name": str(data.get("folder_name") or ""),
        "saved_at": str(data.get("saved_at") or ""),
    }


def save_token(token: dict) -> None:
    payload = dict(token)
    payload["saved_at"] = datetime.now().isoformat(timespec="seconds")
    _write_private(token_path(), payload)


def clear_token(*, revoke: bool = True) -> bool:
    token = load_token()
    if revoke and token.get("refresh_token"):
        try:
            _request(
                REVOKE_ENDPOINT,
                data=urllib.parse.urlencode({"token": token["refresh_token"]}).encode(),
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
        except DriveError:
            pass
    for path in (token_path(), token_path().with_suffix(".json.tmp")):
        try:
            path.unlink()
        except OSError:
            continue
    return True


def _expired(token: dict) -> bool:
    raw = token.get("expiry") or ""
    if not raw:
        return True
    try:
        when = datetime.fromisoformat(raw)
    except ValueError:
        return True
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return when <= datetime.now(timezone.utc) + timedelta(seconds=60)


def status() -> dict:
    client = load_client()
    token = load_token()
    return {
        "configured": client["configured"],
        "connected": bool(token.get("refresh_token") or token.get("access_token")),
        "email": token.get("email", ""),
        "client_hint": mask_client(client["client_id"]),
        "client_path": str(client_path()),
        "token_path": str(token_path()),
        "folder": token.get("folder_name", ""),
        "scopes": list(SCOPES),
        "help": list(HELP_STEPS),
    }


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------

def _request(url: str, *, data: bytes | None = None, headers: dict | None = None,
             method: str | None = None, timeout: int = REQUEST_TIMEOUT) -> tuple[int, bytes]:
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return int(getattr(response, "status", 200)), response.read()
    except urllib.error.HTTPError as exc:
        try:
            body = exc.read()
        except OSError:
            body = b""
        return int(exc.code), body
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise DriveError("Google 서버에 연결하지 못했습니다. 네트워크를 확인한 뒤 다시 시도해 주세요.",
                         status=502) from exc


def _google_error(status_code: int, body: bytes, fallback: str) -> DriveError:
    detail = ""
    try:
        payload = json.loads(body.decode("utf-8", "replace"))
        detail = str((payload.get("error") or {}).get("message") or payload.get("error_description") or "")
    except (json.JSONDecodeError, AttributeError):
        detail = ""
    detail = re.sub(r"\s+", " ", detail)[:200]
    if status_code in (401, 403):
        return DriveError(
            fallback or "Google 인증이 만료되었습니다. 설정에서 Google 계정을 다시 연결해 주세요.",
            status=401, needs_auth=True,
        )
    if status_code == 429:
        return DriveError("Google 요청 한도에 걸렸습니다. 잠시 뒤 다시 시도해 주세요.", status=429)
    hint = f" ({detail})" if detail else ""
    return DriveError(f"{fallback or 'Google 요청이 실패했습니다'} (HTTP {status_code}){hint}", status=502)


# ---------------------------------------------------------------------------
# OAuth (loopback + PKCE)
# ---------------------------------------------------------------------------

def _pkce_pair() -> tuple[str, str]:
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(48)).decode().rstrip("=")
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).decode().rstrip("=")
    return verifier, challenge


def authorize_url(client_id: str, redirect_uri: str, *, state: str, challenge: str) -> str:
    query = urllib.parse.urlencode({
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
    })
    return f"{AUTH_ENDPOINT}?{query}"


def exchange_code(*, code: str, redirect_uri: str, client_id: str, client_secret: str,
                  verifier: str) -> dict:
    body = urllib.parse.urlencode({
        "code": code,
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
        "code_verifier": verifier,
    }).encode()
    code_status, raw = _request(TOKEN_ENDPOINT, data=body,
                                headers={"Content-Type": "application/x-www-form-urlencoded"})
    if code_status != 200:
        raise _google_error(code_status, raw, "Google 승인 코드를 토큰으로 바꾸지 못했습니다")
    try:
        payload = json.loads(raw.decode("utf-8", "replace"))
    except json.JSONDecodeError as exc:
        raise DriveError("Google 토큰 응답을 읽지 못했습니다.", status=502) from exc
    return _token_payload(payload)


def _token_payload(payload: dict) -> dict:
    expires_in = int(payload.get("expires_in") or 3600)
    return {
        "access_token": str(payload.get("access_token") or ""),
        "refresh_token": str(payload.get("refresh_token") or ""),
        "expiry": (datetime.now(timezone.utc) + timedelta(seconds=expires_in)).isoformat(timespec="seconds"),
        "scope": str(payload.get("scope") or ""),
    }


def refresh_access_token(token: dict | None = None) -> dict:
    token = token or load_token()
    client = load_client()
    if not token.get("refresh_token"):
        raise DriveError("Google 계정이 연결되어 있지 않습니다. 설정에서 「Google 계정 연결」을 눌러 주세요.",
                         status=401, needs_auth=True)
    if not client["configured"]:
        raise DriveError("OAuth 클라이언트 정보가 없습니다. client_secret.json 을 다시 불러와 주세요.",
                         status=401, needs_auth=True)
    body = urllib.parse.urlencode({
        "client_id": client["client_id"],
        "client_secret": client["client_secret"],
        "refresh_token": token["refresh_token"],
        "grant_type": "refresh_token",
    }).encode()
    code_status, raw = _request(TOKEN_ENDPOINT, data=body,
                                headers={"Content-Type": "application/x-www-form-urlencoded"})
    if code_status != 200:
        raise _google_error(code_status, raw, "Google 인증을 갱신하지 못했습니다")
    fresh = _token_payload(json.loads(raw.decode("utf-8", "replace")))
    token.update({k: v for k, v in fresh.items() if k != "refresh_token" or v})
    save_token(token)
    return token


def access_token() -> str:
    token = load_token()
    if not token.get("access_token") and not token.get("refresh_token"):
        raise DriveError("Google 계정이 연결되어 있지 않습니다.", status=401, needs_auth=True)
    if _expired(token) or not token.get("access_token"):
        token = refresh_access_token(token)
    return token["access_token"]


def fetch_email(access: str) -> str:
    try:
        code_status, raw = _request(USERINFO_ENDPOINT, headers={"Authorization": f"Bearer {access}"})
    except DriveError:
        return ""
    if code_status != 200:
        return ""
    try:
        return str(json.loads(raw.decode("utf-8", "replace")).get("email") or "")
    except json.JSONDecodeError:
        return ""


class _CallbackHandler(BaseHTTPRequestHandler):
    server_version = "PoE-Starter-Checker-OAuth"
    result: dict = {}

    def log_message(self, fmt, *args):  # pragma: no cover - 조용히
        return

    def do_GET(self):  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path not in ("/oauth2callback", "/"):
            self._page(404, "알 수 없는 주소입니다.")
            return
        query = {key: values[-1] for key, values in urllib.parse.parse_qs(parsed.query).items()}
        self.result.update(query)
        if query.get("error"):
            self._page(400, "Google 승인이 취소되었습니다. 창을 닫고 앱에서 다시 시도해 주세요.")
        elif query.get("code"):
            self._page(200, "Google 계정 연결이 완료되었습니다. 이 창을 닫고 앱으로 돌아가세요.")
        else:
            self._page(400, "승인 코드가 없습니다. 앱에서 다시 시도해 주세요.")

    def _page(self, code: int, message: str) -> None:
        body = (
            "<!DOCTYPE html><html lang='ko'><head><meta charset='utf-8'><title>Google 연결</title></head>"
            "<body style='font-family:sans-serif;background:#0c0d10;color:#e8e4dc;padding:48px'>"
            f"<h2 style='color:#d8b46a'>{html.escape(message)}</h2>"
            "<p>이 창은 자동으로 닫아도 됩니다.</p></body></html>"
        ).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass


def connect(*, timeout: float = CONNECT_TIMEOUT, open_browser: Callable[[str], bool] | None = None) -> dict:
    """브라우저 승인 → loopback 콜백 → 토큰 저장. 완료된 연결 상태를 돌려준다."""
    if not _CONNECT_LOCK.acquire(blocking=False):
        raise DriveError("Google 연결이 이미 진행 중입니다. 브라우저 창에서 승인을 마쳐 주세요.", status=409)
    try:
        return _connect_locked(timeout=timeout, open_browser=open_browser)
    finally:
        _CONNECT_LOCK.release()


def _connect_locked(*, timeout: float, open_browser: Callable[[str], bool] | None) -> dict:
    client = load_client()
    if not client["configured"]:
        raise DriveError("먼저 client_secret.json 을 불러오거나 클라이언트 ID·보안 비밀번호를 저장해 주세요.")
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _CallbackHandler)
    port = httpd.server_address[1]
    redirect_uri = f"http://127.0.0.1:{port}/oauth2callback"
    state = secrets.token_urlsafe(24)
    verifier, challenge = _pkce_pair()
    _CallbackHandler.result = {}
    url = authorize_url(client["client_id"], redirect_uri, state=state, challenge=challenge)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    opener = open_browser or (lambda link: webbrowser.open(link, new=2))
    try:
        try:
            opener(url)
        except Exception as exc:  # noqa: BLE001 - 브라우저를 못 열어도 주소는 안내한다
            raise DriveError("브라우저를 열지 못했습니다. 아래 주소를 직접 열어 승인해 주세요: " + url,
                             status=502) from exc
        deadline = time.monotonic() + max(5.0, float(timeout))
        while time.monotonic() < deadline:
            if _CallbackHandler.result:
                break
            time.sleep(0.2)
        result = dict(_CallbackHandler.result)
    finally:
        try:
            httpd.shutdown()
        finally:
            httpd.server_close()
            thread.join(timeout=3)
    if not result:
        raise DriveError("브라우저 승인을 기다리다 시간이 초과되었습니다. 다시 시도해 주세요.", status=408)
    if result.get("error"):
        raise DriveError("Google 승인이 취소되었습니다. 다시 시도해 주세요.")
    if result.get("state") != state:
        raise DriveError("승인 응답의 보안 값이 맞지 않습니다. 다시 시도해 주세요.")
    code = result.get("code") or ""
    if not code:
        raise DriveError("승인 코드를 받지 못했습니다. 다시 시도해 주세요.")
    fresh = exchange_code(code=code, redirect_uri=redirect_uri, client_id=client["client_id"],
                          client_secret=client["client_secret"], verifier=verifier)
    fresh["email"] = fetch_email(fresh.get("access_token") or "")
    save_token(fresh)
    return status()


# ---------------------------------------------------------------------------
# Drive API
# ---------------------------------------------------------------------------

def _auth_headers(access: str, extra: dict | None = None) -> dict:
    headers = {"Authorization": f"Bearer {access}"}
    headers.update(extra or {})
    return headers


def _escape_query(value: str) -> str:
    return value.replace("\\", "\\\\").replace("'", "\\'")


def find_or_create_folder(name: str, *, access: str | None = None) -> dict:
    """드라이브 폴더를 이름으로 찾고, 없으면 만든다(내 드라이브 루트)."""
    folder = (name or "").strip()
    if not folder:
        raise DriveError("폴더 이름을 입력해 주세요.")
    access = access or access_token()
    query = (
        f"mimeType='{FOLDER_MIME}' and name='{_escape_query(folder)}' "
        "and 'root' in parents and trashed=false"
    )
    params = urllib.parse.urlencode({"q": query, "fields": "files(id,name,webViewLink)",
                                     "pageSize": "10", "supportsAllDrives": "true"})
    code_status, raw = _request(f"{DRIVE_FILES}?{params}", headers=_auth_headers(access))
    if code_status != 200:
        raise _google_error(code_status, raw, "드라이브 폴더를 찾지 못했습니다")
    try:
        rows = (json.loads(raw.decode("utf-8", "replace")).get("files") or [])
    except json.JSONDecodeError:
        rows = []
    if rows:
        return {"id": rows[0].get("id", ""), "name": rows[0].get("name", folder), "created": False}
    body = json.dumps({"name": folder, "mimeType": FOLDER_MIME}, ensure_ascii=False).encode("utf-8")
    code_status, raw = _request(
        f"{DRIVE_FILES}?fields=id,name,webViewLink",
        data=body, headers=_auth_headers(access, {"Content-Type": "application/json; charset=UTF-8"}),
        method="POST",
    )
    if code_status not in (200, 201):
        raise _google_error(code_status, raw, "드라이브 폴더를 만들지 못했습니다")
    created = json.loads(raw.decode("utf-8", "replace"))
    return {"id": created.get("id", ""), "name": created.get("name", folder), "created": True}


def multipart_body(metadata: dict, content: str, boundary: str) -> bytes:
    head = (
        f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n"
        + json.dumps(metadata, ensure_ascii=False)
        + f"\r\n--{boundary}\r\nContent-Type: text/html; charset=UTF-8\r\n\r\n"
    ).encode("utf-8")
    tail = f"\r\n--{boundary}--\r\n".encode("utf-8")
    return head + content.encode("utf-8") + tail


def upload_html(title: str, html_text: str, *, folder_name: str = "", folder_id: str = "",
                access: str | None = None) -> dict:
    """HTML 을 Google Docs 문서로 변환해 업로드하고 webViewLink 를 돌려준다."""
    name = (title or "").strip() or "PoE AI 가이드"
    if not (html_text or "").strip():
        raise DriveError("업로드할 가이드 내용이 비어 있습니다.")
    access = access or access_token()
    parent = (folder_id or "").strip()
    if folder_name.strip():
        found = find_or_create_folder(folder_name, access=access)
        parent = found["id"]
    metadata: dict[str, Any] = {"name": name, "mimeType": DOCS_MIME}
    if parent:
        metadata["parents"] = [parent]
    boundary = "poe-guide-" + secrets.token_hex(12)
    payload = multipart_body(metadata, html_text, boundary)
    params = urllib.parse.urlencode({"uploadType": "multipart", "fields": "id,name,webViewLink",
                                     "supportsAllDrives": "true"})
    code_status, raw = _request(
        f"{UPLOAD_FILES}?{params}", data=payload,
        headers=_auth_headers(access, {"Content-Type": f"multipart/related; boundary={boundary}"}),
        method="POST", timeout=120,
    )
    if code_status in (401, 403):
        # 토큰이 방금 만료됐을 수 있다 — 한 번만 갱신하고 재시도한다.
        token = refresh_access_token()
        access = token.get("access_token", "")
        code_status, raw = _request(
            f"{UPLOAD_FILES}?{params}", data=payload,
            headers=_auth_headers(access, {"Content-Type": f"multipart/related; boundary={boundary}"}),
            method="POST", timeout=120,
        )
    if code_status not in (200, 201):
        raise _google_error(code_status, raw, "Google Docs 문서를 만들지 못했습니다")
    try:
        created = json.loads(raw.decode("utf-8", "replace"))
    except json.JSONDecodeError as exc:
        raise DriveError("Google 응답을 읽지 못했습니다.", status=502) from exc
    link = str(created.get("webViewLink") or "")
    if not link:
        doc_id = str(created.get("id") or "")
        link = f"https://docs.google.com/document/d/{doc_id}/edit" if doc_id else ""
    token = load_token()
    token["folder_name"] = folder_name.strip()
    token["folder_id"] = parent
    save_token(token)
    return {
        "id": str(created.get("id") or ""),
        "name": str(created.get("name") or name),
        "link": link,
        "folder": folder_name.strip(),
    }
