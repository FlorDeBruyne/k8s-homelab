import subprocess
import unittest
from pathlib import Path


APP = Path(__file__).resolve().parents[1]


class GhcrPullSecretWiringTest(unittest.TestCase):
    def test_given_ghcr_secret_when_kustomization_is_inspected_then_it_is_included(self):
        secret = APP / "ghcr-pull-secret.sops.yaml"
        self.assertTrue(secret.is_file())

        result = subprocess.run(
            ["ruby", "-ryaml", "-e", 'exit(YAML.load_file(ARGV[0]).fetch("resources").include?(ARGV[1]) ? 0 : 1)', str(APP / "kustomization.yaml"), secret.name],
            capture_output=True,
            text=True,
        )

        self.assertEqual(result.returncode, 0, "GHCR pull secret must be a Kustomization resource")


if __name__ == "__main__":
    unittest.main()
