"""rerun_exp000001.py -- E: 重跑 exp:000001（薄包装 code/exp/exp-000001.py 的等价复刻入口）。

背景：支撑库 code/exp/rtlib.py 曾缺失（其原 sha256 见 out/exp-logs/exp-000001.log 的 RT_ENV 行：
3b2ef2a45d15980635a6f97a59ea2d27483cbabc53489902d4d693ee3719079d）。本趟按调用面与
exp:000001 已记录的读数重建了 code/exp/rtlib.py（新 sha256 另算另报，与原值不同）。

本脚本只做两件事：打印 RT_ENV（driver 与 rtlib 的 sha256），再载入 driver
code/exp/exp-000000.py 调 main()。—— 刻意另起一个路径，免得 run_experiment 搬走
原稿 code/exp/exp-000001.py（那是 B 的稿与 V 判词里引的锚点，必须留在原地）。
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
