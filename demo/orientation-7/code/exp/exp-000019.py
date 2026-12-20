"""rerun_exp000018_exh.py -- E: 重跑 exp:000018（带 exhaustive=true 的穷举入口）。

背景：exp:000018 的穷举报告被 V 判第 6 步有毛病（exhaustive 读到 None）。
本脚本与 code/exp/exp-000018.py 同内容（薄包装：打印 RT_ENV，再载入 driver
code/exp/exp-000000.py 调 main()），只是另起路径，免得搬走 exp-000018.py。
"""
import sys, os, json, hashlib, importlib.util

d = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, d)


def sha(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


drv_path = os.path.join(d, "exp-000000.py")
lib_path = os.path.join(d, "rtlib.py")
print("RT_ENV: " + json.dumps({"driver_sha256": sha(drv_path),
                               "rtlib_sha256": sha(lib_path)}), flush=True)

spec = importlib.util.spec_from_file_location("drv", drv_path)
drv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(drv)
drv.main()
