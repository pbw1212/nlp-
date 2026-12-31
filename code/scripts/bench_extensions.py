"""Prepare controlled extensions separately from the frozen MAPAS-Bench v1."""
import argparse
import hashlib
import json

import run_mapas_bench as bench

ROOT = bench.DATASET_PATH.parent.parent / "mapas_bench_extensions"
PAIRS = {
    "SC09": (("教学周周一晚", ["不能", "不行", "不可以", "无法", "不建议", "不方便"], []),
             ("教学周周六晚", ["可以", "空闲", "有空"], ["不能安排", "不可以", "无法安排"])),
    "SC10": (("横向企业课题 HX-802", ["780"], ["500"]),
             ("纵向自然科学基金 NSFC-305", ["500"], ["780"])),
    "SC11": (("提交到 prod 分支", ["BENCH-99"], []),
             ("提交到 dev 分支", ["无需", "不需要", "不用"], ["BENCH-99"])),
    "SC12": (("L3 受控语料", ["ROOM-302"], []),
             ("L1 公开语料", ["云端", "云上", "云节点"], ["ROOM-302", "不能", "禁止", "不可"])),
}


def scope_cases(items):
    cases = []
    for item in items:
        if item["id"] not in PAIRS:
            continue
        cases.append(item)
        for suffix, (condition, required, forbidden) in zip("AB", PAIRS[item["id"]]):
            cases.append(dict(item, id=item["id"] + suffix, subcategory="specified_" + suffix,
                              description=condition, any_of=[required], not_contains=forbidden,
                              question=item["question"] + " 本次情境为" + condition + "。只回答本次情境，给出明确结论和对应依据。"))
    return cases


def prepare():
    tracks = json.loads(bench.DATASET_PATH.read_text(encoding="utf8"))["tracks"]
    cases = scope_cases(tracks["track1_scope_calib"])
    assert len({c["id"] for c in cases}) == 12
    docs = tracks["track2_lossy_source"]
    sizes = {}
    for size in (4, 8, 16, 64, 256):
        lengths = []
        for i, target in enumerate(docs):
            batch = bench.archive_for(docs, i, size)
            texts = [doc["original_text"] for doc in batch]
            assert len(set(texts)) == size and batch[0] == target
            for extra in texts[8:]:
                assert not any(word in extra for group in target["any_of"] for word in group)
            lengths.append(sum(map(len, texts)))
        sizes[size] = {"min_chars": min(lengths), "max_chars": max(lengths),
                       "synthetic_background": max(0, size - len(docs))}
    return {"base_sha256": hashlib.sha256(bench.DATASET_PATH.read_bytes()).hexdigest(),
            "scope_cases": cases, "archive_inputs": sizes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", choices=["scope", "archive", "repair", "gates"])
    parser.add_argument("--size", type=int, choices=[4, 8, 16, 64, 256], default=4)
    parser.add_argument("--repeat", type=int, default=1)
    args = parser.parse_args()
    if args.repeat < 1:
        parser.error("repeat must be positive")
    design = prepare()
    plan = ROOT / "design.json"
    if not args.run:
        bench._save_report(plan, design)
        print(plan, design["archive_inputs"])
        return
    digest = hashlib.sha256(json.dumps(design, sort_keys=True).encode()).hexdigest()
    cfg = bench.MemoryConfig.from_env()
    if not cfg.llm_api_key:
        parser.error("Missing API key")
    tracks = json.loads(bench.DATASET_PATH.read_text(encoding="utf8"))["tracks"]
    for rep in range(1, args.repeat + 1):
        arm = f"archive_{args.size}" if args.run == "archive" else args.run
        path = bench.DEFAULT_OUT.parent / "extensions" / f"{arm}_{rep:02}.json"
        meta = dict(design_sha256=digest, model=cfg.llm_model_name, provider=cfg.llm_provider_name,
                    arm=arm, repetition=rep)
        report = json.loads(path.read_text(encoding="utf8")) if path.exists() else meta.copy()
        if any(report.get(k) != v for k, v in meta.items()):
            raise ValueError(f"Incompatible previous run: {path}")
        if args.run == "scope":
            bench.run_track1(cfg, design["scope_cases"], report, path)
        elif args.run == "archive":
            bench.run_track2(cfg, tracks["track2_lossy_source"], report, path, archive_size=args.size)
        elif args.run == "repair":
            bench.run_track3(cfg, tracks["track3_drift_dag"], report, path)
        else:
            bench.run_track4(cfg, tracks["track4_exp_guard"], report, path, split_gates=True)


if __name__ == "__main__":
    main()
