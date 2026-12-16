"""E2 includes all 22 native sparse patterns in an equal factorial."""

import argparse
import itertools
import json
from pathlib import Path
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from extend import expanded
from slice_cases import design, key, run, profile, sha
import paths

LABELS = {
    "concentric": "同心",
    "zig-zag": "直线",
    "grid": "网格",
    "line": "线",
    "cubic": "立方体",
    "triangles": "三角形",
    "tri-hexagon": "内六边形",
    "gyroid": "螺旋体",
    "honeycomb": "蜂窝",
    "adaptivecubic": "自适应立方体",
    "alignedrectilinear": "直线排列",
    "3dhoneycomb": "3D 蜂窝",
    "hilbertcurve": "希尔伯特曲线",
    "archimedeanchords": "阿基米德螺旋",
    "octagramspiral": "八角螺旋",
    "supportcubic": "支撑立方体",
    "lightning": "闪电",
    "crosshatch": "交叉层叠",
    "zigzag": "Zig Zag",
    "crosszag": "Cross Zag",
    "lockedzag": "Locked Zag",
    "2dlattice": "二维晶格",
}
DENSITIES = sorted({8, *range(5, 76, 5)})


def extra():
    done = set(design()) | set(expanded())
    for s, w, d, p in itertools.product(["beam", "thin"], range(2, 9), DENSITIES, LABELS):
        case = s, w, d, p, 1
        if case not in done:
            yield case


def extract_one(cache, case):
    name = key(case)
    f = cache / "indices" / (name + ".json")
    extractor = sha(Path(paths.__file__).read_bytes())
    if f.exists():
        old = json.loads(f.read_text("utf8"))[0]
        if (
            old.get("extractor") == extractor
            and old["gcode_sha256"]
            == json.loads((cache / (name + ".json")).read_text("utf8"))["gcode_sha256"]
        ):
            return
    row, m = paths.extract(cache, case)
    row["extractor"] = extractor
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps([row, m.tolist()]), "utf8")
    tmp.replace(f)


def process(exe, conf, cache, case):
    run(exe, cache, conf, case)
    extract_one(cache, case)
    return True


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--exe", type=Path, required=True)
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--jobs", type=int, default=1)
    p.add_argument("--only", default="")
    args = p.parse_args()
    assert args.jobs >= 1
    exe = args.exe.resolve()
    conf = profile(exe)
    (args.cache / "indices").mkdir(exist_ok=True, parents=True)
    cases = [c for c in extra() if args.only in key(c)]
    assert cases
    start = time.monotonic()
    errors = []
    print("Cases", len(cases), flush=True)
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        tasks = {pool.submit(process, exe, conf, args.cache, c): c for c in cases}
        for i, task in enumerate(as_completed(tasks), 1):
            try:
                task.result()
            except Exception as e:
                errors.append(key(tasks[task]))
                print("ERROR", errors[-1], repr(e), flush=True)
            if i % 50 == 0 or i == len(cases):
                print(
                    "Processed",
                    i,
                    "elapsed",
                    round(time.monotonic() - start, 1),
                    "errors",
                    len(errors),
                    flush=True,
                )
    if errors:
        raise SystemExit(str(errors))


if __name__ == "__main__":
    main()
