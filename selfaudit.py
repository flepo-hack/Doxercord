#!/usr/bin/env python3
"""selfaudit - audit your own data export for identifying information.

This tool only reads files you hand it (for example a Discord data package or
a Google Takeout archive). It never logs in, never searches the network and
never accepts a username, so it cannot be used to look up other people.

Workflow: export your own data, run selfaudit on it, fix what it finds, then
delete the report.
"""

from __future__ import annotations

import argparse
import io
import re
import shutil
import subprocess
import sys
import zipfile
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from html import escape
from pathlib import Path

VERSION = "1.4.0"

# Share links that carry a token identifying the account that created them.
IDENTITY_LINKS: dict[str, tuple[str, re.Pattern[str]]] = {
    "instagram": (
        "Instagram",
        re.compile(r'https?://(?:www\.)?instagram\.com/[^\s<>"]+'),
    ),
    "tiktok": (
        "TikTok",
        re.compile(
            r'https?://(?:vm|vt)\.tiktok\.com/[^\s<>"]+'
            r'|https?://(?:www\.)?tiktok\.com/t/[^\s<>"]+'
        ),
    ),
    "facebook": (
        "Facebook",
        re.compile(r'https?://(?:www\.)?facebook\.com/[^\s<>"]*\?mibextid=[^\s<>"]+'),
    ),
    "chatgpt": (
        "ChatGPT share",
        re.compile(r'https?://chatgpt\.com/share/[a-f0-9-]+'),
    ),
    "claude": (
        "Claude share",
        re.compile(r'https?://claude\.ai/share/[a-f0-9-]+'),
    ),
    "pinterest": (
        "Pinterest",
        re.compile(r'https?://pin\.it/[A-Za-z0-9]+'),
    ),
    "suno": (
        "Suno",
        re.compile(r'https?://suno\.com/s/[A-Za-z0-9]+'),
    ),
    "telegram": (
        "Telegram invite",
        re.compile(r'https?://t\.me/joinchat/[A-Za-z0-9_-]+'),
    ),
    "sharepoint": (
        "SharePoint personal",
        re.compile(r'https?://[^/\s]+\.sharepoint\.com/:[a-z]:/g/personal/[^\s<>"]+'),
    ),
    "substack": (
        "Substack note",
        re.compile(r'https?://[^\s<>"]*substack\.com/@[^/\s]+/note/[^\s<>"]+'),
    ),
    "notion": (
        "Notion",
        re.compile(
            r'https?://[^/\s]+\.notion\.site/[^\s<>"]+'
            r'|https?://(?:www\.)?notion\.so/[^\s<>"]+'
        ),
    ),
    "gdoc": (
        "Google Docs/Drive",
        re.compile(
            r'https?://docs\.google\.com/(?:document|spreadsheets|presentation|drawings|forms)/d/[^\s<>"]+'
            r'|https?://drive\.google\.com/file/d/[^\s<>"]+'
            r'|https?://script\.google\.com/d/[^\s<>"]+'
            r'|https?://jamboard\.google\.com/d/[^\s<>"]+'
            r'|https?://google\.com/maps/d/[^\s<>"]+'
        ),
    ),
    "github": (
        "GitHub commit",
        re.compile(
            r'https?://github\.com/[^/\s]+/[^/\s]+/(?:commit|pull/\d+/commits)/[0-9a-f]{7,40}'
        ),
    ),
    "gitlab": (
        "GitLab commit",
        re.compile(r'https?://gitlab\.com/(?:[^/\s]+/)+[^/\s]+/-/commit/[0-9a-f]{7,40}'),
    ),
    "linkedin": (
        "LinkedIn",
        re.compile(r'https?://(?:www\.)?linkedin\.com/(?:in|posts|pulse)/[A-Za-z0-9_%-]+'),
    ),
    "huggingface": (
        "Hugging Face",
        re.compile(r'https?://huggingface\.co/[A-Za-z0-9][A-Za-z0-9._-]{0,94}(?:/[^/?#\s]+)?'),
    ),
}

PROFILE_LINKS: dict[str, tuple[str, re.Pattern[str]]] = {
    "instagram": (
        "Instagram-profiili",
        re.compile(r'https?://(?:www\.)?instagram\.com/(?!p/|reel/|reels/|stories/|tv/|explore/)[A-Za-z0-9_.]+'),
    ),
    "tiktok": (
        "TikTok-profiili",
        re.compile(r'https?://(?:www\.)?tiktok\.com/@[A-Za-z0-9_.]+'),
    ),
    "x": (
        "X/Twitter-profiili",
        re.compile(r'https?://(?:www\.)?(?:x|twitter)\.com/(?!i/|home|search|intent/)[A-Za-z0-9_]{1,15}'),
    ),
    "github": (
        "GitHub-profiili",
        re.compile(r'https?://(?:www\.)?github\.com/[A-Za-z0-9-]+'),
    ),
    "gitlab": (
        "GitLab-profiili",
        re.compile(r'https?://gitlab\.com/[A-Za-z0-9_-]+'),
    ),
    "reddit": (
        "Reddit-profiili",
        re.compile(r'https?://(?:www\.)?reddit\.com/user/[A-Za-z0-9_-]+'),
    ),
    "youtube": (
        "YouTube-kanava",
        re.compile(r'https?://(?:www\.)?youtube\.com/@[A-Za-z0-9_.-]+'),
    ),
    "twitch": (
        "Twitch-profiili",
        re.compile(r'https?://(?:www\.)?twitch\.tv/[A-Za-z0-9_]+'),
    ),
    "steam": (
        "Steam-profiili",
        re.compile(r'https?://steamcommunity\.com/(?:id|profiles)/[A-Za-z0-9_/-]+'),
    ),
    "telegram": (
        "Telegram-profiili",
        re.compile(r'https?://t\.me/(?!joinchat/)[A-Za-z0-9_]{4,32}'),
    ),
    "snapchat": (
        "Snapchat-profiili",
        re.compile(r'https?://(?:www\.)?snapchat\.com/add/[A-Za-z0-9_.-]+'),
    ),
    "linkedin": (
        "LinkedIn-profiili",
        re.compile(r'https?://(?:www\.)?linkedin\.com/in/[A-Za-z0-9_%-]+'),
    ),
    "discord": (
        "Discord-käyttäjä",
        re.compile(r'https?://discord\.com/users/\d+'),
    ),
}

HANDLE = re.compile(r"(?<![\w.@])@[A-Za-z0-9_]{2,32}(?![\w])")
NAME_HINT = re.compile(
    r"(?i:\bnimeni on|\bmy name is)\s+([A-ZÄÖÅ][a-zäöå]{1,}(?:\s+[A-ZÄÖÅ][a-zäöå]{1,})*)"
    r"|(?i:\bolen|\bI am|\bI'm)\s+([A-ZÄÖÅ][a-zäöå]{1,}\s+[A-ZÄÖÅ][a-zäöå]{1,})"
)
BIRTHDAY_HINT = re.compile(
    r"\b(?:syntymäpäivä|syntymäaika|syntynyt|birthday|born|date of birth|dob)\b",
    re.IGNORECASE,
)
LOCATION_HINT = re.compile(
    r"\b(?:asun|asuu|asumme|kotikaupunki|kotikaupungissani|I live in|living in|live in|moved to|muutin)\b",
    re.IGNORECASE,
)
WORK_HINT = re.compile(
    r"\b(?:työskentelen|töissä|opiskelen|koulussa|yliopistossa|ammattikorkeakoulussa|work at|I work|study at|university|college)\b",
    re.IGNORECASE,
)
CRYPTO_BTC = re.compile(r"\b(?:bc1[a-zA-HJ-NP-Z0-9]{25,62}|[13][a-km-zA-HJ-NP-Z1-9]{25,34})\b")
CRYPTO_ETH = re.compile(r"\b0x[a-fA-F0-9]{40}\b")

USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,32}$")
USERNAME_ADVICE = (
    "Avaa profiili kirjautumatta ja katso, mitä kuka tahansa näkee. "
    "Tarkista bio, kuvat, linkit ja merkinnät."
)
USERNAME_PLATFORMS: list[tuple[str, str]] = [
    ("Instagram", "https://www.instagram.com/{u}/"),
    ("TikTok", "https://www.tiktok.com/@{u}"),
    ("X/Twitter", "https://x.com/{u}"),
    ("GitHub", "https://github.com/{u}"),
    ("GitLab", "https://gitlab.com/{u}"),
    ("Reddit", "https://www.reddit.com/user/{u}"),
    ("YouTube", "https://www.youtube.com/@{u}"),
    ("Twitch", "https://www.twitch.tv/{u}"),
    ("Steam", "https://steamcommunity.com/id/{u}"),
    ("Telegram", "https://t.me/{u}"),
    ("Snapchat", "https://www.snapchat.com/add/{u}"),
    ("LinkedIn", "https://www.linkedin.com/in/{u}"),
    ("Pinterest", "https://www.pinterest.com/{u}/"),
    ("SoundCloud", "https://soundcloud.com/{u}"),
    ("Spotify", "https://open.spotify.com/user/{u}"),
    ("Roblox", "https://www.roblox.com/users/profile?username={u}"),
    ("Facebook", "https://www.facebook.com/{u}"),
]

EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
IPV4 = re.compile(r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b")
PHONE = re.compile(
    r"(?<![\w+])(?:\+\d{1,3}[\s.-]?)?"
    r"(?:\(\d{1,4}\)[\s.-]?|\d{2,4}[\s.-]?)\d{2,4}[\s.-]?\d{2,4}(?![\w])"
)
ADDRESS_HINT = re.compile(
    r"\b(?:address|street|road|avenue|postal|zip|kotiosoite|osoite|postinumero|katu|tie|polku)\b",
    re.IGNORECASE,
)

SKIP_DIRS = {"__pycache__", "node_modules", ".git", ".venv", "venv", ".pytest_cache"}

ADVICE = {
    "email": "Poista julkinen sähköposti tai käytä julkiseen käyttöön erillistä osoitetta.",
    "phone": "Poista puhelinnumero julkisista viesteistä ja profiileista.",
    "ipv4": "Poista IP-osoite; se voi paljastaa sijaintisi tai verkkosi.",
    "address": "Tarkista, ettei osoitetieto näy julkisesti. Poista tai yleistä se.",
    "handle": "Tarkista, mitä käyttäjänimelläsi löytyy hakukoneista. Vaihda nimi, jos se yhdistää liikaa.",
    "name": "Harkitse, tarvitseeko koko nimesi näkyä julkisesti. Käytä tarvittaessa etunimeä.",
    "birthday": "Poista syntymäaika julkisista viesteistä; se auttaa tunnistamaan sinut.",
    "location": "Vältä kertomasta kotikaupunkia tai asuinaluetta julkisesti.",
    "work": "Harkitse, tarvitseeko työ- tai koulutietosi näkyä julkisesti.",
    "crypto": "Älä julkaise lompakko-osoitetta, jos et halua sen yhdistyvän sinuun.",
    "profile": "Käy profiilin yksityisyysasetukset läpi ja rajaa, kuka näkee tiedot.",
    "link": "Näissä linkeissä on jakaja-/seurantatunniste. Kopioi puhdas URL tai poista viesti.",
}


@dataclass(frozen=True)
class Finding:
    category: str
    label: str
    match: str
    path: Path
    line: int
    context: str


def _valid_phone(text: str) -> bool:
    digits = re.sub(r"\D", "", text)
    if not 7 <= len(digits) <= 15:
        return False
    # Loose phone regexes also match dates, versions and IP addresses.
    if IPV4.fullmatch(text):
        return False
    if re.fullmatch(r"\d{1,4}[./-]\d{1,2}[./-]\d{1,4}", text):
        return False
    return True


def _phone_in_context(line: str, match: re.Match[str]) -> bool:
    start, end = match.span()
    before = line[start - 1] if start else ""
    after = line[end] if end < len(line) else ""
    # Fractional seconds ("44.000000+00:00") and dotted version strings.
    if before and before in ":T":
        return False
    if before == "." and start >= 2 and line[start - 2].isdigit():
        return False
    if after and after in ":+Z":
        return False
    if after == "." and end + 1 < len(line) and line[end + 1].isdigit():
        return False
    return True


def iter_text_lines(path: Path, max_bytes: int):
    try:
        if path.stat().st_size > max_bytes:
            return None
        with path.open("rb") as probe:
            if b"\x00" in probe.read(8192):
                return None
        handle = path.open("r", encoding="utf-8", errors="replace")
    except OSError:
        return None

    def lines():
        with handle:
            for line in handle:
                if "\x00" in line:
                    return
                yield line.rstrip("\n")

    return lines()


def iter_files(root: Path):
    if root.is_file():
        yield root
        return
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS or part.startswith(".") for part in path.relative_to(root).parts):
            continue
        yield path


def _handle_in_context(line: str, match: re.Match[str]) -> bool:
    return not re.search(r"https?://\S*$", line[: match.start()])


def scan_lines(lines, path: Path) -> list[Finding]:
    findings: list[Finding] = []
    for lineno, line in enumerate(lines, 1):
        context = line.strip()[:300]
        for key, (label, regex) in IDENTITY_LINKS.items():
            for match in regex.finditer(line):
                findings.append(Finding(f"link:{key}", label, match.group(0), path, lineno, context))
        for key, (label, regex) in PROFILE_LINKS.items():
            for match in regex.finditer(line):
                findings.append(Finding(f"profile:{key}", label, match.group(0), path, lineno, context))
        for match in HANDLE.finditer(line):
            if _handle_in_context(line, match):
                findings.append(Finding("handle", "Käyttäjänimi", match.group(0), path, lineno, context))
        for match in NAME_HINT.finditer(line):
            name = match.group(1) or match.group(2)
            findings.append(Finding("name", "Mahdollinen nimi", name, path, lineno, context))
        for match in EMAIL.finditer(line):
            findings.append(Finding("email", "Sähköposti", match.group(0), path, lineno, context))
        for match in IPV4.finditer(line):
            findings.append(Finding("ipv4", "IPv4-osoite", match.group(0), path, lineno, context))
        for match in PHONE.finditer(line):
            if _valid_phone(match.group(0)) and _phone_in_context(line, match):
                findings.append(Finding("phone", "Puhelinnumero", match.group(0), path, lineno, context))
        for match in CRYPTO_BTC.finditer(line):
            findings.append(Finding("crypto", "Bitcoin-lompakko", match.group(0), path, lineno, context))
        for match in CRYPTO_ETH.finditer(line):
            findings.append(Finding("crypto", "Ethereum-lompakko", match.group(0), path, lineno, context))
        if ADDRESS_HINT.search(line) and re.search(r"\d", line):
            findings.append(Finding("address", "Mahdollinen osoite", context, path, lineno, context))
        if BIRTHDAY_HINT.search(line) and re.search(r"\d", line):
            findings.append(Finding("birthday", "Syntymäpäivä", context, path, lineno, context))
        if LOCATION_HINT.search(line):
            findings.append(Finding("location", "Mahdollinen sijainti", context, path, lineno, context))
        if WORK_HINT.search(line):
            findings.append(Finding("work", "Työ/koulu", context, path, lineno, context))
    return findings


def scan_text(text: str, path: Path) -> list[Finding]:
    return scan_lines(text.splitlines(), path)


def dedupe(findings: list[Finding]) -> list[Finding]:
    seen: set[tuple[str, str, Path, int]] = set()
    unique: list[Finding] = []
    for item in findings:
        key = (item.category, item.match, item.path, item.line)
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return unique


def scan_zip(path: Path, max_bytes: int) -> tuple[list[Finding], int]:
    findings: list[Finding] = []
    files = 0
    try:
        with zipfile.ZipFile(path) as archive:
            for info in archive.infolist():
                if info.is_dir() or info.file_size > max_bytes:
                    continue
                try:
                    with archive.open(info) as raw:
                        if b"\x00" in raw.read(8192):
                            continue
                        raw.seek(0)
                        text = io.TextIOWrapper(raw, encoding="utf-8", errors="replace")
                        files += 1
                        findings.extend(
                            scan_lines(text, Path(f"{path.name}:{info.filename}"))
                        )
                except (OSError, RuntimeError):
                    continue
    except (OSError, zipfile.BadZipFile):
        return [], 0
    return findings, files


def scan_path(root: Path, max_bytes: int) -> tuple[list[Finding], int]:
    findings: list[Finding] = []
    files = 0
    for path in iter_files(root):
        if path.suffix.lower() == ".zip":
            zip_findings, zip_files = scan_zip(path, max_bytes)
            findings.extend(zip_findings)
            files += zip_files
            continue
        lines = iter_text_lines(path, max_bytes)
        if lines is None:
            continue
        files += 1
        findings.extend(scan_lines(lines, path))
    return dedupe(findings), files


def category_label(category: str) -> str:
    if category.startswith("link:"):
        return IDENTITY_LINKS[category.split(":", 1)[1]][0]
    if category.startswith("profile:"):
        return PROFILE_LINKS[category.split(":", 1)[1]][0]
    return {
        "email": "Sähköposti",
        "phone": "Puhelinnumero",
        "ipv4": "IPv4-osoite",
        "address": "Mahdollinen osoite",
        "handle": "Käyttäjänimi",
        "name": "Mahdollinen nimi",
        "birthday": "Syntymäpäivä",
        "location": "Mahdollinen sijainti",
        "work": "Työ/koulu",
        "crypto": "Kryptolompakko",
    }[category]


def risk_group(category: str) -> str:
    if category in {"email", "phone"}:
        return "Yhteystiedot"
    if category.startswith("profile:") or category == "handle":
        return "Tilit ja käyttäjänimet"
    if category in {"address", "location"}:
        return "Sijainti"
    if category in {"birthday", "work", "name"}:
        return "Elämän tiedot"
    if category in {"ipv4", "crypto"}:
        return "Tekniset tunnisteet"
    return "Jakolinkit"


HIGH_RISK = {"email", "phone", "address", "name"}
MEDIUM_RISK = {"location", "birthday", "work", "handle", "crypto"}


def risk_level(category: str) -> str:
    if category in HIGH_RISK:
        return "Korkea"
    if category in MEDIUM_RISK or category.startswith("profile:"):
        return "Keskitaso"
    return "Matala"


def summarize_levels(findings: list[Finding]) -> list[tuple[str, int]]:
    counts = Counter(risk_level(item.category) for item in findings)
    return [(level, counts.get(level, 0)) for level in ("Korkea", "Keskitaso", "Matala")]


def summarize(findings: list[Finding]) -> list[tuple[str, int]]:
    counts = Counter(item.category for item in findings)
    return sorted(counts.items(), key=lambda pair: (-pair[1], category_label(pair[0])))


def summarize_groups(findings: list[Finding]) -> list[tuple[str, int]]:
    counts = Counter(risk_group(item.category) for item in findings)
    return sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))


def advice_for(category: str) -> str:
    if category.startswith("link:"):
        return ADVICE["link"]
    if category.startswith("profile:"):
        return ADVICE["profile"]
    return ADVICE[category]


def report_header(source: Path, files: int, findings: list[Finding]) -> list[str]:
    return [
        f"selfaudit {VERSION}",
        f"Aika     : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"Lähde    : {source}",
        f"Tiedostoja: {files}",
        f"Löydöksiä : {len(findings)}",
        "",
        "Tämä raportti sisältää henkilötietoja. Säilytä se yksityisenä ja poista se korjausten jälkeen.",
        "",
    ]


def write_text_report(
    path: Path, source: Path, files: int, findings: list[Finding]
) -> None:
    lines = report_header(source, files, findings)
    if not findings:
        lines.append("Ei löydöksiä. Tarkista silti profiiliesi yksityisyysasetukset.")
    else:
        lines.append("Prioriteetti")
        for level, count in summarize_levels(findings):
            lines.append(f"  {level:12} {count}")
        lines.append("")
        lines.append("Mitä data paljastaa")
        for group, count in summarize_groups(findings):
            lines.append(f"  {group:24} {count}")
        lines.append("")
        lines.append("Yhteenveto")
        for category, count in summarize(findings):
            lines.append(f"  {category_label(category):24} {count}")
        lines.append("")
        lines.append("Löydökset")
        for item in findings:
            lines.append(f"  [{item.label}] {item.path}:{item.line}")
            lines.append(f"    {item.match}")
            lines.append(f"    {advice_for(item.category)}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_html_report(
    path: Path, source: Path, files: int, findings: list[Finding]
) -> None:
    level_rows = "".join(
        f"<tr><td>{escape(level)}</td><td>{count}</td></tr>"
        for level, count in summarize_levels(findings)
    )
    group_rows = "".join(
        f"<tr><td>{escape(group)}</td><td>{count}</td></tr>"
        for group, count in summarize_groups(findings)
    )
    rows = "".join(
        f"<tr><td>{escape(category_label(category))}</td><td>{count}</td></tr>"
        for category, count in summarize(findings)
    )
    blocks = []
    for item in findings:
        blocks.append(
            "<li>"
            f"<code>{escape(item.match)}</code>"
            f"<br><small>{escape(str(item.path))}:{item.line}</small>"
            f"<br><small>{escape(advice_for(item.category))}</small>"
            "</li>"
        )
    body = (
        "<h2>Prioriteetti</h2>"
        f"<table><tr><th>Taso</th><th>Määrä</th></tr>{level_rows}</table>"
        "<h2>Mitä data paljastaa</h2>"
        f"<table><tr><th>Ryhmä</th><th>Määrä</th></tr>{group_rows}</table>"
        "<h2>Yhteenveto</h2>"
        f"<table><tr><th>Ryhmä</th><th>Määrä</th></tr>{rows}</table>"
        "<h2>Löydökset</h2>"
        f"<ul>{''.join(blocks) or '<li>Ei löydöksiä.</li>'}</ul>"
    )
    html = f"""<!doctype html>
<html lang="fi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>selfaudit-raportti</title>
<style>
body{{font-family:system-ui,sans-serif;margin:2rem auto;max-width:52rem;padding:0 1rem;line-height:1.5}}
table{{border-collapse:collapse}}th,td{{border:1px solid #ccc;padding:.4rem .7rem;text-align:left}}
code{{background:#f4f4f4;padding:.1rem .3rem;word-break:break-all}}small{{color:#666}}
</style></head><body>
<h1>selfaudit-raportti</h1>
<p>Aika: {escape(datetime.now().strftime('%Y-%m-%d %H:%M:%S'))}<br>
Lähde: {escape(str(source))}<br>
Tiedostoja: {files} · Löydöksiä: {len(findings)}</p>
<p><strong>Tämä raportti sisältää henkilötietoja.</strong> Säilytä se yksityisenä ja poista se korjausten jälkeen.</p>
{body}
</body></html>"""
    path.write_text(html, encoding="utf-8")


OWN_NOTICE = """
Tämä työkalu lukee vain paikallisen dataviennin. Käytä sitä vain omaan
dataasi. Älä kerää tai tallenna muiden ihmisten tietoja.
"""


def build_username_rows(username: str) -> list[tuple[str, str, str]]:
    return [
        (label, template.format(u=username), USERNAME_ADVICE)
        for label, template in USERNAME_PLATFORMS
    ]


def write_username_text(path: Path, username: str, rows: list[tuple[str, str, str]]) -> None:
    lines = [
        f"selfaudit {VERSION} - käyttäjänimen tarkistuslista",
        f"Aika : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"Nimi : {username}",
        "",
        "Tämä on tarkistuslista, ei haku. Työkalu ei avaa linkkejä eikä hae tietoja.",
        "Avaa jokainen linkki itse ja katso, mitä siellä näkyy julkisesti.",
        "",
    ]
    for label, url, advice in rows:
        lines.append(f"[{label}] {url}")
        lines.append(f"  {advice}")
    lines.append("")
    lines.append("Pysy turvassa! / Stay safe!")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_username_html(path: Path, username: str, rows: list[tuple[str, str, str]]) -> None:
    items = "".join(
        f"<li><strong>{escape(label)}</strong>: "
        f'<a href="{escape(url)}">{escape(url)}</a>'
        f"<br><small>{escape(advice)}</small></li>"
        for label, url, advice in rows
    )
    html = f"""<!doctype html>
<html lang="fi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>selfaudit - käyttäjänimen tarkistuslista</title>
<style>
body{{font-family:system-ui,sans-serif;margin:2rem auto;max-width:52rem;padding:0 1rem;line-height:1.6}}
li{{margin-bottom:.8rem}}small{{color:#666}}a{{word-break:break-all}}
</style></head><body>
<h1>Käyttäjänimen tarkistuslista</h1>
<p>Nimi: <strong>{escape(username)}</strong><br>
Aika: {escape(datetime.now().strftime('%Y-%m-%d %H:%M:%S'))}</p>
<p>Tämä on tarkistuslista, ei haku. Työkalu ei avaa linkkejä eikä hae tietoja.
Avaa jokainen linkki itse ja katso, mitä siellä näkyy julkisesti.</p>
<ul>{items}</ul>
<p><strong>Pysy turvassa! / Stay safe!</strong></p>
</body></html>"""
    path.write_text(html, encoding="utf-8")


def open_report(path: Path) -> None:
    for opener in ("termux-open", "xdg-open", "open"):
        if shutil.which(opener):
            try:
                subprocess.run([opener, str(path)], check=False)
            except OSError:
                continue
            return
    print(f"Avaa raportti selaimessa: {path}")


DEMO_TEXT = """Hei! Olen Matti Meikäläinen ja asun Helsingissä.
Sähköposti: matti.meikalainen@example.fi, puhelin +358 40 123 4567.
Instagram: https://www.instagram.com/matti_meikalainen/?igsh=abc
Käyttäjänimeni on @mattimeik. Syntymäpäivä 12.5.1995.
Työskentelen Example Oy:ssä. GitHub: https://github.com/mattimeik
"""


def confirm_own() -> bool:
    print(OWN_NOTICE.strip())
    try:
        answer = input("Kirjoita OWN vahvistaaksesi, että data on sinun: ").strip()
    except EOFError:
        return False
    return answer.upper() == "OWN"


def print_summary(findings: list[Finding]) -> None:
    if not findings:
        print("Ei löydöksiä.")
        return
    print("Korjaa ensin (prioriteetti):")
    for level, count in summarize_levels(findings):
        if count:
            print(f"  {level:12} {count}")
    print("\nMitä data paljastaa:")
    for group, count in summarize_groups(findings):
        print(f"  {group:24} {count}")
    print("\nTarkempi erittely:")
    for category, count in summarize(findings):
        print(f"  {category_label(category):24} {count}")


def print_guide() -> None:
    print(
        """selfaudit - tarkista oma digitaalinen jalanjälkesi

Tämä työkalu ei hae sinua netistä eikä kysy käyttäjänimeä. Se lukee vain
tiedostot, jotka annat sille (esim. oma Discord-data-vienti tai Google
Takeout). Näin työkalua ei voi käyttää muiden ihmisten tarkkailuun.

1. Pyydä oma datavienti
   - Discord: Settings -> Privacy & Safety -> Request your data
   - Instagram: Accounts Center -> Your information and permissions ->
     Download your information
   - TikTok: Settings -> Account -> Download your data
   - Google: https://takeout.google.com/
   - X: Settings -> Your account -> Download an archive

2. Aja tarkistus vientikansiolle
   selfaudit --data ~/Downloads/discord_data

   ZIP-vienti kelpaa suoraan, ja Lataukset-kansion voi skannata yhdellä:
   selfaudit --quick

   Työkalu kysyy OWN-vahvistuksen. Voit ohittaa sen --own-valitsimella.
   Kokeile ensin ilman omaa dataa:
   selfaudit --demo
   selfaudit --text "maili minun@example.fi"

   Oman käyttäjänimen tarkistuslista (ei hae tietoja):
   selfaudit --username sinunkayttajanimesi

   Avaa raportti suoraan selaimessa (linkit napautettavina):
   selfaudit --username sinunkayttajanimesi --open

3. Käy löydökset läpi ja korjaa
   - poista tai muokkaa viestit, joissa on jakolinkki tai henkilötieto
   - poista vanhat profiilit ja postaukset
   - kiristä profiilien yksityisyysasetukset

4. Poista raportti, kun olet valmis.

Ilmaisia tarkistuspalveluita
   - Google Results about you: https://myaccount.google.com/results-about-you
   - Have I Been Pwned:        https://haveibeenpwned.com/
   - Firefox Monitor:          https://monitor.mozilla.org/
   - Google Security Checkup:  https://myaccount.google.com/security-checkup
   - Discordin tietosuojaohje: https://support.discord.com/hc/en-us

Muista: kukaan ei voi poistaa kaikkea netistä. Tavoite on vähentää julkisia
yksityiskohtia, ei kerätä niitä yhteen.
"""
    )


def default_downloads_dir() -> Path:
    shared = Path.home() / "storage" / "shared" / "Download"
    if shared.is_dir():
        return shared
    downloads = Path.home() / "Downloads"
    if downloads.is_dir():
        return downloads
    return Path.home()


def default_outdir() -> Path:
    shared = Path.home() / "storage" / "shared"
    if shared.is_dir():
        return shared / "Download" / "selfaudit"
    return Path.home() / "selfaudit-results"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="selfaudit",
        description="Tarkista oma datavienti henkilötiedoista ja identiteetin vuotavista linkeistä.",
    )
    parser.add_argument("--data", type=Path, help="Oman dataviennin tiedosto tai kansio")
    parser.add_argument(
        "--quick",
        action="store_true",
        help="Skannaa Lataukset-kansio (Termux: ~/storage/shared/Download)",
    )
    parser.add_argument(
        "--username",
        help="Tee tarkistuslista omalle käyttäjänimelle (ei hae tietoja)",
    )
    parser.add_argument(
        "--own",
        action="store_true",
        help="Vahvista, että data on sinun (ohittaa OWN-kyselyn)",
    )
    parser.add_argument("--demo", action="store_true", help="Aja mukana tulevalla esimerkkidatalla")
    parser.add_argument("--text", help="Skannaa yksi tekstipätkä")
    parser.add_argument("--outdir", type=Path, help="Raporttien kansio")
    parser.add_argument("--no-html", action="store_true", help="Älä kirjoita HTML-raporttia")
    parser.add_argument(
        "--open",
        dest="open_report",
        action="store_true",
        help="Avaa HTML-raportti selaimessa",
    )
    parser.add_argument(
        "--max-file-mb",
        type=float,
        default=100.0,
        help="Ohita tätä suuremmat tiedostot (oletus 100 MB)",
    )
    parser.add_argument("--guide", action="store_true", help="Näytä tarkistuslista")
    parser.add_argument("--version", action="version", version=f"%(prog)s {VERSION}")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.guide:
        print_guide()
        return 0

    if args.username:
        username = args.username.strip().lstrip("@")
        if not USERNAME_PATTERN.fullmatch(username):
            print(
                "Virheellinen käyttäjänimi. Sallitut merkit: A-Z, 0-9, . _ - (1-32).",
                file=sys.stderr,
            )
            return 2
        rows = build_username_rows(username)
        outdir = (args.outdir or default_outdir()).expanduser()
        outdir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        text_path = outdir / f"selfaudit_username_{username}_{stamp}.txt"
        write_username_text(text_path, username, rows)
        print(f"Käyttäjänimi: {username}")
        print("Tarkistuslista (työkalu ei hae tietoja):")
        for label, url, _ in rows:
            print(f"  {label:12} {url}")
        print(f"\nTekstiraportti: {text_path}")
        if not args.no_html:
            html_path = outdir / f"selfaudit_username_{username}_{stamp}.html"
            write_username_html(html_path, username, rows)
            print(f"HTML-raportti : {html_path}")
            if args.open_report:
                open_report(html_path)
        print("\nPysy turvassa! / Stay safe!")
        return 0

    if args.demo:
        source = Path("<demo>")
        findings = scan_text(DEMO_TEXT, Path("demo.txt"))
        files = 1
    elif args.text is not None:
        source = Path("<text>")
        findings = scan_text(args.text, Path("text"))
        files = 1
    else:
        if args.quick:
            source = default_downloads_dir()
        elif args.data:
            source = args.data.expanduser()
        else:
            print_guide()
            return 2
        if not source.exists():
            print(f"Polkua ei löytynyt: {source}", file=sys.stderr)
            return 2
        if not args.own and not confirm_own():
            print("Skannausta ei ajettu. Vahvista omistus sanalla OWN.", file=sys.stderr)
            return 2
        findings, files = scan_path(source, int(args.max_file_mb * 1024 * 1024))

    outdir = (args.outdir or default_outdir()).expanduser()
    outdir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    text_path = outdir / f"selfaudit_{stamp}.txt"
    write_text_report(text_path, source, files, findings)

    print(f"Tiedostoja: {files} · Löydöksiä: {len(findings)}")
    print_summary(findings)
    print(f"\nTekstiraportti: {text_path}")

    if not args.no_html:
        html_path = outdir / f"selfaudit_{stamp}.html"
        write_html_report(html_path, source, files, findings)
        print(f"HTML-raportti : {html_path}")
        if args.open_report:
            open_report(html_path)

    print("\nRaportti sisältää henkilötietoja. Poista se, kun olet korjannut löydökset.")
    print("Pysy turvassa! / Stay safe!")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
