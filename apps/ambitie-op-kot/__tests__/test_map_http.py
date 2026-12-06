import subprocess
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path


MAP_DIRECTORY = Path(__file__).resolve().parents[1]
IMAGE = "nginxinc/nginx-unprivileged:1.27.5-alpine"


class MapHttpTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        Path(self.directory.name, "ghent.pmtiles").write_bytes(b"0123456789")
        command = ["docker", "run", "-d", "--rm", "--read-only", "--tmpfs", "/tmp",
                   "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "-p", "127.0.0.1::8080",
                   "-v", f"{self.directory.name}:/usr/share/nginx/html:ro"]
        config = MAP_DIRECTORY / "map-nginx.conf"
        if config.exists():
            command += ["-v", f"{config}:/etc/nginx/conf.d/default.conf:ro"]
        container = subprocess.check_output(command + [IMAGE], text=True).strip()
        self.addCleanup(subprocess.run, ["docker", "rm", "-f", container], check=True, capture_output=True)
        self.address = subprocess.check_output(["docker", "port", container, "8080/tcp"], text=True).strip()

    def request(self, method="GET", headers=None, path="/ghent.pmtiles"):
        request = urllib.request.Request(f"http://{self.address}{path}", method=method, headers=headers or {})
        for attempt in range(40):
            try:
                return urllib.request.urlopen(request, timeout=1)
            except urllib.error.HTTPError:
                raise
            except urllib.error.URLError:
                if attempt == 39:
                    raise
                time.sleep(0.1)

    def test_browser_can_read_archive_range(self):
        with self.request(headers={"Origin": "https://jongondernemend.be", "Range": "bytes=0-3"}) as response:
            self.assertEqual(response.status, 206)
            self.assertEqual(response.read(), b"0123")
            self.assertEqual(response.headers["Content-Range"], "bytes 0-3/10")
            self.assertEqual(response.headers["Access-Control-Allow-Origin"], "https://jongondernemend.be")

    def test_browser_can_preflight_conditional_ranges(self):
        headers = {
            "Origin": "https://jongondernemend.be",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "range,if-match",
        }
        with self.request(method="OPTIONS", headers=headers) as response:
            self.assertEqual(response.status, 204)
            self.assertEqual(response.headers["Access-Control-Allow-Origin"], "https://jongondernemend.be")
            self.assertIn("If-Match", response.headers["Access-Control-Allow-Headers"])
            self.assertIn("GET", response.headers["Access-Control-Allow-Methods"])

    def test_only_the_map_archive_is_exposed(self):
        Path(self.directory.name, "private.txt").write_text("private")
        for path in ("/", "/private.txt", "/ghent.pmtiles/anything"):
            with self.subTest(path=path):
                with self.assertRaises(urllib.error.HTTPError) as error:
                    self.request(path=path)
                self.assertEqual(error.exception.code, 404)
                error.exception.close()

    def test_archive_cannot_be_modified_over_http(self):
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.request(method="PUT")
        self.assertEqual(error.exception.code, 405)
        error.exception.close()

    def test_versioned_archive_exposes_etag_for_conditional_requests(self):
        Path(self.directory.name, "ghent-20261206.pmtiles").write_bytes(b"0123456789")
        path = "/ghent-20261206.pmtiles"
        with self.request(path=path, headers={"Origin": "https://jongondernemend.be", "Range": "bytes=0-3"}) as response:
            etag = response.headers["ETag"]
            self.assertTrue(etag)
            self.assertIn("ETag", response.headers["Access-Control-Expose-Headers"])
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.request(path=path, headers={"If-Match": '"incorrect"', "Range": "bytes=0-3"})
        self.assertEqual(error.exception.code, 412)
        error.exception.close()


if __name__ == "__main__":
    unittest.main()
