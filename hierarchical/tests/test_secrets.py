from due_diligence.secrets import SecretsScanner


def test_scanner_detects_and_redacts_common_secrets() -> None:
    token = "ghp_" + "a" * 36
    text = f"token={token}"
    assert SecretsScanner.scan(text) == (token,)
    assert SecretsScanner.redact(text) == "token=[REDACTED SECRET]"
    assert "token=" in SecretsScanner.redact(text)


def test_scanner_does_not_flag_normal_github_word() -> None:
    assert SecretsScanner.scan("github_pat_short") == ()
