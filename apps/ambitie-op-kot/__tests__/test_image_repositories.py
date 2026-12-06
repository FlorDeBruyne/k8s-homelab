import json
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]


class ImageRepositoriesTest(unittest.TestCase):
    def test_given_private_airflow_when_release_is_rendered_then_chart_receives_the_registry_secret(self):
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
        airflow = next(item for item in resources if item["kind"] == "HelmRelease" and item["metadata"]["name"] == "airflow")

        self.assertIn({"name": "ambitie-op-kot-ghcr"}, airflow["spec"]["values"].get("imagePullSecrets", []))

    def test_given_private_backend_when_migration_is_rendered_then_it_references_the_registry_secret(self):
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
        migration = next(item for item in resources if item["kind"] == "Job" and item["metadata"]["name"] == "ambitie-op-kot-migration")

        self.assertIn({"name": "ambitie-op-kot-ghcr"}, migration["spec"]["template"]["spec"].get("imagePullSecrets", []))

    def test_given_private_backend_when_api_is_rendered_then_it_references_the_registry_secret(self):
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

        self.assertIn({"name": "ambitie-op-kot-ghcr"}, api["spec"]["template"]["spec"].get("imagePullSecrets", []))

    def test_given_published_airflow_when_rendered_then_release_selects_its_digest(self):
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
        airflow = next(item for item in resources if item["kind"] == "HelmRelease" and item["metadata"]["name"] == "airflow")

        self.assertEqual(airflow["spec"]["values"]["defaultAirflowDigest"], "sha256:e975ad442fba5752ebe46f81798aa923e69aa8e9b99417749dc663df8f1e6be1")

    def test_given_published_backend_when_rendered_then_api_and_migration_use_its_digest(self):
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

        expected = "ghcr.io/supavit-bv/ambitie-op-kot-backend@sha256:ae389f96a53e1bdc1b9a2a76edab4c30e260e48b892b2efecd7294befd160582"
        self.assertEqual(api["spec"]["template"]["spec"]["containers"][0]["image"], expected)
        self.assertEqual(migration["spec"]["template"]["spec"]["containers"][0]["image"], expected)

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
