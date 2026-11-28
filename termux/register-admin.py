from __future__ import annotations

import fcntl
import tempfile
import json
import os
import sys
from pathlib import Path

registry=Path(sys.argv[1]).expanduser()
port=int(sys.argv[2])
root=Path(os.environ.get("NOTES_APP_DIR",Path.home()/"Notes")).expanduser()
entry={
    "id":"notes",
    "name":"Notes",
    "description":"Private notes, search and Android reminders",
    "working_dir":str(root),
    "service":"notes",
    "update_branch":os.environ.get("NOTES_BRANCH","main"),
    "update_command":["bash",str(root / "termux/auto-deploy.sh"),"--once"],
    "port":port,
    "health_url":f"http://127.0.0.1:{port}/health",
    "open_url":f"http://127.0.0.1:{port}",
    "process_match":f"{root}/.venv/bin/python termux/run-web.py",
}

registry.parent.mkdir(parents=True, exist_ok=True)
with registry.with_name(registry.name + ".lock").open("a") as lock:
    fcntl.flock(lock, fcntl.LOCK_EX)
    payload = json.loads(registry.read_text()) if registry.exists() else {"apps": []}
    if not isinstance(payload, dict) or not isinstance(payload.get("apps"), list):
        raise ValueError("Invalid Admin Hub registry. Existing settings were preserved.")
    for row in payload["apps"]:
        if row.get("id") != entry["id"] and str(row.get("port")) == str(port):
            raise ValueError(f"Port {port} is registered to {row.get('name', row.get('id'))}. Choose a free port.")
    current = next((row for row in payload["apps"] if row.get("id") == entry["id"]), None)
    if current is None:
        payload["apps"].append(entry)
    else:
        current.update(entry)
    with tempfile.NamedTemporaryFile(mode="w", dir=registry.parent, delete=False) as out:
        json.dump(payload, out, indent=2)
        out.write("\n")
    os.replace(out.name, registry)
