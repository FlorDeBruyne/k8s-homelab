import json
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]


class MapResourcesTest(unittest.TestCase):
    def test_map_route_selects_a_workload_with_persistent_storage(self):
        rendered = subprocess.run(
            ["kubectl", "kustomize", "apps"], cwd=ROOT, check=True, capture_output=True, text=True
        )
        converted = subprocess.run(
            ["ruby", "-ryaml", "-rjson", "-e", "puts JSON.generate(YAML.load_stream(STDIN.read))"],
            input=rendered.stdout, check=True, capture_output=True, text=True
        )
        resources = json.loads(converted.stdout)
        route = next(
            (item for item in resources if item["kind"] == "Ingress"
             and any(rule.get("host") == "maps.jongondernemend.be" for rule in item["spec"]["rules"])),
            None,
        )
        self.assertIsNotNone(route, "map hostname must be routed")
        service_name = route["spec"]["rules"][0]["http"]["paths"][0]["backend"]["service"]["name"]
        service = next(item for item in resources if item["kind"] == "Service" and item["metadata"]["name"] == service_name)
        deployment = next(item for item in resources if item["kind"] == "Deployment" and item["metadata"]["name"] == service_name)
        self.assertEqual(service["spec"]["selector"], deployment["spec"]["template"]["metadata"]["labels"])
        claims = [volume["persistentVolumeClaim"]["claimName"] for volume in deployment["spec"]["template"]["spec"]["volumes"] if "persistentVolumeClaim" in volume]
        self.assertTrue(any(item["kind"] == "PersistentVolumeClaim" and item["metadata"]["name"] in claims for item in resources))

    def test_map_server_runs_without_privilege_and_with_read_only_root(self):
        rendered = subprocess.run(
            ["kubectl", "kustomize", "apps"], cwd=ROOT, check=True, capture_output=True, text=True
        )
        converted = subprocess.run(
            ["ruby", "-ryaml", "-rjson", "-e", "puts JSON.generate(YAML.load_stream(STDIN.read))"],
            input=rendered.stdout, check=True, capture_output=True, text=True
        )
        resources = json.loads(converted.stdout)
        deployment = next(item for item in resources if item["kind"] == "Deployment" and item["metadata"]["name"] == "ambitie-op-kot-map")
        pod = deployment["spec"]["template"]["spec"]
        security = pod["containers"][0].get("securityContext", {})
        self.assertTrue(security.get("runAsNonRoot"))
        self.assertTrue(security.get("readOnlyRootFilesystem"))
        self.assertFalse(security.get("allowPrivilegeEscalation", True))
        self.assertIn("ALL", security.get("capabilities", {}).get("drop", []))

    def test_manual_upload_pod_uses_map_claim_and_colocates_with_server(self):
        source = ROOT / "apps/ambitie-op-kot/map-upload-pod.yaml"
        self.assertTrue(source.exists(), "a manual upload pod must be provided")
        converted = subprocess.run(
            ["ruby", "-ryaml", "-rjson", "-e", "puts JSON.generate(YAML.load_file(ARGV[0]))", str(source)],
            check=True, capture_output=True, text=True
        )
        pod = json.loads(converted.stdout)
        self.assertEqual(pod["kind"], "Pod")
        self.assertEqual(pod["metadata"]["namespace"], "ambitie-op-kot")
        self.assertEqual(pod["spec"]["volumes"][0]["persistentVolumeClaim"]["claimName"], "ambitie-op-kot-map")
        affinity = pod["spec"]["affinity"]["podAffinity"]["requiredDuringSchedulingIgnoredDuringExecution"][0]
        self.assertEqual(affinity["labelSelector"]["matchLabels"], {"app": "ambitie-op-kot-map"})
        self.assertEqual(affinity["topologyKey"], "kubernetes.io/hostname")
        self.assertEqual(pod["spec"]["restartPolicy"], "Never")

    def test_map_server_health_checks_its_listening_port(self):
        rendered = subprocess.run(
            ["kubectl", "kustomize", "apps"], cwd=ROOT, check=True, capture_output=True, text=True
        )
        converted = subprocess.run(
            ["ruby", "-ryaml", "-rjson", "-e", "puts JSON.generate(YAML.load_stream(STDIN.read))"],
            input=rendered.stdout, check=True, capture_output=True, text=True
        )
        resources = json.loads(converted.stdout)
        deployment = next(item for item in resources if item["kind"] == "Deployment" and item["metadata"]["name"] == "ambitie-op-kot-map")
        container = deployment["spec"]["template"]["spec"]["containers"][0]
        self.assertEqual(container.get("readinessProbe", {}).get("tcpSocket", {}).get("port"), 8080)
        self.assertEqual(container.get("livenessProbe", {}).get("tcpSocket", {}).get("port"), 8080)


if __name__ == "__main__":
    unittest.main()
