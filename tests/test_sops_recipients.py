from pathlib import Path

import pytest

from tools.check_sops_recipients import main, platform_recipient, wrong_recipients

KEY = "age16fwcpvrrkxfh5f3fsszd6xpqpgpp5yqgryl6m0y4tgvu4v6ztczqcgrtjt"
OLD = "age1h8fpe7esdf42ukl2nglxq6s8q74j76l9th5ul78g76a4vapjn4ms0ygxgh"


def test_reads_the_platform_recipient() -> None:
    config = (
        "creation_rules:\n  - path_regex: x\n    kms: arn:aws:kms:eu-central-1:1:alias/k\n"
        f"  - path_regex: y\n    age: {KEY}\n"
    )
    assert platform_recipient(config) == KEY


def test_rejects_two_recipients() -> None:
    with pytest.raises(ValueError):
        platform_recipient(f"age: {KEY}\nage: {OLD}\n")


def test_accepts_file_for_the_platform_key() -> None:
    assert wrong_recipients(f"sops:\n    age:\n        - recipient: {KEY}\n", KEY) == []


def test_flags_file_for_an_old_key() -> None:
    assert wrong_recipients(f"sops:\n    age:\n        - recipient: {OLD}\n", KEY) == [OLD]


def test_flags_file_without_recipient() -> None:
    assert wrong_recipients("sops:\n    kms: []\n", KEY) == ["<none>"]


def test_a_file_for_another_key_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    Path(".sops.yaml").write_text(f"age: {KEY}\n", encoding="utf-8")
    Path("a.sops.yaml").write_text(f"recipient: {OLD}\n", encoding="utf-8")
    assert main(["a.sops.yaml"]) == 1
    assert f"encrypted for {OLD}" in capsys.readouterr().out
