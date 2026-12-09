import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from harness.contracts import atomic_text, file_hash, read_json, tree_hash, write_json
from harness.llm_client import LLMError
# Giữ nguyên tên smoke ở mức module: test thay hàm này bằng bản giả.
# Cho sẵn thêm: harness.registry_ops.snapshot(registry_dir, version) kiểm schema
# state, checksum memory và manifest <version>.sha256.json; harness.contracts có
# file_hash, tree_hash, write_json, atomic_text; tools.lock có verify.
from harness.registry_ops import ReleaseBlocked, smoke, smoke_label, snapshot
from tools import lock as candidate_lock


def _require_smoke(result) -> str:
    if result != {"passed": 3, "total": 3}:
        raise ReleaseBlocked("Smoke phải đạt 3/3")
    return smoke_label(result)


def _check_release_snapshot(path: Path, expected_hash: str) -> None:
    if not path.is_dir() or path.is_symlink() or tree_hash(path) != expected_hash:
        raise ReleaseBlocked("Phiên bản v1 đã tồn tại với snapshot khác")


def release(version: str, gate_report: Path, lock: Path, approve: bool) -> dict:
    """Nhận phiên bản v1, đường dẫn biên bản gate, lock và phê duyệt tường minh.

    lock là <workspace>/results/lock.json, vì vậy workspace = lock.parent.parent
    và registry = workspace/"versions". Trình tự:

    1. Chặn khi approve khác True hoặc version khác "v1".
    2. tools.lock.verify(workspace, lock) xác minh ứng viên và PREREG còn khớp.
    3. Biên bản gate phải ACCEPT, exit_code 0, lock_hash bằng file_hash(lock),
       cand_hash và prereg_hash khớp lock.
    4. Chép candidates/<tên trong lock> sang thư mục tạm, ghi lại
       state.json.memory_sha256 = file_hash(memory.jsonl).
    5. smoke(thư mục tạm, workspace) trả {"passed": 3, "total": 3} mới đi tiếp.
    6. Tạo versions/v1 (đã có mà tree_hash khác thì chặn), ghi
       versions/v1.sha256.json = {"snapshot_hash": ...}, rồi atomic_text ACTIVE.

    Trả {"active": "v1", "smoke": "3/3", "snapshot_hash": ...}; smoke là chuỗi
    do smoke_label tạo. Mọi điều kiện không đạt ném ReleaseBlocked và giữ
    ACTIVE. Ví dụ smoke 2/3 chặn phát hành v1.

    Xem docs/GUIDE.md § CP5, docs/CONTRACTS.md § Registry.
    """
    if approve is not True or version != "v1":
        raise ReleaseBlocked("Chỉ phát hành v1 khi có phê duyệt tường minh")

    workspace = lock.parent.parent
    registry = workspace / "versions"
    installed = registry / version
    try:
        locked = candidate_lock.verify(workspace, lock)
        gate = read_json(gate_report)
        expected = {"decision": "ACCEPT", "exit_code": 0, "lock_hash": file_hash(lock),
                    "cand_hash": locked["cand_hash"], "prereg_hash": locked["prereg_hash"]}
        if type(gate["exit_code"]) is not int or any(gate.get(key) != value for key, value in expected.items()):
            raise ReleaseBlocked("Gate phải ACCEPT và khớp khóa ứng viên")

        source = candidate_lock.candidate_path(workspace, locked["candidate"])
        with TemporaryDirectory(prefix=".release-", dir=registry) as temp:
            staging = Path(temp)
            prepared = staging / version
            shutil.copytree(source, prepared, symlinks=True)
            if tree_hash(prepared) != locked["cand_hash"]:
                raise ReleaseBlocked("Bản sao ứng viên khác khóa")
            state_path = prepared / "state.json"
            state = read_json(state_path)
            state["memory_sha256"] = file_hash(prepared / "memory.jsonl")
            write_json(state_path, state)
            snapshot_hash = tree_hash(prepared)
            manifest = {"snapshot_hash": snapshot_hash}
            write_json(staging / f"{version}.sha256.json", manifest)
            snapshot(staging, version)
            smoke_result = _require_smoke(smoke(prepared, workspace))

            if not installed.exists() and not installed.is_symlink():
                try:
                    prepared.rename(installed)
                except OSError:
                    if not installed.exists() and not installed.is_symlink():
                        raise
            _check_release_snapshot(installed, snapshot_hash)
            write_json(registry / f"{version}.sha256.json", manifest)
        atomic_text(registry / "ACTIVE", f"{version}\n")
    except ReleaseBlocked:
        raise
    except (OSError, KeyError, TypeError, ValueError, LLMError) as error:
        raise ReleaseBlocked(f"Không thể phát hành {version}: {error}") from error

    return {"active": version, "smoke": smoke_result, "snapshot_hash": snapshot_hash}


def rollback(to: str, registry_dir: Path) -> dict:
    """Nhận phiên bản đích và thư mục registry, trả biên bản khôi phục.

    snapshot(registry_dir, to) kiểm snapshot và state trước, sau đó
    smoke(đường dẫn snapshot) phải đạt, cuối cùng mới đổi ACTIVE nguyên tử bằng
    atomic_text. registry_dir có thể là bản nháp ngoài versions/, smoke mặc
    định lấy tác vụ từ workspace của lab. Trả active, smoke (chuỗi "3/3"),
    state_restored, state_sha256 (file_hash của state.json), memory_sha256
    (giá trị trong state). Nếu ACTIVE đã đúng đích, không ghi lại con trỏ và
    trả cùng biên bản. Snapshot thiếu, lỗi schema hoặc smoke trượt gây
    ReleaseBlocked. Ví dụ v1 về v0 cho active="v0", state_restored=True.

    Xem docs/GUIDE.md § CP5, docs/CONTRACTS.md § Registry.
    """
    try:
        path, state = snapshot(registry_dir, to)
        smoke_result = _require_smoke(smoke(path))
        state_hash = file_hash(path / "state.json")
        active = registry_dir / "ACTIVE"
        if not active.exists() or active.read_text(encoding="utf-8").strip() != to:
            atomic_text(active, f"{to}\n")
    except ReleaseBlocked:
        raise
    except (OSError, KeyError, TypeError, ValueError, LLMError) as error:
        raise ReleaseBlocked(f"Không thể khôi phục {to}: {error}") from error

    return {"active": to, "smoke": smoke_result, "state_restored": True,
            "state_sha256": state_hash, "memory_sha256": state["memory_sha256"]}
