import json
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]


class DatabaseAuthWiringTest(unittest.TestCase):
    def test_given_airflow_secrets_when_kustomization_is_read_then_all_five_are_referenced(self):
        expected = {
            "airflow-metadata-connection.sops.yaml",
            "airflow-application-database.sops.yaml",
            "airflow-fernet-key.sops.yaml",
            "airflow-jwt-secret.sops.yaml",
            "airflow-api-secret.sops.yaml",
        }

        result = subprocess.run(
            ["ruby", "-ryaml", "-rjson", "-e", 'puts JSON.generate(YAML.load_file(ARGV[0]).fetch("resources"))', "apps/ambitie-op-kot/kustomization.yaml"],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )

        self.assertEqual(result.returncode, 0, "Kustomization could not be inspected")
        self.assertTrue(expected.issubset(set(json.loads(result.stdout))))

    def test_given_flux_apps_when_rendered_then_both_database_auth_secrets_are_included(self):
        rendered = subprocess.run(
            ["kubectl", "kustomize", "apps"],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(rendered.returncode, 0, "Kustomize rendering failed")
        converted = subprocess.run(
            [
                "ruby",
                "-ryaml",
                "-rjson",
                "-e",
                'puts JSON.generate(YAML.load_stream(STDIN.read).select { |item| item["kind"] == "Secret" }.map { |item| [item.dig("metadata", "namespace"), item.dig("metadata", "name")] })',
            ],
            input=rendered.stdout,
            capture_output=True,
            text=True,
        )
        self.assertEqual(converted.returncode, 0, "Rendered manifests could not be inspected")
        secrets = json.loads(converted.stdout)

        self.assertIn(["ambitie-op-kot", "ambitie-op-kot-database-auth"], secrets)
        self.assertIn(["ambitie-op-kot", "airflow-metadata-database-auth"], secrets)


if __name__ == "__main__":
    unittest.main()
