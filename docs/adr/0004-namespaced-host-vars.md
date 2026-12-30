# All resolved data is namespaced under one `reverie:` key in `inventory/host_vars/`

The compiled artifact is `inventory/host_vars/<host>.yml` ([ADR-0011](0011-artifacts-inside-the-inventory.md) gives the reason for the location), with every resolved value nested under a single top-level `reverie:` key (`reverie_meta:` sits beside it, never inside it). This lands at inventory precedence rung 9, not Echelon's rung 19 — the only choice that leaves every native Ansible tool working with zero task or play changes — and the namespace is what makes that rung safe: a role's `vars/main.yml` defines `ntp_servers`, not `reverie.ntp_servers`, so any collision is deliberate rather than accidental.

## Consequences

`-e` can no longer override a single resolved key directly, and plays must wire roles explicitly (`ntp_servers: "{{ reverie.ntp_servers }}"`) instead of relying on bare variable names arriving from `inventory/host_vars/`. Both are accepted costs of keeping the artifact collision-safe. The compiler owns `inventory/host_vars/` outright: any file there without its generated header is an error, not a cleanup target.

The single key also sets the minimum Ansible version: ansible-core 2.19. Deferred Jinja in one value may refer to another (`"{{ reverie.role }} in {{ reverie.env }}"`), and 2.18 templates the whole `reverie` variable to read any part of it, so such a value makes the variable depend on itself and every read fails, plain values included. From 2.19 only the value being read is templated. Supporting 2.18 would mean giving up either the single key or values that refer to one another, so it is not supported (issue #77).
