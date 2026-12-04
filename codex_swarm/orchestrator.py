"""Swarm orchestrator coordinating codex app-server workers and the shared board."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any

from .app_server import AppServerClient, AppServerError
from .config import SwarmConfig
from .store import SwarmStore
from .worktree import ensure_worktree, is_git_repo, remove_worktree

logger = logging.getLogger("codex_swarm.orchestrator")

WORKER_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,23}$")
CHANNEL_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")


def build_worker_instructions(
    *,
    name: str,
    role: str,
    cwd: str,
    workspace_mode: str,
    channels: list[str],
    swarm_title: str,
) -> str:
    worktree_note = (
        f"You have an isolated git worktree at `{cwd}` (workspace_mode='{workspace_mode}'). "
        "Commit your changes on your branch before posting `[done]`, and include the branch name and commit SHA."
        if workspace_mode == "share"
        else f"Your working directory is `{cwd}` (workspace_mode='{workspace_mode}'). "
        "Do NOT modify files unless explicitly instructed for this workspace."
    )
    return (
        f"You are worker `{name}` (role: {role}) in the Codex Swarm '{swarm_title}'.\n"
        f"Subscribed channels: {', '.join('#' + c for c in channels)}.\n"
        f"{worktree_note}\n\n"
        "### Collaboration Protocol (Swarm Board MCP `swarm_board`)\n"
        f"1. Always pass `sender=\"{name}\"` when calling `post_message`, and `member=\"{name}\"` when calling `read_board`.\n"
        "2. **NEVER call `swarm_wait`, `swarm_init`, or `swarm_plan`.** When you finish a step or hand off work, "
        "call `post_message` once to notify the next peer (`@<peer> ...`) or the coordinator (`@coordinator [done] <concise summary>`), "
        "then **END YOUR TURN IMMEDIATELY**. Ending your turn parks your thread at zero token cost; the Swarm Daemon will automatically wake your thread when someone `@mentions` you or `@all`.\n"
        "3. Refer to earlier board messages by sequence number (`#4`) instead of copy-pasting long reports.\n"
        "4. Only `@mention` the specific peer(s) who must act next (`@name` is a wakeup doorbell, never a CC). "
        "Tag `@coordinator [done] ...` when your final deliverable is ready or you hit a blocker.\n"
    )


class SwarmOrchestrator:
    """High-level coordinator connecting MCP tools, Web UI, SQLite store, and app-server."""

    def __init__(self, config: SwarmConfig, store: SwarmStore) -> None:
        self.config = config
        self.store = store
        self.app_server = AppServerClient(
            config.codex_bin,
            on_notification=self._on_app_notification,
            on_server_request=self._on_app_server_request,
        )

        self._sse_clients: set[asyncio.Queue[tuple[str, dict[str, Any]]]] = set()
        self._coord_events: dict[str, asyncio.Event] = {}
        self._member_locks: dict[str, asyncio.Lock] = {}
        self._pending_wakeups: dict[str, bool] = {}
        self._approval_futures: dict[str, asyncio.Future[dict[str, Any]]] = {}
        self._worker_streams: dict[str, str] = {}
        self._bg_tasks: set[asyncio.Task[Any]] = set()
        self._watchdog_task: asyncio.Task[None] | None = None
        self._last_activity_ts: float = time.monotonic()
        self._stall_notified_head: int = -1

    @property
    def mcp_url(self) -> str:
        return f"http://{self.config.host}:{self.config.port}/mcp"

    @property
    def dashboard_url(self) -> str:
        return f"http://{self.config.host}:{self.config.port}/"

    async def start(self, *, start_app_server: bool = True) -> None:
        self.store.get_active_swarm(str(Path.cwd()))
        if start_app_server:
            await self.app_server.start()
        self._watchdog_task = asyncio.create_task(
            self._stall_watchdog_loop(), name="swarm-stall-watchdog"
        )

    async def stop(self) -> None:
        if self._watchdog_task and not self._watchdog_task.done():
            self._watchdog_task.cancel()
            try:
                await self._watchdog_task
            except asyncio.CancelledError:
                pass
        for fut in list(self._approval_futures.values()):
            if not fut.done():
                fut.set_result({"decision": "decline"})
        self._approval_futures.clear()
        for task in list(self._bg_tasks):
            task.cancel()
        await self.app_server.stop()

    def _track_task(self, coro: Any) -> asyncio.Task[Any]:
        task = asyncio.create_task(coro)
        self._bg_tasks.add(task)
        task.add_done_callback(self._bg_tasks.discard)
        return task

    def _get_coord_event(self, swarm_id: str) -> asyncio.Event:
        ev = self._coord_events.get(swarm_id)
        if ev is None:
            ev = asyncio.Event()
            self._coord_events[swarm_id] = ev
        return ev

    def _get_member_lock(self, swarm_id: str, name: str) -> asyncio.Lock:
        key = f"{swarm_id}:{name}"
        lock = self._member_locks.get(key)
        if lock is None:
            lock = asyncio.Lock()
            self._member_locks[key] = lock
        return lock

    # --- SSE Pub/Sub ---

    def subscribe_sse(self) -> asyncio.Queue[tuple[str, dict[str, Any]]]:
        q: asyncio.Queue[tuple[str, dict[str, Any]]] = asyncio.Queue(maxsize=200)
        self._sse_clients.add(q)
        return q

    def unsubscribe_sse(self, q: asyncio.Queue[tuple[str, dict[str, Any]]]) -> None:
        self._sse_clients.discard(q)

    def broadcast_event(self, event_type: str, payload: dict[str, Any]) -> None:
        dead: list[asyncio.Queue[tuple[str, dict[str, Any]]]] = []
        for q in list(self._sse_clients):
            try:
                q.put_nowait((event_type, payload))
            except asyncio.QueueFull:
                dead.append(q)
        for q in dead:
            self._sse_clients.discard(q)

    # --- Swarm Lifecycle & Tools ---

    async def init_swarm(
        self, *, title: str, repo_root: str, plan: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        resolved_root = str(Path(repo_root).expanduser().resolve())
        swarm = self.store.create_swarm(title=title, repo_root=resolved_root, plan=plan)
        self._last_activity_ts = time.monotonic()
        self._stall_notified_head = -1
        self._worker_streams.clear()
        self.broadcast_event("swarm_updated", {"swarm": swarm})
        return {
            "status": "initialized",
            "swarm": swarm,
            "dashboard_url": self.dashboard_url,
        }

    async def set_title(self, title: str) -> dict[str, Any]:
        swarm = self.store.get_active_swarm()
        updated = self.store.update_swarm_title(swarm["id"], title)
        self.broadcast_event("swarm_updated", {"swarm": updated})
        return {"status": "titled", "title": updated["title"], "swarm_id": updated["id"]}

    async def set_plan(self, plan: dict[str, Any]) -> dict[str, Any]:
        swarm = self.store.get_active_swarm()
        updated = self.store.update_swarm_plan(swarm["id"], plan)
        self.broadcast_event("plan_updated", {"plan": updated["plan"]})
        return {"status": "planned", "plan": updated["plan"]}

    async def list_models(self) -> dict[str, Any]:
        models = await self.app_server.list_models()
        simplified = [
            {
                "id": m.get("id") or m.get("model"),
                "displayName": m.get("displayName"),
                "hidden": bool(m.get("hidden", False)),
            }
            for m in models
            if not m.get("hidden", False)
        ]
        return {"models": simplified}

    async def manage_channel(
        self,
        *,
        op: str,
        channel: str | None = None,
        topic: str = "",
        member: str | None = None,
    ) -> dict[str, Any]:
        swarm = self.store.get_active_swarm()
        swarm_id = swarm["id"]
        op_norm = op.strip().lower()
        if op_norm == "list":
            return {"channels": self.store.list_channels(swarm_id)}
        if not channel:
            raise ValueError("`channel` is required for this operation.")
        ch = channel.strip().lower()
        if not CHANNEL_NAME_RE.match(ch):
            raise ValueError(f"Invalid channel name '{channel}'.")
        if op_norm == "create":
            created = self.store.create_channel(swarm_id, ch, topic=topic)
            self.broadcast_event("channels_updated", {"channels": self.store.list_channels(swarm_id)})
            return {"status": "created", "channel": created}
        if op_norm == "archive":
            ok = self.store.archive_channel(swarm_id, ch)
            self.broadcast_event("channels_updated", {"channels": self.store.list_channels(swarm_id)})
            return {"status": "archived" if ok else "not_found", "channel": ch}
        if op_norm in ("subscribe", "unsubscribe"):
            if not member:
                raise ValueError("`member` is required for subscribe/unsubscribe.")
            m = self.store.get_member(swarm_id, member)
            if not m:
                raise ValueError(f"Unknown member '{member}'.")
            channels = list(m["channels"])
            if op_norm == "subscribe":
                if not self.store.get_channel(swarm_id, ch):
                    self.store.create_channel(swarm_id, ch, topic="")
                if ch not in channels:
                    channels.append(ch)
            else:
                if ch == "main":
                    raise ValueError("Members cannot unsubscribe from 'main'.")
                channels = [c for c in channels if c != ch]
            updated = self.store.update_member_fields(swarm_id, member, channels=channels)
            self.broadcast_event("roster_updated", {"members": self.store.list_members(swarm_id)})
            return {"status": op_norm + "d", "member": updated}
        raise ValueError(f"Unsupported channel op '{op}'.")

    async def add_worker(
        self,
        *,
        name: str,
        brief: str,
        role: str = "worker",
        model: str | None = None,
        workspace: str = "inherit",
        sandbox: str | None = None,
        approval_policy: str | None = None,
        fork_from: str | None = None,
        channels: list[str] | None = None,
    ) -> dict[str, Any]:
        worker_name = name.strip().lower()
        if not WORKER_NAME_RE.match(worker_name):
            raise ValueError(
                f"Invalid worker name '{name}'. Use 1-24 lowercase letters, digits, '-' or '_'."
            )
        if worker_name in ("all", "coordinator") or worker_name.startswith("coordinator-"):
            raise ValueError(f"Reserved worker name '{worker_name}'.")

        swarm = self.store.get_active_swarm()
        swarm_id = swarm["id"]
        existing = self.store.get_member(swarm_id, worker_name)
        if existing and not existing["killed"]:
            raise ValueError(f"Active worker '{worker_name}' already exists.")

        repo_root = Path(swarm["repo_root"])
        ws_mode = workspace.strip().lower()
        if ws_mode not in ("inherit", "share"):
            raise ValueError("`workspace` must be 'inherit' or 'share'.")

        wt_branch: str | None = None
        if ws_mode == "share":
            if not is_git_repo(repo_root):
                raise ValueError(
                    f"workspace='share' requires a Git repository, but '{repo_root}' is not a git repo."
                )
            wt_dir, wt_branch = ensure_worktree(repo_root, swarm_id, worker_name)
            worker_cwd = str(wt_dir.resolve())
            resolved_sandbox = sandbox or "workspace-write"
        else:
            worker_cwd = str(repo_root.resolve())
            resolved_sandbox = sandbox or "read-only"

        resolved_approval = approval_policy or self.config.default_approval_policy
        sub_channels = sorted(set(["main"] + [c.strip().lower() for c in (channels or []) if c.strip()]))
        for c in sub_channels:
            if not self.store.get_channel(swarm_id, c):
                self.store.create_channel(swarm_id, c, topic="")

        instructions = build_worker_instructions(
            name=worker_name,
            role=role,
            cwd=worker_cwd,
            workspace_mode=ws_mode,
            channels=sub_channels,
            swarm_title=swarm["title"],
        )
        thread_config = {
            "mcp_servers": {
                "swarm_board": {
                    "url": self.mcp_url,
                    "tool_timeout_sec": 300,
                    "startup_timeout_sec": 15,
                    "default_tools_approval_mode": "approve",
                }
            }
        }

        if fork_from:
            src = self.store.get_member(swarm_id, fork_from.strip().lower())
            if not src or not src.get("thread_id"):
                raise ValueError(f"Cannot fork from '{fork_from}': member or thread not found.")
            thread_res = await self.app_server.fork_thread(
                thread_id=src["thread_id"],
                cwd=worker_cwd,
                developer_instructions=instructions,
                model=model,
                sandbox=resolved_sandbox,
                approval_policy=resolved_approval,
                config=thread_config,
                ephemeral=self.config.ephemeral_workers,
            )
        else:
            thread_res = await self.app_server.start_thread(
                cwd=worker_cwd,
                developer_instructions=instructions,
                model=model,
                sandbox=resolved_sandbox,
                approval_policy=resolved_approval,
                config=thread_config,
                ephemeral=self.config.ephemeral_workers,
            )

        thread_obj = thread_res.get("thread") or {}
        thread_id = thread_obj.get("id")
        resolved_model = model or thread_res.get("model")
        if not thread_id:
            raise AppServerError(f"thread/start did not return thread.id: {thread_res}")

        head_seq = self.store.get_head_seq(swarm_id)
        member = self.store.upsert_member(
            swarm_id,
            worker_name,
            role=role,
            model=resolved_model,
            thread_id=thread_id,
            workspace_mode=ws_mode,
            cwd=worker_cwd,
            worktree_branch=wt_branch,
            sandbox=resolved_sandbox,
            approval_policy=resolved_approval,
            channels=sub_channels,
            state="waiting",
            last_read_seq=head_seq,
        )
        self.broadcast_event("roster_updated", {"members": self.store.list_members(swarm_id)})

        primary_channel = next((c for c in sub_channels if c != "main"), "main")
        brief_post = await self.post_message(
            sender="coordinator",
            text=f"@{worker_name} {brief}",
            channel=primary_channel,
        )

        return {
            "status": "added",
            "member": member,
            "brief_seq": brief_post["seq"],
            "dashboard_url": self.dashboard_url,
        }

    async def hot_switch_model(
        self,
        *,
        name: str,
        model: str,
        reason: str = "",
        resume_prompt: str | None = None,
    ) -> dict[str, Any]:
        swarm = self.store.get_active_swarm()
        swarm_id = swarm["id"]
        target = self.store.get_member(swarm_id, name.strip().lower())
        if not target or target["killed"]:
            raise ValueError(f"Active worker '{name}' not found.")
        if target["state"] == "working":
            raise ValueError(
                f"Worker '{name}' is currently working; wait until it finishes its turn before switching model."
            )

        old_model = target["model"]
        had_error = bool(target.get("last_error"))
        updated = self.store.update_member_fields(
            swarm_id, target["name"], model=model, last_error=None
        )
        self.broadcast_event("roster_updated", {"members": self.store.list_members(swarm_id)})

        resumed = False
        if (resume_prompt or had_error) and target.get("thread_id"):
            prompt_text = resume_prompt or (
                f"[System: Your model was switched from `{old_model}` to `{model}` "
                f"({reason or 'quota/capacity recovery'}). Check unread board messages with `read_board` "
                "and continue your unfinished task.]"
            )
            await self._start_member_turn(swarm_id, target["name"], prompt_text)
            resumed = True

        return {
            "status": "switched",
            "name": target["name"],
            "old_model": old_model,
            "new_model": model,
            "reason": reason,
            "resumed": resumed,
            "member": updated,
        }

    async def kill_worker(
        self,
        *,
        name: str,
        remove_wt: bool = False,
        delete_branch: bool = False,
    ) -> dict[str, Any]:
        swarm = self.store.get_active_swarm()
        swarm_id = swarm["id"]
        target = self.store.get_member(swarm_id, name.strip().lower())
        if not target:
            raise ValueError(f"Worker '{name}' not found.")

        if target["state"] == "working" and target.get("thread_id") and target.get("active_turn_id"):
            try:
                await self.app_server.interrupt_turn(
                    thread_id=target["thread_id"], turn_id=target["active_turn_id"]
                )
            except Exception as exc:
                logger.warning("Failed to interrupt %s on kill: %s", name, exc)

        self.store.update_member_fields(
            swarm_id, target["name"], killed=1, state="killed", active_turn_id=None
        )
        if remove_wt and target["workspace_mode"] == "share":
            try:
                remove_worktree(
                    Path(swarm["repo_root"]),
                    Path(target["cwd"]),
                    delete_branch=delete_branch,
                    branch=target.get("worktree_branch"),
                )
            except Exception as exc:
                logger.warning("Worktree cleanup warning for %s: %s", name, exc)

        self.broadcast_event("roster_updated", {"members": self.store.list_members(swarm_id)})
        return {"status": "killed", "name": target["name"], "worktree_branch": target.get("worktree_branch")}

    def get_status(self) -> dict[str, Any]:
        swarm = self.store.get_active_swarm()
        swarm_id = swarm["id"]
        return {
            "swarm": swarm,
            "head": self.store.get_head_seq(swarm_id),
            "app_server_running": self.app_server.is_running,
            "dashboard_url": self.dashboard_url,
            "channels": self.store.list_channels(swarm_id),
            "members": self.store.list_members(swarm_id),
            "approvals": self.store.list_approvals(swarm_id, status="pending"),
        }

    # --- Board & Wakeup Engine ---

    async def post_message(
        self, *, sender: str, text: str, channel: str = "main"
    ) -> dict[str, Any]:
        swarm = self.store.get_active_swarm()
        swarm_id = swarm["id"]
        ch = channel.strip().lower() or "main"
        ch_row = self.store.get_channel(swarm_id, ch)
        if ch_row and ch_row["archived"]:
            raise ValueError(f"Channel '#{ch}' is archived.")
        if not ch_row:
            self.store.create_channel(swarm_id, ch, creator=sender)

        msg = self.store.add_message(swarm_id, sender, text, ch)
        self._last_activity_ts = time.monotonic()
        self._stall_notified_head = -1
        self.broadcast_event("message", {"message": msg})
        self.broadcast_event("roster_updated", {"members": self.store.list_members(swarm_id)})

        # Wake matching worker threads asynchronously
        self._dispatch_wakeups(swarm_id, msg)

        # Wake coordinator if waiting
        sender_norm = msg["sender"]
        mentions = set(msg["mentions"])
        if sender_norm != "coordinator" and (
            "coordinator" in mentions or "all" in mentions or msg["kind"] in ("done", "stall")
        ):
            self._get_coord_event(swarm_id).set()
            if msg["kind"] in ("done", "stall") and self.config.desktop_notifications:
                self._notify_desktop(
                    f"Codex Swarm #{msg['seq']} ({sender_norm})",
                    msg["body"][:160],
                )

        return msg

    def read_board(
        self,
        *,
        member: str = "coordinator",
        since: int = 0,
        channel: str | None = None,
        limit: int = 50,
        status: bool = False,
    ) -> dict[str, Any]:
        swarm = self.store.get_active_swarm()
        swarm_id = swarm["id"]
        if status:
            return self.get_status()

        m_name = member.strip().lower()
        member_row = self.store.get_member(swarm_id, m_name)
        member_channels = member_row["channels"] if member_row else None

        messages = self.store.read_messages(
            swarm_id,
            since=since,
            limit=limit,
            channel=channel,
            member_channels=member_channels,
            member_name=m_name,
        )
        head = self.store.get_head_seq(swarm_id)
        if member_row and messages:
            max_seen = max(m["seq"] for m in messages)
            if max_seen > member_row["last_read_seq"]:
                self.store.update_member_fields(swarm_id, m_name, last_read_seq=max_seen)
        return {"messages": messages, "head": head, "swarm_id": swarm_id}

    async def wait_for_coordinator(
        self, *, since: int, mentions_only: bool = True, timeout_sec: int = 240
    ) -> dict[str, Any]:
        swarm = self.store.get_active_swarm()
        swarm_id = swarm["id"]
        ev = self._get_coord_event(swarm_id)

        def matching_messages() -> list[dict[str, Any]]:
            msgs = self.store.read_messages(swarm_id, since=since, limit=50)
            if not mentions_only:
                return [m for m in msgs if m["sender"] != "coordinator"]
            return [
                m
                for m in msgs
                if m["sender"] != "coordinator"
                and (
                    "coordinator" in m["mentions"]
                    or "all" in m["mentions"]
                    or m["kind"] in ("done", "stall")
                )
            ]

        deadline = time.monotonic() + max(1, min(timeout_sec, 280))
        while True:
            ev.clear()
            found = matching_messages()
            if found:
                return {
                    "woke_by": "message",
                    "messages": found,
                    "head": self.store.get_head_seq(swarm_id),
                    "members": self.store.list_members(swarm_id),
                }
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return {
                    "woke_by": "timeout",
                    "messages": [],
                    "head": self.store.get_head_seq(swarm_id),
                    "members": self.store.list_members(swarm_id),
                }
            try:
                await asyncio.wait_for(ev.wait(), timeout=min(remaining, 15.0))
            except asyncio.TimeoutError:
                continue

    def _dispatch_wakeups(self, swarm_id: str, msg: dict[str, Any]) -> None:
        mentions = set(msg["mentions"])
        ch_mentions = set(msg["channel_mentions"])
        sender = msg["sender"]
        members = self.store.list_members(swarm_id)

        for m in members:
            name = m["name"]
            if m["killed"] or name == sender:
                continue
            m_channels = set(m["channels"])
            direct = name in mentions or "all" in mentions
            ch_called = any(c in m_channels for c in ch_mentions)
            if direct or ch_called:
                self._track_task(self._wake_worker(swarm_id, name, msg))

    async def _wake_worker(
        self, swarm_id: str, member_name: str, trigger_msg: dict[str, Any]
    ) -> None:
        async with self._get_member_lock(swarm_id, member_name):
            member = self.store.get_member(swarm_id, member_name)
            if not member or member["killed"] or not member.get("thread_id"):
                return

            unread = self.store.read_messages(
                swarm_id,
                since=member["last_read_seq"],
                limit=30,
                member_channels=member["channels"],
                member_name=member_name,
            )
            if not unread:
                unread = [trigger_msg]
            max_seq = max(u["seq"] for u in unread)

            formatted_lines = [
                f"#{u['seq']} [#{u['channel']}] {u['sender']}: {u['body']}"
                for u in unread
            ]
            wakeup_prompt = (
                "New Swarm Board message(s) addressing you:\n\n"
                + "\n".join(formatted_lines)
                + f"\n\nRespond on the board via `post_message(sender=\"{member_name}\", ...)` "
                "when needed, then end your turn so your thread parks at zero cost."
            )

            if member["state"] == "working" and member.get("active_turn_id"):
                try:
                    await self.app_server.steer_turn(
                        thread_id=member["thread_id"],
                        expected_turn_id=member["active_turn_id"],
                        text=wakeup_prompt,
                    )
                    self.store.update_member_fields(
                        swarm_id, member_name, last_read_seq=max_seq
                    )
                    return
                except AppServerError as exc:
                    logger.info(
                        "steer_turn for %s failed (%s); queueing wakeup for turn end",
                        member_name,
                        exc,
                    )
                    self._pending_wakeups[f"{swarm_id}:{member_name}"] = True
                    return

            self.store.update_member_fields(
                swarm_id, member_name, last_read_seq=max_seq
            )
            await self._start_member_turn(swarm_id, member_name, wakeup_prompt)

    async def _start_member_turn(
        self, swarm_id: str, member_name: str, prompt_text: str
    ) -> None:
        member = self.store.get_member(swarm_id, member_name)
        if not member or member["killed"] or not member.get("thread_id"):
            return
        self._worker_streams[member_name] = ""
        self.store.update_member_fields(
            swarm_id, member_name, state="working", last_error=None
        )
        self.broadcast_event("roster_updated", {"members": self.store.list_members(swarm_id)})

        try:
            res = await self.app_server.start_turn(
                thread_id=member["thread_id"],
                text=prompt_text,
                model=member.get("model"),
                cwd=member.get("cwd"),
            )
            turn_id = (res.get("turn") or {}).get("id")
            if turn_id:
                self.store.update_member_fields(
                    swarm_id, member_name, active_turn_id=turn_id, state="working"
                )
        except Exception as exc:
            logger.exception("Failed to start turn for worker %s", member_name)
            self.store.update_member_fields(
                swarm_id, member_name, state="waiting", active_turn_id=None, last_error=str(exc)
            )
            self.broadcast_event("roster_updated", {"members": self.store.list_members(swarm_id)})

    # --- App Server Notifications & Approvals ---

    async def _on_app_notification(self, method: str, params: dict[str, Any]) -> None:
        thread_id = params.get("threadId")
        if not thread_id:
            return
        member = self.store.get_member_by_thread(thread_id)
        if not member:
            return
        swarm_id = member["swarm_id"]
        name = member["name"]

        if method == "turn/started":
            turn_id = (params.get("turn") or {}).get("id")
            self.store.update_member_fields(
                swarm_id, name, state="working", active_turn_id=turn_id, last_error=None
            )
            self.broadcast_event("roster_updated", {"members": self.store.list_members(swarm_id)})

        elif method == "item/agentMessage/delta":
            delta = params.get("delta") or ""
            if delta:
                buf = (self._worker_streams.get(name, "") + delta)[-16384:]
                self._worker_streams[name] = buf
                self.broadcast_event(
                    "worker_delta", {"member": name, "delta": delta, "text": buf}
                )

        elif method == "turn/completed":
            turn = params.get("turn") or {}
            status = turn.get("status")
            err = turn.get("error")
            err_msg = None
            if status == "failed" or err:
                if isinstance(err, dict):
                    err_msg = err.get("message") or json.dumps(err, ensure_ascii=False)
                else:
                    err_msg = str(err or "Turn failed")
            async with self._get_member_lock(swarm_id, name):
                self.store.update_member_fields(
                    swarm_id,
                    name,
                    state="waiting",
                    active_turn_id=None,
                    last_error=err_msg,
                )
            self._last_activity_ts = time.monotonic()
            self.broadcast_event("roster_updated", {"members": self.store.list_members(swarm_id)})

            if err_msg:
                await self.post_message(
                    sender="system",
                    text=f"@coordinator Worker `{name}` turn failed: {err_msg}",
                )
            elif self._pending_wakeups.pop(f"{swarm_id}:{name}", False):
                latest_member = self.store.get_member(swarm_id, name)
                if latest_member and not latest_member["killed"]:
                    unread = self.store.read_messages(
                        swarm_id,
                        since=latest_member["last_read_seq"],
                        limit=20,
                        member_channels=latest_member["channels"],
                        member_name=name,
                    )
                    if unread:
                        self._track_task(self._wake_worker(swarm_id, name, unread[-1]))

    async def _on_app_server_request(
        self, rpc_id: Any, method: str, params: dict[str, Any]
    ) -> dict[str, Any]:
        thread_id = params.get("threadId")
        member = self.store.get_member_by_thread(thread_id) if thread_id else None
        if not member:
            active = self.store.get_active_swarm()
            swarm_id = active["id"]
            member_name = "unknown"
        else:
            swarm_id = member["swarm_id"]
            member_name = member["name"]

        if method not in (
            "item/commandExecution/requestApproval",
            "item/fileChange/requestApproval",
            "applyPatchApproval",
            "execCommandApproval",
            "item/permissions/requestApproval",
        ):
            return {}

        approval_id = uuid.uuid4().hex[:12]
        approval = self.store.create_approval(
            approval_id, swarm_id, member_name, str(rpc_id), method, params
        )
        loop = asyncio.get_running_loop()
        fut: asyncio.Future[dict[str, Any]] = loop.create_future()
        self._approval_futures[approval_id] = fut
        self.broadcast_event("approval_requested", {"approval": approval})
        if self.config.desktop_notifications:
            self._notify_desktop(
                f"Approval needed: {member_name}",
                f"Method: {method} — open {self.dashboard_url}",
            )
        try:
            return await fut
        finally:
            self._approval_futures.pop(approval_id, None)

    def decide_approval(self, approval_id: str, decision: str) -> dict[str, Any]:
        approval = self.store.get_approval(approval_id)
        if not approval:
            raise ValueError(f"Approval '{approval_id}' not found.")
        method = approval["method"]
        dec = decision.strip()
        if method in ("applyPatchApproval", "execCommandApproval"):
            mapped = "approved" if dec in ("accept", "acceptForSession", "approved") else "denied"
            payload: dict[str, Any] = {"decision": mapped}
        elif method == "item/permissions/requestApproval":
            perms = approval["params"].get("permissions") or {}
            payload = {"permissions": perms if dec in ("accept", "acceptForSession", "approved") else {}}
        else:
            mapped = dec if dec in ("accept", "acceptForSession", "decline") else "decline"
            payload = {"decision": mapped}

        updated = self.store.resolve_approval(approval_id, dec)
        fut = self._approval_futures.get(approval_id)
        if fut and not fut.done():
            fut.set_result(payload)
        self.broadcast_event("approval_resolved", {"approval": updated})
        return updated or approval

    # --- Stall Watchdog & Desktop Notifications ---

    async def _stall_watchdog_loop(self) -> None:
        try:
            while True:
                await asyncio.sleep(30)
                swarm = self.store.get_active_swarm()
                swarm_id = swarm["id"]
                members = [m for m in self.store.list_members(swarm_id) if not m["killed"]]
                if not members:
                    continue
                if any(m["state"] == "working" for m in members):
                    continue
                head = self.store.get_head_seq(swarm_id)
                if head == 0 or head == self._stall_notified_head:
                    continue
                idle_sec = time.monotonic() - self._last_activity_ts
                if idle_sec < self.config.stall_interval_sec:
                    continue
                recent = self.store.read_messages(swarm_id, since=max(0, head - 1), limit=5)
                last_msg = recent[-1] if recent else None
                if last_msg and last_msg["kind"] in ("done", "stall") and last_msg["sender"] == "coordinator":
                    continue
                self._stall_notified_head = head
                roster_summary = ", ".join(f"{m['name']}={m['state']}" for m in members)
                await self.post_message(
                    sender="monitor",
                    text=(
                        f"@coordinator [stall] No board activity for {int(idle_sec)}s "
                        f"at #{head} ({roster_summary}). Assign next work or post `[done]`."
                    ),
                )
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Stall watchdog loop error")

    def _notify_desktop(self, title: str, body: str) -> None:
        if sys.platform != "win32":
            return
        safe_title = title.replace("'", "''")
        safe_body = body.replace("'", "''").replace("\n", " ")
        ps_script = (
            "Add-Type -AssemblyName System.Windows.Forms; "
            "$n = New-Object System.Windows.Forms.NotifyIcon; "
            "$n.Icon = [System.Drawing.SystemIcons]::Information; "
            "$n.Visible = $true; "
            f"$n.ShowBalloonTip(4000, '{safe_title}', '{safe_body}', [System.Windows.Forms.ToolTipIcon]::Info); "
            "Start-Sleep -Seconds 4; $n.Dispose()"
        )
        try:
            subprocess.Popen(
                ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps_script],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except Exception:
            pass
