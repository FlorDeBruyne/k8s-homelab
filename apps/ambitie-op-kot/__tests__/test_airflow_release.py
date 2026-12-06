import json
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]


class AirflowReleaseTest(unittest.TestCase):
    def test_given_flux_apps_when_rendered_then_airflow_uses_private_chart_configuration(self):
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

        releases = [
            item for item in resources
            if item["kind"] == "HelmRelease"
            and item["metadata"]["name"] == "airflow"
            and item["metadata"].get("namespace") == "ambitie-op-kot"
        ]

        self.assertEqual(len(releases), 1)
        release = releases[0]["spec"]
        self.assertFalse(release["suspend"])
        for action in ("install", "upgrade"):
            with self.subTest(action=action):
                self.assertTrue(release.get(action, {}).get("disableWait", False))
                self.assertFalse(release.get(action, {}).get("disableHooks", False))
        self.assertEqual(release["chart"]["spec"]["chart"], "airflow")
        self.assertTrue(release["values"].get("migrateDatabaseJob", {}).get("useHelmHooks", True))
        self.assertEqual(release["values"]["data"]["metadataSecretName"], "airflow-metadata-connection")
        self.assertFalse(release["values"]["ingress"]["apiServer"]["enabled"])
        self.assertFalse(release["values"]["createUserJob"]["enabled"])
        core = release["values"]["config"]["core"]
        self.assertEqual(core["dags_are_paused_at_creation"], "True")
        self.assertNotIn("auth_manager", core)
        self.assertNotIn("simple_auth_manager_all_admins", core)
        self.assertEqual(release["values"]["executor"], "LocalExecutor")
        self.assertEqual(release["values"]["airflowVersion"], "3.3.2")


if __name__ == "__main__":
    unittest.main()
