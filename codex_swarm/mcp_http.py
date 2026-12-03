"""Streamable HTTP MCP server exposing the Codex Swarm tools at /mcp."""

from __future__ import annotations

import json
import uuid
from typing import Any

from aiohttp import web

from . import __version__
from .orchestrator import SwarmOrchestrator

SUPPORTED_PROTOCOL_VERSIONS = {"2025-06-18", "2025-03-26", "2024-11-05"}

MCP_TOOLS: list[dict[str, Any]] = [
    {
        "name": "swarm_init",
        "description": "Start a new active swarm session bound to a repository root.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Short swarm title."},
                "repo_root": {"type": "string", "description": "Absolute path to workspace/repo root."},
                "plan": {"type": "object", "description": "Optional initial plan.json object (goal, tasks, threads)."},
            },
            "required": ["title", "repo_root"],
        },
    },
    {
        "name": "swarm_title",
        "description": "Rename the active swarm.",
        "inputSchema": {
            "type": "object",
            "properties": {"title": {"type": "string"}},
            "required": ["title"],
        },
    },
    {
        "name": "swarm_plan",
        "description": "Write or update plan.json (goal, tasks, threads) shown on the Swarm Web UI.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "goal": {
                    "type": "object",
                    "properties": {
                        "title": {"type": "string"},
                        "line": {"type": "string"},
                    },
                    "required": ["title", "line"],
                },
                "tasks": {
                    "type": "object",
                    "additionalProperties": {"type": "string"},
                },
                "threads": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "id": {"type": "string"},
                            "title": {"type": "string"},
                            "goal": {"type": "string"},
                            "tasks": {"type": "array", "items": {"type": "string"}},
                        },
                        "required": ["id", "title", "goal", "tasks"],
                    },
                },
            },
            "required": ["goal", "tasks", "threads"],
        },
    },
    {
        "name": "swarm_models",
        "description": "List available Codex models reported by codex app-server.",
        "annotations": {"readOnlyHint": True},
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "swarm_add",
        "description": "Spawn a persistent Codex worker thread (via codex app-server) and post its initial @name brief.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Unique lowercase worker name (e.g., auth-dev, verifier)."},
                "brief": {"type": "string", "description": "Full task assignment posted publicly on the board."},
                "role": {"type": "string", "description": "Role label (worker, verifier, researcher, etc.)."},
                "model": {"type": "string", "description": "Optional model override for this worker."},
                "workspace": {
                    "type": "string",
                    "enum": ["inherit", "share"],
                    "description": "'inherit' shares repo_root (read/verify); 'share' creates an isolated git worktree.",
                },
                "sandbox": {
                    "type": "string",
                    "enum": ["read-only", "workspace-write", "danger-full-access"],
                    "description": "Sandbox mode (defaults: read-only for inherit, workspace-write for share).",
                },
                "approval_policy": {
                    "type": "string",
                    "enum": ["never", "on-request", "untrusted"],
                },
                "fork": {"type": "string", "description": "Optional existing worker name to fork conversation history from."},
                "channels": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional extra channels to subscribe this worker to.",
                },
            },
            "required": ["name", "brief"],
        },
    },
    {
        "name": "swarm_status",
        "description": "Return active swarm metadata, head seq, dashboard URL, roster states, and pending approvals.",
        "annotations": {"readOnlyHint": True},
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "swarm_model",
        "description": "Hot-switch a waiting worker's model while keeping its conversation threadId.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "model": {"type": "string"},
                "reason": {"type": "string"},
                "resume_prompt": {"type": "string"},
            },
            "required": ["name", "model"],
        },
    },
    {
        "name": "swarm_kill",
        "description": "Permanently terminate a worker (optionally removing its git worktree / branch).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "remove_worktree": {"type": "boolean"},
                "delete_branch": {"type": "boolean"},
            },
            "required": ["name"],
        },
    },
    {
        "name": "swarm_channel",
        "description": "Create, list, archive, subscribe, or unsubscribe board channels.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "op": {
                    "type": "string",
                    "enum": ["create", "list", "archive", "subscribe", "unsubscribe"],
                },
                "channel": {"type": "string"},
                "topic": {"type": "string"},
                "member": {"type": "string"},
            },
            "required": ["op"],
        },
    },
    {
        "name": "post_message",
        "description": "Post a message to the shared Swarm board; automatically wakes @mentioned worker threads.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sender": {"type": "string", "description": "Your member name ('coordinator' or your worker name)."},
                "text": {"type": "string", "description": "Message body. Use @name, @all, @#channel, [done]."},
                "channel": {"type": "string", "description": "Target channel (default 'main')."},
            },
            "required": ["text"],
        },
    },
    {
        "name": "read_board",
        "description": "Read messages after `since` sequence number or inspect roster status.",
        "annotations": {"readOnlyHint": True},
        "inputSchema": {
            "type": "object",
            "properties": {
                "member": {"type": "string"},
                "since": {"type": "integer"},
                "channel": {"type": "string"},
                "limit": {"type": "integer"},
                "status": {"type": "boolean"},
            },
        },
    },
    {
        "name": "swarm_wait",
        "description": "Coordinator-only blocking wait until a matching board message arrives after `since`.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "since": {"type": "integer"},
                "mentions_only": {"type": "boolean"},
                "timeout_sec": {"type": "integer"},
                "member": {"type": "string"},
            },
            "required": ["since"],
        },
    },
]


class McpHttpServer:
    """Handles MCP Streamable HTTP JSON-RPC requests on /mcp."""

    def __init__(self, orchestrator: SwarmOrchestrator) -> None:
        self.orchestrator = orchestrator
        self.sessions: set[str] = set()

    def register_routes(self, app: web.Application) -> None:
        app.router.add_post("/mcp", self.handle_post)
        app.router.add_get("/mcp", self.handle_get)
        app.router.add_delete("/mcp", self.handle_delete)

    async def handle_get(self, request: web.Request) -> web.Response:
        return web.Response(status=405, text="GET SSE stream not offered; use POST /mcp.")

    async def handle_delete(self, request: web.Request) -> web.Response:
        sid = request.headers.get("Mcp-Session-Id")
        if sid:
            self.sessions.discard(sid)
        return web.Response(status=204)

    async def handle_post(self, request: web.Request) -> web.Response:
        try:
            payload = await request.json()
        except Exception:
            return web.json_response(
                {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32700, "message": "Parse error: invalid JSON"},
                },
                status=400,
            )

        session_id = request.headers.get("Mcp-Session-Id")

        if isinstance(payload, list):
            responses = []
            for item in payload:
                resp, new_sid = await self._dispatch_rpc(item, session_id)
                if new_sid:
                    session_id = new_sid
                if resp is not None:
                    responses.append(resp)
            headers = {"Mcp-Session-Id": session_id} if session_id else {}
            if not responses:
                return web.Response(status=202, headers=headers)
            return web.json_response(responses, headers=headers)

        if not isinstance(payload, dict):
            return web.json_response(
                {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32600, "message": "Invalid Request"},
                },
                status=400,
            )

        resp, new_sid = await self._dispatch_rpc(payload, session_id)
        if new_sid:
            session_id = new_sid
        headers = {"Mcp-Session-Id": session_id} if session_id else {}
        if resp is None:
            return web.Response(status=202, headers=headers)
        return web.json_response(resp, headers=headers)

    async def _dispatch_rpc(
        self, msg: dict[str, Any], session_id: str | None
    ) -> tuple[dict[str, Any] | None, str | None]:
        rpc_id = msg.get("id")
        method = msg.get("method")
        params = msg.get("params") or {}

        # Notification (no id)
        if "id" not in msg:
            return None, None

        if method == "initialize":
            client_proto = str(params.get("protocolVersion") or "2025-03-26")
            negotiated = (
                client_proto
                if client_proto in SUPPORTED_PROTOCOL_VERSIONS
                else "2025-03-26"
            )
            new_sid = session_id or uuid.uuid4().hex
            self.sessions.add(new_sid)
            return (
                {
                    "jsonrpc": "2.0",
                    "id": rpc_id,
                    "result": {
                        "protocolVersion": negotiated,
                        "capabilities": {"tools": {"listChanged": False}},
                        "serverInfo": {"name": "codex-swarm", "version": __version__},
                    },
                },
                new_sid,
            )

        if method == "ping":
            return {"jsonrpc": "2.0", "id": rpc_id, "result": {}}, None

        if method == "tools/list":
            return (
                {"jsonrpc": "2.0", "id": rpc_id, "result": {"tools": MCP_TOOLS}},
                None,
            )

        if method == "tools/call":
            tool_name = params.get("name")
            args = params.get("arguments") or {}
            try:
                data = await self._call_tool(str(tool_name), args)
                return (
                    {
                        "jsonrpc": "2.0",
                        "id": rpc_id,
                        "result": {
                            "content": [
                                {
                                    "type": "text",
                                    "text": json.dumps(data, ensure_ascii=False, indent=2),
                                }
                            ],
                            "isError": False,
                        },
                    },
                    None,
                )
            except Exception as exc:
                return (
                    {
                        "jsonrpc": "2.0",
                        "id": rpc_id,
                        "result": {
                            "content": [
                                {
                                    "type": "text",
                                    "text": json.dumps({"error": str(exc)}, ensure_ascii=False),
                                }
                            ],
                            "isError": True,
                        },
                    },
                    None,
                )

        return (
            {
                "jsonrpc": "2.0",
                "id": rpc_id,
                "error": {"code": -32601, "message": f"Method not found: {method}"},
            },
            None,
        )

    async def _call_tool(self, name: str, args: dict[str, Any]) -> Any:
        o = self.orchestrator
        if name == "swarm_init":
            return await o.init_swarm(
                title=args["title"],
                repo_root=args["repo_root"],
                plan=args.get("plan"),
            )
        if name == "swarm_title":
            return await o.set_title(args["title"])
        if name == "swarm_plan":
            return await o.set_plan(
                {
                    "goal": args["goal"],
                    "tasks": args["tasks"],
                    "threads": args["threads"],
                }
            )
        if name == "swarm_models":
            return await o.list_models()
        if name == "swarm_add":
            return await o.add_worker(
                name=args["name"],
                brief=args["brief"],
                role=args.get("role", "worker"),
                model=args.get("model"),
                workspace=args.get("workspace", "inherit"),
                sandbox=args.get("sandbox"),
                approval_policy=args.get("approval_policy"),
                fork_from=args.get("fork"),
                channels=args.get("channels"),
            )
        if name == "swarm_status":
            return o.get_status()
        if name == "swarm_model":
            return await o.hot_switch_model(
                name=args["name"],
                model=args["model"],
                reason=args.get("reason", ""),
                resume_prompt=args.get("resume_prompt"),
            )
        if name == "swarm_kill":
            return await o.kill_worker(
                name=args["name"],
                remove_wt=bool(args.get("remove_worktree", False)),
                delete_branch=bool(args.get("delete_branch", False)),
            )
        if name == "swarm_channel":
            return await o.manage_channel(
                op=args["op"],
                channel=args.get("channel"),
                topic=args.get("topic", ""),
                member=args.get("member"),
            )
        if name == "post_message":
            return await o.post_message(
                sender=args.get("sender") or "coordinator",
                text=args["text"],
                channel=args.get("channel") or "main",
            )
        if name == "read_board":
            return o.read_board(
                member=args.get("member") or "coordinator",
                since=int(args.get("since", 0)),
                channel=args.get("channel"),
                limit=int(args.get("limit", 50)),
                status=bool(args.get("status", False)),
            )
        if name == "swarm_wait":
            caller = str(args.get("member") or "coordinator").strip().lower()
            if caller != "coordinator":
                return {
                    "woke_by": "guardrail",
                    "note": (
                        "Workers must NOT call swarm_wait. End your turn immediately after post_message; "
                        "the Swarm Daemon automatically wakes your thread on @mention."
                    ),
                    "messages": [],
                }
            return await o.wait_for_coordinator(
                since=int(args.get("since", 0)),
                mentions_only=bool(args.get("mentions_only", True)),
                timeout_sec=int(args.get("timeout_sec", o.config.default_wait_timeout_sec)),
            )
        raise ValueError(f"Unknown tool '{name}'.")
