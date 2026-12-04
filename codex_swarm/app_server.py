"""Async JSON-RPC 2.0 client for `codex app-server --stdio`."""

from __future__ import annotations

import asyncio
import json
import logging
import subprocess
import sys
from collections import deque
from typing import Any, Awaitable, Callable

logger = logging.getLogger("codex_swarm.app_server")

NotificationHandler = Callable[[str, dict[str, Any]], Awaitable[None]]
ServerRequestHandler = Callable[[Any, str, dict[str, Any]], Awaitable[dict[str, Any]]]


class AppServerError(RuntimeError):
    """Raised when `codex app-server` returns a JSON-RPC error or exits."""

    def __init__(self, message: str, code: int | None = None, data: Any = None) -> None:
        super().__init__(message)
        self.code = code
        self.data = data


class AppServerClient:
    """Manages a persistent `codex app-server --stdio` subprocess."""

    def __init__(
        self,
        codex_bin: str,
        *,
        on_notification: NotificationHandler | None = None,
        on_server_request: ServerRequestHandler | None = None,
    ) -> None:
        self.codex_bin = codex_bin
        self.on_notification = on_notification
        self.on_server_request = on_server_request

        self._proc: asyncio.subprocess.Process | None = None
        self._start_lock = asyncio.Lock()
        self._write_lock = asyncio.Lock()
        self._next_id = 1
        self._pending: dict[int, asyncio.Future[Any]] = {}
        self._reader_task: asyncio.Task[None] | None = None
        self._stderr_task: asyncio.Task[None] | None = None
        self._bg_tasks: set[asyncio.Task[None]] = set()
        self._closing = False
        self._stderr_tail: deque[str] = deque(maxlen=100)
        self.user_agent: str | None = None

    @property
    def is_running(self) -> bool:
        return self._proc is not None and self._proc.returncode is None

    @property
    def stderr_tail(self) -> list[str]:
        return list(self._stderr_tail)

    async def start(self) -> None:
        async with self._start_lock:
            if self.is_running:
                return
            self._closing = False
            kwargs: dict[str, Any] = {
                "stdin": asyncio.subprocess.PIPE,
                "stdout": asyncio.subprocess.PIPE,
                "stderr": asyncio.subprocess.PIPE,
                "limit": 10 * 1024 * 1024,
            }
            if sys.platform == "win32":
                kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

            self._proc = await asyncio.create_subprocess_exec(
                self.codex_bin,
                "app-server",
                "--stdio",
                **kwargs,
            )
            self._reader_task = asyncio.create_task(
                self._read_stdout_loop(), name="app-server-stdout"
            )
            self._stderr_task = asyncio.create_task(
                self._read_stderr_loop(), name="app-server-stderr"
            )

            init_res = await self._raw_request(
                "initialize",
                {
                    "clientInfo": {"name": "codex-swarm", "version": "0.1.0"},
                    "capabilities": {"experimentalApi": True},
                },
                timeout=30.0,
            )
            if isinstance(init_res, dict):
                self.user_agent = init_res.get("userAgent")
            await self._send_json(
                {"jsonrpc": "2.0", "method": "initialized", "params": {}}
            )
            logger.info("Connected to codex app-server (%s)", self.user_agent or "unknown")

    async def stop(self) -> None:
        self._closing = True
        for fut in list(self._pending.values()):
            if not fut.done():
                fut.set_exception(AppServerError("App server stopped"))
        self._pending.clear()

        proc = self._proc
        self._proc = None
        if proc is not None and proc.returncode is None:
            try:
                proc.terminate()
                await asyncio.wait_for(proc.wait(), timeout=5.0)
            except asyncio.TimeoutError:
                proc.kill()
                await proc.wait()
            except ProcessLookupError:
                pass

        for task in (self._reader_task, self._stderr_task):
            if task and not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
        self._reader_task = None
        self._stderr_task = None

    async def _send_json(self, payload: dict[str, Any]) -> None:
        if not self._proc or not self._proc.stdin:
            raise AppServerError("codex app-server stdin is not available")
        data = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
        async with self._write_lock:
            self._proc.stdin.write(data)
            await self._proc.stdin.drain()

    async def _raw_request(
        self, method: str, params: dict[str, Any], *, timeout: float = 60.0
    ) -> Any:
        req_id = self._next_id
        self._next_id += 1
        loop = asyncio.get_running_loop()
        fut: asyncio.Future[Any] = loop.create_future()
        self._pending[req_id] = fut
        try:
            await self._send_json(
                {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params}
            )
            return await asyncio.wait_for(fut, timeout=timeout)
        finally:
            self._pending.pop(req_id, None)

    async def request(
        self, method: str, params: dict[str, Any] | None = None, *, timeout: float = 60.0
    ) -> Any:
        if not self.is_running:
            await self.start()
        return await self._raw_request(method, params or {}, timeout=timeout)

    async def _read_stderr_loop(self) -> None:
        assert self._proc and self._proc.stderr
        try:
            while True:
                raw = await self._proc.stderr.readline()
                if not raw:
                    break
                line = raw.decode("utf-8", errors="replace").rstrip()
                if line:
                    self._stderr_tail.append(line)
                    logger.debug("app-server stderr: %s", line)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # pragma: no cover
            logger.warning("app-server stderr reader error: %s", exc)

    async def _read_stdout_loop(self) -> None:
        assert self._proc and self._proc.stdout
        try:
            while True:
                raw = await self._proc.stdout.readline()
                if not raw:
                    break
                line = raw.decode("utf-8", errors="replace").strip()
                if not line:
                    continue
                try:
                    msg = json.loads(line)
                except json.JSONDecodeError:
                    logger.warning("Non-JSON line from app-server: %s", line[:200])
                    continue

                if "id" in msg and "method" not in msg:
                    req_id = msg["id"]
                    fut = self._pending.get(req_id)
                    if fut and not fut.done():
                        if "error" in msg and msg["error"] is not None:
                            err = msg["error"]
                            fut.set_exception(
                                AppServerError(
                                    err.get("message", "Unknown JSON-RPC error"),
                                    code=err.get("code"),
                                    data=err.get("data"),
                                )
                            )
                        else:
                            fut.set_result(msg.get("result"))
                elif "id" in msg and "method" in msg:
                    task = asyncio.create_task(
                        self._handle_server_request(
                            msg["id"], msg["method"], msg.get("params") or {}
                        )
                    )
                    self._bg_tasks.add(task)
                    task.add_done_callback(self._bg_tasks.discard)
                elif "method" in msg:
                    if self.on_notification:
                        task = asyncio.create_task(
                            self._dispatch_notification(
                                msg["method"], msg.get("params") or {}
                            )
                        )
                        self._bg_tasks.add(task)
                        task.add_done_callback(self._bg_tasks.discard)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.exception("app-server stdout loop crashed: %s", exc)
        finally:
            if not self._closing:
                for fut in list(self._pending.values()):
                    if not fut.done():
                        fut.set_exception(AppServerError("codex app-server exited"))
                self._pending.clear()

    async def _dispatch_notification(self, method: str, params: dict[str, Any]) -> None:
        try:
            if self.on_notification:
                await self.on_notification(method, params)
        except Exception:
            logger.exception("Error handling notification %s", method)

    async def _handle_server_request(
        self, rpc_id: Any, method: str, params: dict[str, Any]
    ) -> None:
        try:
            if self.on_server_request:
                result = await self.on_server_request(rpc_id, method, params)
            else:
                result = {}
            await self._send_json({"jsonrpc": "2.0", "id": rpc_id, "result": result})
        except Exception as exc:
            logger.exception("Error handling server request %s", method)
            try:
                await self._send_json(
                    {
                        "jsonrpc": "2.0",
                        "id": rpc_id,
                        "error": {"code": -32000, "message": str(exc)},
                    }
                )
            except Exception:
                pass

    # --- Typed high-level RPC helpers ---

    async def list_models(self) -> list[dict[str, Any]]:
        res = await self.request("model/list", {})
        if isinstance(res, dict):
            return res.get("data", []) or []
        return []

    async def start_thread(
        self,
        *,
        cwd: str,
        developer_instructions: str,
        model: str | None = None,
        sandbox: str = "read-only",
        approval_policy: str = "on-request",
        config: dict[str, Any] | None = None,
        ephemeral: bool = True,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {
            "cwd": cwd,
            "developerInstructions": developer_instructions,
            "sandbox": sandbox,
            "approvalPolicy": approval_policy,
            "ephemeral": ephemeral,
        }
        if model:
            params["model"] = model
        if config:
            params["config"] = config
        return await self.request("thread/start", params)

    async def fork_thread(
        self,
        *,
        thread_id: str,
        cwd: str | None = None,
        developer_instructions: str | None = None,
        model: str | None = None,
        sandbox: str | None = None,
        approval_policy: str | None = None,
        config: dict[str, Any] | None = None,
        ephemeral: bool = True,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"threadId": thread_id, "ephemeral": ephemeral}
        if cwd:
            params["cwd"] = cwd
        if developer_instructions:
            params["developerInstructions"] = developer_instructions
        if model:
            params["model"] = model
        if sandbox:
            params["sandbox"] = sandbox
        if approval_policy:
            params["approvalPolicy"] = approval_policy
        if config:
            params["config"] = config
        return await self.request("thread/fork", params)

    async def list_threads(
        self, *, limit: int = 100, cursor: str | None = None
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"limit": limit}
        if cursor:
            params["cursor"] = cursor
        res = await self.request("thread/list", params)
        return res if isinstance(res, dict) else {"data": [], "nextCursor": None}

    async def delete_thread(self, thread_id: str) -> Any:
        return await self.request("thread/delete", {"threadId": thread_id})

    async def start_turn(
        self,
        *,
        thread_id: str,
        text: str,
        model: str | None = None,
        cwd: str | None = None,
        effort: str | None = None,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {
            "threadId": thread_id,
            "input": [{"type": "text", "text": text}],
        }
        if model:
            params["model"] = model
        if cwd:
            params["cwd"] = cwd
        if effort:
            params["effort"] = effort
        return await self.request("turn/start", params)

    async def steer_turn(
        self, *, thread_id: str, expected_turn_id: str, text: str
    ) -> dict[str, Any]:
        return await self.request(
            "turn/steer",
            {
                "threadId": thread_id,
                "expectedTurnId": expected_turn_id,
                "input": [{"type": "text", "text": text}],
            },
        )

    async def interrupt_turn(self, *, thread_id: str, turn_id: str) -> dict[str, Any]:
        return await self.request(
            "turn/interrupt", {"threadId": thread_id, "turnId": turn_id}
        )
