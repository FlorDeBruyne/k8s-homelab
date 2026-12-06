import json
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]


class ScraperDatabaseRoleTest(unittest.TestCase):
    def test_given_application_cluster_when_reconciled_then_scraper_is_a_restricted_login(self):
        manifest = ROOT / "apps/ambitie-op-kot/application-database.yaml"

        result = subprocess.run(
            ["ruby", "-ryaml", "-rjson", "-e", "puts JSON.generate(YAML.load_file(ARGV[0]))", str(manifest)],
            check=True,
            capture_output=True,
            text=True,
        )
        cluster = json.loads(result.stdout)

        self.assertEqual(
            cluster["spec"].get("managed", {}).get("roles"),
            [{
                "name": "ambitie_scraper",
                "ensure": "present",
                "login": True,
                "superuser": False,
                "createdb": False,
                "createrole": False,
                "replication": False,
                "bypassrls": False,
                "passwordSecret": {"name": "airflow-application-database"},
            }],
        )


if __name__ == "__main__":
    unittest.main()
