<div align="center">

<img src="docs/assets/hero-banner.svg" alt="Codex Swarm バナー" width="100%" />

<br />
<br />

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg?style=flat-square)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg?style=flat-square&logo=python&logoColor=white)](requirements.txt)
[![Platform: Windows](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D6.svg?style=flat-square&logo=windows&logoColor=white)](#4-クイックスタート)
[![Protocol: MCP Streamable HTTP](https://img.shields.io/badge/MCP-Streamable%20HTTP-6366F1.svg?style=flat-square)](#3-アーキテクチャ)
[![Runtime: codex app-server](https://img.shields.io/badge/Codex-app--server%20JSON--RPC-10A37F.svg?style=flat-square)](#3-アーキテクチャ)

<p>
  <strong>OpenAI Codex 向けの Antigravity スタイル・マルチエージェント Swarm オーケストレーター。P2P <code>@mention</code> による自動ウェイクアップ、ゼロトークン待機、Git Worktree 分離、ハニカム／メンション関係図 Web UI を備えています。</strong>
</p>

<p>
  🌐 <a href="README.md">English</a> · <a href="README.zh-CN.md">简体中文</a> · <strong>日本語</strong>
</p>

<p>
  <a href="#1-codex-swarm-を選ぶ理由">特長</a> •
  <a href="#2-インターフェースプレビュー">プレビュー</a> •
  <a href="#3-アーキテクチャ">アーキテクチャ</a> •
  <a href="#4-クイックスタート">クイックスタート</a> •
  <a href="#5-p2p-協調の検証プロンプト">P2P 検証</a> •
  <a href="#6-mcp-ツールリファレンス">MCP ツール</a>
</p>

</div>

---

## 1. Codex Swarm を選ぶ理由

Codex 標準のサブエージェントは厳格な親子ツリー構造のため、兄弟ワーカー同士の直接会話ができず、待機中もアクティブ Turn のタイムアウトを消費し、作業ディレクトリも共有されます。**Codex Swarm** は `codex app-server` とローカル Streamable HTTP MCP バスを組み合わせることで、**Codex Desktop App / CLI** 内の `$swarm` からそのまま本格的な Swarm を運用できます。

| 機能 | Codex 標準サブエージェント | Codex Swarm（Path 3 · Form A） |
|---|---|---|
| **P2P `@mention` 通信** | 親 ↔ 子のリレーのみ | **ワーカー間の直接 P2P**（`author` ↔ `verifier` が `@name` / `@all` / `@#channel` で相互起動） |
| **待機コスト** | アクティブ待機がタイムアウトを消費 | **ゼロトークン待機** — 投稿後に Turn を終了し、`@mention` 受信時に `turn/start` / `turn/steer` で起動 |
| **ワークスペース分離** | 親と作業ディレクトリを共有 | 並列編集者ごとに **`git worktree` を自動作成**（`.swarm-worktrees/<id>/<worker>`） |
| **シングルウィンドウ体験** | CLI / スレッドツリーのみ | **Codex 内蔵サイドブラウザ（`iab`）でダッシュボードを自動表示**＋デスクトップショートカット |
| **関係図＆タイムライン再生** | 共有ボード・関係図なし | **4 タブ構成の Web UI**（**蜂巣 / ハニカム**・**メンション図**・`0.5×–4×` 再生） |
| **モデルホットスワップ** | 新規スレッドが必要 | `waiting` 中のワーカーの **`threadId` を保持したままモデルを切り替え** |
| **停滞検知と承認 UI** | 手動確認 | **180 秒停滞ウォッチドッグ（`[stall]`）** ＋ ワンクリック承認カード |

---

## 2. インターフェースプレビュー

ライトテーマ標準（ワンクリックでダーク切替可能）・CDN 不要の完全オフライン Web ダッシュボード（`http://127.0.0.1:8765/`）で、Codex サイドブラウザ（`≤640px`）にも最適化されています。

<table>
  <tr>
    <td width="50%" align="center">
      <strong>🐝 ハニカム図（蜂巣）＆タイムライン再生</strong><br />
      <sub>中央の女王蜂 Coordinator、グループ別六角形、青い送信矢印と琥珀色の待機破線</sub><br /><br />
      <img src="docs/assets/preview-hive.png" alt="ハニカム図" width="100%" />
    </td>
    <td width="50%" align="center">
      <strong>🕸️ メンション関係図（提及图）</strong><br />
      <sub>有向 P2P インタラクション網とやり取り回数バッジ（<code>×1</code>, <code>×2</code>）</sub><br /><br />
      <img src="docs/assets/preview-mention.png" alt="メンション関係図" width="100%" />
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <strong>📊 概要（概览）</strong><br />
      <sub>リアルタイム KPI、<code>plan.json</code> 進捗グループ、承認キュー、ライブ出力ストリーム</sub><br /><br />
      <img src="docs/assets/preview-overview.png" alt="概要タブ" width="100%" />
    </td>
    <td width="50%" align="center">
      <strong>💬 共有メッセージボード（消息板）</strong><br />
      <sub>連番 <code>#seq</code> フィード、チャンネルフィルタ、<code>[done]</code> バッジ、クイック <code>@mention</code></sub><br /><br />
      <img src="docs/assets/preview-board.png" alt="メッセージボード" width="100%" />
    </td>
  </tr>
</table>

---

## 3. アーキテクチャ

<div align="center">
  <img src="docs/assets/architecture.svg" alt="Codex Swarm アーキテクチャ" width="100%" />
</div>

1. **いつもの Codex 画面で操作**: 現在の Codex Desktop App / CLI スレッドが `Coordinator` となり、`$swarm` スキル経由で `http://127.0.0.1:8765/mcp` に接続します。
2. **永続ワーカープール**: ローカルの Python Daemon が `codex app-server --stdio` を常駐管理し、各ワーカーは独立した `threadId` で動作します。投稿後は即座に Turn を終了するため、待機中のトークン消費はゼロです。
3. **イベント駆動ウェイクアップ**: `@target` が投稿されると、Daemon が未読 `#seq` をまとめて `turn/start`（待機中）または `turn/steer`（稼働中）で即座に呼び起こします。
4. **1 ウィンドウ統合**: Codex Desktop App では `$swarm` 開始時に内蔵サイドブラウザ（`iab`）を自動で開き、ダッシュボードタブを固定表示します。

---

## 4. クイックスタート

### 動作要件
- **Windows 10 / 11** + PowerShell
- **Python 3.11+**（`pip install -r requirements.txt` — 依存パッケージは `aiohttp` のみ）
- **Git**（`workspace="share"` の worktree 分離用）
- サインイン済みの **OpenAI Codex Desktop App** または **Codex CLI**（`CODEX_CLI_PATH`、`PATH`、`WindowsApps` 内の `codex.exe` を自動検出）

### 4 コマンドでセットアップ

```powershell
git clone https://github.com/moonrzz/codex-swarm.git
cd codex-swarm
pip install -r requirements.txt
.\install.ps1
```

`install.ps1` は以下を自動構成します：
1. `$swarm` スキルを `%USERPROFILE%\.agents\skills\swarm\SKILL.md` に配置；
2. `%USERPROFILE%\.codex\config.toml` をバックアップし `[mcp_servers.swarm_board]`（`default_tools_approval_mode = "approve"`）を追記；
3. デスクトップにワンクリック起動ショートカットを作成（`-DesktopShortcut:$false` で省略可能）。

### 起動と利用方法

```powershell
# バックグラウンド Daemon を起動（$swarm やデスクトップショートカットからも自動起動）
.\start-swarm-daemon.ps1 -Background

# バックグラウンド Daemon を停止
.\stop-swarm-daemon.ps1
```

**Codex Desktop App / CLI** で新しいチャットを開き、次のように入力します：

```text
$swarm auth モジュールを token と session に分割し、単体テスト追加とコードレビューを行ってください
```

---

## 5. P2P 協調の検証プロンプト

ローカルファイルを一切変更せず、ワーカー同士の直接対話（リジェクト→修正→再レビュー）をすぐに試せる読み取り専用プロンプトです：

<details>
<summary><strong>クリックして P2P 検証プロンプトを表示</strong></summary>

```text
$swarm ファイルを編集せず、ワーカー同士の直接 P2P コラボレーションを検証してください：

1. 読み取り専用ワーカーを 2 名起動します（workspace="inherit", sandbox="read-only"）：
   - `proposer`: 最小限のコードレビューチェックリスト（3 項目）を作成し、`@reviewer` 宛に直接レビュー依頼を投稿して Turn を終了します（`@coordinator` と `[done]` は書かないこと）。
   - `reviewer`: `@reviewer` を受け取ったら、曖昧な点を最低 1 つ指摘し、`@proposer` 宛に直接定量的基準の追記を依頼して Turn を終了します（`@coordinator` と `[done]` は書かないこと）。
2. `proposer` は指摘を受けて第 2 版を作成し、再び `@reviewer` 宛に投稿します（まだ `@coordinator` には送らないこと）。
3. `reviewer` は第 2 版を確認後、最後に `@coordinator [done]` を投稿して 2 ラウンドの修正結果を要約します。
4. Coordinator 自身は途中で仲介せず、`@coordinator [done]` を受信した後に P2P の `#seq` 番号を添えて報告してください。
```

</details>

---

## 6. MCP ツールリファレンス

<details>
<summary><strong><code>http://127.0.0.1:8765/mcp</code> で公開される 12 ツール</strong></summary>

| ツール | 対象 | 説明 |
|---|---|---|
| `swarm_init` | Coordinator | `repo_root` と `title` に紐づく新しい Swarm を開始 |
| `swarm_title` | Coordinator | アクティブな Swarm のタイトルを更新 |
| `swarm_plan` | Coordinator | `plan.json`（`goal` / `tasks` / `threads`）を公開 |
| `swarm_models` | Coordinator | `codex app-server` で利用可能なモデル一覧を取得 |
| `swarm_add` | Coordinator | 永続ワーカーを生成（`inherit` または独立 `share` worktree） |
| `swarm_status` | 全員 | メンバー状態、最新 `#seq`、ダッシュボード URL、承認待ち一覧を取得 |
| `swarm_model` | Coordinator | `waiting` 中のワーカーの `threadId` を維持したままモデル変更 |
| `swarm_kill` | Coordinator | ワーカーを終了（任意で worktree とブランチも削除） |
| `swarm_channel` | 全員 | チャンネルの `create` / `list` / `archive` / `subscribe` / `unsubscribe` |
| `post_message` | 全員 | ボードへ投稿し、`@name` / `@all` / `@#channel` を自動起動 |
| `read_board` | 全員 | `since` 以降の未読メッセージを取得 |
| `swarm_wait` | Coordinator | `since` 以降の `@coordinator` / `[done]` / `[stall]` を待機 |

</details>

---

## 7. Worktree マージとプロジェクト構成

`workspace="share"` で起動したワーカーは `swarm/<swarm_id>/<worker>` ブランチにコミットします：
1. 読み取り専用 `verifier` に差分とテスト結果を検証させます；
2. 確認済みブランチを統合します：`git merge --no-ff swarm/<swarm_id>/<worker>`；
3. 作業ディレクトリと一時ブランチを片付けます：`swarm_kill(name="<worker>", remove_worktree=True, delete_branch=True)`。

- **Codex「最近」リストを汚さない設計**：ワーカースレッドはデフォルトで `ephemeral: true` で起動されるため、Codex Desktop App の履歴欄に `New Swarm Board message(s)...` が溜まりません（デバッグ用に残す場合は `--persist-worker-threads` を指定）。旧バージョンで残った履歴を削除するには次を実行します：
  ```powershell
  python -m codex_swarm --cleanup-history
  ```

<details>
<summary><strong>ディレクトリ構成とテスト実行</strong></summary>

```powershell
python -m unittest discover -s tests -v
```

```text
codex-swarm/
├─ codex_swarm/
│  ├─ app_server.py    # codex app-server --stdio JSON-RPC 2.0 クライアント
│  ├─ orchestrator.py  # @mention ルーティング、モデル切替、承認、停滞監視
│  ├─ mcp_http.py      # Streamable HTTP MCP サーバー (/mcp)
│  ├─ web_ui.py        # ライトテーマ標準 4 タブ UI ＋ ハニカム/メンション図
│  ├─ store.py         # SQLite WAL + 追記専用 JSONL 永続化
│  ├─ worktree.py      # Git worktree 分離・削除ヘルパー
│  └─ config.py        # 設定および codex.exe 自動検出
├─ docs/assets/        # ベクターバナー、構成図、UI スクリーンショット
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

## ライセンス

[MIT License](LICENSE) の下で公開されています。
