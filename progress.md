# 进度总表

- 最近更新：2026-12-10
- 当前任务：**M1-2 找到吞吐的拐点（概念填空，本周值班周纯输入）**
- 当前粒度：**T1-1 已完成；M0-1 / M0-2 / M1-1 已完成；M 线扩容为 13 张平台实操增强卡；Scheduler 实践延后至 M 线闭环后**
- 源码版本：kube-scheduler v1.32.0
- 每日执行：见 `plan/daily-plan.md`
- 源码位置：各机器用 `scripts/setup-source.*` 拉取；本仓库不提交源码
- 注释汉化：2026-11-22 已完成调度器全部 Go 源码 177 个文件（含 `_test.go`；`pkg/scheduler/**`、`cmd/kube-scheduler/**`、`staging/k8s.io/kube-scheduler/**`）的注释汉化（`//` 注释块、行尾 `//`、`/* ... */` 块注释）；映射与块补丁在 `scripts/annotations/`，一键恢复用 `scripts/apply-annotations.*`
- 主干文档：`docs/T1-1-pod-lifecycle-6stages.md`（带行号超链接）
- 回顾总纲：`docs/SCHEDULER_STUDY_GUIDE.md`（汇编版，含机制、失败矩阵、自测、行号速查）
- 当日复盘：`docs/review-2026-11-18.md`（11-15 的见 `docs/review-2026-11-15.md`）
- 练习：`docs/worksheet-T1-1-flowchart.md`（流程图填空）

## 下次入口

1. T1-1 粗颗粒、细颗粒第 2–12 步及终检均已完成；R2 剩余复述按要求跳过并补了参考答案。
2. M0-1（Console 平台 `DeepSeek-R1-Distill-Qwen-7B` 部署）、M0-2（H200 ×2 TP=1 vs TP=2 实测，`docs/worksheet-M0-2-tensor-parallel.md`）、M1-1（PagedAttention 对比图 + `kv_alloc_sim.py` 模拟，`docs/worksheet-M1-1-paged-attention.md`）均已完成。
3. 当前进入 **M1-2「找到吞吐的拐点」**（`docs/worksheet-M1-2-throughput-knee.md`）：本周（12/07–12/13）为值班周，先完成 M1-2 概念填空 + M1-3（KV 显存精算与特性原理）+ M2-0（训练显存四巨头与 ZeRO/FSDP）纯输入；下周（12/14–12/20）正常周上 Console 平台做 M1-2 + M1-3 实操（注意 H200 140 GiB 跑 7B 需收紧 `gpu-memory-utilization` 才能打出 Preemption 拐点）。
4. 硬件与资源基线：内部 Console 平台可用 8–16 卡 H200（推理实操 1–2 卡，M2-2/M2-3 跨机训练直接上 2 机 × 8 卡 = 16 卡）。
5. Scheduler T0/T2 与 Volcano V 线暂缓至 M 线闭环后恢复，仍为待办。
6. 跨客户端交接：`docs/ANTIGRAVITY_HANDOFF.md`（Antigravity 已注册 `scheduler` 项目）。

## 细颗粒第 2 步记录（2026-11-13）

对象：`schedulingCycle`（[`schedule_one.go:138-263`](https://github.com/kubernetes/kubernetes/blob/v1.32.0/pkg/scheduler/schedule_one.go#L138)）

### 本轮问答与判定

| 题 | 你的答案 | 判定 | 纠正 |
|---|---|---|---|
| 返回值消费方 | 返回值给 `ScheduleOne`；第二个是副本 | 🟡 | 副本的必要性未答。原因：`assume` 会改写 `Spec.NodeName`，污染队列版本 |
| `SchedulePod` 失败 | 没有退账 | ✅ | 正确，`assume` 尚未执行 |
| `assume` 失败 | 有清理缓存 | 🔴 | **错**：`AssumePod` 已失败，账未记事，再 `ForgetPod` 会报 `wasn't assumed` |
| `Reserve` 失败 | 有退账 | 🟡 | 缺具体两个动作：`RunReservePluginsUnreserve` + `Cache.ForgetPod` |
| `Permit` 失败 | 没有退账 | 🔴 | **说反了**：`:234-237` 明确退账（与 `assume` 弄反） |
| `Wait` 为何排除 | Wait 当失败会退账，gang 凑不齐 | ✅ | 机制描述准确 |

### 四条出口速查

| # | 出口 | 退账 | Status |
|---|---|---|---|
| 1 | `ErrNoNodesAvailable` | 无 | `UnschedulableAndUnresolvable` |
| 2 | FitError → PostFilter | 无 | `Unschedulable` |
| 3 | `assume` 失败 | **无** | `Error` |
| 4 | `Reserve` 失败 | `Unreserve` + `ForgetPod` | `Reject` → `FitError` |
| 5 | `Permit` 失败 | `Unreserve` + `ForgetPod` | `Reject` → `FitError` |

**口诀：账记上了才要退。**

### 待答复测题

1. `assume` 失败时为什么不调 `ForgetPod`？硬要调会撞上哪一行、报什么错？
2. `Reserve` 失败与 `Permit` 失败的退账动作完全相同吗？说出两个函数名。
3. 为什么需要 `podInfo.DeepCopy()`？直接改写原对象，失败重入队时会怎样？

### 复测结果（2026-11-15）

| # | 判定 | 要点 |
|---|---|---|
| 1 | ✅ | `assume` 失败不调 `ForgetPod`；硬调会命中 `cache.go:422` 的 `wasn't assumed so cannot be forgotten` |
| 2 | ✅ | `Reserve` / `Permit` 失败都是 `RunReservePluginsUnreserve` + `Cache.ForgetPod`；`Unreserve` 逆序（`framework.go:1427`） |
| 3 | ✅ | `DeepCopy` 防止 `assume` 写 `NodeName` 污染 informer；不复制会让 `handleSchedulingFailure` 在 `:1070` 误判已绑定，跳过 `:1078` 重排队 |

**G13 / G14 / G15 → fixed。** 口诀：**账记上了才要退；失败重排队看 informer 的真相，不看调度器的副本。**

## 细颗粒第 3 步记录（2026-11-16）

对象：`schedulePod`（[`schedule_one.go:411-459`](https://github.com/kubernetes/kubernetes/blob/v1.32.0/pkg/scheduler/schedule_one.go#L411)）。它只是**编排函数**，自己不实现过滤/打分。

### 本轮问答与判定

| 题 | 你的答案 | 判定 | 纠正 |
|---|---|---|---|
| `ErrNoNodesAvailable` vs `FitError` | 前者 nodeinfo 为空即集群无节点；后者过了 filter 但没有可行节点；区别是是否经过 filter | 🟡 | 判断对，但未答**下游分支差异**（见下表） |
| `1 + diagnosis.NodeToStatus.Len()` | 不理解，猜「记录 prefilter/filter 过滤过的节点」 | 🟡 | 方向对。实际 = 可行节点 + 被 Filter 拒绝的节点，**只用于 `:325` 的 V(2) 日志**，不参与决策 |
| `trace.LogIfLong(100ms)` | 调度阈值，需要 klog ≥ 4 才能看到失败原因 | 🟡 | **日志级别说错**：走 `klog.Info`（V0），默认就打印；V(4) 只影响**步内细节**是否全打 |

### 四处短路（本步核心）

| 位置 | 条件 | 返回 | 后果 |
|---|---|---|---|
| `:414` | `UpdateSnapshot` 失败 | 原样 err | 走 `AsStatus` → Error |
| `:419` | 快照 0 节点 | `ErrNoNodesAvailable` | `:153` 特判 → `UnschedulableAndUnresolvable`，**跳过抢占** |
| `:429` | 可行节点 0 个 | `*FitError` | `:169` 起跑 PostFilter（**抢占**） |
| `:438` | 可行节点恰好 1 个 | 直接返回 | **跳过 `prioritizeNodes` 与 `selectHost`** |

`UnschedulableAndUnresolvable` = 「换什么节点都没用」；`Unschedulable` = 「暂时不行，资源变了再试」。

### 已澄清事实

1. `EvaluatedNodes = 可行节点数 + 被 Filter 拒绝的节点数`。单节点写 `1 + Len()`（`:441`），多节点写 `len(feasibleNodes) + Len()`（`:456`），同一公式。
2. `NodeToStatus` 由 `findNodesThatPassFilters` 在 `:664` 逐节点写入；`Len()`（`framework/interface.go:104`）只数 map 里的节点，**不含** `absentNodesStatus`。
3. `LogIfLong`（`k8s.io/utils/trace`）阈值语义：总耗时 ≥ 100ms 才打印，且直接用 `klog.Info`（**V0**），默认日志可见。`writeItem` 里 `stepDuration >= stepThreshold || klogV(4)` —— 开 V(4) 才打印**所有** step。
4. trace 只给**耗时**，不给失败原因。失败原因看 `FitError.Diagnosis`（`NodeToStatus` / `UnschedulablePlugins`），对外表现为 `FailedScheduling` 事件。

### 待答复测题

集群 3 个节点，Pod 调度失败：

1. 如果一个节点都没有 → 哪个出口？会不会抢占？
2. 如果 3 个节点都在但都因 `Insufficient cpu` 被拒 → 哪个出口？`EvaluatedNodes` 多少？
3. 第二种情况下默认日志级别能看到什么？开 `-v=4` 多看到什么？

### 复测结果（2026-11-18）

| # | 判定 | 要点 |
|---|---|---|
| 1 | ✅ | `ErrNoNodesAvailable` → `UnschedulableAndUnresolvable`，跳过抢占 |
| 2 | 🟡 | 出口是 `FitError`；默认 scheduler 有 PostFilter，`HasPostFilterPlugins()` 为 true，会跑抢占。`EvaluatedNodes = 0`（`schedulePod` 返回零值 `ScheduleResult`），实际节点数在 `FitError.NumAllNodes` |
| 3 | 🟡 | `trace.LogIfLong(100ms)` 走 `klog.Info`（V0），默认可见（总耗时 ≥100ms 时）；`-v=4` 打印所有 step。`logger.V(3)` 那行需要 `-v=3`；且场景 2 默认会走抢占，不进这个分支 |

### 待答追问

1. 场景 2 里默认 scheduler 有 `DefaultPreemption`（PostFilter），`schedulingCycle` 在 `:175` 跑完抢占后返回什么 Status？为什么不是 `UnschedulableAndUnresolvable`？
2. `trace.LogIfLong(100ms)` 在默认级别下**什么时候**能看到？`-v=4` 多看到什么？`logger.V(3)` 那行需要几级？

### 追问结果（2026-11-18）

| # | 判定 | 要点 |
|---|---|---|
| 1 | 🟡 → 已纠正 | 最终返回是 `framework.NewStatus(Unschedulable).WithError(err)`（`schedule_one.go:188`）；`WithPlugin(rejectorPlugin)` 在 `RunPostFilterPlugins` 内部（`framework.go:961`）。`UnschedulableAndUnresolvable` 不只「无节点」：PreFilter/Filter 也可返回（`framework.go:762/944`） |
| 2 | ✅ | 默认级别在总耗时 ≥100ms 时打印 trace（`klog.Info` V0）；`-v=4` 打印所有 step；`logger.V(3)` 需要 `-v=3` |

**G16 / G17 → fixed。第 3 步通过。**

## 细颗粒第 4 步记录（2026-11-22）

对象：`findNodesThatFitPod`（`schedule_one.go:463-545`）

### 本轮问答与判定

| 题 | 你的答案 | 判定 | 纠正 |
|---|---|---|---|
| 4-1 PreFilter 两个失败分支 | Rejected vs Error；Rejected 只写 `PreFilterMsg`；Error 直接返回 diagnosis | 🟡 | Rejected 要做三件事：`SetAbsentNodesStatus(s)`、`PreFilterMsg=s.Message()`、`AddPluginStatus(s)`，返回 `nil, diagnosis, nil`；Error 返回 `nil, diagnosis, s.AsError()`。Rejected 是正常不可调度，Error 是插件故障 |
| 4-2 PreFilterResult 缩小节点集 | AllNodes true = 所有节点都通过 filter；false = 从 NodeNames 取存在的节点，缺失丢弃，其余标 Unresolvable | 🟡 | `AllNodes()` true 只表示 **PreFilter 没有限制候选集**，不代表通过 Filter（Filter 还没跑）。false 的构造正确；被排除节点标 `UnschedulableAndUnresolvable`；通过 Filter 的节点不写 `NodeToStatus` |
| 4-3 NominatedNodeName | 上一轮抢占写的；`evaluateNominatedNode` 跑 Filter + Extender；过了直接返回，否则全量扫描 | ✅ | 正确 |
| 4-4 nextStartNodeIndex | `processedNodes = feasible + NodeToStatus.Len()`；出错不更新会影响均衡 | 🟡 | 完整公式：`nextStartNodeIndex = (nextStartNodeIndex + processedNodes) % len(allNodes)`；`%` 保证回绕 |

### 待答追问

1. PreFilter `Rejected` 分支对 `Diagnosis` 做哪三件事？返回什么？
2. `preRes.AllNodes()` 为 true 到底表示什么？通过 Filter 的节点会被写进 `NodeToStatus` 吗？
3. 写出 `nextStartNodeIndex` 的完整更新公式，并解释 `% len(allNodes)` 的作用。

### 追问结果（2026-11-22）

| # | 判定 | 要点 |
|---|---|---|
| 1 | ✅ | Rejected → `SetAbsentNodesStatus` + `PreFilterMsg` + `AddPluginStatus`，返回 `nil, diagnosis, nil` |
| 2 | ✅ | `AllNodes()` true = PreFilter 没限制候选集；通过 Filter 的节点不写 `NodeToStatus` |
| 3 | ✅ | `(nextStartNodeIndex + processedNodes) % len(allNodes)`；取模用于回绕 |

**G18 / G19 / G20 → fixed。第 4 步通过。**

## 细颗粒第 5 步记录（2026-11-22）

对象：`RunPreFilterPlugins`（`framework.go:709-766`）

| 题 | 你的答案 | 判定 | 纠正 |
|---|---|---|---|
| 5-1 Skip | 记录到 `SkipPlugins`；同名 Filter 和 PreFilterExtensions 跳过 | ✅ | 消费方是 `RunFilterPlugins`（`:885`）与 PreFilterExtensions（`:794`/`:839`），不是 `schedulingCycle` |
| 5-2 Unresolvable vs Unschedulable | 前者立刻返回；后者记录 `returnStatus` 继续跑 | ✅ | 前者返回 `nil, s, nil`，本轮不抢占；后者允许后续抢占 |
| 5-3 Merge | 两个 false 取并集 | 🔴 | 取**交集**；并集会让节点变多 |
| 5-4 交集为空 | 返回 Unresolvable | ✅ | `result, UnschedulableAndUnresolvable(msg), pluginsWithNodes` |

### 复述结果（2026-11-22）

- 两个 true → `nil`（所有节点）
- 一个 true → false 那一侧的 `NodeNames`
- 两个 false → **交集**

**G21 → fixed。第 5 步通过。**

## 细颗粒第 6 步记录（2026-11-24，已通过）

对象：`findNodesThatPassFilters`（[`schedule_one.go:591-673`](https://github.com/kubernetes/kubernetes/blob/v1.32.0/pkg/scheduler/schedule_one.go#L591)）

### 本轮问答与判定（部分）

| 题 | 你的答案 | 判定 | 纠正 |
|---|---|---|---|
| 6-1 `numNodesToFind` | 143；实际检查 300；返回 80 | 🟡 | 结论对，计算错：Go 是整数除法，`300/125 = 2`，percentage = 48，`300*48/100 = 144`。不足 144 时不会 cancel，`Until` 会把 300 个 piece 全跑完，返回 80 |
| 6-2 `checkNode` 三分支 | Success 原子 +1、超限 cancel/-1；Unschedulable 写 `result[i]`；Error `SendErrorWithCancel` | 🟡 | 分支正确；未答「为什么超限要 -1」。见下方澄清 |
| 6-3 提前 cancel 是否漏更优 | 无 Scoring 时不存在「最高分」；有 Scoring 时，若第 200 个节点不在 `numNodesToFind` 列表里就选不到 | ✅ | 正确：Filter 只保证可行；Score 只在采样窗口内比较 |
| 6-4 nominated pods 两轮 | 第一轮假设提名 Pod 运行在该节点；第二轮假设提名 Pod 最终没来 | ✅ | 对应第一轮加、第二轮不加；两轮都过 = 无论提名 Pod 来不来，节点都放得下当前 Pod |

### 本轮已澄清

1. `numNodesToFind` 是「成功目标」，不是「扫描上限」。成功数不足时不会提前停，扫完 `numAllNodes` 个候选。
2. 超限的 Success 不写入 `feasibleNodes`；`-1` 把原子计数改回「已存节点数」，否则 `feasibleNodes[:feasibleNodesLen]` 会越界。
3. `cancel()` 只停止尚未开始的 `checkNode`，已在跑的会跑完；`-1` 是本地计数回退。两件事互相独立，先 cancel 只是尽早止损。
4. `Until` 的 `pieces` 是 `numAllNodes`（候选总数），不是 `numNodesToFind`；每个下标恰好执行一次。没有 cancel 时 300 个 `checkNode` 全跑；有 cancel 时未开始的 piece 不再启动，但已在跑的会跑完。
5. 提前 cancel 的两种语义：无 Scoring / 无 Extender Prioritizer 时 `numNodesToFind=1`，`schedulePod` 会跳过 `prioritizeNodes` 和 `selectHost`，不存在「更优」；有 Scoring 时只对扫描到的 N 个节点打分，窗口外的高分节点不会进入候选，这是 `percentageOfNodesToScore` 的采样取舍，不保证全局最优。
6. Nominated pods 两轮：第一轮加提名 Pod 跑，第二轮不加提名 Pod 跑；只有第一轮成功且 `podsAdded=true` 才跑第二轮，两轮都过才算该节点可行。原因：只跑第一轮会过于悲观（资源/反亲和），只跑第二轮会过于乐观（Pod 亲和/资源）；提名 Pod 还没真正运行，必须同时满足「假设它们在」和「假设它们不在」两种情况。

### 复述结果（2026-11-24）

- 第一轮：假设提名 Pod 真的运行在这个节点（加提名 Pod）。
- 第二轮：假设提名 Pod 最终没来（不加提名 Pod）。
- 两轮都过：两种假设下节点都放得下当前 Pod。

**G22 / G23 → fixed。第 6 步通过。**

## 细颗粒第 8 步记录（2026-11-24，已通过）

对象：`prioritizeNodes`（[`schedule_one.go:755-865`](https://github.com/kubernetes/kubernetes/blob/v1.32.0/pkg/scheduler/schedule_one.go#L755)）

### 本轮问答与判定

| 题 | 你的答案 | 判定 | 纠正 |
|---|---|---|---|
| 8-1 主干与失败返回 | 否 → PreScore → Score，取加权和合并；失败返回 `error` | ✅ | 两者都是 `return nil, status.AsError()`：PreScore 用 `preScoreStatus`，Score 用 `scoreStatus` |
| 8-2 `TotalScore=1` | 被 `selectHost` 使用 | 🟡 | 消费方对；1 是占位值，让所有节点同分，`selectHost` 在最高分中做蓄水池抽样；同分选哪个留到第 10 步复测 |
| 8-3 Extender 合并 | `finalscore` 公式；Mutex 防 `prioritizedList` 冲突；WaitGroup 等 goroutine 结束 | ✅ | 公式对；锁保护共享 map `allNodeExtendersScores`；WaitGroup 等结束后主 goroutine 再合并进 `nodesScores` |
| 8-4 `Prioritize` 出错 | 不会调用失败，相互独立 | ✅ | 单个 Extender 调用可以失败；错误被忽略（V5），该 Extender 不加分，其他插件继续，调度不失败 |

### 复述结果（2026-11-24）

1. `prioritizeNodes` 失败返回 `error`。✅
2. `prioritizedList` 不共享；锁保护 `allNodeExtendersScores` map。✅
3. Extender 的 `Prioritize` 是单个调用，失败可忽略，调度不失败。✅

**G24 / G25 / G26 → fixed。第 8 步通过（8-2 的 `selectHost` 同分抽样留到第 10 步复测）。**

## 细颗粒第 9 步记录（2026-11-24，已通过）

对象：`RunScorePlugins`（[`framework.go:1112-1218`](https://github.com/kubernetes/kubernetes/blob/v1.32.0/pkg/scheduler/framework/runtime/framework.go#L1112)）

### 本轮问答与判定

| 题 | 你的答案 | 判定 | 纠正 |
|---|---|---|---|
| 9-1 三阶段粒度（9-2 表） | 已把 9-2 表填对：Score 节点 / NormalizeScore 插件 / 权重节点 | ✅ | 三行粒度与理由都正确 |
| 9-2 `pluginToNodeScores` 不加锁 | map；并发维度是节点；不同 worker 写不同 index | ✅ | 正确：阶段 1 按节点并行，每个节点 worker 按插件串行写 `[plugin][nodeIndex]`，不同 nodeIndex 不重叠 |
| 9-3 `TotalScore` | NormalizeScore 做归一化；权重在第三步记录总分时应用并累加 | ✅ | 正确：NormalizeScore 归一化；权重在第三阶段应用，`TotalScore` 在第三阶段累加 |
| 9-4 `SkipScorePlugins` / 失败返回 | PreScore 返回 Skip 时写入；单节点短路不进 Score；两条错误返回正确 | ✅ | `SkipScorePlugins` 由 `RunPreScorePlugins` 的 defer 写入；单节点短路跳过 `prioritizeNodes` |
| 9-1 图 E/H/K | 不会继续跑；当前 worker 立刻停止并调用 `cancel()` 取消整个 ctx | ✅ | 核心正确；精确说：当前 `checkNode` 立即 return，worker 返回后不再领新 piece；已在跑的 worker 会跑完，最后 `RunScorePlugins` 用 `AsStatus` 包装返回 |

### 复述结果（2026-11-24）

1. `pluginToNodeScores` 是 map；阶段 1 并发维度是节点；不同 worker 写不同 index。✅
2. NormalizeScore 归一化；权重在第三步应用并累加 `TotalScore`。✅
3. 当前 `checkNode` 出错后不会继续跑该节点的其他插件，立即停止并 cancel ctx。✅

**G27 / G28 / G29 → fixed。第 9 步通过。**

## 细颗粒第 10 步记录（2026-11-24，已通过）

对象：`selectHost`（[`schedule_one.go:873-919`](https://github.com/kubernetes/kubernetes/blob/v1.32.0/pkg/scheduler/schedule_one.go#L873)）

### 本轮问答与判定

| 题 | 你的答案 | 判定 | 纠正 |
|---|---|---|---|
| 10-1 输入 / 输出 | 输入得分列表和要选出的节点数；输出 host、top 列表、error；空列表返回 `"", nil, errEmptyPriorityList` | ✅ | 正确：只选一个 host，`count` 是 top 列表长度 |
| 10-2 最大堆 / `count` | 只选一个 host、返回 top N 用于报告；最大堆适合取最高分 | ✅ | 正确；`count` 只影响返回列表长度 |
| 10-3 同分蓄水池 | `1/cntOfMaxScore` 概率替换，保证同分节点等概率 | ✅ | 正确：避免总选第一个，均匀打散 |
| 10-4 `selectedIndex` 交换 | 交换后第一个是蓄水池选中的候选节点；host 是 string | ✅ | 正确；精确说 `selectHost` 返回 `sortedNodeScoreList[0].Name`，`schedulePod` 作为 `SuggestedHost` |

### 复述结果（2026-11-24）

1. 只选一个 host，`count` 是返回 top N 用于报告。✅
2. 交换后 `sortedNodeScoreList[0]` 是蓄水池选中的候选节点；`selectHost` 返回它的 `Name` 字符串作为 host。✅

**G30 / G31 → fixed。第 10 步通过。**

## 细颗粒第 11 步记录（2026-11-27）

对象：`assume`（[`schedule_one.go:946-963`](https://github.com/kubernetes/kubernetes/blob/v1.32.0/pkg/scheduler/schedule_one.go#L946)）、`Cache.AssumePod`（[`cache.go:361-374`](https://github.com/kubernetes/kubernetes/blob/v1.32.0/pkg/scheduler/backend/cache/cache.go#L361)）

### 本轮问答与判定

| 题 | 你的答案 | 判定 | 纠正 |
|---|---|---|---|
| 11-1 改哪个字段 | `assumed.Spec.NodeName = host`；cache 用 NodeName 定位节点 | ✅ | 对；`addPod` 用 `pod.Spec.NodeName` 找 `cache.nodes` |
| 11-2 AssumePod / addPod | 已存在返回 “pod is in the cache”；写了 `cache.nodes`、`moveNodeInfoToHead`、`podState` | 🟡 | 漏了 `n.info.AddPod(pod)`（节点资源账本）和 `cache.assumedPods.Insert(key)`（assume 标记）；`moveNodeInfoToHead` 只是 LRU |
| 11-3 删提名 | 不清理会导致资源重复使用 | ✅ | 下一轮 `addNominatedPods` 会把这个 Pod 再加进 NodeInfo，重复计资源 |
| 11-4 assume 与退账 | bind 异步耗时；失败用 `RunReservePluginsUnreserve` + `Cache.ForgetPod` | ✅ | 补充：Reserve/Permit 失败在 `schedulingCycle` 内联退账；bind 失败在 `handleBindingCycleError`；动作相同 |

### 追问结果（2026-11-27）

| # | 判定 | 要点 |
|---|---|---|
| 1 | 🟡 | 补了 `podStates` 和 `assumedPods.Insert(key)`，仍漏 `n.info.AddPod(pod)`（节点资源账本）；「等 TTL 过期」不准确：默认 `durationToExpireAssumedPod=0`，`cleanupAssumedPods` 不生效 |
| 2 | ✅ | Reserve/Permit 内联退账；Bind 走 `handleBindingCycleError` + `FailureHandler`；两个退账动作相同 |

### 追问结果（2026-11-27）

- `addPod` 的节点资源账本：`n.info.AddPod(pod)`；不加则不扣资源，后续可能超配。

**G32 → fixed。第 11 步通过。**

## 细颗粒第 12 步记录（2026-11-30，已通过）

对象：`bind`（[`schedule_one.go:965-979`](https://github.com/kubernetes/kubernetes/blob/v1.32.0/pkg/scheduler/schedule_one.go#L965)）、`bindingCycle`（[`:265-343`](https://github.com/kubernetes/kubernetes/blob/v1.32.0/pkg/scheduler/schedule_one.go#L265)）、`handleBindingCycleError`（[`:345-377`](https://github.com/kubernetes/kubernetes/blob/v1.32.0/pkg/scheduler/schedule_one.go#L345)）、`DefaultBinder.Bind`（[`default_binder.go:51-63`](https://github.com/kubernetes/kubernetes/blob/v1.32.0/pkg/scheduler/framework/plugins/defaultbinder/default_binder.go#L51)）

### 本轮问答与判定

| 题 | 你的答案 | 判定 | 纠正 |
|---|---|---|---|
| 12-1 `finishBinding` | 成功标 `bindingFinished` 防 TTL 清理误杀；成功 `FinishBinding`，失败 `Unreserve` + `ForgetPod` | ✅ | 补：失败路径最后还有 `FailureHandler` 把 Pod 放回队列 |
| 12-2 Extender 与插件顺序 | 先 `extendersBinding` 再 `RunBindPlugins`；`bind` 自身不发，`DefaultBinder` 走 POST | 🟡 | 二者是互斥短路：`bound=true` 时 `RunBindPlugins` 不执行（成功也跳过）；`IsIgnorable` 的 error 只 `continue` |
| 12-3 `DefaultBinder.Bind` | 未答 | — | 构造 `v1.Binding`（ns/name/uid + `Target{Node}`）；`Pods(ns).Bind` → `POST /api/v1/namespaces/{ns}/pods/{name}/binding`；失败 `framework.AsStatus(err)` |
| 12-4 失败退账 | `handleBindingCycleError` → `RunReservePluginsUnreserve` + `ForgetPod`；队列用 `MoveAllToActiveOrBackoffQueue` | 🟡 | `MoveAllToActiveOrBackoffQueue` 是广播 `EventAssignedPodDelete` 让其他 Pod 重评；Rejected 时 defer + 过滤自身；本 Pod 由 `FailureHandler` 放回队列 |

### 复述结果（2026-11-30）

1. `bound == true` 时不跑 `RunBindPlugins`。✅
2. `MoveAllToActiveOrBackoffQueue` 挪的是其他受影响的 Pod，不是失败 Pod 自己。✅

**G33 / G34 → fixed。第 12 步通过。**

## 追问复盘（2026-11-10 已答完）

## 追问复盘（2026-11-10 已答完）

| # | 结果 | 要点 |
|---|---|---|
| 追1 | ✅ fixed（G10 关闭） | 记账本是 `cache.go:67` 的 `assumedPods sets.Set[string]`；销账两条路：`AddPod`（成功，经过滤器把 Update 转译成 OnAdd）与 `ForgetPod`（失败）。三条出口全汇入 `removePod`（`cache.go:460`） |
| 追2 | ✅ fixed（G9 关闭） | `RunPermitPlugins` 不阻塞，只登记 `waitingPods` 后返回 Wait；阻塞发生在 `WaitOnPermit`（`framework.go:1514`），跑在 `schedule_one.go:120` 起的 binding goroutine 里 |

### 本轮新增已澄清事实

1. `FilteringResourceEventHandler.OnUpdate`（`staging/.../tools/cache/controller.go:313-326`）会把「过滤前 false → 过滤后 true」的 Update **转译成 OnAdd**。这就是「assumed 的 Pod 收到 Add 事件」的机制（见 `cache.go:532-533` 注释）。
2. `RemovePod`（`cache.go:546`）**不检查** `assumedPods`；`ForgetPod`（`cache.go:418-422`）**检查**。二者不对称是有意设计：前者代表外部事实删除，后者代表调度器主动退账。
3. `cleanupAssumedPods`（`cache.go:730`）默认**不生效**：`durationToExpireAssumedPod = 0`（`scheduler.go:58`），`ttl != 0` 条件不成立。
4. 删除事件有两个 handler：`deletePodFromCache`（`eventhandlers.go:376`）清 cache，`deletePodFromSchedulingQueue`（`:407`）清队列。
5. `schedulingCycle:231` 把 Permit 的 `Wait` 与 `Success` 同等对待；差别只在 `WaitOnPermit` 一侧。
6. 接口方法（如 `fwk.RunBindPlugins`）跳到 `interface.go` 的声明是正常的；实现在 `runtime/framework.go:1286`（`*frameworkImpl`）。
7. `bind`（`schedule_one.go:968`）**自身不发任何网络请求**：先试 extender（`extendersBinding`），再转给 `fwk.RunBindPlugins`（`framework.go:1286`）→ `DefaultBinder.Bind`（`default_binder.go:51`）→ `Pods(ns).Bind()`（`:58`）。
8. `FinishBinding`（`cache.go:376`）由 `defer` **总是执行**；不生效的是 `cleanupAssumedPods` 的删除动作。二者是两个独立开关。
9. `bindingFinished` = 绑定流程已结束；`deadline` = 允许 assumed 记账保留的截止时间。`ttl=0` 时 `deadline=nil` 且永不删除。

## 第 4 节复测结果（2026-11-10）

| # | 判定 | 缺口 |
|---|---|---|
| 1 | 🟡 模糊 | `Run` 只答出起 goroutine；漏 `SchedulingQueue.Run`（`scheduler.go:466`）与收尾 `Close`（`:476-480`）；入队链路完全未答（G1/G8） |
| 2 | 🟡 模糊 | 两个调用答对（`framework.go:1370` / `:1454`）；Wait 行为未答（G9） |
| 3 | ⬜ 空白 | 退账完全不清楚（`handleSchedulingFailure` @ `schedule_one.go:1023`）（G10） |

**结论**：三题全未过。随后通过 2 道追问 + 1 轮定点复测补齐 G9/G10（均已 fixed），G8 已答对可关。**G1 仍在，已升级 must-fix**（cache 与 queue 混用，出现 2 次以上）。

## 33 张卡状态

### Scheduler（T，16 张）

| 卡 | 名称 | 周次 | 状态 | 备注 |
|---|---|---|---|---|
| T0-1 | 让调度器说话 | 延后 | 🟡 有产出，未验收 | `logs/` 有 v=5 窗口与 describe；大模型核心区块后补验收 |
| T0-2 | 亲手制造一次 FailedScheduling | 延后 | 🟡 有产出，未验收 | `logs/08–10` + 失败矩阵；大模型核心区块后补验收 |
| T1-1 | 追一个 Pod 的一生 | W1 必做 | ✅ 已验收 | 粗颗粒、细颗粒第 2–12 步及终检完成；R2 按要求跳过并补充参考答案 |
| T1-2 | 找到那个 goroutine 的边界 | 后续弹性 | ⬜ 未开始 | 与 T1-1 第 4/12 步重叠，暂不排期 |
| T1-3 | 多个插件怎么合并成一个分数 | 后续弹性 | ⬜ 未开始 | 暂不排期 |
| T2-0 | 先把 kube-scheduler 编译出来 | 延后 | ⬜ 未开始 | 大模型核心区块后恢复 Scheduler 实践 |
| T2-1 | 第一个插件：只打一行日志 | 延后 | ⬜ 未开始 | 依赖 T2-0，Scheduler 实践恢复后再做 |
| T2-2 | 让分数真正决定 Pod 去哪 | 延后 | ⬜ 未开始 | 依赖 T2-0 / T2-1，Scheduler 实践恢复后再做 |
| T2-3 | 从软偏好升级成硬约束 | 延后 | ⬜ 未开始 | Scheduler 实践恢复后排期 |
| T2-4 | 给插件写单测 | 延后 | ⬜ 未开始 | Scheduler 实践恢复后排期 |
| T3-1 | Permit：手写简化版 gang | 延后 | ⬜ 未开始 | Scheduler 实践恢复后排期 |
| T3-2 | Unreserve：验证回滚幂等 | 后续弹性 | ⬜ 未开始 | Scheduler 实践恢复后排期 |
| T3-3 | CycleState：跨扩展点传状态 | 后续弹性 | ⬜ 未开始 | Scheduler 实践恢复后排期 |
| T4-1 | kwok 造 2000 节点压测 | 收口待排 | ⬜ 未开始 | |
| T4-2 | 一页纸压测报告 | 收口待排 | ⬜ 未开始 | |
| T5-1 | 一篇能发出去的文章 | 收口待排 | ⬜ 未开始 | |

状态图例：⬜ 未开始 / 🔄 进行中 / 🟡 有产出未验收 / ✅ 已验收。

### Volcano（V，8 张）

| 卡 | 名称 | 周次 | 状态 |
|---|---|---|---|
| V0-1 | 先确认它到底是不是 kube-scheduler 的 fork | W5 必做 | ⬜ 未开始 |
| V0-2 | 在集群里看一次真实的 gang 调度 | W5 必做 | ⬜ 未开始 |
| V0-3 | 排一次真实的调度失败（排障表） | W5 必做 | ⬜ 未开始 |
| V1-1 | 三抽象：Job / PodGroup / Queue | W6 必做 | ⬜ 未开始 |
| V1-2 | Session 机制 | W6 必做 | ⬜ 未开始 |
| V2-1 | gang 判定（对照 T3-1） | W6 必做 | ⬜ 未开始 |
| V2-2 | Queue 配额 | W7 必做 | ⬜ 未开始 |
| V3-1 | 给 Volcano 写 plugin | W7 必做 | ⬜ 未开始 |

### 大模型框架（M，13 张 · 平台实操增强版）

| 卡 | 名称 | 排期 | 状态 | 备注 |
|---|---|---|---|---|
| M0-1 | 让 vLLM 吐出第一个 token | 12/03–12/06 | ✅ 已完成 | Console 平台部署手册 `docs/DEEPSEEK_VLLM_DEPLOYMENT.md`，TP=1 基线已在 M0-2 补齐 |
| M0-2 | 打开张量并行 | 12/03–12/06 | ✅ 已完成 | H200 ×2 实测 TP=1 vs TP=2 完成，见 `docs/worksheet-M0-2-tensor-parallel.md` |
| M1-1 | PagedAttention 到底解决了什么 | 12/07–12/08 | ✅ 已完成 | 对比图 + `kv_alloc_sim.py` 模拟完成，见 `docs/worksheet-M1-1-paged-attention.md` |
| M1-2 | 找到吞吐的拐点（Roofline & Preemption） | 12/10 概念 / 12/19 实操 | 🔄 进行中 | 本周值班周先填 `docs/worksheet-M1-2-throughput-knee.md` 概念题；下周 H200 收紧显存预算压测 |
| M1-3 | KV Cache 显存精算与推理特性调优 | 12/11 原理 / 12/19 实操 | ⬜ 未开始 | MHA/GQA/MLA 公式 + Chunked Prefill / APC 对比（与 M1-2 复用服务） |
| M1-4 | 推理引擎对比：vLLM vs SGLang | W2（12/21–12/27） | ⬜ 未开始 | RadixAttention 原理 + Console 平台部署 SGLang 高前缀复用实测 |
| M1-5 | PD 分离与 KV Transfer | W2（12/21–12/27） | ⬜ 未开始 | 平台级 PD 分离拓扑图（可选双实例 1P1D Demo） |
| M2-0 | 训练显存四巨头与 ZeRO/FSDP | 12/12–12/13（值班周） | ⬜ 未开始 | 纯推导：7B/70B 显存账本 + FSDP 通信量 |
| M2-1 | 5D 并行全景与网络拓扑映射 | W2（12/21–12/27） | ⬜ 未开始 | DP/TP+SP/PP/CP/EP + 集群 RoCE/IB 监控映射表 |
| M2-2 | 16 卡跨机分布式训练 + Profiler | W3 原理 / W4 实操 | ⬜ 未开始 | 2 机 × 8 卡 H200：先跑合成数据最小 DDP/FSDP，抓 NCCL 日志与 Overlap Trace |
| M2-3 | 训练效率（MFU）与 Checkpoint 代价 | W3 原理 / W4 实操 | ⬜ 未开始 | 复用 M2-2 任务测 Ckpt 耗时与 DCGM GPU 利用率跌落 |
| M3-1 | 训推负载对调度的真实要求 | W3（12/28–01/03 值班周） | ⬜ 未开始 | 推理 + 训练需求 → K8s/Volcano/网络/存储落点总表 |
| M3-2 | 内部平台端到端会师 | W4（01/04–01/10） | ⬜ 未开始 | 推理上线基线 + 16 卡 RJob/Volcano 调度时间线与排障闭环 |

> 当前优先推进 M 系列；V 系列与 Scheduler 实践维持待办，按滚动计划后续安排。

## T1-1 内部进度

- [x] 产出物形式核对：36 节点、位置齐全、三要素齐全
- [x] 第 1 步编排（`schedule_one.go:65`）
- [x] 函数字段机制：`NextPod = podQueue.Pop`；`SchedulePod` / `FailureHandler` 是字段
- [x] **粗颗粒 6 阶段口述（2026-11-12 通过）**
- [x] 细颗粒第 2 步（`schedulingCycle`，2026-11-15 通过）
- [x] 细颗粒第 3 步（`schedulePod`，2026-11-18 通过）
- [x] 细颗粒第 4 步（`findNodesThatFitPod`，2026-11-22 通过）
- [x] 细颗粒第 5 步（`RunPreFilterPlugins`，2026-11-22 通过）
- [x] 细颗粒第 6 步（`findNodesThatPassFilters`，2026-11-24 通过；第 7 步 nominated pods 两轮并入本步）
- [x] 细颗粒第 8 步（`prioritizeNodes`，2026-11-24 通过）
- [x] 细颗粒第 9 步（`RunScorePlugins`，2026-11-24 通过）
- [x] 细颗粒第 10 步（`selectHost`，2026-11-24 通过）
- [x] 细颗粒第 11 步（`assume`，2026-11-27 通过）
- [x] 细颗粒第 12 步（`bind`，2026-11-30 通过）
- [x] 终检：不看图口述完整链路（已完成；R2 按要求跳过，参考答案已补齐）

## 盲区台账

| 编号 | 盲区 | 状态 |
|---|---|---|
| G1 | 把 `NextPod` 当「入队」；cache 与 queue 混用 | fixed（2026-12-02，已复述 cache / queue 职责） |
| G2 | 选节点整段缺失（`ScheduleOne` 后直接跳到 `assume`） | fixed（2026-12-02，已复述 0/1/多可行节点分支） |
| G3 | 把 `handleBindingCycleError` 当主干 | fixed（2026-12-02，已澄清失败分支及其他 Pod 重新评估） |
| G4 | 把 `NewCycleState` 当 PreFilter / 认为它让 Pod 进 activeQ | fixed（2026-12-02，已澄清为插件间的 cycle 状态存储） |
| G5 | 不清楚 `SchedulingQueue.Done` 的语义 | fixed（2026-12-02，已复述） |
| G6 | 失败出口函数名说错 | fixed（2026-12-02，已复述 goroutine 调用顺序） |
| G7 | 不理解 `FailureHandler` / `SchedulePod` 是函数字段 | fixed |
| G8 | 认为 `Scheduler.Run` 负责收集待调度 Pod | fixed（本轮第 1 题答对） |
| G9 | 阶段 3 跳过 Reserve / Permit | fixed（追2） |
| G10 | 认为拆分绑定周期是为了避免「绑定失败却写入」 | fixed（追1） |
| G11 | 把 `FinishBinding` 当成「集群可见」标志 | fixed（2026-11-12） |
| G12 | PreFilter/Score 被当成独立阶段 | fixed（2026-11-12） |
| G13 | 误以为 `assume` 失败后要 `ForgetPod` | fixed（2026-11-15） |
| G14 | 误以为 `Permit` 失败不退账（与 `assume` 弄反） | fixed（2026-11-15） |
| G15 | 不知道 `DeepCopy` 的必要性 | fixed（2026-11-15） |
| G16 | 不知道 `ErrNoNodesAvailable` 与 `FitError` 会导致「是否抢占」的分叉 | fixed（2026-11-18） |
| G17 | 误以为 trace 需要 `-v=4`；混淆 trace（耗时）与 `FitError`（原因） | fixed（2026-11-18） |
| G18 | 把 `PreFilterResult.AllNodes()` 当成「所有节点通过 Filter」 | fixed（2026-11-22） |
| G19 | PreFilter `Rejected` 分支漏 `SetAbsentNodesStatus` / `AddPluginStatus` / 返回值 | fixed（2026-11-22） |
| G20 | `nextStartNodeIndex` 公式漏 `% len(allNodes)` | fixed（2026-11-22） |
| G21 | `PreFilterResult.Merge` 两个非 AllNodes 时取并集 | fixed（2026-11-22） |
| G22 | 把提前 cancel 当成不影响结果；不清楚有 Scoring 时会漏掉未扫描的高分节点 | fixed（2026-11-24，已复述） |
| G23 | 两轮 Filter 的精确顺序未说全：第一轮加提名 Pod、第二轮不加、两轮都过 | fixed（2026-11-24，已复述） |
| G24 | 把 Extender 打分的锁保护对象说成 `prioritizedList`；实际保护共享 map `allNodeExtendersScores` | fixed（2026-11-24，已复述） |
| G25 | 把 `prioritizeNodes` 的失败返回说成 `*Status`；实际是 `(nil, status.AsError())` | fixed（2026-11-24，已复述） |
| G26 | 认为 Extender 的 `Prioritize` 不会失败；实际错误被忽略（V5），调度继续 | fixed（2026-11-24，已复述） |
| G27 | 把 `pluginToNodeScores` 说成「单个节点里的各插件得分」；实际是 `map[插件名] -> 所有节点的分数列表` | fixed（2026-11-24，已复述） |
| G28 | 把 `SkipScorePlugins` 的来源说成 Filter / 单节点短路；实际由 `RunPreScorePlugins` 写入 | fixed（2026-11-24，已复述） |
| G29 | 把 `RunScorePlugins` 的错误分支说成「打印 error / cancel 当前插件 / 下一个 chunk 前退出」；实际是 errCh + cancel ctx，当前 checkNode 立即返回 | fixed（2026-11-24，已复述） |
| G30 | 把 `selectHost` 的 `count` 当成「选出多个 host」；实际只选一个 host，`count` 是 top 列表长度 | fixed（2026-11-24，已复述） |
| G31 | 没答到 `sortedNodeScoreList[0]` 必须是最终 host 的契约；交换是为把蓄水池选中的节点放到首位 | fixed（2026-11-24，已复述） |
| G32 | `addPod(assume=true)` 漏 `n.info.AddPod(pod)` / `assumedPods.Insert(key)` | fixed（2026-11-27，已复述） |
| G33 | 把 `bind` 的 `extendersBinding` 与 `RunBindPlugins` 当成串行关系；实际 `bound=true` 时短路，插件链不执行 | fixed（2026-11-30，已复述） |
| G34 | 把 `MoveAllToActiveOrBackoffQueue` 当成「挪失败 Pod 自己」；实际广播事件让其他 Pod 重评，本 Pod 由 `FailureHandler` 放回 | fixed（2026-11-30，已复述） |

## 会话日志

- **2026-11-07**：首次验收 T1-1。判完第 1 步 1-1 / 1-2 / 1-3；函数字段机制复测 A/B 通过（G7 关闭）；C/D 因粒度过细暂缓。
- **2026-11-09**：粒度改为先粗后细；生成 6 阶段主干；把任务包整理为自包含仓库并推送。同日补充 V（8 张）与 M（9 张）两条线路线图，仓库覆盖 33 张卡。
- **2026-11-09（续）**：完成粗颗粒 A/B/C，三题均判 🟡；新增 G8–G10；给出 3 道复测题。
- **2026-11-10**：克隆学习仓库到 `scheduler/scheduler/`。完成 `pkg/scheduler/` 三个核心文件的注释汉化（原地追加中文，不增删行，行数保持 589 / 1134 / 665）。由 `go build` 与 gofmt 验证通过；76 处文档行号引用经脚本全量核验仍有效。
- **2026-11-10（续）**：做第 4 节复测 3 题，判 🟡/🟡/⬜，均未过。追1 问「靠什么反查占坑」、追2 问「Permit Wait 是否阻塞主循环」，待答。
- **2026-11-10（末）**：追1/追2 均已答完并 fixed，G9/G10 关闭；G8 本轮答对也关闭。追1 过程中额外澄清了 assume 记账的三条出口、`FilteringResourceEventHandler` 把 Update 转译成 OnAdd 的机制、`RemovePod` 与 `ForgetPod` 的不对称、`cleanupAssumedPods` 默认不生效。G1（cache/queue 混用）本轮再现，升级 must-fix。
- **2026-11-12**：§4 的 A/B/C 第 3 次重测。首轮 B-3 误把 `FinishBinding` 当可见标志（G11 🔴），追问后修正为 `default_binder.go:58`；再确认 `bind` 自身不发请求后 G11 关闭。G12（PreFilter/Score 阶段归属）也修正。**粗颗粒 6 阶段层通过。** 同步生成 `docs/T1-1-pod-lifecycle-6stages.md`。
- **2026-11-13**：开细颗粒第 2 步（`schedulingCycle`）。`SchedulePod` 失败不退账、`Wait` 必须排除两项答对；但 `assume` 失败误答为「要清理缓存」、`Permit` 失败误答为「不退账」，两处弄反，新增 G13/G14（🔴），`DeepCopy` 原因未知记 G15（⬜）。待答 3 道复测题。
- **2026-11-15**：本机重新拉取 v1.32.0 源码。`eventhandlers.go` / `scheduler.go` / `schedule_one.go` 三个带注释的版本已还原为干净源码，带注释版本备份在本地 `.local-backup/`（未入库）。`pkg/scheduler` 与模块缓存逐文件一致，文档行号恢复有效。
- **2026-11-15（续）**：整理 `docs/SCHEDULER_STUDY_GUIDE.md`（T1-1 汇编版）。用模块缓存 `k8s.io/kubernetes@v1.32.0` 全量核对行号，修正旧记录中 6 处引用（`go func` 121→120、`handleSchedulingFailure` 1053→1023、单节点短路 437→438、`addPodToCache` 215→203、`RunReservePluginsUnreserve` 1298→1414、Score 并发粒度表述）。顺带补查 T0-2 交付物：`FailedScheduling` 消息由 `framework/types.go:520` + `FitError.Error()`（`:543-593`）拼出。
- **2026-11-15（晚）**：重做三个核心文件的注释汉化（`scheduler.go` / `schedule_one.go` / `eventhandlers.go`）。译文挂在每个英文注释块最后一行，行数保持 589 / 1134 / 665，49 / 95 / 28 个注释块全部覆盖。`gofmt -l` 无输出、`go build ./pkg/scheduler/` 通过、逐行前缀校验 0 违例。干净原件存 `.local-backup/clean/`，同版本备份已更新到 `.local-backup/`。
- **2026-11-15（夜）**：把汉化扩到 9 个核心文件（新增 `cache.go` / `scheduling_queue.go` / `framework/interface.go` / `framework/types.go` / `framework/runtime/framework.go` / `default_binder.go`），共 792 个注释块、8535 行，行数全部不变。新增 `scripts/annotate_comments.py`（单文件列块/应用/校验）、`scripts/apply_annotations.py` + `apply-annotations.sh/.ps1`（按 manifest 一键恢复）、`scripts/annotations/`（9 份译文映射）。校验：9 个文件 `--check` 全过、`gofmt` 无输出、`go build ./pkg/scheduler/...` 通过、映射重放与当前文件逐字节一致。
- **2026-11-15（学习收口）**：完成细颗粒第 2 步复测：`assume` 失败不退账 ✅、`Reserve`/`Permit` 失败退账 ✅、`DeepCopy` 防 informer 污染 ✅。G13/G14/G15 关闭。生成复盘笔记 `docs/review-2026-11-15.md`。
- **2026-11-16**：开细颗粒第 3 步（`schedulePod`）。三题均 🟡：`ErrNoNodesAvailable`/`FitError` 的区分判断对但未答抢占分支；`EvaluatedNodes` 公式只猜出一半；trace 日志级别说成需要 `-v=4`（实际 `klog.Info` V0）。新增 G16/G17。顺带修正 `go func` 行号 121→120。
- **2026-11-18（第 3 步复测）**：Q1 ✅；Q2 🟡（漏默认 PostFilter/抢占、`EvaluatedNodes=0`）；Q3 🟡（默认级别与 V3/V4 说错，G17 复现，升级 must-fix）。待答 2 道追问。
- **2026-11-18**：本机拉取远端最新 `03ea59b`，同步第 3 步记录；再次用模块缓存恢复 9 个核心文件为干净 v1.32.0，`pkg/scheduler` 与模块缓存逐文件一致。注释映射保留在 `scripts/annotations/`。
- **2026-11-18（第 3 步收口）**：追问答完；纠正最终 Status 为 `NewStatus(Unschedulable).WithError(err)`（`:188`），`WithPlugin` 在 `RunPostFilterPlugins`（`framework.go:961`）；确认 trace 默认阈值与 V3/V4 关系。G16/G17 关闭，第 3 步通过。
- **2026-11-18（复盘）**：生成 `docs/review-2026-11-18.md`，覆盖 `schedulePod` 四短路、`ErrNoNodesAvailable`/`FitError`、trace vs FitError、PreFilter/Filter/PostFilter 分工。
- **2026-11-22（第 4 步复测）**：4-3 ✅；4-1/4-2/4-4 🟡。新增 G18（AllNodes 语义）、G19（Rejected 分支不完整）、G20（游标公式漏取模）。待答 3 道追问。
- **2026-11-22（第 4 步收口）**：3 道追问全 ✅；G18/G19/G20 关闭，第 4 步通过。
- **2026-11-22（第 5 步复测）**：5-1/5-2/5-4 ✅；5-3 Merge 的「两个 false」答成并集，应为交集。新增 G21。待答 1 句复述。
- **2026-11-22（第 5 步收口）**：Merge 复述正确（两个 false → 交集）；G21 关闭，第 5 步通过。
- **2026-11-22（A 计划）**：重排 `plan/daily-plan.md`：补课周 11/23–11/29 收口 T1-1 + T2；W3 从 11/30 开始，W8 到 01/10。今天的进度与全部注释汉化同步到 GitHub。
- **2026-11-18（练习）**：新增 `docs/worksheet-T1-1-flowchart.md`，把 6 阶段、`ScheduleOne` 分叉、`schedulePod` 四短路、PreFilter/Filter/PostFilter 做成填空图。
- **2026-11-18（流程规范）**：固化「每步开始先给填空版组件流程图」到 skill / `AGENTS.md`；worksheet 增加第 4 步 `findNodesThatFitPod` 的图 5（PreFilter 三种 Status / NominatedNode / Diagnosis）。
- **2026-11-22**：把汉化扩到调度器全部非测试源码：`pkg/scheduler/**`、`cmd/kube-scheduler/**`、`staging/k8s.io/kube-scheduler/**`，共 124 个文件、34,144 行、3,032 个注释块（3,033 条译文）。映射写入 `scripts/annotations/` 并登记到 manifest；`apply_annotations.py` 增加只读文件处理与「已汉化也校验」。验收：124 个文件 `--check` 全过、`gofmt` 无输出、`go build ./pkg/scheduler/... ./cmd/kube-scheduler/...` 通过、行数与 v1.32.0 上游逐文件一致。
- **2026-11-22（全量）**：按要求扩到该目录下所有 Go 文件与所有注释：177 个文件（含 52 个 `_test.go`）、83,979 行、4,012 个注释块 + 152 条行尾注释 + 6 处 `/* ... */` 块注释。`annotate_comments.py` 增加 `--scope all`；新增 `apply_block_comments.py` 与 `block_comments.json`；`--check` 改为去注释后比较代码。验收：177 个文件 `--check --scope all` 全过、块注释 0 缺失、`gofmt` 无输出、`go build` 通过、`go test -run '^$'` 全部测试包可编译、行数与 v1.32.0 上游一致。

- **2026-11-24**：完成细颗粒第 6 步 `findNodesThatPassFilters`（含 nominated pods 两轮）。6-1 / 6-2 细节判 🟡 并纠正；6-3 / 6-4 复述通过；G22 / G23 fixed。下一步第 8 步 `prioritizeNodes`。
- **2026-11-24（续）**：完成细颗粒第 8 步 `prioritizeNodes`。8-1 / 8-3 / 8-4 复述通过；8-2 的 `selectHost` 同分抽样留到第 10 步复测；G24–G26 fixed。下一步第 9 步 `RunScorePlugins`。
- **2026-11-24（续2）**：完成细颗粒第 9 步 `RunScorePlugins`。三阶段并发粒度、`pluginToNodeScores` 不加锁、NormalizeScore / 权重阶段、错误分支均复述通过；G27–G29 fixed。下一步第 10 步 `selectHost`。
- **2026-11-24（续3）**：完成细颗粒第 10 步 `selectHost`。输入输出、同分蓄水池、`count` 语义、`selectedIndex` 交换均复述通过；G30 / G31 fixed。下一步第 11 步 `assume`。
- **2026-11-27（第 11 步复测）**：11-1/11-3/11-4 ✅；11-2 🟡（漏 `n.info.AddPod` 与 `assumedPods.Insert`）。新增 G32。待答 2 道追问。
- **2026-11-27（第 11 步追问）**：第 2 题 ✅；第 1 题补了 `podStates` / `assumedPods`，仍漏 `n.info.AddPod(pod)`；TTL 说法不准确。待答 1 句。
- **2026-11-27（第 11 步收口）**：`n.info.AddPod(pod)` 与超配后果答对；G32 关闭，第 11 步通过。
- **2026-11-30（第 12 步）**：完成细颗粒第 12 步 `bind`。12-1 / 12-4 主干 ✅；12-2 漏 Extender 短路、12-4 误读 `MoveAllToActiveOrBackoffQueue` 语义；`DefaultBinder.Bind` 未答，已给出。两点复述通过，G33 / G34 fixed。**细颗粒 12 步全部通过，下一步终检口述。** 同期重写 `docs/GIT_GUIDE.md` 为新手全指南并推送。
- **2026-12-02（终检完成）**：R1 完整六阶段口述通过；R3 的 G1–G6 全部收口。R2 函数用途与失败交接已完成部分复述与纠正；用户要求跳过剩余复述，已补充 `ScheduleOne` / `assume` / `bindingCycle` 参考答案，不记作独立复述通过。用户确认完整口述已完成，T1-1 终检结束。
- **2026-12-03（学习重心切换）**：按用户决定暂停 Scheduler 实践，先回到大模型框架线。12/03–12/06 排 M0-1 / M0-2 / M1-1；12/07–12/13 排 M1-2 / M2-1 并留缓冲；12/14–12/20 排 M2-2 / M2-3 / M3-1。当前至少 8 张 GPU 可用，M0-2 只对比 TP=1 与 TP=2。T0/T2 保持未完成并延期，M3-2 等 Volcano/Scheduler 实践后再安排。
- **2026-12-10**：重新拉取远端到 `1431086`（远端领先 16 个提交；本地旧进度与 worksheet 已 stash 并备份到 `.local-backup/pre-pull-2026-12-09/`）。按远端恢复为 M0-2 当前进度；同步 `AGENTS.md`、`docs/ANTIGRAVITY_HANDOFF.md` 与 Antigravity 技能记录。
- **2026-12-10（续）**：核对远端实际交付物，将 `M0-2` / `M1-1` 更新为已完成、入口切到 `M1-2`；结合本周值班周（12/07–12/13）与内部 Console 平台 8–16 卡 H200 条件，将 `plan/lm-roadmap.md` 扩容至 13 张平台实操增强卡（补齐 KV 精算/Chunked Prefill/SGLang/PD 分离/显存四巨头与 ZeRO-FSDP/5D 并行 CP-EP/16 卡跨机训练与 Profiler），并滚动重排 `plan/daily-plan.md`（拆散周末实操防过载、修正 H200 7B 拐点实验设计）。

## 更新规则

每次会话结束必须更新四处：

1. 「最近更新」日期。
2. 「下次入口」。
3. 「T1-1 内部进度」的勾选状态。
4. 新增/关闭的盲区，以及「会话日志」追加一行。
