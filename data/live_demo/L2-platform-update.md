Platform update: billing migration complete
Update | Project: Platform | 5 December 2026
From: Tomas Novak (Platform lead)

The billing migration was completed on 1 December. Billing now runs as a separate service with its own database, and invoices are built from a nightly billing snapshot instead of live joins.

What this changes for the tracking event store
With the billing migration complete, tracking events no longer need to be joined with billing records or written in the same transaction. The event store now only receives shipment events from carriers.

Carrier event formats differ a lot, so the Platform team would like to revisit the database choice for the event store. Nothing has been decided: the event store stays on PostgreSQL until the Platform team reviews the options.

Other notes
- Billing joins in the event store have been switched off.
- The monthly partitions keep running as they are.
- Questions go to Tomas Novak.
