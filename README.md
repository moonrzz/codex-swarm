# Codex Swarm

在 Windows 原生 OpenAI Codex Desktop App / CLI 中实现类 Antigravity `/swarm` 的多智能体蜂群协作系统：

- **单窗口协调体验**：留在你熟悉的 Codex 对话框，通过 `$swarm` 调用共享消息板 MCP（`http://127.0.0.1:8765/mcp`），并在 Codex Desktop App 内置侧边栏浏览器（`iab`）自动打开看板界面。
- **零成本挂起与精准 `@mention` 唤醒**：后台 Daemon 通过 `codex app-server --stdio`（JSON-RPC 2.0）管理持久化 Worker 线程；Worker 发完消息结束本轮 turn 即零成本挂起，有人 `@name` / `@all` / `@#channel` 时自动通过 `turn/start`（忙时 `turn/steer`）唤醒。
- **Git Worktree 隔离**：`workspace="share"` 自动在仓库 `.swarm-worktrees/<swarm_id>/<worker>` 创建独立分支，避免多成员并行修改同一文件冲突。
- **简体中文可视化看板（默认浅色主题）**：内置离线四标签网页看板（`概览` / `消息板` / `成员` / `关系图`），支持 **`蜂巢`（像素蜜蜂六边形）** 与 **`提及图`** 双视图、时间轴回放、实时输出流与审批一键放行。

---

## 1. 环境要求

- Windows 10 / 11 + PowerShell
- Python 3.11+（`pip install -r requirements.txt`，仅依赖 `aiohttp`）
- Git（用于 `workspace="share"` 的 worktree 隔离）
- 已登录并安装 OpenAI Codex Desktop App 或 Codex CLI（自动发现 `CODEX_CLI_PATH`、`PATH` 或 `WindowsApps` 内置 `codex.exe`）

---

## 2. 快速安装

```powershell
git clone https://github.com/moonrzz/codex-swarm.git
cd codex-swarm
pip install -r requirements.txt
.\install.ps1
```

`install.ps1` 会自动完成三件事：
1. 将便携版 `$swarm` Skill 安装到 `%USERPROFILE%\.agents\skills\swarm\SKILL.md`；
2. 备份并向 `%USERPROFILE%\.codex\config.toml` 追加 `[mcp_servers.swarm_board]`（含 `default_tools_approval_mode = "approve"`）；
3. 在桌面生成 **「Codex 蜂群看板」** 一键静默启动快捷方式（传入 `-DesktopShortcut:$false` 可跳过）。

---

## 3. 启动与日常使用

### 启停后台 Daemon

```powershell
# 后台静默启动（默认监听 127.0.0.1:8765）
.\start-swarm-daemon.ps1 -Background

# 前台调试启动
.\start-swarm-daemon.ps1

# 停止后台 Daemon
.\stop-swarm-daemon.ps1
```

也可以直接双击桌面的 **「Codex 蜂群看板」** 图标：若后台尚未启动会自动静默拉起，并在默认浏览器打开 `http://127.0.0.1:8765/`。

### 在 Codex 中发起蜂群

重启或新建 Codex 对话后，直接以 `$swarm` 激活协作：

```text
$swarm 帮我把 auth 模块拆分成 token 和 session 两部分，补全单元测试并做代码审查
```

- **单窗口侧边栏联动（Codex Desktop App）**：Codex 会检查并自动拉起后台 Daemon，随后调用内置侧边浏览器（`iab`）打开并锁定 `http://127.0.0.1:8765/`，无需额外打开第二个窗口。
- **关系图与时间轴回放**：切换到看板 **「关系图」** 标签页，可在 **「蜂巢」** 与 **「提及图」** 之间切换，支持 `0.5×–4×` 回放消息流转、查看实时进度与正在等待（虚线箭头）依赖。
- **收口方式**：
  - **短任务（默认）**：Coordinator 调用 `swarm_wait` 收集 `@coordinator [done]`，让 `verifier` 验收后合并 `swarm/...` 分支并清理 worktree。
  - **长任务（异步脱离）**：可在提示词中说明“派完活先结束本轮，我自己看看板”，完成后再回对话让 Coordinator 汇总合并。

---

## 4. Worktree 分支合并与清理

使用 `workspace="share"` 的写作者会在独立分支 `swarm/<swarm_id>/<worker>` 提交修改：
1. 由只读 `verifier`（`workspace="inherit"`, `sandbox="read-only"`）核对 diff 与测试结果；
2. Coordinator 或你在主工作区执行 `git merge --no-ff swarm/<swarm_id>/<worker>`；
3. 调用 `swarm_kill(name="<worker>", remove_worktree=True, delete_branch=True)` 清理工作区与临时分支。

---

## 5. 测试与目录结构

```powershell
python -m unittest discover -s tests -v
```

```text
codex-swarm/
├─ codex_swarm/
│  ├─ app_server.py    # codex app-server --stdio JSON-RPC 2.0 客户端
│  ├─ orchestrator.py  # @mention 唤醒、零成本挂起、热切模型、审批队列与停滞巡检
│  ├─ mcp_http.py      # Streamable HTTP MCP 服务端 (/mcp)
│  ├─ web_ui.py        # 简体中文四标签看板 + 蜂巢/提及图与时间轴回放
│  ├─ store.py         # SQLite WAL + JSONL 双写存储
│  ├─ worktree.py      # Git worktree 隔离与清理
│  └─ config.py        # 配置与 codex.exe 自动发现
├─ skills/swarm/SKILL.md
├─ assets/swarm-icon.ico
├─ tests/test_swarm_daemon.py
├─ install.ps1
├─ start-swarm-daemon.ps1
├─ stop-swarm-daemon.ps1
├─ launch-dashboard.ps1
└─ launch-dashboard-silent.vbs
```

---

## 6. 常见问题排查

- **Worker 触发命令/文件修改审批**：当 Worker 使用 `approval_policy="on-request"` 且触发需确认的操作时，看板 **概览 -> 待处理审批** 会出现「允许本次 / 本会话放行 / 拒绝」按钮（同时弹出桌面提醒），点击即可继续。
- **模型配额耗尽**：Daemon 会通知 `@coordinator`，可使用 `swarm_model(name="<worker>", model="<备用模型>")` 在**保留原 `threadId` 上下文**的前提下热切模型继续执行。
- **查看后台日志**：`data/daemon.stdout.log` 与 `data/daemon.stderr.log`。

---

## License

[MIT](LICENSE)
