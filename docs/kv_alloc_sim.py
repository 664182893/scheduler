#!/usr/bin/env python3
"""KV cache 分配模拟：连续预分配 vs 固定 block 分页。

纯 CPU，不依赖 GPU / vLLM。目的：用可复现的数字体会
"分页分配减少显存浪费 -> 能同时容纳更多请求 -> 吞吐（解码 token 产率）提升"。

模型假设（教学用简化）：
- 以 token 数作为显存单位（1 token 的 KV cache = 1 单位）。
- 每个请求有 max_len（最大长度）和 actual_len（实际生成长度）。
- 每个运行中请求每步生成 1 个 token；解码吞吐 ~= 同时在跑的请求数
  （真实 decode 阶段是显存带宽瓶颈，权重每步只读一遍，所以 batch 越大
   聚合 token/s 越高，用"平均并发"作为吞吐代理是合理的）。
"""

import random
from dataclasses import dataclass


@dataclass
class Request:
    req_id: int
    max_len: int
    actual_len: int
    generated: int = 0


class ContiguousAllocator:
    """朴素做法：按 max_len 预留一整块连续空间；first-fit；释放后合并相邻空闲段。"""

    def __init__(self, total):
        self.total = total
        self.free = [(0, total)]  # 按 offset 排序的空闲段
        self.used = 0
        self.ext_fail = 0  # 空闲总量够、但找不到足够大的连续块而失败的次数

    def alloc(self, size):
        for i, (off, sz) in enumerate(self.free):
            if sz >= size:
                if sz == size:
                    self.free.pop(i)
                else:
                    self.free[i] = (off + size, sz - size)
                self.used += size
                return (off, size)
        if sum(s for _, s in self.free) >= size:
            self.ext_fail += 1  # 外部碎片：总量够但连续块不够
        return None

    def free_block(self, block):
        off, size = block
        self.free.append((off, size))
        self.free.sort()
        merged = []
        for seg in self.free:
            if merged and merged[-1][0] + merged[-1][1] == seg[0]:
                merged[-1] = (merged[-1][0], merged[-1][1] + seg[1])
            else:
                merged.append(seg)
        self.free = merged
        self.used -= size


class PagedAllocator:
    """PagedAttention 做法：固定大小 block，物理可不连续，按需增长。"""

    def __init__(self, total_tokens, block_size):
        self.B = block_size
        self.nblocks = total_tokens // block_size
        self.available = list(range(self.nblocks))  # 空闲 block id 池
        self.used_blocks = 0
        self.used = 0

    def alloc_blocks(self, k):
        if k > len(self.available):
            return None
        ids = [self.available.pop() for _ in range(k)]
        self.used_blocks += k
        self.used += k * self.B
        return ids

    def free_blocks(self, ids):
        self.available.extend(ids)
        self.used_blocks -= len(ids)
        self.used -= len(ids) * self.B


def simulate(reqs, budget_tokens, mode, block_size=16):
    """work-conserving：每步尽量多准入；运行中请求每步生成 1 token。"""
    alloc = (ContiguousAllocator(budget_tokens) if mode == "contig"
             else PagedAllocator(budget_tokens, block_size))
    queue = list(reqs)
    running = []
    step = 0
    total_gen = 0
    max_conc = 0
    conc_sum = 0
    mem_sum = 0
    waste_sum = 0
    completed = 0
    deadlock = False
    MAX_STEPS = 5_000_000

    while queue or running:
        step += 1
        if step > MAX_STEPS:
            deadlock = True
            break
        progress = False

        # 准入：队首装不下就停在队首（head-of-line，能体现"连续块不够"的阻塞）
        while queue:
            r = queue[0]
            if mode == "contig":
                h = alloc.alloc(r.max_len)
                if h is None:
                    break
                running.append({"r": r, "handle": h, "blocks": None})
            else:
                blocks = alloc.alloc_blocks(1)  # 先给 1 块，之后按需增长
                if blocks is None:
                    break
                running.append({"r": r, "handle": None, "blocks": blocks})
            queue.pop(0)
            progress = True

        # 推进
        still = []
        for item in running:
            r = item["r"]
            if r.generated >= r.actual_len:
                if mode == "contig":
                    alloc.free_block(item["handle"])
                else:
                    alloc.free_blocks(item["blocks"])
                completed += 1
                progress = True
                continue

            if mode == "paged":
                need = (r.generated + 1 + block_size - 1) // block_size
                have = len(item["blocks"])
                if need > have:
                    extra = alloc.alloc_blocks(need - have)
                    if extra is None:
                        still.append(item)  # 无法增长，本步停顿
                        continue
                    item["blocks"].extend(extra)

            r.generated += 1
            total_gen += 1
            progress = True
            still.append(item)

        running = still
        conc = len(running)
        max_conc = max(max_conc, conc)
        conc_sum += conc
        mem_sum += alloc.used
        used_tokens = sum(it["r"].generated for it in running)
        waste_sum += max(0, alloc.used - used_tokens)

        if not progress:
            # 无任何推进：所有运行中请求都在等新 block 且无空闲 -> 死锁
            # 真实 vLLM 此时会 preemption(换出/重算) 打破; 本模拟不建模抢占
            deadlock = True
            break

    return {
        "mode": mode,
        "steps": step,
        "completed": completed,
        "max_concurrency": max_conc,
        "avg_concurrency(吞吐代理)": conc_sum / step if step else 0,
        "total_generated_tokens": total_gen,
        "throughput_proxy(tok/step)": total_gen / step if step else 0,
        "avg_kv_used(tokens)": mem_sum / step if step else 0,
        "avg_internal_waste(tokens)": waste_sum / step if step else 0,
        "ext_fail_admissions(外部碎片阻塞)": getattr(alloc, "ext_fail", 0),
        "deadlock(未完成/需抢占)": int(deadlock),
    }


def gen_trace(n, max_len_choices, fill_lo, fill_hi, seed=0):
    rng = random.Random(seed)
    out = []
    for i in range(n):
        ml = rng.choice(max_len_choices)
        al = max(1, min(ml, int(ml * rng.uniform(fill_lo, fill_hi))))
        out.append(Request(i, ml, al))
    return out


def run_scenario(name, trace, budget, block_size=16):
    print(f"\n################ 场景：{name} ################")
    print(f"预算 {budget} tokens, block={block_size}, 请求数={len(trace)}")
    results = {}
    for mode in ("contig", "paged"):
        fresh = [Request(r.req_id, r.max_len, r.actual_len) for r in trace]
        results[mode] = simulate(fresh, budget, mode, block_size)

    keys = list(results["contig"].keys())
    print(f"{'指标':34s}{'连续预分配':>16s}{'分页 Paged':>16s}")
    for k in keys:
        if k == "mode":
            continue
        vc = results["contig"][k]
        vp = results["paged"][k]
        if isinstance(vc, float):
            print(f"{k:34s}{vc:16.2f}{vp:16.2f}")
        else:
            print(f"{k:34s}{vc:16d}{vp:16d}")

    c = results["contig"]["throughput_proxy(tok/step)"]
    p = results["paged"]["throughput_proxy(tok/step)"]
    if c > 0:
        print(f"=> 分页吞吐代理相对连续预分配：{p / c:.2f}x")


if __name__ == "__main__":
    BUDGET = 200_000
    BLOCK = 16
    N = 200

    # 场景A：长度跨度大、实际填充从 5% 到 100%（含较多"预留了但不用"的请求）
    trace_a = gen_trace(N, [2048, 4096, 8192], 0.05, 1.0, seed=42)
    run_scenario("A 宽填充(5%~100%)", trace_a, BUDGET, BLOCK)

    # 场景B：实际只用到 5%~30%（大量内部浪费，最不利连续预分配）
    trace_b = gen_trace(N, [2048, 4096, 8192], 0.05, 0.30, seed=7)
    run_scenario("B 低填充(5%~30%)", trace_b, BUDGET, BLOCK)

    # 场景C：预算更紧（放大碎片/容量的影响）
    run_scenario("C 紧预算 + 宽填充", trace_a, 120_000, BLOCK)
