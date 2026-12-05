import json
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]


class ApiHealthTest(unittest.TestCase):
    def test_given_api_pod_when_not_healthy_then_service_does_not_send_traffic(self):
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

        container = deployment["spec"]["template"]["spec"]["containers"][0]

        self.assertEqual(container.get("readinessProbe", {}).get("httpGet"), {"path": "/health", "port": 8000})


if __name__ == "__main__":
    unittest.main()
