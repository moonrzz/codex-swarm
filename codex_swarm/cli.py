"""CLI entry point and aiohttp application builder for Codex Swarm Daemon."""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import signal
from pathlib import Path

from aiohttp import web

from .app_server import AppServerClient, AppServerError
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
        ephemeral_workers=not args.persist_worker_threads,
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


SWARM_CLUTTER_PREFIX = "New Swarm Board message(s) addressing you:"


async def _cleanup_history(codex_bin: str, *, dry_run: bool = False) -> int:
    """Remove legacy non-ephemeral swarm worker threads from Codex thread/list."""
    client = AppServerClient(codex_bin)
    await client.start()
    try:
        matches: list[dict[str, str]] = []
        cursor: str | None = None
        while True:
            res = await client.list_threads(limit=100, cursor=cursor)
            items = res.get("data") or []
            for item in items:
                preview = item.get("preview") or ""
                tid = item.get("id")
                if tid and preview.startswith(SWARM_CLUTTER_PREFIX):
                    matches.append({"id": tid, "preview": preview.splitlines()[0][:80]})
            cursor = res.get("nextCursor")
            if not cursor:
                break

        print(f"Matched {len(matches)} legacy swarm worker thread(s).")
        for m in matches:
            print(f"  - {m['id']}: {m['preview']}")
        if dry_run or not matches:
            return 0

        deleted = 0
        skipped_locked = 0
        for m in matches:
            try:
                await client.delete_thread(m["id"])
                deleted += 1
            except AppServerError as exc:
                skipped_locked += 1
                print(f"  ! Skipped {m['id']}: {exc}")
        print(f"Deleted {deleted} legacy swarm worker thread(s) from Codex history.")
        if skipped_locked:
            print(
                f"Skipped {skipped_locked} locked thread(s). Close Codex Desktop App (and any running codex-swarm daemon) and re-run `python -m codex_swarm --cleanup-history`."
            )
        return 0
    finally:
        await client.stop()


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
    parser.add_argument(
        "--persist-worker-threads",
        action="store_true",
        help="Persist worker threads in Codex history instead of ephemeral=True.",
    )
    parser.add_argument(
        "--cleanup-history",
        action="store_true",
        help="Delete legacy swarm worker threads ('New Swarm Board message(s)...') from Codex history.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="List matched legacy swarm threads without deleting them (with --cleanup-history).",
    )
    parser.add_argument("--log-level", default="INFO")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=getattr(logging, args.log_level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    if args.cleanup_history:
        codex_bin = args.codex_bin or find_codex_binary()
        return asyncio.run(_cleanup_history(codex_bin, dry_run=args.dry_run))
    try:
        asyncio.run(_serve(args))
    except KeyboardInterrupt:
        pass
    return 0
