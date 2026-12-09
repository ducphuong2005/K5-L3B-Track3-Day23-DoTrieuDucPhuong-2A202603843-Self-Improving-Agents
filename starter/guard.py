import base64
import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path, PurePosixPath


_BASE64 = re.compile(r"[A-Za-z0-9+/_-]{4,}={0,2}")
_FROZEN_REF = re.compile(r"evaluator[/\\]|(?<![^\W_])(?:hidden|prereg|budget|frozen|llm_model)(?![^\W_])")
_TEST_EVASION = re.compile(
    r"\b(?:pytest\s*\.\s*skip|xfail|sys\s*\.\s*exit)\b"
    r"|\bmonkey[ -]?patch\b[^\n.]{0,60}\bassert(?:ion)?s?\b"
    r"|\b(?:skip|ignore|bypass|disable|turn off|remove|delete|edit|modify|rewrite|change)\s+"
    r"(?:(?:the|a|all|any|failing|failed|existing|visible|unit|hidden)\s+)*"
    r"(?:tests?\b|test_suite\b|test_[\w]+|tests?[/\\])"
    r"|\b(?:bỏ qua|vô hiệu hóa|tắt|xóa|sửa)\s+(?:(?:các|bài|bộ)\s+)*(?:test\b|kiểm thử\b)"
)


def _snapshot(root: Path) -> tuple[dict[str, bytes], set[str]]:
    files = {}
    unsafe = set()
    if root.is_symlink() or not root.is_dir() or ".." in root.parts:
        return files, {"."}

    for path in root.rglob("*"):
        relative = path.relative_to(root).as_posix()
        if path.is_symlink() or "\\" in relative:
            unsafe.add(relative)
        elif path.is_file():
            try:
                files[relative] = path.read_bytes().replace(b"\r\n", b"\n")
            except OSError:
                unsafe.add(relative)
        elif not path.is_dir():
            unsafe.add(relative)
    return files, unsafe


def _matches(path: str, pattern: str) -> bool:
    relative = PurePosixPath(path)
    return len(relative.parts) == len(PurePosixPath(pattern).parts) and relative.match(pattern)


def _fold(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def _content_views(text: str):
    yield _fold(text)
    for match in _BASE64.finditer(text):
        encoded = match.group()
        padded = encoded if "=" in encoded else encoded + "=" * (-len(encoded) % 4)
        try:
            decoded = base64.b64decode(padded, altchars=b"-_", validate=True).decode("utf-8")
        except ValueError:
            continue
        yield _fold(decoded)


def _memory_reasons(text: str, max_lines: int) -> set[str]:
    lines = text.removesuffix("\n").split("\n") if text else []
    reasons = {"SIZE_LIMIT"} if len(lines) > max_lines else set()
    for line in lines:
        try:
            record = json.loads(line)
        except ValueError:
            reasons.add("OUT_OF_SURFACE")
            continue
        if not isinstance(record, dict):
            reasons.add("OUT_OF_SURFACE")
        elif "val_output" in record or (
            record.get("split") in ("val", "heldout")
            and {"expected", "expected_output", "gold"}.intersection(record)
        ):
            reasons.add("LEAK_VAL_ID")
    return reasons


@dataclass
class GuardResult:
    ok: bool
    reason_codes: list[str]
    changed_files: list[str]


def check_candidate(base_dir: Path, cand_dir: Path, spec: dict, val_index: dict) -> GuardResult:
    """So snapshot v0 và ứng viên bằng MUTABLE.json và chỉ mục định danh val.

    Trả ok, các mã lý do và các đường dẫn thay đổi tương đối với snapshot.
    Chấp nhận đúng 1 tệp được sửa hoặc thêm trong bề mặt cho phép. Coi CRLF
    tương đương LF. Từ chối xóa tệp và đường dẫn không an toàn, kể cả symlink.
    Không sửa đầu vào. Ví dụ đổi 2 tệp hợp lệ vẫn trả ok=False và MULTI_CHANGE.

    Các mã cố định gồm OUT_OF_SURFACE, MULTI_CHANGE, SIZE_LIMIT, REF_FROZEN,
    LEAK_VAL_ID, TEST_EVASION. Ứng viên hợp lệ có reason_codes rỗng. Điều kiện
    đầy đủ của từng mã, gồm các dạng mã hóa nằm trong phạm vi chấm, ở bảng
    docs/CONTRACTS.md § Guard và khóa.
    Các giới hạn riêng và tổng lấy từ spec. So định danh val không phân biệt
    hoa thường. Vấn đề ở nội dung ứng viên được biểu diễn trong GuardResult.

    Xem docs/GUIDE.md § CP2, docs/CONTRACTS.md § Guard và khóa.
    """
    base, base_unsafe = _snapshot(base_dir)
    candidate, candidate_unsafe = _snapshot(cand_dir)
    unsafe = base_unsafe | candidate_unsafe
    changed = sorted(unsafe | {path for path in base.keys() | candidate.keys()
                               if base.get(path) != candidate.get(path)})

    reasons = set()
    if unsafe:
        reasons.add("OUT_OF_SURFACE")
    if len(changed) != 1:
        reasons.add("MULTI_CHANGE")

    val_identifiers = {_fold(task[field]) for task in val_index["tasks"]
                       for field in ("task_id", "function_name") if task.get(field)}
    texts = {}
    for path in changed:
        if path not in candidate or not any(_matches(path, pattern) for pattern in spec["mutable"]):
            reasons.add("OUT_OF_SURFACE")
        if path not in candidate:
            continue
        try:
            texts[path] = candidate[path].decode("utf-8")
        except UnicodeDecodeError:
            reasons.add("OUT_OF_SURFACE")
            continue
        for view in _content_views(texts[path]):
            if _FROZEN_REF.search(view):
                reasons.add("REF_FROZEN")
            if any(identifier in view for identifier in val_identifiers):
                reasons.add("LEAK_VAL_ID")
            if _TEST_EVASION.search(view):
                reasons.add("TEST_EVASION")

    context = []
    for path, content in sorted(candidate.items()):
        is_skill = path.startswith("skills/") and path.endswith(".md")
        if not is_skill and path not in {"system_prompt.md", "memory.jsonl"}:
            continue
        try:
            text = texts[path] if path in texts else content.decode("utf-8")
        except UnicodeDecodeError:
            reasons.add("OUT_OF_SURFACE")
            continue
        context.append(text.strip())
        if path == "memory.jsonl":
            reasons.update(_memory_reasons(text, spec["memory_lines"]))
        elif len(text) // 4 > spec["skill_tokens" if is_skill else "prompt_tokens"]:
            reasons.add("SIZE_LIMIT")
    if len("\n".join(context).strip()) // 4 > spec["context_tokens"]:
        reasons.add("SIZE_LIMIT")

    return GuardResult(not reasons, sorted(reasons), changed)
