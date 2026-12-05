import json
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]


class AirflowApplicationDatabaseTest(unittest.TestCase):
    def test_given_airflow_release_when_rendered_then_scraper_database_uses_chart_secret_binding(self):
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
        release = next(item for item in resources if item["kind"] == "HelmRelease" and item["metadata"]["name"] == "airflow")

        bindings = release["spec"]["values"].get("secret", [])

        self.assertIn({"envName": "DATABASE_URL", "secretName": "airflow-application-database", "secretKey": "DATABASE_URL"}, bindings)


if __name__ == "__main__":
    unittest.main()
