# FIKA Data Acquisition Architecture

## Current foundation

The backend already stores routes, ordered route stops, stops, transfers, fares, journey observations and audit logs. Public journey planning excludes unverified transfers by default. Operator/admin endpoints can create and update transport records.

## Required acquisition boundary

Acquisition should create or update candidate records without making them passenger-visible as verified data. Every candidate should carry, directly or through an acquisition record:

- source type and source reference;
- collector or importing actor;
- capture timestamp and device/GPS accuracy where applicable;
- geometry and coordinate order (longitude, latitude);
- notes and optional media reference;
- review status and verification history.

The existing boolean `is_verified` flags are useful publication gates, but they do not by themselves preserve provenance or review history. The backend now provides `acquisition_submissions` and `verification_events` through the acquisition API. These records are still separate from official passenger records, so verification does not silently fabricate or publish a route, stop or transfer.

## Flows

`collector -> pending submission -> reviewer checks geometry/relationships -> verification event -> validated publication -> publication event`

Rejected or superseded submissions remain auditable. The graph builder must continue to consume only active records and only verified transfers unless a planner explicitly opts into estimates.

## Non-goals

No fabricated GPS tracks, route shapes, stops or verification status. A missing geometry remains missing and is shown as unavailable to passengers.
