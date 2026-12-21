"""Manifest builder. The same worker script also runs over SSH or locally."""
import base64
import re
from pathlib import Path
from uuid import uuid4

IMAGE = "docker.io/library/python:3.13-slim-trixie"
NAMESPACE = "maclab"


def script_text(path):
    code = Path(path).read_text(encoding="utf-8-sig")
    if len(code.encode("utf-8")) > 32768 or "\0" in code:
        raise ValueError("Use a single UTF-8 Python file up to 32 KiB. Package larger code in an image.")
    compile(code, str(path), "exec")
    return code


def make_job(code, parts, parallel, cpu=500, memory=512, pool=None, image=IMAGE):
    if not (1 <= parts <= 10000 and 1 <= parallel <= min(parts, 32)):
        raise ValueError("Use 1..10000 parts and 1..min(parts,32) parallel pods")
    if not (50 <= cpu <= 4000 and 64 <= memory <= 8192):
        raise ValueError("CPU must be 50..4000 millicores and memory 64..8192 MiB")
    name = "py-" + uuid4().hex[:12]
    labels = {"maclab.run": name, "app": "batch"}
    selector = {"kubernetes.io/os": "linux", "kubernetes.io/arch": "amd64"}
    if pool:
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,30}", pool):
            raise ValueError("Invalid pool name")
        selector["maclab.pool"] = pool
    resources = {"cpu": f"{cpu}m", "memory": f"{memory}Mi", "ephemeral-storage": "256Mi"}
    # Encode once so Kubernetes cannot expand $(ENV_VAR) or $$ in Python source.
    encoded = base64.b64encode(code.encode("utf-8")).decode("ascii")
    start = f"import base64; exec(compile(base64.b64decode('{encoded}'), '<worker>', 'exec'))"
    pod = {
        "restartPolicy": "Never", "nodeSelector": selector,
        "automountServiceAccountToken": False,
        "securityContext": {"runAsNonRoot": True, "runAsUser": 10001, "runAsGroup": 10001,
                            "fsGroup": 10001, "seccompProfile": {"type": "RuntimeDefault"}},
        "topologySpreadConstraints": [{
            "maxSkew": 1, "topologyKey": "kubernetes.io/hostname",
            "whenUnsatisfiable": "ScheduleAnyway", "labelSelector": {"matchLabels": labels}
        }],
        "containers": [{
            "name": "worker", "image": image, "imagePullPolicy": "IfNotPresent",
            "workingDir": "/tmp", "command": ["python", "-B", "-u", "-c", start],
            "env": [{"name": "PARTS", "value": str(parts)},
                    {"name": "NODE_NAME", "valueFrom": {"fieldRef": {"fieldPath": "spec.nodeName"}}}],
            "resources": {"requests": resources, "limits": resources.copy()},
            "securityContext": {"allowPrivilegeEscalation": False, "readOnlyRootFilesystem": True,
                                "capabilities": {"drop": ["ALL"]}},
            "volumeMounts": [{"name": "scratch", "mountPath": "/tmp"}]
        }],
        "volumes": [{"name": "scratch", "emptyDir": {"sizeLimit": "192Mi"}}]
    }
    return {
        "apiVersion": "batch/v1", "kind": "Job",
        "metadata": {"name": name, "namespace": NAMESPACE, "labels": labels},
        "spec": {"completions": parts, "parallelism": parallel, "completionMode": "Indexed",
                 "backoffLimit": 2, "activeDeadlineSeconds": 3600, "ttlSecondsAfterFinished": 86400,
                 "template": {"metadata": {"labels": labels}, "spec": pod}}
    }
