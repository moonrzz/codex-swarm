"""SQLite (WAL) and append-only JSONL persistence for Codex Swarm."""

from __future__ import annotations

import json
import re
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

MENTION_RE = re.compile(r"(?<![A-Za-z0-9._-])@([a-zA-Z0-9][a-zA-Z0-9_-]{0,23})")
CHANNEL_MENTION_RE = re.compile(r"(?<![A-Za-z0-9._-])@#([a-zA-Z0-9][a-zA-Z0-9_-]{0,31})")


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def parse_mentions(text: str) -> tuple[list[str], list[str], str]:
    """Extract normalized @member, @#channel mentions, and message kind."""
    members: list[str] = []
    seen_m: set[str] = set()
    for m in MENTION_RE.finditer(text):
        name = m.group(1).lower()
        if name not in seen_m:
            seen_m.add(name)
            members.append(name)

    channels: list[str] = []
    seen_c: set[str] = set()
    for c in CHANNEL_MENTION_RE.finditer(text):
        ch = c.group(1).lower()
        if ch not in seen_c:
            seen_c.add(ch)
            channels.append(ch)

    lowered = text.lower()
    if "[stall]" in lowered:
        kind = "stall"
    elif "[done]" in lowered:
        kind = "done"
    else:
        kind = "normal"
    return members, channels, kind


class SwarmStore:
    """Thread-safe SQLite WAL + JSONL mirror backing the Swarm board."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.boards_dir = self.data_dir / "boards"
        self.boards_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.data_dir / "swarm.db"
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(
            str(self.db_path), check_same_thread=False, timeout=10.0
        )
        self._conn.row_factory = sqlite3.Row
        self._init_db()

    def _init_db(self) -> None:
        with self._lock:
            cur = self._conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL;")
            cur.execute("PRAGMA busy_timeout=5000;")
            cur.execute("PRAGMA foreign_keys=ON;")
            cur.executescript(
                """
                CREATE TABLE IF NOT EXISTS swarms (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    repo_root TEXT NOT NULL,
                    plan_json TEXT,
                    active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS channels (
                    swarm_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    topic TEXT NOT NULL DEFAULT '',
                    creator TEXT NOT NULL DEFAULT 'coordinator',
                    archived INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (swarm_id, name),
                    FOREIGN KEY (swarm_id) REFERENCES swarms(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS members (
                    swarm_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'worker',
                    model TEXT,
                    thread_id TEXT,
                    active_turn_id TEXT,
                    workspace_mode TEXT NOT NULL DEFAULT 'inherit',
                    cwd TEXT NOT NULL,
                    worktree_branch TEXT,
                    sandbox TEXT NOT NULL DEFAULT 'read-only',
                    approval_policy TEXT NOT NULL DEFAULT 'on-request',
                    channels_json TEXT NOT NULL DEFAULT '["main"]',
                    state TEXT NOT NULL DEFAULT 'waiting',
                    last_read_seq INTEGER NOT NULL DEFAULT 0,
                    last_post_seq INTEGER NOT NULL DEFAULT 0,
                    last_error TEXT,
                    killed INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (swarm_id, name),
                    FOREIGN KEY (swarm_id) REFERENCES swarms(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS messages (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    swarm_id TEXT NOT NULL,
                    channel TEXT NOT NULL DEFAULT 'main',
                    sender TEXT NOT NULL,
                    mentions_json TEXT NOT NULL DEFAULT '[]',
                    channel_mentions_json TEXT NOT NULL DEFAULT '[]',
                    body TEXT NOT NULL,
                    kind TEXT NOT NULL DEFAULT 'normal',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (swarm_id) REFERENCES swarms(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS approvals (
                    id TEXT PRIMARY KEY,
                    swarm_id TEXT NOT NULL,
                    member_name TEXT NOT NULL,
                    rpc_id TEXT NOT NULL,
                    method TEXT NOT NULL,
                    params_json TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    decision TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (swarm_id) REFERENCES swarms(id) ON DELETE CASCADE
                );
                """
            )
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def create_swarm(
        self, title: str, repo_root: str, plan: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        swarm_id = str(uuid.uuid4())
        now = utc_now()
        plan_str = json.dumps(plan, ensure_ascii=False) if plan else None
        with self._lock:
            cur = self._conn.cursor()
            cur.execute("UPDATE swarms SET active = 0 WHERE active = 1")
            cur.execute(
                """
                INSERT INTO swarms (id, title, repo_root, plan_json, active, created_at, updated_at)
                VALUES (?, ?, ?, ?, 1, ?, ?)
                """,
                (swarm_id, title, repo_root, plan_str, now, now),
            )
            cur.execute(
                """
                INSERT INTO channels (swarm_id, name, topic, creator, archived)
                VALUES (?, 'main', 'Primary swarm channel', 'coordinator', 0)
                """,
                (swarm_id,),
            )
            self._conn.commit()
        if plan:
            self._write_plan_file(swarm_id, plan)
        return self.get_swarm(swarm_id)  # type: ignore[return-value]

    def get_active_swarm(self, default_repo_root: str = ".") -> dict[str, Any]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM swarms WHERE active = 1 ORDER BY created_at DESC LIMIT 1"
            ).fetchone()
            if row:
                return self._row_to_swarm(row)
        return self.create_swarm("等待发起蜂群任务", default_repo_root)

    def get_swarm(self, swarm_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM swarms WHERE id = ?", (swarm_id,)
            ).fetchone()
            return self._row_to_swarm(row) if row else None

    def update_swarm_title(self, swarm_id: str, title: str) -> dict[str, Any]:
        now = utc_now()
        with self._lock:
            self._conn.execute(
                "UPDATE swarms SET title = ?, updated_at = ? WHERE id = ?",
                (title, now, swarm_id),
            )
            self._conn.commit()
        return self.get_swarm(swarm_id)  # type: ignore[return-value]

    def update_swarm_plan(self, swarm_id: str, plan: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        plan_str = json.dumps(plan, ensure_ascii=False)
        with self._lock:
            self._conn.execute(
                "UPDATE swarms SET plan_json = ?, updated_at = ? WHERE id = ?",
                (plan_str, now, swarm_id),
            )
            self._conn.commit()
        self._write_plan_file(swarm_id, plan)
        return self.get_swarm(swarm_id)  # type: ignore[return-value]

    def _write_plan_file(self, swarm_id: str, plan: dict[str, Any]) -> None:
        path = self.boards_dir / f"{swarm_id}_plan.json"
        path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")

    def _row_to_swarm(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "title": row["title"],
            "repo_root": row["repo_root"],
            "plan": json.loads(row["plan_json"]) if row["plan_json"] else None,
            "active": bool(row["active"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    # --- Channels ---

    def create_channel(
        self, swarm_id: str, name: str, topic: str = "", creator: str = "coordinator"
    ) -> dict[str, Any]:
        ch = name.strip().lower()
        with self._lock:
            self._conn.execute(
                """
                INSERT OR IGNORE INTO channels (swarm_id, name, topic, creator, archived)
                VALUES (?, ?, ?, ?, 0)
                """,
                (swarm_id, ch, topic, creator),
            )
            self._conn.commit()
        return self.get_channel(swarm_id, ch)  # type: ignore[return-value]

    def get_channel(self, swarm_id: str, name: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM channels WHERE swarm_id = ? AND name = ?",
                (swarm_id, name.lower()),
            ).fetchone()
            return dict(row) if row else None

    def list_channels(self, swarm_id: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM channels WHERE swarm_id = ? ORDER BY name", (swarm_id,)
            ).fetchall()
            return [
                {
                    "name": r["name"],
                    "topic": r["topic"],
                    "creator": r["creator"],
                    "archived": bool(r["archived"]),
                }
                for r in rows
            ]

    def archive_channel(self, swarm_id: str, name: str) -> bool:
        ch = name.lower()
        if ch == "main":
            raise ValueError("Cannot archive the 'main' channel.")
        with self._lock:
            cur = self._conn.execute(
                "UPDATE channels SET archived = 1 WHERE swarm_id = ? AND name = ?",
                (swarm_id, ch),
            )
            self._conn.commit()
            return cur.rowcount > 0

    # --- Members ---

    def upsert_member(
        self,
        swarm_id: str,
        name: str,
        *,
        role: str = "worker",
        model: str | None = None,
        thread_id: str | None = None,
        workspace_mode: str = "inherit",
        cwd: str = ".",
        worktree_branch: str | None = None,
        sandbox: str = "read-only",
        approval_policy: str = "on-request",
        channels: list[str] | None = None,
        state: str = "waiting",
        last_read_seq: int = 0,
    ) -> dict[str, Any]:
        ch_list = sorted(set(["main"] + [c.lower() for c in (channels or [])]))
        now = utc_now()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO members (
                    swarm_id, name, role, model, thread_id, workspace_mode, cwd,
                    worktree_branch, sandbox, approval_policy, channels_json,
                    state, last_read_seq, killed, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
                ON CONFLICT(swarm_id, name) DO UPDATE SET
                    role = excluded.role,
                    model = excluded.model,
                    thread_id = excluded.thread_id,
                    workspace_mode = excluded.workspace_mode,
                    cwd = excluded.cwd,
                    worktree_branch = excluded.worktree_branch,
                    sandbox = excluded.sandbox,
                    approval_policy = excluded.approval_policy,
                    channels_json = excluded.channels_json,
                    state = excluded.state,
                    last_read_seq = excluded.last_read_seq,
                    killed = 0,
                    updated_at = excluded.updated_at
                """,
                (
                    swarm_id,
                    name.lower(),
                    role,
                    model,
                    thread_id,
                    workspace_mode,
                    cwd,
                    worktree_branch,
                    sandbox,
                    approval_policy,
                    json.dumps(ch_list),
                    state,
                    last_read_seq,
                    now,
                ),
            )
            self._conn.commit()
        return self.get_member(swarm_id, name.lower())  # type: ignore[return-value]

    def get_member(self, swarm_id: str, name: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM members WHERE swarm_id = ? AND name = ?",
                (swarm_id, name.lower()),
            ).fetchone()
            return self._row_to_member(row) if row else None

    def get_member_by_thread(self, thread_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM members WHERE thread_id = ? ORDER BY updated_at DESC LIMIT 1",
                (thread_id,),
            ).fetchone()
            return self._row_to_member(row) if row else None

    def list_members(self, swarm_id: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM members WHERE swarm_id = ? ORDER BY name", (swarm_id,)
            ).fetchall()
            return [self._row_to_member(r) for r in rows]

    def update_member_fields(
        self, swarm_id: str, name: str, **fields: Any
    ) -> dict[str, Any] | None:
        if not fields:
            return self.get_member(swarm_id, name)
        allowed = {
            "model",
            "thread_id",
            "active_turn_id",
            "state",
            "last_read_seq",
            "last_post_seq",
            "last_error",
            "killed",
            "channels_json",
        }
        updates = []
        values: list[Any] = []
        for k, v in fields.items():
            if k == "channels":
                updates.append("channels_json = ?")
                values.append(json.dumps(sorted(set(["main"] + [c.lower() for c in v]))))
            elif k in allowed:
                updates.append(f"{k} = ?")
                values.append(v)
        if not updates:
            return self.get_member(swarm_id, name)
        updates.append("updated_at = ?")
        values.append(utc_now())
        values.extend([swarm_id, name.lower()])
        with self._lock:
            self._conn.execute(
                f"UPDATE members SET {', '.join(updates)} WHERE swarm_id = ? AND name = ?",
                values,
            )
            self._conn.commit()
        return self.get_member(swarm_id, name)

    def _row_to_member(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "swarm_id": row["swarm_id"],
            "name": row["name"],
            "role": row["role"],
            "model": row["model"],
            "thread_id": row["thread_id"],
            "active_turn_id": row["active_turn_id"],
            "workspace_mode": row["workspace_mode"],
            "cwd": row["cwd"],
            "worktree_branch": row["worktree_branch"],
            "sandbox": row["sandbox"],
            "approval_policy": row["approval_policy"],
            "channels": json.loads(row["channels_json"]),
            "state": row["state"],
            "last_read_seq": row["last_read_seq"],
            "last_post_seq": row["last_post_seq"],
            "last_error": row["last_error"],
            "killed": bool(row["killed"]),
            "updated_at": row["updated_at"],
        }

    # --- Messages ---

    def add_message(
        self, swarm_id: str, sender: str, body: str, channel: str = "main"
    ) -> dict[str, Any]:
        ch = channel.strip().lower() or "main"
        sender_norm = sender.strip().lower()
        mentions, channel_mentions, kind = parse_mentions(body)
        now = utc_now()
        with self._lock:
            cur = self._conn.cursor()
            cur.execute(
                """
                INSERT INTO messages (
                    swarm_id, channel, sender, mentions_json,
                    channel_mentions_json, body, kind, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    swarm_id,
                    ch,
                    sender_norm,
                    json.dumps(mentions),
                    json.dumps(channel_mentions),
                    body,
                    kind,
                    now,
                ),
            )
            seq = int(cur.lastrowid)
            cur.execute(
                "UPDATE members SET last_post_seq = ?, updated_at = ? WHERE swarm_id = ? AND name = ?",
                (seq, now, swarm_id, sender_norm),
            )
            cur.execute(
                "UPDATE swarms SET updated_at = ? WHERE id = ?", (now, swarm_id)
            )
            self._conn.commit()
        msg = {
            "seq": seq,
            "swarm_id": swarm_id,
            "channel": ch,
            "sender": sender_norm,
            "mentions": mentions,
            "channel_mentions": channel_mentions,
            "body": body,
            "kind": kind,
            "created_at": now,
        }
        jsonl_path = self.boards_dir / f"{swarm_id}.jsonl"
        with jsonl_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(msg, ensure_ascii=False) + "\n")
        return msg

    def get_head_seq(self, swarm_id: str) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT COALESCE(MAX(seq), 0) AS head FROM messages WHERE swarm_id = ?",
                (swarm_id,),
            ).fetchone()
            return int(row["head"]) if row else 0

    def read_messages(
        self,
        swarm_id: str,
        *,
        since: int = 0,
        limit: int = 50,
        channel: str | None = None,
        member_channels: list[str] | None = None,
        member_name: str | None = None,
    ) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT * FROM messages
                WHERE swarm_id = ? AND seq > ?
                ORDER BY seq ASC
                """,
                (swarm_id, since),
            ).fetchall()

        results: list[dict[str, Any]] = []
        ch_filter = channel.strip().lower() if channel else None
        allowed_ch = {c.lower() for c in member_channels} if member_channels else None
        m_name = member_name.lower() if member_name else None

        for r in rows:
            msg = self._row_to_message(r)
            if ch_filter and ch_filter != "*":
                if msg["channel"] != ch_filter:
                    continue
            elif ch_filter is None and allowed_ch is not None:
                direct = m_name and (
                    m_name in msg["mentions"] or "all" in msg["mentions"]
                )
                ch_call = any(cm in allowed_ch for cm in msg["channel_mentions"])
                if msg["channel"] not in allowed_ch and not direct and not ch_call:
                    continue
            results.append(msg)
            if len(results) >= limit:
                break
        return results

    def _row_to_message(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "seq": row["seq"],
            "swarm_id": row["swarm_id"],
            "channel": row["channel"],
            "sender": row["sender"],
            "mentions": json.loads(row["mentions_json"]),
            "channel_mentions": json.loads(row["channel_mentions_json"]),
            "body": row["body"],
            "kind": row["kind"],
            "created_at": row["created_at"],
        }

    # --- Approvals ---

    def create_approval(
        self,
        approval_id: str,
        swarm_id: str,
        member_name: str,
        rpc_id: str,
        method: str,
        params: dict[str, Any],
    ) -> dict[str, Any]:
        now = utc_now()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO approvals (
                    id, swarm_id, member_name, rpc_id, method, params_json, status, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, 'pending', ?)
                """,
                (
                    approval_id,
                    swarm_id,
                    member_name,
                    str(rpc_id),
                    method,
                    json.dumps(params, ensure_ascii=False),
                    now,
                ),
            )
            self._conn.commit()
        return self.get_approval(approval_id)  # type: ignore[return-value]

    def get_approval(self, approval_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM approvals WHERE id = ?", (approval_id,)
            ).fetchone()
            return self._row_to_approval(row) if row else None

    def resolve_approval(self, approval_id: str, decision: str) -> dict[str, Any] | None:
        with self._lock:
            self._conn.execute(
                "UPDATE approvals SET status = 'resolved', decision = ? WHERE id = ?",
                (decision, approval_id),
            )
            self._conn.commit()
        return self.get_approval(approval_id)

    def list_approvals(
        self, swarm_id: str, status: str | None = "pending"
    ) -> list[dict[str, Any]]:
        with self._lock:
            if status:
                rows = self._conn.execute(
                    "SELECT * FROM approvals WHERE swarm_id = ? AND status = ? ORDER BY created_at ASC",
                    (swarm_id, status),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM approvals WHERE swarm_id = ? ORDER BY created_at DESC LIMIT 50",
                    (swarm_id,),
                ).fetchall()
            return [self._row_to_approval(r) for r in rows]

    def _row_to_approval(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "swarm_id": row["swarm_id"],
            "member_name": row["member_name"],
            "rpc_id": row["rpc_id"],
            "method": row["method"],
            "params": json.loads(row["params_json"]),
            "status": row["status"],
            "decision": row["decision"],
            "created_at": row["created_at"],
        }
