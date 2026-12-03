# T1-1 流程图填空练习（自己填细节）

> 用途：不看书，先把图里的 `填「...」` 补上，再对照答案。图只是骨架，细节由你填。
> 规则：每个空都按「输入 / 输出 / 失败谁处理」三样写；填不出就写「断了」，不要猜。
> 对照答案：`docs/SCHEDULER_STUDY_GUIDE.md`、`docs/review-2026-11-18.md`、`docs/SCHEDULER_CALLCHAIN.md`。
> 后续每一步的流程图都追加到本文档（图 8、图 9……），不要只留在聊天里。

- 当前进度：T1-1 终检已完成；R1/R3 通过，R2 按要求补充参考答案后跳过
- 最近整理：2026-12-03（新增「盲区补录」：失败分类、NominatedNodeName、numNodesToFind、PreScore / Extender、Reserve、PreBind / Permit / 队列、cache 资源账本、profile 调用链；附录 A / B / C 已落正文，C 为浅拷贝 vs 深拷贝专章）


## 目录

- 图 1：主干 6 阶段
- 图 2：ScheduleOne 同步 / 异步
- 图 3：schedulePod 四个短路口
- 图 3-1：失败分类与 PodCondition
- 图 4：PreFilter / Filter / PostFilter
- 图 5：第 4 步 findNodesThatFitPod
- 图 5-4：NominatedNodeName 读写点
- 图 6：第 5 步 RunPreFilterPlugins
- 图 7：第 6 步 findNodesThatPassFilters
- 图 7-4：numNodesToFind 与 Extender / Filter
- 图 8：第 8 步 prioritizeNodes
- 图 8-3：PreScore 与 Extender 来源
- 图 9：第 9 步 RunScorePlugins
- 图 10：第 10 步 selectHost
- 图 11：第 11 步 assume
- 图 11-2：Reserve
- 图 12：第 12 步 bind
- 图 12-4 ~ 12-8：PreBind / Permit / finishBinding / 失败重入队
- 附录 A：NextPod 阻塞点
- 附录 B：cache 与 NodeInfo 资源账本
- 附录 C：浅拷贝 vs 深拷贝
- 附录 D：profile → NodeResourcesFit 调用链
- 附录 E：队列状态总表
- 填空表
- 自查清单
- 用法
- 怎么改图

## 图 1：主干 6 阶段（粗颗粒）

```mermaid
graph TD
  A["0 入队：填「谁把 Pod 放进 activeQ」"] --> B["1 出队：填「哪个函数取 Pod」"]
  B --> C["2 选节点：填「三个子步骤」"]
  C --> D["3 占坑/预留：填「三个函数」"]
  D --> E["4 绑定：填「异步边界行号 + 谁写 apiserver」"]
  E --> F["5 收尾：填「finishBinding 做什么」"]
  C -->|"0 个可行节点"| P["填「走 PostFilter 还是直接失败」"]
  D -->|"Reserve 或 Permit 失败"| R["填「退哪两笔账」"]
```

## 图 2：`ScheduleOne` 的同步 / 异步分叉

```mermaid
sequenceDiagram
  participant M as 主 goroutine
  participant S as schedulingCycle
  participant B as binding goroutine
  M->>S: 填「调用所在行号」
  S-->>M: 填「返回哪三个值」
  alt 失败
    M->>M: 填「调用哪个 Handler，退账吗」
  else 成功
    M->>B: 填「哪一行起 goroutine」
    B->>B: 填「bindingCycle 的 4 个步骤」
  end
```

## 图 3：`schedulePod` 的四个短路口（重点）

```mermaid
graph TD
  A["schedulePod 开始"] --> B{"UpdateSnapshot 成功？"}
  B -->|"否"| B1["填「返回什么，谁处理，退账吗」"]
  B -->|"是"| C{"快照节点数 == 0？"}
  C -->|"是"| C1["填「哪个 error，会不会抢占」"]
  C -->|"否"| D["findNodesThatFitPod"]
  D --> E{"可行节点数"}
  E -->|"0"| E1["填「返回什么，PostFilter 做什么，最终 Status」"]
  E -->|"1"| E2["填「跳过哪两个阶段，为什么安全」"]
  E -->|">=2"| E3["填「prioritizeNodes 和 selectHost 各返回什么」"]
```

### 3-1 失败分类与 PodCondition（盲区补录 · 2026-12-03）

> 这一节回答三个问题：`selectHost` 成功时 err 是否为 nil；非 FitError 从哪来；`SchedulerError` 这个 condition 在哪写、谁写。

`schedulePod` 的失败出口只有三类（`k8s-v1.32.0/pkg/scheduler/schedule_one.go:411`）：

| 触发条件 | err 具体类型 | `schedulingCycle` 处理 | 最终 Status.Code | `handleSchedulingFailure` reason | 指标 | 会不会抢占 |
|---|---|---|---|---|---|---|
| 快照节点数为 0 | `ErrNoNodesAvailable` | `:153-155` | `UnschedulableAndUnresolvable` | `Unschedulable` | `PodUnschedulable` | 不会 |
| 有节点但 0 个可行 | `*framework.FitError` | `:158` 断言成功 → 跑 PostFilter `:175` | `Unschedulable` | `Unschedulable` | `PodUnschedulable` | 会（有 PostFilter 时） |
| 其它错误 | 普通 error / 插件 Error | `:159-161` 断言失败 → `framework.AsStatus(err)` | `Error` | `SchedulerError` | `PodScheduleError` | 不会 |

“其它错误”包括：PreFilter / Filter 插件返回 `Error`、`RunScorePlugins` / `prioritizeNodes` 失败、`selectHost` 拿到空列表（`errEmptyPriorityList`，`schedule_one.go:874-876`）、Extender 调用失败等。

**问题 1：`selectHost` 成功时 err 一定是 nil 吗？**
是。`selectHost` 只有列表为空才返回 error（`:874-876`），成功时返回 `(host, topN, nil)`；`schedulePod` 把它原样返回（`:451-458`），所以 `schedulingCycle:148` 收到的 err 为 nil，根本不会进入 `:149` 的失败分支。
补充：若可行节点只有 1 个，`schedulePod` 直接返回（`:438-443`），连 `selectHost` 都不会调用。

**问题 2：非 FitError 为什么会导致 `SchedulerError`？**
`status.IsRejected()` 只认 `Unschedulable`、`UnschedulableAndUnresolvable`、`Pending` 三种 code（`k8s-v1.32.0/pkg/scheduler/framework/interface.go:369-372`）。`framework.AsStatus(err)` 产生的是 `Error` code，`IsRejected() == false`，于是 `handleSchedulingFailure` 选 `PodReasonSchedulerError`（`schedule_one.go:1035-1038`），指标记 `PodScheduleError`（`:1043-1044`）。这就是 SRE 区分“集群装不下（Unschedulable）”和“调度器 / 插件坏了（SchedulerError）”的依据。

**问题 3：失败分支的 PodCondition 从哪来？**
不是从 Pod 里读出来的，是调度器**现场构造**的：
1. `handleSchedulingFailure` 构造 `v1.PodCondition{Type: PodScheduled, Status: False, Reason: reason, Message: errMsg}`（`schedule_one.go:1100-1105`）；
2. `errMsg` 来自 `status.Message()`（`:1049`）；
3. 交给 `updatePod`（`:1120-1133`）做 `podStatusCopy := pod.Status.DeepCopy()` + `podutil.UpdatePodCondition` + `util.PatchPodStatus` 写回 apiserver；
4. 写之前会从 informer 取一次 `cachedPod`（`:1062-1063`），用途是判断“是否已经被别的路径绑定成功”（`:1070-1072`），而不是取 condition。

所以你在 `kubectl describe pod` 看到的 `SchedulerError` / `Unschedulable`，来源就是这里构造的 condition。

## 图 4：PreFilter / Filter / PostFilter

```mermaid
graph TD
  P["PreFilter：填「跑n次，范围主要是nodeaffinity」"] --> P1["填「PreFilterResult过滤掉UnschedulableAndUnresolvable和unSchedulable的状态的节点，剩余的即是通过prefilter的可以进行filter的节点」"]
  P1 --> F["Filter：填「n次，并行」"]
  F --> F1["填「第一个失败怎么办，原因写哪」"]
  F1 --> G{"可行节点数 > 0？"}
  G -->|"是"| S["填「下一步做什么」"]
  G -->|"否"| PF["PostFilter：填「什么时候跑」"]
  PF --> PF1["填「DefaultPreemption 做什么，返回什么 Status」"]
```

### 图 4 校对

- PreFilter **跑 1 次**（不是 n 次）；它先于节点遍历。
- `PreFilterResult.NodeNames` 缩小的是**候选节点集**，不是「过滤状态」；被排除的节点标成 `UnschedulableAndUnresolvable`。
- Filter 才是逐节点、并行。

## 图 5：第 4 步 `findNodesThatFitPod`（已完成）

### 5-1 主流程与 PreFilter 的三种 Status

```mermaid
graph TD
  A["findNodesThatFitPod 开始"] --> B["allNodes = snapshot 节点列表"]
  B --> C["RunPreFilterPlugins"]
  C --> D{"PreFilter Status"}
  D -->|"Success"| E{"preRes.AllNodes()?"}
  D -->|"Rejected"| R["不知道是啥？return nil, diagnosis, nil？因为它是没通过prefilter但是被插件拒绝了"]
  D -->|"Error"| X["填：返回return nil, diagnosis, s.AsError()？这种情况是feasiblenodes=0？"]
  E -->|"true"| F["nodes = allNodes"]
  E -->|"false"| G["填：nodes = append(nodes, nodeInfo),这里为什么会存在没有在快照里面的节点？"]
  F --> H["findNodesThatPassFilters（并行）"]
  G --> H
  H --> I["填：nextStartNodeIndex只会用于并行检查节点，给fesibleNodes轮转获取节点，保证不同pod扫描起点不同"]
  I --> J["findNodesThatPassExtenders"]
  J --> K["填：return feasibleNodesAfterExtender, diagnosis, nil？extender过滤后会把候选集收缩"]
```
PS：
假设候选节点 1000 个，本轮只需要找 100 个可行节点：
第一轮：第 1 个 Pod 0 ~ 99 100（游标位置）
第二轮：第 2 个 Pod 100 ~ 199 200

为什么需要这样
因为 Filter 是提前停止的：找到足够多的可行节点后就不再继续扫描。
如果每个 Pod 都从 0 开始扫，那么排在后面的节点可能永远轮不到被检查，导致节点利用率不均。游标轮转让扫描窗口在不同 Pod 之间错开，长期看每个节点都有机会被检查。

### 5-1 校对（你填的三处）

1. **Rejected 分支**：完整动作是 `SetAbsentNodesStatus(s)` + `PreFilterMsg = s.Message()` + `AddPluginStatus(s)`，然后 `return nil, diagnosis, nil`。不返回 error，是因为「拒绝」是正常的不可调度，不是故障；下游才能生成 `FitError` 并跑 PostFilter。
2. **Error 分支**：返回 `s.AsError()` 对，但**不是「feasibleNodes=0」**。它是插件执行出错，`schedulePod` 把 error 往上抛，`schedulingCycle` 走 `AsStatus` → Error，**不会抢占**。
3. **NodeNames 里为什么会有快照中不存在的节点**：`PreFilterResult` 是插件算出来的，可能包含已删除/过期/拼错的节点名；`snapshot.Get` 失败就跳过，剩下的节点统一标成 `UnschedulableAndUnresolvable`。

### 5-2 `NominatedNodeName` 提前返回

```mermaid
graph TD
  A{"NominatedNodeName 非空？"} -->|"是"| B["evaluateNominatedNode"]
  B --> C["执行findNodesThatPassFilters以及findNodesThatPassExtenders"]
  C --> D{"feasibleNodes 非空？"}
  D -->|"是"| E["return feasibleNodes, diagnosis, nil，就跳过了所有node的filter，直接调度该pod到该节点"]
  D -->|"否"| F["继续全量扫描"]
  A -->|"否"| F
```

### 5-3 `Diagnosis` 的五个字段

> `Diagnosis` 是跨阶段的共享失败账本：PreFilter / Filter / Extender / Reserve·Permit / PostFilter 都往里写，最后由 `FitError.Error()` 汇总成事件。

| 字段 | 谁写 | 什么时候写 | 谁读 |
|---|---|---|---|
| `NodeToStatus` | PreFilter / Filter / Extender / Reserve·Permit / bindingCycle | 节点或整批节点被拒时 | `FitError.Error()`、`DefaultPreemption`、`EvaluatedNodes` |
| `UnschedulablePlugins` | PreFilter 返回值 / `AddPluginStatus` / Extender | 插件返回 `Unschedulable` / `Unresolvable` 时 | `handleSchedulingFailure` → `podInfo` → 队列重试 |
| `PendingPlugins` | `AddPluginStatus` | 插件返回 `Pending` 时 | 同上 |
| `PreFilterMsg` | `findNodesThatFitPod` | PreFilter 拒绝 Pod 时 | `FitError.Error()` |
| `PostFilterMsg` | `schedulingCycle` | PostFilter 跑完后 | `FitError.Error()` |

#### 具体写入点

**`NodeToStatus`**（指针，按值传 `Diagnosis` 时 map 仍共享）：

- PreFilter 拒绝：`SetAbsentNodesStatus(s)`（`schedule_one.go:481`）
- PreFilterResult 缩小节点集：被排除的节点标成 `UnschedulableAndUnresolvable`（`:514`）
- Filter 逐节点拒绝：`Set(item.node, item.status)`（`:664`）
- Extender 拒绝：`:734`
- Reserve / Permit 单节点失败：`:223`、`:247`
- bindingCycle 的 WaitOnPermit / PreBind 失败：`:289`、`:306`

**`UnschedulablePlugins`**：

- PreFilter 直接赋值：`diagnosis.UnschedulablePlugins = unscheduledPlugins`（`:475`）
- `AddPluginStatus` 从 Status 取插件名（`framework/types.go:527-531`）
- Extender 过滤掉节点后补 `framework.ExtenderName`（`:538-541`）

**`PendingPlugins`**：

- 只有 `AddPluginStatus` 在 `Code() == Pending` 时写（`framework/types.go:533-537`）

**`PreFilterMsg` / `PostFilterMsg`**：

- `PreFilterMsg`：PreFilter 拒绝时写一次（`:485`）
- `PostFilterMsg`：PostFilter 跑完后写一次（`:177`）

#### 为什么要分这么多字段

因为消费者不同：

- `PreFilterMsg` + `NodeToStatus` + `PostFilterMsg` → 给 `FitError.Error()` 拼 `FailedScheduling` 事件；
- `UnschedulablePlugins` / `PendingPlugins` → 给队列用，决定 Pod 什么时候被重新唤醒；
- `NodeToStatus` → 还给抢占用，`UnschedulableAndUnresolvable` 的节点不会被选去抢占。

一句话：**`Diagnosis` 是给三个下游（事件、队列、抢占）共用的一份失败记录。**

### 第 4 步要填的 4 个空

1. PreFilter `Rejected` 分支：Diagnosis 怎么记、返回什么、为什么不是 error？
2. PreFilter `Error` 分支：返回什么、谁处理？
3. `preRes.NodeNames` 怎么构造 `nodes`？缺失节点和排除节点怎么标？
4. `nextStartNodeIndex` 怎么更新？为什么出错也更新？

### 5-4 `NominatedNodeName` 的读写点（盲区补录）

`NominatedNodeName` 有两份“视图”：
- Pod 对象上的 `Status.NominatedNodeName`（要写 apiserver）；
- 调度器内存里的 nominator：`nodeName → []*PodInfo`，按 UID 索引（`k8s-v1.32.0/pkg/scheduler/backend/queue/nominator.go:30-36`）。

| 时机 | 代码位置 | 做什么 |
|---|---|---|
| 抢占成功，PostFilter 返回提名 | `schedule_one.go:184-188` → `:1089-1091` | `AddNominatedPod` 记进 nominator |
| 写回 Pod 状态 | `schedule_one.go:1126-1132` | `ModeOverride` 时把 `Status.NominatedNodeName` 改掉，随 condition 一起 PATCH |
| 下一轮调度优先试提名节点 | `schedule_one.go:493-501` | `evaluateNominatedNode` 只对该节点跑 Filter / Extender |
| Filter 第一轮模拟提名 Pod | `framework/runtime/framework.go:1039-1049` | `NominatedPodsForNode(node)` 取该节点的提名 Pod，临时加进 NodeInfo |
| 该 Pod 自己被 assume 后删除提名 | `schedule_one.go:957-960` | `DeleteNominatedPodIfExists`，它已经拿到节点了 |
| 队列收到未调度 Pod 的 Add / Update | `scheduling_queue.go:589-591` | 把 Pod 对象里已有的 `NominatedNodeName` 同步进 nominator |
| Pod 更新 | `nominator.go:113-135` | `UpdateNominatedPod` 保持指针 / 提名一致 |

注意：nominator 里的 Pod **通常不在 activeQ**，而是躺在 `unschedulablePods`（等待抢占生效）；抢占的 victim 被删除后，相关事件才会把它唤醒。`nominatedPodInfos` 不是“当前正在调度的 Pod”。

## 图 6：第 5 步 `RunPreFilterPlugins`（当前）

### 6-1 主循环与三种 Status

```mermaid
graph TD
  A["RunPreFilterPlugins 开始"] --> B["遍历 preFilterPlugins"]
  B --> C{"plugin status"}
  C -->|"Skip"| S["填：记录到SkipPlugins，然后跳过该插件，本次调度结束后，会让同名的filter插件和prefilterExtensions都跳过。"]
  C -->|"Success"| D["填：如果它返回了节点集合（!r.AllNodes()），把插件名记进 pluginsWithNodes，结果合并到总结果result里面，如果合并后集群节点是空集，那么断定当前节点不存在同时满足所有prefilter插件，返回空集合+UnschedulableAndUnresolvable"]
  C -->|"UnschedulableAndUnresolvable"| U["填：立刻返回"]
  C -->|"Unschedulable"| E["填：把状态记录到returnStatus = s,继续完成剩下prefilter"]
  C -->|"Error"| X["填：包装成error返回，调度终止"]
  D --> F{"合并后 NodeNames 为空？"}
  F -->|"是"| G["填：返回UnschedulableAndUnresolvable？输出节点不满足plugins."]
  F -->|"否"| B
  U --> H["填：返回return nil, s, nil"]
  X --> I["填：返回AsStatus"]
  E --> B
  G --> J["填：返回UnschedulableAndUnresolvable"]
  B --> K["遍历结束：返回result, returnStatus, pluginsWithNodes"]
```

### 6-2 `PreFilterResult.Merge` 的四种组合

```mermaid
graph TD
  A{"p.AllNodes()?"} -->|"是"| B{"in.AllNodes()?"}
  B -->|"是"| C["填：nil"]
  B -->|"否"| D["填：返回in"]
  A -->|"否"| E{"in.AllNodes()?"}
  E -->|"是"| F["填：返回p"]
  E -->|"否"| G["填：取交集（原填并集，见 6-3 校对）"]
```

![alt text](image.png)

`in` 指的是**当前插件**返回的 `PreFilterResult`；`in.AllNodes()` 表示当前插件没有限制节点（`NodeNames == nil`）。

#### `framework.go:751-763` 在做什么

- `!r.AllNodes()`：当前插件限制了节点集 → 把插件名记进 `pluginsWithNodes`；
- `result = result.Merge(r)`：把当前插件的结果并入总结果；
- 如果合并后 `NodeNames` 为空：没有任何节点能**同时**满足所有 PreFilter 插件 → 返回 `UnschedulableAndUnresolvable`，消息列出 `pluginsWithNodes`。

### 6-3 第 5 步校对

| 点 | 你的答案 | 判定 | 正确表述 |
|---|---|---|---|
| `Skip` | 记录到 `SkipPlugins`，让同名 Filter 和 PreFilterExtensions 跳过 | ✅ | 消费方是 `RunFilterPlugins`（`framework.go:885`）和 PreFilterExtensions（`:794`/`:839`），不是 `schedulingCycle` |
| `UnschedulableAndUnresolvable` | 立刻返回 | ✅ | 返回 `nil, s, nil`；本轮不抢占 |
| `Unschedulable` | 记录 `returnStatus`，继续跑完 | ✅ | 跑完所有 PreFilter，最后返回 `result, returnStatus, pluginsWithNodes` |
| `Merge` 两个 false | 取并集 | 🔴 | 取**交集**（`Intersection`）；并集会让节点变多，违背「同时满足」 |
| 交集为空 | 返回 Unresolvable | ✅ | 返回 `result, UnschedulableAndUnresolvable(msg), pluginsWithNodes`；消息是 “node(s) didn't satisfy plugin(s) ... simultaneously” |

一句话：**Merge 是交集，不是并集。**

### 第 5 步要填的 4 个空

1. `Skip` 记录到哪个 state？谁消费它？
2. `UnschedulableAndUnresolvable` 和 `Unschedulable` 为什么一个立刻返回、一个继续跑？
3. `Merge` 的四种组合分别返回什么？
4. 多个插件的 `NodeNames` 交集为空时，返回什么 Status？消息怎么拼？

## 图 7：第 6 步 `findNodesThatPassFilters`（已通过）

### 7-1 找多少个可行节点

```mermaid
graph TD
  A["numAllNodes"] --> B{"numAllNodes < 100?"}
  B -->|"是"| C["填：返回numAllNodes"]
  B -->|"否"| D{"percentage 有配置？"}
  D -->|"是"| E["填：使用用户配置的percentage"]
  D -->|"否"| F["填：percentage = 50 - numAllNodes/125"]
  E --> G["numNodes = numAllNodes * percentage / 100"]
  F --> G
  G --> H{"numNodes < 100?"}
  H -->|"是"| I["填：返回100"]
  H -->|"否"| J["返回 numNodes"]
  K["没有 Filter / Score / Extender"] --> L["填：numNodesToFind = 1 ，因为extender是需要并发获取调用节点，另外Score插件也是在多节点的时候才有意义，所有没有了这两个插件那么就不需要numnodes>1"]
```

### 7-2 并行 checkNode 与提前 cancel

```mermaid
graph TD
  A["Parallelizer.Until 并行跑 checkNode(i)"] --> B["node = nodes[(nextStartNodeIndex+i)%numAllNodes]"]
  B --> C["RunFilterPluginsWithNominatedPods"]
  C --> D{"status"}
  D -->|"Error"| E["填：调用SendErrorWithCancel，然后cancel(不阻塞发送方)"]
  D -->|"Success"| F["填：用feasibleNodesLen来存数，成功+1，若超过 numNodesToFind 那么调用cancel，另外长度-1"]
  D -->|"Unschedulable"| G["填：把节点名和状态写进 result[i]？在下面汇总失败原因的时候记录diagnosis"]
  F --> H["feasibleNodes = feasibleNodes[:feasibleNodesLen]"]
  G --> I["结束：diagnosis.NodeToStatus.Set(item.node, item.status)和diagnosis.AddPluginStatus(item.status)"]
  E --> J["返回 feasibleNodes, err"]
  H --> K["返回 feasibleNodes, nil"]
  I --> K
```

PS:fwk.Parallelizer().Until(ctx, numAllNodes, checkNode, metrics.Filter)
这里checkNode，检查候选节点数；
Until 底层是 workqueue.ParallelizeUntil(ctx, parallelism, pieces, fn)（parallelism.go:56-65），它做的是：
生成 pieces 个工作项，编号 0 到 N（N为候选节点数）；
用一组 worker 去消费这些编号；（默认是十几个worker轮流消费300个下表）
每个编号恰好调用一次 checkNode(i)。

### 7-3 Nominated pods 两轮 Filter

```mermaid
graph TD
  A["RunFilterPluginsWithNominatedPods"] --> B["i=0：addNominatedPods"]
  B --> C{"podsAdded?"}
  C -->|"否"| D["只跑一轮（没有提名 Pod，不需要第二轮）"]
  C -->|"是"| E["第一轮 Filter"]
  E --> F{"成功?"}
  F -->|"否"| G["不跑第二轮（第一轮已拒绝）"]
  F -->|"是"| H["i=1：不加 nominated pods，跑第二轮"]
  H --> I["两轮都过才算可行：第一轮假设提名 Pod 在，第二轮假设提名 Pod 不在"]
```

### 7-4 `numNodesToFind = 1` 的准确条件（补正）

代码只在下面这个条件成立时把 `numNodesToFind` 压成 1（`k8s-v1.32.0/pkg/scheduler/schedule_one.go:599-602`）：

```go
if !sched.hasExtenderFilters() && !sched.hasScoring(fwk) {
    numNodesToFind = 1
}
```

- `hasExtenderFilters()`：有任一 Extender 声明了 Filter（`schedule_one.go:581-588`）；
- `hasScoring(fwk)`：框架有 Score 插件，**或**有 Extender 声明了 Prioritize（`schedule_one.go:568-578`）。

因此准确说法是“**没有 filter extender、也没有任何评分来源**”，而不是“没有 Filter 插件”。即使启用了 Filter 插件，只要没有评分，仍然只找 1 个可行节点。

原因是下游 `selectHost` 要在多个候选里选最优：
- 没有评分时所有可行节点同分，选谁都一样，多找纯属浪费；
- 有评分（框架 Score 或 extender Prioritize）才需要多个候选；
- 有 filter extender 时，extender 是在 Filter 之后对**整批**可行节点做串行 HTTP 过滤（`schedule_one.go:525`、`:704`），候选太少会误伤。

节点轮转由 `nextStartNodeIndex` 保证公平（`:626-628`、`:517-520`），所以“只找 1 个”不会永远偏向同一批节点。

`numFeasibleNodesToFind` 的公式举例（`schedule_one.go:676-702`，默认百分比 0 = 自适应）：

| numAllNodes | percentage | numNodesToFind |
|---|---|---|
| 50 | —（<100 直接全返回） | 50 |
| 100 | 50 - 100/125 = 50 | 100 |
| 1000 | 50 - 8 = 42 | 420 |
| 5000 | 50 - 40 = 10 | 500 |
| 10000 | 50 - 80 = -30 → clamp 5 | 500 |

第 6 步要填的 4 个空：

1. `numFeasibleNodesToFind` 的默认公式？为什么至少 100？为什么没有 Filter/Score/Extender 时直接取 1？
默认公式：numNodes = numAllNodes * percentage / 100"
2. `checkNode` 的 Error / Success / Unschedulable 三个分支分别做什么？超过 `numNodesToFind` 时为什么 cancel 并减一？
3. 提前 cancel 安全吗？会不会漏掉更优节点？
4. `RunFilterPluginsWithNominatedPods` 为什么要两轮？第一轮失败或没有提名 Pod 时怎样？

## 图 8：第 8 步 `prioritizeNodes`（已通过 · 参考答案）

对象：`schedule_one.go:755-865`

### 8-1 主流程

```mermaid
graph TD
  A["prioritizeNodes"] --> B{"没有 Extender 且没有 Score 插件?"}
  B -->|"是"| C["每个节点 TotalScore = 1：同分占位，供 selectHost 抽样"]
  B -->|"否"| D["RunPreScorePlugins"]
  D --> E{"成功?"}
  E -->|"否"| F["return nil, preScoreStatus.AsError()"]
  E -->|"是"| G["RunScorePlugins"]
  G --> H{"成功?"}
  H -->|"否"| I["return nil, scoreStatus.AsError()"]
  H -->|"是"| J["每个感兴趣的 Extender 并发 Prioritize"]
  J --> K["finalscore = score * weight * (MaxNodeScore / MaxExtenderPriority)；加锁累加，最后合并进 nodesScores"]
  K --> L["返回 nodesScores"]
```

### 8-2 Extender 分数合并

```mermaid
graph TD
  A["Extender 打分"] --> B["每个 IsInterested 的 Extender 起一个 goroutine"]
  B --> C["Prioritize(pod, nodes)"]
  C --> D{"err?"}
  D -->|"是"| E["不会让调度失败：V(5) 记日志后 return，该 Extender 不加分"]
  D -->|"否"| F["finalscore = score * weight * (MaxNodeScore / MaxExtenderPriority)"]
  F --> G["用 mu 保护共享 map allNodeExtendersScores 的写入"]
  G --> H["wg.Wait 后由主 goroutine 合并进 nodesScores"]
```

### 8-3 PreScore 是干嘛的（补正你的理解）

`PreScore` 在每轮调度里**只跑一次**，位置在 Score 之前（`prioritizeNodes` → `RunPreScorePlugins`，`schedule_one.go:777-781`），不是逐节点。

它的用途是：把“只跟 Pod 有关、所有节点共用”的预处理算一次，写进 `CycleState`，供后面的 Score 直接读，避免每个节点重复算。例子：
- `InterPodAffinity.PreScore` 统计现有 Pod 的亲和 / 反亲和拓扑（`k8s-v1.32.0/pkg/scheduler/framework/plugins/interpodaffinity/scoring.go:127`）；
- `PodTopologySpread.PreScore` 计算该 Pod 的拓扑约束（`.../podtopologyspread/scoring.go:112`）；
- `NodeAffinity.PreScore` 解析 preferred terms（`.../nodeaffinity/node_affinity.go:240`）；
- `TaintToleration.PreScore` 提取 `PreferNoSchedule` 容忍（`.../tainttoleration/taint_toleration.go:145`）。

它不是“判断哪些插件需要用来打分”，而是**插件自己判断“这个 Pod 跟我有关吗”**：无关就返回 `Skip`，框架把它记进 `state.SkipScorePlugins`（`framework/runtime/framework.go:1063-1093`），随后 `RunScorePlugins` 跳过同名 Score 插件。`Skip` 不是失败，`Error` 才是失败。

### 8-4 Extender 从哪来、能不能自定义

来源：`KubeSchedulerConfiguration.extenders`（`k8s-v1.32.0/pkg/scheduler/apis/config/types.go:88-92`、`:259` 起），**所有 profile 共享**；启动时 `buildExtenders` → `NewHTTPExtender`（`scheduler.go:503-513`、`extender.go:87`），所以它天然是**进程外 HTTP webhook**，不是 in-tree 插件。

可自定义：可以，但只能按配置声明 `URLPrefix` + `FilterVerb` / `PrioritizeVerb` / `PreemptVerb` / `BindVerb`，再加 `Weight`、`ManagedResources`、`Ignorable` 等字段；不能像插件那样写进 `profiles[].plugins`。

| 维度 | Filter / Score 插件 | Extender |
|---|---|---|
| 运行位置 | 调度器进程内 | 独立 HTTP 服务 |
| 配置位置 | `profiles[].plugins` / MultiPoint | 顶层 `extenders`（全局） |
| 调用方式 | Filter 逐节点并行；Score 两阶段并行 | Filter 串行遍历；Prioritize 每个 extender 一个 goroutine |
| 失败语义 | `Error` 会终止本轮调度 | `Prioritize` 出错只记 V5 日志并忽略；Filter 出错可终止 |
| 队列提示 | 可实现 `QueueingHint` | 无，只把 `ExtenderName` 塞进 `UnschedulablePlugins`（`schedule_one.go:529-541`） |
| 分数范围 | `0..100`，支持 NormalizeScore | `0..10`，按权重缩放，无 NormalizeScore |

Extender 打分示例：三个节点返回 `5 / 10 / 0`，`weight=2`，则 `finalscore = score * weight * (MaxNodeScore / MaxExtenderPriority) = score * 2 * (100/10)`，得到 `100 / 200 / 0`（`schedule_one.go:816-846`；`MaxExtenderPriority=10` 见 `staging/src/k8s.io/kube-scheduler/extender/v1/types.go:24-30`）。Extender 总分没有 100 上限，直接累加进 `TotalScore`。

### 第 8 步 4 个空的参考答案

1. **主干与失败返回**
   顺序：无 Extender 且无 Score → 直接占位；否则 `RunPreScorePlugins` → `RunScorePlugins` → Extender 合并。
   PreScore 失败：`return nil, preScoreStatus.AsError()`；Score 失败：`return nil, scoreStatus.AsError()`。第二个返回值是 `error`，不是 `*Status`。

2. **`TotalScore=1`**
   这是占位分，让所有节点同分；`selectHost` 在最高分节点中做蓄水池抽样。1 不是加权结果，也不是算法必需，只是代码约定。

3. **Extender 分数怎么合并**
   每个 `IsInterested` 的 Extender 在独立 goroutine 里跑 `Prioritize`；分数按 `finalscore = score * weight * (MaxNodeScore / MaxExtenderPriority)` 缩放；`mu` 保护共享 map `allNodeExtendersScores`，`prioritizedList` 是各 goroutine 私有的；`wg.Wait` 等全部结束后，主 goroutine 再合并进 `nodesScores`。

4. **`Prioritize` 出错**
   Extender 调用可以失败，但错误会被忽略（V5 日志），该 Extender 不给任何节点加分；其他 Extender 和 Score 插件继续，整个调度不会因此失败。

## 图 9：第 9 步 `RunScorePlugins`（已通过）

对象：`framework.go:1112-1218`

### 9-1 三个并行阶段

```mermaid
graph TD
  A["RunScorePlugins"] --> B["过滤 SkipScorePlugins"]
  B --> C["阶段 1：按节点并行跑 Score"]
  C --> D{"有插件失败?"}
  D -->|"是"| E["填：SendErrorWithCancel(err, cancel) -> 当前 checkNode 立即 return-> Until 停止分发新 piece -> ReceiveError 取到错误-> return nil, AsStatus"]
  D -->|"否"| F["阶段 2：按插件并行跑 NormalizeScore"]
  F --> G{"有插件失败?"}
  G -->|"是"| H["填： return nil, AsStatus"]
  G -->|"否"| I["阶段 3：按节点并行应用 weight + 汇总 TotalScore"]
  I --> J{"分数越界?"}
  J -->|"是"| K["填：输出错误，同时cancel,立刻返回error"]
  J -->|"否"| L["返回 allNodePluginScores"]
```

### 9-2 并发粒度对照（填空）

| 阶段 | 并行粒度 | 为什么 |
|---|---|---|
| Score | 节点 | 每个节点的分数独立；一个 worker 处理一个节点，内层按插件串行；写 pluginToNodeScores[plugin][nodeIndex]，不同 worker 的 index 不重叠 |
| NormalizeScore | 插件 | 它需要某个插件在所有节点上的完整 NodeScoreList；不同插件的列表彼此独立 |
| 应用权重 | 节点 | 每个节点的最终总分独立；读已归一化的列表，写 allNodePluginScores[index] |

### 第 9 步要填的 4 个空

1. 三个阶段分别按什么粒度并行？为什么 Score 按节点、NormalizeScore 按插件？
2. `pluginToNodeScores` 为什么不需要加锁？
3. `TotalScore` 在哪一步累加？公式是什么？
4. `SkipScorePlugins` 谁设置？Score / NormalizeScore 失败怎么返回？

## 图 10：第 10 步 `selectHost`（已通过）

对象：`schedule_one.go:873-919`

### 10-1 选择与同分抽样

```mermaid
graph TD
  A["selectHost(nodeScoreList, count)"] --> B{"列表为空?"}
  B -->|"是"| C["填：return "", nil, errEmptyPriorityList"]
  B -->|"否"| D["建最大堆，按 TotalScore 降序"]
  D --> E["弹出最高分，selectedIndex = 0"]
  E --> F{"还有节点?"}
  F -->|"否"| M["填：没有剩余节点，直接跳到交换 / 截断 / 返回"]
  F -->|"是"| G["取下一个节点 ns"]
  G --> H{"ns 分数 == 最高分?"}
  H -->|"是"| I["填：cntOfMaxScore++，1/cntOfMaxScore概率把候选改为当前同分节点的下标。"]
  H -->|"否"| J{"已收满 count 个?"}
  J -->|"是"| L["填：停"]
  J -->|"否"| K["追加到结果列表"]
  I --> K
  K --> F
  L --> M
  M --> N["把 selectedIndex 换到第一个，截断到 count"]
  N --> O["返回 host + top 列表"]
```

### 第 10 步要填的 4 个空

1. `selectHost` 的输入、输出分别是什么？列表为空时返回什么？
2. 为什么用最大堆？`count` 参数是什么？
3. 同分时为什么蓄水池抽样？`cntOfMaxScore` 和 `rand.Intn(cntOfMaxScore) == 0` 怎么保证均匀？
4. 为什么返回列表的第一个一定是选中的节点？`selectedIndex` 交换做了什么？

## 图 11：第 11 步 `assume`（已通过）

对象：`schedule_one.go:946-963`、`cache.go:361-374`

### 11-1 assume 与 cache 记账

```mermaid
graph TD
  A["assume(assumed, host)"] --> B["填：改assumed.Spec.NodeName = host"]
  B --> C["Cache.AssumePod"]
  C --> D{"Pod 已在 cache?"}
  D -->|"是"| E["填：return pod is in the cache,"return err]
  D -->|"否"| F["addPod(assume=true)"]
  F --> G["填：return cache.addPod(logger, pod, true)"]
  G --> H["DeleteNominatedPodIfExists"]
  H --> I["返回 nil"]
```


schedulingCycle
 ├─ SchedulePod -> schedulePod
 │   ├─ findNodesThatFitPod
 │   ├─ prioritizeNodes
 │   └─ selectHost  -> host
 └─ assume(assumedPod, scheduleResult.SuggestedHost)

### 第 11 步要填的 4 个空

1. `assume` 改了 `assumed` 的哪个字段？为什么要先改？
2. `Cache.AssumePod` 发现 Pod 已在 cache 时返回什么？`addPod(assume=true)` 写了哪三样？
3. 为什么 assume 之后要 `DeleteNominatedPodIfExists`？
4. 为什么 bind 还没成功就先 assume？如果后续失败，谁来退账？

### 11-2 Reserve：assume 之后、Permit 之前（盲区补录）

调用点在 `schedulingCycle`（`k8s-v1.32.0/pkg/scheduler/schedule_one.go:207-228`）：

```mermaid
graph TD
  A["SchedulePod 成功 + assume 完成"] --> B["RunReservePluginsReserve"]
  B -->|"Success"| C["RunPermitPlugins"]
  B -->|"失败"| D["RunReservePluginsUnreserve（逆序）"]
  D --> E["Cache.ForgetPod 退掉 assume 的账"]
  E --> F{"status.IsRejected()?"}
  F -->|"是"| G["包成 FitError(NumAllNodes=1) → Unschedulable"]
  F -->|"否"| H["原 status → SchedulerError"]
```

- **Reserve 干嘛**：节点已经定了、Pod 已 assume 占住资源之后，让插件做真正的“预留 / 副作用”；必须与 `Unreserve` 成对，失败时按**逆序**回滚（`framework/runtime/framework.go:1414-1436`）。
- **和 assume 的区别**：`assume` 只是调度器 cache 的记账（`schedule_one.go:946-963`）；`Reserve` 是插件自己的资源账本，例如卷绑定假设、DRA 的 ResourceClaim 预留。
- **实现例子**：
  - `VolumeBinding.Reserve` → `Binder.AssumePodVolumes`（`.../volumebinding/volume_binding.go:496`），默认插件集里就启用了 `VolumeBinding`（`apis/config/v1/default_plugins.go:44`）；
  - `DynamicResources.Reserve` → 预留 ResourceClaim（`.../dynamicresources/dynamicresources.go:640`，需开 DRA feature gate）。
- **失败影响**：Rejected（Unschedulable 等）会被包成 `FitError`，因此仍算“装不下”，可被抢占逻辑处理；非 Rejected（Error）则走 `SchedulerError`。两条路都已经 `Unreserve + ForgetPod`，不会泄漏资源。
- **没有 Reserve 插件时**：`RunReservePluginsReserve` 遍历空列表直接返回 nil，几乎没有开销。

## 图 12：第 12 步 `bind`（当前）

### 12-1 bind 主链

for _, pl := range f.bindPlugins {
	status = f.runBindPlugin(...)
	if status.IsSkip() {
		continue                 // 跳过不干活的
	}
	if !status.IsSuccess() {
		return status            // 失败即失败
	}
	return status                // 成功立即返回，后面的插件不执行
}
这样简化看函数！！！

```mermaid
graph TD
  A["bindingCycle"] --> B["WaitOnPermit"]
  B --> C["RunPreBindPlugins"]
  C --> D["SchedulingQueue.Done"]
  D --> E["bind"]
  E --> F["defer finishBinding"]
  E --> G["extendersBinding"]
  G -->|"bound"| H["填：return framework.AsStatus(err)"]
  G -->|"未 bound"| I["RunBindPlugins"]
  I --> J["DefaultBinder.Bind"]
  J --> K["Pods(ns).Bind（HTTP POST）"]
  K -->|"成功"| L["填：finishBinding 标记cache里面的pod记录，另外发送成功assign的事件。"]
  K -->|"失败"| M["填：handleBindingCycleError来处理退账"]
```

### 12-2 失败退账

```mermaid
graph TD
  A["bind 返回非 Success"] --> B["bindingCycle 返回 status"]
  B --> C["ScheduleOne 的子 goroutine"]
  C --> D["handleBindingCycleError"]
  D --> E["填：RunReservePluginsUnreserve和forgetpod"]
  E --> F["填：看status是否为rejected，若是的话，那么将他从队列挪到backoffqueue，反之移到activeQ"]
  F --> G["FailureHandler"]
```

### 12-3 PostBind

```mermaid
graph TD
  A["bind 成功"] --> B["RunPostBindPlugins"]
  B --> C["填：不能失败，只发通知以及清理 CycleState 里的暂存数据"]
```

### 12-4 PreBind 的执行语义（纠正一处理解）

你的理解需要修正：**PreBind 是“全部插件都必须成功”，不是“一个成功就返回”**。

| 扩展点 | 遍历规则 | 谁决定“由我处理” |
|---|---|---|
| PreBind | 顺序执行，任一个非 Success 立即返回（`framework/runtime/framework.go:1254-1271`） | 没有 Skip 语义，每个插件都必须成功 |
| Bind | 遇到 `Skip` 继续；遇到 Success **立即返回**（`framework.go:1299-1320`） | 插件用 `Skip` 表示“我不负责绑定” |
| Permit | 全部插件都要允许；任一 Rejected 立即失败；有 Wait 则整体 Wait（`framework.go:1467-1499`） | 插件返回 Success / Wait / Rejected |

补充两点：
- PreBind 是调度 / 绑定链路里**最后一个能把 Pod 判成 Unschedulable 的点**（`schedule_one.go:312-313` 注释）；失败时 `bindingCycle` 会包成 `FitError{NumAllNodes:1}`（`:296-309`），所以下游仍按“不可调度”重排队。
- 典型实现：`VolumeBinding.PreBind` 真正创建 PV / PVC 绑定（`.../volumebinding/volume_binding.go:521`）。如果 PVC 绑不上，整个 Pod 在这里被拒。

举例（一个 Pod 带 PVC，集群启用 VolumeBinding）：
1. `WaitOnPermit` 没有等待项 → 直接过；
2. `RunPreBindPlugins` 先跑 VolumeBinding：资源够、PVC 可绑 → 创建绑定，`Success`；
3. 若还有别的 PreBind 插件（自定义），继续跑，全部成功才继续；
4. 任何一个返回 `Unschedulable` → 立刻返回，后面的插件不再执行；
5. 全部通过后 `SchedulingQueue.Done`，进入 `bind`。

### 12-5 为什么 Permit 会出现两次

不是“插件跑了两遍”，而是**执行**和**等待**分开：

| 阶段 | 代码 | 做什么 |
|---|---|---|
| schedulingCycle | `RunPermitPlugins`（`schedule_one.go:231` → `framework.go:1454`） | 真正调用 Permit 插件；有插件返回 Wait 就登记 `waitingPod`，整体返回 `Wait` |
| bindingCycle | `WaitOnPermit`（`schedule_one.go:279` → `framework.go:1514`） | 不重跑插件，只等 `waitingPod.s` 这个 channel 收到 Allow / Reject |

关键代码：
- `WaitOnPermit` 先查 `waitingPods`，查不到直接返回 nil（`framework.go:1515-1518`）——所以没有 Wait 的普通 Pod 这里是零成本；
- 等待发生在异步的 binding goroutine 里（`schedule_one.go:120-132`），不会阻塞主调度循环继续调别的 Pod；
- `Wait` 不算失败（`schedule_one.go:232` 只在“非 Wait 且非 Success”时才失败），所以能进入 binding cycle；
- 被 Reject 时 `bindingCycle` 包成 `FitError{NumAllNodes:1}`（`:280-291`），仍按不可调度处理。

### 12-6 bind 成功之后 `finishBinding` 做什么

`bind` 用 `defer` 注册了 `finishBinding`（`schedule_one.go:970-972`），所以成功、失败都会执行：

成功路径：
1. `Cache.FinishBinding`（`:1001` → `cache.go:376-402`）把该 Pod 的 `podState.deadline` 设为 `now + ttl`（`ttl==0` 时设为 nil），并置 `bindingFinished = true`；
2. 发一条 Normal 事件 `Scheduled / Binding / Successfully assigned ns/name to node`（`:1009`）。

它**不做**这些事：
- 不把 Pod 从 `assumedPods` 里删掉；
- 不改节点资源账本（资源在 assume 时就已经加过了）；
- 不做“转正”。转正靠 informer 的 AddPod 事件：`cache.AddPod` 发现 Pod 已在 assumed 集合里，就只更新状态（`cache.go:494-506`）。

`bindingFinished` 的作用是防止绑定还没结束时 assumed Pod 被 TTL 清理（`cache.go:737-747` 会检查它）。

失败路径：`finishBinding` 只打一条 V1 日志（`:1004-1007`），不发事件；退账由 `handleBindingCycleError` 负责。

### 12-7 PostBind 的特点

- 没有返回值，插件错误**无法影响**调度结果，框架也不检查（`framework.go:1335-1353`）；
- 指标固定记 `Success`（`:1338`）；
- 语义是“绑定成功后的通知 / 清理”，典型用途：审计、发通知、清理 `CycleState` 里的暂存数据；
- 默认插件集没有 PostBind 插件（`default_plugins.go:31-53`），属于扩展点预留。

### 12-8 绑定失败到重新入队（handleBindingCycleError → FailureHandler）

```mermaid
graph TD
  A["bindingCycle 返回非 Success"] --> B["ScheduleOne 的 binding goroutine 调用 handleBindingCycleError"]
  B --> C["RunReservePluginsUnreserve（逆序清理插件状态）"]
  C --> D["Cache.ForgetPod：把 assume 的资源从节点账本扣回"]
  D --> E{"status.IsRejected()?"}
  E -->|"是"| F["defer MoveAllToActiveOrBackoffQueue(EventAssignedPodDelete)，过滤掉自己"]
  E -->|"否"| G["立即 MoveAllToActiveOrBackoffQueue(EventAssignedPodDelete)，不过滤"]
  F --> H["FailureHandler = handleSchedulingFailure"]
  G --> H
  H --> I["reason：Rejected→Unschedulable；否则 SchedulerError"]
  I --> J["从 informer 取 cachedPod；已有 NodeName 就不再入队"]
  J --> K["AddUnschedulableIfNotPresent → activeQ / backoffQ / unschedulablePods"]
  K --> L["AddNominatedPod + 写 PodCondition + Patch status"]
```

细节：
- `Done` 早在 PreBind 成功后已经调用（`schedule_one.go:317`），所以失败路径不需要再 `Done`；
- `defer` + 过滤自己的原因见 `schedule_one.go:361-366` 注释：Rejected 的 Pod 马上会被 `FailureHandler` 重新入队，事件处理时要排除它，避免被 `MoveAllToActiveOrBackoffQueue` 抢先塞进 backoffQ；
- 非 Rejected（Error）分支立即执行且不排除自己，因为这时语义是“资源释放事件”，不是“重新调度自己”；
- `AddUnschedulableIfNotPresent` 在开启 QueueingHint 时会根据调度期间发生的事件决定进 `activeQ`、`backoffQ` 还是 `unschedulablePods`（`scheduling_queue.go:755-800`）；没开时走旧逻辑（`:774-776`）。

第 12 步要填的 4 个空：

1. `bind` 里为什么用 `defer finishBinding`？成功/失败分别做什么？
2. `extendersBinding` 和 `RunBindPlugins` 的顺序？`bind` 自身发 HTTP 吗？最终谁发？
3. `DefaultBinder.Bind` 构造什么、调用哪个接口？失败返回什么？
4. `Pods.Bind` 失败后谁退账？两个动作 + 队列处理？

## 附录 A：NextPod 在哪里阻塞（盲区补录）

- `Scheduler.NextPod` 是一个**函数字段**（`k8s-v1.32.0/pkg/scheduler/scheduler.go:66-79`），`New` 里赋值为 `podQueue.Pop`（`:376-380`）；注释说明为什么不用 channel：怕 Pod 在 channel 里等太久变旧。
- 调用链：`ScheduleOne` → `sched.NextPod`（`schedule_one.go:67`）→ `PriorityQueue.Pop`（`scheduling_queue.go:857-859`）→ `activeQueue.pop`（`active_queue.go:186-191`）→ `unlockedPop`。
- **阻塞点**：`unlockedPop` 里 `for aq.queue.Len() == 0 { ... aq.cond.Wait() }`（`active_queue.go:193-203`）。队列空就睡在条件变量上。
- 唤醒：`Add` / `moveToActiveQ` / `Update` 入队成功后 `activeQ.broadcast()`（`scheduling_queue.go:598-606`、`:983-984`、`active_queue.go:413`）。
- 弹出时 `Attempts++`（`active_queue.go:208`），用于重试次数与退避。

## 附录 B：cache 与 NodeInfo 资源账本（“某节点还剩多少 CPU/内存”）

### B-1 cache 存了什么

`cacheImpl` 的字段（`k8s-v1.32.0/pkg/scheduler/backend/cache/cache.go:58-77`）：

| 字段 | 内容 |
|---|---|
| `assumedPods` | 已 assume、但还没等到 informer AddPod 确认的 Pod key 集合 |
| `podStates` | `pod key → podState{pod, deadline, bindingFinished}`（`:79-86`） |
| `nodes` | `nodeName → *nodeInfoListItem`，双向链表，表头是最新更新的节点 |
| `headNode` | 链表头，`UpdateSnapshot` 从这里往前倒着扫 |
| `nodeTree` | 按 zone/region 组织的节点树，给 VolumeZone 等插件用 |
| `imageStates` | `image → ImageStateSummary`，节点镜像状态汇总 |

注意：`cache` 里存的不是 Pod spec 原文的权威副本，而是**调度用的派生视图**：`NodeInfo` 里的 Pod 列表 + 资源请求累计。真正的对象来源是 informer。

### B-2 NodeInfo 的资源账本

`NodeInfo` 关键字段（`k8s-v1.32.0/pkg/scheduler/framework/types.go:714-755`）：

- `Pods` / `PodsWithAffinity` / `PodsWithRequiredAntiAffinity`：节点上的 Pod 视图；
- `Requested`：已占用的资源请求累计（CPU/内存/临时存储/标量资源）；
- `NonZeroRequested`：把 request 为 0 的 Pod 按默认值折算后的累计（给打分用）；
- `Allocatable`：节点可分配量，来自 `node.Status.Allocatable`（`SetNode`，`:1165-1168`）；
- `UsedPorts`：已用 HostPort；
- `ImageStates`：节点镜像状态；
- `PVCRefCounts`：PVC 引用计数；
- `Generation`：每次变更单调递增，用于快照增量更新（`:749-755`）。

增删 Pod 就是改这本账（`AddPodInfo` / `AddPod`，`:958-975`；`RemovePod`，`:1012` 起）：

```go
func (n *NodeInfo) update(pod *v1.Pod, sign int64) {
    res, non0CPU, non0Mem := calculateResource(pod)
    n.Requested.MilliCPU += sign * res.MilliCPU
    n.Requested.Memory += sign * res.Memory
    n.Requested.EphemeralStorage += sign * res.EphemeralStorage
    // ... ScalarResources（GPU 等）
    n.updatePVCRefCounts(pod, sign > 0)
    n.Generation = nextGeneration()
}
```

（`types.go:1034-1054`；`sign=+1` add，`-1` remove。）

### B-3 “还剩多少”不是存出来的，是算出来的

`NodeInfo` 里**没有** `Remaining` 字段。NodeResourcesFit 在 Filter 时现算（`k8s-v1.32.0/pkg/scheduler/framework/plugins/noderesources/fit.go:499-580`）：

```go
nodeInfo.Allocatable.MilliCPU - nodeInfo.Requested.MilliCPU
nodeInfo.Allocatable.Memory   - nodeInfo.Requested.Memory
nodeInfo.Allocatable.EphemeralStorage - nodeInfo.Requested.EphemeralStorage
nodeInfo.Allocatable.ScalarResources[r] - nodeInfo.Requested.ScalarResources[r]
```

- 判据是 **Pod 的 requests**，不是节点实时 CPU/内存使用率；
- `Allocatable` 来自 kubelet 上报的 Node 状态，`Requested` 是调度器自己累加的；
- 所以“还剩 2 核”只是调度视角的估算，和 `kubectl top node` 的实时用量是两回事。

### B-4 快照与 Generation

`schedulePod` 每轮先 `UpdateSnapshot`（`schedule_one.go:414`）。`UpdateSnapshot` 只处理 `Generation > snapshot.generation` 的节点（`cache.go:182-252`），没变的节点直接复用上次的 `NodeInfo`，避免每轮全量克隆。`NodeInfo.Snapshot()`（`types.go:903-932`）会：
- 深拷贝 `Requested` / `NonZeroRequested` / `Allocatable`（`Resource.Clone`）；
- 新建 `UsedPorts` / `ImageStates` / `PVCRefCounts` 的 map；
- 但 `Pods` / `PodsWithAffinity` 只是**复制切片**，元素仍指向同一个 `*PodInfo`（浅拷贝元素）。

## 附录 C：浅拷贝 vs 深拷贝

> 盲区来源：2026-12-03 提问「浅拷贝和深拷贝的区别」，逐步收敛到 scheduler 的并发拷贝语义。
> 结论先行：**scheduler 里没有"统一深拷贝"这回事，全是按需深浅混合**。判据只有一条——
> 这份数据接下来会不会被写：只读就共享，要写就拷，改哪层就深拷哪层。

### C-1 先把"拷贝"拆成三层

初学者容易把「变量赋值」「结构体拷贝」「底层数据拷贝」混成一件事，实际是三层：

| 层级 | 动作 | 发生了什么 | 典型 |
|---|---|---|---|
| L1 值拷贝 | `b := a`（a 是结构体） | 逐字段按值复制出一个新结构体 | `NodeInfo` 整体拷 |
| L2 描述符拷贝 | `b := a`（a 是 slice/map） | 只复制 header（ptr/len/cap）或 map 指针 | `append([]T(nil), s...)` |
| L3 底层数据拷贝 | 逐元素 / 逐键重建 | 新分配内存，与原对象彻底无关 | `make` + `for` 循环 |

**关键**：Go 里 `b := a` 永远只落在 L1 或 L2，从不自动做 L3。所谓"深拷贝"必须有人显式写代码。

### C-2 `CycleState.Clone()` 到底复制了什么

`framework/cycle_state.go:82-98`：

```go
func (c *CycleState) Clone() *CycleState {
	if c == nil {
		return nil
	}
	copy := NewCycleState()                          // ① 全新对象、全新 sync.Map
	c.storage.Range(func(k, v interface{}) bool {
		copy.storage.Store(k, v.(StateData).Clone()) // ② 每个 value 各自 Clone
		return true
	})
	copy.recordPluginMetrics = c.recordPluginMetrics // ③ 标量，值拷贝
	copy.SkipFilterPlugins = c.SkipFilterPlugins     // ④ set 指针共享，因为不会被改
	copy.SkipScorePlugins = c.SkipScorePlugins
	return copy
}
```

四个动作性质完全不同：

| 行 | 动作 | 深度 | 能不能省 |
|---|---|---|---|
| ① | `NewCycleState()` | 全新建 | 不能，容器必须换新 |
| ② | `v.(StateData).Clone()` | **由插件决定** | 不能，但插件可以返回浅拷贝 |
| ③ | 标量赋值 | 天然独立 | 省不了也不用省 |
| ④ | set 指针赋值 | 共享同一份 | 能省，注释写明"不会被修改" |

**所以 `Clone()` 既不是"深拷整个状态"，也不是"浅拷 map"**。准确说法：
**重建容器 + 逐 value 委托插件决定深浅**。容器是深的，内容是插件说了算。

### C-3 `StateData.Clone()` 的契约：故意允许浅拷贝

`framework/cycle_state.go:31-37` 是全篇最关键的一句注释：

```go
type StateData interface {
	// Clone is an interface to make a copy of StateData. For performance reasons,
	// clone should make shallow copies for members (e.g., slices or maps) that are not
	// impacted by PreFilter's optional AddPod/RemovePod methods.
	Clone() StateData
}
```

翻译：**为了性能，对那些不会被 `PreFilter` 的 `AddPod`/`RemovePod` 动到的成员（slice、map），允许浅拷贝。**

这句把"深拷贝"从"必须全深"降级成"改哪层拷哪层"。判据：

- 该字段会被 `AddPod`/`RemovePod` 改吗？会 → 深拷；不会 → 浅拷甚至直接共享。
- 插件只读的缓存（例如预计算好的亲和性索引）→ 浅拷，省内存也省时间。

### C-4 三个真实调用点，三种不同策略

这是最容易背错的地方：同为"并行跑 Filter"，有的 Clone，有的不 Clone。

| 场景 | 位置 | 是否 Clone | 为什么 |
|---|---|---|---|
| 并行 checkNode 逐节点 Filter | `schedule_one.go:629` | **否**，所有 goroutine 共用同一个 `state` | Filter 对 CycleState 只读；`storage` 是 `sync.Map`，并发读安全 |
| 有 nominated pods 要 AddPod | `runtime/framework.go:1043-1044` | **是** `stateOut := state.Clone()` | 要写入 AddPod 结果，不能污染其他 goroutine 正在读的那份 |
| 抢占模拟试算 | `preemption/preemption.go:704` | **是** `stateCopy := state.Clone()` | 纯试算，结果不能落盘到真实 state |

看 `schedule_one.go:625-658`，`state` 是闭包捕获的同一个指针：

```go
checkNode := func(i int) {
	nodeInfo := nodes[(sched.nextStartNodeIndex+i)%numAllNodes]
	status := fwk.RunFilterPluginsWithNominatedPods(ctx, state, pod, nodeInfo) // ← 同一个 state
	...
}
...
fwk.Parallelizer().Until(ctx, numAllNodes, checkNode, metrics.Filter)          // ← 多 goroutine 并发
```

安全性不靠 Clone，靠两条约定：

1. Filter 插件不写 CycleState（只 `Read`）；
2. `storage` 是 `sync.Map`（`cycle_state.go:46` 注释：优化"write once and read many times"）。

一旦要写（`addNominatedPods` → `RunPreFilterExtensionAddPod`），就必须先拷：

```go
nodeInfoOut := nodeInfo.Snapshot()  // 节点信息副本
stateOut := state.Clone()           // 状态副本
...
status := fh.RunPreFilterExtensionAddPod(ctx, stateOut, pod, pi, nodeInfoOut)
```

### C-5 `NodeInfo.Snapshot()`：一个函数里三种深度

细节见 B-4，这里只取判据（`types.go:903-932`）：

| 字段 | 深度 | 判据 |
|---|---|---|
| `node` | 指针共享 | `v1.Node` 视为不可变，谁都不改它 |
| `Pods` | 浅（新 slice，元素 `*PodInfo` 共享） | `PodInfo` 是只读快照；`AddPodInfo` 是往新 slice append，不动老元素 |
| `UsedPorts` | 深（map 套 map 逐层重建，源码注释强调必须深拷） | `AddPodInfo` 会往里写端口，不深拷就污染原 NodeInfo |

口诀：**容器要换新（否则 append 会写到原数组），元素看会不会被改。**

### C-6 并行度（threads）和拷贝语义是两回事

`pkg/scheduler/scheduler.go:178`：

```go
func WithParallelism(threads int32) Option {
	return func(o *schedulerOptions) {
		o.parallelism = threads
	}
}
```

这个 `threads` 只决定**同时调度几个 Pod**（几个 `scheduleOne` 并发跑）。三层要分清：

| 层次 | 谁并发 | 共享什么 | 是否需要拷贝 |
|---|---|---|---|
| scheduler 主循环 | parallelism 个 Pod | 只有 cache / queue（自带锁） | 不需要，各自 CycleState 天生独立 |
| 单 Pod 逐节点 Filter | `Parallelizer().Until` 起 N 个 goroutine | **同一个 CycleState** | 只读不拷；要写才拷 |
| 插件内部并行 | 插件自己起 | 插件自己的数据结构 | 插件自己负责 |

**结论：线程数调大不会让拷贝变多。** 拷贝次数只取决于"这条路径要不要写共享状态"，与并发度无关。
反过来说，只读路径上误加 Clone，代价是每节点多一次 map 重建——节点上万时纯属浪费。

### C-7 判定清单（照着问，不用背）

拿到一份数据要并发使用，按顺序问四句：

1. **只读还是写？** 只读 → 共享，结束。
2. **要写，写容器还是写元素？** 写容器（append / 加 key）→ 换新容器；写元素 → 继续问。
3. **元素会被别的 goroutine 读到吗？** 会 → 深拷元素；不会 → 浅拷够用。
4. **这个字段会被 AddPod / RemovePod 动到吗？** 会 → 必须深拷（就是 `StateData` 接口注释那句判据）。

### C-8 五个高频坑

| 坑 | 现象 | 正确做法 |
|---|---|---|
| 以为 `b := a` 就独立了（a 是 slice） | 改 `b[0]` 连带 `a[0]` | `b := make([]T, len(a)); copy(b, a)` |
| 以为 `CycleState.Clone()` 是全深拷 | 改了 clone 里的 value，原 state 也变 | 插件必须在 `StateData.Clone()` 里自己深拷要写的字段 |
| 直接改 informer cache 里的对象 | 缓存被污染，其他 Pod 拿到脏数据 | 先 `DeepCopy()` 再改（k8s API 对象铁律） |
| `append` 到共享 slice | 容量够时写到原数组，静默串数据 | 显式新分配，或用 `slices.Clone` |
| 并发写 map | `fatal error: concurrent map read and map write` | `sync.Map`（CycleState 就是这么做的）或自己加锁 |

### C-9 一句话收口

> **浅拷贝拷的是"壳"，深拷贝拷的是"芯"。scheduler 的做法是：壳一定换新，芯按"会不会被写"逐个决定。**
> 看到 `Clone()` 先别默认它深，去看它内部对每个字段做了什么。

## 附录 D：profile 配置 → NodeResourcesFit 调用链

### D-1 默认配置里就有它

默认插件表（`k8s-v1.32.0/pkg/scheduler/apis/config/v1/default_plugins.go:31-53`）的 MultiPoint 列表包含：

- `NodeResourcesFit`（weight 1）；
- `VolumeBinding`、`NodeVolumeLimits`、`PodTopologySpread`、`InterPodAffinity` 等；
- `DefaultBinder`。

所以默认调度器一定会在 PreFilter / Filter 阶段调用 NodeResourcesFit。

### D-2 从配置到插件实例

```mermaid
graph TD
  A["KubeSchedulerConfiguration.profiles[]"] --> B["profile.NewMap（profile/profile.go:50-60）"]
  B --> C["runtime.NewFramework（framework.go:267）"]
  C --> D["expandMultiPointPlugins（framework.go:522）"]
  D --> E["按插件名查注册表（plugins/registry.go:61-80）"]
  E --> F["noderesources.NewFit → *Fit 实例"]
```

- 插件名 `NodeResourcesFit` 对应 `noderesources.Name`（`plugins/noderesources/fit.go:46-56`），注册表里绑定到 `noderesources.NewFit`（`plugins/registry.go:70`）。
- Pod 用哪个 profile：`frameworkForPod` 按 `pod.Spec.SchedulerName` 查 `sched.Profiles`（`schedule_one.go:379-385`）。

### D-3 实际调用点

NodeResourcesFit **没有**在 `schedule_one.go` 里被直接点名，它是被 framework 按扩展点调用的：

| 方法 | 调用位置 | 作用 |
|---|---|---|
| `Fit.PreFilter`（`fit.go:230`） | `findNodesThatFitPod` → `RunPreFilterPlugins`（`schedule_one.go:474`） | 预计算 Pod 资源请求，写 CycleState |
| `Fit.Filter`（`fit.go:455`） | `findNodesThatPassFilters` → `checkNode` → `RunFilterPluginsWithNominatedPods`（`schedule_one.go:625-629`） | 逐节点判断 CPU/内存/临时存储/GPU/端口/Pod 数是否够 |
| `Fit.Score`（`fit.go:582`） | `prioritizeNodes` → `RunScorePlugins`（`schedule_one.go:784`） | 按资源利用率打分 |

所以答案是：**它在 `schedulingCycle` 里面，只是不在 `schedule_one.go` 里显式出现**。

### D-4 怎么查看当前集群的 profile 配置

按可靠性从高到低：

1. 看调度器启动参数有没有 `--config`：
   ```bash
   kubectl -n kube-system get pod -l component=kube-scheduler -o yaml
   ```
   在 `spec.containers[].command` 里找 `--config=/etc/kubernetes/scheduler-config.yaml` 之类的路径。
2. 如果能进控制面节点，直接看该文件；重点字段：
   ```yaml
   profiles:
   - schedulerName: default-scheduler
     plugins:
       multiPoint:
         enabled:
         - name: NodeResourcesFit
         - name: VolumeBinding
   extenders:
   - urlPrefix: http://...
     filterVerb: filter
     prioritizeVerb: prioritize
     weight: 1
   ```
3. 集群用 ConfigMap 托管时：
   ```bash
   kubectl -n kube-system get configmap kube-scheduler -o yaml
   ```
4. 代码侧验证：`default_plugins.go` 的默认列表 + 配置文件里的 `disabled` / `enabled` 合并（`mergePlugins`，`default_plugins.go:82-92`）。
5. 运行时观察：`--v=10` 能看到每个节点、每个 Score 插件的分数；`--v=4/5` 能看到 Filter / PreFilter 细节。

## 附录 E：队列状态总表（盲区补录）

先把三个池子分清楚（`scheduling_queue.go:92-102` 接口，`PriorityQueue` 实现）：

| 池子 | 含义 |
|---|---|
| `activeQ` | 可以立刻调度的 Pod，按优先级排序；`NextPod` 从这里取 |
| `backoffQ` | 退避中的 Pod，退避到期后自动进 `activeQ` |
| `unschedulablePods` | 已被判定不可调度的 Pod，等事件 + QueueingHint 唤醒 |

| 场景 | 关键入口 | 队列变化 |
|---|---|---|
| 新 Pod 入队 | `PriorityQueue.Add`（`:598-606`） | 进 `activeQ` 并 broadcast |
| 调度周期失败（FitError / 无节点） | `handleSchedulingFailure` → `AddUnschedulableIfNotPresent`（`schedule_one.go:1078`） | 默认进 `unschedulablePods`；QueueingHint 认为可立即重试则进 `activeQ`，否则可能进 `backoffQ` |
| bind 失败 | `handleBindingCycleError` → `FailureHandler`（`schedule_one.go:345-377`） | 先 `ForgetPod` 退资源 + `MoveAllToActiveOrBackoffQueue(EventAssignedPodDelete)`，再 `AddUnschedulableIfNotPresent` |
| bind 成功 | `bindingCycle`（`:320-342`） | 不回队列；`Done` 已在 PreBind 后调用；`FinishBinding` 标记完成，等 informer AddPod 转正 |
| Pod 更新 | `PriorityQueue.Update`（`:900-986`） | 在 `activeQ` / `backoffQ` 就地更新；在 `unschedulablePods` 时按 QueueingHint 或 `isPodUpdated` 决定是否迁移；不在任何队列则进 `activeQ` |
| Pod 删除 | `PriorityQueue.Delete`（`:988` 起） | 从三个池子和 nominator 删除，并触发 `EventAssignedPodDelete` 唤醒相关 Pod |
| backoff 到期 | `flushBackoffQCompleted`（`:804` 起） | `backoffQ` → `activeQ` |
| 抢占成功，victim 被删 | 事件处理 → `MoveAllToActiveOrBackoffQueue` | 被提名的 Pod 可能从 `unschedulablePods` 进 `activeQ` |

一句话：**成功不回队；失败通常会重新评估入队，但若 informer 中查不到 Pod 或发现它已绑定（`Spec.NodeName` 非空），就不会重复入队。最终进哪个内部队列，由失败状态、调度期间事件和 QueueingHint 一起决定。**

## 填空表

按「位置 / 一句话职责 / 返回值给谁 / 失败谁处理」四列填。

| 函数 | 文件:行号 | 一句话职责 | 返回值给谁 | 失败谁处理 |
|---|---|---|---|---|
| `ScheduleOne` | | | | |
| `schedulingCycle` | | | | |
| `schedulePod` | | | | |
| `findNodesThatFitPod` | | | | |
| `RunPreFilterPlugins` | | | | |
| `findNodesThatPassFilters` | | | | |
| `RunFilterPlugins` | | | | |
| `prioritizeNodes` | | | | |
| `selectHost` | | | | |
| `assume` | | | | |
| `RunReservePluginsReserve` | | | | |
| `RunPermitPlugins` | | | | |
| `bindingCycle` | | | | |
| `bind` | | | | |
| `RunBindPlugins` | | | | |
| `DefaultBinder.Bind` | | | | |
| `finishBinding` | | | | |
| `RunPostBindPlugins` | | | | |

## 自查清单

填完后逐条自问，答不出就回到图里补：

- [ ] 4 个短路口分别在什么条件触发？各自返回什么？
- [ ] `ErrNoNodesAvailable` 和 `FitError` 对抢占的影响有什么不同？
- [ ] 为什么 0 可行节点时 `EvaluatedNodes` 是 0？
- [ ] 默认日志级别能看到什么？`-v=4` 多看到什么？
- [ ] PreFilter 如何缩小节点集？Filter 的失败原因写到哪里？
- [ ] PostFilter 什么时候跑？跑完返回什么 Status？
- [ ] `go func` 在哪一行？之前必须完成哪三件事？
- [ ] `Reserve` / `Permit` 失败时，退账的两个动作是什么？

## 用法

1. 先只看图，不看文档，用 10–15 分钟填。
2. 填不出的空写「断了」，这就是下一轮的盲区。
3. 对照 `docs/review-2026-11-18.md` 和 `docs/SCHEDULER_STUDY_GUIDE.md` 批改。
4. 把错的写进 `progress.md` 的盲区台账，下一次验收先考这些。

## 怎么改图（Zed / GitHub）

- Markdown 预览是**只读**的；改的是 `.md` 文件里的 `mermaid` 代码块。
- 把 `填「...」` 替换成你的答案，保留外面的 `["..."]` 或 `{"..."}` 结构。
- 示例：
  ```text
  A["0 入队：填「谁把 Pod 放进 activeQ」"]
  ↓ 改成
  A["0 入队：informer → addPodToSchedulingQueue → activeQ"]
  ```
- Zed：命令面板 → `Markdown: Open Preview`；改源码后预览自动刷新。
- GitHub：点铅笔编辑代码块，切到 Preview 看渲染；PR review 里只能评论/建议，不能直接拖动节点。
- 不想碰 Mermaid 语法：直接填下面的「填空表」，效果一样。
