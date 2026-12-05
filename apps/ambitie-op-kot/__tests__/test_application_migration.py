import json
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]


class ApplicationMigrationTest(unittest.TestCase):
    def test_given_flux_apps_when_rendered_then_application_migration_is_suspended(self):
        rendered = subprocess.run(
            ["kubectl", "kustomize", "apps"],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
        converted = subprocess.run(
            ["ruby", "-ryaml", "-rjson", "-e", "puts JSON.generate(YAML.load_stream(STDIN.read))"],
            input=rendered.stdout,
            check=True,
            capture_output=True,
            text=True,
        )
        resources = json.loads(converted.stdout)

        jobs = [
            item for item in resources
            if item["kind"] == "Job"
            and item["metadata"]["name"] == "ambitie-op-kot-migration"
            and item["metadata"].get("namespace") == "ambitie-op-kot"
        ]

        self.assertEqual(len(jobs), 1)
        self.assertTrue(jobs[0]["spec"]["suspend"])
        container = jobs[0]["spec"]["template"]["spec"]["containers"][0]
        self.assertEqual(container["command"], ["alembic", "upgrade", "head"])
        self.assertEqual(container["envFrom"][0]["secretRef"]["name"], "ambitie-op-kot-api-config")


if __name__ == "__main__":
    unittest.main()
