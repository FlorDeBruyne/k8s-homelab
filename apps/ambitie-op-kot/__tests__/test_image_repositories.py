import json
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]


class ImageRepositoriesTest(unittest.TestCase):
    def test_given_suspended_deployment_then_images_use_approved_registry_repositories(self):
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
        api = next(item for item in resources if item["kind"] == "Deployment" and item["metadata"]["name"] == "ambitie-op-kot-api")
        migration = next(item for item in resources if item["kind"] == "Job" and item["metadata"]["name"] == "ambitie-op-kot-migration")
        airflow = next(item for item in resources if item["kind"] == "HelmRelease" and item["metadata"]["name"] == "airflow")

        api_image = api["spec"]["template"]["spec"]["containers"][0]["image"]
        migration_image = migration["spec"]["template"]["spec"]["containers"][0]["image"]
        self.assertRegex(api_image, r"^ghcr\.io/supavit-bv/ambitie-op-kot-backend[:@]")
        self.assertEqual(migration_image, api_image)
        self.assertEqual(airflow["spec"]["values"]["defaultAirflowRepository"], "ghcr.io/supavit-bv/ambitie-op-kot-airflow")


if __name__ == "__main__":
    unittest.main()
