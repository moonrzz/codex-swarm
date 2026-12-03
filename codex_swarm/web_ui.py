"""Offline-capable Light-default Simplified Chinese Swarm Dashboard with Antigravity-style 关系图."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from aiohttp import web

from .orchestrator import SwarmOrchestrator

DASHBOARD_HTML = r"""<!DOCTYPE html>
<html lang="zh-CN" data-theme="light">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Codex 蜂群协作看板</title>
<style>
  :root,
  [data-theme="light"] {
    --bg: #f6f8fb;
    --surface: #ffffff;
    --surface-2: #f8fafc;
    --surface-hover: #eef2f7;
    --border: #e5eaf2;
    --border-strong: #cfd8e5;
    --text: #0f172a;
    --text-soft: #334155;
    --muted: #64748b;
    --accent: #3b66f5;
    --accent-2: #6366f1;
    --accent-bg: rgba(59, 102, 245, 0.09);
    --green: #4d8b38;
    --green-fill: #f1f7ed;
    --green-bg: rgba(77, 139, 56, 0.11);
    --amber: #b8860b;
    --amber-bg: rgba(217, 119, 6, 0.11);
    --red: #dc2626;
    --red-bg: rgba(220, 38, 38, 0.10);
    --purple: #7c3aed;
    --purple-bg: rgba(124, 58, 237, 0.10);
    --hex-idle-fill: #ffffff;
    --hex-idle-stroke: #cbd5e1;
    --hex-done-fill: #f1f7ed;
    --hex-done-stroke: #5b9a42;
    --edge-msg: #5b7cfa;
    --edge-wait: #b8860b;
    --edge-muted: #cbd5e1;
    --term-bg: #0f172a;
    --term-text: #e2e8f0;
    --shadow: 0 4px 18px -6px rgba(15, 23, 42, 0.08);
    --mono: "Cascadia Code", "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    --sans: "PingFang SC", "Microsoft YaHei UI", "Segoe UI", -apple-system, BlinkMacSystemFont, sans-serif;
  }

  [data-theme="dark"] {
    --bg: #0b101b;
    --surface: #111827;
    --surface-2: #172135;
    --surface-hover: #1f2c45;
    --border: rgba(148, 163, 184, 0.16);
    --border-strong: rgba(148, 163, 184, 0.28);
    --text: #f1f5f9;
    --text-soft: #cbd5e1;
    --muted: #8b9bb4;
    --accent: #60a5fa;
    --accent-2: #818cf8;
    --accent-bg: rgba(96, 165, 250, 0.14);
    --green: #4ade80;
    --green-fill: rgba(74, 222, 128, 0.08);
    --green-bg: rgba(74, 222, 128, 0.13);
    --amber: #fbbf24;
    --amber-bg: rgba(251, 191, 36, 0.14);
    --red: #fb7185;
    --red-bg: rgba(251, 113, 133, 0.14);
    --purple: #c084fc;
    --purple-bg: rgba(192, 132, 252, 0.14);
    --hex-idle-fill: #172135;
    --hex-idle-stroke: #334155;
    --hex-done-fill: rgba(74, 222, 128, 0.10);
    --hex-done-stroke: #4ade80;
    --edge-msg: #60a5fa;
    --edge-wait: #fbbf24;
    --edge-muted: #334155;
    --term-bg: #050810;
    --term-text: #cbd5e1;
    --shadow: 0 12px 30px -12px rgba(0, 0, 0, 0.55);
  }

  * { box-sizing: border-box; }
  html, body { height: 100%; }
  body {
    margin: 0;
    background: var(--bg);
    color: var(--text);
    font-family: var(--sans);
    line-height: 1.5;
    -webkit-font-smoothing: antialiased;
  }

  ::-webkit-scrollbar { width: 7px; height: 7px; }
  ::-webkit-scrollbar-track { background: transparent; }
  ::-webkit-scrollbar-thumb { background: var(--border-strong); border-radius: 999px; }

  /* Header + Tabs */
  .topbar {
    position: sticky;
    top: 0;
    z-index: 20;
    background: var(--surface);
    border-bottom: 1px solid var(--border);
  }
  .topbar-inner {
    max-width: 1440px;
    margin: 0 auto;
    padding: 12px 24px 0;
  }
  .topbar-row {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 10px;
    padding-bottom: 10px;
  }
  .brand {
    display: flex;
    align-items: center;
    gap: 10px;
    min-width: 0;
  }
  .brand-logo {
    width: 34px;
    height: 34px;
    border-radius: 9px;
    background: var(--accent-bg);
    border: 1px solid var(--border);
    display: grid;
    place-items: center;
    flex-shrink: 0;
  }
  .brand-title {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
  }
  .brand-title h1 {
    margin: 0;
    font-size: 16px;
    font-weight: 700;
    letter-spacing: -0.01em;
  }
  .session-pill {
    font-family: var(--mono);
    font-size: 11px;
    padding: 2px 8px;
    border-radius: 999px;
    background: var(--surface-2);
    border: 1px solid var(--border);
    color: var(--muted);
  }
  .brand-sub {
    font-size: 11.5px;
    color: var(--muted);
    font-family: var(--mono);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    max-width: 520px;
  }
  .top-actions {
    display: flex;
    align-items: center;
    gap: 7px;
    flex-wrap: wrap;
  }

  .status-badge {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 12px;
    padding: 4px 10px;
    border-radius: 999px;
    background: var(--surface-2);
    border: 1px solid var(--border);
    color: var(--text-soft);
  }
  .status-badge.ok { border-color: rgba(77, 139, 56, 0.28); color: var(--green); background: var(--green-bg); }
  .status-badge.warn { border-color: rgba(184, 134, 11, 0.35); color: var(--amber); background: var(--amber-bg); }
  .status-badge.err { border-color: rgba(220, 38, 38, 0.35); color: var(--red); background: var(--red-bg); }

  .dot {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: currentColor;
    display: inline-block;
  }
  .dot.pulse { animation: pulseRing 1.8s infinite; }
  @keyframes pulseRing {
    0% { box-shadow: 0 0 0 0 currentColor; opacity: 1; }
    70% { box-shadow: 0 0 0 5px transparent; opacity: 0.7; }
    100% { box-shadow: 0 0 0 0 transparent; opacity: 1; }
  }

  /* Antigravity-style Tab Strip */
  .tabs-nav {
    display: flex;
    align-items: center;
    gap: 20px;
    overflow-x: auto;
  }
  .tab-btn {
    appearance: none;
    background: none;
    border: none;
    border-bottom: 2px solid transparent;
    padding: 8px 2px 10px;
    font-size: 13.5px;
    font-weight: 500;
    color: var(--muted);
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    gap: 6px;
    white-space: nowrap;
    font-family: var(--sans);
    transition: color 0.15s ease, border-color 0.15s ease;
  }
  .tab-btn:hover { color: var(--text); }
  .tab-btn.active {
    color: var(--text);
    font-weight: 600;
    border-bottom-color: var(--text);
  }
  .tab-count {
    font-family: var(--mono);
    font-size: 11px;
    color: var(--muted);
  }

  /* Buttons */
  .btn {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 5px;
    border: 1px solid var(--border-strong);
    background: var(--surface);
    color: var(--text-soft);
    border-radius: 8px;
    padding: 5px 11px;
    font-size: 12px;
    font-weight: 500;
    font-family: var(--sans);
    cursor: pointer;
    transition: all 0.14s ease;
  }
  .btn:hover { border-color: var(--accent); color: var(--text); background: var(--surface-hover); }
  .btn.sm { padding: 4px 9px; font-size: 11px; border-radius: 6px; }
  .btn.primary {
    background: var(--accent);
    color: #ffffff;
    border-color: var(--accent);
    font-weight: 600;
  }
  .btn.primary:hover { filter: brightness(1.06); color: #ffffff; }
  .btn.danger { border-color: rgba(220, 38, 38, 0.35); color: var(--red); background: var(--red-bg); }
  .btn.success { border-color: rgba(77, 139, 56, 0.35); color: var(--green); background: var(--green-bg); }

  /* Shell & Views */
  .shell {
    max-width: 1440px;
    margin: 0 auto;
    padding: 18px 24px 28px;
  }
  .tab-panel { display: none; }
  .tab-panel.active { display: block; }

  /* KPI Strip */
  .kpi-grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 12px;
    margin-bottom: 16px;
  }
  @media (max-width: 820px) {
    .kpi-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  }
  .kpi-card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 13px 16px;
    box-shadow: var(--shadow);
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
  }
  .kpi-card.alert {
    border-color: rgba(184, 134, 11, 0.45);
    background: var(--amber-bg);
  }
  .kpi-label { font-size: 12px; color: var(--muted); font-weight: 500; }
  .kpi-value { font-size: 23px; font-weight: 700; font-family: var(--mono); margin-top: 2px; }
  .kpi-sub { font-size: 11px; color: var(--muted); }
  .kpi-icon {
    width: 34px;
    height: 34px;
    border-radius: 9px;
    display: grid;
    place-items: center;
    font-size: 14px;
    flex-shrink: 0;
  }
  .kpi-icon.blue { background: var(--accent-bg); color: var(--accent); }
  .kpi-icon.green { background: var(--green-bg); color: var(--green); }
  .kpi-icon.amber { background: var(--amber-bg); color: var(--amber); }
  .kpi-icon.purple { background: var(--purple-bg); color: var(--purple); }

  /* Overview Grid */
  .overview-grid {
    display: grid;
    grid-template-columns: 1.15fr 0.85fr;
    gap: 16px;
    align-items: start;
  }
  @media (max-width: 960px) {
    .overview-grid { grid-template-columns: 1fr; }
  }

  .card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 16px;
    box-shadow: var(--shadow);
    margin-bottom: 16px;
  }
  .card-head {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    margin-bottom: 12px;
    padding-bottom: 10px;
    border-bottom: 1px solid var(--border);
  }
  .card-head h2 { margin: 0; font-size: 14px; font-weight: 700; }
  .card-tag {
    font-size: 11px;
    font-family: var(--mono);
    color: var(--muted);
    background: var(--surface-2);
    border: 1px solid var(--border);
    padding: 2px 8px;
    border-radius: 999px;
  }

  .empty-box {
    border: 1px dashed var(--border-strong);
    border-radius: 10px;
    padding: 18px 14px;
    text-align: center;
    color: var(--muted);
    font-size: 12.5px;
    background: var(--surface-2);
  }
  .empty-box code {
    font-family: var(--mono);
    color: var(--accent);
    background: var(--accent-bg);
    padding: 1px 6px;
    border-radius: 5px;
  }

  .plan-goal { font-size: 15px; font-weight: 700; }
  .plan-line { font-size: 12.5px; color: var(--muted); margin: 4px 0 12px; }
  .thread-card {
    background: var(--surface-2);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 10px 12px;
    margin-bottom: 8px;
  }
  .thread-title { font-weight: 600; font-size: 13px; }
  .thread-goal { font-size: 12px; color: var(--muted); margin: 2px 0 8px; }
  .task-chip {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    font-size: 11.5px;
    padding: 3px 8px;
    border-radius: 7px;
    background: var(--surface);
    color: var(--text-soft);
    border: 1px solid var(--border);
    margin: 2px 4px 2px 0;
  }
  .task-chip .t-name { font-family: var(--mono); font-weight: 600; color: var(--accent); }

  /* Approvals */
  .approval-ok-strip {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 9px 12px;
    border-radius: 10px;
    background: var(--green-bg);
    border: 1px solid rgba(77, 139, 56, 0.25);
    color: var(--green);
    font-size: 12.5px;
    font-weight: 500;
  }
  .approval-card {
    background: var(--amber-bg);
    border: 1px solid rgba(184, 134, 11, 0.40);
    border-radius: 10px;
    padding: 12px;
    margin-bottom: 10px;
  }
  .approval-head { display: flex; justify-content: space-between; align-items: center; font-size: 13px; font-weight: 600; }
  .approval-detail {
    margin: 8px 0;
    padding: 8px;
    border-radius: 7px;
    background: var(--term-bg);
    color: var(--term-text);
    font-family: var(--mono);
    font-size: 11px;
    max-height: 110px;
    overflow-y: auto;
    white-space: pre-wrap;
    word-break: break-all;
  }
  .approval-actions { display: flex; gap: 6px; flex-wrap: wrap; }

  /* Members Grid */
  .roster-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(310px, 1fr));
    gap: 12px;
  }
  .member-card {
    background: var(--surface-2);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 12px 14px;
  }
  .member-top { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
  .member-id { display: flex; align-items: center; gap: 9px; min-width: 0; }
  .avatar {
    width: 32px;
    height: 32px;
    border-radius: 8px;
    display: grid;
    place-items: center;
    font-family: var(--mono);
    font-weight: 700;
    font-size: 12px;
    color: #fff;
    flex-shrink: 0;
  }
  .role-worker { background: linear-gradient(135deg, #2563eb, #4f46e5); }
  .role-verifier { background: linear-gradient(135deg, #16a34a, #0d9488); }
  .role-researcher { background: linear-gradient(135deg, #7c3aed, #db2777); }
  .role-other { background: linear-gradient(135deg, #475569, #334155); }
  .member-name { font-family: var(--mono); font-weight: 700; font-size: 13.5px; }
  .member-role { font-size: 11.5px; color: var(--muted); }
  .state-pill {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    font-size: 11px;
    font-weight: 600;
    padding: 2px 9px;
    border-radius: 999px;
  }
  .state-working { background: var(--accent-bg); color: var(--accent); border: 1px solid rgba(59,102,245,0.28); }
  .state-waiting { background: var(--green-bg); color: var(--green); border: 1px solid rgba(77,139,56,0.28); }
  .state-killed { background: var(--surface); color: var(--muted); border: 1px solid var(--border); }
  .member-meta { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 9px; font-size: 11px; color: var(--muted); }
  .meta-pill {
    font-family: var(--mono);
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 2px 7px;
    max-width: 100%;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .meta-pill.copyable { cursor: pointer; }
  .meta-pill.copyable:hover { border-color: var(--accent); color: var(--accent); }
  .member-actions { display: flex; justify-content: flex-end; gap: 6px; margin-top: 10px; }
  .member-err { margin-top: 8px; padding: 6px 8px; border-radius: 6px; background: var(--red-bg); color: var(--red); font-size: 11.5px; word-break: break-word; }

  /* Message Board */
  .board-toolbar {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    margin-bottom: 10px;
  }
  .pill-group { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }
  .filter-pill {
    font-size: 12px;
    padding: 4px 10px;
    border-radius: 999px;
    border: 1px solid var(--border);
    background: var(--surface-2);
    color: var(--muted);
    cursor: pointer;
  }
  .filter-pill.active {
    border-color: var(--accent);
    color: var(--accent);
    background: var(--accent-bg);
    font-weight: 600;
  }
  .search-input {
    background: var(--surface-2);
    border: 1px solid var(--border);
    color: var(--text);
    border-radius: 8px;
    padding: 5px 10px;
    font-size: 12px;
    min-width: 200px;
    font-family: var(--sans);
  }
  .search-input:focus { outline: none; border-color: var(--accent); }
  .board-feed {
    height: 480px;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 9px;
    padding-right: 4px;
  }
  .msg {
    background: var(--surface-2);
    border: 1px solid var(--border);
    border-left: 3px solid var(--accent);
    border-radius: 10px;
    padding: 10px 13px;
  }
  .msg.done { border-left-color: var(--green); }
  .msg.stall { border-left-color: var(--amber); background: var(--amber-bg); }
  .msg-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; font-size: 12px; color: var(--muted); margin-bottom: 5px; }
  .msg-left { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; }
  .seq-tag { font-family: var(--mono); font-size: 11px; font-weight: 700; color: var(--accent); background: var(--accent-bg); padding: 1px 6px; border-radius: 5px; }
  .msg-sender { font-family: var(--mono); color: var(--text); font-weight: 700; }
  .msg-ch { font-family: var(--mono); font-size: 11px; color: var(--muted); }
  .kind-tag { font-size: 10.5px; font-weight: 600; padding: 1px 7px; border-radius: 999px; }
  .kind-done { background: var(--green-bg); color: var(--green); }
  .kind-stall { background: var(--amber-bg); color: var(--amber); }
  .msg-body { white-space: pre-wrap; font-size: 13px; color: var(--text-soft); word-break: break-word; }
  .mention { color: var(--purple); background: var(--purple-bg); padding: 0 5px; border-radius: 4px; font-family: var(--mono); font-size: 12px; font-weight: 600; }
  .inline-code { font-family: var(--mono); font-size: 12px; background: var(--surface); border: 1px solid var(--border); padding: 0 5px; border-radius: 4px; color: var(--accent); }
  .quick-mentions { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; margin-top: 10px; font-size: 11.5px; color: var(--muted); }
  .qm-chip { font-family: var(--mono); font-size: 11px; padding: 2px 8px; border-radius: 6px; background: var(--surface-2); border: 1px solid var(--border); color: var(--purple); cursor: pointer; }
  .composer { display: flex; gap: 8px; margin-top: 8px; flex-wrap: wrap; }
  .composer select, .composer input {
    background: var(--surface-2);
    border: 1px solid var(--border);
    color: var(--text);
    border-radius: 9px;
    padding: 9px 11px;
    font-size: 13px;
    font-family: var(--sans);
  }
  .composer select { font-family: var(--mono); }
  .composer input { flex: 1; min-width: 220px; }
  .stream-tabs { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }
  .stream-box {
    background: var(--term-bg);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 12px 14px;
    font-family: var(--mono);
    font-size: 12px;
    line-height: 1.55;
    height: 240px;
    overflow-y: auto;
    white-space: pre-wrap;
    color: var(--term-text);
  }

  /* 关系图 (Graph) Tab — Antigravity-inspired */
  .graph-shell {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 16px 20px;
    box-shadow: var(--shadow);
  }
  .playback-row {
    display: flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
    margin-bottom: 10px;
  }
  .play-btns { display: inline-flex; align-items: center; gap: 4px; }
  .icon-btn {
    width: 30px;
    height: 30px;
    border-radius: 8px;
    border: 1px solid transparent;
    background: transparent;
    color: var(--text-soft);
    display: grid;
    place-items: center;
    cursor: pointer;
    font-size: 13px;
  }
  .icon-btn:hover { background: var(--surface-2); border-color: var(--border); }
  .icon-btn.primary-play {
    background: var(--surface-2);
    border-color: var(--border);
    color: var(--text);
  }
  .scrubber {
    flex: 1;
    min-width: 140px;
    height: 5px;
    accent-color: #0f172a;
    cursor: pointer;
  }
  [data-theme="dark"] .scrubber { accent-color: #60a5fa; }

  .live-toggle {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    border-radius: 999px;
    padding: 4px 10px;
    font-size: 12px;
    font-weight: 500;
    border: 1px solid var(--border);
    background: var(--surface-2);
    color: var(--muted);
    cursor: pointer;
  }
  .live-toggle.is-live {
    background: var(--green-bg);
    border-color: rgba(77, 139, 56, 0.30);
    color: var(--green);
  }

  .graph-subbar {
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 10px;
    margin-bottom: 10px;
  }
  .graph-stats { font-size: 13px; color: var(--muted); font-variant-numeric: tabular-nums; }
  .graph-controls { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .seg-switch {
    display: inline-flex;
    background: var(--surface-2);
    border: 1px solid var(--border);
    border-radius: 9px;
    padding: 3px;
    gap: 2px;
  }
  .seg-btn {
    border: none;
    background: transparent;
    color: var(--muted);
    padding: 4px 11px;
    border-radius: 7px;
    font-size: 12px;
    font-weight: 500;
    cursor: pointer;
    font-family: var(--sans);
  }
  .seg-btn.active {
    background: var(--surface);
    color: var(--text);
    font-weight: 600;
    box-shadow: 0 1px 3px rgba(15, 23, 42, 0.08);
  }
  .graph-select {
    border: 1px solid transparent;
    background: transparent;
    color: var(--text-soft);
    font-size: 12px;
    padding: 4px 6px;
    border-radius: 7px;
    cursor: pointer;
    font-family: var(--sans);
  }
  .graph-select:hover { background: var(--surface-2); border-color: var(--border); }

  .graph-canvas-wrap {
    width: 100%;
    display: flex;
    justify-content: center;
    align-items: center;
    padding: 6px 0;
    overflow: hidden;
  }
  #graph-svg {
    width: 100%;
    max-width: 820px;
    height: auto;
    display: block;
    user-select: none;
  }
  .bee-working { animation: beeBob 1.4s ease-in-out infinite; transform-box: fill-box; transform-origin: center; }
  @keyframes beeBob {
    0%, 100% { transform: translateY(0px); }
    50% { transform: translateY(-3px); }
  }
  .step-inspector {
    margin-top: 6px;
    padding: 8px 12px;
    border-radius: 9px;
    background: var(--surface-2);
    border: 1px solid var(--border);
    font-size: 12px;
    color: var(--text-soft);
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: 8px;
  }
  .graph-legend {
    display: flex;
    align-items: center;
    gap: 18px;
    flex-wrap: wrap;
    margin-top: 12px;
    padding-top: 10px;
    border-top: 1px solid var(--border);
    font-size: 12px;
    color: var(--muted);
  }
  .legend-item { display: inline-flex; align-items: center; gap: 7px; }
  .legend-line { width: 18px; height: 2px; display: inline-block; border-radius: 2px; }

  .toast {
    position: fixed;
    right: 22px;
    bottom: 22px;
    z-index: 50;
    background: var(--surface);
    border: 1px solid var(--accent);
    color: var(--text);
    padding: 10px 15px;
    border-radius: 10px;
    font-size: 12.5px;
    box-shadow: var(--shadow);
    opacity: 0;
    transform: translateY(10px);
    pointer-events: none;
    transition: all 0.2s ease;
  }
  .toast.show { opacity: 1; transform: translateY(0); }

  /* Narrow Codex side-browser responsive layout (460px-640px) */
  @media (max-width: 640px) {
    .topbar-inner { padding: 10px 12px 0; }
    .topbar-row { padding-bottom: 8px; }
    .brand-logo { width: 30px; height: 30px; }
    .brand-title h1 { font-size: 14.5px; }
    .brand-sub { max-width: 260px; font-size: 11px; }
    .top-actions { width: 100%; gap: 6px; }
    .top-actions .status-badge { font-size: 11px; padding: 3px 8px; }
    .top-actions .btn { padding: 4px 8px; font-size: 11px; }
    .tabs-nav { gap: 14px; }
    .tab-btn { font-size: 12.5px; padding: 7px 2px 9px; }
    .shell { padding: 12px 12px 20px; }
    .kpi-grid { gap: 8px; margin-bottom: 12px; }
    .kpi-card { padding: 10px 12px; border-radius: 10px; }
    .kpi-value { font-size: 19px; }
    .card { padding: 12px; border-radius: 12px; margin-bottom: 12px; }
    .graph-shell { padding: 12px; border-radius: 12px; }
    .search-input { width: 100%; min-width: 0; }
    .board-feed { height: 340px; }
    .composer { gap: 6px; }
    .composer select, .composer input, .composer .btn.primary { width: 100%; min-width: 0; }
    .stream-box { height: 170px; padding: 10px; }
  }
</style>
</head>
<body>
<header class="topbar">
  <div class="topbar-inner">
    <div class="topbar-row">
      <div class="brand">
        <div class="brand-logo" aria-hidden="true">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none">
            <path d="M12 2.5L20 7.1V16.3L12 20.9L4 16.3V7.1L12 2.5Z" stroke="currentColor" stroke-width="1.9" style="color:var(--accent)"/>
            <circle cx="12" cy="11.7" r="2.5" style="fill:var(--accent-2)"/>
            <path d="M12 2.5V9.1M20 7.1L14.3 10.4M4 7.1L9.7 10.4M12 20.9V14.3M20 16.3L14.3 13M4 16.3L9.7 13" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" style="color:var(--accent)"/>
          </svg>
        </div>
        <div>
          <div class="brand-title">
            <h1 id="swarm-title">Codex 蜂群协作看板</h1>
            <span class="session-pill" id="swarm-id-pill">会话 --</span>
          </div>
          <div class="brand-sub" id="swarm-meta">正在读取本地蜂群状态...</div>
        </div>
      </div>

      <div class="top-actions">
        <span class="status-badge" id="app-status"><span class="dot"></span>Codex 引擎：检测中</span>
        <span class="status-badge ok" id="sse-badge"><span class="dot pulse"></span>实时</span>
        <button class="btn sm" id="copy-mcp-btn" type="button">复制 MCP 地址</button>
        <button class="btn sm" id="refresh-btn" type="button">刷新</button>
        <button class="btn sm" id="theme-btn" type="button">切换深色</button>
      </div>
    </div>

    <nav class="tabs-nav" aria-label="看板导航">
      <button type="button" class="tab-btn active" data-tab="overview" onclick="switchTab('overview')">概览</button>
      <button type="button" class="tab-btn" data-tab="board" onclick="switchTab('board')">消息板 <span class="tab-count" id="tab-msg-count">0</span></button>
      <button type="button" class="tab-btn" data-tab="members" onclick="switchTab('members')">成员 <span class="tab-count" id="tab-member-count">0</span></button>
      <button type="button" class="tab-btn" data-tab="graph" onclick="switchTab('graph')">关系图</button>
    </nav>
  </div>
</header>

<div class="shell">
  <!-- 标签 1：概览 -->
  <section class="tab-panel active" id="panel-overview">
    <div class="kpi-grid">
      <div class="kpi-card">
        <div>
          <div class="kpi-label">正在执行</div>
          <div class="kpi-value" id="kpi-working">0</div>
          <div class="kpi-sub">活跃运行中的成员</div>
        </div>
        <div class="kpi-icon blue">⚡</div>
      </div>
      <div class="kpi-card">
        <div>
          <div class="kpi-label">待命挂起</div>
          <div class="kpi-value" id="kpi-waiting">0</div>
          <div class="kpi-sub">零 Token 唤醒等待</div>
        </div>
        <div class="kpi-icon green">⏸</div>
      </div>
      <div class="kpi-card" id="kpi-approval-card">
        <div>
          <div class="kpi-label">待处理审批</div>
          <div class="kpi-value" id="kpi-approvals">0</div>
          <div class="kpi-sub">需人工确认的操作</div>
        </div>
        <div class="kpi-icon amber">🛡</div>
      </div>
      <div class="kpi-card">
        <div>
          <div class="kpi-label">消息总数</div>
          <div class="kpi-value" id="kpi-messages">0</div>
          <div class="kpi-sub" id="kpi-head">最新序号：#0</div>
        </div>
        <div class="kpi-icon purple">💬</div>
      </div>
    </div>

    <div class="overview-grid">
      <div>
        <div class="card">
          <div class="card-head">
            <h2>蜂群任务总览</h2>
            <span class="card-tag">plan.json</span>
          </div>
          <div id="plan-container"></div>
        </div>
      </div>

      <div>
        <div class="card">
          <div class="card-head">
            <h2>待处理审批</h2>
            <span class="card-tag" id="approval-count">0 项</span>
          </div>
          <div id="approvals-container"></div>
        </div>

        <div class="card">
          <div class="card-head">
            <h2>成员实时输出流</h2>
            <div class="stream-tabs" id="stream-tabs"></div>
          </div>
          <div class="stream-box" id="stream-box">暂无成员流式输出，当 Worker 开始响应时这里会实时滚动显示。</div>
        </div>
      </div>
    </div>
  </section>

  <!-- 标签 2：消息板 -->
  <section class="tab-panel" id="panel-board">
    <div class="card">
      <div class="card-head">
        <h2>共享消息板</h2>
        <span class="card-tag" id="msg-count">0 条消息</span>
      </div>
      <div class="board-toolbar">
        <div class="pill-group" id="channels-bar"></div>
        <div class="pill-group">
          <button class="filter-pill active" data-kind="all" onclick="setKindFilter('all')">全部</button>
          <button class="filter-pill" data-kind="done" onclick="setKindFilter('done')">已完成</button>
          <button class="filter-pill" data-kind="stall" onclick="setKindFilter('stall')">告警</button>
          <input id="search-input" class="search-input" type="search" placeholder="搜索成员、#序号或关键词..." />
        </div>
      </div>
      <div class="board-feed" id="board-feed"></div>
      <div class="quick-mentions" id="quick-mentions"></div>
      <form class="composer" id="post-form">
        <select id="post-channel" aria-label="目标频道"></select>
        <input id="post-text" type="text" placeholder="以协调者身份发送消息，例如：@verifier 请核查 #3 的修改..." required />
        <button class="btn primary" type="submit">发送消息</button>
      </form>
    </div>
  </section>

  <!-- 标签 3：成员 -->
  <section class="tab-panel" id="panel-members">
    <div class="card">
      <div class="card-head">
        <h2>成员花名册</h2>
        <span class="card-tag" id="roster-count">0 人</span>
      </div>
      <div id="roster-container"></div>
    </div>
  </section>

  <!-- 标签 4：关系图（蜂巢 / 提及图 + 时间轴回放） -->
  <section class="tab-panel" id="panel-graph">
    <div class="graph-shell">
      <div class="playback-row">
        <div class="play-btns">
          <button type="button" class="icon-btn" id="pb-start" title="跳到开头" aria-label="跳到开头">
            <svg width="14" height="14" viewBox="0 0 16 16" fill="currentColor"><rect x="2" y="3" width="2" height="10" rx="0.5"/><polygon points="13,3 5.5,8 13,13"/></svg>
          </button>
          <button type="button" class="icon-btn" id="pb-prev" title="上一条消息" aria-label="上一条消息">
            <svg width="14" height="14" viewBox="0 0 16 16" fill="currentColor"><polygon points="11.5,3 4.5,8 11.5,13"/></svg>
          </button>
          <button type="button" class="icon-btn primary-play" id="pb-toggle" title="播放 / 暂停" aria-label="播放或暂停"></button>
          <button type="button" class="icon-btn" id="pb-next" title="下一条消息" aria-label="下一条消息">
            <svg width="14" height="14" viewBox="0 0 16 16" fill="currentColor"><polygon points="4.5,3 11.5,8 4.5,13"/></svg>
          </button>
        </div>
        <input type="range" class="scrubber" id="pb-slider" min="0" max="0" value="0" aria-label="消息时间轴" />
        <button type="button" class="live-toggle is-live" id="pb-live">
          <span class="dot pulse"></span>实时
        </button>
      </div>

      <div class="graph-subbar">
        <div class="graph-stats" id="graph-stats">0 条消息  历时 0s</div>
        <div class="graph-controls">
          <div class="seg-switch" role="tablist" aria-label="关系图模式">
            <button type="button" class="seg-btn active" id="mode-hive" onclick="setGraphMode('hive')">蜂巢</button>
            <button type="button" class="seg-btn" id="mode-mention" onclick="setGraphMode('mention')">提及图</button>
          </div>
          <select class="graph-select" id="pb-timing" aria-label="回放方式">
            <option value="even">匀速回放</option>
            <option value="realtime">按真实间隔</option>
          </select>
          <select class="graph-select" id="pb-speed" aria-label="播放倍速">
            <option value="0.5">0.5×</option>
            <option value="1" selected>1×</option>
            <option value="2">2×</option>
            <option value="4">4×</option>
          </select>
        </div>
      </div>

      <div class="graph-canvas-wrap">
        <svg id="graph-svg" viewBox="0 0 820 560" preserveAspectRatio="xMidYMid meet"></svg>
      </div>

      <div class="step-inspector" id="step-inspector">
        <span>当前步骤：等待消息</span>
      </div>

      <div class="graph-legend">
        <span class="legend-item"><span class="legend-line" style="background:var(--green)"></span>已完成任务</span>
        <span class="legend-item"><span class="legend-line" style="background:var(--edge-msg)"></span>刚发出的消息</span>
        <span class="legend-item">
          <svg width="24" height="10" viewBox="0 0 24 10" aria-hidden="true">
            <line x1="1" y1="5" x2="18" y2="5" stroke="var(--edge-wait)" stroke-width="2" stroke-dasharray="4 3"/>
            <polygon points="17,2 23,5 17,8" fill="var(--edge-wait)"/>
          </svg>
          正在等待
        </span>
      </div>
    </div>
  </section>
</div>

<div class="toast" id="toast"></div>

<script>
const ROLE_LABELS = {
  worker: "执行者",
  verifier: "验收者",
  researcher: "调研员",
  reviewer: "审查者",
  architect: "架构师",
  coordinator: "协调者",
};

const STATE_LABELS = {
  working: "工作中",
  waiting: "待命挂起",
  killed: "已终止",
};

const APPROVAL_LABELS = {
  "item/commandExecution/requestApproval": "命令执行审批",
  "item/fileChange/requestApproval": "文件修改审批",
  "applyPatchApproval": "补丁应用审批",
  "execCommandApproval": "终端命令审批",
  "item/permissions/requestApproval": "权限提升审批",
};

const state = {
  swarm: null,
  mcpUrl: "http://127.0.0.1:8765/mcp",
  members: [],
  channels: [],
  messages: [],
  approvals: [],
  streams: {},
  activeTab: "overview",
  activeChannel: "*",
  kindFilter: "all",
  searchQuery: "",
  activeStreamMember: null,
  appServerRunning: false,
  graphMode: "hive",
  cursor: 0,
  isLive: true,
  isPlaying: false,
  playTimer: null,
  selectedNode: null,
};

let toastTimer = null;
function showToast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), 2400);
}

function esc(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function formatBody(s) {
  let out = esc(s);
  out = out.replace(/`([^`\n]+)`/g, '<code class="inline-code">$1</code>');
  out = out.replace(/(^|[\s(>])(@#?[a-zA-Z0-9_-]+)/g, '$1<span class="mention">$2</span>');
  return out;
}

function formatTime(ts) {
  if (!ts) return "";
  const parts = String(ts).split(" ");
  return parts.length === 2 ? parts[1] : ts;
}

function parseUtcMs(ts) {
  if (!ts) return null;
  const iso = String(ts).replace(" ", "T") + "Z";
  const t = Date.parse(iso);
  return Number.isNaN(t) ? null : t;
}

function formatDuration(sec) {
  const s = Math.max(0, Math.floor(sec));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const rem = s % 60;
  if (h > 0) return `${h}h ${m}m ${rem}s`;
  if (m > 0) return `${m}m ${rem}s`;
  return `${rem}s`;
}

function roleBadgeClass(role) {
  const r = String(role || "").toLowerCase();
  if (r.includes("verif") || r.includes("review")) return "role-verifier";
  if (r.includes("research")) return "role-researcher";
  if (r === "worker" || r.includes("dev") || r.includes("impl")) return "role-worker";
  return "role-other";
}

function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  localStorage.setItem("codex-swarm-theme-v2", theme);
  document.getElementById("theme-btn").textContent = theme === "light" ? "切换深色" : "切换浅色";
}

function initTheme() {
  const saved = localStorage.getItem("codex-swarm-theme-v2") || "light";
  applyTheme(saved);
}

async function copyText(text, label) {
  try {
    await navigator.clipboard.writeText(text);
    showToast(`已复制${label}：${text}`);
  } catch {
    showToast(`请手动复制${label}：${text}`);
  }
}

window.switchTab = (tab) => {
  state.activeTab = tab;
  document.querySelectorAll(".tab-btn").forEach(btn => {
    btn.classList.toggle("active", btn.getAttribute("data-tab") === tab);
  });
  document.querySelectorAll(".tab-panel").forEach(p => {
    p.classList.toggle("active", p.id === `panel-${tab}`);
  });
  if (tab === "graph") renderGraph();
};

window.setGraphMode = (mode) => {
  state.graphMode = mode;
  document.getElementById("mode-hive").classList.toggle("active", mode === "hive");
  document.getElementById("mode-mention").classList.toggle("active", mode === "mention");
  renderGraph();
};

function renderAll() {
  const sw = state.swarm;
  if (sw) {
    document.getElementById("swarm-title").textContent = sw.title || "Codex 蜂群协作看板";
    document.getElementById("swarm-id-pill").textContent = `会话 ${sw.id.slice(0, 8)}`;
    document.getElementById("swarm-meta").textContent = `工作区：${sw.repo_root}`;
  }

  const head = state.messages.length ? state.messages[state.messages.length - 1].seq : 0;
  const activeMembers = state.members.filter(m => !m.killed);
  const workingCount = activeMembers.filter(m => m.state === "working").length;
  const waitingCount = activeMembers.filter(m => m.state === "waiting").length;

  document.getElementById("tab-msg-count").textContent = state.messages.length;
  document.getElementById("tab-member-count").textContent = activeMembers.length || state.members.length;

  document.getElementById("kpi-working").textContent = workingCount;
  document.getElementById("kpi-waiting").textContent = waitingCount;
  document.getElementById("kpi-approvals").textContent = state.approvals.length;
  document.getElementById("kpi-messages").textContent = state.messages.length;
  document.getElementById("kpi-head").textContent = `最新序号：#${head}`;
  document.getElementById("kpi-approval-card").className = `kpi-card ${state.approvals.length ? "alert" : ""}`;

  const appEl = document.getElementById("app-status");
  appEl.className = `status-badge ${state.appServerRunning ? "ok" : "err"}`;
  appEl.innerHTML = `<span class="dot ${state.appServerRunning ? "pulse" : ""}"></span>Codex 引擎：${state.appServerRunning ? "运行中" : "已停止"}`;

  // 任务总览
  const planEl = document.getElementById("plan-container");
  const plan = sw && sw.plan;
  if (plan && plan.goal) {
    let html = `<div class="plan-goal">${esc(plan.goal.title)}</div><div class="plan-line">${esc(plan.goal.line)}</div>`;
    for (const t of (plan.threads || [])) {
      const chips = (t.tasks || []).map(k => {
        const desc = (plan.tasks || {})[k] || "";
        return `<span class="task-chip"><span class="t-name">${esc(k)}</span><span>${esc(desc)}</span></span>`;
      }).join("");
      html += `<div class="thread-card"><div class="thread-title">${esc(t.title)}</div><div class="thread-goal">${esc(t.goal)}</div><div>${chips}</div></div>`;
    }
    planEl.innerHTML = html;
  } else {
    planEl.innerHTML = `<div class="empty-box">暂未发布任务总览。<br/>在 Codex 中输入 <code>$swarm 你的任务</code> 发起协作后，这里将自动展示分组进度。</div>`;
  }

  // 待处理审批
  const appContainer = document.getElementById("approvals-container");
  document.getElementById("approval-count").textContent = `${state.approvals.length} 项`;
  if (!state.approvals.length) {
    appContainer.innerHTML = `<div class="approval-ok-strip">✓ 暂无待审批请求</div>`;
  } else {
    appContainer.innerHTML = state.approvals.map(a => {
      const label = APPROVAL_LABELS[a.method] || a.method;
      return `
        <div class="approval-card">
          <div class="approval-head">
            <span>成员 <code>${esc(a.member_name)}</code></span>
            <span class="card-tag">${esc(label)}</span>
          </div>
          <div class="approval-detail">${esc(JSON.stringify(a.params, null, 2))}</div>
          <div class="approval-actions">
            <button class="btn primary sm" onclick="decide('${esc(a.id)}','accept')">允许本次</button>
            <button class="btn success sm" onclick="decide('${esc(a.id)}','acceptForSession')">本会话放行</button>
            <button class="btn danger sm" onclick="decide('${esc(a.id)}','decline')">拒绝</button>
          </div>
        </div>`;
    }).join("");
  }

  // 成员花名册
  const rosEl = document.getElementById("roster-container");
  document.getElementById("roster-count").textContent = `${activeMembers.length} 活跃 / ${state.members.length} 总计`;
  if (!state.members.length) {
    rosEl.innerHTML = `<div class="empty-box">当前还没有 Worker 成员。<br/>由 Codex 协调者调用 <code>swarm_add</code> 后将在此实时显示。</div>`;
  } else {
    rosEl.innerHTML = `<div class="roster-grid">` + state.members.map(m => {
      const stateKey = m.killed ? "killed" : (m.state === "working" ? "working" : "waiting");
      const stateText = STATE_LABELS[stateKey] || m.state;
      const roleText = ROLE_LABELS[m.role] || m.role;
      const wsText = m.workspace_mode === "share" ? "独立 Worktree" : "共享只读目录";
      const avatarText = (m.name || "?").slice(0, 2).toUpperCase();
      const killBtn = m.killed ? "" : `<button class="btn danger sm" onclick="killWorker('${esc(m.name)}')">终止成员</button>`;
      const branchPill = m.worktree_branch
        ? `<span class="meta-pill copyable" title="点击复制分支名" onclick="copyText('${esc(m.worktree_branch)}','分支名')">分支：${esc(m.worktree_branch)}</span>`
        : "";
      return `
        <div class="member-card">
          <div class="member-top">
            <div class="member-id">
              <div class="avatar ${roleBadgeClass(m.role)}">${esc(avatarText)}</div>
              <div>
                <div class="member-name">${esc(m.name)}</div>
                <div class="member-role">${esc(roleText)} · ${esc(wsText)}</div>
              </div>
            </div>
            <span class="state-pill state-${stateKey}"><span class="dot ${stateKey==='working'?'pulse':''}"></span>${esc(stateText)}</span>
          </div>
          <div class="member-meta">
            <span class="meta-pill">模型：${esc(m.model || "默认继承")}</span>
            <span class="meta-pill">频道：${esc((m.channels || []).map(c => '#' + c).join(', '))}</span>
            ${branchPill}
          </div>
          ${m.last_error ? `<div class="member-err">异常：${esc(m.last_error)}</div>` : ""}
          <div class="member-actions">
            <button class="btn sm" onclick="focusStream('${esc(m.name)}', true)">查看输出</button>
            ${killBtn}
          </div>
        </div>`;
    }).join("") + `</div>`;
  }

  // 频道与消息筛选
  const chBar = document.getElementById("channels-bar");
  const chSel = document.getElementById("post-channel");
  const chNames = ["*", ...state.channels.map(c => c.name)];
  chBar.innerHTML = chNames.map(c =>
    `<button class="filter-pill ${state.activeChannel===c?'active':''}" onclick="setChannel('${esc(c)}')">${c==='*'?'全部频道':'#'+esc(c)}</button>`
  ).join("");
  const curSel = chSel.value || "main";
  chSel.innerHTML = state.channels.map(c => `<option value="${esc(c.name)}">#${esc(c.name)}</option>`).join("") || `<option value="main">#main</option>`;
  if ([...chSel.options].some(o => o.value === curSel)) chSel.value = curSel;

  const q = state.searchQuery.trim().toLowerCase();
  const visible = state.messages.filter(m => {
    if (state.activeChannel !== "*" && m.channel !== state.activeChannel) return false;
    if (state.kindFilter !== "all" && m.kind !== state.kindFilter) return false;
    if (q) {
      const hay = `#${m.seq} ${m.sender} #${m.channel} ${m.body}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
  document.getElementById("msg-count").textContent = `显示 ${visible.length} / 共 ${state.messages.length} 条`;

  const feed = document.getElementById("board-feed");
  if (!visible.length) {
    feed.innerHTML = `<div class="empty-box">暂无符合条件的消息记录。你可以在下方输入框发送消息，或在 Codex 中用 <code>$swarm</code> 启动协作。</div>`;
  } else {
    feed.innerHTML = visible.map(m => {
      const kindBadge = m.kind === "done"
        ? `<span class="kind-tag kind-done">已完成</span>`
        : (m.kind === "stall" ? `<span class="kind-tag kind-stall">停滞告警</span>` : "");
      return `
        <div class="msg ${esc(m.kind)}">
          <div class="msg-head">
            <div class="msg-left">
              <span class="seq-tag">#${m.seq}</span>
              <span class="msg-sender">${esc(m.sender)}</span>
              <span class="msg-ch">于 #${esc(m.channel)}</span>
              ${kindBadge}
            </div>
            <span>${esc(formatTime(m.created_at))}</span>
          </div>
          <div class="msg-body">${formatBody(m.body)}</div>
        </div>`;
    }).join("");
    feed.scrollTop = feed.scrollHeight;
  }

  const qmEl = document.getElementById("quick-mentions");
  const mentionTargets = ["all", ...activeMembers.map(m => m.name)];
  qmEl.innerHTML = `<span>快捷提及：</span>` + mentionTargets.map(n =>
    `<button type="button" class="qm-chip" onclick="insertMention('${esc(n)}')">@${esc(n)}</button>`
  ).join("");

  // 实时输出流
  const streamNames = Array.from(new Set([
    ...state.members.map(m => m.name),
    ...Object.keys(state.streams),
  ]));
  if (!state.activeStreamMember && streamNames.length) {
    state.activeStreamMember = streamNames[0];
  }
  const tabsEl = document.getElementById("stream-tabs");
  tabsEl.innerHTML = streamNames.map(n =>
    `<button type="button" class="filter-pill ${state.activeStreamMember===n?'active':''}" onclick="focusStream('${esc(n)}')">${esc(n)}</button>`
  ).join("") + `<button type="button" class="btn sm" onclick="clearCurrentStream()">清空输出</button>`;

  const box = document.getElementById("stream-box");
  const sm = state.activeStreamMember;
  if (sm && state.streams[sm]) {
    box.textContent = state.streams[sm];
    box.scrollTop = box.scrollHeight;
  } else {
    box.textContent = sm
      ? `成员 ${sm} 暂无实时输出流。`
      : "暂无成员流式输出，当 Worker 开始响应时这里会实时滚动显示。";
  }

  if (state.isLive) {
    state.cursor = state.messages.length;
  } else {
    state.cursor = Math.min(state.cursor, state.messages.length);
  }
  renderGraph();
}

/* ==================== 关系图（蜂巢 & 提及图 + 像素蜜蜂 + 时间轴） ==================== */

function pixelBeeSvg(cx, cy, scale, isDone, isQueen) {
  // 11x9 crisp pixel-art bee centered at (cx, cy)
  const p = scale;
  const x0 = cx - 5.5 * p;
  const y0 = cy - 4.5 * p;
  const wing = isDone ? "#cbd5e1" : "#bae6fd";
  const body = isDone ? "#cbd5e1" : "#f59e0b";
  const light = isDone ? "#e2e8f0" : "#fde047";
  const stripe = isDone ? "#94a3b8" : "#451a03";
  const crown = "#f59e0b";
  const rects = [];
  const px = (col, row, w, h, fill, op = 1) =>
    `<rect x="${(x0 + col * p).toFixed(1)}" y="${(y0 + row * p).toFixed(1)}" width="${(w * p).toFixed(1)}" height="${(h * p).toFixed(1)}" fill="${fill}" fill-opacity="${op}" />`;

  // Crown for Queen Coordinator
  if (isQueen) {
    rects.push(px(4, -1.2, 1, 1.2, crown));
    rects.push(px(6, -1.6, 1, 1.6, crown));
    rects.push(px(8, -1.2, 1, 1.2, crown));
    rects.push(px(4, 0, 5, 0.8, "#d97706"));
  }
  // Translucent wings
  rects.push(px(3, 0.5, 2.5, 2.5, wing, 0.85));
  rects.push(px(6, 0.8, 2.2, 2.2, wing, 0.78));
  // Antennae
  rects.push(px(1, 2, 1, 1, stripe));
  rects.push(px(2.5, 1, 1, 1, stripe));
  // Main oval body
  rects.push(px(2, 3, 7, 4, body));
  rects.push(px(1, 4, 1, 2, body));
  rects.push(px(9, 4.2, 1.3, 1.6, stripe)); // stinger
  // Highlight + stripes
  rects.push(px(3, 3, 2, 2, light));
  rects.push(px(4.5, 3, 1.2, 4, stripe));
  rects.push(px(6.8, 3, 1.2, 4, stripe));
  // Eye & legs
  rects.push(px(2, 4.2, 1, 1, "#0f172a"));
  rects.push(px(3.5, 7, 0.8, 1.2, stripe));
  rects.push(px(5.5, 7, 0.8, 1.2, stripe));
  rects.push(px(7.2, 7, 0.8, 1.2, stripe));

  return `<g shape-rendering="crispEdges">${rects.join("")}</g>`;
}

function flatHexPoints(cx, cy, r) {
  const pts = [];
  for (let i = 0; i < 6; i++) {
    const a = (Math.PI / 180) * (i * 60);
    pts.push(`${(cx + r * Math.cos(a)).toFixed(1)},${(cy + r * Math.sin(a)).toFixed(1)}`);
  }
  return pts.join(" ");
}

function truncateLabel(s, maxLen) {
  const str = String(s || "");
  return str.length > maxLen ? str.slice(0, maxLen - 1) + "…" : str;
}

function wrapTitleLines(title, maxChars = 14) {
  const t = String(title || "");
  if (t.length <= maxChars) return [t];
  const spaceIdx = t.lastIndexOf(" ", maxChars);
  const splitAt = spaceIdx > 4 ? spaceIdx : maxChars;
  const line1 = t.slice(0, splitAt).trim();
  const line2 = truncateLabel(t.slice(splitAt).trim(), maxChars + 2);
  return [line1, line2];
}

function computeBoardSnapshot(cursor) {
  const msgs = state.messages.slice(0, cursor);
  const doneMembers = new Set();
  const waitingPairs = new Map(); // key "from->to" -> { from, to, seq }
  const pairCounts = new Map();   // key "from->to" -> count
  const knownNames = new Set(state.members.map(m => m.name));

  for (const m of msgs) {
    const sender = m.sender;
    if (sender && sender !== "coordinator" && sender !== "system" && sender !== "monitor") {
      knownNames.add(sender);
    }
    if (m.kind === "done" && sender !== "coordinator") {
      doneMembers.add(sender);
    }
    // Any post from sender resolves incoming waiting arrows to sender
    for (const key of Array.from(waitingPairs.keys())) {
      if (key.endsWith(`->${sender}`)) waitingPairs.delete(key);
    }

    const targets = new Set();
    for (const mention of (m.mentions || [])) {
      if (mention === "all") {
        for (const km of knownNames) {
          if (km !== sender) targets.add(km);
        }
      } else if (mention !== sender && (mention === "coordinator" || knownNames.has(mention))) {
        targets.add(mention);
      }
    }
    for (const chm of (m.channel_mentions || [])) {
      for (const mem of state.members) {
        if ((mem.channels || []).includes(chm) && mem.name !== sender) {
          targets.add(mem.name);
        }
      }
    }

    for (const t of targets) {
      const k = `${sender}->${t}`;
      pairCounts.set(k, (pairCounts.get(k) || 0) + 1);
      if (m.kind !== "done") {
        waitingPairs.set(k, { from: sender, to: t, seq: m.seq });
      }
    }
  }

  // Current step active edges
  const currentMsg = cursor > 0 ? msgs[cursor - 1] : null;
  const currentEdges = [];
  if (currentMsg) {
    const s = currentMsg.sender;
    const tSet = new Set();
    for (const mention of (currentMsg.mentions || [])) {
      if (mention === "all") {
        for (const km of knownNames) if (km !== s) tSet.add(km);
      } else if (mention !== s && (mention === "coordinator" || knownNames.has(mention))) {
        tSet.add(mention);
      }
    }
    for (const t of tSet) currentEdges.push({ from: s, to: t, seq: currentMsg.seq });
  }

  return { msgs, doneMembers, waitingPairs: Array.from(waitingPairs.values()), pairCounts, currentMsg, currentEdges, knownNames };
}

function buildThreadGroups(knownNames) {
  const plan = state.swarm && state.swarm.plan;
  if (plan && Array.isArray(plan.threads) && plan.threads.length > 0) {
    const knownArr = Array.from(knownNames).filter(n => n !== "coordinator" && n !== "monitor" && n !== "system");
    const resolveAlias = (taskKey) => {
      if (knownNames.has(taskKey)) return taskKey;
      const matches = knownArr.filter(k =>
        k.endsWith("_" + taskKey) || k.endsWith("-" + taskKey) || k.startsWith(taskKey + "_") || k.startsWith(taskKey + "-")
      );
      return matches.length === 1 ? matches[0] : taskKey;
    };
    const groups = plan.threads.map(t => ({
      id: t.id,
      title: t.title,
      members: Array.from(new Set((t.tasks || []).filter(Boolean).map(resolveAlias))),
    }));
    const assigned = new Set(groups.flatMap(g => g.members));
    const extras = knownArr.filter(n => !assigned.has(n));
    if (extras.length) {
      groups.push({ id: "extra", title: "其他协作", members: extras });
    }
    return groups;
  }

  // Fallback grouping when plan.json has not been published yet
  const nonCoord = Array.from(knownNames).filter(n => n !== "coordinator" && n !== "monitor" && n !== "system");
  if (!nonCoord.length) return [];
  const byRole = new Map();
  for (const n of nonCoord) {
    const mem = state.members.find(x => x.name === n);
    const role = (mem && ROLE_LABELS[mem.role]) || "执行集群";
    if (!byRole.has(role)) byRole.set(role, []);
    byRole.get(role).push(n);
  }
  if (byRole.size === 1 && nonCoord.length > 3) {
    const mid = Math.ceil(nonCoord.length / 2);
    return [
      { id: "g1", title: "协作组 A", members: nonCoord.slice(0, mid) },
      { id: "g2", title: "协作组 B", members: nonCoord.slice(mid) },
    ];
  }
  return Array.from(byRole.entries()).map(([role, members], idx) => ({
    id: `role-${idx}`,
    title: role,
    members,
  }));
}

function renderCurvedArrow(x1, y1, x2, y2, color, dashed, markerId, width = 2, curve = 24) {
  const dx = x2 - x1;
  const dy = y2 - y1;
  const dist = Math.hypot(dx, dy) || 1;
  const padStart = 18;
  const padEnd = 22;
  if (dist < padStart + padEnd + 6) return "";
  const sx = x1 + (dx / dist) * padStart;
  const sy = y1 + (dy / dist) * padStart;
  const ex = x2 - (dx / dist) * padEnd;
  const ey = y2 - (dy / dist) * padEnd;
  const mx = (sx + ex) / 2 - (dy / dist) * curve;
  const my = (sy + ey) / 2 + (dx / dist) * curve;
  const dashAttr = dashed ? `stroke-dasharray="5 4"` : "";
  const markerAttr = markerId ? `marker-end="url(#${markerId})"` : "";
  return `<path d="M ${sx.toFixed(1)} ${sy.toFixed(1)} Q ${mx.toFixed(1)} ${my.toFixed(1)} ${ex.toFixed(1)} ${ey.toFixed(1)}" fill="none" stroke="${color}" stroke-width="${width}" ${dashAttr} ${markerAttr} />`;
}

function renderGraph() {
  const total = state.messages.length;
  const slider = document.getElementById("pb-slider");
  slider.max = total;
  slider.value = state.cursor;

  const liveBtn = document.getElementById("pb-live");
  liveBtn.classList.toggle("is-live", state.isLive);
  liveBtn.innerHTML = `<span class="dot ${state.isLive ? "pulse" : ""}"></span>实时`;

  const toggleBtn = document.getElementById("pb-toggle");
  toggleBtn.innerHTML = state.isPlaying
    ? `<svg width="14" height="14" viewBox="0 0 16 16" fill="currentColor"><rect x="3.5" y="3" width="3" height="10" rx="0.8"/><rect x="9.5" y="3" width="3" height="10" rx="0.8"/></svg>`
    : `<svg width="14" height="14" viewBox="0 0 16 16" fill="currentColor"><polygon points="4.5,2.5 13,8 4.5,13.5"/></svg>`;

  const snap = computeBoardSnapshot(state.cursor);
  let elapsedSec = 0;
  if (snap.msgs.length >= 2) {
    const t0 = parseUtcMs(snap.msgs[0].created_at);
    const t1 = parseUtcMs(snap.msgs[snap.msgs.length - 1].created_at);
    if (t0 !== null && t1 !== null) elapsedSec = (t1 - t0) / 1000;
  }
  document.getElementById("graph-stats").textContent =
    `${state.cursor} 条消息${total !== state.cursor ? ` / 共 ${total} 条` : ""}  ·  历时 ${formatDuration(elapsedSec)}`;

  const insp = document.getElementById("step-inspector");
  if (state.selectedNode) {
    const m = state.members.find(x => x.name === state.selectedNode);
    if (m) {
      const stLabel = STATE_LABELS[m.killed ? "killed" : m.state] || m.state;
      insp.innerHTML = `<span><strong>成员详情：</strong><code>${esc(m.name)}</code>（${esc(stLabel)} · 模型 ${esc(m.model || "默认")}${m.worktree_branch ? ` · 分支 ${esc(m.worktree_branch)}` : ""}）</span><button class="btn sm" onclick="clearNodeSelection()">取消选中</button>`;
    } else {
      insp.innerHTML = `<span><strong>Coordinator</strong>：共监控 ${state.members.length} 名成员，当前消息进度 #${state.cursor}。</span><button class="btn sm" onclick="clearNodeSelection()">取消选中</button>`;
    }
  } else if (snap.currentMsg) {
    const cm = snap.currentMsg;
    insp.innerHTML = `<span><strong>#${cm.seq} ${esc(cm.sender)}</strong> → ${esc(truncateLabel(cm.body.replace(/\s+/g, " "), 95))}</span><span>${esc(formatTime(cm.created_at))}</span>`;
  } else {
    insp.innerHTML = `<span>当前处于初始状态（#0），点击播放或拖动进度条可回放协作轨迹。</span>`;
  }

  const svg = document.getElementById("graph-svg");
  const defs = `
    <defs>
      <marker id="arrow-msg" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
        <path d="M 0 1 L 9 5 L 0 9 z" fill="var(--edge-msg)" />
      </marker>
      <marker id="arrow-wait" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
        <path d="M 0 1 L 9 5 L 0 9 z" fill="var(--edge-wait)" />
      </marker>
    </defs>`;

  if (state.graphMode === "hive") {
    svg.innerHTML = defs + renderHiveSvg(snap);
  } else {
    svg.innerHTML = defs + renderMentionSvg(snap);
  }
}

function renderHiveSvg(snap) {
  const groups = buildThreadGroups(snap.knownNames);
  const allWorkers = Array.from(new Set([
    ...groups.flatMap(g => g.members),
    ...Array.from(snap.knownNames).filter(n => n !== "coordinator" && n !== "monitor" && n !== "system"),
  ]));
  const totalWorkers = allWorkers.length;
  const doneTotal = allWorkers.filter(w => snap.doneMembers.has(w)).length;
  const allDone = totalWorkers > 0 && doneTotal === totalWorkers;

  const R = groups.length <= 3 ? 98 : 84;
  const H = R * Math.sqrt(3) / 2;
  const D = 2 * H + 14;
  const cx = 410;
  const cy = groups.length <= 3 ? 310 : 282;

  const angleMap = {
    0: [],
    1: [-90],
    2: [-150, -30],
    3: [-90, 30, 150],
    4: [-150, -30, 30, 150],
    5: [-90, -30, 30, 150, -150],
    6: [-90, -30, 30, 90, 150, -150],
  };

  const hexLayouts = [];
  const angles = angleMap[Math.min(groups.length, 6)] || angleMap[6];
  groups.forEach((g, idx) => {
    const ring = idx < 6 ? 1 : 2;
    const ang = angles[idx % 6];
    const rad = (ang * Math.PI) / 180;
    const dist = D * ring;
    hexLayouts.push({
      group: g,
      hx: cx + dist * Math.cos(rad),
      hy: cy + dist * Math.sin(rad),
    });
  });

  const nodePos = { coordinator: { x: cx, y: cy - 8 } };
  const parts = [];

  // 1. Center Coordinator Hexagon
  const cFill = allDone ? "var(--hex-done-fill)" : "var(--hex-idle-fill)";
  const cStroke = allDone ? "var(--hex-done-stroke)" : "var(--hex-idle-stroke)";
  parts.push(`
    <g style="cursor:pointer" onclick="selectGraphNode('coordinator')">
      <polygon points="${flatHexPoints(cx, cy, R)}" fill="${cFill}" stroke="${cStroke}" stroke-width="2.4" />
      ${pixelBeeSvg(cx, cy - 10, 3.2, false, true)}
      <text x="${cx}" y="${cy + 34}" text-anchor="middle" font-size="13" font-weight="700" fill="var(--text)">Coordinator</text>
      <text x="${cx}" y="${cy + 52}" text-anchor="middle" font-size="11.5" fill="var(--muted)">${doneTotal} / ${totalWorkers} 已完成</text>
    </g>`);

  // 2. Surrounding Thread Hexagons & Worker Bees
  for (const item of hexLayouts) {
    const { group, hx, hy } = item;
    const members = group.members;
    const gDone = members.filter(m => snap.doneMembers.has(m)).length;
    const gAllDone = members.length > 0 && gDone === members.length;
    const hFill = gAllDone ? "var(--hex-done-fill)" : "var(--hex-idle-fill)";
    const hStroke = gAllDone ? "var(--hex-done-stroke)" : "var(--hex-idle-stroke)";

    parts.push(`<polygon points="${flatHexPoints(hx, hy, R)}" fill="${hFill}" stroke="${hStroke}" stroke-width="2.2" />`);

    const lines = wrapTitleLines(group.title, 13);
    const titleY0 = hy - R * 0.48;
    lines.forEach((ln, li) => {
      parts.push(`<text x="${hx}" y="${titleY0 + li * 15}" text-anchor="middle" font-size="12" font-weight="700" fill="var(--text)">${esc(ln)}</text>`);
    });
    const ratioY = titleY0 + lines.length * 15 + 2;
    parts.push(`<text x="${hx}" y="${ratioY}" text-anchor="middle" font-size="11" fill="var(--muted)">${gDone}/${members.length}</text>`);

    const count = members.length;
    const maxCols = 2;
    const spacing = count === 1 ? 0 : 62;
    const beeBaseY = count > 2 ? hy + 8 : hy + 18;

    members.forEach((mName, mi) => {
      const row = Math.floor(mi / maxCols);
      const col = mi % maxCols;
      const rowCount = Math.min(maxCols, count - row * maxCols);
      const bx = hx + (col - (rowCount - 1) / 2) * spacing;
      const by = beeBaseY + row * 34;
      nodePos[mName] = { x: bx, y: by };

      const memObj = state.members.find(x => x.name === mName);
      const isWorking = state.isLive && memObj && memObj.state === "working" && !memObj.killed;
      const isGray = snap.doneMembers.has(mName) || (memObj && memObj.killed);
      const selectedRing = state.selectedNode === mName
        ? `<circle cx="${bx}" cy="${by}" r="18" fill="none" stroke="var(--accent)" stroke-width="1.8" stroke-dasharray="3 2"/>`
        : "";
      parts.push(`
        <g style="cursor:pointer" class="${isWorking ? "bee-working" : ""}" onclick="selectGraphNode('${esc(mName)}')">
          <title>${esc(mName)}</title>
          ${selectedRing}
          ${pixelBeeSvg(bx, by, 2.3, isGray, false)}
          <text x="${bx}" y="${by + 20}" text-anchor="middle" font-size="10.5" font-family="var(--mono)" fill="var(--muted)">${esc(truncateLabel(mName, 10))}</text>
        </g>`);
    });
  }

  // 3. Waiting edges (amber dashed) & Current message edges (blue solid)
  for (const w of snap.waitingPairs) {
    const p1 = nodePos[w.from];
    const p2 = nodePos[w.to];
    if (p1 && p2) {
      parts.push(renderCurvedArrow(p1.x, p1.y, p2.x, p2.y, "var(--edge-wait)", true, "arrow-wait", 1.8, 22));
    }
  }
  for (const ce of snap.currentEdges) {
    const p1 = nodePos[ce.from];
    const p2 = nodePos[ce.to];
    if (p1 && p2) {
      parts.push(renderCurvedArrow(p1.x, p1.y, p2.x, p2.y, "var(--edge-msg)", false, "arrow-msg", 2.4, -22));
    }
  }

  return parts.join("");
}

function renderMentionSvg(snap) {
  const workers = Array.from(snap.knownNames).filter(n => n !== "coordinator" && n !== "monitor" && n !== "system");
  const allNodes = ["coordinator", ...workers];
  const cx = 410;
  const cy = 280;
  const radius = workers.length <= 4 ? 175 : 205;
  const nodePos = { coordinator: { x: cx, y: cy } };

  workers.forEach((name, idx) => {
    const ang = -Math.PI / 2 + (2 * Math.PI * idx) / Math.max(1, workers.length);
    nodePos[name] = {
      x: cx + radius * Math.cos(ang),
      y: cy + radius * Math.sin(ang),
    };
  });

  const parts = [];
  const currentSet = new Set(snap.currentEdges.map(e => `${e.from}->${e.to}`));
  const waitSet = new Set(snap.waitingPairs.map(w => `${w.from}->${w.to}`));

  // Historical interaction edges
  for (const [key, count] of snap.pairCounts.entries()) {
    const [from, to] = key.split("->");
    const p1 = nodePos[from];
    const p2 = nodePos[to];
    if (!p1 || !p2) continue;
    const isCur = currentSet.has(key);
    const isWait = waitSet.has(key);
    const color = isCur ? "var(--edge-msg)" : (isWait ? "var(--edge-wait)" : "var(--edge-muted)");
    const marker = isCur ? "arrow-msg" : (isWait ? "arrow-wait" : "");
    const width = isCur ? 2.6 : Math.min(3.0, 1.2 + count * 0.35);
    parts.push(renderCurvedArrow(p1.x, p1.y, p2.x, p2.y, color, isWait && !isCur, marker, width, 26));

    // Interaction count badge at curve midpoint
    const dx = p2.x - p1.x;
    const dy = p2.y - p1.y;
    const dist = Math.hypot(dx, dy) || 1;
    const mx = (p1.x + p2.x) / 2 - (dy / dist) * 14;
    const my = (p1.y + p2.y) / 2 + (dx / dist) * 14;
    parts.push(`
      <g>
        <rect x="${mx - 12}" y="${my - 9}" width="24" height="17" rx="8" fill="var(--surface)" stroke="${color}" stroke-width="1"/>
        <text x="${mx}" y="${my + 3}" text-anchor="middle" font-size="10" font-family="var(--mono)" font-weight="600" fill="${color}">×${count}</text>
      </g>`);
  }

  // Nodes
  for (const name of allNodes) {
    const { x, y } = nodePos[name];
    const isCoord = name === "coordinator";
    const isDone = !isCoord && snap.doneMembers.has(name);
    const memObj = state.members.find(m => m.name === name);
    const isWorking = !isCoord && state.isLive && memObj && memObj.state === "working" && !memObj.killed;
    const stroke = state.selectedNode === name ? "var(--accent)" : (isDone ? "var(--hex-done-stroke)" : "var(--hex-idle-stroke)");
    const fill = isDone ? "var(--hex-done-fill)" : "var(--surface)";
    parts.push(`
      <g style="cursor:pointer" class="${isWorking ? "bee-working" : ""}" onclick="selectGraphNode('${esc(name)}')">
        <circle cx="${x}" cy="${y}" r="${isCoord ? 34 : 28}" fill="${fill}" stroke="${stroke}" stroke-width="${isDone || state.selectedNode===name ? 2.4 : 1.8}" />
        ${pixelBeeSvg(x, y - 2, isCoord ? 2.6 : 2.1, isDone, isCoord)}
        <rect x="${x - 52}" y="${y + (isCoord ? 38 : 32)}" width="104" height="20" rx="6" fill="var(--surface)" stroke="var(--border)" />
        <text x="${x}" y="${y + (isCoord ? 51 : 45)}" text-anchor="middle" font-size="11" font-family="var(--mono)" font-weight="600" fill="var(--text)">${esc(truncateLabel(isCoord ? "Coordinator" : name, 13))}</text>
      </g>`);
  }

  return parts.join("");
}

window.selectGraphNode = (name) => {
  state.selectedNode = state.selectedNode === name ? null : name;
  renderGraph();
};
window.clearNodeSelection = () => {
  state.selectedNode = null;
  renderGraph();
};

function stopPlayback() {
  state.isPlaying = false;
  if (state.playTimer) {
    clearTimeout(state.playTimer);
    state.playTimer = null;
  }
  renderGraph();
}

function scheduleNextStep() {
  if (!state.isPlaying) return;
  if (state.cursor >= state.messages.length) {
    state.isPlaying = false;
    state.isLive = true;
    renderGraph();
    return;
  }
  const speed = parseFloat(document.getElementById("pb-speed").value || "1") || 1;
  const timing = document.getElementById("pb-timing").value || "even";
  let delay = 900 / speed;
  if (timing === "realtime" && state.cursor > 0 && state.cursor < state.messages.length) {
    const prevT = parseUtcMs(state.messages[state.cursor - 1].created_at);
    const nextT = parseUtcMs(state.messages[state.cursor].created_at);
    if (prevT !== null && nextT !== null) {
      delay = Math.max(250, Math.min(3500, (nextT - prevT) / speed));
    }
  }
  state.playTimer = setTimeout(() => {
    state.cursor = Math.min(state.messages.length, state.cursor + 1);
    renderGraph();
    scheduleNextStep();
  }, delay);
}

document.getElementById("pb-start").addEventListener("click", () => {
  stopPlayback();
  state.isLive = false;
  state.cursor = 0;
  renderGraph();
});
document.getElementById("pb-prev").addEventListener("click", () => {
  stopPlayback();
  state.isLive = false;
  state.cursor = Math.max(0, state.cursor - 1);
  renderGraph();
});
document.getElementById("pb-next").addEventListener("click", () => {
  stopPlayback();
  state.cursor = Math.min(state.messages.length, state.cursor + 1);
  state.isLive = state.cursor >= state.messages.length;
  renderGraph();
});
document.getElementById("pb-toggle").addEventListener("click", () => {
  if (state.isPlaying) {
    stopPlayback();
    return;
  }
  if (!state.messages.length) return;
  if (state.cursor >= state.messages.length) state.cursor = 0;
  state.isLive = false;
  state.isPlaying = true;
  renderGraph();
  scheduleNextStep();
});
document.getElementById("pb-slider").addEventListener("input", (e) => {
  stopPlayback();
  state.cursor = parseInt(e.target.value, 10) || 0;
  state.isLive = state.cursor >= state.messages.length;
  renderGraph();
});
document.getElementById("pb-live").addEventListener("click", () => {
  stopPlayback();
  state.isLive = true;
  state.cursor = state.messages.length;
  renderGraph();
});

/* ==================== 其余交互与 SSE ==================== */

window.setChannel = (ch) => { state.activeChannel = ch; renderAll(); };
window.setKindFilter = (kind) => {
  state.kindFilter = kind;
  document.querySelectorAll("[data-kind]").forEach(btn => {
    btn.classList.toggle("active", btn.getAttribute("data-kind") === kind);
  });
  renderAll();
};
window.focusStream = (name, goOverview = false) => {
  state.activeStreamMember = name;
  if (goOverview) switchTab("overview");
  renderAll();
};
window.clearCurrentStream = () => {
  if (state.activeStreamMember) {
    state.streams[state.activeStreamMember] = "";
    renderAll();
  }
};
window.insertMention = (name) => {
  const input = document.getElementById("post-text");
  const prefix = input.value && !input.value.endsWith(" ") ? " " : "";
  input.value = `${input.value}${prefix}@${name} `;
  input.focus();
};
window.copyText = copyText;

window.killWorker = async (name) => {
  if (!confirm(`确定永久终止成员 "${name}" 吗？终止后不可恢复。`)) return;
  const res = await fetch(`/api/workers/${encodeURIComponent(name)}/kill`, { method: "POST" });
  if (res.ok) showToast(`已终止成员：${name}`);
  else showToast(`终止失败：${name}`);
};

window.decide = async (id, decision) => {
  const res = await fetch(`/api/approvals/${encodeURIComponent(id)}/decide`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ decision })
  });
  if (res.ok) showToast("已提交审批决定");
};

document.getElementById("search-input").addEventListener("input", (e) => {
  state.searchQuery = e.target.value;
  renderAll();
});

document.getElementById("copy-mcp-btn").addEventListener("click", () => {
  copyText(state.mcpUrl, "MCP 地址");
});

document.getElementById("refresh-btn").addEventListener("click", async () => {
  await loadInitial();
  showToast("看板状态已刷新");
});

document.getElementById("theme-btn").addEventListener("click", () => {
  const cur = document.documentElement.getAttribute("data-theme") || "light";
  applyTheme(cur === "light" ? "dark" : "light");
});

document.getElementById("post-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const input = document.getElementById("post-text");
  const ch = document.getElementById("post-channel").value || "main";
  const text = input.value.trim();
  if (!text) return;
  input.value = "";
  const res = await fetch("/api/post", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ sender: "coordinator", text, channel: ch })
  });
  if (!res.ok) showToast("消息发送失败");
});

async function loadInitial() {
  const res = await fetch("/api/state");
  const data = await res.json();
  state.swarm = data.swarm;
  state.mcpUrl = data.mcp_url || state.mcpUrl;
  state.appServerRunning = Boolean(data.app_server_running);
  state.members = data.members || [];
  state.channels = data.channels || [];
  state.messages = data.messages || [];
  state.approvals = data.approvals || [];
  if (state.isLive) state.cursor = state.messages.length;
  renderAll();
}

function connectSSE() {
  const es = new EventSource("/api/events");
  const sseBadge = document.getElementById("sse-badge");
  es.onopen = () => {
    sseBadge.className = "status-badge ok";
    sseBadge.innerHTML = `<span class="dot pulse"></span>实时`;
  };
  es.onerror = () => {
    sseBadge.className = "status-badge warn";
    sseBadge.innerHTML = `<span class="dot"></span>重连中`;
  };
  es.addEventListener("swarm_updated", () => { loadInitial(); });
  es.addEventListener("plan_updated", (e) => {
    const d = JSON.parse(e.data);
    if (state.swarm) state.swarm.plan = d.plan;
    renderAll();
  });
  es.addEventListener("roster_updated", (e) => {
    state.members = JSON.parse(e.data).members || [];
    renderAll();
  });
  es.addEventListener("channels_updated", (e) => {
    state.channels = JSON.parse(e.data).channels || [];
    renderAll();
  });
  es.addEventListener("message", (e) => {
    const msg = JSON.parse(e.data).message;
    if (!state.messages.some(x => x.seq === msg.seq)) state.messages.push(msg);
    if (state.isLive) state.cursor = state.messages.length;
    renderAll();
  });
  es.addEventListener("worker_delta", (e) => {
    const d = JSON.parse(e.data);
    if (!state.activeStreamMember) state.activeStreamMember = d.member;
    state.streams[d.member] = d.text;
    renderAll();
  });
  es.addEventListener("approval_requested", (e) => {
    const a = JSON.parse(e.data).approval;
    if (!state.approvals.some(x => x.id === a.id)) state.approvals.push(a);
    renderAll();
  });
  es.addEventListener("approval_resolved", (e) => {
    const a = JSON.parse(e.data).approval;
    state.approvals = state.approvals.filter(x => x.id !== a.id);
    renderAll();
  });
}

initTheme();
loadInitial().then(connectSSE);
</script>
</body>
</html>
"""


class WebDashboard:
    """Serves the local HTML dashboard, REST endpoints, and live SSE stream."""

    def __init__(self, orchestrator: SwarmOrchestrator) -> None:
        self.orchestrator = orchestrator

    def register_routes(self, app: web.Application) -> None:
        app.router.add_get("/", self.handle_index)
        app.router.add_get("/health", self.handle_health)
        app.router.add_get("/api/state", self.handle_state)
        app.router.add_get("/api/events", self.handle_events)
        app.router.add_post("/api/post", self.handle_post)
        app.router.add_post("/api/workers/{name}/kill", self.handle_kill_worker)
        app.router.add_post("/api/approvals/{id}/decide", self.handle_decide_approval)

    async def handle_index(self, request: web.Request) -> web.Response:
        return web.Response(text=DASHBOARD_HTML, content_type="text/html", charset="utf-8")

    async def handle_health(self, request: web.Request) -> web.Response:
        status = self.orchestrator.get_status()
        return web.json_response(
            {
                "ok": True,
                "app_server_running": status["app_server_running"],
                "swarm_id": status["swarm"]["id"],
                "head": status["head"],
                "mcp_url": self.orchestrator.mcp_url,
                "dashboard_url": self.orchestrator.dashboard_url,
            }
        )

    async def handle_state(self, request: web.Request) -> web.Response:
        status = self.orchestrator.get_status()
        swarm_id = status["swarm"]["id"]
        messages = self.orchestrator.store.read_messages(swarm_id, since=0, limit=500)
        return web.json_response({**status, "messages": messages})

    async def handle_events(self, request: web.Request) -> web.StreamResponse:
        resp = web.StreamResponse(
            status=200,
            reason="OK",
            headers={
                "Content-Type": "text/event-stream",
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
            },
        )
        await resp.prepare(request)
        q = self.orchestrator.subscribe_sse()
        try:
            await resp.write(b": connected\n\n")
            while True:
                try:
                    ev_type, payload = await asyncio.wait_for(q.get(), timeout=20.0)
                    data_str = json.dumps(payload, ensure_ascii=False)
                    chunk = f"event: {ev_type}\ndata: {data_str}\n\n".encode("utf-8")
                    await resp.write(chunk)
                except asyncio.TimeoutError:
                    await resp.write(b": keepalive\n\n")
        except (asyncio.CancelledError, ConnectionResetError):
            pass
        finally:
            self.orchestrator.unsubscribe_sse(q)
        return resp

    async def handle_post(self, request: web.Request) -> web.Response:
        data = await request.json()
        sender = str(data.get("sender") or "coordinator")
        text = str(data.get("text") or "").strip()
        channel = str(data.get("channel") or "main")
        if not text:
            return web.json_response({"error": "text is required"}, status=400)
        msg = await self.orchestrator.post_message(
            sender=sender, text=text, channel=channel
        )
        return web.json_response({"message": msg})

    async def handle_kill_worker(self, request: web.Request) -> web.Response:
        name = request.match_info["name"]
        try:
            res = await self.orchestrator.kill_worker(name=name)
            return web.json_response(res)
        except Exception as exc:
            return web.json_response({"error": str(exc)}, status=400)

    async def handle_decide_approval(self, request: web.Request) -> web.Response:
        approval_id = request.match_info["id"]
        data = await request.json()
        decision = str(data.get("decision") or "decline")
        try:
            res = self.orchestrator.decide_approval(approval_id, decision)
            return web.json_response({"approval": res})
        except Exception as exc:
            return web.json_response({"error": str(exc)}, status=400)
