#!/usr/bin/env python3
"""M1-2 并发扫描模拟：找「并发 - 吞吐 - 延迟」的拐点。

纯 CPU，不依赖 GPU / vLLM。基于 kv_alloc_sim.py 的简化模型，但改为
"持续加载"的 benchmark 语义（贴近 vllm bench serve / --request-rate）：
- 固定显存预算 budget（token 为单位）；分页 block 分配。
- 并发上限 = 同时在跑的最大请求数（--max-num-seqs）。
- 总请求数固定 N，排队发；已完成即释放显存给后续请求。
- 每个请求需要 max_len 的 KV 空间，实际生成 actual_len（每步 1 token，按需增长）。

拐点机制（与本模拟一致）：
- 低并发：GPU 每步能同时推进的请求少 -> 吞吐低；排队短 -> 延迟低。
- 并发升高：同批在途请求多 -> 每步推进的 token 多 -> 吞吐升。
- 到显存上限：新请求拿不到首块 / 运行中请求无法增长 block -> 队头阻塞，
  吞吐见顶甚至回落，队列等待拉长 -> 平均/P99 延迟飙升 = 拐点。
真实 vLLM 此段会 preemption(换出/重算) 打破阻塞，表现为重算开销与 ITL 尖刺。

吞吐代理 = 已完成 token 总数 / 总步数。
延迟代理 = 请求从进入到完成的步数（含排队），用平均与 P99 描述。
"""

import random
from dataclasses import dataclass


@dataclass
class Req:
    req_id: int
    max_len: int
    actual_len: int
    generated: int = 0


class Paged:
    def __init__(self, total_tokens, block=16):
        self.B = block
        self.avail = total_tokens // block
        self.used = 0

    def alloc(self, k):
        if k > self.avail:
            return None
        self.avail -= k
        self.used += k
        return k

    def free(self, k):
        self.avail += k
        self.used -= k


def run(concurrency, budget, requests, block=16, max_steps=5_000_000):
    alloc = Paged(budget, block)
    pending = list(requests)
    running = []  # [req, blocks_held, start_step]
    step = 0
    total_gen = 0
    done = []  # (latency_steps)
    MAX = max_steps
    while pending or running:
        step += 1
        if step > MAX:
            break
        progress = False
        # 准入：并发上限内且能分到首块
        while pending and len(running) < concurrency:
            blk = alloc.alloc(1)
            if blk is None:
                break
            running.append([pending.pop(0), 1, step])
            progress = True
        # 推进
        still = []
        for item in running:
            r, held, st = item
            if r.generated >= r.actual_len:
                alloc.free(held)
                done.append(step - st + 1)
                progress = True
                continue
            need = (r.generated + 1 + block - 1) // block
            if need > held:
                if alloc.alloc(need - held) is None:
                    still.append(item)  # 无法增长，停顿
                    continue
                held = need
            r.generated += 1
            total_gen += 1
            item[1] = held
            progress = True
            still.append(item)
        running = still
        if not progress:
            break  # 无进展（真实环境此处触发 preemption）
    lat = sorted(done)
    avg = sum(lat) / len(lat) if lat else 0
    p99 = lat[int(len(lat) * 0.99) - 1] if lat else 0
    return {
        "concurrency": concurrency,
        "completed": len(lat),
        "steps": step,
        "throughput": total_gen / step if step else 0,
        "avg_lat": avg,
        "p99_lat": p99,
        "total_gen": total_gen,
        "peak_used_ratio": alloc.used / alloc.avail if alloc.avail else 0,
        "stalled": len(pending) > 0,
    }


def gen(n, max_len_choices, fill_lo, fill_hi, seed=0):
    rng = random.Random(seed)
    out = []
    for i in range(n):
        ml = rng.choice(max_len_choices)
        al = max(1, min(ml, int(ml * rng.uniform(fill_lo, fill_hi))))
        out.append(Req(i, ml, al))
    return out


def sweep(name, budget, base_trace, block=16):
    print(f"\n######## {name} | budget={budget} block={block} N={len(base_trace)} ########")
    print(f"{'并发':>4} {'完成':>5} {'吞吐代理':>10} {'平均延迟(步)':>13} {'P99延迟(步)':>12} {'状态':>6}")
    rows = []
    for c in (1, 2, 4, 8, 16, 24, 32, 48, 64):
        reqs = [Req(r.req_id, r.max_len, r.actual_len) for r in base_trace]
        res = run(c, budget, reqs, block)
        rows.append(res)
        state = "阻塞" if res["stalled"] else ("全完成" if res["completed"] == len(base_trace) else "部分")
        print(f"{c:>4} {res['completed']:>5} {res['throughput']:>10.2f} "
              f"{res['avg_lat']:>13.1f} {res['p99_lat']:>12.0f} {state:>6}")
    return rows


if __name__ == "__main__":
    # 请求数足够多，才能把显存打满、暴露拐点
    trace = gen(600, [2048, 4096], 0.8, 1.0, seed=42)  # 高填充：贴近真实 decode 后段 KV 占用
    sweep("A 预算200k", 200_000, trace, 16)
    sweep("B 紧预算120k（拐点左移）", 120_000, trace, 16)
    sweep("C 宽松预算400k（拐点右移）", 400_000, trace, 16)
