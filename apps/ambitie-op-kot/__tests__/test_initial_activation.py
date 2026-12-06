import json
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]


class InitialActivationTest(unittest.TestCase):
    def test_given_api_activation_when_rendered_then_one_api_replica_and_suspended_airflow_are_configured(self):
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

        deployment = next(item for item in resources if item["kind"] == "Deployment" and item["metadata"]["name"] == "ambitie-op-kot-api")
        release = next(item for item in resources if item["kind"] == "HelmRelease" and item["metadata"]["name"] == "airflow")

        self.assertEqual(deployment["spec"]["replicas"], 1)
        self.assertTrue(release["spec"]["suspend"])


if __name__ == "__main__":
    unittest.main()
