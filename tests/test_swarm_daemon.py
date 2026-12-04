"""Automated tests for Codex Swarm Daemon (store, worktree, HTTP MCP, Web UI, app-server)."""

from __future__ import annotations

import asyncio
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from aiohttp.test_utils import AioHTTPTestCase, TestClient, TestServer

from codex_swarm.app_server import AppServerClient
from codex_swarm.cli import build_app
from codex_swarm.config import SwarmConfig, find_codex_binary
from codex_swarm.store import SwarmStore, parse_mentions
from codex_swarm.worktree import ensure_worktree, is_git_repo, remove_worktree


class TestStoreAndWorktree(unittest.TestCase):
    def test_parse_mentions_and_kinds(self) -> None:
        m, ch, kind = parse_mentions("@Verifier check #4 and @#parser @all [done]")
        self.assertEqual(m, ["verifier", "all"])
        self.assertEqual(ch, ["parser"])
        self.assertEqual(kind, "done")

        m2, ch2, kind2 = parse_mentions("@coordinator [stall] idle")
        self.assertEqual(m2, ["coordinator"])
        self.assertEqual(ch2, [])
        self.assertEqual(kind2, "stall")

        m3, _, kind3 = parse_mentions("contact user@example.com without mention")
        self.assertEqual(m3, [])
        self.assertEqual(kind3, "normal")

    def test_store_wal_channels_and_messages(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            store = SwarmStore(Path(td))
            try:
                sw = store.create_swarm("Unit Test Swarm", td)
                ch = store.create_channel(sw["id"], "parser", topic="Parser work")
                self.assertEqual(ch["name"], "parser")
                m = store.upsert_member(
                    sw["id"],
                    "parser-dev",
                    channels=["parser"],
                    cwd=td,
                    workspace_mode="inherit",
                )
                self.assertEqual(sorted(m["channels"]), ["main", "parser"])
                msg1 = store.add_message(sw["id"], "coordinator", "@parser-dev start", "parser")
                msg2 = store.add_message(sw["id"], "parser-dev", "@coordinator [done] finished", "main")
                self.assertEqual(msg2["seq"], msg1["seq"] + 1)

                # JSONL mirror exists
                jsonl = Path(td) / "boards" / f"{sw['id']}.jsonl"
                lines = jsonl.read_text(encoding="utf-8").strip().splitlines()
                self.assertEqual(len(lines), 2)

                # Channel filter & archive
                only_parser = store.read_messages(sw["id"], since=0, channel="parser")
                self.assertEqual(len(only_parser), 1)
                self.assertTrue(store.archive_channel(sw["id"], "parser"))
                with self.assertRaises(ValueError):
                    store.archive_channel(sw["id"], "main")
            finally:
                store.close()

    def test_git_worktree_lifecycle(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            subprocess.run(["git", "-C", str(repo), "init"], check=True, capture_output=True)
            subprocess.run(
                ["git", "-C", str(repo), "config", "user.email", "test@example.com"],
                check=True,
                capture_output=True,
            )
            subprocess.run(
                ["git", "-C", str(repo), "config", "user.name", "Test"],
                check=True,
                capture_output=True,
            )
            (repo / "README.md").write_text("hello\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "."], check=True, capture_output=True)
            subprocess.run(
                ["git", "-C", str(repo), "commit", "-m", "init"],
                check=True,
                capture_output=True,
            )
            self.assertTrue(is_git_repo(repo))

            wt_dir, branch = ensure_worktree(repo, "12345678-abcd", "worker-a")
            self.assertTrue(wt_dir.exists())
            self.assertTrue((wt_dir / "README.md").exists())
            self.assertEqual(branch, "swarm/12345678/worker-a")

            remove_worktree(repo, wt_dir, delete_branch=True, branch=branch)
            self.assertFalse(wt_dir.exists())


class TestHttpMcpAndDashboard(AioHTTPTestCase):
    async def get_application(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        cfg = SwarmConfig(
            host="127.0.0.1",
            port=8799,
            data_dir=Path(self._tmpdir.name),
            codex_bin="codex",
            desktop_notifications=False,
        )
        app, _orch, _store = build_app(cfg, start_app_server=False)
        return app

    async def tearDownAsync(self) -> None:
        await super().tearDownAsync()
        self._tmpdir.cleanup()

    async def _mcp_call(self, method: str, params: dict | None = None, rpc_id: int | None = 1):
        payload: dict = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            payload["params"] = params
        if rpc_id is not None:
            payload["id"] = rpc_id
        return await self.client.post("/mcp", json=payload)

    async def test_mcp_and_dashboard_routes(self) -> None:
        # Health & Dashboard HTML
        r_health = await self.client.get("/health")
        self.assertEqual(r_health.status, 200)
        h_data = await r_health.json()
        self.assertTrue(h_data["ok"])

        r_html = await self.client.get("/")
        self.assertEqual(r_html.status, 200)
        text_html = await r_html.text()
        self.assertIn("Codex 蜂群协作看板", text_html)

        # MCP initialize -> notifications/initialized (202) -> tools/list
        r_init = await self._mcp_call(
            "initialize",
            {"protocolVersion": "2025-03-26", "clientInfo": {"name": "test", "version": "1"}},
            rpc_id=1,
        )
        self.assertEqual(r_init.status, 200)
        self.assertIn("Mcp-Session-Id", r_init.headers)

        r_notif = await self._mcp_call("notifications/initialized", {}, rpc_id=None)
        self.assertEqual(r_notif.status, 202)

        r_tools = await self._mcp_call("tools/list", {}, rpc_id=2)
        tools_json = await r_tools.json()
        tool_names = {t["name"] for t in tools_json["result"]["tools"]}
        self.assertTrue(
            {"swarm_init", "swarm_add", "swarm_plan", "post_message", "read_board", "swarm_wait"}.issubset(
                tool_names
            )
        )

        # swarm_init + swarm_plan + post_message + swarm_wait
        r_call_init = await self._mcp_call(
            "tools/call",
            {
                "name": "swarm_init",
                "arguments": {"title": "MCP Test", "repo_root": self._tmpdir.name},
            },
            rpc_id=3,
        )
        self.assertEqual(r_call_init.status, 200)

        r_plan = await self._mcp_call(
            "tools/call",
            {
                "name": "swarm_plan",
                "arguments": {
                    "goal": {"title": "Test Goal", "line": "Verify plan."},
                    "tasks": {"alpha": "Do A"},
                    "threads": [{"id": "t1", "title": "Thread 1", "goal": "G1", "tasks": ["alpha"]}],
                },
            },
            rpc_id=4,
        )
        self.assertFalse((await r_plan.json())["result"]["isError"])

        # Non-coordinator guardrail on swarm_wait
        r_guard = await self._mcp_call(
            "tools/call",
            {"name": "swarm_wait", "arguments": {"since": 0, "member": "alpha"}},
            rpc_id=5,
        )
        guard_payload = json.loads((await r_guard.json())["result"]["content"][0]["text"])
        self.assertEqual(guard_payload["woke_by"], "guardrail")

        # Post message from worker & verify coordinator swarm_wait wakes immediately
        await self._mcp_call(
            "tools/call",
            {
                "name": "post_message",
                "arguments": {"sender": "alpha", "text": "@coordinator [done] ready"},
            },
            rpc_id=6,
        )
        r_wait = await self._mcp_call(
            "tools/call",
            {"name": "swarm_wait", "arguments": {"since": 0, "timeout_sec": 5}},
            rpc_id=7,
        )
        wait_payload = json.loads((await r_wait.json())["result"]["content"][0]["text"])
        self.assertEqual(wait_payload["woke_by"], "message")
        self.assertEqual(wait_payload["messages"][0]["sender"], "alpha")

        # GET /mcp returns 405 per Streamable HTTP spec when unsolicited SSE is not offered
        r_get = await self.client.get("/mcp")
        self.assertEqual(r_get.status, 405)


class TestLiveAppServerHandshake(unittest.TestCase):
    def test_real_codex_app_server_models(self) -> None:
        codex_bin = find_codex_binary()

        async def _run() -> list[dict]:
            client = AppServerClient(codex_bin)
            await client.start()
            try:
                self.assertTrue(client.is_running)
                models = await client.list_models()
                return models
            finally:
                await client.stop()

        models = asyncio.run(_run())
        self.assertGreater(len(models), 0)

    def test_ephemeral_worker_thread_excluded_from_history(self) -> None:
        codex_bin = find_codex_binary()

        async def _run() -> tuple[dict, bool]:
            client = AppServerClient(codex_bin)
            await client.start()
            try:
                res = await client.start_thread(
                    cwd=str(Path(__file__).resolve().parent.parent),
                    developer_instructions="Test ephemeral worker thread.",
                    sandbox="read-only",
                    approval_policy="never",
                    ephemeral=True,
                )
                thread = res.get("thread") or {}
                tid = thread.get("id")
                lst = await client.list_threads(limit=50)
                in_list = any(x.get("id") == tid for x in (lst.get("data") or []))
                return thread, in_list
            finally:
                await client.stop()

        thread, in_list = asyncio.run(_run())
        self.assertTrue(thread.get("ephemeral"))
        self.assertIsNone(thread.get("path"))
        self.assertFalse(in_list)


if __name__ == "__main__":
    unittest.main()
