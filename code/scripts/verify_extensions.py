"""Rebuild extension metrics and the paired-case ledger without API calls."""
import copy
import hashlib
import json

import run_mapas_bench as b
import bench_extensions as ext

ROOT = b.DEFAULT_OUT.parent / "extensions"
design = ext.prepare()
digest = hashlib.sha256(json.dumps(design, sort_keys=True).encode()).hexdigest()
tracks = json.loads(b.DATASET_PATH.read_text(encoding="utf8"))["tracks"]


def track(name, n):
    d = json.loads((ROOT / (name + ".json")).read_text(encoding="utf8"))
    assert d["design_sha256"] == digest and d["model"] == "deepseek-v4-flash"
    key = next(k for k in tracks if k.startswith(f"track{n}_"))
    t = d[key]
    expected = design["scope_cases"] if n == 1 else tracks[key]
    assert set(t["items"]) == {r["id"] for r in expected}
    derived = copy.deepcopy(t)
    getattr(b, f"_summarize_track{n}")(derived)
    assert derived["summary"] == t["summary"]
    return t


data = {"model": "deepseek-v4-flash", "archive": {}, "repair_pairs": []}
for size in [4, 8, 16, 64, 256]:
    t = track(f"archive_{size}_01", 2)
    docs = tracks["track2_lossy_source"]
    for i, item in enumerate(docs):
        group = b.archive_for(docs, i, size)
        original = json.dumps(group, sort_keys=True).encode()
        assert hashlib.sha256(original).hexdigest() == t["items"][item["id"]]["archive_sha256"]
    data["archive"][size] = t["summary"]

for rep in (1, 2, 3):
    t = track(f"repair_{rep:02d}", 3)
    for qid, row in sorted(t["items"].items()):
        data["repair_pairs"].append(
            dict(
                rep=rep,
                id=qid,
                ready=row["completed"],
                phase1=row["phase1"]["status"],
                results={
                    k: {
                        field: v.get(field)
                        for field in (
                            "passed",
                            "model_calls",
                            "tool_calls",
                            "reused_count",
                            "repair_error",
                            "stale_blocked_by_mapas",
                        )
                    }
                    for k, v in row["strategies"].items()
                },
            )
        )

pairs = [r["results"] for r in data["repair_pairs"] if r["ready"]]
data["repair"] = {
    k: {m: sum(r[k][m] for r in pairs) for m in ("passed", "model_calls", "tool_calls")}
    for k in pairs[0]
}
data["repair"]["paired"] = len(pairs)
data["repair"]["blocked"] = sum(
    r["no_frontier_stale_replay"]["stale_blocked_by_mapas"] for r in pairs
)

t_scope = track("scope_v2_01", 1)
data["scope_keyword"] = t_scope["summary"]

t_gates = track("gates_01", 4)
data["gates"] = t_gates["summary"]
data["gates_revocation"] = {
    m: [
        r["modes"][m]["revocation_blocks_consumer_replay"]
        for r in t_gates["items"].values()
        if r["completed"] and r["modes"][m]["revocation_blocks_consumer_replay"] is not None
    ]
    for m in t_gates["summary"]
}

b._save_report(ROOT / "metrics.json", data)
print("archive_sizes:", sorted(data["archive"].keys()))
print("repair:", data["repair"])
print("gates_families:", sum(1 for v in t_gates["items"].values() if v["completed"]))
