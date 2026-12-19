"""b2 分片加权判据：按上一趟每文件耗时做 LPT，权重缺失回落轮转。

2026-12-19：上一趟 8 片轮转 wall 2709s、最快 1812s；改为 time-weighted LPT 后
12 片预估每片约 1512s。这里钉三件事：权重解析、均衡/确定性、缺权重回落。
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import sys


ROOT = pathlib.Path(__file__).resolve().parents[1]
B2 = ROOT / "scripts" / "b2"


def _load(name: str, filename: str):
    path = B2 / filename
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _write_collect(path: pathlib.Path, leafs: list[str]) -> None:
    lines = []
    for leaf in leafs:
        lines.append(f"tests/test_{leaf}.py::test_{leaf}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_a_time_weighted_lpt_balances_the_heaviest_files(tmp_path: pathlib.Path) -> None:
    mk = _load("_b2_make_shards_t1", "make_shards.py")
    collect = tmp_path / "collect.txt"
    leaves = ["a", "b", "c", "d", "e", "f", "g", "h"]
    _write_collect(collect, leaves)
    weights = {
        "schema": 1,
        "source_run": "fixture",
        "overhead_per_test": 0.0,
        "files": {f"tests/test_{x}.py": {"seconds": sec, "tests": 1}
                  for x, sec in zip(leaves, (100, 90, 80, 70, 60, 50, 40, 30))},
    }
    wpath = tmp_path / "weights.json"
    wpath.write_text(json.dumps(weights), encoding="utf-8")
    out = tmp_path / "plan.json"
    rc = mk.main(["--collect", str(collect), "--weights", str(wpath),
                  "--shards", "4", "--extra-shards", "0", "--out", str(out)])
    assert rc == 0
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert doc["weights"]["used"] is True
    assert doc["primary"]["weighting"] == "time-weighted-lpt"
    loads = [s["estimated_seconds"] for s in doc["primary"]["shards"]]
    # LPT 把 8 个文件装成每桶 130s；轮转会让 a,b,c,d 各自与 e,f,g,h 错配，
    # 重文件与重文件扎堆时最重桶会明显更高。
    assert loads == [130.0, 130.0, 130.0, 130.0], loads
    all_files = [f for s in doc["primary"]["shards"] for f in s["files"]]
    assert sorted(all_files) == sorted(f"tests/test_{x}.py" for x in leaves)
    # 同输入同输出（确定性）：桶内也按路径排序。
    out2 = tmp_path / "plan2.json"
    assert mk.main(["--collect", str(collect), "--weights", str(wpath),
                    "--shards", "4", "--extra-shards", "0", "--out", str(out2)]) == 0
    assert out.read_bytes() == out2.read_bytes()


def test_b_missing_weights_fall_back_to_the_old_round_robin(tmp_path: pathlib.Path) -> None:
    mk = _load("_b2_make_shards_t2", "make_shards.py")
    collect = tmp_path / "collect.txt"
    leaves = ["a", "b", "c", "d", "e", "f"]
    _write_collect(collect, leaves)
    out = tmp_path / "plan.json"
    rc = mk.main(["--collect", str(collect), "--weights", str(tmp_path / "absent.json"),
                  "--shards", "4", "--extra-shards", "0", "--out", str(out)])
    assert rc == 0
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert doc["weights"]["used"] is False
    assert doc["primary"]["weighting"] == "round-robin"
    got = [list(s["files"]) for s in doc["primary"]["shards"]]
    # 字典序后 i%4：a,b,c,d 各进 0..3，e 进 0，f 进 1。
    assert got == [["tests/test_a.py", "tests/test_e.py"],
                   ["tests/test_b.py", "tests/test_f.py"],
                   ["tests/test_c.py"], ["tests/test_d.py"]], got


def test_c_builder_aggregates_junit_and_estimates_overhead(tmp_path: pathlib.Path) -> None:
    bw = _load("_b2_build_weights_t3", "build_shard_weights.py")
    run = tmp_path / "run"
    run.mkdir()
    (run / "shard-0.xml").write_text(
        "<testsuites><testsuite name='pytest'>"
        "<testcase classname='tests.test_a' name='test_1' time='10'/>"
        "<testcase classname='tests.test_b' name='test_2' time='4'/>"
        "<testcase classname='tests.test_b' name='test_3' time='1'/>"
        "</testsuite></testsuites>", encoding="utf-8")
    (run / "shard-status.json").write_text(
        json.dumps({"run_id": "fixture", "n": 1,
                    "shards": [{"seconds": 21.0}]}), encoding="utf-8")
    out = tmp_path / "weights.json"
    assert bw.main(["--run-dir", str(run), "--out", str(out)]) == 0
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert doc["total_tests"] == 3
    assert doc["overhead_per_test"] == 2.0, doc
    assert doc["files"]["tests/test_a.py"] == {"seconds": 10.0, "tests": 1}
    assert doc["files"]["tests/test_b.py"] == {"seconds": 5.0, "tests": 2}
