"""Phase 6: emit -- write inventory/host_vars/ and inventory/hosts.yml, all-or-nothing.

Those two paths are the compiler's, and the rest of `inventory/` is not
(ADR 0011). Emit also clears the `host_vars/` that earlier versions wrote
beside `inventory/`. A file of the operator's in any of these places is left
untouched and reported as an error, never deleted as part of a "cleanup."
Emission itself is all-or-nothing (ADR 0009) -- a failed compile, including
one that fails because of an unmanaged file, leaves the output byte-identical
to before the run, so every existing file is checked before anything is
written.
"""

from __future__ import annotations

import hashlib
import os
import tempfile
from pathlib import Path

from reverie.errors import DiagnosticCollector
from reverie.phases.configure import SecretBackend, SourceConfig
from reverie.phases.enumerate import HostPlan
from reverie.phases.resolve import ResolvedHost
from reverie.version import COMPILER_VERSION, SPEC_VERSION
from reverie.yaml_io import (
    Secret,
    dump_jinja_literal,
    has_generated_header,
    write_generated_file,
)

PHASE = "emit"


def _secret_call(backend: SecretBackend, address: str) -> str:
    """The backend's native reference form for `address`, as deferred Jinja.

    Never evaluated by Reverie (position is the discriminator -- CONTEXT.md)
    -- Ansible's own `lookup()` resolves it natively at play time. `options`
    are public by construction (ADR 0005), so they ride along in the call
    itself rather than anywhere Reverie would have to keep them secret.

    The call is Jinja, not YAML, so every value written into it goes through
    `dump_jinja_literal` -- the address, the lookup name, and each option
    value alike. Nothing here is attacker-adjacent, but all of it is
    operator data that Reverie carries verbatim and then re-emits into a
    second language's grammar, and an address holding an apostrophe or a
    `{{` would otherwise escape the literal it was meant to sit inside.

    An option's *name* is the one part that cannot be quoted: it is a Jinja
    keyword-argument name, and the backend declaration owns whether it is
    one.
    """

    arguments = [dump_jinja_literal(backend.lookup), dump_jinja_literal(address)]
    arguments += [
        f"{key}={dump_jinja_literal(value)}" for key, value in sorted(backend.options.items())
    ]
    return "{{ lookup(" + ", ".join(arguments) + ") }}"


def _translate_secrets(value: object, backend: SecretBackend | None):
    if isinstance(value, Secret):
        return _secret_call(backend, value.address)
    if isinstance(value, dict):
        return {key: _translate_secrets(v, backend) for key, v in value.items()}
    if isinstance(value, list):
        return [_translate_secrets(v, backend) for v in value]
    return value


def _host_artifact(config: SourceConfig, host: ResolvedHost) -> bytes:
    digest = hashlib.sha256()
    for address in host.layers_walked:
        digest.update((config.root / address).read_bytes())

    document = {
        "reverie": _translate_secrets(host.data, config.secret_backend),
        "reverie_meta": {
            "compiler_version": COMPILER_VERSION,
            "spec_version": SPEC_VERSION,
            "source_digest": f"sha256:{digest.hexdigest()}",
            "layers": host.layers_walked,
        },
    }
    return write_generated_file(document)


def _inventory(
    hosts: list[ResolvedHost], ansible_host_by_name: dict[str, str | None], groups: dict[str, list[str]]
) -> bytes:
    host_entries = {}
    for host in hosts:
        ansible_host = ansible_host_by_name.get(host.name)
        host_entries[host.name] = {"ansible_host": ansible_host} if ansible_host is not None else None

    document: dict = {"all": {"hosts": host_entries}}
    if groups:
        # Group entries carry membership only -- never data (ADR 0007) --
        # so each member's value stays None, same as a plain host entry.
        document["all"]["children"] = {
            group: {"hosts": {member: None for member in members}} for group, members in groups.items()
        }
    return write_generated_file(document)


def _write_atomic(dest: Path, content: bytes) -> None:
    """Write `content` to `dest` via a same-directory temp file + rename.

    A crash or write error mid-flight then leaves either the old file or
    the new one, never a truncated one -- part of emission's all-or-nothing
    guarantee (ADR 0009).
    """

    fd, tmp_name = tempfile.mkstemp(dir=dest.parent, prefix=f".{dest.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(content)
        os.replace(tmp_name, dest)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise


def _is_generated_file(path: Path) -> bool:
    return path.is_file() and has_generated_header(path)


def _plan_owned_directory(directory: Path, planned: dict[str, bytes], collector: DiagnosticCollector) -> list[Path]:
    """Check `directory` for unmanaged files; return the stale generated files to delete."""

    if not os.path.lexists(directory):
        return []
    if not directory.is_dir():
        collector.add("emit.foreign_file", file=str(directory))
        return []

    stale: list[Path] = []
    for existing in sorted(directory.iterdir()):
        # A directory can't carry the generated header, so it's always unmanaged.
        if not _is_generated_file(existing):
            collector.add("emit.foreign_file", file=str(existing))
        elif existing.name not in planned:
            stale.append(existing)

    return stale


def emit(
    config: SourceConfig,
    hosts: list[ResolvedHost],
    host_plans: list[HostPlan],
    groups: dict[str, list[str]],
) -> None:
    collector = DiagnosticCollector(PHASE)

    inventory_dir = config.root / "inventory"
    host_vars_dir = inventory_dir / "host_vars"
    hosts_file = inventory_dir / "hosts.yml"
    # Where versions before ADR 0011 wrote artifacts. Never written now, only
    # cleared: Ansible loads it over the inventory's for a playbook beside it.
    earlier_host_vars_dir = config.root / "host_vars"

    ansible_host_by_name = {plan.name: plan.ansible_host for plan in host_plans}

    # An internal consistency guard, not a source-tree fault: every host
    # enumerate planned must be a host resolve produced, and vice versa.
    # Unreachable through the CLI (load.duplicate_host_name catches the one
    # source-level way the sets can diverge), and kept as defense in depth
    # against a future phase silently dropping or inventing a host.
    if {host.name for host in hosts} != set(ansible_host_by_name):
        collector.add("emit.host_set_mismatch")
        collector.raise_if_any()

    planned_host_files = {f"{host.name}.yml": _host_artifact(config, host) for host in hosts}
    hosts_content = _inventory(hosts, ansible_host_by_name, groups)

    if os.path.lexists(inventory_dir) and not inventory_dir.is_dir():
        collector.add("emit.foreign_file", file=str(inventory_dir))
    stale_host_files = _plan_owned_directory(host_vars_dir, planned_host_files, collector)
    if os.path.lexists(hosts_file) and not _is_generated_file(hosts_file):
        collector.add("emit.foreign_file", file=str(hosts_file))
    if earlier_host_vars_dir.resolve() == host_vars_dir.resolve():
        # Clearing one would delete what was just written to the other (ADR
        # 0011). Two paths under one root only meet through a link: name it.
        candidates = (earlier_host_vars_dir, host_vars_dir, inventory_dir)
        collector.add("emit.foreign_file", file=str(next(p for p in candidates if p.is_symlink())))
    earlier_host_files = _plan_owned_directory(earlier_host_vars_dir, {}, collector)

    collector.raise_if_any()

    host_vars_dir.mkdir(parents=True, exist_ok=True)

    for name, content in planned_host_files.items():
        _write_atomic(host_vars_dir / name, content)
    _write_atomic(hosts_file, hosts_content)

    for stale in (*stale_host_files, *earlier_host_files):
        stale.unlink()
    if earlier_host_vars_dir.is_symlink():
        earlier_host_vars_dir.unlink()
    elif earlier_host_vars_dir.is_dir():
        earlier_host_vars_dir.rmdir()
