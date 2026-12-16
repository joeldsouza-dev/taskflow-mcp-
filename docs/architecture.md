# Architecture and security

```mermaid
sequenceDiagram
    participant C as MCP client
    participant P as Protected Resource Metadata
    participant I as OIDC issuer
    participant M as /mcp
    participant V as JWT verifier
    participant A as Tool policy
    participant D as SQLite
    C->>P: Discover authorization server
    C->>I: Obtain access token
    C->>M: Streamable HTTP request with bearer token
    M->>V: Validate RS256 signature, issuer, audience and time claims
    V-->>M: Caller identity and scopes
    M->>A: Check required tool scope and ownership
    A->>D: Read or change caller-visible tasks
    D-->>C: Tool result
```

The server is an OAuth resource server. It does not issue tokens or store client credentials. It validates access tokens locally from cached issuer JWKS, then applies scopes and ownership before task operations.

| Tool | Required scope | Ownership rule |
| --- | --- | --- |
| `whoami`, `list_tasks`, `get_task` | `tasks.read` | Readers see their own tasks; admins can list all |
| `create_task`, `update_task_status` | `tasks.write` | Task owner or admin |
| `delete_task` | `tasks.admin` | Admin only |

Every tool call creates one JSON audit event with caller subject, client ID, granted scopes, outcome, duration, argument names, and trace context. Titles, descriptions, argument values, bearer tokens, authorization headers, secrets, and passwords are never logged. Non-owner lookups return `task not found` to avoid revealing task existence. The MCP SDK validates tool input before calling our functions, so invalid-schema requests do not produce an application audit event.

Tracing creates an HTTP span, token-verification span, tool span, and SQLite operation span. Jaeger receives OTLP/HTTP; audit event trace IDs correlate logs and traces.
