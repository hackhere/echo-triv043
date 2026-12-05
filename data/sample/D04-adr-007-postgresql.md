ADR-007: PostgreSQL for billing-linked tracking events
Status: Approved
Date: 2026-04-10
Deciders: Lena Fischer (CTO), Priya Raman (Payments lead), Sam Okafor (SRE)

Context
Shipment tracking events must be joined with billing records for invoicing, and some writes must update an event and its billing row in one transaction. The team has deep PostgreSQL experience and already runs PostgreSQL for Beacon.

Decision
We will store billing-linked tracking events in PostgreSQL, using monthly table partitioning.

Alternatives considered
MongoDB: rejected because billing joins and multi-record transactions would be harder to guarantee, and it would add a second database to operate.
A dedicated time-series database: rejected for now because the expected volume (about 2 million events per month) does not justify a new system.

Scope
This decision covers tracking events that are linked to billing. It does not restrict databases for isolated analytics or experiments.

Consequences
Beacon and tracking share operational tooling. Revisit if billing joins or transactional requirements change.
