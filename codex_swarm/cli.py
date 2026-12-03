"""CLI entry point and aiohttp application builder for Codex Swarm Daemon."""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import signal
from pathlib import Path

from aiohttp import web

from .config import SwarmConfig, find_codex_binary
from .mcp_http import McpHttpServer
from .orchestrator import SwarmOrchestrator
from .store import SwarmStore
from .web_ui import WebDashboard


def build_app(
    config: SwarmConfig, *, start_app_server: bool = True
) -> tuple[web.Application, SwarmOrchestrator, SwarmStore]:
    config.ensure_dirs()
    store = SwarmStore(config.data_dir)
    orchestrator = SwarmOrchestrator(config, store)
    mcp_server = McpHttpServer(orchestrator)
    dashboard = WebDashboard(orchestrator)

    app = web.Application()
    mcp_server.register_routes(app)
    dashboard.register_routes(app)

    async def on_startup(_app: web.Application) -> None:
        await orchestrator.start(start_app_server=start_app_server)

    async def on_cleanup(_app: web.Application) -> None:
        await orchestrator.stop()
        store.close()

    app.on_startup.append(on_startup)
    app.on_cleanup.append(on_cleanup)
    return app, orchestrator, store


async def _serve(args: argparse.Namespace) -> None:
    codex_bin = args.codex_bin or find_codex_binary()
    config = SwarmConfig(
        host=args.host,
        port=args.port,
        data_dir=Path(args.data_dir).resolve(),
        codex_bin=codex_bin,
        stall_interval_sec=args.stall_interval,
        desktop_notifications=not args.no_notify,
    )
    app, _orch, _store = build_app(config, start_app_server=not args.no_app_server)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, config.host, config.port)
    await site.start()

    if args.pid_file:
        pid_path = Path(args.pid_file)
        pid_path.parent.mkdir(parents=True, exist_ok=True)
        pid_path.write_text(str(os.getpid()), encoding="utf-8")

    logging.getLogger("codex_swarm").info(
        "Codex Swarm Daemon listening on http://%s:%d (MCP: /mcp)",
        config.host,
        config.port,
    )

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            pass

    try:
        await stop_event.wait()
    except (KeyboardInterrupt, asyncio.CancelledError):
        pass
    finally:
        await runner.cleanup()
        if args.pid_file:
            try:
                Path(args.pid_file).unlink(missing_ok=True)
            except OSError:
                pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Codex Swarm Daemon (Path 3 Form A)")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument(
        "--data-dir",
        default=str(Path(__file__).resolve().parent.parent / "data"),
    )
    parser.add_argument("--codex-bin", default=None)
    parser.add_argument("--stall-interval", type=int, default=180)
    parser.add_argument("--pid-file", default=None)
    parser.add_argument("--no-notify", action="store_true")
    parser.add_argument("--no-app-server", action="store_true")
    parser.add_argument("--log-level", default="INFO")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=getattr(logging, args.log_level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    try:
        asyncio.run(_serve(args))
    except KeyboardInterrupt:
        pass
    return 0
