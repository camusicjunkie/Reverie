# Artifacts are written inside `inventory/`, which Reverie shares

Artifacts go to `inventory/host_vars/<host>.yml`. Ansible looks for `host_vars/` in two places: beside the playbook and inside the inventory directory. Earlier versions wrote it beside `inventory/`, so only a playbook in the source directory could read `reverie.*`. Inside the inventory, a playbook in any directory reads it through `-i inventory`, and the layout matches the single structured inventory directory that Red Hat's [good practices](https://github.com/redhat-cop/automation-good-practices/blob/main/inventories/README.adoc) recommend (issue #84).

Three decisions follow from the location:

- **Reverie owns two paths, not the directory.** `inventory/host_vars/` is an owned directory and `inventory/hosts.yml` an owned file. Everything else in `inventory/` is ignored: never reported, changed or deleted. An inventory directory is meant to hold several sources, such as `group_vars/` or an inventory plugin's config, and owning all of it would forbid them.
- **`compile` deletes its own files from the earlier `host_vars/`.** For a playbook in the source directory, Ansible ranks `host_vars/` beside the playbook above the inventory's, so files left there would silently override every later compile. The generated header marks which files are Reverie's. Anything without it is an error, as in any owned directory. Failing and asking the operator to delete the files was rejected, because the header already shows that deleting them is safe.
- **`ansible_host` stays in `inventory/hosts.yml`.** The same guide keeps variables out of the hosts file, but this one is connection data, not resolved data. Moving it beside `reverie:` would break the single-key rule of [ADR-0004](0004-namespaced-host-vars.md) and change what [ADR-0007](0007-no-group-vars.md) says the hosts file carries, for no gain in behaviour.

## Consequences

Emission's all-or-nothing rule ([ADR-0009](0009-strict-compilation-no-severity-knobs.md)) spans both locations: the earlier directory is checked before anything is written, and its files are deleted only after the new ones exist.

If a symlink makes the two locations one directory, such as `host_vars` linked to `inventory/host_vars`, clearing the earlier one would delete the new artifacts. That link is an error. A link to anywhere else is followed, as before, and an earlier `host_vars` that is one is removed once its files are.

A hand-written `host_vars/` beside a playbook elsewhere still ranks above Reverie's, and Reverie cannot see it. It collides only if it sets `reverie` itself.
