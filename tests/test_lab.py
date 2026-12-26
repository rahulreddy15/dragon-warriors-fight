"""From the project root, run python3 -m unittest discover -s tests -v."""
import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dragonlab import cli as lab, jobs

try:
    import yaml
except ImportError:
    yaml = None

EXAMPLE = ROOT / "examples" / "shards.py"


class LabTests(unittest.TestCase):
    def invoke(self, *args):
        with mock.patch.object(sys, "argv", ["lab", *map(str, args)]), contextlib.redirect_stdout(io.StringIO()):
            return lab.main()

    def test_local_parallel(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(lab, "ROOT", Path(tmp)):
            self.assertEqual(self.invoke("local", EXAMPLE, "--parts", 6, "--parallel", 2), 0)
            run = next((Path(tmp) / "runs").iterdir())
            summary = json.loads((run / "run.json").read_text())
            self.assertEqual({i["status"] for i in summary}, {"ok"})
            rows = [json.loads(p.read_text()) for p in run.glob("*.log")]
            self.assertEqual(sorted(r["index"] for r in rows), list(range(6)))
            self.assertEqual(sum(r["primes"] for r in rows), 17984)

    def test_job_exec(self):
        obj = jobs.make_job(jobs.script_text(EXAMPLE), 6, 2)
        spec = obj["spec"]
        self.assertEqual(spec["completionMode"], "Indexed")
        pod = spec["template"]["spec"]
        self.assertEqual(pod["nodeSelector"]["kubernetes.io/arch"], "amd64")
        self.assertFalse(pod["automountServiceAccountToken"])
        command = pod["containers"][0]["command"]
        counts = []
        for index in range(spec["completions"]):
            line = subprocess.check_output([sys.executable, *command[1:]], env={
                **os.environ, "JOB_COMPLETION_INDEX": str(index), "PARTS": "6", "NODE_NAME": "test"})
            counts.append(json.loads(line)["primes"])
        self.assertEqual(sum(counts), 17984)

    def test_render_preserves_dollars_and_unicode(self):
        obj = jobs.make_job('print("$(PARTS) $$ \\u03bb")', 1, 1)
        cmd = obj["spec"]["template"]["spec"]["containers"][0]["command"]
        self.assertNotIn("$", cmd[-1])
        out = subprocess.check_output([sys.executable, *cmd[1:]], env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        self.assertEqual(out.decode().strip(), "$(PARTS) $$ \u03bb")

    def test_reject_bad_args(self):
        for a in ("-F", "host;echo", "user@host", "../path", "", "a b"):
            with self.assertRaises(argparse.ArgumentTypeError):
                lab.alias(a)
        for values in [(0, 1), (5, 6), (1, 0), (3, 2, 9999), (3, 2, 500, 0)]:
            with self.assertRaises(ValueError):
                jobs.make_job("pass", *values)

    def test_ssh_shards(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(lab, "ROOT", Path(tmp)), \
                mock.patch.object(lab, "remote") as remote:
            self.assertEqual(self.invoke("ssh", EXAMPLE, "--parts", 4, "--hosts", "dragon-warrior-3", "dragon-warrior-4"), 0)
            self.assertEqual(remote.call_count, 4)
            self.assertEqual({shlex.split(call.args[1])[2] for call in remote.call_args_list},
                             {f"JOB_COMPLETION_INDEX={i}" for i in range(4)})
            self.assertEqual(remote.call_args.kwargs["input"], jobs.script_text(EXAMPLE).encode())

    def test_failed_worker_retires(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(lab, "ROOT", Path(tmp)), \
                mock.patch.object(lab, "remote", side_effect=OSError("offline")) as remote:
            self.assertEqual(self.invoke("ssh", EXAMPLE, "--parts", 3, "--hosts", "dragon-warrior-3"), 1)
            self.assertEqual(remote.call_count, 1)
            data = json.loads(next(Path(tmp).glob("runs/*/run.json")).read_text())
            self.assertEqual([d["status"] for d in data], ["failed", "unassigned", "unassigned"])

    def test_collect_completed_indices(self):
        fake_job = {"spec": {"completions": 2, "completionMode": "Indexed"}, "metadata": {"uid": "j"},
                    "status": {"conditions": [{"type": "Complete", "status": "True"}]}}
        pods = [{"metadata": {"name": f"p{i}", "ownerReferences": [{"uid": "j"}],
                              "annotations": {"batch.kubernetes.io/job-completion-index": str(i)}},
                 "status": {"phase": "Succeeded"}} for i in (1, 0)]
        items = [fake_job, {"items": pods}, {"index": 0}, {"index": 1}]
        replies = [mock.Mock(stdout=json.dumps(i).encode()) for i in items]
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(lab, "ROOT", Path(tmp)), \
                mock.patch.object(lab, "remote", side_effect=replies):
            self.assertEqual(self.invoke("collect", "py-a"), 0)
            values = json.loads(next(Path(tmp).glob("runs/*/results.json")).read_text())
            self.assertEqual(values, [{"index": 0}, {"index": 1}])
        replies[1].stdout = json.dumps({"items": pods[:1]}).encode()
        with mock.patch.object(lab, "remote", side_effect=replies[:2]), self.assertRaises(ValueError):
            lab.collect("py-a")


    def test_submit_uses_restricted_ssh(self):
        with mock.patch.object(lab, "remote") as remote:
            self.assertEqual(self.invoke("submit", EXAMPLE, "--parts", 2, "--pool", "worker"), 0)
            host, line = remote.call_args.args
            self.assertEqual(host, "lab-api")
            self.assertIn("--kubeconfig=/etc/maclab/submit.kubeconfig", line)
            self.assertNotIn("sudo", line)
            result = json.loads(remote.call_args.kwargs["input"])
            self.assertEqual(result["metadata"]["namespace"], "maclab")
            self.assertEqual(result["spec"]["template"]["spec"]["nodeSelector"]["maclab.pool"], "worker")

    def test_video_stages_and_cleans(self):
        def fake_scp(cmd, **opts):
            if cmd[-2].startswith("dragon-warrior-3:"):
                (opts["cwd"] / cmd[-1]).write_bytes(b"test preview")
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(lab, "ROOT", Path(tmp)), \
                mock.patch.object(lab, "remote") as remote, mock.patch.object(lab.sp, "run", side_effect=fake_scp):
            src = Path(tmp) / "test $ big clip.MOV"
            src.write_bytes(b"test input")
            self.assertEqual(self.invoke("video", src, "--hosts", "dragon-warrior-3"), 0)
            self.assertEqual(src.read_bytes(), b"test input")
            self.assertEqual(next(Path(tmp).glob("runs/*/*.mp4")).read_bytes(), b"test preview")
            self.assertIn("avconvert", remote.call_args_list[1].args[1])
            self.assertNotIn(src.name, remote.call_args_list[1].args[1])
            self.assertIn("rmdir maclab-", remote.call_args_list[-1].args[1])

    def test_check_server_offline(self):
        def check(script, cwd):
            out = subprocess.check_output([sys.executable, "-I", "-B", str(script), "--offline"],
                                          cwd=cwd, text=True, timeout=120)
            self.assertIn("PASS offline only", out)

        with tempfile.TemporaryDirectory() as tmp:
            with self.subTest(layout="repository"):
                check(ROOT / "scripts" / "check-server.py", tmp)
            # Nest the copy so nothing outside it can look like a repository root.
            flat = Path(tmp) / "flat"
            flat.mkdir()
            for source in ("scripts/check-server.py", "dragonlab/jobs.py", "examples/shards.py"):
                shutil.copy(ROOT / source, flat)
            with self.subTest(layout="flat"):
                check(flat / "check-server.py", flat)

    @unittest.skipUnless(shutil.which("ssh"), "SSH configuration checks require OpenSSH")
    def test_node_ssh_aliases(self):
        def resolve(host):
            # -G prints the effective config without connecting to a machine.
            config = subprocess.check_output(
                ["ssh", "-T", "-G", "-F", str(ROOT / "config" / "ssh-config.example"), host], text=True)
            fields = dict(line.split(" ", 1) for line in config.splitlines() if " " in line)
            return fields["hostname"], fields["user"]

        for number, address in [(1, 41), (2, 44), (3, 42), (4, 43)]:
            name = f"dragon-warrior-{number}"
            with self.subTest(node=name):
                self.assertEqual(resolve(name), (name + ".local", "batch"))
                self.assertEqual(resolve("vm-" + name), (f"192.168.50.{address}", "operator"))
        self.assertEqual(resolve("lab-api"), ("192.168.50.41", "labsubmit"))
        self.assertEqual(resolve("lab-admin"), resolve("vm-dragon-warrior-1"))
        self.assertEqual(resolve("ronin-1"), ("192.168.50.51", "operator"))

    @unittest.skipUnless(yaml, "Optional manifest checks need PyYAML")
    def test_template_consistency(self):
        def docs(name):
            return list(yaml.safe_load_all((ROOT / "k3s" / name).read_text(encoding="utf8")))
        resources = docs("manifests/kustomization.yaml")[0]["resources"]
        self.assertEqual(set(resources), {"base.yaml", "service.yaml", "cron.yaml"})
        for name in resources:
            self.assertTrue((ROOT / "k3s" / "manifests" / name).is_file(), name)
        unit = (ROOT / "k3s" / "auth" / "maclab-renew.service").read_text(encoding="utf8")
        self.assertIn("/usr/local/lib/maclab/renew.py", unit)
        server, agent = docs("config/server.yaml")[0], docs("config/agent.yaml")[0]
        self.assertEqual(agent["server"], f'https://{server["node-ip"]}:6443')
        self.assertNotEqual(agent["node-ip"], server["node-ip"])
        self.assertEqual(server["node-name"], "dragon-warrior-1")
        self.assertEqual(agent["node-name"], "dragon-warrior-3")
        self.assertEqual(server["write-kubeconfig-mode"], "0600")
        base = docs("manifests/base.yaml")
        role = next(x for x in base if x["kind"] == "Role")
        self.assertFalse(any("secrets" in x["resources"] for x in role["rules"]))
        service, endpoint = docs("manifests/service.yaml")
        cron = docs("manifests/cron.yaml")[0]["spec"]
        self.assertTrue(cron["suspend"])
        self.assertEqual(endpoint["spec"]["selector"], service["spec"]["selector"]["matchLabels"])
        for resource in [service, cron["jobTemplate"]]:
            spec = resource["spec"]["template"]["spec"]
            self.assertFalse(spec["automountServiceAccountToken"])
            container = spec["containers"][0]
            self.assertEqual(container["image"], jobs.IMAGE)
            compile(container["command"][-1], "embedded", "exec")
        guest_docs = docs("auth/guest-rbac.yaml")
        guest_role = next(x for x in guest_docs if x["kind"] == "Role")
        self.assertEqual(guest_role["metadata"]["namespace"], "maclab")
        self.assertFalse(any("secrets" in x["resources"] for x in guest_role["rules"]))
        arena_kustom = yaml.safe_load((ROOT / "examples" / "arena" / "kustomization.yaml").read_text(encoding="utf8"))
        for fname in arena_kustom["resources"]:
            self.assertTrue((ROOT / "examples" / "arena" / fname).is_file(), fname)
        for fname in arena_kustom["configMapGenerator"][0]["files"]:
            self.assertTrue((ROOT / "examples" / "arena" / fname).is_file(), fname)
        compile((ROOT / "examples" / "arena" / "server.py").read_text(encoding="utf8"), "arena/server.py", "exec")
        cnpg_kustom = yaml.safe_load((ROOT / "examples" / "cnpg" / "kustomization.yaml").read_text(encoding="utf8"))
        for fname in cnpg_kustom["resources"]:
            self.assertTrue((ROOT / "examples" / "cnpg" / fname).is_file(), fname)
        cnpg_cluster = yaml.safe_load((ROOT / "examples" / "cnpg" / "cluster.yaml").read_text(encoding="utf8"))
        self.assertEqual(cnpg_cluster["kind"], "Cluster")
        self.assertEqual(cnpg_cluster["spec"]["instances"], 3)
        gpu_agent = docs("config/gpu-agent.yaml")[0]
        self.assertEqual(gpu_agent["server"], f'https://{server["node-ip"]}:6443')
        self.assertEqual(gpu_agent["node-name"], "ronin-1")
        self.assertIn("maclab.pool=gpu", gpu_agent["node-label"])
        self.assertIn("maclab.power=grid", gpu_agent["node-label"])
        self.assertIn("maclab.power=grid:NoSchedule", gpu_agent["node-taint"])
        plugin_docs = docs("gpu/nvidia-device-plugin.yaml")
        rc = next(x for x in plugin_docs if x["kind"] == "RuntimeClass")
        self.assertEqual((rc["metadata"]["name"], rc["handler"]), ("nvidia", "nvidia"))
        ds = next(x for x in plugin_docs if x["kind"] == "DaemonSet")
        ds_spec = ds["spec"]["template"]["spec"]
        self.assertEqual(ds_spec["runtimeClassName"], "nvidia")
        self.assertEqual(ds_spec["nodeSelector"]["maclab.pool"], "gpu")
        for path in ("nvidia-smi-job.yaml", "ollama.yaml"):
            items = list(yaml.safe_load_all((ROOT / "examples" / "gpu" / path).read_text(encoding="utf8")))
            workload = next(x for x in items if x["kind"] in ("Job", "Deployment"))
            pod = workload["spec"]["template"]["spec"]
            self.assertEqual(pod["runtimeClassName"], "nvidia")
            self.assertEqual(pod["nodeSelector"]["maclab.pool"], "gpu")
            self.assertEqual(pod["containers"][0]["resources"]["limits"]["nvidia.com/gpu"], 1)

    @unittest.skipUnless(shutil.which("bash"), "Shell syntax checks require bash")
    def test_shell_scripts_syntax(self):
        scripts = sorted((ROOT / "scripts").glob("*.sh"))
        self.assertGreaterEqual(len(scripts), 6)
        for script in scripts:
            with self.subTest(script=script.name):
                subprocess.check_call(["bash", "-n", str(script)])


if __name__ == "__main__":
    unittest.main()
