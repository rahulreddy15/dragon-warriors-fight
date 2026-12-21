"""Offline tests for the controller. Run python -m unittest test_i7_bench."""
from concurrent.futures import Future
from hashlib import sha256
from pathlib import Path
from subprocess import CompletedProcess
import tempfile
import unittest
from unittest.mock import patch

import i7_bench as b
import dragon2
from i7_cpu import primes


def ready(item):
    result = Future()
    result.set_result(item)
    return result


def reply(out=b"", err=b""):
    return CompletedProcess([], 0, out, err)


class Checks(unittest.TestCase):
    def test_dragon2_probe_matches_inventory_and_prime_count(self):
        output = b"Intel Core i9-9880H\n15.8.4\nMacBookPro15,1\n8\n16\n17179869184\n1\n419430400\nyes\nAC Power"
        with patch.object(b, "ssh", side_effect=[reply(output), reply(b"17984\n")]):
            result = b.preflight(dragon2.NODE)
            self.assertEqual(result["physical_cores"], 8)
            self.assertEqual(result["ram_gib"], 16)
            self.assertEqual(result["awk_primes"], 17984)
            self.assertTrue(result["avconvert"])
        with patch.object(b, "ssh", return_value=reply(output.replace(b"i9-9880H", b"i7-4870HQ"))):
            with self.assertRaises(RuntimeError):
                b.preflight(dragon2.NODE)
        with patch.object(b, "ssh", side_effect=[reply(output), reply(b"10\n")]):
            with self.assertRaises(RuntimeError):
                b.preflight(dragon2.NODE)

    def test_dragon2_settings_and_public_key(self):
        args = dragon2.options("192.168.50.34", dragon2.NODE)
        self.assertIn("-oHostName=192.168.50.34", args)
        for ip, user in [("127.0.0.1", "name"), ("8.8.8.8", "name"), ("10.0.0.2", "-oBad")]:
            with self.assertRaises(ValueError):
                dragon2.options(ip, user)
        with self.assertRaises(ValueError):
            dragon2.install_command("ssh-ed25519 bad;anything")
        cmd = dragon2.install_command("ssh-ed25519 AAAA sample-comment")
        self.assertNotIn("sample-comment", cmd)
        self.assertLess(cmd.index("i9-9880H"), cmd.index("authorized_keys"))
        self.assertIn(">> .ssh/authorized_keys", cmd)

    def test_dragon2_never_enroll_on_network_denial_or_changed_host(self):
        with tempfile.TemporaryDirectory() as d, patch.object(dragon2, "SETTINGS", Path(d) / "local.json"):
            dragon2.SETTINGS.write_text('{"address":"10.0.0.2"}')
            for msg in ["port 22: Permission denied", "REMOTE HOST IDENTIFICATION HAS CHANGED! Host key verification failed."]:
                with patch.object(dragon2.subprocess, "run", return_value=CompletedProcess([], 255, "", msg)) as ssh:
                    with self.assertRaises(RuntimeError):
                        dragon2.connect(True)
                    self.assertEqual(ssh.call_count, 1)

    def test_dragon2_first_contact_and_recheck(self):
        with tempfile.TemporaryDirectory() as d, patch.object(dragon2, "SETTINGS", Path(d) / "local.json"), \
                patch.object(dragon2, "IDENTITY", Path(d) / "id_ed25519"):
            dragon2.SETTINGS.write_text('{"address":"10.0.0.2","username":"old"}')
            dragon2.IDENTITY.with_suffix(".pub").write_text("ssh-ed25519 AAAA test")
            sequence = [CompletedProcess([], 255, "", "Host key verification failed."),
                        CompletedProcess([], 0), CompletedProcess([], 0)]
            with patch("builtins.input", return_value="worker"), patch.object(dragon2.subprocess, "run", side_effect=sequence) as run:
                self.assertIn("worker", dragon2.connect(True))
                self.assertEqual(run.call_count, 3)
                self.assertIn("-oStrictHostKeyChecking=ask", run.call_args_list[1].args[0])
                self.assertIn("-oBatchMode=yes", run.call_args_list[2].args[0])
                self.assertIn('"worker"', dragon2.SETTINGS.read_text())

    def test_dragon2_mode_never_touches_other_macs(self):
        with tempfile.TemporaryDirectory() as d, patch.object(b, "ROOT", Path(d)), \
                patch.object(dragon2, "connect", return_value=[]), \
                patch.object(b, "preflight", side_effect=RuntimeError("offline")) as probe, \
                patch.object(b, "python_download") as download:
            self.assertEqual(b.main(dragon_2=True), 1)
            probe.assert_called_once_with("dragon-warrior-2")
            download.assert_not_called()

    def test_work_and_targets(self):
        self.assertEqual(primes(0), 17984)
        self.assertEqual(b.HOSTS, ("dragon-warrior-3", "dragon-warrior-4"))
        with self.assertRaises(ValueError):
            b.preflight("dragon-warrior-1")

    def test_power_and_hardware(self):
        with patch.object(b, "ssh") as ssh:
            for cpu, power in [(b"i9-9880H", b"AC Power"), (b"i9-9880H", b"Battery Power")]:
                ssh.return_value = reply(cpu + b"\n11.7.11\n" + power)
                with self.assertRaises(RuntimeError):
                    b.preflight(b.HOSTS[0])
            ssh.return_value = reply(b"i7-4850HQ\n11.7.11\nNow drawing from 'AC Power'")
            self.assertEqual(b.preflight(b.HOSTS[0])["macos"], "11.7.11")
            ssh.return_value = reply(b"i7-4850HQ\n11.7.11\nNow drawing from 'Battery Power'")
            self.assertEqual(b.preflight(b.HOSTS[0])["power"], "Battery Power")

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
