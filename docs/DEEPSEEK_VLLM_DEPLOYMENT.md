# DeepSeek-R1-Distill-Qwen-7B 平台部署实操手册（Console 模型推理服务）

本文带你在 **Console 平台（模型中心 → 模型推理 → 创建部署）** 上把 `deepseek-ai/DeepSeek-R1-Distill-Qwen-7B` 起成一个 OpenAI 兼容的推理服务，并完成首次请求与基础性能记录。

对应学习路线图任务卡 **M0-1（让 vLLM 吐出第一个 token）** 与 **M0-2（打开张量并行）**。

> **和上一版的区别**：上一版是 `docker run vllm/vllm-openai` 手工起容器，需要自己准备 Linux GPU 主机、装 Docker + NVIDIA Container Toolkit、管模型缓存目录。
> 这一版改为**在平台上创建推理服务**：调度、GPU 分配、模型挂载、端口暴露、健康检查、网关都交给平台，你只需填「模型 + 镜像 + 启动命令 + 资源规格 + 端口」。**平台用的是 K8s + 调度器**，这正是这条学习线想让你体感的对象。

> **前置要求**：有 Console 平台账号，且所属项目在该可用区有 GPU 配额（公共资源池 SKU 或资源组）。没有 GPU 配额时页面能填完但会卡在调度失败。

---

## 0. 先搞清楚平台的两条部署路线

创建页顶部有两张卡片，选错会做无用功：

| 卡片 | `DeploymentType` | 适用场景 | 是否需要自己写启动命令 |
|---|---|---|---|
| **快速部署** | `platform` | 模型在【模型仓库】→【平台模型】里，且平台已内置该模型的启动模板 | 否（平台托管，端口固定只读 8200） |
| **自定义部署** | `custom` | 自建/自注册模型、要自己控制 vLLM 参数（TP、显存比例、max-model-len） | 是 |

**本文走「自定义部署」**。原因：我们自己注册的模型不属于「平台模型」，且 M0-2 要改 `--tensor-parallel-size`，必须能自己写命令。

**平台帮你兜掉的事情（对照上一版）**：

| 上一版手工做的事 | 平台上对应 | 说明 |
|---|---|---|
| 装 Docker + NVIDIA Container Toolkit | 不需要 | 运行时由平台提供 |
| `--gpus all` / `--gpus '"device=0"'` | **实例规格**（GPU 卡数） | 卡数写进 `InstanceType.GpuCount`，不是命令参数 |
| `-v ~/.cache/huggingface:/root/.cache/huggingface` | **模型来源选「自定义模型」** | 平台把模型文件挂到容器内固定路径 `/models` |
| `--model deepseek-ai/...` | 启动命令里写 `vllm serve /models` | 模型已经是本地目录，不再从 HF 下载 |
| `-p 127.0.0.1:8000:8000` | **存储与服务访问 → 调用端口 + 内网/公网调用** | 端口要命令与表单两处一致 |
| 手动 curl `/health` 判断起没起 | **健康检查（探针）** | 探针失败平台会重启 Pod |
| 手动 `docker ps` / 看日志 | **部署详情 → 实例/事件/日志** | |

---

## 1. 部署前准备（三件事，缺一件必卡）

### 1.1 确认可用区与 GPU 配额

进入创建页后第一件事是选**可用区**。后面的模型、镜像、SKU、资源组全部按可用区过滤，**先选可用区再选别的**，否则下拉是空的。

然后确认资源从哪来：

| 资源来源 | 什么时候用 | 需要填什么 |
|---|---|---|
| **公共资源池**（`SkuResourceScope: SkuPublic`） | 项目可用公池，按量计费 | 选一个 SKU（如 `ai.h20.8c.64g`） |
| **资源组**（`SkuResourceScope: quota`） | 有独占/共享配额组 | 选资源组 + 填 `GpuCount / CpuCount / Memory(GiB) / GpuType` + 优先级 |

学习场景建议**公共资源池 + 1 卡**，最省心。

### 1.2 把模型放进模型仓库（或用 GPFS 挂载）

平台不会替你去 Hugging Face 下载模型，模型必须先在平台里可见。三种来源，任选其一：

**方案 A（推荐）：社区导入（ModelScope）**

```
【模型仓库】→ 注册自定义模型 → 模型来源选「社区导入 / URL」
  填：https://modelscope.cn/models/deepseek-ai/DeepSeek-R1-Distill-Qwen-7B
  选：可用区（必须与后面部署的可用区一致）、模型类型、可见范围
  提交后等待下载任务变为「可用（available）」
```

平台用的是魔搭（ModelScope）而不是 Hugging Face，这一点比上一版省事——国内网络不用配代理。

**方案 B：本地上传 / 已有 GPFS 路径**

模型已在 GPFS 上时，注册模型时直接填 GPFS 源地址（同可用区）。适合几十 GB 以上的模型反复复用。

**方案 C：不走模型仓库，部署时用「存储挂载」**

创建页「模型来源」选**存储挂载**，然后填一行挂载：源地址 = GPFS 上模型目录，**目的地址必须等于启动命令里 `vllm serve` 后面的路径**（本文统一用 `/models`）。

> ⚠️ 三个坑：
> 1. 模型和部署**必须在同一个可用区**，跨可用区选不到。
> 2. 模型状态不是「可用」时，部署页的下拉里选得到但起不来。
> 3. 走「自定义模型」时模型会被自动挂到 `/models`，**不需要**再手工加 GPFS 挂载；只有走「存储挂载」才要自己填目的地址。

### 1.3 准备镜像

创建页「模型与镜像」区块：

| 字段 | 填什么 |
|---|---|
| **推理引擎** | **必须选 `vLLM`**（默认是 SGLang，不改会筛不到 vLLM 镜像） |
| **镜像来源** | `平台镜像`（平台已收录的 vLLM 镜像）/ `自定义镜像`（自己推到镜像仓库的） |
| **镜像** | 点输入框从抽屉里选，关键字搜索走 `TagKeyword` |

> ⚠️ **顺序有讲究**：平台镜像列表是按「推理引擎」反向筛选的——**不先选 vLLM，镜像框是禁用状态**（提示「请先选择推理框架」）。
>
> 国产卡（如沐曦）镜像里 `vllm` 可能不在默认 PATH 上，启动命令要写绝对路径 `/opt/conda/bin/vllm`；NVIDIA 卡一般直接 `vllm` 即可。这就是平台内置示例里「示例1（沐曦）/ 示例2（高性能卡）」的差别。

---

## 2. 创建推理服务（逐步填）

路径：**模型中心 → 模型推理 → 创建部署 → 选「自定义部署」**。

### 2.1 基本信息

| 字段 | 建议值 | 说明 |
|---|---|---|
| 部署名称 | `deepseek-r1-7b-vllm` | 短、可读，后面日志/监控都按它找 |
| 部署描述 | `M0-1 vLLM 单卡验证` | 可空 |
| 可用区 | 与模型一致的可用区 | 选错后面全部筛空 |
| 部署类型 | **自定义部署** | |
| 是否空闲释放 | **关闭** | 学习期间要常驻发请求；开着会在空闲后缩到 0，下次请求冷启动 |

### 2.2 模型与镜像

| 字段 | 填什么 |
|---|---|
| 模型来源 | **自定义模型**（走模型仓库方案 A/B）；或 **存储挂载**（方案 C） |
| 模型及版本 | `DeepSeek-R1-Distill-Qwen-7B` + 对应版本 |
| 推理引擎 | **vLLM** |
| 镜像来源 / 镜像 | 见 1.3 |

选中后页面上会有一行提示：**「模型将挂载至路径：`/models`」**——这就是启动命令里为什么写 `vllm serve /models`。

### 2.3 启动命令（最关键的一格）

点命令框右侧的「使用示例」会自动填入单卡通用模板，或直接粘贴下面这一行。

**单卡（M0-1）**：

```
vllm serve /models --served-model-name DeepSeek-R1-Distill-Qwen-7B --host 0.0.0.0 --port 8000 --tensor-parallel-size 1 --gpu-memory-utilization 0.82 --max-model-len 8192 --enable-prefix-caching --trust-remote-code
```

**双卡（M0-2）**：只改一个数字

```
vllm serve /models --served-model-name DeepSeek-R1-Distill-Qwen-7B --host 0.0.0.0 --port 8000 --tensor-parallel-size 2 --gpu-memory-utilization 0.82 --max-model-len 8192 --enable-prefix-caching --trust-remote-code
```

参数用意：

| 参数 | 为什么这么写 |
|---|---|
| `vllm serve /models` | 模型已被平台挂到 `/models`，是本地目录，不触发联网下载 |
| `--served-model-name DeepSeek-R1-Distill-Qwen-7B` | 对外暴露的 model 名。建议与模型仓库里的模型名保持一致，减少调用时的名字对不上 |
| `--host 0.0.0.0` | **必须**。绑 `127.0.0.1` 时平台探针和网关都打不进来 |
| `--port 8000` | **必须与 2.6 的「调用端口」一致**，不一致表现为 Pod Running 但请求 404/连接拒绝 |
| `--tensor-parallel-size N` | N 必须 = 实例规格的 GPU 卡数，两者要一起改 |
| `--gpu-memory-utilization 0.82` | 0.8~0.9 之间。OOM 先降这个，别急着加卡 |
| `--max-model-len 8192` | 7B 模型上限可更大，但 KV cache 吃显存，学习场景 8K 够用 |
| `--trust-remote-code` | Qwen 系 tokenizer 需要 |

> ⚠️ **必须写成单行**。平台把整条命令作为一个字符串下发，用 `\` + 换行在容器里会变成残缺命令或直接失败。点「使用示例」时平台会自动把换行合并成单行，手工粘贴时注意别带 `\`。

### 2.4 环境变量（可选但建议加）

| Key | Value | 作用 |
|---|---|---|
| `HF_HUB_OFFLINE` | `1` | 禁止 vLLM 联网回查 HF，避免内网环境卡在超时 |
| `CUDA_VISIBLE_DEVICES` | `0` | 单卡时锁卡；多卡（TP=2）时**不要填**或填 `0,1` |

环境变量不允许空 Key 或空 Value，提交前会拦。

### 2.5 资源规格

| 资源来源 | 填法 |
|---|---|
| 公共资源池 | 点「实例规格」→ 抽屉里选 SKU。7B + 8K 上下文，**单卡显存 ≥ 24GB** 即可（A10/L20/4090 级），H20 之类更宽裕 |
| 资源组 | 填 GPU 卡数 / CPU / 内存(GiB) / GPU 类型；优先级按组的上限取（未选组时默认 5） |

> ⚠️ **`GpuCount` 与 `--tensor-parallel-size` 必须对齐**：
> - TP=1 → `GpuCount=1`
> - TP=2 → `GpuCount=2`（**同一实例内 2 卡**，不是多机）
>
> TP 大于实际卡数会直接起不来（`world_size` 不足）；卡数大于 TP 会白占一张卡。

### 2.6 存储与服务访问（端口 + 访问方式）

| 字段 | 填什么 |
|---|---|
| **调用端口** | `8000`（与命令 `--port` 一致；自定义部署默认就是 8000） |
| **调用方式** | 勾选 **内网调用**；需要从集群外访问再加 **公网调用** |
| 所属网关 | 默认**共享网关**（专属网关仅支持公网调用，学习场景不必开） |
| 挂载存储（可选） | 与模型无关的数据盘；**模型文件行已占用 1 条挂载位**，数据盘最多再加 9 条 |

端口规则（平台契约，别踩）：

- **自定义部署**调用端口默认 `8000`，可改；**快速部署**端口恒为 `8200` 且只读。
- 端口合法范围 `1-65535`，越界提交前会被拦。
- 内网/公网任一开启，平台都会下发 `Ports[0]`；**公网还要额外下发 `NetworkAccessConfig`**，这条是自动的，不用管。
- 只勾内网 → 服务只在集群内可达；**不要为了图省事默认开公网**，公网走网关有鉴权和限流，但也意味着暴露面变大。

### 2.7 健康检查（决定"能不能起得来"）

平台默认给的就是 vLLM 友好的值，**建议直接打开存活 + 就绪探针**：

| 项 | 建议值 |
|---|---|
| 检查方式 | HTTP |
| 路径 | `/health`（vLLM 内置健康端点） |
| 端口 | 调用端口（`8000`，打开开关时会自动取当前调用端口快照） |
| 初始等待 | 存活/就绪 `60`，启动 `600` |
| 检查间隔 / 超时 | `60` / `10` |
| 成功 / 失败阈值 | 存活/就绪 `1/10`，启动 `1/20` |

> ⚠️ 两个细节：
> 1. 探针端口是**开关打开那一刻**从调用端口取的快照。先填端口再开探针；顺序反了探针端口是空的。
> 2. 7B 模型加载 + 权重 mmap 大概 1~3 分钟。**启动探针初始等待给到 600s**，否则会被判失败反复重启，看起来像"一直 CrashLoop"。

### 2.8 其余保持默认

| 字段 | 默认 |
|---|---|
| 副本数（`InstanceCount`） | `1`（学习场景不要多副本，先控变量） |
| 滚动更新 | `MaxSurge 25 / MaxUnavailable 25` |
| 网关配置 | 空闲超时 300s、重试 3 次、`5xx,connect-failure,refused-stream` |
| PD 分离 / 多机部署 | **都关闭**（M0-1/M0-2 用不到；PD 分离是后续场景，Prefill 端口固定 40000） |
| KV Cache | 关闭（要 sidecar + ZMQ 29955，先跑通再上） |
| 自动扩缩容 | 关闭（学习场景不需要） |

填完点**创建 / 提交**。

---

## 3. 提交后：怎么确认"真的起来了"

依次看这四处，任何一处不对都能定位到具体环节：

| 看哪里 | 正常表现 | 异常说明 |
|---|---|---|
| 列表页状态 | `创建中` → `运行中 / Running` | 长时间 `创建中` 多半在拉镜像 |
| `ReadyReplicas` | `1/1` | `0/1` 说明探针没过，去看事件 |
| 详情 → 实例/事件 | Pod 为 `Running` 且无 `FailedScheduling` | 有 `FailedScheduling` = GPU 配额/亲和性/资源不足，**不是模型问题** |
| 详情 → 日志 | 出现 `Application startup complete` / `Uvicorn running on http://0.0.0.0:8000` | 有 `CUDA out of memory` → 降 `--gpu-memory-utilization`；有 `model not found` → `/models` 没挂上（模型来源选错了） |

能点**服务调用**按钮的前提是详情里的 `Callable === true`，不是看 `Status`。

---

## 4. 发第一次请求（M0-1 的交付物）

打开**详情 → 服务调用**，抽屉里直接给内网 curl / 公网 curl / Python 三份示例，复制即可。手工版本如下。

### 4.1 内网调用

```
curl --fail --show-error http://<ClusterIp或ClusterDomain>/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{
    "model": "DeepSeek-R1-Distill-Qwen-7B",
    "messages": [
      {"role": "user", "content": "用三句话解释什么是 Kubernetes 调度器。"}
    ],
    "max_tokens": 256,
    "temperature": 0.6
  }'
```

```
curl --location 'http://10.68.146.102:80/v1/chat/completions' \
  --header 'Authorization: Bearer sk-nYvTXMnrs-Tl6LdnqK0URA' \
  --header 'Content-Type: application/json' \
  --data '{"model": "m-20261203182416-42p9p/models" ,"temperature":1.0,"stream": true,"messages":[{"role":"user","content":"用三句话解释什么是 Kubernetes 调度器"}] ,"max_tokens": 256,"temperature": 0.6'}'

- `ClusterIp` / `ClusterDomain` 从抽屉或详情页拿（平台按 `ClusterIp` → `ClusterDomain` 顺序取值）。
- **`model` 字段取值有坑**：抽屉里的示例用的是后端返回的 `ModelId`（形如 `m-xxxx/DeepSeek-R1-Distill-Qwen-7B`）。**如果报 `model not found`，先用 `GET /v1/models` 看 vLLM 实际注册的名字**——那个名字由 `--served-model-name` 决定。两边对不上时，把 `--served-model-name` 改成与 `ModelId` 后缀一致，或直接调用时用 `/v1/models` 返回的 id。

先探活：

```
curl --fail --show-error http://<ClusterIp或ClusterDomain>/health
curl --fail --show-error http://<ClusterIp或ClusterDomain>/v1/models
```

### 4.2 公网调用

勾了「公网调用」才有。基址来自网关 `Endpoint`（可能是裸域名也可能是带 `http://` 的地址，平台已处理），路径与内网一致。

### 4.3 测 TTFT 与总耗时（标准库脚本，无依赖）

把 `url` 换成你的内网地址，`model` 换成 `/v1/models` 返回的名字，任意能访问该地址的机器都能跑：

```python
import json
import time
import urllib.request

url = "http://<ClusterIp或ClusterDomain>/v1/chat/completions"
payload = {
    "model": "DeepSeek-R1-Distill-Qwen-7B",
    "messages": [{"role": "user", "content": "用三句话解释什么是 Kubernetes 调度器。"}],
    "max_tokens": 256,
    "temperature": 0.6,
    "stream": True,
}
request = urllib.request.Request(
    url,
    data=json.dumps(payload).encode("utf-8"),
    headers={"Content-Type": "application/json"},
    method="POST",
)
start = time.perf_counter()
first_content = None

with urllib.request.urlopen(request, timeout=600) as response:
    for raw_line in response:
        line = raw_line.decode("utf-8").strip()
        if not line.startswith("data: ") or line == "data: [DONE]":
            continue
        event = json.loads(line[6:])
        choices = event.get("choices", [])
        if not choices:
            continue
        content = choices[0].get("delta", {}).get("content", "")
        if content:
            now = time.perf_counter()
            if first_content is None:
                first_content = now
                print(f"\nTTFT (首段文本): {first_content - start:.3f} 秒")
            print(content, end="", flush=True)

end = time.perf_counter()
print(f"\n总耗时: {end - start:.3f} 秒")
if first_content is None:
    print("本次响应没有收到文本内容；请检查服务日志和响应格式。")
```

测到的 TTFT 是**客户端观察到的首段文本到达时间**，含网关排队 + 网络 + 推理，不等于模型内部纯计算时间。平台多了一层网关，TTFT 会比上一版直连 `127.0.0.1` 略高，这是正常的。

---

## 5. 记录什么（M0-1 的验收靠它）

显存在平台上不再靠 `nvidia-smi`：从**监控大盘**看该部署所在实例的 GPU 显存 / 利用率曲线，或从详情页的资源用量看。

| 项目 | 记录 |
|---|---|
| 日期 / 可用区 | 可用区A|
| 部署名称 / 部署 ID |deepseek-r1-7b-vllm |
| 资源来源 / SKU 或资源组 |fdj_buffer |
| GPU 型号 / 卡数（`GpuCount`） | 2卡|
| 镜像（含 tag） | registry.gate.yicloud.com.cn/library/vllm-openai:v0.24.0-cu129 |
| 推理引擎 / vLLM 版本（日志里看） | v0.24.0|
| 模型名 + 版本 | `DeepSeek-R1-Distill-Qwen-7B` |
| 启动命令（完整一行） | |
| 副本数 / TP | |
| 冷启动时长（提交 → `Running`） | |
| 空闲显存 / 请求中显存 | |
| TTFT（秒） | |
| 总耗时（秒） | |
| 现象与日志片段 | |

**验收问题**（能答上来才算过）：prefill 是一次性算完整个 prompt，decode 是逐 token 生成；前者是**算力密集**、受 `max-model-len` 和 prompt 长度影响，后者是**访存密集**、受 KV cache 带宽和 batch 影响。这就是为什么 TTFT 和「每 token 耗时」是两个不同指标。

---

## 6. M0-2：TP=1 vs TP=2 对比

两种做法，建议第二种：

**做法一：改现有部署**

编辑页可改镜像、命令、实例规格，但**改卡数 / 改 TP 属于规格变更，会重建实例重新调度**，TP=1 的那组数据就没了。想省资源可以这样做，但每次只改一个变量，改完重新记录。

**做法二（推荐）：两个部署并存对比**

保留 TP=1 的部署不动，再建一个 TP=2 的（名字加 `-tp2` 后缀），两个部署同时对同一提示词、同一 `max_tokens` 各跑 3 次取中位数。

| 指标 | TP=1 | TP=2 |
|---|---|---|
| TTFT（秒） | | |
| 总耗时（秒） | | |
| 单卡显存峰值 | | |
| 吞吐（token/s） | | |

**验收问题**：TP 不是越大越好——每层都有 all-reduce，卡越多通信开销越大；7B 这种小模型单卡放得下时，TP=2 常常**吞吐没涨、TTFT 反而变差**。要能说清「TP 解决的是显存装不下，不是性能不够」。

> 多机（`Topology`）和 PD 分离这轮都不开。真要开时：多机命令必须用平台注入的 `LWS_*` 变量（`${LWS_GROUP_SIZE}` / `${LWS_WORKER_INDEX:-0}` / `${LWS_LEADER_ADDRESS}`），Worker 命令额外加 `--headless`，Prefill 端口固定 `40000`。

---

## 7. 常见问题（都对应平台上的具体字段）

| 现象 | 优先查 |
|---|---|
| 模型下拉为空 | 可用区没选或选错；模型和部署不在同一可用区；模型状态不是「可用」 |
| 镜像框点不开 / 灰的 | **推理引擎没选 vLLM**（平台镜像按引擎反向筛选） |
| 镜像列表搜不到想要的 vLLM 镜像 | 搜的是 tag 关键字（`TagKeyword`），换个关键词或切「自定义镜像」到自己的镜像仓库 |
| Pod `FailedScheduling` | **不是模型问题**：GPU 配额不足、资源组没用满、亲和性把节点排除了。去看事件里的具体原因 |
| Pod `Running` 但请求 404 / 连接拒绝 | 命令 `--port` 与表单「调用端口」不一致；或命令里 `--host` 写成了 `127.0.0.1` |
| 一直重启 / `CrashLoopBackOff` | 启动探针初始等待太短（模型加载未完就被判死）；`CUDA out of memory`（降 `--gpu-memory-utilization`）；`--trust-remote-code` 没加 |
| `CUDA out of memory` | 卡上还有别的进程；`gpu-memory-utilization` 太高（先降到 0.75）；`max-model-len` 太大把 KV cache 撑爆 |
| `model not found` / `The model does not exist` | `/models` 没挂上（模型来源选错，或存储挂载的目的地址与命令路径不一致）；或 `model` 请求值与 `--served-model-name` 不一致 |
| 启动日志里在下载模型 | 命令里写成了 HF 模型 ID 而不是 `/models`；或模型没挂载成功 |
| 命令直接失败 / `No such file or directory` | 命令写成了多行（带 `\`）；国产卡要用绝对路径 `/opt/conda/bin/vllm` |
| 调度起来了但显存空跑（一张卡闲置） | `GpuCount` 大于 `--tensor-parallel-size` |
| 公网 502 | 网关没就绪 / 端口对不上 / 服务 `Callable=false`；先确认内网直连能通 |

---

## 8. 停止、扩缩容与清理

| 操作 | 入口 | 说明 |
|---|---|---|
| 停止 | 列表/详情 → 停止 | 释放 GPU，模型和部署配置保留 |
| 启动 | → 启动 | 重新调度，可能要等 GPU |
| 扩缩容 | → 扩缩容 | 改副本数（1~1500）。**改不了卡数和 TP**，那是规格 |
| 删除 | → 删除 | 彻底清理。模型仓库里的模型不受影响 |

学习完记得**停止**，公池按量计费会一直扣。

---

## 9. 安全与合规

- **优先内网调用**。公网调用只在你确实需要从集群外访问时开，且走共享网关的鉴权与限流，别把未鉴权的推理接口长期暴露。
- 不要为了"方便调试"把 `--host` 绑 `127.0.0.1` 后抱怨打不通——平台探针、网关都在别的 Pod 里。
- 镜像、模型、GPFS 路径都可能出现在日志和提交体里，**不要把账号、Token、内网地址粘进命令或环境变量**。
- 平台已提供租户/项目隔离，但同一资源组内的部署共享配额，注意别把配额打满影响他人。

---

## 附录 A：等价的 `CreateInferSet` 提交体

页面上填完点创建，前端 `buildPayload()` 提交的就是下面这个结构（PascalCase，字段名不能改大小写）。想用 API 或脚本批量建时照这个来。

```jsonc
{
  "Name": "deepseek-r1-7b-vllm",
  "Description": "M0-1 vLLM 单卡验证",
  "DeploymentType": "custom",
  "IsInference": true,
  "IsIdle": false,
  "ZoneId": "<ZONE_ID>",
  "Image": "<REGISTRY_NS>/vllm-openai:<TAG>",
  "Engine": "vllm",
  "Command": [
    "vllm serve /models --served-model-name DeepSeek-R1-Distill-Qwen-7B --host 0.0.0.0 --port 8000 --tensor-parallel-size 1 --gpu-memory-utilization 0.82 --max-model-len 8192 --enable-prefix-caching --trust-remote-code"
  ],
  "EnvVars": [{ "Key": "HF_HUB_OFFLINE", "Value": "1" }],
  "Model": { "Name": "DeepSeek-R1-Distill-Qwen-7B", "Namespace": "<PROJECT>", "Version": "<VERSION>" },

  "Replicas": 1,
  "InstanceCount": 1,
  "Distributed": false,
  "PdSeparationEnabled": false,

  "SkuResourceScope": "SkuPublic",
  "PublicSku": { "SkuId": "<SKU_ID>" },
  "Labels": { "sku-id": "<SKU_ID>" },

  "GpfsMounts": [],
  "Ports": [{ "Name": "vllm", "Port": 8000, "Protocol": "tcp" }],
  "PublicAccessEnabled": false,
  "PrivateAccessEnabled": true,
  "KVCacheEnable": false,

  "LivenessProbe": {
    "Enabled": true,
    "HttpGet": { "Scheme": "HTTP", "Path": "/health", "Port": "8000", "HttpHeaders": [] },
    "InitialDelaySeconds": 60, "PeriodSeconds": 60, "TimeoutSeconds": 10,
    "SuccessThreshold": 1, "FailureThreshold": 10
  },
  "ReadinessProbe": {
    "Enabled": true,
    "HttpGet": { "Scheme": "HTTP", "Path": "/health", "Port": "8000", "HttpHeaders": [] },
    "InitialDelaySeconds": 60, "PeriodSeconds": 60, "TimeoutSeconds": 10,
    "SuccessThreshold": 1, "FailureThreshold": 10
  },
  "StartupProbe": {
    "Enabled": true,
    "HttpGet": { "Scheme": "HTTP", "Path": "/health", "Port": "8000", "HttpHeaders": [] },
    "InitialDelaySeconds": 600, "PeriodSeconds": 60, "TimeoutSeconds": 10,
    "SuccessThreshold": 1, "FailureThreshold": 20
  },

  "RollingUpdate": { "MaxSurge": 25, "MaxUnavailable": 25 },
  "GatewayConfig": {
    "IdleTime": 300,
    "RetryOn": "5xx,connect-failure,refused-stream",
    "Attempts": 3,
    "Http2MaxRequests": 1024,
    "MaxPendingRequests": 128,
    "MaxRequestsPerConnection": 100
  }
}
```

资源组模式替换资源段：

```jsonc
{
  "SkuResourceScope": "quota",
  "QuotaGroup": { "Name": "<QUOTA_GROUP>", "Type": "gpu_workload", "AllocateScope": "quotagroup_private" },
  "InstanceType": { "GpuCount": 1, "CpuCount": 16, "Memory": 64, "GpuType": "<GPU_TYPE>" },
  "Priority": "5",
  "Affinity": { "PositiveTags": [], "NegativeTags": [] }
}
```

> 注意：`Replicas` 在平台语义里**无语义**（后端忽略），真实副本数走 `InstanceCount`；`Replicas` 与 `DecodeReplicas`/`PrefillReplicas` 在扩缩容接口里互斥。

---

## 附录 B：旧版 `docker run` 命令 → 平台字段映射

留着对照，方便理解平台抽象掉了什么。

| 旧版 docker 参数 | 平台字段 |
|---|---|
| `--gpus all` / `--gpus '"device=0"'` | `InstanceType.GpuCount`（或 SKU 决定的卡数） |
| `--ipc=host` | 平台自动配置 |
| `-p 127.0.0.1:8000:8000` | `Ports[{Name:'vllm',Port:8000}]` + `PrivateAccessEnabled` |
| `-v "$HOME/.cache/huggingface:/root/.cache/huggingface"` | 模型来源 = 自定义模型（自动挂 `/models`） |
| `--model deepseek-ai/DeepSeek-R1-Distill-Qwen-7B` | `Model{Name,Version}` + 命令里的 `/models` |
| `--served-model-name ...` | 命令参数（仍是命令参数） |
| `docker ps` / `docker logs` | 详情 → 实例 / 日志 |
| 手工 `curl /health` | 存活/就绪/启动探针 |
| `docker run --rm` | 停止 / 删除部署 |
| `HF_TOKEN` 安全注入 | 环境变量（`EnvVars`） |

---

## 10. 参考资料

- 平台部署创建/编辑参数契约：`console-portal/src/views/model-center/deployment/docs/API-PARAMS.md`
- 平台部署页面技术文档（含命令模板、探针默认值、SKU 筛选）：同目录 `CREATE.md`
- 启动命令示例（8 种场景内置模板）：`deployment/components/create/CommandConfig.vue`
- vLLM OpenAI 兼容服务：<https://docs.vllm.ai/en/latest/serving/openai_compatible_server.html>
- vLLM 引擎参数：<https://docs.vllm.ai/en/latest/configuration/engine_args.html>
- 模型页面（ModelScope）：<https://modelscope.cn/models/deepseek-ai/DeepSeek-R1-Distill-Qwen-7B>

> 模型本身是 DeepSeek-R1 **蒸馏到 Qwen 7B** 的版本，不是 DeepSeek 原生 V2/V3 架构。想换更小的跑通流程，可用 `DeepSeek-R1-Distill-Qwen-1.5B`，模型仓库里注册同名模型，命令里替换 `--served-model-name` 即可，其余步骤不变。
