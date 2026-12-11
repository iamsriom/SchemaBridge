"""Subprocess smoke tests: E2 CLIs answer --help and the constructor dry-runs safely."""
import json
import os
import subprocess
import sys

import pytest

from _synthetic import ROOT, build_data_root, load_script
from src import prompt_assets as pa

CLIS = [
    "experiments/E2/run.py",
    "experiments/E2/evaluate.py",
    "experiments/E2/evaluate_table_viii_full.py",
    "experiments/E2/evaluate_new_run.py",
    "experiments/E2/generate_table_viii.py",
    "experiments/E2/generate_new_run_table.py",
    "experiments/E2/prepare_dataset.py",
]


def _run(args, **kw):
    env = {k: v for k, v in os.environ.items() if k not in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY")}
    return subprocess.run(
        [sys.executable, *args], capture_output=True, text=True, cwd=ROOT, timeout=120, env=env, **kw
    )


@pytest.mark.parametrize("cli", CLIS)
def test_help(cli):
    p = _run([cli, "--help"])
    assert p.returncode == 0 and "usage:" in p.stdout.lower()


def test_documented_flags_exist_in_help():
    h2 = _run(["experiments/E2/run.py", "--help"]).stdout
    for flag in (
        "--describer-model",
        "--e1-pred-dir",
        "--execute",
        "--confirm-paid",
        "--skip-existing",
        "--limit",
        "--allow-legacy-e1",
        "--dry-run",
    ):
        assert flag in h2


def test_e2_dry_run_validates_payload_without_descriptions(tmp_path):
    p = _run(
        [
            "experiments/E2/run.py",
            "--dataset",
            "rschema",
            "--describer-model",
            "llama31",
            "--prompt",
            "detailed",
            "--e1-pred-dir",
            str(tmp_path / "nope"),
            "--out-dir",
            str(tmp_path / "o"),
            "--limit",
            "2",
        ]
    )
    assert p.returncode == 0, p.stderr
    assert pa.EXPECTED_SHA256["constructor"] in p.stdout
    assert "placeholder" in p.stdout and not (tmp_path / "o").exists()


def test_e2_execute_requires_confirm_paid(tmp_path):
    p = _run(
        [
            "experiments/E2/run.py",
            "--dataset",
            "rschema",
            "--describer-model",
            "llama31",
            "--prompt",
            "basic",
            "--execute",
            "--out-dir",
            str(tmp_path / "o"),
        ]
    )
    assert p.returncode == 2 and "--confirm-paid" in p.stderr and "disabled" not in p.stderr
    assert not (tmp_path / "o").exists()


def test_e2_execute_with_confirm_but_no_key_fails_missing_key(tmp_path):
    p = _run(
        [
            "experiments/E2/run.py",
            "--dataset",
            "rschema",
            "--describer-model",
            "llama31",
            "--prompt",
            "basic",
            "--execute",
            "--confirm-paid",
            "--limit",
            "1",
            "--out-dir",
            str(tmp_path / "o"),
        ]
    )
    assert p.returncode == 2 and "OPENAI_API_KEY" in p.stderr and "not set" in p.stderr
    assert not (tmp_path / "o").exists()


def test_e2_help_documents_provenance_and_paid_flags():
    h = _run(["experiments/E2/run.py", "--help"]).stdout
    assert "--allow-legacy-e1" in h and "--confirm-paid" in h and "disabled" not in h.lower()


def _non_strict(mod, monkeypatch):
    """Let a script's dataset loader accept the tiny synthetic corpora (restored after the test)."""
    from src import datasets_io as dio

    monkeypatch.setattr(
        mod.dio,
        "load_dataset",
        lambda name, data_root=None, strict=True: dio.LOADERS[name](data_root, strict=False),
    )


def test_e2_dry_run_uses_real_e1_descriptions(tmp_path, monkeypatch):
    from _synthetic import corpus, write_e1_preds
    from src import datasets_io as dio

    root = build_data_root(tmp_path)
    gold = dio.load_schemabench(root, strict=False)
    s = corpus()["schemas"]
    write_e1_preds(
        tmp_path / "e1",
        gold,
        {g.serial: s[i]["description_good"] for i, g in enumerate(gold)},
        describer="llama31",
        prompt="basic",
    )
    mod = load_script("experiments/E2/run.py", "e2_run")
    _non_strict(mod, monkeypatch)
    args = mod.build_parser().parse_args(
        [
            "--dataset",
            "schemabench",
            "--describer-model",
            "llama31",
            "--prompt",
            "basic",
            "--data-root",
            str(root),
        ]
    )
    plan = mod.dry_run_one("schemabench", "llama31", "basic", args, tmp_path / "e1", tmp_path / "e2out")
    assert plan["n_descriptions_available"] == 3 and plan["n_descriptions_missing"] == 0
    assert plan["first_requests"][0]["max_tokens"] == 16384 and not (tmp_path / "e2out").exists()


def test_e2_execute_pipeline_with_fake_client(tmp_path, monkeypatch):
    """Full execute path with an in-process fake client: no network, no key."""
    from _synthetic import corpus, write_e1_preds
    from src import datasets_io as dio

    root = build_data_root(tmp_path)
    gold = dio.load_schemabench(root, strict=False)
    s = corpus()["schemas"]
    write_e1_preds(
        tmp_path / "e1",
        gold,
        {g.serial: s[i]["description_good"] for i, g in enumerate(gold)},
        describer="llama31",
        prompt="basic",
    )
    mod = load_script("experiments/E2/run.py", "e2_run2")

    class Fake:
        calls = 0

        def generate(self, req):
            Fake.calls += 1
            return (
                "```json\n"
                + json.dumps(
                    {
                        "ddl": "CREATE TABLE `t` (`id` int NOT NULL, PRIMARY KEY (`id`));",
                        "metadata": {"database": "d", "tables": ["t"], "columns_by_table": {}},
                    }
                )
                + "\n```"
            )

    args = mod.build_parser().parse_args(
        [
            "--dataset",
            "schemabench",
            "--describer-model",
            "llama31",
            "--prompt",
            "basic",
            "--execute",
            "--confirm-paid",
            "--data-root",
            str(root),
        ]
    )
    out = tmp_path / "e2"
    _non_strict(mod, monkeypatch)
    assert mod.execute_one("schemabench", "llama31", "basic", args, tmp_path / "e1", out, Fake()) == 0
    assert Fake.calls == 3 and sorted(p.name for p in out.glob("*.json")) == ["0001.json", "0002.json", "0003.json"]
    rec = json.loads((out / "0001.json").read_text())
    assert rec["llm"] == "gpt4omini" and rec["ddl"].startswith("CREATE TABLE") and "error" not in rec
    assert rec["source_schema2text_llm"] == "llama31" and rec["source_prompt_style"] == "schema2text1"
    assert rec["source_model_id"] == "meta-llama/Meta-Llama-3.1-8B-Instruct"
    assert rec["source_prompt_sha256"] == pa.EXPECTED_SHA256["basic"] and rec["source_provenance_mode"] == "strict"
    assert mod.execute_one("schemabench", "llama31", "basic", args, tmp_path / "e1", out, Fake()) == 0
    assert Fake.calls == 3


def test_backoff_retries_rate_limits_only():
    from src import repro_io as rio

    class Flaky:
        def __init__(self, n, msg):
            self.n, self.msg, self.calls = n, msg, 0

        def generate(self, req):
            self.calls += 1
            if self.calls <= self.n:
                raise RuntimeError(self.msg)
            return "ok"

    sleeps = []
    c = Flaky(2, "Error 429 rate limit")
    assert rio.generate_with_backoff(c, None, sleep=sleeps.append, jitter=lambda: 0.5, base_delay=2.0) == "ok"
    assert c.calls == 3 and sleeps == [2.0, 4.0]
    bad = Flaky(1, "invalid request")
    with pytest.raises(RuntimeError):
        rio.generate_with_backoff(bad, None, sleep=sleeps.append)
    assert bad.calls == 1
    always = Flaky(99, "overloaded")
    with pytest.raises(RuntimeError):
        rio.generate_with_backoff(always, None, max_retries=2, sleep=lambda s: None)
    assert always.calls == 3
