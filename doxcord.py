#!/usr/bin/env python3
"""doxcord - Termux edition.

Scans Discord servers for share/tracker links that leak the sender's identity.
A friendlier packaging of the logic from https://github.com/boringthegod/doxcord.

Use only on accounts and servers you are authorised to inspect.
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import json
import os
import re
import shutil
import stat
import subprocess
import sys
from contextlib import contextmanager
from datetime import datetime
from html import escape
from pathlib import Path

try:
    from rich.console import Console
    from rich.markup import escape as rich_escape
    from rich.panel import Panel
    from rich.progress import (
        BarColumn,
        Progress,
        SpinnerColumn,
        TextColumn,
        TimeElapsedColumn,
    )
    from rich.prompt import Confirm, FloatPrompt, IntPrompt, Prompt
    from rich.table import Table
except ModuleNotFoundError:  # pragma: no cover - depends on the host
    sys.stderr.write(
        "Missing dependencies. Run 'bash install.sh' (Termux) or "
        "'pip install -r requirements.txt' first.\n"
    )
    raise SystemExit(1)

try:
    import discord
except ModuleNotFoundError:  # pragma: no cover - depends on the host
    discord = None

VERSION = "1.0.0"
APP_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "doxcord"
CONFIG_PATH = APP_DIR / "config.json"
DEFAULT_LIMIT = 999
DEFAULT_DELAY = 0.0

console = Console()

SITES = {
    "instagram": {
        "label": "Instagram",
        "query": "https://www.instagram.com/ igsh",
        "regex": re.compile(r'https?://(?:www\.)?instagram\.com/[^\s<>"]+'),
    },
    "tiktok": {
        "label": "TikTok",
        "query": "https://vm.tiktok.com",
        "regex": re.compile(
            r'https?://(?:vm|vt)\.tiktok\.com/[^\s<>"]+'
            r'|https?://(?:www\.)?tiktok\.com/t/[^\s<>"]+'
        ),
    },
    "facebook": {
        "label": "Facebook",
        "query": "?mibextid=",
        "regex": re.compile(r'https?://(?:www\.)?facebook\.com/[^\s<>"]*\?mibextid=[^\s<>"]+'),
    },
    "chatgpt": {
        "label": "ChatGPT",
        "query": "https://chatgpt.com/share",
        "regex": re.compile(r'https?://chatgpt\.com/share/[a-f0-9-]+'),
    },
    "claude": {
        "label": "Claude",
        "query": "https://claude.ai/share",
        "regex": re.compile(r'https?://claude\.ai/share/[a-f0-9-]+'),
    },
    "pinterest": {
        "label": "Pinterest",
        "query": "https://pin.it",
        "regex": re.compile(r'https?://pin\.it/[A-Za-z0-9]+'),
    },
    "suno": {
        "label": "Suno",
        "query": "https://suno.com/s",
        "regex": re.compile(r'https?://suno\.com/s/[A-Za-z0-9]+'),
    },
    "telegram": {
        "label": "Telegram",
        "query": "https://t.me/joinchat",
        "regex": re.compile(r'https?://t\.me/joinchat/[A-Za-z0-9_-]+'),
    },
    "sharepoint": {
        "label": "SharePoint",
        "query": "sharepoint.com personal",
        "regex": re.compile(r'https?://[^/\s]+\.sharepoint\.com/:[a-z]:/g/personal/[^\s<>"]+'),
    },
    "substack": {
        "label": "Substack",
        "query": "substack.com note",
        "regex": re.compile(r'https?://[^\s<>"]*substack\.com/@[^/\s]+/note/[^\s<>"]+'),
    },
    "notion": {
        "label": "Notion",
        "query": ".notion.site",
        "regex": re.compile(
            r'https?://[^/\s]+\.notion\.site/[^\s<>"]+'
            r'|https?://(?:www\.)?notion\.so/[^\s<>"]+'
        ),
    },
    "gdoc": {
        "label": "Google Docs",
        "query": "docs.google.com",
        "regex": re.compile(
            r'https?://docs\.google\.com/(?:document|spreadsheets|presentation|drawings|forms)/d/[^\s<>"]+'
            r'|https?://drive\.google\.com/file/d/[^\s<>"]+'
            r'|https?://script\.google\.com/d/[^\s<>"]+'
            r'|https?://jamboard\.google\.com/d/[^\s<>"]+'
            r'|https?://google\.com/maps/d/[^\s<>"]+'
        ),
    },
    "github": {
        "label": "GitHub",
        "query": "github.com commit",
        "regex": re.compile(
            r'https?://github\.com/[^/\s]+/[^/\s]+/(?:commit|pull/\d+/commits)/[0-9a-f]{7,40}'
        ),
    },
    "gitlab": {
        "label": "GitLab",
        "query": "gitlab.com commit",
        "regex": re.compile(
            r'https?://gitlab\.com/(?:[^/\s]+/)+[^/\s]+/-/commit/[0-9a-f]{7,40}'
        ),
    },
    "linkedin": {
        "label": "LinkedIn",
        "query": "linkedin.com/in",
        "regex": re.compile(r'https?://(?:www\.)?linkedin\.com/(?:in|posts|pulse)/[A-Za-z0-9_%-]+'),
    },
    "huggingface": {
        "label": "Hugging Face",
        "query": "huggingface.co",
        "regex": re.compile(
            r'https?://huggingface\.co/[A-Za-z0-9][A-Za-z0-9._-]{0,94}(?:/[^/?#\s]+)?'
        ),
    },
}


def display_name(site: str) -> str:
    return SITES[site]["label"]


def default_outdir() -> Path:
    shared = Path.home() / "storage" / "shared"
    if shared.is_dir():
        return shared / "Download" / "doxcord"
    return Path.home() / "doxcord-results"


def default_config() -> dict:
    return {
        "token": "",
        "limit": DEFAULT_LIMIT,
        "delay": DEFAULT_DELAY,
        "sites": list(SITES),
        "outdir": str(default_outdir()),
    }


def load_config() -> dict:
    cfg = default_config()
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return cfg
    if not isinstance(data, dict):
        return cfg
    for key in cfg:
        if key in data:
            cfg[key] = data[key]
    if not isinstance(cfg["token"], str):
        cfg["token"] = ""
    if not isinstance(cfg["outdir"], str) or not cfg["outdir"].strip():
        cfg["outdir"] = str(default_outdir())
    try:
        cfg["limit"] = max(1, int(cfg["limit"]))
        cfg["delay"] = max(0.0, float(cfg["delay"]))
    except (TypeError, ValueError):
        cfg["limit"], cfg["delay"] = DEFAULT_LIMIT, DEFAULT_DELAY
    sites = (
        [site for site in cfg["sites"] if isinstance(site, str) and site in SITES]
        if isinstance(cfg["sites"], list)
        else []
    )
    cfg["sites"] = sites or list(SITES)
    return cfg


def save_config(cfg: dict) -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(APP_DIR, 0o700)
    tmp = CONFIG_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(CONFIG_PATH)


def mask_token(token: str) -> str:
    if not token:
        return "(not set)"
    if len(token) <= 12:
        return token[:2] + "*" * (len(token) - 2)
    return f"{token[:6]}...{token[-4:]}"


def parse_sites(value: str | None) -> list[str]:
    if not value or value.strip().lower() == "all":
        return list(SITES)
    chosen: list[str] = []
    for part in re.split(r"[,\s]+", value.strip().lower()):
        if not part:
            continue
        if part not in SITES:
            raise SystemExit(
                f"Unknown site '{part}'. Available: {', '.join(SITES)}"
            )
        if part not in chosen:
            chosen.append(part)
    return chosen or list(SITES)


def resolve_token(args, cfg: dict) -> str:
    token = (args.token or os.environ.get("DISCORD_TOKEN") or cfg.get("token") or "").strip()
    if token:
        return token
    if not sys.stdin.isatty():
        console.print(
            "[red]No Discord token.[/] Set DISCORD_TOKEN, pass --token, "
            "or run 'doxcord --setup'."
        )
        raise SystemExit(1)

    console.print(
        Panel(
            "Paste your Discord token below.\n\n"
            "It is stored only on this device, in:\n"
            f"[bold]{rich_escape(str(CONFIG_PATH))}[/]\n\n"
            "How to get it: see README.md (browser developer tools -> "
            "Network -> Authorization header).",
            title="Discord token",
            border_style="bright_blue",
        )
    )
    token = ask_secret()
    if not token:
        raise SystemExit(1)
    if Confirm.ask("Save this token for next time?", default=True):
        cfg["token"] = token
        save_config(cfg)
        console.print(f"Saved to [bold]{rich_escape(str(CONFIG_PATH))}[/]")
    return token


def collect_stats(results: dict) -> tuple[int, int, set[str]]:
    users = 0
    links = 0
    platforms: set[str] = set()
    for per_user in results.values():
        for sites in per_user.values():
            if not any(sites.values()):
                continue
            users += 1
            for key, urls in sites.items():
                if urls:
                    links += len(urls)
                    platforms.add(key)
    return users, links, platforms


def write_report(results: dict, out_path: Path, write_urls: bool = False) -> tuple[int, int, set[str]]:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    flat_urls: set[str] = set()

    for guild_name, per_user in results.items():
        lines.append(f"Server : {guild_name}")
        for author, sites in per_user.items():
            if not any(sites.values()):
                continue
            lines.append(f"  User : {author}")
            for key in SITES:
                if sites.get(key):
                    lines.append(f"    {display_name(key)}:")
                    for url in sorted(sites[key]):
                        lines.append(f"      {url}")
                        flat_urls.add(url)
        lines.append("")

    out_path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")

    if write_urls:
        urls_path = out_path.with_name(out_path.stem + ".urls.txt")
        urls_path.write_text(
            "\n".join(sorted(flat_urls)) + ("\n" if flat_urls else ""),
            encoding="utf-8",
        )

    return collect_stats(results)


def platform_counts(results: dict) -> dict[str, int]:
    counts: dict[str, int] = {}
    for per_user in results.values():
        for sites in per_user.values():
            for key, urls in sites.items():
                if urls:
                    counts[key] = counts.get(key, 0) + len(urls)
    return counts


HTML_CSS = """
:root{color-scheme:dark}
*{box-sizing:border-box}
body{margin:0;padding:24px 16px 48px;background:#0f1115;color:#e6e6e6;
font:16px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
.wrap{max-width:920px;margin:0 auto}
h1{font-size:1.6rem;margin:0 0 4px}
.sub{color:#9aa0aa;margin:0 0 24px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));
gap:12px;margin:0 0 18px}
.card{background:#171a21;border:1px solid #232733;border-radius:14px;padding:14px 16px}
.card b{display:block;font-size:1.5rem;line-height:1.2}
.card span{color:#9aa0aa;font-size:.85rem}
.pills{margin:0 0 24px}
.pill{display:inline-block;background:#232733;border-radius:999px;padding:2px 10px;
margin:2px 4px 2px 0;font-size:.8rem;color:#c8cdd6}
details{background:#171a21;border:1px solid #232733;border-radius:14px;
margin:12px 0;overflow:hidden}
summary{cursor:pointer;padding:14px 16px;font-weight:600;list-style:none}
summary::-webkit-details-marker{display:none}
summary:before{content:"\\25B8";display:inline-block;margin-right:8px;color:#5865f2;
transition:transform .15s}
details[open] summary:before{transform:rotate(90deg)}
.user{padding:12px 16px;border-top:1px solid #232733}
.user h3{margin:0 0 8px;font-size:1rem;color:#fff}
.site{margin:8px 0}
.site .name{color:#9aa0aa;font-size:.78rem;text-transform:uppercase;
letter-spacing:.05em;margin-bottom:2px}
a{color:#8ea1ff;word-break:break-all;text-decoration:none}
a:hover{text-decoration:underline}
.empty{color:#9aa0aa}
footer{margin-top:32px;color:#6f7683;font-size:.8rem}
"""


def write_html_report(results: dict, out_path: Path) -> Path:
    out = out_path.with_suffix(".html")
    out.parent.mkdir(parents=True, exist_ok=True)
    users, links, _ = collect_stats(results)
    counts = platform_counts(results)
    generated = datetime.now().strftime("%Y-%m-%d %H:%M")
    pills = "".join(
        f'<span class="pill">{escape(display_name(key))} &middot; {count}</span>'
        for key, count in sorted(counts.items(), key=lambda item: -item[1])
    ) or '<span class="empty">No platform matches</span>'

    sections: list[str] = []
    for index, (guild_name, per_user) in enumerate(results.items()):
        user_blocks: list[str] = []
        for author, sites in per_user.items():
            if not any(sites.values()):
                continue
            site_blocks: list[str] = []
            for key in SITES:
                urls = sites.get(key)
                if not urls:
                    continue
                link_list = "".join(
                    f'<a href="{escape(url, quote=True)}" rel="noreferrer noopener">'
                    f"{escape(url)}</a><br>"
                    for url in sorted(urls)
                )
                site_blocks.append(
                    f'<div class="site"><div class="name">{escape(display_name(key))}</div>'
                    f"{link_list}</div>"
                )
            user_blocks.append(
                f'<div class="user"><h3>{escape(author)}</h3>{"".join(site_blocks)}</div>'
            )
        if user_blocks:
            opened = " open" if index == 0 else ""
            user_word = "user" if len(user_blocks) == 1 else "users"
            sections.append(
                f"<details{opened}><summary>{escape(guild_name)} "
                f'<span class="pill">{len(user_blocks)} {user_word}</span></summary>'
                f'{"".join(user_blocks)}</details>'
            )

    if not sections:
        sections.append('<p class="empty">No links found. Try a higher --limit or more sites.</p>')

    page = (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        f"<title>doxcord report</title><style>{HTML_CSS}</style></head><body><div class='wrap'>"
        "<h1>doxcord report</h1>"
        f"<p class='sub'>Generated {escape(generated)} &middot; "
        f"{len(results)} servers scanned</p>"
        "<div class='cards'>"
        f"<div class='card'><b>{users}</b><span>user entries</span></div>"
        f"<div class='card'><b>{links}</b><span>links</span></div>"
        f"<div class='card'><b>{len(counts)}</b><span>platforms</span></div>"
        f"<div class='card'><b>{len(results)}</b><span>servers</span></div>"
        "</div>"
        f"<div class='pills'>{pills}</div>"
        f"{''.join(sections)}"
        "<footer>Generated by doxcord (Termux edition), based on "
        "boringthegod/doxcord. For authorised security research only. "
        "Do not use this data to harass or expose people.</footer>"
        "</div></body></html>"
    )
    out.write_text(page, encoding="utf-8")
    return out


def guild_table(guilds) -> Table:
    table = Table(title="Your servers", header_style="bold", title_style="bold")
    table.add_column("#", justify="right", style="dim")
    table.add_column("Server")
    table.add_column("ID", style="dim")
    for index, guild in enumerate(guilds, 1):
        table.add_row(str(index), rich_escape(guild.name), str(guild.id))
    return table


@contextmanager
def wake_lock():
    if not shutil.which("termux-wake-lock"):
        yield
        return
    subprocess.run(
        ["termux-wake-lock"],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        yield
    finally:
        subprocess.run(
            ["termux-wake-unlock"],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )


def open_result(path: Path) -> None:
    if shutil.which("termux-open"):
        subprocess.run(["termux-open", str(path)], check=False)
    elif sys.platform == "darwin":
        subprocess.run(["open", str(path)], check=False)
    elif shutil.which("xdg-open"):
        subprocess.run(["xdg-open", str(path)], check=False)


if discord is not None:

    class DoxcordClient(discord.Client):
        def __init__(self, action):
            super().__init__()
            self.action = action
            self.exit_code = 0

        async def on_ready(self) -> None:
            try:
                await self.action(self)
            except KeyboardInterrupt:
                pass
            except Exception as exc:  # noqa: BLE001 - report and exit cleanly
                console.print(f"[red]Error:[/] {exc}")
                self.exit_code = 1
            finally:
                await self.close()

else:  # pragma: no cover - only reached without discord.py-self installed
    DoxcordClient = None


async def scan_guilds(client, guilds, sites: list[str], limit: int, delay: float) -> dict:
    results: dict[str, dict] = {}
    total = max(1, len(guilds) * len(sites))

    with Progress(
        SpinnerColumn(),
        TextColumn("{task.description}"),
        BarColumn(),
        TextColumn("{task.completed}/{task.total}"),
        TimeElapsedColumn(),
        console=console,
    ) as progress:
        task = progress.add_task("Preparing", total=total)
        for guild in guilds:
            per_user: dict[str, dict[str, set[str]]] = {}
            for key in sites:
                meta = SITES[key]
                progress.update(
                    task,
                    description=f"[cyan]{rich_escape(guild.name)}[/] -> {meta['label']}",
                )
                try:
                    async for msg in guild.search(meta["query"], limit=limit):
                        author = str(msg.author)
                        bucket = per_user.setdefault(author, {site: set() for site in sites})
                        for url in meta["regex"].findall(msg.content or ""):
                            bucket[key].add(url)
                except AttributeError as exc:
                    raise RuntimeError(
                        "This discord.py-self version has no guild.search(). "
                        "Install 2.1.0+ with 'bash install.sh'."
                    ) from exc
                except discord.Forbidden:
                    console.print(
                        f"[yellow]No permission[/] to search {rich_escape(guild.name)} "
                        f"({meta['label']})"
                    )
                except discord.HTTPException as exc:
                    console.print(
                        f"[yellow]Discord API error[/] on {rich_escape(guild.name)} "
                        f"({meta['label']}): {rich_escape(str(exc))}"
                    )
                except Exception as exc:  # noqa: BLE001 - one site must not kill the scan
                    console.print(
                        f"[yellow]Error[/] on {rich_escape(guild.name)} "
                        f"({meta['label']}): {rich_escape(str(exc))}"
                    )
                finally:
                    progress.advance(task)
                if delay:
                    await asyncio.sleep(delay)
            results[guild.name] = per_user
    return results


def scan_settings(cfg: dict, args) -> dict:
    return {
        "limit": args.limit if getattr(args, "limit", None) is not None else int(cfg["limit"]),
        "delay": args.delay if getattr(args, "delay", None) is not None else float(cfg["delay"]),
        "sites": parse_sites(args.sites) if getattr(args, "sites", None) else list(cfg["sites"]),
        "outdir": Path(os.path.expanduser(cfg["outdir"])),
        "outfile": getattr(args, "outfile", None),
        "urls": bool(getattr(args, "urls", False)),
        "html": not bool(getattr(args, "no_html", False)),
    }


def ask_secret(prompt: str = "Token: ") -> str:
    try:
        return getpass.getpass(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        console.print("\n[dim]Cancelled.[/]")
        raise SystemExit(1) from None


async def do_scan(client, guilds, settings: dict) -> None:
    if not guilds:
        console.print("[yellow]No servers to scan.[/]")
        return
    sites = settings["sites"]
    console.print(
        f"[bold]Scanning[/] {len(guilds)} server(s) with {len(sites)} site(s) "
        f"(limit={settings['limit']}, delay={settings['delay']}s)"
    )
    with wake_lock():
        results = await scan_guilds(client, guilds, sites, settings["limit"], settings["delay"])

    if settings["outfile"]:
        path = Path(os.path.expanduser(settings["outfile"]))
    else:
        path = settings["outdir"] / f"scan_{datetime.now():%Y%m%d_%H%M%S}.txt"

    stats = write_report(results, path, write_urls=settings["urls"])
    html_path = write_html_report(results, path) if settings["html"] else None
    print_summary(stats, path, settings["urls"], html_path, platform_counts(results))
    target = html_path or path
    if sys.stdin.isatty() and Confirm.ask("Open the report now?", default=False):
        open_result(target)


def print_summary(
    stats: tuple[int, int, set[str]],
    out_path: Path,
    urls: bool,
    html_path: Path | None = None,
    counts: dict[str, int] | None = None,
) -> None:
    users, links, platforms = stats
    names = ", ".join(display_name(site) for site in SITES if site in platforms) or "none"
    user_word = "user entry" if users == 1 else "user entries"
    link_word = "link" if links == 1 else "links"
    console.print(
        f"\n:tada: [bold]{users}[/] {user_word}, [bold]{links}[/] {link_word} "
        f"from: [bold]{names}[/]"
    )
    if counts:
        table = Table(title="Links per platform", show_header=True)
        table.add_column("Platform")
        table.add_column("Links", justify="right")
        for key, count in sorted(counts.items(), key=lambda item: (-item[1], item[0])):
            table.add_row(display_name(key), str(count))
        console.print(table)
    console.print(f"Text report: [bold]{rich_escape(str(out_path))}[/]")
    if html_path:
        console.print(f"HTML report: [bold]{rich_escape(str(html_path))}[/]")
    if urls:
        urls_path = out_path.with_name(out_path.stem + ".urls.txt")
        console.print(f"Flat URL list: [bold]{rich_escape(str(urls_path))}[/]")


def run_client(action, token: str) -> int:
    if DoxcordClient is None:
        console.print(
            "[red]discord.py-self is not installed.[/] Run 'bash install.sh' "
            "or 'pip install -r requirements.txt'."
        )
        return 1
    client = DoxcordClient(action)
    try:
        client.run(token, reconnect=False)
    except discord.LoginFailure:
        console.print(
            "[red]Login failed.[/] The token is invalid or expired. "
            "Run 'doxcord --setup' and paste a fresh one."
        )
        return 1
    except KeyboardInterrupt:
        console.print("\n[dim]Interrupted.[/]")
        return 130
    return client.exit_code


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="doxcord",
        description=(
            "doxcord (Termux edition): dump share/tracker links that leak "
            "identities from one or all of your Discord servers."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Run without arguments for the interactive menu.\n"
            "Examples:\n"
            "  doxcord                          interactive menu\n"
            "  doxcord -ls                      list servers\n"
            "  doxcord -ls --pick               pick a server and scan it\n"
            "  doxcord -gid 123456789012345678  scan one server\n"
            "  doxcord -all --limit 200         scan everything\n"
            "  doxcord --setup                  save your token\n"
        ),
    )
    parser.add_argument("--version", action="version", version=f"doxcord {VERSION}")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("-ls", "--list-servers", action="store_true", help="List your servers and their IDs")
    group.add_argument("-gid", "--guild-id", type=int, help="Server ID to scan")
    group.add_argument("-all", "--all", action="store_true", help="Scan all servers you are in")
    parser.add_argument("-outfile", "--outfile", help="Report path (default: timestamped file in the output folder)")
    parser.add_argument("--limit", type=int, help=f"Messages per search query (default: {DEFAULT_LIMIT})")
    parser.add_argument("--delay", type=float, help="Seconds to wait between search queries (default: 0)")
    parser.add_argument("--sites", help="Comma-separated sites to scan, or 'all' (default: all)")
    parser.add_argument("--token", help="Discord token (or DISCORD_TOKEN env / saved config)")
    parser.add_argument("--urls", action="store_true", help="Also write a flat .urls.txt list for sharetrace")
    parser.add_argument("--no-html", action="store_true", help="Do not write the easy-to-read HTML report")
    parser.add_argument("--setup", action="store_true", help="Save token and settings, then exit")
    parser.add_argument("--doctor", action="store_true", help="Check that everything is installed correctly")
    parser.add_argument("--pick", action="store_true", help="With --list-servers, choose a server to scan")
    return parser


def setup_wizard(cfg: dict) -> None:
    console.print(
        Panel(
            "This wizard stores your Discord token locally.\n"
            "Never share the token: it grants full access to your account.",
            title="doxcord setup",
            border_style="bright_blue",
        )
    )
    token = ask_secret("Token (leave empty to keep current): ")
    if token:
        cfg["token"] = token
    cfg["limit"] = max(1, IntPrompt.ask("Messages per search query", default=int(cfg["limit"])))
    cfg["delay"] = max(0.0, FloatPrompt.ask("Delay between queries (seconds)", default=float(cfg["delay"])))
    save_config(cfg)
    console.print(f"Saved to [bold]{rich_escape(str(CONFIG_PATH))}[/]")


def choose_sites(cfg: dict) -> None:
    keys = list(SITES)
    console.print("\n[bold]Sites[/]")
    for index, key in enumerate(keys, 1):
        state = "[green]on[/]" if key in cfg["sites"] else "[dim]off[/]"
        console.print(f"  {index:2}. {display_name(key)} ({state})")
    raw = Prompt.ask(
        "Numbers or names, comma separated, or 'all'",
        default="all",
    )
    if raw.strip().lower() == "all":
        cfg["sites"] = list(SITES)
        return
    chosen: list[str] = []
    for part in re.split(r"[,\s]+", raw.strip()):
        if not part:
            continue
        key = keys[int(part) - 1] if part.isdigit() and 1 <= int(part) <= len(keys) else part.lower()
        if key not in SITES:
            console.print(f"[red]Unknown site:[/] {part}")
            continue
        if key not in chosen:
            chosen.append(key)
    if chosen:
        cfg["sites"] = chosen


def reports_menu(cfg: dict) -> None:
    outdir = Path(os.path.expanduser(cfg["outdir"]))
    candidates = []
    if outdir.is_dir():
        candidates = [
            path
            for path in outdir.iterdir()
            if path.is_file()
            and path.name.startswith("scan_")
            and path.suffix in (".html", ".txt")
            and not path.name.endswith(".urls.txt")
        ]
    html_stems = {path.stem for path in candidates if path.suffix == ".html"}
    files = [path for path in candidates if not (path.suffix == ".txt" and path.stem in html_stems)]
    files.sort(key=lambda path: path.stat().st_mtime, reverse=True)
    files = files[:10]

    if not files:
        console.print(f"[yellow]No reports yet in {rich_escape(str(outdir))}.[/]")
        console.print("Run a scan first (menu option 2 or 3).")
        return

    table = Table(title="Recent reports", header_style="bold")
    table.add_column("#", justify="right", style="dim")
    table.add_column("Report")
    table.add_column("Size", justify="right", style="dim")
    table.add_column("Modified", style="dim")
    for index, path in enumerate(files, 1):
        modified = datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
        table.add_row(str(index), rich_escape(path.name), f"{path.stat().st_size // 1024} KB", modified)
    console.print(table)

    index = IntPrompt.ask("Open which report", choices=[str(number) for number in range(1, len(files) + 1)])
    open_result(files[index - 1])


def doctor(cfg: dict) -> int:
    rows: list[tuple[str, bool, str]] = []
    all_ok = True

    def add(name: str, good: bool, detail: str) -> None:
        nonlocal all_ok
        all_ok = all_ok and good
        rows.append((name, good, detail))

    python_version = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    add("Python", sys.version_info >= (3, 13), f"{python_version} (3.13+ needed)")
    add("rich", True, "installed")
    add(
        "discord.py-self",
        DoxcordClient is not None,
        "installed" if DoxcordClient is not None else "missing: run install.sh",
    )
    token = (cfg.get("token") or os.environ.get("DISCORD_TOKEN") or "").strip()
    add("Discord token", bool(token), mask_token(token) if token else "not set: run doxcord --setup")

    if CONFIG_PATH.exists():
        mode = stat.S_IMODE(CONFIG_PATH.stat().st_mode)
        add("Config permissions", mode == 0o600, f"{oct(mode)} ({rich_escape(str(CONFIG_PATH))})")
    else:
        add("Config permissions", True, "config not created yet")

    outdir = Path(os.path.expanduser(cfg["outdir"]))
    try:
        outdir.mkdir(parents=True, exist_ok=True)
        probe = outdir / ".doxcord-write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        add("Output folder", True, rich_escape(str(outdir)))
    except OSError as exc:
        add("Output folder", False, f"{rich_escape(str(outdir))}: {rich_escape(str(exc))}")

    add(
        "Wake lock",
        True,
        "termux-wake-lock available"
        if shutil.which("termux-wake-lock")
        else "not on Termux (optional)",
    )
    add(
        "Open files",
        True,
        "termux-open available"
        if shutil.which("termux-open")
        else "not on Termux (optional)",
    )

    table = Table(title="doxcord doctor", header_style="bold")
    table.add_column("Check")
    table.add_column("Status", justify="center")
    table.add_column("Detail", style="dim")
    for name, good, detail in rows:
        table.add_row(name, "[green]OK[/]" if good else "[red]FAIL[/]", detail)
    console.print(table)

    if all_ok:
        console.print("[green]Everything looks good.[/]")
    else:
        console.print("[yellow]Fix the FAIL items above, then try again.[/]")
    return 0 if all_ok else 1


def settings_menu(cfg: dict) -> None:
    while True:
        table = Table(title="Settings", show_header=False)
        table.add_column("Key", style="dim")
        table.add_column("Value")
        table.add_row("1  Token", mask_token(cfg["token"]))
        table.add_row("2  Limit", str(cfg["limit"]))
        table.add_row("3  Delay", f"{cfg['delay']} s")
        table.add_row("4  Sites", f"{len(cfg['sites'])}/{len(SITES)} enabled")
        table.add_row("5  Output folder", rich_escape(str(cfg["outdir"])))
        table.add_row("0  Back", f"config: {rich_escape(str(CONFIG_PATH))}")
        console.print(table)

        choice = Prompt.ask("Change", choices=["1", "2", "3", "4", "5", "0"], default="0")
        if choice == "0":
            save_config(cfg)
            console.print("[green]Settings saved.[/]")
            return
        if choice == "1":
            token = ask_secret("New token: ")
            if token:
                cfg["token"] = token
        elif choice == "2":
            cfg["limit"] = max(1, IntPrompt.ask("Limit", default=int(cfg["limit"])))
        elif choice == "3":
            cfg["delay"] = max(0.0, FloatPrompt.ask("Delay in seconds", default=float(cfg["delay"])))
        elif choice == "4":
            choose_sites(cfg)
        elif choice == "5":
            cfg["outdir"] = os.path.expanduser(
                Prompt.ask("Output folder", default=str(cfg["outdir"]))
            )


def interactive_menu(cfg: dict, args) -> None:
    while True:
        settings = scan_settings(cfg, args)
        console.print()
        console.print(
            Panel.fit(
                "[bold]doxcord[/] [dim]Termux edition[/]\n"
                "[dim]based on boringthegod/doxcord[/]",
                border_style="bright_blue",
            )
        )
        console.print(
            "  [bold]1[/]  Show my servers\n"
            "  [bold]2[/]  Scan one server\n"
            "  [bold]3[/]  Scan all servers\n"
            "  [bold]4[/]  Open a report\n"
            "  [bold]5[/]  Settings\n"
            "  [bold]6[/]  Quit"
        )
        choice = Prompt.ask("Choose", choices=["1", "2", "3", "4", "5", "6"], default="2")

        if choice == "4":
            reports_menu(cfg)
            continue
        if choice == "5":
            settings_menu(cfg)
            continue
        if choice == "6":
            return
        if DoxcordClient is None:
            console.print(
                "[red]discord.py-self is not installed.[/] Run 'bash install.sh' first."
            )
            continue

        try:
            token = resolve_token(args, cfg)
        except SystemExit:
            continue

        if choice == "1":
            async def list_action(client):
                guilds = sorted(client.guilds, key=lambda guild: guild.name.casefold())
                console.print(guild_table(guilds))
                console.print(f"[dim]{len(guilds)} servers[/]")

            run_client(list_action, token)
            continue

        if choice == "2":
            async def pick_action(client):
                guilds = sorted(client.guilds, key=lambda guild: guild.name.casefold())
                if not guilds:
                    console.print("[yellow]No servers found.[/]")
                    return
                console.print(guild_table(guilds))
                index = IntPrompt.ask(
                    "Server number",
                    choices=[str(number) for number in range(1, len(guilds) + 1)],
                )
                await do_scan(client, [guilds[index - 1]], settings)

            run_client(pick_action, token)
            continue

        async def all_action(client):
            await do_scan(client, list(client.guilds), settings)

        run_client(all_action, token)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    cfg = load_config()

    if args.pick and not args.list_servers:
        parser.error("--pick requires --list-servers")

    if args.doctor:
        return doctor(cfg)

    if args.setup:
        setup_wizard(cfg)
        return 0

    if not any((args.list_servers, args.guild_id, args.all)):
        if sys.stdin.isatty():
            if not (args.token or os.environ.get("DISCORD_TOKEN") or cfg.get("token")):
                console.print(
                    Panel(
                        "Welcome! Let's save your Discord token first.\n\n"
                        "You only need to do this once.",
                        title="First run",
                        border_style="bright_blue",
                    )
                )
                setup_wizard(cfg)
            interactive_menu(cfg, args)
            return 0
        build_parser().print_help()
        return 2

    if DoxcordClient is None:
        console.print(
            "[red]discord.py-self is not installed.[/] Run 'bash install.sh' "
            "or 'pip install -r requirements.txt'."
        )
        return 1

    token = resolve_token(args, cfg)
    settings = scan_settings(cfg, args)

    if args.list_servers:
        async def list_action(client):
            guilds = sorted(client.guilds, key=lambda guild: guild.name.casefold())
            console.print(guild_table(guilds))
            console.print(f"[dim]{len(guilds)} servers[/]")
            if args.pick and guilds:
                index = IntPrompt.ask(
                    "Server number to scan",
                    choices=[str(number) for number in range(1, len(guilds) + 1)],
                )
                await do_scan(client, [guilds[index - 1]], settings)

        return run_client(list_action, token)

    if args.all:
        async def all_action(client):
            await do_scan(client, list(client.guilds), settings)

        return run_client(all_action, token)

    async def guild_action(client):
        guild = client.get_guild(args.guild_id)
        if guild is None:
            console.print(
                f"[red]Server {args.guild_id} not found.[/] "
                "Use 'doxcord -ls' to see the IDs you can access."
            )
            return
        await do_scan(client, [guild], settings)

    return run_client(guild_action, token)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        console.print("\n[dim]Bye.[/]")
        sys.exit(130)
