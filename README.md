# Reverie
Hierarchical configuration data for Ansible - Datum's model, compiled to artifacts

## Requirements

- Python 3.10 or later, to run the compiler.
- ansible-core 2.19 or later, to run plays against the compiled artifacts. On
  2.18, one value that refers back to `reverie.*` makes every read of `reverie`
  fail with `recursive loop detected in template string`.
  [ADR 0004](docs/adr/0004-namespaced-host-vars.md) explains why.

The compiler itself does not need Ansible, so installing Reverie does not install
or check it.

Keep playbooks in the source directory, next to the compiled `host_vars/`.
Ansible looks for `host_vars/` beside the playbook or inside the inventory
directory, and Reverie writes it beside `inventory/`, not inside it.
