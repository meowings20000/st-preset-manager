#!/usr/bin/env python3
"""SillyTavern OpenAI preset manager. Local-only. Can archive or delete."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

DEFAULT_ROOT = Path(r"C:\bed\SillyTavern")
LIVE_DIRNAME = "OpenAI Settings"
ARCHIVE_DIRNAME = "OpenAI Settings-archive"
HOST = "127.0.0.1"
PORT = 8765

ROOT: Path = DEFAULT_ROOT


def live_dir() -> Path:
    return ROOT / "data" / "default-user" / LIVE_DIRNAME


def archive_dir() -> Path:
    return ROOT / "data" / "default-user" / ARCHIVE_DIRNAME


def settings_path() -> Path:
    return ROOT / "data" / "default-user" / "settings.json"


def active_preset_name() -> str | None:
    p = settings_path()
    if not p.is_file():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    name = (data.get("oai_settings") or {}).get("preset_settings_openai")
    if not name:
        return None
    name = str(name)
    return name if name.endswith(".json") else name + ".json"


def list_presets(folder: Path) -> list[dict]:
    if not folder.is_dir():
        return []
    rows = []
    for f in folder.glob("*.json"):
        st = f.stat()
        rows.append(
            {
                "name": f.name,
                "bytes": st.st_size,
                "mtime": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M"),
            }
        )
    rows.sort(key=lambda r: -r["bytes"])
    return rows


def fmt_mb(n: int) -> str:
    return f"{n / 1048576:.2f} MB"


def safe_name(name: str) -> str:
    name = Path(name).name
    if not name.endswith(".json") or name in {".", ".."} or "/" in name or "\\" in name:
        raise ValueError("invalid name")
    return name


def snapshot() -> dict:
    live = list_presets(live_dir())
    archived = list_presets(archive_dir())
    active = active_preset_name()
    return {
        "root": str(ROOT),
        "active": active,
        "live": live,
        "archived": archived,
        "live_total": sum(x["bytes"] for x in live),
        "archive_total": sum(x["bytes"] for x in archived),
        "ok": live_dir().is_dir(),
    }


HTML = r"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>ST 預設管理</title>
<style>
:root { color-scheme: dark; }
body { font-family: ui-sans-serif, system-ui, sans-serif; margin: 24px; background: #111; color: #eee; }
h1 { font-size: 1.2rem; }
.meta { color: #9aa; margin-bottom: 16px; }
table { border-collapse: collapse; width: 100%; margin: 12px 0 24px; }
th, td { text-align: left; padding: 8px 10px; border-bottom: 1px solid #333; }
th { color: #9aa; font-weight: 600; }
.mb { font-variant-numeric: tabular-nums; }
.active { color: #8fd98f; }
.row-actions form { display: inline; }
button { background: #2a2a2a; color: #eee; border: 1px solid #555; padding: 4px 10px; border-radius: 6px; cursor: pointer; }
button.danger { border-color: #a44; color: #faa; }
button:hover { background: #3a3a3a; }
.note { color: #c96; font-size: 0.9rem; }
</style>
</head>
<body>
<h1>SillyTavern OpenAI 預設</h1>
<div class="meta">根目錄：__ROOT__<br>
使用中：<span class="active">__ACTIVE__</span><br>
現用合計 __LIVE_TOTAL__（__LIVE_N__ 個）／封存合計 __ARCH_TOTAL__（__ARCH_N__ 個）</div>
<p class="note">刪除不可復原。封存會搬到 OpenAI Settings-archive，可還原。改完請重啟酒館。</p>
__ERR__
<h2>現用</h2>
<table>
<tr><th>檔名</th><th>大小</th><th>修改</th><th></th></tr>
__LIVE_ROWS__
</table>
<h2>封存</h2>
<table>
<tr><th>檔名</th><th>大小</th><th>修改</th><th></th></tr>
__ARCH_ROWS__
</table>
</body></html>
"""


def rows_html(items: list[dict], active: str | None, kind: str) -> str:
    if not items:
        return '<tr><td colspan="4">（空）</td></tr>'
    out = []
    for it in items:
        name = it["name"]
        is_active = name == active
        label = f'{name} <span class="active">使用中</span>' if is_active else name
        actions = []
        if kind == "live":
            if not is_active:
                actions.append(
                    f'<form method="post" action="/archive"><input type="hidden" name="name" value="{name}"/>'
                    f'<button type="submit">封存</button></form>'
                )
                actions.append(
                    f'<form method="post" action="/delete" onsubmit="return confirm(\'刪掉 {name}？不可復原\')">'
                    f'<input type="hidden" name="name" value="{name}"/>'
                    f'<button class="danger" type="submit">刪除</button></form>'
                )
        else:
            actions.append(
                f'<form method="post" action="/restore"><input type="hidden" name="name" value="{name}"/>'
                f'<button type="submit">還原</button></form>'
            )
            actions.append(
                f'<form method="post" action="/delete-archive" onsubmit="return confirm(\'刪掉封存 {name}？不可復原\')">'
                f'<input type="hidden" name="name" value="{name}"/>'
                f'<button class="danger" type="submit">刪除</button></form>'
            )
        out.append(
            f'<tr><td>{label}</td><td class="mb">{fmt_mb(it["bytes"])}</td>'
            f'<td>{it["mtime"]}</td><td class="row-actions">{" ".join(actions)}</td></tr>'
        )
    return "\n".join(out)


def page(err: str = "") -> bytes:
    snap = snapshot()
    html = HTML
    html = html.replace("__ROOT__", snap["root"])
    html = html.replace("__ACTIVE__", snap["active"] or "（讀不到 settings.json）")
    html = html.replace("__LIVE_TOTAL__", fmt_mb(snap["live_total"]))
    html = html.replace("__ARCH_TOTAL__", fmt_mb(snap["archive_total"]))
    html = html.replace("__LIVE_N__", str(len(snap["live"])))
    html = html.replace("__ARCH_N__", str(len(snap["archived"])))
    html = html.replace("__LIVE_ROWS__", rows_html(snap["live"], snap["active"], "live"))
    html = html.replace("__ARCH_ROWS__", rows_html(snap["archived"], snap["active"], "arch"))
    html = html.replace("__ERR__", f'<p class="note">{err}</p>' if err else "")
    return html.encode("utf-8")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def send_html(self, body: bytes, code: int = 200):
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def redirect(self, loc="/"):
        self.send_response(303)
        self.send_header("Location", loc)
        self.end_headers()

    def do_GET(self):
        if urlparse(self.path).path != "/":
            self.send_html(b"not found", 404)
            return
        if not snapshot()["ok"]:
            self.send_html(page("找不到 OpenAI Settings 目錄，檢查 --root"))
            return
        self.send_html(page())

    def read_name(self) -> str:
        length = int(self.headers.get("Content-Length") or "0")
        raw = self.rfile.read(length).decode("utf-8")
        name = (parse_qs(raw).get("name") or [""])[0]
        return safe_name(name)

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            name = self.read_name()
        except ValueError:
            self.send_html(page("檔名不合法"), 400)
            return
        active = active_preset_name()
        src_live = live_dir() / name
        src_arch = archive_dir() / name
        try:
            if path == "/archive":
                if name == active:
                    raise RuntimeError("使用中的預設不能封存")
                if not src_live.is_file():
                    raise RuntimeError("檔案不在現用目錄")
                archive_dir().mkdir(parents=True, exist_ok=True)
                shutil.move(str(src_live), str(archive_dir() / name))
            elif path == "/restore":
                if not src_arch.is_file():
                    raise RuntimeError("檔案不在封存目錄")
                live_dir().mkdir(parents=True, exist_ok=True)
                shutil.move(str(src_arch), str(live_dir() / name))
            elif path == "/delete":
                if name == active:
                    raise RuntimeError("使用中的預設不能刪")
                if not src_live.is_file():
                    raise RuntimeError("檔案不在現用目錄")
                src_live.unlink()
            elif path == "/delete-archive":
                if not src_arch.is_file():
                    raise RuntimeError("檔案不在封存目錄")
                src_arch.unlink()
            else:
                self.send_html(b"not found", 404)
                return
        except RuntimeError as e:
            self.send_html(page(str(e)), 400)
            return
        self.redirect("/")


def main():
    global ROOT
    ap = argparse.ArgumentParser(description="SillyTavern OpenAI preset manager")
    ap.add_argument("--root", default=os.environ.get("ST_ROOT", str(DEFAULT_ROOT)))
    ap.add_argument("--port", type=int, default=PORT)
    args = ap.parse_args()
    ROOT = Path(args.root).expanduser().resolve()
    httpd = ThreadingHTTPServer((HOST, args.port), Handler)
    print(f"ST root: {ROOT}")
    print(f"Open http://{HOST}:{args.port}/")
    httpd.serve_forever()


if __name__ == "__main__":
    main()
