#!/usr/bin/env python3
"""Collects server health for the cockpit and writes it as JSON.

Run as root from cron (hourly). Output: /var/lib/cockpit/status.json, served to Glance
by nginx on 127.0.0.1:8099 only.
"""
import glob
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone

OUT_DIR = os.environ.get("COCKPIT_DIR", "/var/lib/cockpit")
LE_DIR = os.environ.get("LE_DIR", "/etc/letsencrypt/live")
BACKUP_MAX_HOURS = 26  # daily backups, some slack
CERT_WARN_DAYS = 14


def run(cmd, timeout=60):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout, r.stderr
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, "", str(e)


def backups(now):
    # each backup job touches backup-<name>.ok after a successful run
    out = []
    for path in sorted(glob.glob(os.path.join(OUT_DIR, "backup-*.ok"))):
        name = os.path.basename(path)[len("backup-"):-len(".ok")]
        age_h = (now - os.path.getmtime(path)) / 3600
        out.append({
            "name": name.capitalize(),
            "age": "vor < 1 h" if age_h < 1 else f"vor {age_h:.0f} h" if age_h < 48 else f"vor {age_h / 24:.0f} Tagen",
            "ok": age_h <= BACKUP_MAX_HOURS,
        })
    return out


def certs(now):
    out = []
    for path in sorted(glob.glob(os.path.join(LE_DIR, "*", "cert.pem"))):
        code, stdout, _ = run(["openssl", "x509", "-enddate", "-noout", "-in", path])
        if code != 0:
            continue
        end = datetime.strptime(stdout.strip().split("=", 1)[1], "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
        days = int((end.timestamp() - now) // 86400)
        out.append({"name": os.path.basename(os.path.dirname(path)), "days": days, "ok": days >= CERT_WARN_DAYS})
    return sorted(out, key=lambda c: c["days"])


def apt_updates():
    code, stdout, _ = run(["apt", "list", "--upgradable"])
    lines = [l for l in stdout.splitlines() if "upgradable" in l]
    return {
        "count": len(lines),
        "security": sum(1 for l in lines if "-security" in l),
        "reboot": os.path.exists("/var/run/reboot-required"),
    }


def image_updates():
    # compares the local digest of each running image with the registry; self-built images are skipped
    code, stdout, _ = run(["docker", "ps", "--format", "{{.Image}}"])
    if code != 0:
        return {"checked": 0, "outdated": [], "error": True}
    outdated, checked = [], 0
    for image in sorted(set(stdout.split())):
        code, local, _ = run(["docker", "image", "inspect", "--format", "{{json .RepoDigests}}", image])
        if code != 0:
            continue
        local_digests = {d.split("@", 1)[1] for d in json.loads(local or "[]") if "@" in d}
        if not local_digests:
            continue
        code, remote, _ = run(["docker", "buildx", "imagetools", "inspect", image, "--format", "{{json .Manifest}}"], timeout=90)
        if code != 0:
            continue
        checked += 1
        if json.loads(remote).get("digest") not in local_digests:
            outdated.append("/".join(image.split("/")[-2:]))
    return {"checked": checked, "outdated": outdated, "error": False}


def ssh_failures():
    code, stdout, _ = run(["journalctl", "-u", "ssh", "--since", "24 hours ago", "--no-pager", "-q"])
    return sum(1 for l in stdout.splitlines() if "Failed password" in l or "Invalid user" in l)


def main():
    now = time.time()
    data = {
        "updated": datetime.now().strftime("%d.%m. %H:%M"),
        "backups": backups(now),
        "certs": certs(now),
        "apt": apt_updates(),
        "images": image_updates(),
        "ssh_failed": ssh_failures(),
    }
    data["backups_ok"] = all(b["ok"] for b in data["backups"])
    data["certs_ok"] = all(c["ok"] for c in data["certs"])
    os.makedirs(OUT_DIR, exist_ok=True)
    tmp = os.path.join(OUT_DIR, "status.json.tmp")
    with open(tmp, "w") as f:
        json.dump(data, f, ensure_ascii=False)
    os.chmod(tmp, 0o644)
    os.replace(tmp, os.path.join(OUT_DIR, "status.json"))
    if "-v" in sys.argv:
        print(json.dumps(data, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
