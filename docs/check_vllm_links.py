#!/usr/bin/env python3
"""校验 docs/ 下 4 个推理学习文件与 D:\\fdj\\vllm 对应文件的内容是否一致。

用法：
    python docs/check_vllm_links.py

退出码：
    0  全部一致（docs/ 已与真实源同步，可安全推送）
    1  存在不一致或缺失（推送前先跑 python docs/sync_from_vllm.py）

纯读取，不修改任何文件。
"""
import hashlib
import os
import sys

DOCS = os.path.dirname(os.path.abspath(__file__))
TARGET = r"D:\fdj\vllm"

FILES = [
    "DEEPSEEK_VLLM_DEPLOYMENT.md",
    "worksheet-M0-2-tensor-parallel.md",
    "worksheet-M1-1-paged-attention.md",
    "worksheet-M1-2-throughput-knee.md",
    "test.py",
    "ttft.py",
    "kv_alloc_sim.py",
    "concurrency_sweep_sim.py",
]


def sha(path):
    if not os.path.exists(path):
        return None
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        h.update(fh.read())
    return h.hexdigest()


def main() -> int:
    print(f"{'文件':<40} {'docs':>12} {'D:\\fdj\\vllm':>14}  状态")
    print("-" * 90)
    diff = []
    for name in FILES:
        dh = sha(os.path.join(DOCS, name))
        th = sha(os.path.join(TARGET, name))
        if dh is None or th is None:
            status = "缺失"
            diff.append(name)
        elif dh == th:
            status = "一致"
        else:
            status = "不一致"
            diff.append(name)
        print(f"{name:<40} {str(dh)[:10]:>12} {str(th)[:10]:>14}  {status}")
    print("-" * 90)
    if diff:
        print(f"[!] {len(diff)} 个文件需同步: {', '.join(diff)}")
        print("    执行: python docs/sync_from_vllm.py")
        return 1
    print("[OK] docs/ 已与 D:\\fdj\\vllm 源一致，可安全推送。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
