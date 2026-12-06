#!/usr/bin/env python3
"""Daily check of status.json; pushes one message if something needs attention."""
import json
import os
import subprocess
import time

STATUS = os.environ.get("COCKPIT_STATUS", "/var/lib/cockpit/status.json")
NOTIFY = os.environ.get("COCKPIT_NOTIFY", "/usr/local/bin/notify")

problems = []
try:
    if time.time() - os.path.getmtime(STATUS) > 3 * 3600:
        problems.append("Status-Skript läuft nicht (status.json älter als 3 h)")
    with open(STATUS) as f:
        data = json.load(f)
except (OSError, ValueError) as e:
    problems.append(f"status.json nicht lesbar: {e}")
    data = {}

if data:
    if not data.get("backups"):
        problems.append("Keine Backup-Meldung vorhanden")
    for b in data.get("backups", []):
        if not b["ok"]:
            problems.append(f"Backup {b['name']}: letzte Sicherung {b['age']}")
    for c in data.get("certs", []):
        if not c["ok"]:
            problems.append(f"Zertifikat {c['name']}: noch {c['days']} Tage")

if problems:
    subprocess.run([NOTIFY, "Server-Check", "\n".join(problems), "high"], check=False)
