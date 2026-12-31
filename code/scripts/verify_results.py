"""Offline integrity and scoring checks for the frozen MAPAS experiments."""
import argparse
import copy
import hashlib
import json
from pathlib import Path

import run_mapas_bench as bench
from mapas_semantic_eval import QA_ITEMS, grade
from mapas_hard_eval import QA_HARD

RESULTS = bench.DEFAULT_OUT.parent


def check(ok, message):
    if not ok:
        raise ValueError(message)


def rescore(data, questions):
    rows = data["records"]
    check([r["qid"] for r in rows] == [q["qid"] for q in questions], "question IDs")
    counts = {}
    for row, item in zip(rows, questions):
        check(row["question"] == item["question"] and not row["error"], row["qid"])
        passed, reasons = grade(row["answer"], item)
        if passed != row["passed"]:
            row.setdefault("previous_grade", {k: row[k] for k in ("passed", "reasons")})
        row.update(passed=passed, reasons=reasons)
        group = counts.setdefault(row["category"], {"passed": 0, "total": 0})
        group["passed"] += int(passed)
        group["total"] += 1
    total = sum(r["passed"] for r in rows)
    data.update(passed=total, total=len(rows), accuracy=total / len(rows), by_category=counts)
    return total


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="Update derived metrics only")
    args = parser.parse_args()
    files = {}
    for prefix in ("02_", "03_", "04_"):
        path, = RESULTS.glob(prefix + "*.json")
        files[path] = json.loads(path.read_text(encoding="utf8"))
    derived = copy.deepcopy(files)
    report, semantic, hard = derived.values()
    digest = hashlib.sha256(bench.DATASET_PATH.read_bytes()).hexdigest()
    check(digest == report["dataset_sha256"], "dataset hash mismatch")
    check(digest in next(RESULTS.glob("01_*.md")).read_text(encoding="utf8"), "report hash")
    tracks = json.loads(bench.DATASET_PATH.read_text(encoding="utf8"))["tracks"]
    for index, name in enumerate(("track1_scope_calib", "track2_lossy_source",
                                  "track3_drift_dag", "track4_exp_guard"), 1):
        store = report[name]
        rows = store["items"]
        check(set(rows) == {q["id"] for q in tracks[name]}, name)
        check(all(v["completed"] and v["id"] == k for k, v in rows.items()), name)
        getattr(bench, f"_summarize_track{index}")(store)
        print(name, len(rows))
    for key in ("no_memory", "full_context", "mapas"):
        print(key, rescore(semantic[key], QA_ITEMS), "/ 19")
    print("Hard-8", rescore(hard, QA_HARD), "/ 8")
    for path, obj in derived.items():
        if files[path] != obj:
            check(args.refresh, f"derived metrics differ: {path}")
            tmp = path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
            tmp.replace(path)
            print("updated", path.name)


if __name__ == "__main__":
    main()
