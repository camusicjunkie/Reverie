"""Issue #84: what the compiler owns, and what it leaves alone (ADR 0011).

It owns `inventory/host_vars/` and `inventory/hosts.yml`, ignores the rest of
`inventory/`, and clears its own files out of the `host_vars/` that earlier
versions wrote beside `inventory/`.
"""

from __future__ import annotations

import json

import pytest

from tests.conftest import assert_diagnostic, owned_output, run_reverie


def _compiled(fixture_dir):
    source = fixture_dir("layered")
    result = run_reverie("compile", str(source))
    assert result.returncode == 0, result.stderr
    return source


def _assert_foreign(source, path) -> None:
    """Compiling reports `path`; `run_reverie` holds the output unchanged."""

    result = run_reverie("compile", str(source))

    assert result.returncode != 0
    assert_diagnostic(json.loads(result.stderr), "emit.foreign_file", file=str(path))


def test_a_hand_written_hosts_file_is_an_error_not_overwritten(fixture_dir):
    source = fixture_dir("layered")
    hosts = source / "inventory" / "hosts.yml"
    hosts.parent.mkdir()
    hosts.write_text("all: {}\n", encoding="utf-8", newline="")

    _assert_foreign(source, hosts)

    assert owned_output(source) == {"inventory/hosts.yml": b"all: {}\n"}


@pytest.mark.parametrize("name", ["inventory", "inventory/hosts.yml", "inventory/host_vars"])
def test_an_output_path_of_the_wrong_kind_is_an_error(fixture_dir, name):
    source = fixture_dir("layered")
    blocked = source / name
    blocked.parent.mkdir(exist_ok=True)
    if name.endswith(".yml"):
        blocked.mkdir()
    else:
        blocked.write_text("in the way\n", encoding="utf-8", newline="")

    _assert_foreign(source, blocked)


def test_other_inventory_sources_survive_a_compile_unchanged(fixture_dir):
    source = _compiled(fixture_dir)
    others = {
        "inventory/group_vars/all.yml": b"region: eu\n",
        "inventory/aws_ec2.yml": b"plugin: amazon.aws.aws_ec2\n",
    }
    for name, content in others.items():
        (source / name).parent.mkdir(exist_ok=True)
        (source / name).write_bytes(content)
    before = owned_output(source)

    result = run_reverie("compile", str(source))

    assert result.returncode == 0, result.stderr
    assert owned_output(source) == before
    assert others.items() <= before.items()


def test_a_removed_hosts_artifact_is_deleted(fixture_dir):
    source = _compiled(fixture_dir)
    host_vars = source / "inventory" / "host_vars"
    (host_vars / "retired.yml").write_bytes((host_vars / "host1.yml").read_bytes())

    result = run_reverie("compile", str(source))

    assert result.returncode == 0, result.stderr
    assert [path.name for path in host_vars.iterdir()] == ["host1.yml"]


def _compiled_by_an_earlier_version(fixture_dir):
    """An estate whose artifacts sit where versions before issue #84 put them."""

    source = _compiled(fixture_dir)
    (source / "inventory" / "host_vars").rename(source / "host_vars")
    return source


def test_compiling_over_an_earlier_versions_output_removes_its_host_vars(fixture_dir):
    source = _compiled_by_an_earlier_version(fixture_dir)

    result = run_reverie("compile", str(source))

    assert result.returncode == 0, result.stderr
    assert not (source / "host_vars").exists()
    assert sorted(owned_output(source)) == ["inventory/host_vars/host1.yml", "inventory/hosts.yml"]


def test_a_foreign_file_in_the_earlier_host_vars_is_an_error_not_deleted(fixture_dir):
    source = _compiled_by_an_earlier_version(fixture_dir)
    foreign = source / "host_vars" / "notes.yml"
    foreign.write_text("hand written\n", encoding="utf-8", newline="")

    _assert_foreign(source, foreign)

    assert not (source / "inventory" / "host_vars").exists()


@pytest.mark.parametrize(
    ("link", "target"), [("host_vars", "inventory/host_vars"), ("inventory/host_vars", "host_vars")]
)
def test_an_owned_directory_linked_to_the_other_is_an_error(fixture_dir, link, target):
    """Clearing the earlier `host_vars/` through a link would delete the new artifacts."""

    source = _compiled(fixture_dir)
    if target == "host_vars":
        (source / "inventory" / "host_vars").rename(source / "host_vars")
    try:
        (source / link).symlink_to(source / target, target_is_directory=True)
    except OSError:
        pytest.skip("this platform does not let the test create symlinks")

    _assert_foreign(source, source / link)
