<div align="center">

<img src="docs/assets/hero-banner.svg" alt="Codex Swarm 横幅" width="100%" />

<br />
<br />

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg?style=flat-square)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg?style=flat-square&logo=python&logoColor=white)](requirements.txt)
[![Platform: Windows](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D6.svg?style=flat-square&logo=windows&logoColor=white)](#4-快速开始)
[![Protocol: MCP Streamable HTTP](https://img.shields.io/badge/MCP-Streamable%20HTTP-6366F1.svg?style=flat-square)](#3-系统架构)
[![Runtime: codex app-server](https://img.shields.io/badge/Codex-app--server%20JSON--RPC-10A37F.svg?style=flat-square)](#3-系统架构)

<p>
  <strong>在 OpenAI Codex 中实现类 Antigravity <code>/swarm</code> 的多智能体蜂群编排系统——支持同级点对点 <code>@mention</code> 唤醒、零 Token 挂起、Git Worktree 隔离以及蜂巢/提及图可视化看板。</strong>
</p>

<p>
  🌐 <a href="README.md">English</a> · <strong>简体中文</strong> · <a href="README.ja.md">日本語</a>
</p>

<p>
  <a href="#1-为什么选择-codex-swarm">核心优势</a> •
  <a href="#2-界面预览">界面预览</a> •
  <a href="#3-系统架构">系统架构</a> •
  <a href="#4-快速开始">快速开始</a> •
  <a href="#5-验证同级-p2p-自主协作">P2P 提示词</a> •
  <a href="#6-mcp-工具参考">MCP 工具</a>
</p>

</div>

---

## 1. 为什么选择 Codex Swarm？

Codex 原生子智能体采用严格的父子层级树结构：同级 Worker 无法直接对话、等待会持续占用活跃 Turn 超时窗口，且默认共享同一个工作目录。**Codex Swarm** 通过 `codex app-server` + 本地 Streamable HTTP MCP 消息总线补齐了这些底层原语，让你留在熟悉的 **Codex Desktop App / CLI** 中用 `$swarm` 直接调度完整蜂群。

| 核心能力 | Codex 原生子智能体 | Codex Swarm（路径 3 · 形态 A） |
|---|---|---|
| **同级 P2P `@mention` 通信** | 仅支持父子层级转发 | **真正点对点直连**（`author` ↔ `verifier` 通过 `@name` / `@all` / `@#channel` 互相唤醒） |
| **空闲挂起成本** | 活跃等待消耗 Turn 时长 | **零 Token 挂起**——发完消息结束当前轮，收到 `@mention` 时自动 `turn/start` / `turn/steer` 唤醒 |
| **工作区隔离** | 默认共享父级目录 | **自动创建独立 `git worktree`**（`.swarm-worktrees/<id>/<worker>`），并发改代码零冲突 |
| **单窗口一体体验** | 仅命令行 / 线程树 | **自动在 Codex 内置侧边栏浏览器（`iab`）打开并锁定看板**，另附桌面静默一键启动快捷方式 |
| **可视化关系图与回放** | 无全局看板与关系图 | **四标签离线看板**，提供 **蜂巢** 与 **提及图** 双模式及 `0.5×–4×` 时间轴回放 |
| **模型热切换** | 需新建会话重来 | 支持对 `waiting` 状态成员**保留 `threadId` 上下文热切备用模型** |
| **停滞监控与审批** | 需人工排查 | **内置 180s 停滞巡检（`[stall]`）** + 看板顶部 **允许本次 / 本会话放行 / 拒绝** 按钮 |

---

## 2. 界面预览

默认采用清爽浅色主题（支持一键切换深色），零外部 CDN 依赖纯离线运行，并专门针对 Codex 右侧边栏窄屏（`≤640px`）做了响应式适配。

<table>
  <tr>
    <td width="50%" align="center">
      <strong>🐝 关系图 · 蜂巢模式（Hive）</strong><br />
      <sub>中心皇冠蜂王 Coordinator、分组六边形进度、蓝色消息弧与琥珀色等待虚线箭头</sub><br /><br />
      <img src="docs/assets/preview-hive.png" alt="蜂巢视图" width="100%" />
    </td>
    <td width="50%" align="center">
      <strong>🕸️ 关系图 · 提及图（Mention Graph）</strong><br />
      <sub>有向同级交互网络，直观显示交互频次徽章（<code>×1</code>、<code>×2</code>）与当前流向</sub><br /><br />
      <img src="docs/assets/preview-mention.png" alt="提及图视图" width="100%" />
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <strong>📊 概览（Overview）</strong><br />
      <sub>核心指标卡、<code>plan.json</code> 任务分组、待处理审批与成员实时流式输出</sub><br /><br />
      <img src="docs/assets/preview-overview.png" alt="概览视图" width="100%" />
    </td>
    <td width="50%" align="center">
      <strong>💬 共享消息板（Message Board）</strong><br />
      <sub>按 <code>#seq</code> 递增的消息流、频道/状态筛选、<code>[done]</code> 标记与快捷 <code>@</code> 提及</sub><br /><br />
      <img src="docs/assets/preview-board.png" alt="消息板视图" width="100%" />
    </td>
  </tr>
</table>

---

## 3. 系统架构

<div align="center">
  <img src="docs/assets/architecture.svg" alt="Codex Swarm 系统架构图" width="100%" />
</div>

1. **留在熟悉的 Codex 窗口**：当前对话作为 `Coordinator`，通过 `$swarm` Skill 调用 `http://127.0.0.1:8765/mcp`。
2. **持久化 Worker 线程池**：本地 Python Daemon 托管 `codex app-server --stdio` 子进程。每个 Worker 拥有独立 `threadId`，发完消息即刻结束本轮 Turn，**休眠期不耗费任何 Token**。
3. **事件驱动精准唤醒**：一旦消息板出现 `@target`，Daemon 自动汇总未读 `#seq` 并调用 `turn/start`（空闲时）或 `turn/steer`（运行中插话）唤醒目标成员。
4. **单窗口侧边栏联动**：在 Codex Desktop App 中启动 `$swarm` 时，会自动拉起内置侧边栏浏览器（`iab`）打开并锁定看板页面，无需切出第二个浏览器窗口。

---

## 4. 快速开始

### 环境要求
- **Windows 10 / 11** + PowerShell
- **Python 3.11+**（`pip install -r requirements.txt`，仅需 `aiohttp`）
- **Git**（用于 `workspace="share"` 的 worktree 隔离）
- 已安装并登录 **OpenAI Codex Desktop App** 或 **Codex CLI**（自动探测 `CODEX_CLI_PATH`、`PATH` 或 `WindowsApps` 内置 `codex.exe`）

### 四条命令完成安装

```powershell
git clone https://github.com/moonrzz/codex-swarm.git
cd codex-swarm
pip install -r requirements.txt
.\install.ps1
```

`install.ps1` 会自动完成：
1. 安装便携版 `$swarm` Skill 至 `%USERPROFILE%\.agents\skills\swarm\SKILL.md`；
2. 备份 `%USERPROFILE%\.codex\config.toml` 并注册 `[mcp_servers.swarm_board]`（含 `default_tools_approval_mode = "approve"`）；
3. 在桌面创建 **「Codex 蜂群看板」** 静默一键启动快捷方式（传入 `-DesktopShortcut:$false` 可跳过）。

### 启动与使用

```powershell
# 手动后台启动（也可直接双击桌面快捷方式，或由 $swarm 自动拉起）
.\start-swarm-daemon.ps1 -Background

# 停止后台服务
.\stop-swarm-daemon.ps1
```

在 **Codex Desktop App / CLI** 中新建一个对话窗口，直接输入：

```text
$swarm 帮我把 auth 模块拆分成 token 和 session 两部分，补全单元测试并做代码审查
```

---

## 5. 验证同级 P2P 自主协作

想在不改动任何本地文件的前提下验证 Worker 之间的**平级直接对话与打回修改**？复制下面这段只读提示词到 Codex 即可实测：

<details>
<summary><strong>点击展开可直接复制的 P2P 联调提示词</strong></summary>

```text
$swarm 请帮我验证同级 Worker 之间的点对点（P2P）自主交流，不要改动任何本地文件：

1. 启动两个只读 Worker（workspace="inherit", sandbox="read-only"）：
   - `proposer`：提出一份「3 条极简代码审查清单」，完成后在消息板发消息直接 `@reviewer` 请它挑刺（注意：不要 `@coordinator`，也不要写 `[done]`），发完立刻结束回合。
   - `reviewer`：初始先待命，等收到 `@reviewer` 后，故意指出其中至少 1 条不够具体的地方，直接 `@proposer` 要求它补充量化标准（不要 `@coordinator`，不要写 `[done]`），发完立刻结束回合。
2. 要求 `proposer` 收到 `@proposer` 的打回意见后，给出修订后的第 2 版清单，再次 `@reviewer` 复审（仍不要 `@coordinator`）。
3. 要求 `reviewer` 复审通过后，由 `reviewer` 单独发一条 `@coordinator [done]` 总结两轮修改的最终结果。
4. 在上述 3 轮同级互动期间，你作为 Coordinator 不要插话中转，只在最后收到 `@coordinator [done]` 后向我汇报，并告诉我消息板上同级互 `@` 的 `#seq` 序号。
```

运行后打开看板 **关系图 → 提及图**，即可看到 `proposer ↔ reviewer` 之间绕过中心 `Coordinator` 的双向交互箭头与 `×2` 计数徽章。

</details>

---

## 6. MCP 工具参考

<details>
<summary><strong><code>http://127.0.0.1:8765/mcp</code> 暴露的 12 个工具一览</strong></summary>

| 工具名 | 适用角色 | 说明 |
|---|---|---|
| `swarm_init` | Coordinator | 创建绑定到 `repo_root` 与 `title` 的新蜂群会话 |
| `swarm_title` | Coordinator | 修改当前蜂群标题 |
| `swarm_plan` | Coordinator | 发布 `plan.json`（`goal` / `tasks` / `threads`）驱动概览与蜂巢 |
| `swarm_models` | Coordinator | 列出 `codex app-server` 当前可用模型 |
| `swarm_add` | Coordinator | 创建持久化 Worker（`inherit` 只读共享或 `share` 独立 git worktree） |
| `swarm_status` | 全体成员 | 查看成员状态、最新 `#seq`、看板地址与待处理审批 |
| `swarm_model` | Coordinator | 为 `waiting` 状态的成员保留 `threadId` 热切换模型 |
| `swarm_kill` | Coordinator | 永久终止 Worker（可选清理其 worktree 与临时分支） |
| `swarm_channel` | 全体成员 | 频道管理：`create` / `list` / `archive` / `subscribe` / `unsubscribe` |
| `post_message` | 全体成员 | 发送消息到共享消息板，自动唤醒 `@name` / `@all` / `@#channel` |
| `read_board` | 全体成员 | 按 `since` 序列号读取增量消息 |
| `swarm_wait` | 仅 Coordinator | 阻塞等待 `@coordinator` / `[done]` / `[stall]` 到达 |

</details>

---

## 7. Worktree 合并与目录结构

当并发修改者使用 `workspace="share"` 时，各自提交在 `swarm/<swarm_id>/<worker>` 分支：
1. 由只读 `verifier` 核对 diff 与测试结果；
2. 在主工作区合并已验收分支：`git merge --no-ff swarm/<swarm_id>/<worker>`；
3. 清理临时目录与分支：`swarm_kill(name="<worker>", remove_worktree=True, delete_branch=True)`。

- **保持 Codex「最近」列表整洁**：Worker 线程默认以 `ephemeral: true` 创建，不会在 Codex Desktop App 左侧「最近」列表产生一堆 `New Swarm Board message(s)...` 记录（如需调试落盘可加 `--persist-worker-threads`）。若需清理早期版本留下的历史条目，可执行：
  ```powershell
  python -m codex_swarm --cleanup-history
  ```

<details>
<summary><strong>项目结构与单元测试</strong></summary>

```powershell
python -m unittest discover -s tests -v
```

```text
codex-swarm/
├─ codex_swarm/
│  ├─ app_server.py    # codex app-server --stdio JSON-RPC 2.0 客户端
│  ├─ orchestrator.py  # @mention 唤醒路由、热切模型、审批队列与停滞巡检
│  ├─ mcp_http.py      # Streamable HTTP MCP 服务端 (/mcp)
│  ├─ web_ui.py        # 浅色优先四标签看板 + 蜂巢/提及图与时间轴回放
│  ├─ store.py         # SQLite WAL + 只追加 JSONL 持久化
│  ├─ worktree.py      # Git worktree 隔离与清理
│  └─ config.py        # 运行配置与 codex.exe 自动发现
├─ docs/assets/        # 矢量横幅、架构图与界面实景截图
├─ skills/swarm/SKILL.md
├─ assets/swarm-icon.ico
├─ tests/test_swarm_daemon.py
├─ install.ps1
├─ start-swarm-daemon.ps1
├─ stop-swarm-daemon.ps1
├─ launch-dashboard.ps1
└─ launch-dashboard-silent.vbs
```

</details>

---

## 开源协议

基于 [MIT License](LICENSE) 开源。
