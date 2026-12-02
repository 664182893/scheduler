# T1-1 流程图填空练习（自己填细节）

> 用途：不看书，先把图里的 `填「...」` 补上，再对照答案。图只是骨架，细节由你填。
> 规则：每个空都按「输入 / 输出 / 失败谁处理」三样写；填不出就写「断了」，不要猜。
> 对照答案：`docs/SCHEDULER_STUDY_GUIDE.md`、`docs/review-2026-11-18.md`、`docs/SCHEDULER_CALLCHAIN.md`。
> 后续每一步的流程图都追加到本文档（图 8、图 9……），不要只留在聊天里。

- 当前进度：细颗粒第 12 步 `bind` 已通过；终检 R1 通过，R2/R3 进行中
- 最近整理：2026-12-02


## 目录

- 图 1：主干 6 阶段
- 图 2：ScheduleOne 同步 / 异步
- 图 3：schedulePod 四个短路口
- 图 4：PreFilter / Filter / PostFilter
- 图 5：第 4 步 findNodesThatFitPod
- 图 6：第 5 步 RunPreFilterPlugins
- 图 7：第 6 步 findNodesThatPassFilters
- 图 8：第 8 步 prioritizeNodes
- 图 9：第 9 步 RunScorePlugins
- 图 10：第 10 步 selectHost
- 图 11：第 11 步 assume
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

第 12 步要填的 4 个空：

1. `bind` 里为什么用 `defer finishBinding`？成功/失败分别做什么？
2. `extendersBinding` 和 `RunBindPlugins` 的顺序？`bind` 自身发 HTTP 吗？最终谁发？
3. `DefaultBinder.Bind` 构造什么、调用哪个接口？失败返回什么？
4. `Pods.Bind` 失败后谁退账？两个动作 + 队列处理？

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
