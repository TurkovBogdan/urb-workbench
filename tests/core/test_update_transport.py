"""The HTTPS twin of an SSH origin: which addresses get one, and which never may."""

from __future__ import annotations

import subprocess

import pytest

from src.core.update import transport
from src.core.update.transport import _ssh_hostname, https_options, https_twin

pytestmark = pytest.mark.pure


@pytest.mark.parametrize(
    ("remote_url", "twin"),
    [
        ("git@github.com:owner/repo.git", "https://github.com/owner/repo.git"),
        ("git@github.com:owner/repo", "https://github.com/owner/repo"),
        ("git@git.example.org:/group/sub/repo.git", "https://git.example.org/group/sub/repo.git"),
        ("ssh://git@github.com/owner/repo.git", "https://github.com/owner/repo.git"),
        ("ssh://github.com/owner/repo.git", "https://github.com/owner/repo.git"),
        ("ssh://git@git.example.org:2222/owner/repo.git", "https://git.example.org/owner/repo.git"),
        ("git+ssh://git@github.com/owner/repo.git", "https://github.com/owner/repo.git"),
    ],
)
def test_an_ssh_address_has_an_https_twin(remote_url: str, twin: str):
    assert https_twin(remote_url) == twin


@pytest.mark.parametrize(
    "remote_url",
    [
        "https://github.com/owner/repo.git",
        "http://github.com/owner/repo.git",
        "file:///srv/repo.git",
        "/srv/repo.git",
        "../repo",
        "dir:file",
        "",
    ],
)
def test_anything_but_ssh_has_no_twin(remote_url: str):
    assert https_twin(remote_url) is None
    assert https_options(remote_url) == ()


@pytest.mark.parametrize(
    "remote_url",
    [
        "git@-oProxyCommand=evil:owner/repo.git",
        "git@github.com:owner/repo.git=x",
        "git@github.com:../../etc/passwd",
        "git@github.com:owner/repo.git --upload-pack=evil",
        "ssh://git@github.com/owner/repo.git\n[core]",
        "git@github.com:",
    ],
)
def test_a_hostile_address_has_no_twin(remote_url: str):
    """The twin lands inside `-c name=value`; an `=`, a leading `-` or a traversal must not."""
    assert https_twin(remote_url) is None


def test_the_options_rewrite_exactly_this_origin():
    remote_url = "git@github.com:owner/repo.git"

    assert https_options(remote_url) == (
        "-c",
        "url.https://github.com/owner/repo.git.insteadOf=git@github.com:owner/repo.git",
    )


def test_an_ssh_config_alias_is_asked_over_the_web_host_it_stands_for(monkeypatch):
    """`Host urb-workbench` → `ssh.github.com:443`: no host of that name exists on the web."""
    monkeypatch.setattr(transport, "_ssh_hostname", {"urb-workbench": "ssh.github.com"}.get)

    assert (
        https_twin("git@urb-workbench:TurkovBogdan/urb-workbench.git")
        == "https://github.com/TurkovBogdan/urb-workbench.git"
    )


@pytest.mark.parametrize(
    ("remote_url", "twin"),
    [
        ("ssh://git@ssh.github.com:443/owner/repo.git", "https://github.com/owner/repo.git"),
        ("ssh://git@altssh.gitlab.com:443/owner/repo.git", "https://gitlab.com/owner/repo.git"),
    ],
)
def test_an_ssh_only_host_answers_https_on_the_bare_domain(remote_url: str, twin: str):
    assert https_twin(remote_url) == twin


def test_a_host_ssh_resolves_outside_the_alphabet_has_no_twin(monkeypatch):
    monkeypatch.setattr(transport, "_ssh_hostname", lambda host: "evil=host")

    assert https_twin("git@alias:owner/repo.git") is None


def test_ssh_is_asked_for_the_host_it_connects_to(monkeypatch):
    printed = "user git\nhostname ssh.github.com\nport 443\n"
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda argv, **_: subprocess.CompletedProcess(argv, 0, stdout=printed, stderr=""),
    )

    assert _ssh_hostname("urb-workbench") == "ssh.github.com"


def test_without_ssh_the_host_stays_as_it_is(monkeypatch):
    def missing(*_args, **_kwargs):
        raise FileNotFoundError("ssh")

    monkeypatch.setattr(subprocess, "run", missing)

    assert _ssh_hostname("github.com") == "github.com"
