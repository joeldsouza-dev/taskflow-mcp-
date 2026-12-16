"""OIDC JWT verification using the issuer's rotating JWKS keys."""

import asyncio
from typing import Any

import jwt
import structlog
from jwt import PyJWKClient
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.provider import TokenVerifier as TokenVerifierProtocol
from opentelemetry import trace

from taskflow_mcp.config import Settings

logger = structlog.get_logger(__name__)
ALLOWED_SCOPES = {"tasks.read", "tasks.write", "tasks.admin"}


class JwtTokenVerifier(TokenVerifierProtocol):
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.jwks = PyJWKClient(
            str(settings.oidc_jwks_url), cache_keys=True, cache_jwk_set=True, lifespan=300
        )

    async def verify_token(self, token: str) -> AccessToken | None:
        with trace.get_tracer("taskflow_mcp.auth").start_as_current_span(
            "auth.verify_token"
        ) as span:
            result = await self._verify_token(token)
            span.set_attribute("auth.outcome", "accepted" if result is not None else "rejected")
            if result is None:
                span.set_attribute("auth.reject_reason", "invalid_token")
            return result

    async def _verify_token(self, token: str) -> AccessToken | None:
        reason = "malformed"
        try:
            key = await asyncio.to_thread(self.jwks.get_signing_key_from_jwt, token)
            claims: dict[str, Any] = jwt.decode(
                token,
                key.key,
                algorithms=["RS256"],
                audience=self.settings.oidc_audience,
                issuer=self.settings.oidc_issuer,
                leeway=self.settings.oidc_leeway_seconds,
                options={"require": ["exp", "iat", "iss", "aud", "sub"]},
            )
            reason = "bad_tenant"
            tenant = self.settings.oidc_allowed_tenant
            if tenant is not None and claims.get("tid") != tenant:
                raise ValueError("tenant mismatch")
            scopes = set(str(claims.get("scp", "")).split())
            scopes.update(str(claims.get("scope", "")).split())
            roles = claims.get("roles", [])
            if isinstance(roles, list):
                scopes.update(str(role) for role in roles)
            client_id = next(
                (str(claims[k]) for k in ("azp", "client_id", "appid") if claims.get(k)),
                "unknown",
            )
            return AccessToken(
                token=token,
                client_id=client_id,
                scopes=sorted(scopes & ALLOWED_SCOPES),
                expires_at=int(claims["exp"]),
                resource=str(self.settings.mcp_public_url),
                subject=str(claims["sub"]),
            )
        except jwt.ExpiredSignatureError:
            reason = "expired"
        except jwt.ImmatureSignatureError:
            reason = "not_yet_valid"
        except jwt.InvalidAudienceError:
            reason = "bad_audience"
        except jwt.InvalidIssuerError:
            reason = "bad_issuer"
        except jwt.InvalidSignatureError:
            reason = "bad_signature"
        except jwt.MissingRequiredClaimError:
            reason = "missing_claim"
        except (jwt.PyJWKClientError, jwt.PyJWKClientConnectionError):
            reason = "jwks_unavailable"
        except Exception as exc:
            logger.debug("auth.token_verification_error", error_type=type(exc).__name__)
        logger.warning("auth.token_rejected", reason=reason)
        return None
