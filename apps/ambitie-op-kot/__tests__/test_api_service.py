import json
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]


class ApiServiceTest(unittest.TestCase):
    def test_given_flux_apps_when_rendered_then_api_service_selects_backend_pods(self):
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

        services = [item for item in resources if item["kind"] == "Service" and item["metadata"]["name"] == "ambitie-op-kot-api" and item["metadata"].get("namespace") == "ambitie-op-kot"]
        deployments = [item for item in resources if item["kind"] == "Deployment" and item["metadata"]["name"] == "ambitie-op-kot-api" and item["metadata"].get("namespace") == "ambitie-op-kot"]

        self.assertEqual(len(services), 1)
        self.assertEqual(len(deployments), 1)
        self.assertEqual(services[0]["spec"]["selector"], deployments[0]["spec"]["template"]["metadata"]["labels"])
        self.assertEqual(services[0]["spec"]["ports"][0]["port"], 8000)
        self.assertEqual(services[0]["spec"]["ports"][0]["targetPort"], 8000)


if __name__ == "__main__":
    unittest.main()
