# TaskFlow MCP

[![CI](https://github.com/joeldsouza-dev/taskflow-mcp-/actions/workflows/ci.yml/badge.svg)](https://github.com/joeldsouza-dev/taskflow-mcp-/actions/workflows/ci.yml)

TaskFlow MCP is a remote task-management server using Streamable HTTP.
It validates OAuth 2.0/OIDC access tokens, applies per-tool scopes and task ownership, and audits each tool call.
Keycloak and Jaeger run locally through Docker Compose; the same server supports Microsoft Entra ID.

## Quickstart

Requirements: Python 3.12, uv, Docker Compose v2, and MCP Inspector.

```sh
make up
make token CLIENT=taskflow-writer
```

Open MCP Inspector, select Streamable HTTP, and connect to `http://localhost:8000/mcp`. For OAuth login, use client ID `mcp-inspector`, scopes `tasks.read tasks.write`, and the Keycloak account `alice` / `alice`. The local Keycloak issuer is `http://localhost:8081/realms/taskflow`.

## Tools

| Tool | Scope | Purpose |
| --- | --- | --- |
| `whoami` | `tasks.read` | Show caller identity and scopes |
| `list_tasks` | `tasks.read` | List tasks visible to caller |
| `get_task` | `tasks.read` | Read an owned task |
| `create_task` | `tasks.write` | Create a task owned by caller |
| `update_task_status` | `tasks.write` | Update an owned task |
| `delete_task` | `tasks.admin` | Delete any task as administrator |

## Observability

JSON audit lines include event, caller, tool, outcome, duration, argument names, and trace IDs. Values and tokens are omitted. Jaeger UI runs at [http://localhost:16686](http://localhost:16686).

```json
{"event":"tool_call","audit":true,"tool":"create_task","outcome":"success","subject":"...","client_id":"taskflow-writer","scopes":["tasks.read","tasks.write"],"duration_ms":4.2,"arg_names":["description","title"],"trace_id":"..."}
```

![Jaeger trace](docs/screenshots/jaeger-trace.png)

## Use with Microsoft Entra ID

See [docs/entra-id.md](docs/entra-id.md) for app registration and environment setup.

## Design decisions and limitations

- The server is a resource server only; the identity provider owns user login and token issuance.
- JWKS validation avoids a network introspection request on every MCP call while still validating issuer keys.
- SQLite keeps the local demo dependency-free; it supports a single server instance and is not intended for horizontal scaling.
- The credentials in the imported Keycloak realm are local development values only.

See [docs/architecture.md](docs/architecture.md) for the request path and security model.
