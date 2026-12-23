"""Check a candidate source tree without printing matched values. No network."""

import ipaddress
import re
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
IGNORE = {".git", "__pycache__", ".venv", ".ruff_cache", ".pytest_cache"}
ALLOWED = {".py", ".md", ".html", ".in", ".css", ".js", ".json", ".yml", ".txt", ".csv"}
HOSTS = {"127.0.0.1", "example.invalid", "ragflow.io", "github.com"}
PATTERNS = {
    "private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "shared credential": r"(?i)(?:bearer[ \t]+[A-Za-z0-9._-]{16,}|(?:session|access.token|api.key|password)\s*[:=]\s*['\"]?[a-z0-9_.-]{18,}|(?:sk-|gh[pousr]_|github_pat_)[a-z0-9_-]{16,})",
    "signed URL": r"(?i)[?&](?:key|token|signature|access_token)=[a-z0-9_-]{8,}",
    "personal directory": r"(?i)(?:[A-Z]:[/\\]+Users[/\\]+|/(?:home|Users)/)[^/\s]+",
    "possible token": r"(?i)(?<![0-9a-f])[0-9a-f]{32,}(?![0-9a-f])",
    "mobile number": r"(?<!\d)1[3-9][0-9]{9}(?!\d)",
    "hidden external call": r"(?i)https?://[^/ ]+/(?:cgi-bin/webhook|console/api/apps|api/private)/",
}


def findings(path, text):
    for label, pattern in PATTERNS.items():
        if re.search(pattern, text):
            yield label
    for host in re.findall(r"https?://([\w.-]+)", text):
        if host not in HOSTS:
            yield "review external host"
    for value in re.findall(r"(?<![\w.])(?:[0-9]{1,3}\.){3}[0-9]{1,3}(?![\w.])", text):
        try:
            if not ipaddress.ip_address(value).is_loopback:
                yield "review IP address"
        except ValueError:
            continue
    for domain in re.findall(r"[\w.+-]+@([\w.-]+\.[a-zA-Z]{2,})", text, re.ASCII):
        if domain != "example.invalid":
            yield "non-demo email"
    if path.suffix == ".md":
        for link in re.findall(r"\]\(([^)\s]+)\)", text):
            if link.startswith(("https://", "http://", "#")):
                continue
            dest = (path.parent / link.split("#")[0]).resolve()
            if not dest.is_relative_to(ROOT) or not dest.is_file():
                yield "missing or external document target"


def main():
    reviewed = 0
    issues = []
    for path in sorted(ROOT.rglob("*")):
        relative = path.relative_to(ROOT)
        if any(part in IGNORE for part in relative.parts):
            continue
        if path.is_symlink() or not path.resolve().is_relative_to(ROOT):
            issues.append((relative, "external or linked path"))
            continue
        if path.is_dir():
            continue
        reviewed += 1
        if relative.as_posix() == "assets/preview.png":
            data = path.read_bytes()
            if not data.startswith(b"\x89PNG\r\n\x1a\n") or any(
                k in data for k in (b"eXIf", b"tEXt", b"iTXt", b"zTXt")
            ):
                issues.append((relative, "inspect image metadata"))
            continue
        if path.name.startswith(".env") or (
            path.name not in {".gitignore", ".gitattributes", "LICENSE"}
            and path.suffix not in ALLOWED
        ):
            issues.append((relative, "unexpected file type"))
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeError:
            issues.append((relative, "unexpected binary file"))
            continue
        issues.extend((relative, kind) for kind in set(findings(path, text)))
    for path, label in issues:
        print(path, label)
    print(
        f"{reviewed} files reviewed / {len(issues)} flags. Manually inspect screenshots and permissions."
    )
    return int(bool(issues))


if __name__ == "__main__":
    sys.exit(main())
