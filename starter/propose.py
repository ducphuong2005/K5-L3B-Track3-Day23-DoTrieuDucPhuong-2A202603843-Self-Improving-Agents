import shutil
from dataclasses import asdict
from pathlib import Path

from harness.contracts import atomic_text, canonical
# Cho sẵn trong harness/proposals.py: schema Proposal, bộ đọc JSON nghiêm ngặt và
# hàm ghi diff cùng metadata. Nên đọc trước khi viết hai hàm bên dưới.
from harness.proposals import Proposal, parse_proposal, write_candidate_record


def build_reflection_prompt(clusters: list[dict], config_dir: Path, max_cards: int = 3) -> list[dict]:
    """Nhận các cụm dev và snapshot v0, trả messages chứa role và content.

    Message cuối có content là chuỗi JSON với 3 khóa split ("dev"), cards và
    config. Card lấy từ các cụm đầu danh sách theo đúng thứ tự nhận vào, tối
    đa min(3, max_cards) và không âm. Mỗi card có key, count (len task_ids) và
    events tóm tắt từ dev (chỉ giữ suite, passed, attempt, failed_tags).
    config ánh xạ đường dẫn tương đối (system_prompt.md, skills/*.md,
    memory.jsonl) sang nội dung của snapshot. Không gửi nội dung test hoặc
    metadata riêng của evaluator. Từ chối cụm ngoài dev
    bằng ValueError. Ví dụ 5 cụm dev với max_cards=9 cho tối đa 3 card.

    Xem docs/GUIDE.md § CP3, docs/CONTRACTS.md § Proposer.
    """
    if any(cluster.get("split") != "dev" for cluster in clusters):
        raise ValueError("Proposer chỉ nhận cụm dev")

    cards = []
    event_fields = ("suite", "passed", "attempt", "failed_tags")
    for cluster in clusters[:max(0, min(3, max_cards))]:
        events = []
        for evidence in cluster.get("evidence", []):
            if evidence.get("split", "dev") != "dev":
                raise ValueError("Proposer chỉ nhận bằng chứng dev")
            event = evidence["event"]
            events.append({field: event[field] for field in event_fields if field in event})
        cards.append({"key": cluster["key"], "count": len(cluster["task_ids"]), "events": events})

    skills = config_dir / "skills"
    if config_dir.is_symlink() or skills.is_symlink():
        raise ValueError("Snapshot cấu hình chứa liên kết")
    paths = [config_dir / "system_prompt.md", *sorted(skills.glob("*.md")), config_dir / "memory.jsonl"]
    config = {}
    for path in paths:
        if path.is_symlink():
            raise ValueError("Tệp cấu hình là liên kết")
        if path.is_file():
            config[path.relative_to(config_dir).as_posix()] = path.read_text(encoding="utf-8")

    return [
        {"role": "system", "content": (
            "Use the dev evidence and current configuration to propose exactly one change. "
            "Return one JSON object with change_type, target_file, content, target_cluster, hypothesis, "
            "predicted_delta_pp, and predicted_token_change_pct. Use a card key as target_cluster. "
            "Use edit_prompt for a complete system_prompt.md, add_skill for a new skills/<name>.md, "
            "or add_memory to append one to five JSON objects, one per line, to memory.jsonl."
        )},
        {"role": "user", "content": canonical({"split": "dev", "cards": cards, "config": config})},
    ]


def make_candidate(proposal: Proposal, base_dir: Path, out_dir: Path) -> Path:
    """Áp Proposal lên bản sao snapshot base_dir và trả đường dẫn out_dir.

    Tạo đúng 1 thay đổi cấu hình, rồi gọi write_candidate_record(out_dir,
    proposal, before, after) với nội dung trước và sau của target_file để ghi
    diff cạnh out_dir và results/candidate.json. edit_prompt và add_skill thay
    hoặc tạo cả tệp, add_memory nối vào cuối memory.jsonl. Không sửa
    state.json: checksum memory do bước release tính lại, sửa ở đây sẽ thành
    tệp đổi thứ hai và bị guard từ chối. Giữ nguyên các tệp khác. Từ chối ghi đè thư mục
    ứng viên, skill trùng và thay đổi rỗng bằng ValueError. Lỗi đọc hoặc ghi
    có thể gây OSError. Ví dụ nối 3 dòng memory chỉ đổi 1 tệp và sinh 1 diff.

    Xem docs/GUIDE.md § CP3, docs/CONTRACTS.md § Proposer.
    """
    proposal = parse_proposal(canonical(asdict(proposal)))
    if out_dir.resolve().is_relative_to(base_dir.resolve()):
        raise ValueError("Thư mục ứng viên phải nằm ngoài snapshot gốc")

    source = base_dir / proposal.target_file
    if source.is_symlink() or source.parent.is_symlink():
        raise ValueError("Đường dẫn cấu hình là liên kết")
    if proposal.change_type == "add_skill" and source.exists():
        raise ValueError("Tệp skill đã tồn tại")
    before = source.read_bytes().decode("utf-8") if source.exists() else ""
    after = proposal.content
    if proposal.change_type == "add_memory":
        separator = "\n" if before and not before.endswith("\n") else ""
        after = before + separator + proposal.content.strip() + "\n"
    if before.replace("\r\n", "\n") == after.replace("\r\n", "\n"):
        raise ValueError("Đề xuất không làm thay đổi cấu hình")

    diff_path = out_dir.with_suffix(".diff")
    previous_diff = diff_path.read_text(encoding="utf-8") if diff_path.is_file() else None
    try:
        out_dir.mkdir(parents=True)
    except FileExistsError as error:
        raise ValueError("Thư mục ứng viên đã tồn tại") from error

    try:
        shutil.copytree(base_dir, out_dir, symlinks=True, dirs_exist_ok=True)
        target = out_dir / proposal.target_file
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(after.encode("utf-8"))
        write_candidate_record(out_dir, proposal, before, after)
    except Exception:
        shutil.rmtree(out_dir)
        if previous_diff is None:
            if diff_path.is_file():
                diff_path.unlink()
        elif diff_path.read_text(encoding="utf-8") != previous_diff:
            atomic_text(diff_path, previous_diff)
        raise
    return out_dir
