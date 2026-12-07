# Cockpit

Dashboard auf cockpit.dirkpenne.de für den IONOS-vServer: Serverzustand, Erreichbarkeit der Dienste,
Container, Tagwerk-Statistik, Gmail-Posteingang und Betrieb (Backups, Zertifikate, Updates, SSH-Anmeldungen).
Zugang nur per Google-Login mit den Adressen aus `emails.txt`.

Ausführliche Anleitung: Notion, „Cockpit-Dashboard auf cockpit.dirkpenne.de einrichten“.

## Aufbau

```
nginx (cockpit.dirkpenne.de, HTTPS) -> oauth2-proxy 127.0.0.1:4180 -> Glance 127.0.0.1:8080
Glance -> docker-socket-proxy 127.0.0.1:2375   (nur Container-Liste)
       -> Tagwerk-API 127.0.0.1:8787/api/stats  (Bearer-Token)
       -> nginx 127.0.0.1:8099/status.json      (von cockpit-status.py, stündlich)
       -> nginx 127.0.0.1:8099/gmail.json       (von cockpit-gmail.py, alle 5 Minuten)
```

| Datei | Zweck | Auf dem Server |
| --- | --- | --- |
| `docker-compose.yml`, `config/glance.yml` | Glance, oauth2-proxy, docker-socket-proxy | /opt/cockpit |
| `cockpit-status.py` | sammelt Backups, Zertifikate, Updates, SSH-Anmeldungen, fail2ban-Sperren | /opt/cockpit, Cron stündlich |
| `cockpit-gmail.py` | Gmail-Überblick per IMAP (nur lesend, App-Passwort) | /opt/cockpit, Cron alle 5 Min. |
| `cockpit-alert.py` | Push-Sammelmeldung bei Problemen | /opt/cockpit, Cron 9:10 |
| `server-backup.sh` | restic-Backup nach Google Drive | /opt/cockpit, Cron 3:45 |
| `bin/run-backup` | führt Backups aus, Erfolgsmarke fürs Cockpit, Push bei Fehler | /usr/local/bin |
| `bin/notify` | Push über ntfy | /usr/local/bin |
| `bin/ssh-login-notify` | Push bei jeder SSH-Anmeldung (pam_exec in /etc/pam.d/sshd) | /usr/local/bin |
| `system/` | nginx-Sites und Cron-Dateien | /etc/nginx, /etc/cron.d |

Nicht im Repository: `.env`, `emails.txt`, `/etc/cockpit/notify.env` (ntfy-Thema),
`/etc/cockpit/restic-password`, `/etc/cockpit/gmail.env` (Gmail-Adresse und App-Passwort).

## Änderungen ausrollen

```bash
cd /opt/cockpit && sudo git pull && sudo ./install.sh
```

`config/glance.yml` lädt Glance selbst neu. `install.sh` überschreibt die öffentliche nginx-Site nicht,
weil certbot dort HTTPS eingetragen hat.
