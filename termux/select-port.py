"""Select an unreserved endpoint and migrate the old shared port on upgrade."""
import json
from pathlib import Path
import sys


def select(registry, port):
    apps = json.loads(registry.read_text())["apps"] if registry.exists() else []
    reserved = {int(row["port"]) for row in apps if row.get("id") != "notes" and row.get("port")}
    if not 1024 <= port <= 65535:
        raise ValueError("Choose a Notes port between 1024 and 65535.")
    if port == 8083 and port in reserved and 8086 not in reserved:
        return 8086
    if port in reserved:
        raise ValueError(f"Port {port} belongs to another app. Change NOTES_PORT in the Notes env file.")
    return port


if __name__ == "__main__":
    print(select(Path(sys.argv[1]), int(sys.argv[2])))
