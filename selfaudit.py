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
import re
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from html import escape
from pathlib import Path

VERSION = "1.0.0"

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
    if before and before in ":.T":
        return False
    if after and after in ".:+Z":
        return False
    return True


def read_text(path: Path, max_bytes: int) -> str | None:
    try:
        if path.stat().st_size > max_bytes:
            return None
        raw = path.read_bytes()
    except OSError:
        return None
    if b"\x00" in raw:
        return None
    return raw.decode("utf-8", errors="replace")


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


def scan_text(text: str, path: Path) -> list[Finding]:
    findings: list[Finding] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        context = line.strip()[:300]
        for key, (label, regex) in IDENTITY_LINKS.items():
            for match in regex.finditer(line):
                findings.append(Finding(f"link:{key}", label, match.group(0), path, lineno, context))
        for match in EMAIL.finditer(line):
            findings.append(Finding("email", "Sähköposti", match.group(0), path, lineno, context))
        for match in IPV4.finditer(line):
            findings.append(Finding("ipv4", "IPv4-osoite", match.group(0), path, lineno, context))
        for match in PHONE.finditer(line):
            if _valid_phone(match.group(0)) and _phone_in_context(line, match):
                findings.append(Finding("phone", "Puhelinnumero", match.group(0), path, lineno, context))
        if ADDRESS_HINT.search(line) and re.search(r"\d", line):
            findings.append(Finding("address", "Mahdollinen osoite", context, path, lineno, context))
    return findings


def dedupe(findings: list[Finding]) -> list[Finding]:
    seen: set[tuple[str, str, Path, int]] = set()
    unique: list[Finding] = []
    for item in findings:
        key = (item.category, item.match, item.path, item.line)
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return unique


def scan_path(root: Path, max_bytes: int) -> tuple[list[Finding], int]:
    findings: list[Finding] = []
    files = 0
    for path in iter_files(root):
        text = read_text(path, max_bytes)
        if text is None:
            continue
        files += 1
        findings.extend(scan_text(text, path))
    return dedupe(findings), files


def category_label(category: str) -> str:
    if category.startswith("link:"):
        return IDENTITY_LINKS[category.split(":", 1)[1]][0]
    return {
        "email": "Sähköposti",
        "phone": "Puhelinnumero",
        "ipv4": "IPv4-osoite",
        "address": "Mahdollinen osoite",
    }[category]


def summarize(findings: list[Finding]) -> list[tuple[str, int]]:
    counts = Counter(item.category for item in findings)
    return sorted(counts.items(), key=lambda pair: (-pair[1], category_label(pair[0])))


def advice_for(category: str) -> str:
    return ADVICE["link"] if category.startswith("link:") else ADVICE[category]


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
    parser.add_argument("--outdir", type=Path, help="Raporttien kansio")
    parser.add_argument("--no-html", action="store_true", help="Älä kirjoita HTML-raporttia")
    parser.add_argument(
        "--max-file-mb",
        type=float,
        default=25.0,
        help="Ohita tätä suuremmat tiedostot (oletus 25 MB)",
    )
    parser.add_argument("--guide", action="store_true", help="Näytä tarkistuslista")
    parser.add_argument("--version", action="version", version=f"%(prog)s {VERSION}")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.guide or not args.data:
        print_guide()
        return 0 if args.guide else 2

    source = args.data.expanduser()
    if not source.exists():
        print(f"Polkua ei löytynyt: {source}", file=sys.stderr)
        return 2

    findings, files = scan_path(source, int(args.max_file_mb * 1024 * 1024))
    outdir = (args.outdir or default_outdir()).expanduser()
    outdir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    text_path = outdir / f"selfaudit_{stamp}.txt"
    write_text_report(text_path, source, files, findings)

    print(f"Tiedostoja: {files} · Löydöksiä: {len(findings)}")
    for category, count in summarize(findings):
        print(f"  {category_label(category):24} {count}")
    print(f"\nTekstiraportti: {text_path}")

    if not args.no_html:
        html_path = outdir / f"selfaudit_{stamp}.html"
        write_html_report(html_path, source, files, findings)
        print(f"HTML-raportti : {html_path}")

    print("\nRaportti sisältää henkilötietoja. Poista se, kun olet korjannut löydökset.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
