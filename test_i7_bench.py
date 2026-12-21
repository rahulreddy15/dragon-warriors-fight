"""Offline tests for the controller. Run python -m unittest test_i7_bench."""
from concurrent.futures import Future
from hashlib import sha256
from pathlib import Path
from subprocess import CompletedProcess
import tempfile
import unittest
from unittest.mock import patch

import i7_bench as b
from i7_cpu import primes


def ready(item):
    result = Future()
    result.set_result(item)
    return result


def reply(out=b"", err=b""):
    return CompletedProcess([], 0, out, err)


class Checks(unittest.TestCase):
    def test_work_and_targets(self):
        self.assertEqual(primes(0), 17984)
        self.assertEqual(b.HOSTS, ("dragon-warrior-3", "dragon-warrior-4"))
        with self.assertRaises(ValueError):
            b.preflight("dragon-warrior-1")

    def test_power_and_hardware(self):
        with patch.object(b, "ssh") as ssh:
            for cpu, power in [(b"i9-9880H", b"AC Power"), (b"i7-4850HQ", b"Battery Power")]:
                ssh.return_value = reply(cpu + b"\n11.7.11\n" + power)
                with self.assertRaises(RuntimeError):
                    b.preflight(b.HOSTS[0])
            ssh.return_value = reply(b"i7-4850HQ\n11.7.11\nNow drawing from 'AC Power'")
            self.assertEqual(b.preflight(b.HOSTS[0])["macos"], "11.7.11")

    def test_select_intel_asset(self):
        name = f"cpython-3.14.10+{b.TAG}-x86_64-apple-darwin-install_only.tar.gz"
        url = f"https://github.com/{b.PROJECT}/releases/download/{b.TAG}/" + name
        intel = dict(name=name, browser_download_url=url, digest="sha256:" + "a"*64)
        arm = dict(intel, name=name.replace("x86_64", "aarch64"))
        self.assertIsNone(b.python_asset([arm]))
        with patch.object(b, "fetch") as fetch:
            b.python_asset([arm, intel])
            fetch.assert_called_once_with(url, name, "a"*64)
            for change in ({"digest": None}, {"browser_download_url": "https://example.com/a"}):
                with self.assertRaises(ValueError):
                    b.python_asset([{**intel, **change}])

    def test_invalid_archive_never_used(self):
        with tempfile.TemporaryDirectory() as d, patch.object(b, "CACHE", Path(d)):
            with patch.object(b, "get_bytes", return_value=b"changed"):
                with self.assertRaises(ValueError):
                    b.fetch("https://example.com/a", "test.tar.gz", sha256(b"good").hexdigest())
            self.assertFalse(list(Path(d).iterdir()))

    def test_reuse_installed_python_without_upload(self):
        with patch.object(b, "ssh", return_value=reply(b"Python 3.14.10\n")) as ssh:
            self.assertIn("existing", b.setup_python(b.HOSTS[0], ".stage", None))
            self.assertEqual(ssh.call_count, 1)

    def test_video_decodes_full_frames(self):
        with patch.object(b, "checked") as ff:
            ff.return_value = reply(b"frame=2\nframe=240\r\n", b"Video: h264, yuv420p, 1280x720")
            self.assertEqual(b.validate_video("ffmpeg", Path("test.mov")), 240)
            for frames, info in [(b"frame=10", b"Video: 1280x720"), (b"frame=240", b"Video: 1920x1080")]:
                ff.return_value = reply(frames, info)
                with self.assertRaises(ValueError):
                    b.validate_video("ffmpeg", Path("test.mov"))

    def test_cpu_failure_keeps_video_and_cleans_stage(self):
        with tempfile.TemporaryDirectory() as d, patch.object(b, "ssh") as ssh:
            src = Path(d) / "sample.mp4"
            src.write_bytes(b"input")
            ssh.side_effect = [reply(), reply(), reply(err=b"real 2.00\nuser 0.4\nsys 0.1\n"), reply(b"movie"), reply()]
            row = {"errors": {}}
            host = b.HOSTS[1]
            with patch.object(b, "setup_python", side_effect=ValueError("test <error>")), \
                 patch.object(b, "validate_video", return_value=240):
                b.trial(host, row, None, ready(("ffmpeg", src)), Path(d))
            self.assertEqual(row["video"]["encode_fps"], 120.0)
            self.assertIn("python_cpu", row["errors"])
            self.assertIn(".dragon-bench-", ssh.call_args.args[1])
            b.report(Path(d), {host: row})
            self.assertIn("test &lt;error&gt;", (Path(d)/"report.html").read_text())
            self.assertTrue((Path(d)/"results.json").is_file())

    def test_both_unreachable_skip_downloads(self):
        with tempfile.TemporaryDirectory() as d, patch.object(b, "ROOT", Path(d)), \
             patch.object(b, "preflight", side_effect=RuntimeError("offline")), \
             patch.object(b, "python_download") as download, patch.object(b, "locate_ffmpeg") as locate:
            self.assertEqual(b.main(), 1)
            download.assert_not_called()
            locate.assert_not_called()


if __name__ == "__main__":
    unittest.main()
