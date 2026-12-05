import json
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]


class ApplicationDatabaseTest(unittest.TestCase):
    def test_given_flux_apps_when_rendered_then_application_database_is_persistent_and_separate(self):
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
            item["metadata"]["name"]: item["spec"]
            for item in resources
            if item["kind"] == "Cluster" and item["metadata"].get("namespace") == "ambitie-op-kot"
        }

        self.assertIn("ambitie-op-kot-database", clusters)
        application = clusters["ambitie-op-kot-database"]
        metadata = clusters["airflow-metadata-database"]
        self.assertEqual(application["storage"], {"storageClass": "longhorn", "size": "10Gi"})
        self.assertEqual(application["bootstrap"]["initdb"]["database"], "ambitie_op_kot")
        self.assertEqual(application["bootstrap"]["initdb"]["secret"]["name"], "ambitie-op-kot-database-auth")
        self.assertNotEqual(application["bootstrap"]["initdb"]["secret"]["name"], metadata["bootstrap"]["initdb"]["secret"]["name"])


if __name__ == "__main__":
    unittest.main()
