import json
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]


class AirflowTriggererStorageTest(unittest.TestCase):
    def test_given_airflow_release_when_rendered_then_triggerer_logs_use_homelab_storage(self):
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

        persistence = release["spec"]["values"].get("triggerer", {}).get("persistence", {})

        self.assertEqual(persistence.get("size"), "10Gi")
        self.assertEqual(persistence.get("storageClassName"), "longhorn")


if __name__ == "__main__":
    unittest.main()
