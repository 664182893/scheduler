# Git 使用指南（新手全指南 · kube-scheduler 学习工作区）

> 面向**没有系统学过 git** 的使用者编写：先讲清概念，再给每天要用的命令，最后是出事时的救火手册。
> 环境基准：Windows + Git 2.49 + Zed 内置终端（sh）。
> 项目基准：`D:\code\GoCode\src\scheduler` 下**有两个独立仓库**，一个用来提交，一个只用来读源码。

## 目录

- [0. 怎么读这份手册](#0-怎么读这份手册)
- [第 1 部分：概念（读完再动手，约 15 分钟）](#第-1-部分概念读完再动手约-15-分钟)
  - [1.1 Git 到底在解决什么问题](#11-git-到底在解决什么问题)
  - [1.2 三个区域：工作区 / 暂存区 / 仓库](#12-三个区域工作区--暂存区--仓库)
  - [1.3 commit 是什么](#13-commit-是什么)
  - [1.4 分支只是一个指针](#14-分支只是一个指针)
  - [1.5 远程仓库：origin 是什么](#15-远程仓库origin-是什么)
  - [1.6 一张图串起来](#16-一张图串起来)
  - [1.7 读懂 `git status --short` 的符号](#17-读懂-git-status---short-的符号)
- [第 2 部分：一次性配置](#第-2-部分一次性配置)
- [第 3 部分：日常操作（90% 的时间只用这六步）](#第-3-部分日常操作90-的时间只用这六步)
  - [3.1 每天的标准循环](#31-每天的标准循环)
  - [3.2 `git add` 的三种粒度](#32-git-add-的三种粒度)
  - [3.3 提交信息怎么写](#33-提交信息怎么写)
  - [3.4 提交前一定先看 diff](#34-提交前一定先看-diff)
- [第 4 部分：本项目的两个仓库](#第-4-部分本项目的两个仓库)
- [第 5 部分：分支](#第-5-部分分支)
- [第 6 部分：撤销与回退（按危险度分级）](#第-6-部分撤销与回退按危险度分级)
- [第 7 部分：和远程仓库打交道](#第-7-部分和远程仓库打交道)
- [第 8 部分：临时保存改动（stash）](#第-8-部分临时保存改动stash)
- [第 9 部分：后悔药 reflog](#第-9-部分后悔药-reflog)
- [第 10 部分：仓库 B 的四个坑](#第-10-部分仓库-b-的四个坑)
- [第 11 部分：仓库 B 的三个高频场景](#第-11-部分仓库-b-的三个高频场景)
- [第 12 部分：常见困惑与故障速查表](#第-12-部分常见困惑与故障速查表)
- [第 13 部分：禁止清单（硬红线）](#第-13-部分禁止清单硬红线)
- [第 14 部分：一页纸速查](#第-14-部分一页纸速查)

---

## 0. 怎么读这份手册

按你的情况选入口：

| 你的情况 | 读哪里 |
|---|---|
| 完全没用过 git | 从第 1 部分顺读，第 3 部分必须练熟 |
| 只会 `add / commit / push`，不懂为什么 | 第 1 部分速读 + 第 6 部分（撤销最容易出事） |
| 马上要提交东西，只想抄命令 | 直接跳 [第 14 部分：一页纸速查](#第-14-部分一页纸速查) |
| 已经出事了（改动丢了 / 冲突了 / 推不上去） | 直接跳 [第 12 部分：故障速查表](#第-12-部分常见困惑与故障速查表) |

**全书统一约定：**

- 命令里的 `...` 表示「换成你自己的值」，不要原样复制。
- 本书的 git 命令统一加了 `--no-pager`，因为在 Zed 终端里 git 若进入 pager（分页器）会**卡住不动**，看起来像死机。
- 只读命令（`status` / `diff` / `log`）随便跑，**不会改任何东西**；写命令（`add` / `commit` / `push` / `reset` / `restore`）才需要谨慎。

---

## 第 1 部分：概念（读完再动手，约 15 分钟）

### 1.1 Git 到底在解决什么问题

一句话：**git 是给文件拍快照并记录快照之间的父子关系的工具。**

它解决的问题是：

- 我昨天写的版本还能找回来吗？
- 这一行是谁在什么时候改的、为什么改？
- 我和同事（或者另一台电脑）同时改了同一个文件，怎么合？

它不是网盘。**本地就有完整历史**，`push` 只是把本地历史同步到远端做备份/协作。

### 1.2 三个区域：工作区 / 暂存区 / 仓库

这是新手最需要先建立的心智模型。你在磁盘上看到的文件，和 git 记录的版本，中间隔着一层「暂存区」。

```
 你正在编辑的文件               git 记录的版本
 ┌────────────────┐   add    ┌──────────┐  commit  ┌──────────┐
 │  工作区         │ ───────> │  暂存区   │ ───────> │  仓库     │
 │ Working Dir     │          │  Index    │          │ .git     │
 │ (磁盘上的文件)   │ <─────── │ (待提交清单)│ <─────── │ (历史快照)│
 └────────────────┘ restore   └──────────┘  reset   └──────────┘
```

- **工作区（Working Directory）**：你用编辑器打开、正在改的那个文件。
- **暂存区（Staging Area / Index）**：一个「准备提交清单」。改完的文件得先放进来，才算「这次要提交」。
- **仓库（Repository / `.git` 目录）**：已经存下来的历史快照集合。

**类比**：寄快递。
- 工作区 = 桌上待寄的东西；
- `git add` = 把东西装进快递箱（装错了还能拿出来）；
- `git commit` = 封箱贴单，这一箱就进了历史记录，寄出去了；
- 暂存区就是这个「已经装箱但还没封箱」的箱子。

**为什么要有暂存区？** 因为它让你可以「改 10 个文件，但这次只提交其中 2 个」。没有它，你就只能全提交或全不提交。

### 1.3 commit 是什么

一个 **commit** 是：

1. 一份**完整快照**（不是 diff，是当时所有文件的状态）；
2. 指向**父 commit** 的指针（这样就串成了一条链）；
3. 作者、时间、提交信息；
4. 一个由内容算出来的唯一编号（**SHA**，40 位十六进制，日常只用前 7-8 位，如 `70bdc58`）。

所以「历史」本质是一条由 commit 组成的链：

```
A <── B <── C <── D
```

每个 commit 都记得自己的爹。找到 `D` 就找到了全部历史。这就是为什么 git 里最重要的东西是「**指针**」——`D` 这个位置一旦没人记住，历史就"看不见"了（但数据通常还在，见第 9 部分 reflog）。

**commit 是只读的。** 你不能「修改一个 commit」，只能新建一个。所谓"改提交信息"其实是新建一个内容相同、信息不同的 commit 并让指针指过去。

### 1.4 分支只是一个指针

新手最大的误解：以为分支是「一份代码的拷贝」。

**不是。分支只是一个写着 commit 编号的小纸条。**

```
                  master
                    │
                    ▼
A <── B <── C <── D

git switch -c feature     # 新建一张纸条 feature，也指向 D

                  master   feature
                    │        │
                    ▼        ▼
A <── B <── C <── D
```

你在 `feature` 上提交一次，只是：

```
                  master   feature
                    │        │
                    ▼        ▼
A <── B <── C <── D <── E
```

`master` 还停在 `D`，`feature` 前进到 `E`。**零拷贝、几乎零成本**。所以 git 里"多开分支"是好事，鼓励做。

还有一个特殊指针 **`HEAD`**：它表示「你现在站在哪」。`HEAD` 通常指向某个分支（如 `master`），也可能直接指向某个 commit（叫 **detached HEAD**，第 10 部分会详细讲，这是个坑）。

### 1.5 远程仓库：origin 是什么

`origin` 只是**远端仓库的默认代号**（可以叫别的名字，但约定俗成叫 origin）。

```
你的电脑                                    远端（GitHub）
 .git（完整历史）  ──── push ────>  origin/master
                 <─── fetch ─────
```

- `push`：把本地的新 commit 送到远端。
- `fetch`：把远端的新 commit **下载**到本地，但**不动你的工作区**。
- `pull` = `fetch` + `merge`（下载并合进当前分支）。
- **本地和远端是两个独立的仓库**，靠 push/fetch 同步。手机和电脑同步照片的类比很贴切：push 是上传，fetch 是下载。

关键概念 **tracking branch（跟踪分支）**：本地的 `master` 可以设置「跟踪 `origin/master`」，之后 `git status` 就能告诉你「你比远端领先几个 commit、落后几个」。

### 1.6 一张图串起来

```mermaid
graph LR
    W["工作区 磁盘文件"] -->|git add| S["暂存区 Index"]
    S -->|git commit| L["本地仓库 .git"]
    L -->|git push| R["远端 origin"]
    R -->|git fetch| L
    L -->|git restore| W
    S -->|"git restore --staged"| W
```

记住这张图，git 90% 的困惑都是「我现在在操作哪一段」。

### 1.7 读懂 `git status --short` 的符号

`git status` 是最该常用的命令。加 `--short` 输出紧凑，每行两个字符：

```
 M pkg/scheduler/scheduler.go
?? docs/GIT_GUIDE.md
A  docs/new-file.md
```

- **第 1 列** = 暂存区状态，**第 2 列** = 工作区状态。
- 常用符号：

| 符号 | 含义 |
|---|---|
| `??` | 未跟踪（untracked，git 从没见过这个文件） |
| ` M` | 工作区改了，**还没** `add` |
| `M ` | 改动**已经** `add` 进暂存区 |
| `MM` | 暂存后又改了一次 |
| `A ` | 新增文件已暂存 |
| ` D` / `D ` | 文件被删除（工作区 / 暂存区） |
| `R ` | 重命名 |

中文文件名可能显示成 `"\344\270\273..."` 这种八进制转义，执行下面这条配置即可正常显示：

```sh
git config --global core.quotepath false
```

---

## 第 2 部分：一次性配置

新机器只做一次，写入全局配置（`~/.gitconfig`）。

```sh
# 身份（每个 commit 都会记录，必须配置）
git config --global user.name  "Your Name"
git config --global user.email "you@example.com"

# 中文文件名正常显示，不要显示成 \344\270\273 这种转义
git config --global core.quotepath false

# 让 git 默认用 main 作为新仓库的初始分支（可选，本仓库用 master，不需要改）
# git config --global init.defaultBranch main
```

检查当前配置：

```sh
git config --global --list
```

> **不要**在项目里随手改 `core.autocrlf`。Windows 安装 git 时通常已选好合适的值。乱改会引发「只改了一行，diff 却显示整个文件都变了」，见第 12 部分。

### 让 git 在 Zed 终端里不卡住

Zed 内置终端有两条最常见的「假死」原因：

1. **进了 pager**（`log` / `diff` 输出太长时分页，按 `q` 才退出）。
   → 命令前加 `--no-pager`，或在配置里彻底关掉：

```sh
git config --global core.pager cat
```

2. **等编辑器输入**（`commit` 不带 `-m`、`rebase`、`merge` 需要写信息时）。
   → 用 `-m` 直接给信息；或临场加环境变量 `GIT_EDITOR=true`：

```sh
GIT_EDITOR=true git rebase origin/master
```

另外 `git status` 会顺手刷新 `.git/index`，在 IDE 里偶尔引起多余的写盘。想避免就用：

```sh
git --no-optional-locks status --short
```

---

## 第 3 部分：日常操作（90% 的时间只用这六步）

### 3.1 每天的标准循环

```sh
cd D:/code/GoCode/src/scheduler/scheduler

git --no-optional-locks status --short   # 1. 我改了哪些文件？
git --no-pager diff --stat               # 2. 改动量有多大？
git --no-pager diff                      # 3. 具体改了什么（重要！）
git add -u                               # 4. 把已跟踪文件的改动放进暂存区
git commit -m "Imperative subject line"  # 5. 封箱，写说明
git push origin master                   # 6. 同步到远端
```

**每一步在干什么，一句话版：**

| 步骤 | 命令 | 作用 | 是否可反悔 |
|---|---|---|---|
| 1 | `status` | 看有哪些改动 | 只读 |
| 2 | `diff --stat` | 看改了哪些文件、几行 | 只读 |
| 3 | `diff` | 看具体内容（提交前必看） | 只读 |
| 4 | `add` | 装进暂存区 | 能，`restore --staged` |
| 5 | `commit` | 存成历史快照 | 能，见第 6 部分 |
| 6 | `push` | 送到 GitHub | 麻烦，见第 7 部分 |

### 3.2 `git add` 的三种粒度

```sh
git add docs/worksheet-T1-1-flowchart.md progress.md   # 最精确：指定文件
git add -u                                             # 只加已跟踪文件的修改/删除（推荐日常用）
git add -A                                             # 全部：新增 + 修改 + 删除（会带上未跟踪文件，先看 status）
```

**区别一句话：**

- `git add <文件>`：只加你点名的。
- `git add -u`（`--update`）：不碰新文件，只处理 git 已经认识的文件。**最安全**。
- `git add -A`（`--all`）：连新建的未跟踪文件一起加。方便，但容易误加垃圾文件。

还有 `git add .`（当前目录及以下全部），在子目录执行时容易误伤，新手建议少用。

### 3.3 提交信息怎么写

本项目仓库历史统一风格：

- 祈使句，动词开头（当作给代码下命令："Fill..." 而不是 "Filled..."）
- 不超过 50 字符
- 结尾不加句号
- 想补充细节就空一行再写正文

```
✅ Fill prioritizeNodes worksheet answers
✅ Restore fill-in prompts for Filter execution
✅ Annotate scheduling_queue comments in Chinese
❌ update
❌ fix bug
❌ 修改了一些东西
```

多行提交：

```sh
git commit -m "Add T1-1 flowchart worksheet" -m "Covers the 6 stages of a pod lifecycle; each stage has a fill-in blank."
```

### 3.4 提交前一定先看 diff

这是防止事故最有效的一条习惯：

```sh
git --no-pager diff            # 工作区 vs 暂存区：你还没 add 的内容
git --no-pager diff --staged   # 暂存区 vs 最后一次 commit：你这次要提交的内容
git --no-pager diff --stat     # 只看统计，快速扫一眼有没有意外文件
```

> 如果你 `add` 之后又改了文件，`git diff` 和 `git diff --staged` 的结果会不一样。**提交前请以 `--staged` 的为准**，因为那才是真正要进 commit 的东西。

---

## 第 4 部分：本项目的两个仓库

先认清边界，这是本手册最重要的一节。

```
D:\code\GoCode\src\scheduler\        ← 普通父目录，不是 git 仓库
├── k8s-v1.32.0\                     ← 仓库 B：k8s 源码快照（只读参考 + 本地汉化）
└── scheduler\                       ← 仓库 A：学习工作区（日常提交都在这里）
```

| 项目 | 仓库 A `scheduler\` | 仓库 B `k8s-v1.32.0\` |
|---|---|---|
| remote | `git@github.com:664182893/scheduler.git` | `https://github.com/kubernetes/kubernetes.git` |
| 当前分支 | `master`，跟踪 `origin/master` | **detached HEAD** @ tag `v1.32.0` (`70d3cc98`) |
| clone 形态 | 普通（`.git` 约 725K） | **shallow depth=1** + **partial clone `blob:none`**（`.git` 约 47M） |
| 内容 | `plan/ docs/ acceptance/ logs/ scripts/ progress.md` 等 | 上游源码 + 你的汉化改动 + 未跟踪笔记 |
| 是否该 commit | **是** | **否**（只做本地参考） |
| 是否该 push | 是（推到自己的 fork） | **绝对不要** |

**铁律：任何写操作前先确认自己在哪个仓库。**

```sh
git --no-pager rev-parse --show-toplevel
```

输出到 `.../scheduler/scheduler` 就是仓库 A，输出到 `.../scheduler/k8s-v1.32.0` 就是仓库 B。

> 在父目录 `D:\code\GoCode\src\scheduler` 执行 git 命令会报 `fatal: not a git repository`，这是正常的——父目录本来就不是仓库。

### 仓库 A 的 `.gitignore` 已经在保护你

已排除：`/pkg/ /staging/ /test/ /cmd/ /go.mod /go.sum /LICENSE`、`/kubernetes-*/`、`.env`、`*.local`、`/.agents/source-root.local`、`/.local-backup/`、`/SCHEDULER_CALLCHAIN.md`、`/SCHEDULER_FAILURE_MATRIX.html`、`__pycache__/`、`*.pyc`。

**所以：源码快照永远不会被误推到这个仓库。**

但注意 `logs/` **没有**被排除。往里放日志前先 `ls -lh` 看大小，几百 MB 的原始日志不要进 git（历史里已经躺着若干日志文件，不要再加）。

---

## 第 5 部分：分支

### 5.1 为什么用分支

`master` 是「干净可用的主线」。做一段没把握的改动时，先开分支，改砸了直接丢掉，主线毫发无伤。

```sh
git switch -c docs/git-guide      # 新建分支并切过去（-c = create）
# ... 干活、commit ...
git switch master                 # 切回主线
git merge docs/git-guide          # 把分支合进主线
git branch -d docs/git-guide      # 合完删掉分支（-d 只删已合并的，安全）
```

新手用的旧命令对照（老教程里到处是 `checkout`）：

| 目的 | 现代命令（git ≥ 2.23，推荐） | 老命令（还能用） |
|---|---|---|
| 切换分支 | `git switch master` | `git checkout master` |
| 新建并切换 | `git switch -c feat` | `git checkout -b feat` |
| 恢复文件 | `git restore <file>` | `git checkout -- <file>` |

**本项目的现实建议**：仓库 A 只有你一个人用、只有主线，直接 `master` 上提交完全没问题。分支主要用于「试验性大改」或「想保留一版给自己对照」。

### 5.2 看清分支图

```sh
git --no-pager log --oneline --graph --all -15
```

- `--oneline` 一行一个 commit
- `--graph` 画分支线条
- `--all` 包含所有分支（不只当前）
- `-15` 只看最近 15 条

```sh
git --no-pager branch -vv    # 列本地分支 + 各自跟踪的远端 + 落后/领先
```

---

## 第 6 部分：撤销与回退（按危险度分级）

**这一节最容易永久丢东西，务必按顺序读。**

先记住一个判断顺序：

1. 改动**提交了吗**？（没提交 → 用 `restore` / `stash`）
2. 提交**推送了吗**？（没推送 → 可以用 `reset` 改历史；已推送 → 用 `revert`）
3. 不确定 → 先 `git stash push -m "backup"` 或 `git diff > backup.patch` 备份，再动手。

### 6.1 绿灯：完全不丢东西

```sh
# 把某个文件从暂存区拿出，但保留工作区的改动（最常用）
git restore --staged docs/review-2026-11-18.md

# 老写法（等价）
git reset HEAD docs/review-2026-11-18.md

# 暂存所有改动，工作区恢复干净（随时能 pop 回来）
git stash push -m "wip"
git stash list
git stash pop
```

### 6.2 黄灯：会丢工作区改动，但 commit 历史安全

```sh
# 丢掉某个文件尚未提交的修改，恢复成最后一次 commit 的样子
# 危险：这些改动没有 commit，丢了就没了
git restore docs/review-2026-11-18.md
```

> 注意：`git restore <file>` 是「拿仓库里的版本覆盖工作区」。**没有 commit 过的内容会消失。** 动手前先 `git --no-pager diff <file>` 看一眼。

### 6.3 橙灯：改历史（只在**没 push** 时使用）

```sh
# 撤销最近一次 commit，但改动全部退回暂存区（内容不丢）
git reset --soft HEAD~1

# 撤销最近一次 commit，改动退回工作区（内容不丢，但不再是暂存状态）
git reset --mixed HEAD~1      # --mixed 是默认值，可省略

# 撤销最近一次 commit，并且连改动一起丢掉（危险，内容会丢）
git reset --hard HEAD~1
```

三种 `reset` 的区别就一句话：

| 模式 | 撤销 commit | 清空暂存区 | 清空工作区 |
|---|---|---|---|
| `--soft` | ✅ | ❌ | ❌ |
| `--mixed`（默认） | ✅ | ✅ | ❌ |
| `--hard` | ✅ | ✅ | ✅（**丢代码**） |

> `HEAD~1` 表示「当前 commit 的爹」，也就是往前退一个。`HEAD~3` 就是退三个。

### 6.4 红灯：已经 push 了怎么办

**已经推送的 commit 不要用 `reset` 改**（会与远端分叉，只能靠 `--force`，很危险）。

正确做法是 `revert`：新建一个「反向 commit」，把那次改动抵消掉。

```sh
git revert <sha>        # 反做某次提交，会新建一个 commit
```

好处：历史完整、多人协作安全、随时能再 revert 回来。

### 6.5 一张决策表

| 我想…… | 命令 | 危险度 |
|---|---|---|
| 取消暂存（保留改动） | `git restore --staged <file>` | 绿灯 |
| 丢弃某文件未提交的改动 | `git restore <file>` | 黄灯 |
| 把改动暂存起来先干别的 | `git stash push -m "msg"` | 绿灯 |
| 撤销最近 commit，保留改动 | `git reset --soft HEAD~1` | 橙灯 |
| 撤销最近 commit，连改动一起丢 | `git reset --hard HEAD~1` | 红灯 |
| 已推送的提交要撤销 | `git revert <sha>` | 绿灯（安全） |
| 删掉一个文件但保留在历史里 | `git rm <file>` + commit | 黄灯 |
| 彻底恢复某文件到某版本 | `git restore --source=<sha> -- <file>` | 黄灯 |

---

## 第 7 部分：和远程仓库打交道

### 7.1 四个命令的关系

```mermaid
graph LR
    F["git fetch 只下载 不动工作区"] --> M["git merge 合并到当前分支"]
    F --> P["git pull 等于 fetch 加 merge"]
    M --> W["工作区"]
```

- **`git fetch origin`**：安全，只下载。想先看看远端有什么变化时用它。
- **`git pull origin master`**：下载 + 合并，一步到位。
- **`git push origin master`**：上传本地 commit。
- 首次推送新分支要加 `-u` 建立跟踪：`git push -u origin docs/git-guide`，之后就能直接 `git push`。

### 7.2 推送被拒绝（最常见）

```
! [rejected]  master -> master (non-fast-forward)
```

**原因**：远端有你没有的 commit（比如你在另一台机器推过，或者网页上改过文件）。git 不允许你直接覆盖。

**处理**（本项目单人仓库，推荐 rebase，历史更干净）：

```sh
git pull --rebase origin master
git push origin master
```

如果 rebase 过程中起冲突，见 7.4。

### 7.3 `git pull` 的两种模式

```sh
git pull --rebase origin master   # 把你的本地提交「搬到」远端最新提交之后（线性历史，推荐）
git pull --merge  origin master   # 生成一个 merge commit（历史有分叉）
```

设置默认行为，省得每次写：

```sh
git config --global pull.rebase true
```

### 7.4 解决冲突（这是新手最怕的，其实很机械）

冲突只发生在「你和远端改了同一文件的同一区域」。

**流程：**

1. `git status` 看哪些文件是 `both modified`（双方都改）。
2. 打开文件，会看到冲突标记：

   ```
   <<<<<<< HEAD
   你本地的内容
   =======
   远端（或另一个分支）的内容
   >>>>>>> origin/master
   ```

3. 手工编辑成你最终想要的样子，**把 `<<<<<<<`、`=======`、`>>>>>>>` 三行全部删掉**。
4. 标记为已解决并继续：

   ```sh
   git add <冲突文件>
   git rebase --continue     # 如果是在 rebase
   # 或
   git commit                # 如果是在 merge
   ```

5. 反悔了想回到冲突前：

   ```sh
   git rebase --abort        # 用于 rebase
   git merge --abort         # 用于 merge
   ```

> 原则：**冲突不是错误，是 git 在问你「这两版你要哪版」**。逐块选好、删掉标记、`add` 即可。

### 7.5 看远端有什么变化，但先不合并

```sh
git fetch origin
git --no-pager log --oneline HEAD..origin/master    # 远端有我本地没有的
git --no-pager log --oneline origin/master..HEAD    # 我本地有远端没有的（待推送）
git --no-pager diff HEAD origin/master --stat       # 差异文件统计
```

---

## 第 8 部分：临时保存改动（stash）

场景：改到一半，突然要切分支 / 要 pull，但不想提交半成品。

```sh
git stash push -m "half-done worksheet"   # 存起来（工作区变干净）
git stash list                            # 看存了哪些
git stash pop                             # 取出最近一个并删除记录
git stash apply                           # 取出但保留记录（可以重复取）
git stash drop                            # 丢弃最近一个
git stash push -m "annotations" -- pkg/scheduler   # 只存指定目录
```

**stash 是本地栈，不是备份。** 重要改动不要长期躺在 stash 里，容易被遗忘。

---

## 第 9 部分：后悔药 reflog

`reflog` 记录「HEAD 每一次移动」，本地保留 90 天。**它救过无数人的命。**

```sh
git --no-pager reflog
```

输出形如：

```
70bdc58 HEAD@{0}: commit: Fill prioritizeNodes worksheet answers
078d927 HEAD@{1}: commit: Restore fill-in prompts for Filter execution
70d3cc98 HEAD@{5}: checkout: moving from master to v1.32.0
```

**典型救援场景 1：`reset --hard` 丢了一个 commit**

```sh
git --no-pager reflog           # 找到丢之前的 sha
git branch rescue <sha>         # 建个分支把它捞回来
```

**典型救援场景 2：detached HEAD 上提交后切走了**

```sh
git --no-pager reflog           # 找到那个孤儿 commit
git branch rescue <sha>
```

**典型救援场景 3：误删了分支**

```sh
git --no-pager reflog
git branch recovered <sha>
```

> reflog 是**纯本地的、私有的**，不会推送到远端。所以别指望在另一台机器上用 reflog 找回。

---

## 第 10 部分：仓库 B 的四个坑

仓库 B（`k8s-v1.32.0`）是只读参考，但它的 clone 方式特殊，有四个坑必须知道。

### 坑 1：detached HEAD —— 改了不要直接切走

当前状态是「没有分支指向 HEAD，只是停在 tag `v1.32.0` 上」。此时 `git commit` 产生的提交**没有任何分支引用**，一旦 `git switch` 离开就可能"消失"（只留在 reflog 里）。

```sh
cd D:/code/GoCode/src/scheduler/k8s-v1.32.0

# 方案一：把现有汉化改动落到一个本地分支（推荐，可长期演进）
git switch -c study/v1.32.0-annotated
git add -u
git commit -m "Annotate scheduler comments in Chinese"

# 方案二：不建分支，只导出补丁带走
git --no-pager diff > annotations.patch

# 方案三：临时存起来，看完再回来
git stash push -m "annotations" -- pkg/scheduler

# 万一切走后才想起来 commit 丢了
git --no-pager reflog
git branch rescue <sha>
```

**绝不要 `git push`。** remote 是官方 kubernetes 仓库，没有写权限，也不该往那儿推。

### 坑 2：shallow clone —— 历史只有 1 个 commit

`git log` 只能看到 `70d3cc98`，`grafted` 表示这是浅边界。

```sh
# 补 100 个 commit（够用且不慢）
git fetch --deepen=100

# 全量补历史（几个 GB，慎用）
git fetch --unshallow

# 只补某个 tag，用于跨版本对比
git fetch --depth=1 origin refs/tags/v1.31.0:refs/tags/v1.31.0
```

影响：`git blame` 只能追溯到边界提交；`git log --follow` 无法跨改名追踪。
**需要看历史归属时，直接开 GitHub 网页版 blame，比补历史快。**

### 坑 3：partial clone（`blob:none`）—— 老文件的 blob 需要联网取

`git config remote.origin.partialclonefilter` = `blob:none`。读**未检出到工作区**的历史文件时会自动向 GitHub fetch。

```sh
# 离线时会报 "could not read blob"
git --no-pager show v1.32.0:pkg/scheduler/schedule_one.go
```

联网后重试即可，或先 `git fetch --refetch` 预热。

### 坑 4：`git status` 永远脏 —— 笔记和脚本被算成未跟踪

仓库 B 里未跟踪的文件（实测 6 项）：

- `.translate/`
- `lsp_daemon_test.py`
- `lsp_sim.py`
- `scheduler_one&handlers&framework.md`
- `主干链路-引导梳理.md`
- `主干链路-方法与调用栈.md`

**不要去改 `.gitignore`**（那本身会变成 tracked 修改）。用本地排除：

```sh
# 追加到 .git/info/exclude，只影响本机，不产生 diff
cat >> .git/info/exclude <<'EOF'
.translate/
lsp_daemon_test.py
lsp_sim.py
scheduler_one&handlers&framework.md
主干链路-引导梳理.md
主干链路-方法与调用栈.md
EOF
```

长期看更好的做法是把笔记移进仓库 A 的 `docs/`，让源码快照保持纯净。

---

## 第 11 部分：仓库 B 的三个高频场景

### 11.1 「我想看这行的上游原版英文」

汉化是**在同一行的英文注释之后追加中文，行数不变**，所以行号可以直接对齐：

```sh
# 看 schedule_one.go 第 158-172 行的原始内容
git --no-pager show v1.32.0:pkg/scheduler/schedule_one.go | sed -n '158,172p'

# 只对比某个文件：上游原版 vs 你的汉化版
git --no-pager diff --no-color -U0 -- pkg/scheduler/schedule_one.go
```

### 11.2 「怎么证明我只动了注释、没改代码」

利用 diff 的对称性做快速自检：

```sh
git --no-pager diff --stat
```

实测输出：

```
 4 files changed, 354 insertions(+), 354 deletions(-)
```

**insertions 与 deletions 完全相等** → 说明每一处都是「同一行内容被替换」，**总行数没有增加**，符合汉化规则（行内追加）。

如果数字不相等，说明有行被增删，逐个核查：

```sh
# 列出新增行里不含 "//" 的（即可能是代码改动）
git --no-pager diff -U0 -- pkg/scheduler | grep -E '^\+' | grep -v '//' | head -20
```

### 11.3 「误改了源码，想恢复单个文件」

```sh
# 先备份（汉化不可再生，除非重跑 scripts/apply-annotations.*）
mkdir -p ../backup && cp pkg/scheduler/schedule_one.go ../backup/schedule_one.go.bak

# 恢复成上游原版
git restore pkg/scheduler/schedule_one.go
```

或者用仓库 A 的一键恢复：

```sh
cd D:/code/GoCode/src/scheduler/scheduler
bash scripts/apply-annotations.sh     # 或 apply-annotations.ps1
```

---

## 第 12 部分：常见困惑与故障速查表

### 12.1 新手最常见的六个困惑

| 困惑 | 真相 |
|---|---|
| 「我只改了一行，diff 却显示整个文件都变了」 | 换行符 CRLF/LF 被改写。先 `git --no-pager diff --ignore-all-space` 确认，再查 `core.autocrlf` 设置。**别盲目提交整文件**。 |
| 「`add` 之后 `diff` 怎么空了」 | 因为 `git diff` 只看「工作区 vs 暂存区」。用 `git diff --staged` 看已暂存的。 |
| 「分支是不是复制了一份代码」 | 不是，分支只是一个指针（第 1.4 节）。 |
| 「commit 之后文件没变啊」 | commit 只记录快照，不改变磁盘文件。 |
| 「`git clone` 和别人代码不一样」 | 检查分支、tag、以及是否在 detached HEAD。 |
| 「删了文件 git 还知道」 | 因为删文件也是改动，需要 `git add` 或 `git add -u` 记录删除。 |

### 12.2 故障速查

| 症状 | 原因 | 处理 |
|---|---|---|
| `fatal: not a git repository` | 在父目录 `...\src\scheduler\` 执行 | `cd k8s-v1.32.0` 或 `cd scheduler` |
| `You are in 'detached HEAD' state` | 仓库 B 在 tag 上 | `git switch -c study/v1.32.0-annotated` |
| 提交后 `git log` 里找不到 | detached HEAD 上 commit 后切走了 | `git --no-pager reflog` → `git branch rescue <sha>` |
| `fatal: could not read blob` | partial clone 且离线 | 联网重试 |
| `git blame` 全指向 boundary | shallow clone | `git fetch --deepen=100`，或改用 GitHub 网页 |
| `git log` 只有一条 | shallow clone | 同上 |
| status 一堆中文 md 未跟踪 | 笔记放在快照目录里 | 写进 `.git/info/exclude` |
| status 里文件名是 `\344\270\273` | 中文转义 | `git config --global core.quotepath false` |
| Zed 终端里 git 卡住 | 进了 pager / 等 editor | 加 `--no-pager`；commit/rebase 前加 `GIT_EDITOR=true` |
| 把源码 stage 进去了 | 在仓库 B 跑了 `git add -A` | `git restore --staged .` 后重新挑选 |
| 推送被拒 `non-fast-forward` | 远端有新提交 | `git pull --rebase origin master` 后重推 |
| `error: Your local changes would be overwritten` | 切分支/pull 会覆盖未提交改动 | 先 `git stash push -m "wip"`，操作完再 `git stash pop` |
| `fatal: refusing to merge unrelated histories` | 两个仓库没有共同祖先 | 确认真的需要合并，再加 `--allow-unrelated-histories` |
| 冲突标记看不懂 | 见 7.4 | 手改 + `git add` + 继续 |

---

## 第 13 部分：禁止清单（硬红线）

- ❌ 在 `k8s-v1.32.0` 里执行 `git push`。
- ❌ 在 `k8s-v1.32.0` 里直接 `git add -A` + `commit`（先 `git switch -c` 建本地分支）。
- ❌ `git clean -fdx`：会删掉源码快照、`.translate/`、未跟踪笔记，**不可恢复**。
- ❌ `git push --force`（尤其仓库 A 的 `master`）。
- ❌ 把 `.local-backup/`、源码快照、原始大日志提交进仓库 A。
- ⚠️ `git reset --hard`、`git checkout -- .`、`git restore .` 这类批量覆盖命令，执行前先 `git stash push -m "backup"` 或确认 `diff` 内容。
- ⚠️ 删分支前先确认已合并：`git branch -d`（小写 d 才会拒绝删未合并分支，大写 `-D` 是强删）。

**通用安全习惯：**

1. 危险命令前先备份：`git stash push -m "before-xxx"` 或 `git --no-pager diff > backup.patch`。
2. 只读命令随便跑，写命令先看 `status`。
3. 不确定就 `git --no-pager reflog`，几乎所有本地误操作都救得回来。

---

## 第 14 部分：一页纸速查

```sh
# ===== 我在哪 =====
git --no-pager rev-parse --show-toplevel     # 当前在哪个仓库
git --no-optional-locks status --short       # 改了什么
git --no-optional-locks branch -vv           # 我在哪个分支、领先/落后几个

# ===== 看 =====
git --no-pager diff                          # 未暂存的改动
git --no-pager diff --staged                 # 将要提交的改动
git --no-pager diff --stat                   # 只看统计
git --no-pager log --oneline --graph --all -15
git --no-pager show <sha>:<path>             # 看某版本的某文件
git --no-pager blame <file>                  # 每行谁改的

# ===== 提交循环 =====
git add -u                                   # 暂存已跟踪文件的改动
git add <file1> <file2>                      # 暂存指定文件
git commit -m "Imperative subject line"      # 提交
git push origin master                       # 推送

# ===== 分支 =====
git switch -c feat/xxx                       # 新建并切换
git switch master                            # 切回
git merge feat/xxx                           # 合并
git branch -d feat/xxx                       # 删除已合并分支

# ===== 撤 =====
git restore --staged <file>                  # 取消暂存，保留改动
git restore <file>                           # 丢弃未提交改动（会丢内容）
git reset --soft HEAD~1                      # 撤销最近提交，保留改动
git revert <sha>                             # 反做已推送的提交（安全）
git stash push -m "msg"                      # 存起来
git stash list / pop / drop

# ===== 救 =====
git --no-pager reflog                        # 找回丢失的 commit
git branch rescue <sha>                      # 给孤儿 commit 建分支
git rebase --abort / git merge --abort       # 取消冲突操作
```

---

## 附：命令总览（按用途索引）

| 用途 | 命令 |
|---|---|
| 查看状态 | `status` `diff` `diff --staged` `diff --stat` |
| 查看历史 | `log` `show` `blame` `reflog` |
| 提交 | `add` `commit` `rm` `mv` |
| 分支 | `branch` `switch` `merge` `branch -d` |
| 远程 | `fetch` `pull` `push` `remote -v` |
| 撤销 | `restore` `reset` `revert` |
| 临时 | `stash` |
| 配置 | `config --global` |
| 定位 | `rev-parse --show-toplevel` |

---

> 本手册基于 2026-11-25 的实测仓库状态编写。
> 仓库状态会变（提交、分支、未跟踪文件都会增加），**手册中的「实测」数字请以你运行命令的结果为准**，不要当成恒定事实。
