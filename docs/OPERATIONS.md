# Operations and integration

[Deutsch](BETRIEB.md) · [Blueprint](BLUEPRINT.md) · [License](../LICENSE)

One instance serves one group and one project. It calculates contributions without transferring funds or checking receipts. Results change whenever inputs change. Agree as a group when to use the figures and who handles collection.

## Two ways to integrate with another platform

The integrating platform decides how people obtain, revoke and recover access and who finalizes settlement when. The standalone app’s administrative roles are optional for a reimplementation.

1. **Standalone service.** Run the app at its own HTTPS origin such as `https://group.example.org/`. Link to `/uebersicht` from your platform for public progress. Send personal invitations separately and privately. The app uses absolute paths from `/`. Hosting under a prefix like `/projects/42/` requires changes. Give each additional group its own instance, domain or subdomain, database, session secret and storage.
2. **Reuse the rules.** Call the pure Python function below or implement the [blueprint](BLUEPRINT.md) in your own system. The project's own code uses the MIT license. Keep copyright and license notices and observe the separate licenses of bundled components. There is no built-in SSO, integration API or webhook support. HTML forms are not a stable data exchange contract.

### Backend calculation example

Run this from the project directory after installation. Two people each offer €10. The target is €12.34. The example checks the result in **integer cents**.

```python
from gemeinsam_finanziert.engine import Bereitschaft, Person, Posten, Snapshot, rechne

state = Snapshot(
    personen=(Person("a"), Person("b")),
    posten=(Posten("room", K_cent=1234),),
    bereitschaften=(
        Bereitschaft("a", "room", roh_cent=1000),
        Bereitschaft("b", "room", roh_cent=1000),
    ),
    rundung_euro=5,
)
item = rechne(state).fuer("room")
assert item is not None and item.luecke_cent == 0
assert sum(item.anteil_je_person.values()) == 1234
assert all(0 <= value <= 1000 for value in item.anteil_je_person.values())
```

The calculation prefers the chosen rounding increment and can go down to individual cents as needed. Administrators receive no special treatment. Active guarantees appear separately in `buergschaft_je_person`. Add the person's active guarantee when displaying their own contribution. An item without a target (`K_cent=None`) has no contribution yet. A target of zero explicitly means €0.

The host platform must supply stable project-specific person IDs, unique items and at most one row per person and item. Validate permissions and amounts server-side. Read a consistent snapshot for each recalculation. **The result contains every individual amount.** Return only the viewer's own values and approved totals. See `aggregat.py` and the views in `web.py` for reference. Keep full records out of the browser, telemetry and logs.

## Try it locally with fictional data

Use Linux, Bash and Python 3.11 or newer with `venv` and `pip`. The first run installs dependencies. Use a fresh data directory. Run these commands in the project directory.

```bash
umask 077
export GF_DB="$(mktemp -d)/demo.db"
./start.sh 8000
```

Open `http://127.0.0.1:8000/`, complete setup and save the administrator link immediately. Create an item. Open a new participant link in a **separate browser profile** to keep the administrator signed in. Check `/uebersicht` in another window. Press Ctrl+C to stop. The same shell retains the demo path until the session ends. Use a permanent directory for ongoing operation.

## Configuration

| Variable | Purpose |
|---|---|
| `GF_DB` | SQLite path. Defaults to `gemeinsam-finanziert.db` in the working directory. The container uses `/data/gemeinsam-finanziert.db`. |
| `GF_SECRET` | Session cookie signing key. If unset or empty, the app generates a fresh key at startup, signing everyone out on restart. Existing personal links remain valid. Required by Compose. Keep it stable and private for ongoing operation. |
| `GF_BASE_URL` | Public origin without a path prefix. Set it to the external HTTPS address behind a proxy. It determines generated links and enables secure cookies for HTTPS. If omitted, the request address is used. |
| `GF_HTTPS` | `1` forces secure cookies. This does not set up TLS. Omit for local HTTP tests. |
| `GF_SETUP_CODE` | Optional first-run setup code. Complete setup privately before exposing the service or set a code before starting. Otherwise the first visitor can claim administrator access. The wizard closes after setup. |
| `GF_PORT` | Compose host port, default 8000. Pass the port as an argument to `./start.sh`. |

Generate an independent random value for each secret. Store them in your service's secret store or in a protected file outside the repository readable only by the service account. Keep them out of issues and test logs.

```bash
python3 -c 'import secrets; print(secrets.token_urlsafe(32))'
```

## Run the service

**Compose.** Supply `GF_SECRET` in the environment and optionally set `GF_BASE_URL`, `GF_SETUP_CODE` and `GF_PORT`. The host exposes only the local port. The named volume `gf-daten` stores the data. Use a separate Compose project name per instance. Keep the same name and volume on restart.

```bash
docker compose up -d --build
curl -fsS "http://127.0.0.1:${GF_PORT:-8000}/healthz"
```

**Alternative with systemd.** For this example install under `/opt/gemeinsam-finanziert/app` with `python3 -m venv .venv` and `.venv/bin/python -m pip install .`. Create a service account `gf` and a directory `/var/lib/gemeinsam-finanziert` writable only by that account. Set one variable per line in `/etc/gemeinsam-finanziert.env`, including `GF_DB=/var/lib/gemeinsam-finanziert/gf.db`. Use a single Uvicorn worker with local SQLite storage.

```ini
[Unit]
Description=gemeinsam finanziert
After=network.target

[Service]
User=gf
Group=gf
WorkingDirectory=/opt/gemeinsam-finanziert/app
EnvironmentFile=/etc/gemeinsam-finanziert.env
ExecStart=/opt/gemeinsam-finanziert/app/.venv/bin/uvicorn gemeinsam_finanziert.app:app --workers 1 --host 127.0.0.1 --port 8000 --no-access-log
UMask=0077
Restart=on-failure
NoNewPrivileges=true
ProtectSystem=strict
ReadWritePaths=/var/lib/gemeinsam-finanziert

[Install]
WantedBy=multi-user.target
```

Save the unit as `/etc/systemd/system/gemeinsam-finanziert.service`. Run `systemctl daemon-reload` and `systemctl enable --now gemeinsam-finanziert` with administrator rights. The `/healthz` endpoint returns `ok`. This only confirms that the process is responding.

**HTTPS in front of the app.** Forward all paths on your chosen host to the local port. This Caddy example assumes your own domain with matching DNS and the default application port.

```text
gruppe.example.org {
    reverse_proxy 127.0.0.1:8000
}
```

Prevent caching of personal pages. Turn off path and query logging at the proxy, hosting and error monitoring layers. Check with fictional links. Avoid external analytics and link preview services on private pages.

## Backup, recovery and updates

A running SQLite database may have changes in a WAL file. Use the SQLite backup API. Save this example as `snapshot.py` outside the repository. It opens the source read-only, requires a new destination path and checks the copy. Use a private directory. Discard failed copies.

```python
import os
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

os.umask(0o077)
source, target = map(Path, sys.argv[1:])
with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as src:
    src.execute("SELECT id FROM projekt LIMIT 1")
    target.touch(mode=0o600, exist_ok=False)
    with closing(sqlite3.connect(target)) as dst:
        src.backup(dst)
        if dst.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise RuntimeError("integrity_check failed")
        if dst.execute("PRAGMA foreign_key_check").fetchone():
            raise RuntimeError("foreign_key_check failed")
print("ok")
```

**Recovery drill** for a configured test instance. Set `GF_DB` to its absolute database path. Run these commands from the directory containing `snapshot.py`.

```bash
umask 077
probe="$(mktemp -d)"
python3 snapshot.py "${GF_DB:?}" "$probe/backup.db"
python3 snapshot.py "$probe/backup.db" "$probe/restored.db"
```

From the project directory, start an isolated test instance with `GF_DB="$probe/restored.db" ./start.sh 8011` without production environment variables. Use a test link to verify items, amounts and roles. The setup wizard must remain closed for a configured project. For the container you can supply the script over standard input. Use a fresh file name for each backup.

```bash
file="gf-$(date -u +%Y%m%dT%H%M%SZ).db"
docker compose exec -T app python3 - /data/gemeinsam-finanziert.db "/data/$file" < "$HOME/snapshot.py" &&
  docker compose cp "app:/data/$file" "$probe/$file"
```

- Set a backup schedule and retention period. Encrypt verified copies for storage in a separate location and remove redundant temporary copies. The database contains names, personal access links and amounts. Store service configuration separately.
- Before an update, record the old version, suspend writes and check a backup. Install the reviewed new version or rebuild the container image. Startup creates missing tables and adds columns. Check the main workflows afterwards.
- To restore, stop the service and preserve the previous data directory including WAL files. Use the script to restore the verified backup to the expected database name in a **fresh** directory or volume. Check ownership and permissions. Start the matching app version privately first. Rolling back loses later entries and may reactivate older links.

## Before release

- [ ] Use fictional test data only. Run `python -m pip install -e '.[dev]'` and `python -m pytest -q` in a dedicated virtual environment.
- [ ] Review public titles, items and targets and the contact shown even without access. Remove personal data from public text.
- [ ] Check the administrator, participant, item lead and public views separately. Anyone holding a personal link can use it, including its creator if they kept a copy.
- [ ] Explain that the default threshold counts four positive pledges. A threshold of 1 can reveal a single pledge. Changes in totals or a single active guarantee can allow inferences. With a €100 target and €70 in pledges, the note can reveal a €30 share if there is only one known guarantor. The app cannot guarantee full anonymity.
- [ ] Check HTTPS, generated public origin, cookies, logs, restart and recovery with test data. Before real use agree on responsibilities, consent, retention and handling lost links.
- [ ] Before publishing code review the intended Git contents including history. Exclude databases, backups, environment files, private links and internal deployment details. Include license notices.
