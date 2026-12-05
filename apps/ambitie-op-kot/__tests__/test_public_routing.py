import json
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]


class PublicRoutingTest(unittest.TestCase):
    def test_given_flux_apps_when_rendered_then_public_api_routes_to_backend(self):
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

        routes = [
            path["backend"]["service"]
            for resource in resources
            if resource.get("kind") == "Ingress"
            for rule in resource["spec"]["rules"]
            if rule.get("host") == "api.jongondernemend.be"
            for path in rule["http"]["paths"]
            if path["path"] == "/" and path["pathType"] == "Prefix"
        ]

        self.assertEqual(routes, [{"name": "ambitie-op-kot-api", "port": {"number": 8000}}])


if __name__ == "__main__":
    unittest.main()
