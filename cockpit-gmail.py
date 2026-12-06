#!/usr/bin/env python3
"""Gmail inbox overview for the cockpit. Writes /var/lib/cockpit/gmail.json.

Reads via IMAP with an app password (read-only: nothing is marked as read).
Credentials: /etc/cockpit/gmail.env with GMAIL_USER and GMAIL_APP_PASSWORD (chmod 600).
"""
import imaplib
import json
import os
import re
import shutil
import sys
from datetime import datetime, timezone
from email.header import decode_header, make_header
from email.parser import HeaderParser
from email.utils import parsedate_to_datetime, parseaddr
from zoneinfo import ZoneInfo

ENV = os.environ.get("GMAIL_ENV", "/etc/cockpit/gmail.env")
OUT = os.path.join(os.environ.get("COCKPIT_DIR", "/var/lib/cockpit"), "gmail.json")
TZ = ZoneInfo("Europe/Berlin")
LIST_MAX = 8
DAYS = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]


def load_env(path):
    env = {}
    with open(path) as f:
        for line in f:
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.strip().split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def text(value):
    try:
        return str(make_header(decode_header(value or ""))).strip()
    except Exception:
        return (value or "").strip()


def short_time(dt, now):
    local = dt.astimezone(TZ)
    if local.date() == now.date():
        return f"{local:%H:%M}"
    if (now.date() - local.date()).days < 7:
        return DAYS[local.weekday()]
    return f"{local:%d.%m.}"


def all_mail(imap):
    # the "All Mail" folder is localized ("[Gmail]/Alle Nachrichten" in German); find it by its flag
    typ, boxes = imap.list()
    for line in boxes or []:
        if line and b"\\All" in line:
            return line.rsplit(b' "/" ', 1)[-1].decode()
    return "INBOX"


def search(imap, query):
    typ, data = imap.uid("SEARCH", "X-GM-RAW", f'"{query}"')
    if typ != "OK":
        raise RuntimeError(f"search failed: {query}")
    return data[0].split()


def fetch_list(imap, uids, now):
    if not uids:
        return []
    uids = uids[-LIST_MAX:]  # UIDs grow with arrival, so the last ones are the newest
    typ, data = imap.uid("FETCH", b",".join(uids),
                         "(X-GM-THRID BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
    if typ != "OK":
        raise RuntimeError("fetch failed")
    mails = []
    for part in data:
        if not isinstance(part, tuple):
            continue
        meta, raw = part
        thrid = re.search(rb"X-GM-THRID (\d+)", meta)
        hdr = HeaderParser().parsestr(raw.decode("utf-8", errors="replace"))  # raw UTF-8 headers occur too
        name, addr = parseaddr(text(hdr.get("From")))
        try:
            dt = parsedate_to_datetime(hdr.get("Date"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
        except Exception:
            dt = now
        mails.append({
            "from": name or addr,
            "subject": text(hdr.get("Subject")) or "(kein Betreff)",
            "time": short_time(dt, now),
            "ts": dt.timestamp(),
            "url": f"https://mail.google.com/mail/u/0/#inbox/{int(thrid.group(1)):x}" if thrid else
                   "https://mail.google.com/mail/u/0/#inbox",
        })
    mails.sort(key=lambda m: m["ts"], reverse=True)
    for m in mails:
        del m["ts"]
    return mails


def main():
    now = datetime.now(TZ)
    data = {"updated": now.strftime("%d.%m. %H:%M"), "ok": False}
    try:
        env = load_env(ENV)
        imap = imaplib.IMAP4_SSL("imap.gmail.com", timeout=30)
        imap.login(env["GMAIL_USER"], env["GMAIL_APP_PASSWORD"].replace(" ", ""))
        typ, _ = imap.select(all_mail(imap), readonly=True)
        if typ != "OK":
            raise RuntimeError("Ordner 'Alle Nachrichten' nicht gefunden")
        unread_all = search(imap, "in:inbox is:unread")
        unread_primary = search(imap, "in:inbox is:unread category:primary")
        data.update({
            "ok": True,
            "unread": len(unread_all),
            "primary": len(unread_primary),
            "starred": len(search(imap, "is:starred")),
            "mails": fetch_list(imap, unread_primary, now),
        })
        imap.logout()
    except Exception as e:
        data["error"] = str(e)[:200]
        print(f"gmail: {e}", file=sys.stderr)

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    tmp = OUT + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, ensure_ascii=False)
    # subjects are private: readable for root and nginx only
    os.chmod(tmp, 0o640)
    try:
        shutil.chown(tmp, "root", "www-data")
    except (LookupError, PermissionError):
        pass
    os.replace(tmp, OUT)
    if "-v" in sys.argv:
        print(json.dumps(data, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
