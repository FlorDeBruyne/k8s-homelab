import json
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]


class DatabaseSeparationTest(unittest.TestCase):
    def test_given_flux_apps_when_rendered_then_airflow_metadata_has_separate_database_cluster(self):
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

        clusters = {
            item["metadata"]["name"]: item["spec"]["bootstrap"]["initdb"]
            for item in resources
            if item["kind"] == "Cluster" and item["metadata"].get("namespace") == "ambitie-op-kot"
        }

        self.assertIn("airflow-metadata-database", clusters)
        self.assertEqual(clusters["airflow-metadata-database"]["database"], "airflow")
        self.assertEqual(clusters["airflow-metadata-database"]["secret"]["name"], "airflow-metadata-database-auth")


if __name__ == "__main__":
    unittest.main()
