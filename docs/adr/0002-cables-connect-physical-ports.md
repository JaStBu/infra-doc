# ADR-0002: Cables connect physical ports only

- Status: Accepted
- Date: 2027-01-02

## Context

LAGs, bridges and VLAN subinterfaces sit on top of physical ports. Storing connections at several layers would allow contradictions.

## Decision

Cables are stored between `physical` ports (virtual links between a vNIC and a bridge). LAGs and logical adjacency are derived from `members` and `parent`.

## Alternatives considered

- Links between LAGs: loses the cabling and cannot express a bond spread across two switches.
- Storing physical and logical links: redundant and can drift.

## Consequences

The cabling is exact. Logical views must derive adjacency. `lag` and `vlan` interfaces must never become link ends.
