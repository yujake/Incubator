"""run_reg_tri_v2.py -- E 的穷举实验（修复 circulant_seed 后的入口）。

薄包装：载入 driver code/exp/exp-000000.py（原 run_reg_tri.py），调用其 main()。
环境指纹（driver 与 rtlib 的 sha256）打印为一行 RT_ENV，供复算比对。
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
