#!/usr/bin/env python3
"""把 D:\\fdj\\vllm 下的推理学习文件同步到本仓库 docs/ 目录。

推送到远端前执行一次即可：
    python docs/sync_from_vllm.py

逻辑（单向真实源，符合"在 D:\\fdj\\vllm 编辑、从当前仓库推送"的流程）：
    - 只同步下面 FILES 白名单里的 4 个文件，不碰 docs/ 里其它文件。
    - 直接覆盖写 docs/ 里的同名文件（保留 docs/ 侧为真实文件，非链接）。
    - 只增改这 4 个文件，绝不删除 docs/ 中的任何其它内容。

用法：
    python docs/sync_from_vllm.py            # 有差异则同步
    python docs/sync_from_vllm.py --check    # 只检测：0=无差异 1=有差异 2=源缺失

退出码：0 成功。
"""
import hashlib
import os
import shutil
import sys

DOCS = os.path.dirname(os.path.abspath(__file__))
SRC = r"D:\fdj\vllm"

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
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        h.update(fh.read())
    return h.hexdigest()


def main() -> int:
    check_only = "--check" in sys.argv[1:]
    if not os.path.isdir(SRC):
        print(f"[!] 源目录不存在: {SRC}")
        return 2
    if check_only:
        diff = [
            n
            for n in FILES
            if os.path.exists(os.path.join(SRC, n))
            and (
                not os.path.exists(os.path.join(DOCS, n))
                or sha(os.path.join(SRC, n)) != sha(os.path.join(DOCS, n))
            )
        ]
        if diff:
            print(f"[diff] 需同步: {', '.join(diff)}")
            return 1
        print("[ok] 无差异，无需同步。")
        return 0
    changed = 0
    for name in FILES:
        s = os.path.join(SRC, name)
        d = os.path.join(DOCS, name)
        if not os.path.exists(s):
            print(f"[!] 源缺失，跳过: {s}")
            continue
        if os.path.exists(d) and sha(s) == sha(d):
            print(f"[=] 无变化: {name}")
            continue
        shutil.copyfile(s, d)
        print(f"[+] 已同步: {name}")
        changed += 1
    print(f"[done] 同步完成，更新 {changed} 个文件。docs/ 其它文件未受影响。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
