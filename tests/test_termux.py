import json
import os
import subprocess
import sys
from pathlib import Path

def test_admin_registration_uses_actual_waitress_process(tmp_path):
    registry=tmp_path/"apps.json"
    env={**os.environ,"NOTES_APP_DIR":str(tmp_path/"Notes")}
    subprocess.run([sys.executable,str(Path(__file__).parents[1]/"termux"/"register-admin.py"),str(registry),"8083"],check=True,env=env)
    app=json.loads(registry.read_text())["apps"][0]
    assert app["id"]=="notes"
    assert app["service"]=="notes"
    assert app["port"]==8083
    assert app["process_match"]==f"{tmp_path}/Notes/.venv/bin/python termux/run-web.py"


def test_registration_preserves_broken_file_and_other_apps_port(tmp_path):
    registry = tmp_path / "apps.json"
    for original in ("truncated", json.dumps({"apps": [{"id": "mediahub", "port": 8083}]})):
        registry.write_text(original)
        result = subprocess.run([sys.executable, str(Path(__file__).parents[1]/"termux/register-admin.py"),
                                 str(registry), "8083"], capture_output=True)
        assert result.returncode != 0
        assert registry.read_text() == original


def test_legacy_mediahub_collision_migrates_only_notes(tmp_path):
    registry = tmp_path / "apps.json"
    registry.write_text(json.dumps({"apps": [{"id": "mediahub", "port": 8083}, {"id": "notes", "port": 8083}]}))
    selector = Path(__file__).parents[1] / "termux/select-port.py"
    for saved, expected in [(8083, 8086), (8122, 8122)]:
        result = subprocess.check_output([sys.executable, selector, registry, str(saved)], text=True)
        assert int(result) == expected
