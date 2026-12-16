# Microsoft Entra ID

The server accepts Entra ID v2 access tokens by changing environment values. Create an API app registration, set requested access token version to 2, expose `tasks.read`, `tasks.write`, and `tasks.admin` scopes, and register a public test client with delegated permissions and device-code flow enabled. Local Keycloak runs at `http://localhost:8081`.

| Variable | Value |
| --- | --- |
| `OIDC_ISSUER` | `https://login.microsoftonline.com/<TENANT_ID>/v2.0` |
| `OIDC_JWKS_URL` | `https://login.microsoftonline.com/<TENANT_ID>/discovery/v2.0/keys` |
| `OIDC_AUDIENCE` | API application client ID GUID |
| `OIDC_ALLOWED_TENANT` | Tenant ID |

Copy `.env.entra.example` to `.env.entra`, fill in the tenant, API and test client IDs, then run `make up-entra`. `uv run scripts/entra-token.py` prints a device sign-in prompt to stderr and only the access token to stdout. Add `--admin` to request the admin scope.

Entra does not support dynamic client registration for MCP clients, so clients must be pre-registered. Entra places delegated permissions in `scp` rather than requiring an RFC 8707 `resource` parameter; the server validates the audience against `OIDC_AUDIENCE`.
