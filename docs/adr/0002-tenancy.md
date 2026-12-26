# ADR 0002: Multi-tenancy with PostgreSQL row-level security

Status: accepted

Every tenant table has a `tenant_id` and an RLS policy comparing it to the transaction-local
setting `app.tenant_id`. Isolation is enforced by the database, so a missing `.filter(tenant=...)`
in application code cannot leak another company's data.

Rules:
1. The runtime database role must not be a superuser and must not have BYPASSRLS. Tests assert this.
2. Policies use `FORCE ROW LEVEL SECURITY` so table owners are also bound.
3. The tenant is set with `set_config(..., true)` inside a transaction (`TenantMiddleware` wraps
   each request in `transaction.atomic()`), so it cannot leak across pooled connections.
4. No tenant set means zero rows, never all rows.
5. New tenant tables call `enable_tenant_rls()` in a migration; `test_every_tenant_table_has_row_level_security`
   fails the build if one is forgotten.

Tradeoff: a background job or management command must set the tenant explicitly (`tenant_context`).
