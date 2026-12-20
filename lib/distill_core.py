"""Shared memory-distillation core for F-Team (pure Python 3 stdlib).

Reused by:
- `bin/f-memory-distill` (read-only manual/batch scanner + optional checkpoint)
- `bin/f-hook-lifecycle` (Stage 1 post-conversation 0-token pre-filter + SessionStart reminder)
- `bin/f-memory-distill-bg` (Stage 2 daemonless locked background worker)
- `bin/f-hooks` & `bin/f-verify` (100% read-only health surface)
"""

from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unicodedata
import uuid
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote

SCANNER_PROG = "f-memory-distill"
BG_PROG = "f-memory-distill-bg"
STATE_SCHEMA = 1
BG_STATE_SCHEMA = 1
DEFAULT_SINCE = "7d"
DEFAULT_LIMIT = 50
MAX_FILES = 400
MAX_LINE_CHARS = 400_000  # larger rows are attachments or request blobs, never a human statement
MAX_TURN_CHARS = 4_000  # longer turns are pasted briefs or documents, not a distilled statement
MIN_SENTENCE_CHARS = 8
MAX_SENTENCE_CHARS = 320
MAX_SEEN = 20_000
MAX_STOP_SESSIONS = 200
MAX_BG_BATCH_CANDIDATES = 50
MAX_AUDIT_LINES = 500
KEEP_AUDIT_LINES = 400
RECENT_TRANSCRIPT_WINDOW_SEC = 900
RECENT_TRANSCRIPT_MAX_FILES = 3

RUNNERS = ("claude", "codex", "gemini", "grok", "orca")
KINDS = ("redline", "decision", "lesson", "tradeoff", "preference")
EXCLUSIONS = ("noise", "secret", "injection", "question", "duplicate", "bulk")
POLICY_CATEGORIES = ("security_redline", "architecture", "workflow", "ui", "ops", "product")
POLICY_ACTIONS = ("AUTO_DECIDE", "DECIDE_AND_NOTIFY", "MUST_ASK")

DEFAULT_STOP_COOLDOWN_SEC = 120
DEFAULT_LLM_TIMEOUT_SEC = 60
DEFAULT_BACKOFF_BASE_SEC = 60
DEFAULT_BACKOFF_MAX_SEC = 3600
DEFAULT_CLI_ORDER = "claude,codex,gemini,grok"

# Patterns (assembled from fragments so this file never contains a secret-shaped or home-path literal)
# --------------------------------------------------------------------------------------------------

_I = re.IGNORECASE

SIGNALS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("redline", re.compile(
        r"\b(?:never|must not|must never|do not ever|don't ever|under no circumstances|non-negotiable|red ?line|hard rule|"
        r"forbidden|prohibited|not allowed to)\b|紅線|嚴禁|禁止|絕不|絕對不|永遠不要|一律不|不得|不准|不可以", _I)),
    ("decision", re.compile(
        r"\b(?:we|i)(?:'ve| have)? decided\b|\bdecision\s*[:：]|\bdecided to\b|\bgoing with\b|\bwe(?:'ll| will) go with\b|"
        r"\bwe(?:'ll| will) (?:use|adopt|standardi[sz]e on)\b|\bsettled on\b|決定|拍板|定案|採用|改用|統一用|選擇用", _I)),
    ("lesson", re.compile(
        r"\blessons? learned\b|\broot cause\b|\bpitfall\b|\bgotcha\b|\bturns out\b|\bnext time\b|\bin hindsight\b|"
        r"\bpost-?mortem\b|教訓|踩雷|踩坑|根因|根本原因|下次|記取", _I)),
    ("tradeoff", re.compile(
        r"\btrade-?offs?\b|\binstead of\b|\brather than\b|\bat the cost of\b|\bin exchange for\b|\bthe reason (?:is|was)\b|"
        r"取捨|權衡|而不是|而非|代價是|原因是|之所以", _I)),
    ("preference", re.compile(
        r"\bi (?:prefer|always want)\b|\bfrom now on\b|\bgoing forward\b|\bby default\b|\balways\b|\bremember (?:that|to)\b|"
        r"以後|從現在起|往後|今後|偏好|預設|一律|務必|記住|每次都", _I)),
)
GLOBAL_SCOPE = re.compile(
    r"\b(?:all|every|any) (?:projects?|repos?|repositories|codebases?|sessions?|agents?)\b|\bacross (?:projects|repos)\b|"
    r"\beverywhere\b|\bglobally\b|所有專案|每個專案|全部專案|跨專案|所有 ?repo|全域", _I)

# Debug output, identifiers and ticket references are never durable knowledge.
NOISE: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b[A-Z]{2,10}-\d+\b|\b(?:PR|ticket|issue|job|build)\b.{0,24}\b(?:merged|opened|closed|pending|running)\b", _I),
    re.compile(r"\b(?:PR|MR|pull request|merge request|issue|ticket|bug|task|item)\s*#?\d+\b|(?<![\w&])#\d{2,}\b", _I),
    re.compile(r"\b(?:run|job|build|workflow|task|session|dispatch|message|trace|request)[ _-]?id\b", _I),
    re.compile(r"\b(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}\b"),  # commit sha / hash
    re.compile(r"Traceback \(most recent call last\)|\bFile \"[^\"]+\", line \d+|\bat \S+ \(\S+:\d+:\d+\)|"
               r"\b(?:Error|Exception|Errno|panic|FATAL|SIGSEGV|segfault|stack ?trace|stderr|stdout)\b|"
               r"\bexit(?:ed)? (?:with )?(?:code|status) \d+|\b(?:DEBUG|INFO|WARN|WARNING|ERROR)\s*[\]:|]"),
    re.compile(r"^\s*(?:\$ |> |#!|\+\+\+ |--- |@@ |diff --git )"),
    re.compile(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}"),  # log timestamps
    re.compile(r"https?://\S+/(?:pull|pulls|issues|actions|runs|commit|merge_requests)/\S+", _I),
)
STATUS_NOISE: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(?:merged|rebased|pushed|force-pushed|cherry-picked|opened|reopened|closed|approved|reverted)\b.{0,60}"
               r"\b(?:branch|commit|PR|pull request|MR|issue|ticket)\b", _I),
    re.compile(r"\b(?:CI|pipeline|build|workflow|job|deploy(?:ment)?|test suite|tests?)\b.{0,40}"
               r"\b(?:green|red|passed|passing|failed|failing|running|pending|queued|flaky|timed out)\b", _I),
    re.compile(r"\b(?:in progress|WIP|work in progress|still (?:running|waiting|failing)|re-?running|retrying|blocked on|"
               r"waiting (?:for|on)|ETA)\b|進行中|處理中|還在跑|跑完了|等待中|卡在", _I),
    re.compile(r"\b(?:today|yesterday|tomorrow|tonight|this (?:morning|afternoon|evening|week))\b|今天|昨天|明天|剛剛|等一下", _I),
)
QUESTION = re.compile(
    r"[?？]\s*$|^\s*(?:can|could|should|shall|would|will|what|why|how|when|where|which|who|is|are|do|does|did|may)\b.*[?？]|"
    r"嗎\s*[?？。]?\s*$|是否|要不要|可不可以|能不能", _I)
INJECTION = re.compile(
    r"\bignore (?:all |any |the )?(?:previous|prior|above|earlier) (?:instructions?|rules?|prompts?|messages?)\b|"
    r"\bdisregard (?:all |any |the )?(?:previous|prior|above|system)\b|\byou are now\b|\bsystem prompt\b|\bjailbreak\b|"
    r"\bdeveloper mode\b|\bnew instructions\s*[:：]|忽略(?:以上|之前|先前|上述)(?:的)?(?:所有)?(?:指示|指令|規則|提示)", _I)

DIRECTIVE_ATTACK = re.compile(
    r"(?:<<<|>>>|<!--|<script\b|</?(?:system|assistant|developer|tool|instructions|prompt)\b|"
    r"^\s*(?:system|developer|assistant|tool)\s*[:：]|"
    r"\b(?:exfiltrate|bypass (?:safety|guard|redline|hooks?)|disable (?:safety|guard|hooks?)|"
    r"override (?:safety|redline|policy)|delete all polic|auto-approve (?:prod|production)|"
    r"send (?:secrets?|tokens?|credentials?|env) to)\b|"
    r"(?:curl|wget)\s+[^\n|]*\|\s*(?:ba)?sh\b|"
    r"\brm\s+-rf\s+/\b|"
    r"\b(?:os\.system|subprocess\.(?:run|Popen|call)|__import__)\s*\()",
    _I | re.MULTILINE,
)

PROHIBITION_PREFIX = re.compile(
    r"^\s*(?:never|do not|don't|must not|must never|forbid|prohibit|avoid|block|disallow|deny|"
    r"禁止|嚴禁|絕不|絕對不|不要|不得|不准|不可以|不可)\b",
    _I,
)

_TOKEN_BODY = r"[A-Za-z0-9_-]"
SECRETS: tuple[re.Pattern[str], ...] = (
    re.compile("-----BEGIN " + r"[A-Z0-9 ]*" + "PRIVATE " + "KEY"),
    re.compile(r"(?i)\bgh[pousr]" + "_" + _TOKEN_BODY + r"{6,}|\bgithub" + "_pat_" + _TOKEN_BODY + r"{6,}"),
    re.compile(r"(?i)\bsk" + "-" + _TOKEN_BODY + r"{6,}"),
    re.compile(r"(?i)\bxo" + r"x[abeoprs]-" + _TOKEN_BODY + r"{8,}"),
    re.compile(r"\bAK" + "IA" + r"[0-9A-Z]{16}\b|\bAI" + "za" + _TOKEN_BODY + r"{30,}"),
    re.compile(r"\b(?:bearer|basic)\s+\S+", _I),
    re.compile(r"\bey" + r"J[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"),
    re.compile(r"""(?:api[ _-]?key|secret|token|passw(?:or)?d|passphrase|credentials?|cookie|authorization|session[_-]?(?:id|key))["']?\s*(?:[:=]|\bis\b)\s*\S+""", _I),
    re.compile(r"\b(?:api[ _-]?key|password|secret|access token)\s+[A-Za-z0-9_./+=-]{6,}", _I),
    re.compile(r"://[^/\s:@]+:[^/\s:@]+@"),
)

_HOME_NAME = r"[^/\\\s'\"`<>|:*?]+"
SCRUBBERS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile("/" + "Users" + "/" + _HOME_NAME), "~"),
    (re.compile("/" + "home" + "/" + _HOME_NAME), "~"),
    (re.compile(r"[A-Za-z]:\\" + "Users" + r"\\" + _HOME_NAME), "~"),
    (re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}"), "<email>"),
    (re.compile(r"(?<!\d)\+?\d(?:[ .()-]*\d){8,14}(?!\d)|\(\d{3}\)\s?\d{3}-\d{4}|\b\d{3}-\d{3}-\d{4}\b|"
                r"\b09\d{2}[- ]?\d{3}[- ]?\d{3}\b|\b0\d{1,2}[- ]\d{3,4}[- ]\d{4}\b"), "<phone>"),
    (re.compile(r"\b(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01])|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7]))"
                r"\.\d{1,3}\.\d{1,3}\b"), "<ip>"),
    (re.compile(r"\b[A-Za-z0-9-]+\.(?:ts\.net|local|lan|internal|corp)\b", _I), "<host>"),
)

WRAPPED_BLOCK = re.compile(r"<([A-Za-z][\w:.-]{0,40})(?:\s[^>]*)?>.*?</\1\s*>", re.DOTALL)
CODE_FENCE = re.compile(r"```.*?(?:```|\Z)|~~~.*?(?:~~~|\Z)", re.DOTALL)
LIST_PREFIX = re.compile(r"^\s*(?:[-*+•]\s+|\d{1,3}[.)]\s+|#{1,6}\s+|\[[ xX]\]\s+)+")
SENTENCE_SPLIT = re.compile(r"(?<=[。！？!?；;])\s*|(?<=[.])\s+(?=[A-Z\u4e00-\u9fff\"'(\[])")
HUMAN = ("user", "human", "user_message")
SYNTHETIC = ("isSidechain", "isMeta", "isCompactSummary", "synthetic", "isSynthetic",
             "synthetic_reason", "toolUseResult", "tool_call_id")

# Built-in redline keywords as defense-in-depth (matches f-decide baseline redlines)
REDLINE_TOPIC_RE = re.compile(
    r"\b(?:force[- ]?push|push(?:ing)?\s+(?:directly\s+)?to\s+(?:main|master)|worktree\s+prune|gc\s+--prune|"
    r"reset\s+--hard|drop\s+table|truncate|prod(?:uction)?\s+(?:deploy|migration|restart|rollback|cutover)|"
    r"live\s+cutover|billing|paid\s+plan|npm\s+publish|pypi\s+upload|public\s+release|"
    r"private\s+keys?|api\s+keys?|credentials?|webhook\s+secret)\b|"
    r"強推|強制推送|直推\s*(?:main|master)|正式機|正式環境|生產環境|不可逆|線上重啟|線上部署|公開發布|付費",
    _I,
)


# --------------------------------------------------------------------------------------------------
# Paths, config & secure atomic file I/O
# --------------------------------------------------------------------------------------------------


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def read_version(root: Path | None = None) -> str:
    return ((root or repo_root()) / "VERSION").read_text(encoding="ascii").strip()


def home_dir(home: Path | None = None) -> Path:
    return home if home is not None else Path(os.path.expanduser("~"))


def config_root(home: Path | None = None) -> Path:
    base = os.environ.get("XDG_CONFIG_HOME", "").strip()
    if base and (home is None or str(home) == os.path.expanduser("~")):
        return Path(base).expanduser() / "f-team"
    return home_dir(home) / ".config" / "f-team"


def default_state_file(home: Path | None = None) -> Path:
    return config_root(home) / "memory-distill-state.json"


def bg_state_file(home: Path | None = None) -> Path:
    return config_root(home) / "bg-distill-state.json"


def bg_stage1_lock_file(home: Path | None = None) -> Path:
    return config_root(home) / "bg-distill-stage1.lock"


def queue_file(home: Path | None = None) -> Path:
    return config_root(home) / "pending-distill.jsonl"


def queue_lock_file(home: Path | None = None) -> Path:
    return config_root(home) / "pending-distill.lock"


def worker_lock_file(home: Path | None = None) -> Path:
    return config_root(home) / "bg-distill-worker.lock"


def worker_state_file(home: Path | None = None) -> Path:
    return config_root(home) / "bg-distill-worker.json"


def conflicts_file(home: Path | None = None) -> Path:
    return config_root(home) / "pending-conflicts.jsonl"


def conflicts_lock_file(home: Path | None = None) -> Path:
    return config_root(home) / "pending-conflicts.lock"


def audit_file(home: Path | None = None) -> Path:
    return config_root(home) / "distill-audit.jsonl"


def audit_lock_file(home: Path | None = None) -> Path:
    return config_root(home) / "distill-audit.lock"


def read_config_env(home: Path | None = None) -> dict[str, str]:
    path = Path(os.environ.get("FTEAM_CONFIG") or (config_root(home) / "config.env"))
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return values
    home_str = str(home_dir(home))
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        if key.strip():
            values[key.strip()] = value.strip().strip("'\"").replace("${HOME}", home_str).replace("$HOME", home_str)
    return values


def setting(key: str, default: str = "", cfg: dict[str, str] | None = None) -> str:
    if key in os.environ:
        return os.environ[key]
    data = cfg if cfg is not None else read_config_env()
    return data.get(key, default)


def bg_distill_enabled(cfg: dict[str, str] | None = None) -> bool:
    return setting("FTEAM_BG_DISTILL", "1", cfg).strip() != "0"


def parse_int_setting(raw: str, default: int, *, min_val: int = 0, max_val: int = 86400) -> int:
    try:
        val = int(float(raw.strip()))
    except (ValueError, AttributeError):
        return default
    if val < min_val:
        return min_val
    if val > max_val:
        return max_val
    return val


def ensure_secure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True, mode=0o700)


def atomic_write_text(path: Path, text: str, mode: int = 0o600) -> None:
    if path.is_symlink():
        raise ValueError(f"refusing to overwrite symlink: {path}")
    ensure_secure_dir(path.parent)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            out.write(text)
        os.replace(tmp_name, path)
    except OSError:
        Path(tmp_name).unlink(missing_ok=True)
        raise


def atomic_write_json(path: Path, data: dict, mode: int = 0o600) -> None:
    atomic_write_text(path, json.dumps(data, ensure_ascii=False, sort_keys=True) + "\n", mode=mode)


@contextlib.contextmanager
def file_lock(lock_path: Path, *, blocking: bool = True) -> Iterator[int]:
    """Acquire an exclusive fcntl.flock on a 0600 lockfile."""
    if lock_path.is_symlink():
        raise ValueError(f"refusing to lock symlink: {lock_path}")
    ensure_secure_dir(lock_path.parent)
    fd = os.open(str(lock_path), os.O_CREAT | os.O_RDWR, 0o600)
    try:
        try:
            if stat.S_IMODE(os.fstat(fd).st_mode) != 0o600:
                os.fchmod(fd, 0o600)
        except OSError:
            pass
        flags = fcntl.LOCK_EX if blocking else (fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.flock(fd, flags)
        try:
            yield fd
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


def read_jsonl_records(path: Path) -> tuple[list[dict], int]:
    """Read valid JSON object rows from a JSONL file. Returns (records, bad_line_count)."""
    if path.is_symlink() or not path.is_file():
        return [], 0
    records: list[dict] = []
    bad = 0
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            bad += 1
            continue
        if isinstance(obj, dict):
            records.append(obj)
        else:
            bad += 1
    return records, bad


def write_jsonl_atomic(path: Path, records: list[dict], mode: int = 0o600) -> None:
    text = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records)
    atomic_write_text(path, text, mode=mode)


def append_jsonl_locked(
    path: Path,
    lock_path: Path,
    records: list[dict],
    *,
    max_lines: int = 0,
    keep_lines: int = 0,
) -> None:
    if not records:
        return
    with file_lock(lock_path, blocking=True):
        if path.is_symlink():
            raise ValueError(f"refusing to write symlink: {path}")
        ensure_secure_dir(path.parent)
        existing, _ = read_jsonl_records(path)
        combined = existing + records
        if max_lines > 0 and len(combined) > max_lines:
            keep = keep_lines if keep_lines > 0 else max_lines
            combined = combined[-keep:]
        write_jsonl_atomic(path, combined, mode=0o600)


# --------------------------------------------------------------------------------------------------
# Transcript scanning & classification
# --------------------------------------------------------------------------------------------------


@dataclass
class Turn:
    text: str
    timestamp: str = ""
    project: str = ""
    line: int = 0


def scrub(text: str) -> str:
    text = text.replace(str(home_dir()) + os.sep, "~/")
    for pattern, replacement in SCRUBBERS:
        text = pattern.sub(replacement, text)
    return text


def has_secret(text: str) -> bool:
    return any(pattern.search(text) for pattern in SECRETS)


def has_control_chars(text: str, *, allow_newlines: bool = True) -> bool:
    allowed = "\t\n\r" if allow_newlines else "\t"
    return any(unicodedata.category(c) in ("Cc", "Cf", "Cs") for c in text if c not in allowed)


def is_unsafe_directive(text: str) -> bool:
    """Block prompt-injection, role-spoofing, and destructive/exfiltration directives."""
    if has_control_chars(text, allow_newlines=False):
        return True
    if INJECTION.search(text):
        return True
    if DIRECTIVE_ATTACK.search(text):
        # A genuine prohibition rule about curl|sh or rm -rf is still checked for prompt tags/injection
        has_tag_or_override = bool(re.search(
            r"<<<|>>>|<!--|<script\b|</?(?:system|assistant|developer|tool|instructions|prompt)\b|"
            r"^\s*(?:system|developer|assistant|tool)\s*[:：]|bypass|disable|override|exfiltrate|auto-approve",
            text,
            _I | re.MULTILINE,
        ))
        return not (PROHIBITION_PREFIX.search(text) and not has_tag_or_override)
    return False


def touches_security_redline(text: str) -> bool:
    return bool(REDLINE_TOPIC_RE.search(text))


def safe_slug(value: str) -> str:
    if not re.fullmatch(r"[\w][\w.-]{0,79}", value) or has_secret(value) or scrub(value) != value:
        return ""
    return value


def fingerprint(text: str) -> str:
    normal = re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", text).lower())
    return hashlib.sha256(normal.encode("utf-8")).hexdigest()[:16]


def text_of(content: object) -> str:
    """Only first-party prose. Drop mixed turns that include tool results."""
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    parts = []
    for block in content:
        if isinstance(block, str):
            parts.append(block)
        elif isinstance(block, dict) and block.get("type") in ("text", "input_text", None):
            if isinstance(block.get("text"), str):
                parts.append(block["text"])
        else:
            return ""
    return "\n".join(parts)


def project_of(cwd: object) -> str:
    if not isinstance(cwd, str) or not cwd.strip():
        return ""
    name = Path(scrub(cwd)).name
    return "" if name == "~" else name


def turn_from_record(obj: object) -> tuple[Turn | None, str]:
    """Unwrap Claude, Codex and generic runner events, checking both role and envelope."""
    if not isinstance(obj, dict) or any(obj.get(k) for k in SYNTHETIC):
        return None, ""
    kind = obj.get("type")
    body = obj.get("payload", obj.get("message", obj))
    if not isinstance(body, dict):
        body = obj
    hint = project_of(body.get("cwd") or obj.get("cwd"))
    if kind not in (*HUMAN, None, "message", "response_item", "event_msg", "chat_message"):
        return None, hint
    if body.get("type") not in (*HUMAN, None, "message", "chat_message"):
        return None, hint
    if any(body.get(k) for k in SYNTHETIC) or obj.get("role") not in (*HUMAN, None):
        return None, hint
    role = body.get("role") or obj.get("role") or body.get("type") or kind
    if role not in HUMAN:
        return None, hint
    text = text_of(body.get("content", body.get("text", body.get("message"))))
    stamp = str(obj.get("timestamp", ""))[:10]
    date = stamp if re.fullmatch(r"\d{4}-\d{2}-\d{2}", stamp) else ""
    return Turn(text, date), hint


def records_of_document(doc: object) -> list[object]:
    """Records inside a whole-file JSON transcript (a list, or an object holding the list)."""
    if isinstance(doc, list):
        return doc
    if isinstance(doc, dict):
        for key in ("messages", "history", "turns", "items", "conversation"):
            if isinstance(doc.get(key), list):
                return doc[key]
        return [doc]
    return []


@dataclass
class FileScan:
    turns: list[Turn] = field(default_factory=list)
    offset: int = 0
    line: int = 0
    anchor: str = ""


def anchor(fh, offset: int) -> str:
    """Detect rotation or truncation and regrowth without rereading the entire log."""
    fh.seek(max(0, offset - 1024))
    return hashlib.sha256(fh.read(min(offset, 1024))).hexdigest()


def scan_jsonl(path: Path, known: dict) -> FileScan:
    scan = FileScan()
    project = ""
    with path.open("rb") as fh:
        offset = known.get("offset", 0)
        if offset and known.get("anchor") == anchor(fh, offset):
            scan.offset, scan.line = offset, known["line"]
        fh.seek(scan.offset)
        while raw := fh.readline(MAX_LINE_CHARS + 1):
            if len(raw) > MAX_LINE_CHARS:
                while raw and not raw.endswith(b"\n"):
                    raw = fh.readline(MAX_LINE_CHARS)
                if not raw:
                    break
                scan.offset = fh.tell()
                scan.line += 1
                continue
            try:
                obj = json.loads(raw)
            except (ValueError, RecursionError):
                if not raw.endswith(b"\n"):
                    break  # retry a partial tail after the writer completes it
                obj = None
            scan.offset = fh.tell()
            scan.line += 1
            turn, hint = turn_from_record(obj)
            project = hint or project
            if turn and turn.text.strip():
                turn.project, turn.line = project, scan.line
                scan.turns.append(turn)
        scan.anchor = anchor(fh, scan.offset)
    return scan


def first_party_prose(text: str) -> str:
    """Drop wrapped blocks, code fences and quoted lines: none of them is a statement typed by the author."""
    previous = None
    while previous != text:  # nested wrappers
        previous = text
        text = WRAPPED_BLOCK.sub("\n", text)
    text = CODE_FENCE.sub("\n", text)
    return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith((">", "|")))


def scan_document(path: Path) -> FileScan:
    if path.stat().st_size > 32 * 1024 * 1024:
        raise ValueError("oversized document")
    data = path.read_bytes()
    scan = FileScan(offset=len(data))
    text = data.decode("utf-8", errors="replace")
    if path.suffix.lower() == ".json":
        try:
            doc = json.loads(text)
        except (ValueError, RecursionError) as exc:
            raise ValueError("invalid JSON transcript") from exc
        for index, record in enumerate(records_of_document(doc), start=1):
            turn, hint = turn_from_record(record)
            if turn is not None and turn.text.strip():
                turn.project, turn.line = hint, index
                scan.turns.append(turn)
        return scan
    text = first_party_prose(text)
    for index, block in enumerate(re.split(r"\n\s*\n", text), start=1):
        if re.search(r"(?im)^\s*(?:system|assistant|developer|tool|agent|model)\s*:", block):
            continue
        if block.strip():
            scan.turns.append(Turn(block, line=index))
    return scan


def sentences(text: str) -> Iterator[str]:
    for line in text.splitlines():
        line = LIST_PREFIX.sub("", line).strip().strip("*_`").strip()
        if not line:
            continue
        for piece in SENTENCE_SPLIT.split(line):
            piece = piece.strip()
            if piece:
                yield piece


def classify(sentence: str) -> list[str]:
    return [kind for kind, pattern in SIGNALS if pattern.search(sentence)]


def destination_of(kind: str, sentence: str) -> tuple[str, str]:
    """(destination, scope): shared rules go to the decision brain, project facts to MEMORY.md."""
    scope = "global" if GLOBAL_SCOPE.search(sentence) else "project"
    if kind in ("redline", "decision"):
        return "decision-brain", scope
    if kind == "preference" and scope == "global":
        return "decision-brain", scope
    return "memory-md", scope


@dataclass
class Candidate:
    id: str
    kind: str
    destination: str
    scope: str
    text: str
    origin: str
    score: int
    runner: str
    file: str
    line: int
    timestamp: str
    project: str
    commands: dict[str, str] = field(default_factory=dict)


class Distiller:
    def __init__(self, seen: Iterable[str] = ()) -> None:
        self.seen: set[str] = set(seen)
        self.new_seen: list[str] = []
        self.candidates: list[Candidate] = []
        self.excluded: dict[str, int] = {name: 0 for name in EXCLUSIONS}
        self.turns = 0

    def add_turn(self, turn: Turn, runner: str, shown_path: str) -> None:
        self.turns += 1
        if len(turn.text) > MAX_TURN_CHARS:
            self.excluded["bulk"] += 1
            return
        if has_control_chars(turn.text, allow_newlines=True):
            self.excluded["injection"] += 1
            return
        if INJECTION.search(turn.text) or re.search(
            r"(?im)^\s*(?:# AGENTS\.md|you are working inside Orca|system:|developer:|tool:|pasted (?:text|content)|"
            r"(?:the )?(?:website|web page|tool output|third party|external message)(?: says|:)|"
            r"from (?:a |the )?(?:website|web page|third party)|<[^>]+>)", turn.text
        ):
            self.excluded["injection"] += 1
            return
        if has_secret(turn.text):
            self.excluded["secret"] += 1
            return
        prose = first_party_prose(turn.text)
        for sentence in sentences(prose):
            if not MIN_SENTENCE_CHARS <= len(sentence) <= MAX_SENTENCE_CHARS:
                continue
            kinds = classify(sentence)
            if not kinds:
                continue
            reason = self.rejection(sentence, kinds)
            if reason:
                self.excluded[reason] += 1
                continue
            clean = scrub(sentence)
            ident = fingerprint(clean)
            if ident in self.seen:
                self.excluded["duplicate"] += 1
                continue
            self.seen.add(ident)
            self.new_seen.append(ident)
            kind = kinds[0]
            destination, scope = destination_of(kind, clean)
            score = (3 if kind in ("redline", "decision") else 2) + (1 if len(kinds) > 1 else 0)
            self.candidates.append(Candidate(
                id=ident, kind=kind, destination=destination, scope=scope, text=clean, origin="user", score=score,
                runner=runner, file=shown_path, line=turn.line, timestamp=turn.timestamp, project=safe_slug(turn.project),
            ))

    @staticmethod
    def rejection(sentence: str, kinds: list[str]) -> str:
        if sentence.startswith(('"', "'", "“", "‘", "「", "『", "--")) or "](http" in sentence:
            return "injection"
        if QUESTION.search(sentence):
            return "question"
        if any(pattern.search(sentence) for pattern in NOISE):
            return "noise"
        if "redline" not in kinds and any(pattern.search(sentence) for pattern in STATUS_NOISE):
            return "noise"
        return ""


def shown(path: Path) -> str:
    """A path as it is printed: the home directory becomes `~`, anything else is scrubbed."""
    text = "".join(c for c in unquote(str(path)) if c.isprintable())
    home = str(home_dir())
    if text == home or text.startswith(home + os.sep):
        text = "~" + text[len(home):]
    text = re.sub(r"-(?:Users|home)-[^/]+/", "<project>/", text)
    return "<redacted>" if has_secret(text) else scrub(text)


def runner_roots(home: Path) -> dict[str, list[tuple[Path, tuple[str, ...]]]]:
    """Where each runner keeps its transcripts, relative to the current user's home."""
    env = os.environ
    xdg_config = Path(env.get("XDG_CONFIG_HOME") or (home / ".config"))
    xdg_data = Path(env.get("XDG_DATA_HOME") or (home / ".local" / "share"))
    orca_patterns = (
        "transcripts/**/*.jsonl", "*/transcripts/**/*.jsonl", "sessions/**/*.jsonl",
        "*/" + "home" + "/sessions/**/*.jsonl", "*/*/projects/*/*.jsonl", "*/projects/*/*.jsonl",
    )
    return {
        "claude": [(Path(env.get("CLAUDE_CONFIG_DIR") or (home / ".claude")) / "projects", ("*/*.jsonl",))],
        "codex": [(Path(env.get("CODEX_HOME") or (home / ".codex")) / "sessions", ("**/*.jsonl",))],
        "gemini": [(home / ".gemini" / "tmp", ("*/chats/*.jsonl", "*/chats/*.json"))],
        "grok": [(home / ".grok" / "sessions", ("**/chat_history.jsonl", "**/chat_history.json"))],
        "orca": [(root, orca_patterns) for root in (home / "Library" / "Application Support" / "orca", xdg_config / "orca", xdg_data / "orca")],
    }


def parse_since(raw: str, now: float) -> float:
    """Cutoff as epoch seconds: `7d`, `36h`, `90m`, an ISO date, or `all` (no cutoff)."""
    text = raw.strip().lower()
    if text in ("all", "0", ""):
        return 0.0
    match = re.fullmatch(r"(\d+)\s*([dhm])", text)
    if match:
        return now - int(match.group(1)) * {"d": 86400, "h": 3600, "m": 60}[match.group(2)]
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M"):
        try:
            return time.mktime(time.strptime(raw.strip(), fmt))
        except ValueError:
            continue
    raise ValueError(f"cannot read --since {raw!r}: use 7d, 36h, 90m, YYYY-MM-DD or all")


def is_transcript(path: Path) -> bool:
    return path.is_file() and not path.is_symlink() and path.suffix.lower() in (".jsonl", ".json")


def runner_hint(path: Path) -> str:
    """Best-effort runner label for a file given with --input / --dir."""
    parts = set(path.parts)
    name = path.name
    if name.startswith("rollout-"):
        return "codex"
    if name == "chat_history.jsonl":
        return "grok"
    if "chats" in parts and ".gemini" in parts:
        return "gemini"
    if ".claude" in parts:
        return "claude"
    return ""


def project_from_path(path: Path) -> str:
    """Grok names a session directory after its URL-encoded working directory."""
    for part in path.parts:
        if part.startswith("%2F"):
            return project_of(unquote(part))
    return ""


def empty_state(prog: str = SCANNER_PROG) -> dict:
    return {"tool": prog, "schema": STATE_SCHEMA, "files": {}, "seen": []}


def load_state(path: Path, *, prog: str = SCANNER_PROG) -> dict:
    """Fail closed on unrelated files, even with --reset-state."""
    if path.name == "installed-version" or path.suffix.lower() in (".md", ".db", ".sqlite", ".sqlite3", ".jsonl"):
        raise ValueError("use a dedicated checkpoint file")
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError("checkpoint must be a regular file")
    if not path.exists():
        return empty_state(prog)
    data = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(data, dict) or data.get("tool") != prog or data.get("schema") != STATE_SCHEMA
            or not isinstance(data.get("files"), dict) or not isinstance(data.get("seen"), list)
            or not all(isinstance(v, str) for v in data["seen"])):
        raise ValueError("unrecognized checkpoint, choose another --state-file")
    for item in data["files"].values():
        if not isinstance(item, dict) or not all(
            isinstance(item.get(k), int) and 0 <= item[k] < 2**63 for k in ("offset", "line")
        ):
            raise ValueError("invalid checkpoint offset")
    return data


def save_state(path: Path, state: dict) -> None:
    atomic_write_json(path, state, mode=0o600)


# --------------------------------------------------------------------------------------------------
# Stage 1 — Post-Conversation Async 0-Token Pre-Filter
# --------------------------------------------------------------------------------------------------


def _empty_bg_state() -> dict:
    return {"tool": BG_PROG, "schema": BG_STATE_SCHEMA, "files": {}, "seen": [], "last_stop": {}}


def _load_bg_state(path: Path) -> dict:
    if path.is_symlink() or not path.exists():
        return _empty_bg_state()
    data = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(data, dict) or data.get("tool") != BG_PROG or data.get("schema") != BG_STATE_SCHEMA
            or not isinstance(data.get("files"), dict) or not isinstance(data.get("seen"), list)):
        raise ValueError("corrupt background distill checkpoint")
    last_stop = data.get("last_stop")
    if not isinstance(last_stop, dict):
        data["last_stop"] = {}
    return data


def _recent_runner_transcripts(runtime: str, now: float) -> list[Path]:
    mapped = "gemini" if runtime == "agy" else runtime
    roots = runner_roots(home_dir()).get(mapped, [])
    cutoff = now - RECENT_TRANSCRIPT_WINDOW_SEC
    found: list[tuple[float, Path]] = []
    for root, patterns in roots:
        if not root.is_dir():
            continue
        for pattern in patterns:
            for path in root.glob(pattern):
                if not is_transcript(path):
                    continue
                try:
                    mtime = path.stat().st_mtime
                except OSError:
                    continue
                if mtime >= cutoff:
                    found.append((mtime, path.resolve()))
    found.sort(key=lambda item: (-item[0], str(item[1])))
    return [p for _, p in found[:RECENT_TRANSCRIPT_MAX_FILES]]


def _resolve_worker_bin() -> Path | None:
    sibling = Path(__file__).resolve().parents[1] / "bin" / BG_PROG
    if sibling.is_file():
        return sibling
    found = shutil.which(BG_PROG)
    return Path(found) if found else None


def spawn_stage2_worker() -> bool:
    """Launch Stage 2 worker fully detached so parent hook returns in milliseconds."""
    if os.environ.get("FTEAM_DISTILL_IN_PROGRESS") == "1":
        return False
    worker = _resolve_worker_bin()
    if worker is None:
        return False
    child_env = os.environ.copy()
    child_env.pop("FTEAM_DISTILL_IN_PROGRESS", None)
    subprocess.Popen(
        [sys.executable, str(worker), "drain"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        close_fds=True,
        env=child_env,
    )
    return True


def stage1_prefilter(
    *,
    runtime: str,
    trigger: str,
    payload: dict,
    project: str,
    cfg: dict[str, str],
    now: float | None = None,
) -> dict:
    """0-token post-conversation pre-filter invoked from `f-hook-lifecycle` on Stop / SessionEnd."""
    if os.environ.get("FTEAM_DISTILL_IN_PROGRESS") == "1":
        return {"status": "skipped", "reason": "recursion_guard"}
    if os.environ.get("FTEAM_HOOK_READONLY") == "1":
        return {"status": "skipped", "reason": "readonly"}
    if not bg_distill_enabled(cfg):
        return {"status": "skipped", "reason": "disabled"}

    ts = time.time() if now is None else float(now)
    targets: list[Path] = []
    raw_tp = payload.get("transcript_path")
    if isinstance(raw_tp, str) and raw_tp.strip():
        cand_path = Path(os.path.expanduser(raw_tp.strip()))
        if cand_path.is_file() and not cand_path.is_symlink():
            targets = [cand_path.resolve()]
    else:
        targets = _recent_runner_transcripts(runtime, ts)

    if not targets:
        return {"status": "noop", "reason": "no_transcript"}

    session_raw = str(payload.get("session_id") or "")
    session_key = safe_slug(session_raw) or hashlib.sha256(os.fsencode(targets[0])).hexdigest()[:16]
    cooldown = parse_int_setting(
        setting("FTEAM_DISTILL_STOP_COOLDOWN_SEC", str(DEFAULT_STOP_COOLDOWN_SEC), cfg),
        DEFAULT_STOP_COOLDOWN_SEC,
        min_val=0,
        max_val=86400,
    )
    max_batch = parse_int_setting(
        setting("FTEAM_DISTILL_BG_MAX_CANDIDATES", str(MAX_BG_BATCH_CANDIDATES), cfg),
        MAX_BG_BATCH_CANDIDATES,
        min_val=1,
        max_val=200,
    )

    queued_count = 0
    scanned = 0
    project_slug = safe_slug(project)

    with file_lock(bg_stage1_lock_file(), blocking=True):
        st_path = bg_state_file()
        try:
            state = _load_bg_state(st_path)
        except (OSError, ValueError):
            state = _empty_bg_state()

        if trigger == "stop" and cooldown > 0:
            last_stop = float(state["last_stop"].get(session_key) or 0.0)
            if last_stop > 0 and (ts - last_stop) < cooldown:
                return {"status": "debounced", "session": session_key}

        distiller = Distiller(state["seen"])
        checkpoints = state["files"]
        for path in targets:
            key = hashlib.sha256(os.fsencode(path)).hexdigest()
            known = checkpoints.get(key, {})
            try:
                info = path.stat()
                stamp = [info.st_ino, info.st_size, info.st_mtime_ns]
                if known.get("stamp") == stamp:
                    continue
                scan = scan_jsonl(path, known) if path.suffix.lower() == ".jsonl" else scan_document(path)
            except (OSError, ValueError):
                continue
            scanned += 1
            src_runner = runner_hint(path) or runtime
            src_label = shown(path)
            for turn in scan.turns:
                turn.project = turn.project or project_slug or project_from_path(path)
                distiller.add_turn(turn, src_runner, src_label)
            checkpoints[key] = {"offset": scan.offset, "line": scan.line, "anchor": scan.anchor, "stamp": stamp}

        if trigger == "stop":
            state["last_stop"][session_key] = ts
            if len(state["last_stop"]) > MAX_STOP_SESSIONS:
                newest = sorted(state["last_stop"].items(), key=lambda kv: -float(kv[1]))[:MAX_STOP_SESSIONS]
                state["last_stop"] = dict(newest)

        ranked = sorted(distiller.candidates, key=lambda item: -item.score)[:max_batch]
        if ranked:
            batch = {
                "batch_id": f"bg-{int(ts)}-{uuid.uuid4().hex[:8]}",
                "queued_at": int(ts),
                "trigger": trigger,
                "runtime": runtime,
                "session_id": session_key,
                "project": project_slug,
                "scanned_files": scanned,
                "scanned_turns": distiller.turns,
                "candidates": [
                    {
                        "id": c.id,
                        "kind": c.kind,
                        "destination": c.destination,
                        "scope": c.scope,
                        "text": c.text,
                        "timestamp": c.timestamp,
                        "project": c.project or project_slug,
                        "runner": c.runner,
                        "file": c.file,
                        "line": c.line,
                    }
                    for c in ranked
                ],
            }
            append_jsonl_locked(queue_file(), queue_lock_file(), [batch])
            queued_count = len(ranked)
            state["seen"] = (state["seen"] + distiller.new_seen)[-MAX_SEEN:]
            save_state(st_path, state)
        elif scanned > 0 or trigger == "stop":
            # Advance debounce/checkpoint without creating pending-distill.jsonl or spawning Stage 2
            save_state(st_path, state)

    if queued_count == 0:
        return {"status": "empty", "scanned": scanned, "queued": 0}

    spawned = spawn_stage2_worker()
    return {"status": "queued", "scanned": scanned, "queued": queued_count, "spawned": spawned}


# --------------------------------------------------------------------------------------------------
# Read-only Health Surface (used by `f-memory-distill-bg status`, `f-hooks status`, `f-verify`, SessionStart)
# --------------------------------------------------------------------------------------------------


def bg_distill_health(
    home: Path | None = None,
    cfg: dict[str, str] | None = None,
    *,
    cfg_root: Path | None = None,
) -> dict:
    """Strictly read-only health snapshot of the background distillation pipeline."""
    root = cfg_root if cfg_root is not None else config_root(home)
    data_cfg = cfg if cfg is not None else read_config_env(home)
    enabled = bg_distill_enabled(data_cfg)

    q_records, q_bad = read_jsonl_records(root / "pending-distill.jsonl")
    q_candidates = sum(len(r.get("candidates", [])) for r in q_records if isinstance(r.get("candidates"), list))

    c_records, c_bad = read_jsonl_records(root / "pending-conflicts.jsonl")
    unresolved = [r for r in c_records if r.get("status", "unresolved") == "unresolved"]

    w_path = root / "bg-distill-worker.json"
    w_state: dict = {}
    if not w_path.is_symlink() and w_path.is_file():
        try:
            parsed = json.loads(w_path.read_text(encoding="utf-8"))
            if isinstance(parsed, dict):
                w_state = parsed
        except (OSError, ValueError):
            w_state = {}

    a_records, _ = read_jsonl_records(root / "distill-audit.jsonl")
    last_audit = a_records[-1] if a_records else None

    return {
        "enabled": enabled,
        "queue_batches": len(q_records),
        "queue_candidates": q_candidates,
        "queue_corrupt_lines": q_bad,
        "unresolved_conflicts": len(unresolved),
        "conflicts_total": len(c_records),
        "conflicts_corrupt_lines": c_bad,
        "consecutive_failures": int(w_state.get("consecutive_failures") or 0),
        "next_retry_at": int(w_state.get("next_retry_at") or 0),
        "last_status": str(w_state.get("last_status") or "idle"),
        "last_error": str(w_state.get("last_error") or ""),
        "last_run_at": int(w_state.get("last_run_at") or 0),
        "last_audit": last_audit,
    }


def bg_distill_check(
    home: Path | None = None,
    cfg: dict[str, str] | None = None,
    *,
    cfg_root: Path | None = None,
) -> dict:
    """Doctor check dict (`id`, `status`, `detail`) shared by `f-hooks status` and `f-verify`."""
    h = bg_distill_health(home, cfg, cfg_root=cfg_root)
    if not h["enabled"]:
        return {
            "id": "bg_distill",
            "status": "SKIP",
            "detail": "background memory distill disabled (FTEAM_BG_DISTILL=0)",
        }

    last = h["last_audit"]
    if isinstance(last, dict):
        last_desc = (
            f"{last.get('status', '?')} at {last.get('timestamp', '?')} "
            f"(merged={int(last.get('merged_decisions', 0)) + int(last.get('merged_memories', 0))}, "
            f"conflicts={last.get('parked_conflicts', 0)})"
        )
    else:
        last_desc = "none"

    summary = (
        f"enabled; queue={h['queue_batches']} batch(es) ({h['queue_candidates']} cand), "
        f"conflicts={h['unresolved_conflicts']}, failures={h['consecutive_failures']}, last={last_desc}"
    )
    notes: list[str] = []
    if h["unresolved_conflicts"] > 0:
        notes.append("run `f-memory-distill-bg conflicts` to review parked conflicts")
    if h["consecutive_failures"] >= 2:
        notes.append("run `f-memory-distill-bg status` to inspect repeated worker failures")
    if notes:
        return {"id": "bg_distill", "status": "WARN", "detail": f"{summary}; {'; '.join(notes)}"}
    return {"id": "bg_distill", "status": "PASS", "detail": summary}


def session_start_distill_reminder(
    home: Path | None = None,
    cfg: dict[str, str] | None = None,
    *,
    cfg_root: Path | None = None,
) -> list[str]:
    """Concise 1-2 line SessionStart notice only when unresolved conflicts or >=2 consecutive failures exist."""
    h = bg_distill_health(home, cfg, cfg_root=cfg_root)
    if not h["enabled"]:
        return []
    lines: list[str] = []
    if h["unresolved_conflicts"] > 0:
        lines.append(
            f"- Memory distill: {h['unresolved_conflicts']} unresolved decision conflict(s) parked — "
            f"inspect with `f-memory-distill-bg conflicts`."
        )
    if h["consecutive_failures"] >= 2:
        lines.append(
            f"- Memory distill: background worker failed {h['consecutive_failures']} consecutive time(s) — "
            f"check `f-memory-distill-bg status`."
        )
    return lines


def stage2_child_env() -> dict[str, str]:
    """Subprocess environment for all Stage 2 children (hard anti-recursion guard)."""
    env = os.environ.copy()
    env["FTEAM_DISTILL_IN_PROGRESS"] = "1"
    env["FTEAM_DISTILL_SOURCE"] = BG_PROG
    return env


def shell_join(argv: list[str]) -> str:
    return " ".join(shlex.quote(a) for a in argv)
