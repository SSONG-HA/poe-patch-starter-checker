"""제미나이(Gemini) API 로 빌드 가이드 문서를 만든다.

- API 키는 사용자 폴더의 `config.json` 에만 저장한다(소스·git·릴리스에 넣지 않는다).
- 키는 화면으로 돌려주지 않는다(끝 4자리만 마스킹). 오류 문구에도 키·요청 URL 을 남기지 않는다.
- 생성 결과는 `ai-guides/` 에 캐시해 다음에 열 때 API 를 다시 부르지 않는다.
- 모델은 기본 `gemini-3.5-flash`, 404/503 이면 `gemini-flash-latest` →
  `gemini-3-flash-preview` 로 자동 폴백한다.
"""
from __future__ import annotations

import hashlib
import html
import json
import os
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from . import APP_NAME, __version__, datafiles, korean, startup

CONFIG_NAME = "config.json"
CACHE_DIRNAME = "ai-guides"
DEFAULT_MODEL = "gemini-3.5-flash"
FALLBACK_MODELS = ("gemini-flash-latest", "gemini-3-flash-preview")
MODEL_CHOICES = (DEFAULT_MODEL, *FALLBACK_MODELS)
API_ROOT = "https://generativelanguage.googleapis.com/v1beta/models"
REQUEST_TIMEOUT = 110
MAX_NOTES = 5000


class AIError(RuntimeError):
    """화면에 그대로 보여 줄 수 있는 오류(키·URL 미포함)."""

    def __init__(self, message: str, *, status: int = 400, model: str = ""):
        super().__init__(message)
        self.status = status
        self.model = model


class AIAuthError(AIError):
    pass


@dataclass
class Generation:
    content: str
    model: str
    created_at: str
    build_id: str
    season: str
    build_name: str = ""
    cached: bool = False
    warning: str = ""

    def as_dict(self) -> dict:
        return {
            "content": self.content,
            "model": self.model,
            "created_at": self.created_at,
            "build_id": self.build_id,
            "season": self.season,
            "build_name": self.build_name,
            "cached": self.cached,
            "warning": self.warning,
            "chars": len(self.content),
        }


# ---------------------------------------------------------------------------
# 설정
# ---------------------------------------------------------------------------

def config_path() -> Path:
    return startup.user_dir() / CONFIG_NAME


def cache_dir() -> Path:
    return startup.user_dir() / CACHE_DIRNAME


def _clean_key(value: str) -> str:
    return re.sub(r"\s+", "", value or "")


def mask_key(key: str) -> str:
    key = _clean_key(key)
    if not key:
        return ""
    if len(key) <= 8:
        return "*" * len(key)
    return f"{key[:4]}…{key[-4:]}"


def load_config() -> dict:
    """저장된 설정. 키는 내부용이며 화면에는 mask_key() 만 내보낸다."""
    path = config_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        data = {}
    key = _clean_key(str(data.get("gemini_api_key") or data.get("api_key") or ""))
    model = str(data.get("gemini_model") or data.get("model") or DEFAULT_MODEL)
    if model not in MODEL_CHOICES:
        model = DEFAULT_MODEL
    return {
        "api_key": key,
        "model": model,
        "updated_at": str(data.get("updated_at") or ""),
    }


def save_config(*, api_key: str | None = None, model: str | None = None) -> dict:
    current = load_config()
    key = current["api_key"] if api_key is None else _clean_key(api_key)
    chosen = current["model"] if model is None else str(model)
    if chosen not in MODEL_CHOICES:
        raise AIError("지원하지 않는 모델입니다.")
    if api_key is not None and api_key and not (20 <= len(key) <= 120):
        raise AIError("Gemini API 키 형식이 올바르지 않습니다.")
    payload = {
        "gemini_api_key": key,
        "gemini_model": chosen,
        "updated_at": datetime.now().isoformat(timespec="seconds"),
        "app_version": __version__,
    }
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    tmp.replace(path)
    return {"api_key": key, "model": chosen, "updated_at": payload["updated_at"]}


def public_settings() -> dict:
    cfg = load_config()
    return {
        "has_key": bool(cfg["api_key"]),
        "key_hint": mask_key(cfg["api_key"]),
        "model": cfg["model"],
        "models": list(MODEL_CHOICES),
        "default_model": DEFAULT_MODEL,
        "fallbacks": list(FALLBACK_MODELS),
        "updated_at": cfg["updated_at"],
        "config_path": str(config_path()),
    }


# ---------------------------------------------------------------------------
# API 호출
# ---------------------------------------------------------------------------

def _post(url: str, body: dict, timeout: int = REQUEST_TIMEOUT) -> dict:
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            payload = json.loads(exc.read().decode("utf-8", "replace"))
            detail = str((payload.get("error") or {}).get("message") or "")
        except Exception:  # noqa: BLE001
            detail = ""
        detail = detail.replace("\n", " ")[:300]
        raise _http_error(exc.code, detail) from None
    except (urllib.error.URLError, TimeoutError) as exc:
        raise AIError("제미나이 서버에 연결하지 못했습니다. 네트워크를 확인한 뒤 다시 시도해 주세요.",
                      status=502) from exc
    except json.JSONDecodeError as exc:
        raise AIError("제미나이 응답을 읽지 못했습니다.", status=502) from exc


def _http_error(code: int, detail: str) -> AIError:
    if code in (400, 401, 403):
        return AIAuthError("Gemini API 키가 거절되었습니다. 설정에서 키를 확인해 주세요.", status=401)
    if code == 404:
        return AIError("선택한 모델을 사용할 수 없습니다.", status=404)
    if code == 429:
        return AIError("제미나이 사용 한도에 걸렸습니다. 잠시 뒤 다시 시도해 주세요.", status=429)
    if code in (500, 502, 503, 504):
        return AIError("제미나이가 잠시 응답하지 않습니다(서버 혼잡).", status=503)
    hint = f" ({detail})" if detail else ""
    return AIError(f"제미나이 요청이 실패했습니다(HTTP {code}){hint}", status=502)


def _extract_text(payload: dict) -> str:
    candidates = payload.get("candidates") or []
    if not candidates:
        feedback = payload.get("promptFeedback") or {}
        if feedback.get("blockReason"):
            raise AIError("요청이 안전 정책으로 차단되었습니다. 빌드 정보를 조금 줄여 다시 시도해 주세요.")
        raise AIError("제미나이가 빈 응답을 보냈습니다. 다시 시도해 주세요.", status=502)
    first = candidates[0]
    parts = ((first.get("content") or {}).get("parts") or [])
    text = "".join(str(part.get("text") or "") for part in parts).strip()
    if not text:
        reason = str(first.get("finishReason") or "")
        if reason == "MAX_TOKENS":
            raise AIError("가이드가 길어 생성이 중단되었습니다. 다시 생성해 주세요.", status=502)
        raise AIError("제미나이 응답이 비어 있습니다. 다시 시도해 주세요.", status=502)
    return text


def _call_model(model: str, api_key: str, prompt: str, system: str) -> str:
    url = f"{API_ROOT}/{model}:generateContent?key={api_key}"
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.55,
            "topP": 0.95,
            "maxOutputTokens": 8192,
        },
    }
    return _extract_text(_post(url, body))


def available_models(api_key: str, *, timeout: int = 30) -> list[str]:
    """키로 실제 사용 가능한 모델 이름(연결 테스트·모델 확인용)."""
    url = f"{API_ROOT}?key={api_key}"
    try:
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        raise _http_error(exc.code, "") from None
    except Exception as exc:  # noqa: BLE001
        raise AIError("모델 목록을 가져오지 못했습니다.", status=502) from exc
    names = []
    for row in payload.get("models", []):
        name = str(row.get("name") or "")
        if name.startswith("models/"):
            name = name[len("models/"):]
        methods = row.get("supportedGenerationMethods") or []
        if name and (not methods or "generateContent" in methods):
            names.append(name)
    return names


def test_connection(api_key: str | None = None, model: str | None = None) -> dict:
    cfg = load_config()
    key = _clean_key(api_key) if api_key is not None else cfg["api_key"]
    chosen = model or cfg["model"]
    if not key:
        raise AIAuthError("먼저 Gemini API 키를 입력해 주세요.")
    if chosen not in MODEL_CHOICES:
        raise AIError("지원하지 않는 모델입니다.")
    started = time.monotonic()
    try:
        text = _call_model(chosen, key, "연결 테스트입니다. '연결됨'이라고만 답하세요.",
                           "너는 연결 확인용 비서다. 한 단어로 답한다.")
    except AIError as exc:
        # 404/503 뿐 아니라 모델별 무료 한도(429)도 다른 모델로 넘어가면 풀린다.
        if exc.status in (404, 429, 503):
            for alt in FALLBACK_MODELS:
                if alt == chosen:
                    continue
                try:
                    text = _call_model(alt, key, "연결 테스트입니다. '연결됨'이라고만 답하세요.",
                                       "너는 연결 확인용 비서다. 한 단어로 답한다.")
                    return {
                        "ok": True, "model": alt, "requested": chosen,
                        "seconds": round(time.monotonic() - started, 1),
                        "note": f"{chosen} 대신 {alt} 로 연결됐습니다.",
                    }
                except AIError:
                    continue
        raise
    return {"ok": True, "model": chosen, "seconds": round(time.monotonic() - started, 1), "note": text[:60]}


# ---------------------------------------------------------------------------
# 프롬프트
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = (
    "너는 패스 오브 엑자일(PoE) 빌드 가이드를 쓰는 한국어 전문가다. "
    "주어진 PoB 파싱 자료와 시즌 정보만 근거로, 한국 유저가 바로 따라 할 수 있는 자급자족형 가이드를 쓴다. "
    "확인되지 않은 PoB 링크·아이템 가격·수치를 지어내지 않는다. 모르면 '확인 필요'라고 적는다. "
    "게임 용어는 주어진 공식 한국어 표기를 쓰고, 괄호에 영문을 병기한다. "
    "답변은 머리말·인사 없이 마크다운 본문만 쓴다."
)

SECTION_SPEC = """다음 6개 절을 이 순서와 제목 그대로 쓴다.

## 1. 빌드 개요 · 장단점 · 예상 예산
## 2. 액트 1~10 구간별 레벨링 (젬 연결, 무기·저항 세팅, 전직 순서)
## 3. 초반 맵핑(화이트~레드맵) 전환 체크리스트
## 4. 코어템 우선순위 · 크래프팅 & 거래소 검색 팁
## 5. 고점(하이엔드) 전환 로드맵
## 6. 금지 맵 모드 & 자주 하는 실수

각 절은 실제 PoB 자료에 있는 스킬·장비·패시브를 근거로 구체적으로 쓴다. 예산은 디바인(d) 기준으로 범위를 주고
'리그 초 시세 기준 추정'임을 밝힌다. PoB에 없는 액트별 세부 젬이 필요하면 '일반적인 레벨링 관례'라고 표시한다.
표는 마크다운 표로, 체크리스트는 '- [ ]' 로 쓴다. 전체 분량은 1,800~3,200자 한국어."""


def _guide_lines(guide: Any) -> list[str]:
    lines: list[str] = []
    lines.append(f"- 이름: {guide.name}")
    lines.append(f"- 게임: {guide.game_label} / 클래스: {guide.class_name or '?'} / 전직: {guide.ascendancy or '?'}"
                 f" ({guide.ascendancy_ko or guide.ascendancy or '?'})")
    if guide.level:
        lines.append(f"- PoB 레벨: {guide.level} / 트리 버전: {guide.tree_version or '?'}")
    if guide.keystones:
        lines.append("- 키스톤: " + ", ".join(guide.keystones_ko or guide.keystones))
    if guide.stats:
        dps = guide.stats.get("FullDPS") or guide.stats.get("CombinedDPS") or guide.stats.get("TotalDPS")
        ehp = guide.stats.get("TotalEHP")
        life = guide.stats.get("Life")
        bits = []
        if dps:
            bits.append(f"표기 DPS {int(dps):,}")
        if ehp:
            bits.append(f"EHP {int(ehp):,}")
        if life:
            bits.append(f"생명력 {int(life):,}")
        if bits:
            lines.append("- PoB 수치: " + " · ".join(bits))
    if guide.origin:
        lines.append(f"- 출처: {guide.origin}" + (f" / {guide.source_url}" if guide.source_url else ""))
    if guide.note:
        lines.append(f"- 설명: {guide.note}")
    return lines


def _skill_lines(guide: Any, limit: int = 10) -> list[str]:
    out = []
    for index, skill_set in enumerate(guide.skill_sets[:limit]):
        title = getattr(skill_set, "title", "") or getattr(skill_set, "name", "") or f"세트 {index + 1}"
        out.append(f"  - [{title}]")
        for link in getattr(skill_set, "links", [])[:12]:
            gems = []
            for gem in getattr(link, "gems", []):
                name = gem.get("name") if isinstance(gem, dict) else getattr(gem, "name", "")
                ko = korean.translate_name(guide.game, name) if name else ""
                gems.append(f"{ko}({name})" if ko and ko != name else name)
            gems = [g for g in gems if g]
            if gems:
                out.append("    · " + " + ".join(gems))
    return out


def _item_lines(guide: Any, limit: int = 4) -> list[str]:
    out = []
    for index, item_set in enumerate(guide.item_sets[:limit]):
        title = getattr(item_set, "title", "") or getattr(item_set, "name", "") or f"장비 세트 {index + 1}"
        out.append(f"  - [{title}]")
        for item in getattr(item_set, "items", [])[:18]:
            slot = getattr(item, "slot", "") or (item.get("slot") if isinstance(item, dict) else "")
            name = getattr(item, "name", "") or (item.get("name") if isinstance(item, dict) else "")
            base = getattr(item, "base", "") or (item.get("base") if isinstance(item, dict) else "")
            ko = korean.translate_name(guide.game, name) if name else ""
            label = f"{ko}({name})" if ko and ko != name else (name or base)
            if label:
                out.append(f"    · {slot}: {label}")
    return out


def _glossary(guide: Any, limit: int = 80) -> list[str]:
    names: list[str] = []
    for skill_set in guide.skill_sets:
        for link in getattr(skill_set, "links", []):
            for gem in getattr(link, "gems", []):
                name = gem.get("name") if isinstance(gem, dict) else getattr(gem, "name", "")
                if name:
                    names.append(name)
    for item_set in guide.item_sets:
        for item in getattr(item_set, "items", []):
            name = getattr(item, "name", "") or (item.get("name") if isinstance(item, dict) else "")
            if name:
                names.append(name)
    names.extend(guide.keystones or [])
    pairs: dict[str, str] = {}
    for name in names:
        if name in pairs:
            continue
        ko = korean.translate_name(guide.game, name)
        if ko and ko != name:
            pairs[name] = ko
        if len(pairs) >= limit:
            break
    return [f"{ko} = {en}" for en, ko in pairs.items()]


def build_prompt(guide: Any, season: Any | None) -> str:
    parts: list[str] = []
    parts.append(f"# 빌드: {guide.name}")
    parts.append("\n## 시즌 맥락")
    if season is not None:
        parts.append(f"- 시즌: {season.label} ({season.league}) / 기간: {season.period}")
        if season.expansion:
            parts.append(f"- 확장팩: {season.expansion}")
        if season.summary:
            parts.append(f"- 리그 요약: {season.summary}")
        if season.meta:
            parts.append("- 당시 대표 메타: " + ", ".join(season.meta))
    parts.append("\n## PoB 파싱 자료")
    parts.extend(_guide_lines(guide))
    parts.append("\n## 스킬 세트")
    parts.extend(_skill_lines(guide) or ["  - (PoB에 스킬 세트가 없음)"])
    parts.append("\n## 장비 세트")
    parts.extend(_item_lines(guide) or ["  - (PoB에 장비 세트가 없음)"])
    glossary = _glossary(guide)
    if glossary:
        parts.append("\n## 공식 한국어 명칭(이 표기를 우선 사용)")
        parts.extend("  " + line for line in glossary[:60])
    if guide.notes:
        parts.append("\n## 제작자 PoB 메모(원문 일부)")
        parts.append(guide.notes[:MAX_NOTES])
    parts.append("\n" + SECTION_SPEC)
    text = "\n".join(parts)
    if len(text) > 26000:
        text = text[:26000] + "\n(자료가 길어 일부를 줄였습니다. 주어진 범위 안에서만 쓴다.)"
    return text


# ---------------------------------------------------------------------------
# 생성 · 캐시
# ---------------------------------------------------------------------------

def _cache_name(build_id: str, season: str) -> str:
    safe = re.sub(r"[^0-9A-Za-z가-힣._-]+", "-", f"{build_id}-{season}").strip("-")
    return f"{safe}.json"


def cache_path(build_id: str, season: str) -> Path:
    return cache_dir() / _cache_name(build_id, season)


def load_cached(build_id: str, season: str) -> Generation | None:
    try:
        data = json.loads(cache_path(build_id, season).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    content = str(data.get("content") or "")
    if not content:
        return None
    return Generation(
        content=content,
        model=str(data.get("model") or ""),
        created_at=str(data.get("created_at") or ""),
        build_id=str(data.get("build_id") or build_id),
        season=str(data.get("season") or season),
        build_name=str(data.get("build_name") or ""),
        cached=True,
    )


def _save_cache(generation: Generation, prompt_hash: str) -> None:
    path = cache_path(generation.build_id, generation.season)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "build_id": generation.build_id,
        "season": generation.season,
        "build_name": generation.build_name,
        "model": generation.model,
        "created_at": generation.created_at,
        "prompt_hash": prompt_hash,
        "app_version": __version__,
        "content": generation.content,
    }
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def clear_cached(build_id: str, season: str) -> bool:
    path = cache_path(build_id, season)
    try:
        path.unlink()
        return True
    except OSError:
        return False


def generate(guide: Any, season: Any | None, *, api_key: str | None = None, model: str | None = None,
             regenerate: bool = False) -> Generation:
    """가이드 하나로 AI 문서를 만든다. 캐시가 있으면 그대로 돌려준다."""
    build_id = str(getattr(guide, "build_id", "") or "")
    season_id = str(getattr(season, "id", "") if season is not None else "")
    if not build_id:
        raise AIError("빌드를 먼저 골라 주세요.")
    if not regenerate:
        cached = load_cached(build_id, season_id)
        if cached is not None:
            cached.build_name = getattr(guide, "name", "")
            return cached
    cfg = load_config()
    key = _clean_key(api_key) if api_key is not None else cfg["api_key"]
    if not key:
        raise AIAuthError("Gemini API 키가 설정되어 있지 않습니다. 오른쪽 위 설정에서 키를 저장해 주세요.")
    chosen = model or cfg["model"]
    if chosen not in MODEL_CHOICES:
        raise AIError("지원하지 않는 모델입니다.")
    prompt = build_prompt(guide, season)
    prompt_hash = hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:16]
    attempts = [chosen] + [m for m in FALLBACK_MODELS if m != chosen]
    last: AIError | None = None
    for attempt_index, model_name in enumerate(attempts):
        try:
            content = _call_model(model_name, key, prompt, SYSTEM_PROMPT)
            generation = Generation(
                content=content,
                model=model_name,
                created_at=datetime.now().isoformat(timespec="seconds"),
                build_id=build_id,
                season=season_id,
                build_name=getattr(guide, "name", ""),
                warning=(f"{chosen} 대신 {model_name} 로 생성했습니다." if model_name != chosen else ""),
            )
            _save_cache(generation, prompt_hash)
            return generation
        except AIAuthError:
            raise
        except AIError as exc:
            last = exc
            if exc.status in (404, 429, 503) and attempt_index < len(attempts) - 1:
                continue
            raise
    raise last or AIError("가이드를 생성하지 못했습니다.", status=502)


# ---------------------------------------------------------------------------
# 내보내기
# ---------------------------------------------------------------------------

def default_export_dir() -> Path:
    home = Path.home()
    downloads = home / "Downloads"
    return downloads if downloads.exists() else home


def safe_filename(text: str, limit: int = 60) -> str:
    cleaned = re.sub(r"[\\/:*?\"<>|\n\r\t]+", " ", text).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned[:limit].strip() or "가이드"


def export_markdown(generation: Generation, out_dir: Path | None = None) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    target = Path(out_dir or default_export_dir()) / f"PoE-AI가이드-{safe_filename(generation.build_name)}-{stamp}.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    header = (
        f"# {generation.build_name}\n\n"
        f"- 시즌: {generation.season}\n- 모델: {generation.model}\n"
        f"- 생성: {generation.created_at}\n- 프로그램: {APP_NAME} v{__version__}\n\n---\n\n"
    )
    target.write_text(header + generation.content + "\n", encoding="utf-8")
    return target


_INLINE_RE = re.compile(r"(\*\*.+?\*\*|`.+?`|\[[^\]]+\]\([^)]+\))")


def _inline(text: str) -> str:
    text = html.escape(text, quote=False)

    def repl(match: re.Match) -> str:
        token = match.group(0)
        if token.startswith("**") and token.endswith("**"):
            return f"<strong>{token[2:-2]}</strong>"
        if token.startswith("`") and token.endswith("`"):
            return f"<code>{token[1:-1]}</code>"
        link = re.match(r"\[([^\]]+)\]\(([^)]+)\)", token)
        if link:
            href = html.escape(link.group(2), quote=True)
            if href.startswith(("http://", "https://")):
                return f'<a href="{href}" target="_blank" rel="noopener">{link.group(1)}</a>'
            return link.group(1)
        return token

    return _INLINE_RE.sub(repl, text)


def markdown_to_html(markdown: str) -> str:
    """가이드 본문용 최소 마크다운 변환(제목·목록·표·인용·구분선)."""
    lines = markdown.replace("\r\n", "\n").split("\n")
    out: list[str] = []
    list_open = ""
    in_table = False
    para: list[str] = []
    in_code = False

    def flush_para() -> None:
        nonlocal para
        if para:
            out.append("<p>" + "<br>".join(_inline(x) for x in para) + "</p>")
            para = []

    def close_list() -> None:
        nonlocal list_open
        if list_open:
            out.append(f"</{list_open}>")
            list_open = ""

    def close_table() -> None:
        nonlocal in_table
        if in_table:
            out.append("</tbody></table>")
            in_table = False

    for line_index, raw in enumerate(lines):
        line = raw.rstrip()
        if line.startswith("```"):
            flush_para(); close_list(); close_table()
            out.append("<pre><code>" if not in_code else "</code></pre>")
            in_code = not in_code
            continue
        if in_code:
            out.append(html.escape(line, quote=False))
            continue
        if not line.strip():
            flush_para()
            following = next((x for x in lines[line_index + 1:] if x.strip()), "")
            if list_open and re.match(r"^\s*(?:[-*]|\d+[.)])\s+", following):
                continue  # 목록 사이 빈 줄은 목록을 끊지 않는다(제미나이 출력이 항목마다 빈 줄을 넣는다)
            close_list(); close_table()
            continue
        heading = re.match(r"^(#{1,4})\s+(.*)$", line)
        if heading:
            flush_para(); close_list(); close_table()
            level = len(heading.group(1))
            out.append(f"<h{level}>{_inline(heading.group(2).strip())}</h{level}>")
            continue
        if re.match(r"^\s*([-*_])\1{2,}\s*$", line):
            flush_para(); close_list(); close_table()
            out.append("<hr>")
            continue
        if line.startswith(">"):
            flush_para(); close_list(); close_table()
            out.append(f"<blockquote>{_inline(line.lstrip('> ').strip())}</blockquote>")
            continue
        if line.strip().startswith("|") and line.strip().endswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                continue
            flush_para(); close_list()
            if not in_table:
                out.append("<table><thead><tr>" + "".join(f"<th>{_inline(c)}</th>" for c in cells)
                           + "</tr></thead><tbody>")
                in_table = True
            else:
                out.append("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in cells) + "</tr>")
            continue
        close_table()
        check = re.match(r"^\s*[-*]\s+\[([ xX])\]\s+(.*)$", line)
        if check:
            flush_para()
            if list_open != "ul":
                close_list(); out.append('<ul class="check">'); list_open = "ul"
            mark = "☑" if check.group(1).lower() == "x" else "☐"
            out.append(f"<li><span class=\"box\">{mark}</span>{_inline(check.group(2))}</li>")
            continue
        bullet = re.match(r"^(\s*)[-*]\s+(.*)$", line)
        ordered = re.match(r"^(\s*)\d+[.)]\s+(.*)$", line)
        if bullet or ordered:
            flush_para()
            want = "ol" if ordered else "ul"
            if list_open != want:
                close_list(); out.append(f"<{want}>"); list_open = want
            text = (bullet or ordered).group(2)
            out.append(f"<li>{_inline(text)}</li>")
            continue
        para.append(line.strip())
    flush_para(); close_list(); close_table()
    return "\n".join(out)


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
:root {{ --bg:#0c0d10; --panel:#14161b; --panel2:#191c22; --gold:#d8b46a; --gold-soft:#b9954f;
  --text:#e8e4dc; --muted:#9b968c; --line:rgba(216,180,106,.22); }}
* {{ box-sizing:border-box; }}
body {{ margin:0; background:radial-gradient(1200px 600px at 20% -10%, #1d1a14, transparent), var(--bg);
  color:var(--text); font-family:"Malgun Gothic","Apple SD Gothic Neo","Noto Sans KR",sans-serif; line-height:1.75; }}
.wrap {{ max-width:900px; margin:0 auto; padding:48px 28px 80px; }}
.hero {{ border:1px solid var(--line); border-radius:16px; padding:26px 28px;
  background:linear-gradient(160deg, rgba(216,180,106,.12), rgba(20,22,27,.6) 45%); }}
.kicker {{ color:var(--gold); letter-spacing:.18em; font-size:11px; text-transform:uppercase; }}
h1 {{ font-size:30px; margin:8px 0 10px; color:#f3ead7; }}
.meta {{ color:var(--muted); font-size:12.5px; display:flex; flex-wrap:wrap; gap:6px 18px; }}
.meta b {{ color:var(--gold-soft); font-weight:600; }}
article {{ margin-top:26px; background:var(--panel); border:1px solid rgba(255,255,255,.05);
  border-radius:16px; padding:12px 30px 30px; }}
article h2 {{ color:var(--gold); font-size:20px; margin:30px 0 10px; padding-bottom:8px;
  border-bottom:1px solid var(--line); }}
article h3 {{ color:#ecd9ad; font-size:16px; margin:22px 0 8px; }}
article h4 {{ color:#e0cfa9; font-size:14px; margin:18px 0 6px; }}
p {{ margin:9px 0; }}
ul,ol {{ margin:8px 0 12px; padding-left:22px; }}
li {{ margin:4px 0; }}
ul.check {{ list-style:none; padding-left:2px; }}
ul.check li {{ display:flex; gap:8px; }}
.box {{ color:var(--gold); }}
strong {{ color:#f2e6cb; }}
code {{ background:#0a0b0e; border:1px solid rgba(216,180,106,.18); color:#e7cf9d;
  padding:1px 5px; border-radius:5px; font-size:.92em; }}
pre {{ background:#0a0b0e; border:1px solid rgba(216,180,106,.18); border-radius:10px;
  padding:14px; overflow:auto; }}
table {{ width:100%; border-collapse:collapse; margin:12px 0; font-size:13.5px; }}
th {{ background:rgba(216,180,106,.12); color:#f0dcaa; text-align:left; }}
th,td {{ border:1px solid rgba(255,255,255,.08); padding:8px 10px; vertical-align:top; }}
tr:nth-child(even) td {{ background:rgba(255,255,255,.02); }}
blockquote {{ margin:12px 0; padding:8px 14px; border-left:3px solid var(--gold-soft);
  background:rgba(216,180,106,.06); color:#d8d2c6; }}
a {{ color:var(--gold); text-decoration:none; border-bottom:1px dotted var(--gold-soft); }}
hr {{ border:0; border-top:1px solid var(--line); margin:26px 0; }}
footer {{ margin-top:26px; color:var(--muted); font-size:11.5px; text-align:center; }}
@media print {{ body {{ background:#fff; color:#111; }} article,.hero {{ border-color:#ccc; background:#fff; }}
  article h2,h1,.kicker {{ color:#7a5d1f; }} }}
</style></head>
<body><div class="wrap">
<div class="hero">
  <div class="kicker">{app} · AI 가이드</div>
  <h1>{name}</h1>
  <div class="meta"><span><b>시즌</b> {season}</span><span><b>모델</b> {model}</span>
  <span><b>생성</b> {created}</span></div>
</div>
<article>{body}</article>
<footer>{app} v{version} · PoB 파싱 자료와 시즌 정보를 바탕으로 제미나이가 생성한 문서입니다.</footer>
</div></body></html>"""


def render_html(generation: Generation) -> str:
    return HTML_TEMPLATE.format(
        title=html.escape(f"{generation.build_name} · AI 가이드"),
        app=html.escape(APP_NAME),
        name=html.escape(generation.build_name or "빌드 가이드"),
        season=html.escape(generation.season or ""),
        model=html.escape(generation.model or ""),
        created=html.escape(generation.created_at or ""),
        version=__version__,
        body=markdown_to_html(generation.content),
    )


def export_html(generation: Generation, out_dir: Path | None = None) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    target = Path(out_dir or default_export_dir()) / f"PoE-AI가이드-{safe_filename(generation.build_name)}-{stamp}.html"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render_html(generation), encoding="utf-8")
    return target
