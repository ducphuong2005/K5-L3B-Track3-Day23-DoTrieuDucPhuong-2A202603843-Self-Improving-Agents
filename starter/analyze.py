from dataclasses import dataclass

from harness.contracts import read_jsonl


class SplitError(ValueError):
    pass


@dataclass
class Cluster:
    key: str
    task_ids: list[str]
    evidence: list[dict]
    hypothesis: str = ""
    split: str = "dev"


def _require_dev(rows: list[dict]) -> None:
    for index, row in enumerate(rows, start=1):
        if not isinstance(row, dict) or row.get("split") != "dev":
            raise SplitError(f"Bản ghi {index} phải có split=dev")


def load_dev_trace(path: str) -> list[dict]:
    """Đọc tệp UTF-8 JSONL tại path, trả danh sách object theo thứ tự tệp.

    Bỏ dòng trắng, tệp rỗng cho danh sách rỗng. Một dòng thiếu split hoặc
    có split khác dev làm hỏng cả lượt đọc và gây SplitError. Tệp thiếu gây
    OSError, JSON lỗi gây ValueError. Ví dụ 2 dòng dev và 1 dòng trắng cho 2 row.

    Xem docs/GUIDE.md § CP1, docs/CONTRACTS.md § Tác vụ và trace.
    """
    rows = read_jsonl(path)
    _require_dev(rows)
    return rows


def cluster_failures(rows: list[dict], min_size: int = 3) -> list[Cluster]:
    """Nhận trace dev và kích thước cụm tối thiểu, trả các Cluster tất định.

    Cụm dùng khóa family:tag đầu tiên, chỉ gồm tác vụ trượt, tính task_id
    duy nhất. Evidence lưu tối thiểu 2 event test_result thật dưới dạng
    {task_id, split, event}. hypothesis ban đầu rỗng. Loại cụm nhỏ hoặc
    thiếu evidence. Từ chối split khác dev bằng SplitError và min_size < 1
    bằng ValueError. Ví dụ 3 tác vụ cùng họ và tag đủ evidence tạo 1 cụm
    với min_size=3, còn 2 tác vụ tạo 0 cụm.

    Xem docs/GUIDE.md § CP1, docs/CONTRACTS.md § Hàm học viên.
    """
    if min_size < 1:
        raise ValueError("min_size phải lớn hơn hoặc bằng 1")
    _require_dev(rows)

    task_ids_by_key: dict[str, set[str]] = {}
    evidence_by_key: dict[str, list[dict]] = {}
    for row in rows:
        tags = row.get("failed_tags", [])
        if row["passed"] or not tags:
            continue

        key = f"{row['family']}:{tags[0]}"
        task_id = row["task_id"]
        task_ids_by_key.setdefault(key, set()).add(task_id)
        evidence = evidence_by_key.setdefault(key, [])
        for event in row.get("events", []):
            if event.get("type") == "test_result":
                evidence.append({"task_id": task_id, "split": row["split"], "event": event})

    clusters = []
    for key, task_ids in sorted(task_ids_by_key.items()):
        evidence = evidence_by_key[key]
        if len(task_ids) >= min_size and len(evidence) >= 2:
            clusters.append(Cluster(
                key=key,
                task_ids=sorted(task_ids),
                evidence=sorted(evidence, key=lambda item: item["task_id"]),
            ))
    return clusters
