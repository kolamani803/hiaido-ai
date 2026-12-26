import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ReleaseEvidenceTests(unittest.TestCase):
    def test_generators_create_parseable_sbom_and_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            sbom_path = base / "sbom.json"
            manifest_path = base / "manifest.json"
            subprocess.run(  # noqa: S603
                [
                    sys.executable,
                    str(ROOT / "scripts" / "generate_sbom.py"),
                    "--output",
                    str(sbom_path),
                ],
                cwd=ROOT,
                check=True,
            )
            subprocess.run(  # noqa: S603
                [
                    sys.executable,
                    str(ROOT / "scripts" / "generate_release_evidence.py"),
                    "--output",
                    str(manifest_path),
                ],
                cwd=ROOT,
                check=True,
            )

            sbom = json.loads(sbom_path.read_text())
            manifest = json.loads(manifest_path.read_text())
            self.assertEqual(sbom["bomFormat"], "CycloneDX")
            self.assertGreater(len(sbom["components"]), 0)
            self.assertTrue(
                all("\\" not in component["version"] for component in sbom["components"])
            )
            self.assertIn(
                "enterprise-ai-ops-api",
                {component["name"] for component in sbom["components"]},
            )
            self.assertEqual(len(manifest["source_revision"]), 40)
            artifact_paths = {item["path"] for item in manifest["artifacts"]}
            self.assertIn("uv.lock", artifact_paths)
            self.assertIn("Dockerfile", artifact_paths)
            self.assertIn("render.yaml", artifact_paths)
            unsigned = {key: value for key, value in manifest.items() if key != "manifest_sha256"}
            encoded = json.dumps(
                unsigned,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
            self.assertEqual(
                manifest["manifest_sha256"],
                hashlib.sha256(encoded).hexdigest(),
            )


if __name__ == "__main__":
    unittest.main()
