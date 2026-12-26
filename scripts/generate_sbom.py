#!/usr/bin/env python3
import argparse
import json
import shutil
import subprocess
import tomllib
import uuid
from pathlib import Path


def dependency_rows(root: Path) -> list[dict[str, str]]:
    uv = shutil.which("uv")
    if uv is None:
        raise RuntimeError("uv is required")
    process = subprocess.run(  # noqa: S603
        [uv, "export", "--frozen", "--no-dev", "--all-packages", "--format", "requirements-txt"],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )
    rows = []
    for line in process.stdout.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or line.startswith("--hash="):
            continue
        if line.endswith("\\"):
            line = line[:-1].rstrip()
        name, separator, version = line.partition("==")
        if separator and " @ " not in name:
            normalized = version.split(";", 1)[0].strip().rstrip("\\").strip()
            rows.append(
                {
                    "bom-ref": f"{name}=={normalized}",
                    "name": name,
                    "version": normalized,
                    "type": "library",
                }
            )
    for workspace_dir in (root / "packages", root / "services"):
        if not workspace_dir.is_dir():
            continue
        for project_file in sorted(workspace_dir.glob("*/pyproject.toml")):
            project = tomllib.loads(project_file.read_text())["project"]
            name = project["name"]
            version = project["version"]
            rows.append(
                {
                    "bom-ref": f"{name}=={version}",
                    "name": name,
                    "version": version,
                    "type": "library",
                }
            )
    return rows


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    serial = str(uuid.uuid5(uuid.NAMESPACE_URL, "enterprise-ai-ops:m4:sbom"))
    document = {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "serialNumber": f"urn:uuid:{serial}",
        "version": 1,
        "metadata": {
            "component": {
                "type": "application",
                "name": "enterprise-ai-ops",
                "version": "0.1.0",
            }
        },
        "components": dependency_rows(root),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(document, sort_keys=True, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
