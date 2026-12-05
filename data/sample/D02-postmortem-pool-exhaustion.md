PM-2026-03: Checkout timeouts and connection pool exhaustion
Post-mortem | Project: Beacon | 22 March 2026
Led by: Sam Okafor (SRE), with Priya Raman (Payments lead) and Wei Zhang (Backend engineer)
Status: Complete

Summary
Between 17 and 20 March, checkout returned intermittent 504 errors during traffic peaks (ticket BEACON-418). About 3% of checkout attempts failed at peak.

Root cause
Root cause: the retry wrapper opened a new session on every attempt and never closed it when the attempt failed. Each failed call to the payment provider left one database connection checked out. Under load, failures and retries rose together, so the pool (size 5, overflow 10) emptied within minutes and new requests waited until the gateway timed out.

Fix
- Sessions opened by the retry wrapper are now context-managed, so they are always closed, including when an attempt fails.
- Pool size raised to 20 with pre-ping enabled, so dead connections are replaced instead of handed out.
- PgBouncer added in transaction mode in front of the shared PostgreSQL cluster.
- An alert fires when pool usage stays above 80% for five minutes.

Verification
A load test at twice the March peak ran for two hours with no 504s. Open connections returned to normal within a minute after the test ended.

Lessons
- Code that retries database work must close its session on every path, not only on success.
- Adding more pods made the problem worse, because each pod opened more connections.
- A full pool or "too many connections" during retries is a sign of leaked sessions, not only of high traffic.

Follow-ups
- Apply the same session handling to every service that uses the shared PostgreSQL cluster. Owner: Sam Okafor. Status: Beacon done; other teams not checked yet.
