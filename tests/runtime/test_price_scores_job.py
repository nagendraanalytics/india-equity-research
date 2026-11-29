from pathlib import Path

import yaml

from ier.runtime.__main__ import _parser

K8S = Path(__file__).resolve().parents[2] / "deploy" / "k8s"


def test_price_scores_manifest_commands_parse_and_are_enabled():
    assert "price-scores.yaml" in (K8S / "kustomization.yaml").read_text()
    docs = list(yaml.safe_load_all((K8S / "price-scores.yaml").read_text()))
    assert [d["kind"] for d in docs] == ["Job", "CronJob"]
    for d in docs:
        tpl = d["spec"]["template"] if d["kind"] == "Job" else d["spec"]["jobTemplate"]["spec"]["template"]
        argv = tpl["spec"]["containers"][0]["command"]
        _parser().parse_args(argv[3:])
        assert tpl["spec"]["volumes"][0]["persistentVolumeClaim"]["claimName"] == "ier-data"
