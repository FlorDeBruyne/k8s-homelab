import subprocess
import unittest
from pathlib import Path


APP = Path(__file__).resolve().parents[1]


class ApiConfigWiringTest(unittest.TestCase):
    def test_given_api_config_secret_when_kustomization_is_inspected_then_it_is_included(self):
        sut = APP / "kustomization.yaml"
        secret = APP / "api-config.sops.yaml"
        self.assertTrue(secret.is_file())

        result = subprocess.run(
            ["ruby", "-ryaml", "-e", 'exit(YAML.load_file(ARGV[0]).fetch("resources").include?(ARGV[1]) ? 0 : 1)', str(sut), secret.name],
            capture_output=True,
            text=True,
        )

        self.assertEqual(result.returncode, 0, "API config secret must be a Kustomization resource")


if __name__ == "__main__":
    unittest.main()
