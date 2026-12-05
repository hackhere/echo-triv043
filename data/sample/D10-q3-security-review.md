Q3 security review summary
Report | All projects | 12 August 2026
Prepared by: Noor Haddad (Security engineer)

Scope
Quarterly review of dependencies, access rights and security findings for all Kestrel Labs services.

Dependency updates
All services were scanned. 37 libraries were updated, including two with published vulnerabilities: a PDF rendering library and a YAML parser. No vulnerable versions remain in production.

Access reviews
Access to production systems was reviewed for 64 people. Eleven accounts belonging to people who changed teams were reduced to read-only access, and three unused service accounts were removed.

Findings
1. Low severity: the staging environment showed detailed error pages to visitors. Fixed on 5 August.
2. Low severity: two internal dashboards let users stay signed in for 30 days. Reduced to 12 hours.

No medium, high or critical findings this quarter.

Next steps
- Turn on multi-factor sign-in for the remaining contractor accounts by 30 September.
- Rotate the shared deployment keys before the next review.
- Next quarterly review: November.
