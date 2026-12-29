import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]


def render():
    rendered = subprocess.run(
        ["kubectl", "kustomize", "apps"], cwd=ROOT, check=True, capture_output=True, text=True
    )
    converted = subprocess.run(
        ["ruby", "-ryaml", "-rjson", "-e", "puts JSON.generate(YAML.load_stream(STDIN.read))"],
        input=rendered.stdout, check=True, capture_output=True, text=True,
    )
    return json.loads(converted.stdout)


class BookOrbitResourcesTest(unittest.TestCase):
    def setUp(self):
        self.resources = [r for r in render() if r.get("metadata", {}).get("namespace") == "bookorbit"]

    def find(self, kind, name):
        return next(r for r in self.resources if r["kind"] == kind and r["metadata"]["name"] == name)

    def run_archiver(self, incoming):
        commands = incoming.parent / "commands"
        commands.mkdir()
        for name, script in {"apk": "exit 0", "rsync": "cat"}.items():
            path = commands / name
            path.write_text(f"#!/bin/sh\n{script}\n", encoding="utf-8")
            path.chmod(0o755)
        job = self.find("CronJob", "bookorbit-archiver")["spec"]["jobTemplate"]["spec"]
        container, = job["template"]["spec"]["containers"]
        arguments = [argument.replace("/incoming", str(incoming)) for argument in container["args"]]
        return subprocess.run(
            [*container["command"], *arguments],
            env=os.environ | {"PATH": f"{commands}:{os.environ['PATH']}"},
            check=True, capture_output=True,
        ).stdout

    def test_given_flux_apps_when_rendered_then_library_is_read_only_nfs_on_the_nas(self):
        volumes = [
            r for r in render() if r["kind"] == "PersistentVolume" and r["metadata"]["name"] == "bookorbit-books"
        ]
        self.assertEqual(len(volumes), 1)
        spec = volumes[0]["spec"]
        self.assertEqual(spec["nfs"]["server"], "192.168.100.208")
        self.assertTrue(spec["nfs"]["readOnly"])
        self.assertEqual(spec["accessModes"], ["ReadOnlyMany"])

        pod = self.find("Deployment", "bookorbit")["spec"]["template"]["spec"]
        mount = next(m for m in pod["containers"][0]["volumeMounts"] if m["mountPath"] == "/books")
        self.assertTrue(mount["readOnly"])

    def test_given_flux_apps_when_rendered_then_database_and_app_data_are_on_longhorn(self):
        postgres = self.find("StatefulSet", "bookorbit-postgres")
        claim = postgres["spec"]["volumeClaimTemplates"][0]["spec"]
        self.assertEqual(claim["storageClassName"], "longhorn")
        self.assertIn("pgvector", postgres["spec"]["template"]["spec"]["containers"][0]["image"])
        self.assertEqual(self.find("PersistentVolumeClaim", "bookorbit-data")["spec"]["storageClassName"], "longhorn")

    def test_given_flux_apps_when_rendered_then_secrets_come_from_the_encrypted_secret(self):
        env = self.find("Deployment", "bookorbit")["spec"]["template"]["spec"]["containers"][0]["env"]
        by_name = {e["name"]: e for e in env}
        for name in ("POSTGRES_PASSWORD", "JWT_SECRET", "SETUP_BOOTSTRAP_TOKEN"):
            self.assertEqual(by_name[name]["valueFrom"]["secretKeyRef"]["name"], "bookorbit-secrets")

    def test_given_flux_apps_when_rendered_then_app_image_uses_ghcr_tag_without_v_prefix(self):
        image = self.find("Deployment", "bookorbit")["spec"]["template"]["spec"]["containers"][0]["image"]
        self.assertRegex(image, r"^ghcr\.io/bookorbit/bookorbit:\d+\.\d+\.\d+$")

    def test_given_flux_apps_when_rendered_then_app_url_names_the_direct_nodeport(self):
        env = self.find("Deployment", "bookorbit")["spec"]["template"]["spec"]["containers"][0]["env"]
        app_url = next(e["value"] for e in env if e["name"] == "APP_URL")
        self.assertEqual(app_url, "http://bookorbit.homelab.local:30300")

    def test_given_flux_apps_when_rendered_then_book_radar_download_client_shares_downloads_with_the_app(self):
        pod = self.find("Deployment", "bookorbit")["spec"]["template"]["spec"]
        containers = {c["name"]: c for c in pod["containers"]}
        self.assertEqual(set(containers), {"bookorbit", "qbittorrent"})
        for name in ("bookorbit", "qbittorrent"):
            mounts = {m["mountPath"]: m["name"] for m in containers[name]["volumeMounts"]}
            self.assertEqual(mounts["/downloads"], "downloads")
        self.assertEqual(self.find("PersistentVolumeClaim", "bookorbit-downloads")["spec"]["storageClassName"], "longhorn")
        self.assertRegex(containers["qbittorrent"]["image"], r":\d+\.\d+\.\d+$")

    def test_given_flux_apps_when_rendered_then_qbittorrent_runs_its_webui_init_script_for_the_ingress(self):
        pod = self.find("Deployment", "bookorbit")["spec"]["template"]["spec"]
        qbit = next(c for c in pod["containers"] if c["name"] == "qbittorrent")
        mount = next(m for m in qbit["volumeMounts"] if m["mountPath"] == "/custom-cont-init.d")
        volume = next(v for v in pod["volumes"] if v["name"] == mount["name"])
        self.assertEqual(volume["configMap"]["defaultMode"], 0o755)
        configmap = next(
            r for r in self.resources
            if r["kind"] == "ConfigMap" and r["metadata"]["name"] == volume["configMap"]["name"]
        )
        script = configmap["data"]["10-webui.sh"]
        self.assertIn("HostHeaderValidation=false", script)
        self.assertIn("SecureCookie=false", script)

    def test_given_flux_apps_when_rendered_then_incoming_volume_is_made_writable_for_the_app_user(self):
        pod = self.find("Deployment", "bookorbit")["spec"]["template"]["spec"]
        init = pod["initContainers"][0]
        self.assertEqual(init["command"], ["chown", "1000:1000", "/incoming"])
        self.assertEqual([m["name"] for m in init["volumeMounts"]], ["incoming"])

    def test_given_flux_apps_when_rendered_then_request_encryption_key_comes_from_its_own_secret(self):
        env = self.find("Deployment", "bookorbit")["spec"]["template"]["spec"]["containers"][0]["env"]
        key = next(e for e in env if e["name"] == "BOOK_REQUEST_ENCRYPTION_KEY")
        self.assertEqual(key["valueFrom"]["secretKeyRef"]["name"], "bookorbit-request-key")

    def test_given_flux_apps_when_rendered_then_prowlarr_is_pinned_and_reachable_in_namespace(self):
        image = self.find("Deployment", "prowlarr")["spec"]["template"]["spec"]["containers"][0]["image"]
        self.assertRegex(image, r"^ghcr\.io/linuxserver/prowlarr:\d+\.\d+\.\d+$")
        self.assertEqual(self.find("Service", "prowlarr")["spec"]["ports"][0]["port"], 9696)

    def test_given_flux_apps_when_rendered_then_ingress_buffers_are_large_enough_for_kobo_sync_headers(self):
        annotations = self.find("Ingress", "bookorbit")["metadata"]["annotations"]
        self.assertEqual(annotations["nginx.ingress.kubernetes.io/proxy-buffer-size"], "128k")
        self.assertEqual(annotations["nginx.ingress.kubernetes.io/proxy-buffers-number"], "4")

    def test_given_flux_apps_when_rendered_then_direct_nodeport_matches_the_app_url_port(self):
        service = self.find("Service", "bookorbit-direct")["spec"]
        self.assertEqual(service["type"], "NodePort")
        self.assertEqual(service["selector"], {"app": "bookorbit"})
        self.assertEqual(service["ports"][0]["nodePort"], 30300)
        self.assertEqual(service["ports"][0]["targetPort"], 3000)

    def test_given_flux_apps_when_rendered_then_ingress_routes_to_the_app(self):
        rules = self.find("Ingress", "bookorbit")["spec"]["rules"]
        backend = rules[0]["http"]["paths"][0]["backend"]["service"]
        self.assertEqual(rules[0]["host"], "bookorbit.homelab.local")
        self.assertEqual(backend, {"name": "bookorbit", "port": {"number": 3000}})

    def test_given_flux_apps_when_rendered_then_morning_newspaper_is_a_suspended_job_on_the_incoming_volume(self):
        cronjob = next(
            (r for r in self.resources if r["kind"] == "CronJob" and r["metadata"]["name"] == "morning-newspaper"),
            None,
        )

        self.assertIsNotNone(cronjob, "The BookOrbit Kustomization must install the newspaper pilot template")
        schedule = cronjob["spec"]
        self.assertEqual((schedule["schedule"], schedule["timeZone"]), ("0 6 * * *", "Europe/Brussels"))
        self.assertTrue(schedule["suspend"])
        self.assertEqual(schedule["concurrencyPolicy"], "Forbid")
        job = schedule["jobTemplate"]["spec"]
        self.assertEqual(job["backoffLimit"], 1)
        self.assertGreater(job["activeDeadlineSeconds"], 0)
        pod = job["template"]["spec"]
        self.assertEqual(pod["restartPolicy"], "Never")
        self.assertIs(pod["automountServiceAccountToken"], False)
        self.assertEqual(pod["imagePullSecrets"], [{"name": "morning-newspaper-ghcr"}])
        secret = self.find("Secret", "morning-newspaper-ghcr")
        self.assertEqual(secret["type"], "kubernetes.io/dockerconfigjson")
        affinity = pod["affinity"]["podAffinity"]["requiredDuringSchedulingIgnoredDuringExecution"][0]
        self.assertEqual(affinity["topologyKey"], "kubernetes.io/hostname")
        self.assertEqual(affinity["labelSelector"]["matchLabels"], {"app": "bookorbit"})
        security = pod["securityContext"]
        self.assertEqual((security["runAsUser"], security["runAsGroup"]), (1000, 1000))
        self.assertTrue(security["runAsNonRoot"])
        self.assertEqual(security["seccompProfile"]["type"], "RuntimeDefault")

        container, = pod["containers"]
        self.assertRegex(container["image"], r"^ghcr\.io/flordebruyne/morning-newspaper:sha-[0-9a-f]{40}$")
        self.assertEqual(container["imagePullPolicy"], "Always")
        self.assertTrue(container["securityContext"]["readOnlyRootFilesystem"])
        self.assertIs(container["securityContext"]["allowPrivilegeEscalation"], False)
        self.assertEqual(container["securityContext"]["capabilities"]["drop"], ["ALL"])
        mount, = container["volumeMounts"]
        self.assertEqual(mount["mountPath"], "/incoming")
        self.assertFalse(mount.get("readOnly", False))
        volume, = pod["volumes"]
        self.assertEqual(volume["name"], mount["name"])
        self.assertEqual(volume["persistentVolumeClaim"]["claimName"], "bookorbit-incoming")

    def test_given_an_empty_incoming_volume_when_the_pilot_runs_then_it_writes_a_book_in_its_own_edition_folder(self):
        working_directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        incoming = working_directory / "incoming"
        incoming.mkdir()
        newspaper = working_directory / "morning-newspaper"
        newspaper.write_text('#!/bin/sh -e\nprintf "%s\\n" "$1"\ntouch "$2"\n', encoding="utf-8")
        newspaper.chmod(0o755)
        job = self.find("CronJob", "morning-newspaper")["spec"]["jobTemplate"]["spec"]
        container, = job["template"]["spec"]["containers"]
        command = container.get("command")

        self.assertTrue(command, "The job must create the edition folder and run the newspaper CLI")
        result = subprocess.run(
            [*command, *(argument.replace("/incoming", str(incoming)) for argument in container["args"])],
            env=os.environ | {"PATH": f"{working_directory}:{os.environ['PATH']}"},
            check=True, capture_output=True, text=True,
        )

        self.assertEqual(result.stdout.strip(), "/app/examples/cluster-test.json")
        output = incoming / "morning-newspaper/cluster-test-2000-01-15/Morning-newspaper-cluster-test.epub"
        self.assertTrue(output.is_file())

    def test_given_flux_apps_when_rendered_then_archiver_moves_local_books_to_the_nas(self):
        job = self.find("CronJob", "bookorbit-archiver")["spec"]
        pod = job["jobTemplate"]["spec"]["template"]["spec"]
        script = " ".join(pod["containers"][0]["args"])
        self.assertIn("--remove-source-files", script)
        self.assertEqual(job["concurrencyPolicy"], "Forbid")
        self.assertEqual((job["schedule"], job["timeZone"]), ("0 * * * *", "Europe/Brussels"))
        affinity = pod["affinity"]["podAffinity"]["requiredDuringSchedulingIgnoredDuringExecution"][0]
        self.assertEqual(affinity["labelSelector"]["matchLabels"], {"app": "bookorbit"})
        claims = {v["name"]: v["persistentVolumeClaim"]["claimName"] for v in pod["volumes"]}
        self.assertEqual(claims, {"incoming": "bookorbit-incoming", "books": "bookorbit-books-archive"})

        archive = next(
            r for r in render() if r["kind"] == "PersistentVolume" and r["metadata"]["name"] == "bookorbit-books-archive"
        )
        self.assertFalse(archive["spec"]["nfs"].get("readOnly", False))
        self.assertEqual(archive["spec"]["nfs"]["path"], "/mnt/nas01/files/books")

        app = self.find("Deployment", "bookorbit")["spec"]["template"]["spec"]
        self.assertIn("/incoming", [m["mountPath"] for m in app["containers"][0]["volumeMounts"]])

    def test_given_old_incoming_books_when_archiving_then_only_the_newspaper_subtree_is_excluded(self):
        incoming = Path(self.enterContext(tempfile.TemporaryDirectory())) / "incoming"
        pilot = incoming / "morning-newspaper/cluster-test-2000-01-15/Morning-newspaper-cluster-test.epub"
        normal = incoming / "morning-newspaper-backup/morning-newspaper/Another book.epub"
        for book in (pilot, normal):
            book.parent.mkdir(parents=True)
            book.touch()
            os.utime(book, (0, 0))

        selected = self.run_archiver(incoming)

        self.assertEqual(selected, b"./morning-newspaper-backup/morning-newspaper/Another book.epub\0")

    def test_given_old_empty_folders_when_cleaning_up_then_only_the_newspaper_subtree_is_preserved(self):
        for protected in ("morning-newspaper", "morning-newspaper/cluster-test-2000-01-15"):
            with self.subTest(protected=protected), tempfile.TemporaryDirectory() as directory:
                incoming = Path(directory) / "incoming"
                pilot = incoming / protected
                normal = incoming / "morning-newspaper-backup/morning-newspaper"
                for folder in (pilot, normal):
                    folder.mkdir(parents=True)
                    os.utime(folder, (0, 0))

                self.run_archiver(incoming)

                self.assertTrue(pilot.is_dir())
                self.assertFalse(normal.exists())


if __name__ == "__main__":
    unittest.main()
