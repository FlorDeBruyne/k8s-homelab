import json
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]


class ApiOriginTest(unittest.TestCase):
    def test_given_public_frontend_when_api_starts_then_production_origin_is_allowed(self):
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
        variables = {entry["name"]: entry["value"] for entry in container.get("env", []) if "value" in entry}

        self.assertIn("https://jongondernemend.be", json.loads(variables.get("BACKEND_CORS_ORIGINS", "[]")))


if __name__ == "__main__":
    unittest.main()
