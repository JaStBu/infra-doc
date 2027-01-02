# ADR-0001: Pydantic v2 and flat, ID-referenced lists

- Status: Accepted
- Date: 2027-01-02

## Context

Downstream repositories keep their data in files; a database such as MongoDB may follow. The data is a graph of nodes, networks and connections.

## Decision

Model the inventory with Pydantic v2 as five flat lists whose elements reference each other by ID. The model knows nothing about storage.

## Alternatives considered

- Nested documents (e.g. VMs and links inside nodes): connections belong to two nodes, and documents would not map to collections.
- YAML anchors for references: not available in JSON or databases and not across files.
- Dataclasses with a hand-written JSON Schema: duplicates parsing, validation and schema.

## Consequences

Lists merge across files and map to collections. References need separate cross-reference validation. New elements must be referenced by ID, not nested across lists.
