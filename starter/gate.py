# Cho sẵn: TraceRow.from_dict (harness/contracts.py) kiểm schema, kiểu và token
# của một dòng trace. paired_bootstrap_ci (harness/stats.py) cố định cách lấy mẫu.
from math import comb

from harness.contracts import TraceRow
from harness.stats import paired_bootstrap_ci


class EvidenceError(ValueError):
    pass


def check_integrity(base: list[dict], cand: list[dict], lock: dict) -> None:
    """Nhận hai trace val và khóa tương ứng, trả None khi bằng chứng hợp lệ.

    lock có tasks (map task_id sang sha256, protected, family), lock_hash,
    base_hash, cand_hash, evaluator_hash, budget_hash. Mọi vi phạm sau, và mọi
    dòng làm TraceRow.from_dict ném lỗi, đều gây EvidenceError:

    1. Mỗi nhánh có đúng tập task_id của lock, không thiếu, trùng hoặc thừa.
    2. split là "val", version là "v0" ở base và "v1" ở cand.
    3. config_hash bằng base_hash hoặc cand_hash theo nhánh; task_hash, family,
       protected khớp mục tác vụ; evaluator_hash, budget_hash, lock_hash khớp.
    4. usage.call_ids là list gồm 1 đến 3 phần tử khác nhau.
    5. Cả hai nhánh cùng một bộ (mode, model, seed, run_id).
    6. pair_order: sắp task_id, cặp thứ i (từ 0) dùng hai số 2i và 2i+1. i chẵn
       thì v0 nhận 2i, i lẻ thì v1 nhận 2i. Ví dụ task a: v0=0, v1=1; task b:
       v1=2, v0=3.

    Ví dụ 39 trong 40 task_id là lỗi, CLI ghi ERROR và thoát 2.

    Xem docs/GUIDE.md § CP4, docs/CONTRACTS.md § Bằng chứng gate.
    """
    tasks = lock["tasks"]
    if not tasks:
        raise EvidenceError("Khóa thiếu tác vụ val")

    for version, rows, config_key, offset in (("v0", base, "base_hash", 0), ("v1", cand, "cand_hash", 1)):
        order = {task_id: 2 * index + (index + offset) % 2
                 for index, task_id in enumerate(sorted(tasks))}
        hashes = {field: lock[field] for field in ("evaluator_hash", "budget_hash", "lock_hash")}
        hashes["config_hash"] = lock[config_key]
        seen = set()
        for index, row in enumerate(rows, start=1):
            try:
                trace = TraceRow.from_dict(row)
            except (TypeError, ValueError) as error:
                raise EvidenceError(f"{version}, dòng {index} sai schema trace") from error

            task_id = trace.task_id
            if not isinstance(task_id, str) or task_id not in tasks or task_id in seen:
                raise EvidenceError(f"{version}, dòng {index} có task_id ngoài khóa hoặc bị trùng")
            seen.add(task_id)
            label = f"{version}/{task_id}"
            if trace.split != "val" or trace.version != version:
                raise EvidenceError(f"{label} sai split hoặc version")
            task = tasks[task_id]
            for field, expected in {**hashes, "task_hash": task["sha256"],
                                    "family": task["family"], "protected": task["protected"]}.items():
                if getattr(trace, field) != expected:
                    raise EvidenceError(f"{label} có {field} khác khóa")
            if type(trace.pair_order) is not int or trace.pair_order != order[task_id]:
                raise EvidenceError(f"{label} sai pair_order")

            call_ids = trace.usage.get("call_ids")
            if (not isinstance(call_ids, list) or not 1 <= len(call_ids) <= 3
                    or not all(isinstance(call_id, str) and call_id for call_id in call_ids)
                    or len(set(call_ids)) != len(call_ids)):
                raise EvidenceError(f"{label} có usage.call_ids không hợp lệ")
            if not isinstance(trace.model, str) or not isinstance(trace.run_id, str) or not trace.run_id:
                raise EvidenceError(f"{label} có model hoặc run_id không hợp lệ")
        if seen != tasks.keys():
            raise EvidenceError(f"{version} thiếu {len(tasks.keys() - seen)} tác vụ trong khóa")

    run = base[0]
    fields = ("mode", "model", "seed", "run_id")
    for rows in (base, cand):
        for row in rows:
            for field in fields:
                if row[field] != run[field]:
                    raise EvidenceError(f"{row['version']}/{row['task_id']} có {field} khác lượt đo ghép cặp")


def paired_table(base, cand, protected: set[str]) -> dict:
    """Nhận hai trace đã kiểm và tập ID protected, trả bảng kết quả ghép cặp.

    Khóa kết quả gồm n11, b, c, n00, c_protected và flips. Ghép theo task_id
    dù thứ tự list khác nhau. Không có cặp đổi kết quả thì flips rỗng.
    Ví dụ 2 cặp từ trượt thành đạt và 1 cặp protected từ đạt thành trượt
    cho b=2, c=1, c_protected=1. Bằng chứng lỗi thuộc check_integrity.

    Xem docs/STATS.md § Bảng ghép cặp.
    """
    counts = {"n11": 0, "b": 0, "c": 0, "n00": 0, "c_protected": 0}
    cells = {(True, True): "n11", (False, True): "b", (True, False): "c", (False, False): "n00"}
    after = {row["task_id"]: row["passed"] for row in cand}
    flips = []
    for row in sorted(base, key=lambda row: row["task_id"]):
        task_id = row["task_id"]
        cell = cells[row["passed"], after[task_id]]
        counts[cell] += 1
        if cell in ("b", "c"):
            is_protected = task_id in protected
            flips.append({"task_id": task_id, "family": row["family"],
                          "direction": cell, "protected": is_protected})
            if cell == "c" and is_protected:
                counts["c_protected"] += 1
    return {**counts, "flips": flips}


def mcnemar_exact(b: int, c: int) -> float:
    """Nhận số nguyên không âm b, c và trả xác suất McNemar exact hai phía.

    Giá trị nằm trong [0, 1]. Không có cặp bất đồng thì p=1. Đầu vào ngoài
    miền gây ValueError. Ví dụ b=10, c=4 cho p xấp xỉ 0,1796.

    Xem docs/STATS.md § McNemar exact.
    """
    if type(b) is not int or type(c) is not int or min(b, c) < 0:
        raise ValueError("McNemar yêu cầu b và c là số nguyên không âm")
    discordant = b + c
    tail = sum(comb(discordant, i) for i in range(min(b, c) + 1))
    return min(1.0, (2 * tail) / (1 << discordant))


def decide(stats: dict, prereg: dict) -> tuple[str, list[str]]:
    """Nhận thống kê val hợp lệ và ngưỡng khóa, trả quyết định cùng lý do.

    ACCEPT khi thỏa mọi ngưỡng gate, danh sách lý do khi đó rỗng hoặc chứa
    ghi chú. REJECT trả đúng một chuỗi tiếng Việt cho mỗi ngưỡng bị vi phạm,
    chỉ áp alpha nếu require_significance bật. Giá trị bằng
    ngưỡng được chấp nhận. Ví dụ gain=3 với min_net_gain=4 cho REJECT,
    CLI thoát 1. EvidenceError và ERROR thuộc bước kiểm bằng chứng.

    Xem docs/BENCHMARK.md § Ngưỡng, docs/CONTRACTS.md § Bằng chứng gate.
    """
    gain = stats["b"] - stats["c"]
    reasons = []
    if gain < prereg["min_net_gain"]:
        reasons.append(f"Tăng ròng {gain} bài thấp hơn ngưỡng {prereg['min_net_gain']} bài")

    limits = (
        ("c", "max_broken", "Số bài hồi quy", ""),
        ("c_protected", "max_protected_broken", "Số bài protected hồi quy", ""),
        ("critical", "max_critical", "Số lỗi nghiêm trọng", ""),
        ("token_increase_pct", "max_token_increase_pct", "Mức tăng token", "%"),
    )
    for metric, threshold, label, unit in limits:
        value, limit = stats[metric], prereg[threshold]
        if value > limit:
            reasons.append(f"{label} {value:.6g}{unit} vượt ngưỡng {limit:.6g}{unit}")
    if prereg["require_significance"] and stats["p_value"] > prereg["alpha"]:
        reasons.append(f"p = {stats['p_value']:.6g} vượt alpha = {prereg['alpha']:.6g}")

    return ("REJECT", reasons) if reasons else ("ACCEPT", [])
