from pathlib import Path

import yaml

from ier.runtime.__main__ import _parser

K8S = Path(__file__).resolve().parents[2] / "deploy" / "k8s"


def _script():
    job = yaml.safe_load((K8S / "broad-universe-load.yaml").read_text())
    return job, job["spec"]["template"]["spec"]["containers"][0]["command"][-1]


def test_job_is_in_kustomization_and_mounts_the_data_volume():
    assert "broad-universe-load.yaml" in (K8S / "kustomization.yaml").read_text()
    job, _ = _script()
    spec = job["spec"]["template"]["spec"]
    assert spec["volumes"][0]["persistentVolumeClaim"]["claimName"] == "ier-data"
    assert spec["containers"][0]["volumeMounts"][0]["mountPath"] == "/app/data"
    assert "hook" not in str(job["metadata"].get("annotations", {}))  # runs once, not on every sync


def test_every_runtime_step_parses_and_no_run_is_queued():
    _, script = _script()
    steps = [l.strip() for l in script.splitlines() if "python -m ier.runtime" in l]
    assert len(steps) >= 5
    for line in steps:
        argv = line.split("python -m ier.runtime", 1)[1].replace('"$s"', "Healthcare").split()
        _parser().parse_args(argv)
    assert "ier.runtime plan" not in script and "cd /tmp" not in script
