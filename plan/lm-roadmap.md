# 大模型框架学习路线图（13 张任务卡 · 平台实操增强版）

> 基准：《8 周学习 + 健身执行计划（源码攻坚版）》M 系列任务卡（2026-12-10 结合内部 Console 平台与 8–16 卡 H200 资源升级）。
> 线定位：被调度的负载——吃透训推框架的计算、显存、通信机制，并用内部训推平台实操验证，反哺集群调度与排障。
> 路线：M0 推理起步（已完成）→ M1 推理进阶与引擎选型 → M2 分布式训练与 16 卡实操 → M3 训推调度会师。

## 硬件与平台基线

- **平台**：内部 Console 平台（模型推理自定义部署 + 分布式训练/RJob），模型挂载 `/models`，监控走 Grafana / DCGM / Prometheus `/metrics`。
- **硬件**：NVIDIA H200（140.4 GiB/卡），可用 **8–16 卡**（推理实操用 1–2 卡，PD 分离用 2 卡/双实例，跨机训练用 **2 机 × 8 卡 = 16 卡**）。

## 阶段映射

| 阶段 | 必做卡 | 属性 | 核心产出 |
|---|---|---|---|
| **M0 起步** | `M0-1` / `M0-2` | ✅ 已完成 | Console 平台 vLLM 部署手册 + H200 TP=1 vs TP=2 实测对比 |
| **M1 推理** | `M1-1` / `M1-2` / `M1-3` / `M1-4` / `M1-5` | `M1-1` 已完成；`M1-2~M1-5` 推进中 | PagedAttention 模拟 + 吞吐拐点曲线 + KV 精算/参数对比 + SGLang 对比 + PD 分离拓扑 |
| **M2 训练** | `M2-0` / `M2-1` / `M2-2` / `M2-3` | 待推进 | 显存四巨头速算表 + 5D 并行/网络映射表 + 16 卡跨机 NCCL/Profiler + Ckpt 代价 |
| **M3 会师** | `M3-1` / `M3-2` | 待推进 | 训推一体调度需求总表 + 平台端到端会师时间线 |

---

## Tier M0 · 推理体感（已完成）

### M0-1 让 vLLM 吐出第一个 token ✅

**时长**：45 min

- **问题**：一个模型从加载进显存，到吐出第一个字，中间到底发生了什么？
- **动作**：在内部 Console 平台用 vLLM 起 OpenAI 兼容服务（`DeepSeek-R1-Distill-Qwen-7B`）→ curl 打一次 → 记录 TTFT 与总耗时。
- **交付**：可复用的部署手册（`docs/DEEPSEEK_VLLM_DEPLOYMENT.md`）+ curl 命令 + 显存占用记录。
- **验收**：能解释 **prefill**（Compute-bound，一次性算完 prompt）和 **decode**（Memory-bandwidth-bound，逐 token 生成）的本质差异。

### M0-2 打开张量并行 ✅

**时长**：60 min

- **问题**：模型比单卡显存大时，vLLM 是怎么把它切开的？
- **动作**：`--tensor-parallel-size 1` vs `2`，在 H200 ×2 上对比吞吐、TTFT、TPOT、单卡显存。
- **交付**：TP=1 vs TP=2 实测对比表（`docs/worksheet-M0-2-tensor-parallel.md`）。
- **验收**：能解释**为什么 TP 不是越大越好**（每层 2 次 all-reduce，跨机走非 NVLink 会把收益吃掉）以及「显存占用 ≠ 速度指标」。

---

## Tier M1 · 推理进阶、压测与架构选型

### M1-1 PagedAttention 到底解决了什么 ✅

**时长**：60 min

- **问题**：为什么 vLLM 的吞吐能比朴素的 HuggingFace `generate` 高好几倍？
- **动作**：对比连续预分配 vs 分页管理，跑 `docs/kv_alloc_sim.py` 模拟实验。
- **交付**：连续预分配 vs 分页对比图 + 模拟实测表（`docs/worksheet-M1-1-paged-attention.md`）。
- **验收**：能解释**内部碎片 / 外部碎片如何决定可并发请求数**，以及 PagedAttention 提升的是整体吞吐而非保证单请求延迟下降。

### M1-2 找到吞吐的拐点（Roofline & Preemption）

**时长**：45 min 概念 + 90 min 平台实操

- **问题**：并发继续加，为什么吞吐会突然不涨反跌、延迟直接爆炸？
- **动作**：
  - 概念（值班周可做）：完成 `docs/worksheet-M1-2-throughput-knee.md` 第一轮 4 道直觉题，理解 Roofline（Memory-bound → Compute-bound）与 Goodput（SLO 约束下有效吞吐）。
  - 平台实操（正常周）：在 Console 平台单卡 H200 上用 `vllm bench serve` 扫并发（`1 / 4 / 16 / 32 / 64 / 128`），记录输出吞吐、TTFT、TPOT、P99 ITL 及 `/metrics` 中的 `vllm:gpu_cache_usage_perc` / `num_requests_waiting`。
- **交付**：一张「并发 - 吞吐 - 延迟」三线图 + 拐点归因记录（写入 `docs/worksheet-M1-2-throughput-knee.md`）。
- **验收**：能指出拐点位置，并区分「算力/带宽饱和平台期」与「KV cache 用尽 → Preemption（Recompute/Swap）→ 延迟爆炸」。
- **卡点（H200 专属避坑）**：H200 单卡 140 GiB 跑 7B 模型时，默认 `gpu-memory-utilization=0.82` 有约 100 GiB KV 池，32 并发根本打不满！实操时**务必刻意收紧预算**（例如 `--gpu-memory-utilization 0.18~0.22` 或拉长输入到 `4096`），或换 32B/70B 模型，确保真正触发 Preemption。

### M1-3 KV Cache 显存精算与推理特性调优

**时长**：60 min 推导 + 60 min 平台实操（可与 M1-2 复用同一 vLLM 服务）

- **问题**：给定一个模型和上下文长度，单张卡到底能扛多少并发？Chunked Prefill 和 Prefix Caching 各自解决什么痛点？
- **动作**：
  - 推导（值班周可做）：手推 KV Cache 显存公式（`2 × layers × kv_heads × head_dim × seq_len × batch × bytes`），横向对比 **MHA vs GQA（如你正在跑的 Qwen-7B）vs MLA（DeepSeek-V3/R1）** 的显存压缩比。
  - 平台实操（与 M1-2 复用实例）：在 Console 平台对比开关 `--enable-chunked-prefill`（解决长 Prompt 阻塞 Decode 尾延迟）与 `--enable-prefix-caching`（复用公共 System Prompt）前后的 TTFT 与 P99 ITL。
- **交付**：一张 MHA/GQA/MLA 显存速算表 + 两组参数开关实测对比。
- **验收**：拿到任意模型 `config.json`，能在 3 分钟内算出单卡最大并发 token 数，并解释 Chunked Prefill 为什么能压低混跑场景下的 TPOT 抖动。

### M1-4 推理引擎横向对比：vLLM vs SGLang

**时长**：60 min 原理 + 120 min 平台实操（周末）

- **问题**：生产上为什么很多大模型（尤其是 DeepSeek / MoE / 多轮 Agent 场景）开始选 SGLang？它和 vLLM 的核心差异在哪？
- **动作**：
  - 原理：对比 vLLM（Block Table + APC）与 SGLang（**RadixAttention 前缀树复用**、Zero-overhead CPU Scheduler、DP Attention + EP 对 MoE 的支持）。
  - 平台实操：在 Console 平台用同卡（1 卡 H200）+ 同模型（`/models` 下同一权重）自定义部署一套 **SGLang** 服务，构造带公共长前缀（如 2048 token System Prompt）的压测请求，对比 vLLM 与 SGLang 的缓存命中率、TTFT 与吞吐。
- **交付**：一份 vLLM vs SGLang 架构与实测对比表。
- **验收**：能从前缀缓存机制、CPU 调度开销、MoE 适配三个维度给出选型建议。

### M1-5 生产推理进阶架构：PD 分离与 KV Transfer

**时长**：90 min 原理 + 拓扑设计（可选平台 1P1D Demo）

- **问题**：为什么长上下文生产服务里，单池混部（Colocated）很难同时守住 TTFT 和 TPOT 两条 SLO？PD 分离怎么破局？
- **动作**：
  - 原理：吃透 Prefill 对 Decode 的干扰、PD 分离（Prefill Pool → RDMA/NIXL/Mooncake 传 KV Cache → Decode Pool）、前缀感知路由（Prefix-aware Routing）与独立扩缩容指标。
  - 交付设计：结合你内部集群网络（RoCE/IB）和 K8s 架构，画一张 **PD 分离落地部署与流量拓扑图**（含 Router、P 池、D 池、KV 传输面、探针与扩缩容策略）；若平台时间充裕，可起 2 卡 / 双实例试跑 1P1D Demo。
- **交付**：一张平台级 PD 分离架构图 + 一段 P:D 配比与网络瓶颈分析。
- **验收**：能讲清 PD 分离把计算干扰转化成了什么新瓶颈（KV 跨节点传输带宽与延迟），以及为什么它强依赖 RDMA。

---

## Tier M2 · 分布式训练框架与 16 卡实操

### M2-0 训练显存四巨头与 ZeRO / FSDP（纯输入，适合值班周）

**时长**：90 min

- **问题**：为什么 7B 模型推理只要 14 GB 显存，全参训练单卡 80 GB 却直接 OOM？ZeRO-1/2/3 和 FSDP 分别切了什么？
- **动作**：
  - 推导一次完整 Step（Forward → Loss → Backward → Optimizer Step）的显存生命周期。
  - 精算**显存四巨头**：权重（Weights）+ 梯度（Gradients）+ 混合精度 AdamW 状态（FP32 Master + m + v，合计约 `16 bytes/param`）+ 激活值（Activations）。
  - 理解 **Activation Checkpointing（重计算）**、**FlashAttention（IO-aware 省 `O(N^2)` 显存）**，以及 **ZeRO-1/2/3 / PyTorch FSDP** 的切分对象与额外通信量（`AllGather` + `ReduceScatter`）。
- **交付**：一份可复用的「7B / 70B 训练显存与通信量速算表」。
- **验收**：看到业务方报训练 OOM 时，能通过参数量、Batch、SeqLen 一眼判断是静态显存（权重/优化器）爆了还是激活显存爆了，并给出对应止血手段。

### M2-1 5D 并行全景与集群网络拓扑映射

**时长**：90 min

- **问题**：DP / TP+SP / PP / CP / EP 分别切什么？面对千卡集群里的 NCCL 慢通信，怎么一眼定位是哪层并行撞了哪段网络？
- **动作**：
  - 画一张 8 卡（TP2 × PP2 × DP2）切分图，并补齐 **SP（序列并行省激活）**、**CP（Context Parallel / Ring Attention 解长上下文）** 与 **EP（Expert Parallel / MoE AllToAll 与负载不均）**。
  - 推导 PP 的 **GPipe vs 1F1B** 与 Bubble 比例公式 `bubble = (p - 1) / (m + p - 1)`。
  - 汇总 **「并行维度 × 切分对象 × 集合通信原语（AllReduce/AllGather/ReduceScatter/AllToAll/P2P）× 拓扑层级（NVLink / 同叶交换机 / 跨脊）」映射表**。
- **交付**：8 卡切分图 + 5D 并行与集群 RoCE/IB 监控映射表。
- **验收**：能解释 PP Bubble 来源、EP 为什么容易出现 AllToAll 尾延迟/慢节点（Load Imbalance），以及为什么 TP/SP 锁死在机内 NVLink、DP/PP/CP 可跨机。

### M2-2 在平台跑通 2 机 × 8 卡（16 卡）分布式训练 + Profiler

**时长**：60 min 原理准备（值班周可做）+ 150 min 平台实操（周末）

- **问题**：16 张跨机 GPU 启动训练时，各 rank 怎么完成 Rendezvous、NCCL 怎么建链、一个 Step 里计算和通信到底重叠了没有？
- **动作**：
  - 原理（值班周）：读懂 `torchrun` / `c10d` / `TCPStore` 建链流程、`ProcessGroupNCCL`、DDP Bucket 与通信计算重叠（Overlap）、`NCCL_DEBUG=INFO` 关键日志行。
  - 平台实操（渐进式避坑）：
    1. **第一步（最小闭环，30 min）**：用纯 PyTorch DDP/FSDP + 合成随机数据（零数据集准备成本）在 Console 平台起 **2 机 × 8 卡 = 16 卡** 任务，开 `NCCL_DEBUG=INFO` 与 `torch.profiler`。
    2. **第二步（进阶可选）**：复用平台训练镜像或 MiniMind 跑小模型真实训练步。
- **交付**：16 卡启动日志标注版（标出 Rendezvous、NCCL Ring/Tree 拓扑、跨机 IB/RoCE 网卡选择、首次集合通信）+ 一张 PyTorch Profiler Chrome Trace 截图（标出 Forward/Backward/通信 Overlap）。
- **验收**：能指着真实日志说清跨机通信走了哪张网卡/协议，并能看懂 Profiler 里通信是否被反向计算掩盖。

### M2-3 训练效率（MFU）与 Checkpoint 的真实代价

**时长**：60 min 原理 + 60 min 实操（复用 M2-2 的 16 卡任务）

- **问题**：怎么量化集群算力到底用起来没有（MFU）？存一次 Checkpoint 为什么会让全集群 GPU 集体空转？
- **动作**：
  - 推导 **MFU（Model FLOPs Utilization）** 与 **TGS（Tokens/GPU/s）** 计算公式。
  - 在 `M2-2` 的 16 卡训练任务上实测保存与恢复 Checkpoint：记录文件大小、同步保存耗时、恢复耗时，以及 Grafana/DCGM 上的 GPU 利用率跌落曲线；对比 **Async Checkpointing**（先拷到 Host 内存再后台落盘）的原理与收益。
- **交付**：MFU 速算示例 + 实测三个数字（大小 / 保存耗时 / 恢复耗时）+ DCGM 利用率跌落截图。
- **验收**：能算出给定配置的理论 MFU，并讲清同步 ckpt 对 Goodput（有效训练时间）与共享存储写带宽的双重冲击。

---

## Tier M3 · 训推 × 基础设施会师

### M3-1 训推负载对调度的真实要求（与 T3-1 / V 线对照）

**时长**：90 min（纯梳理，适合值班周）

- **问题**：为什么默认 `kube-scheduler` 和默认 CPU HPA 都管不好大模型训推业务？
- **动作**：整理 **「负载类型（推理 / 训练）× 业务诉求 → K8s / Volcano / 网络 / 存储落点」总表**：
  - 推理侧：大镜像预热、长启动探针（避免加载权重被误杀）、KV Cache 水位驱动扩缩容、前缀感知路由、PD 独立伸缩。
  - 训练侧：Gang 调度（All-or-Nothing）、NVLink/IB 拓扑亲和、失败整组快速回收（Fail-fast）、队列配额与抢占。
- **交付**：一张结构化映射总表。
- **验收**：能站在 SRE 视角完整回答“为什么默认调度器做不好 16 卡/千卡训练调度”。

### M3-2 内部平台端到端会师（推理上线 + 16 卡训练排障闭环）

**时长**：150 min · 周末

- **问题**：一个多机训练任务或推理服务在生产平台从提交到稳定运行，每一步撞到哪条平台规则？出故障怎么分层定界？
- **动作**：在内部平台完成双闭环留档：
  1. 推理侧：汇总一套基于 H200 的推理服务上线 + 压测基线（含启动参数、拐点数据、观测指标）。
  2. 训练侧：记录一次 16 卡训练作业经 RJob / Volcano 从提交 → PodGroup Phase 变化 → Queue 配额检查 → NCCL 建链 → 稳定输出 TGS 的全链路时间线；并刻意触发/复现一次典型异常（如队列配额不足阻塞或显存 OOM），完整走通排障定位。
- **交付**：一份端到端时间线与排障闭环文档（可直接沉淀为 STAR 项目素材）。
- **验收**：不查资料能口述“训练任务起不来 / 跑起来变慢”从调度层 → 节点/网络层 → 框架层的逐层排查路径。
