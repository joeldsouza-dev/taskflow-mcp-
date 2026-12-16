import time
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.utils import base64url_encode
from pytest_httpserver import HTTPServer

from taskflow_mcp.auth import JwtTokenVerifier
from taskflow_mcp.config import Settings


def _jwk(key: rsa.RSAPrivateKey) -> dict[str, str]:
    numbers = key.public_key().public_numbers()
    return {
        "kty": "RSA",
        "use": "sig",
        "alg": "RS256",
        "kid": "test-key",
        "n": base64url_encode(
            numbers.n.to_bytes((numbers.n.bit_length() + 7) // 8, "big")
        ).decode(),
        "e": base64url_encode(
            numbers.e.to_bytes((numbers.e.bit_length() + 7) // 8, "big")
        ).decode(),
    }


@pytest.fixture
def verifier(httpserver: HTTPServer, signing_key: rsa.RSAPrivateKey) -> JwtTokenVerifier:
    httpserver.expect_request("/jwks").respond_with_json({"keys": [_jwk(signing_key)]})
    return JwtTokenVerifier(
        Settings(
            mcp_public_url="http://localhost:8000/mcp",
            oidc_issuer="https://issuer.example/",
            oidc_jwks_url=httpserver.url_for("/jwks"),
            oidc_audience=["taskflow-api"],
        )
    )


@pytest.fixture
def signing_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _token(key: rsa.RSAPrivateKey, **overrides: Any) -> str:
    now = int(time.time())
    claims: dict[str, Any] = {
        "iss": "https://issuer.example/",
        "aud": "taskflow-api",
        "sub": "alice",
        "azp": "taskflow-writer",
        "scope": "tasks.read tasks.write unknown.scope",
        "iat": now,
        "exp": now + 300,
    }
    claims.update(overrides)
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": "test-key"})


async def test_valid_token_returns_identity_and_filtered_scopes(
    verifier: JwtTokenVerifier, signing_key: rsa.RSAPrivateKey
) -> None:
    result = await verifier.verify_token(_token(signing_key))
    assert result is not None
    assert result.subject == "alice"
    assert result.client_id == "taskflow-writer"
    assert result.scopes == ["tasks.read", "tasks.write"]


@pytest.mark.parametrize(
    "claims",
    [
        {"exp": int(time.time()) - 60},
        {"nbf": int(time.time()) + 300},
        {"aud": "other-api"},
        {"iss": "https://other.example/"},
        {"sub": None},
    ],
)
async def test_invalid_claims_are_rejected(
    verifier: JwtTokenVerifier, signing_key: rsa.RSAPrivateKey, claims: dict[str, Any]
) -> None:
    assert await verifier.verify_token(_token(signing_key, **claims)) is None


async def test_wrong_signing_key_is_rejected(
    verifier: JwtTokenVerifier,
) -> None:
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    bad = _token(other)
    assert await verifier.verify_token(bad) is None


async def test_non_rs256_and_unsigned_tokens_are_rejected(
    verifier: JwtTokenVerifier, signing_key: rsa.RSAPrivateKey
) -> None:
    payload = {
        "iss": "https://issuer.example/",
        "aud": "taskflow-api",
        "sub": "alice",
        "iat": int(time.time()),
        "exp": int(time.time()) + 300,
    }
    hmac_token = jwt.encode(
        payload, b"public-key-bytes", algorithm="HS256", headers={"kid": "test-key"}
    )
    unsigned = jwt.encode(payload, key=None, algorithm=None, headers={"kid": "test-key"})
    assert await verifier.verify_token(hmac_token) is None
    assert await verifier.verify_token(unsigned) is None


async def test_entra_v2_scopes_and_tenant_are_validated(
    verifier: JwtTokenVerifier, signing_key: rsa.RSAPrivateKey
) -> None:
    verifier.settings.oidc_allowed_tenant = "tenant-a"
    valid = _token(
        signing_key,
        tid="tenant-a",
        scp="tasks.read tasks.write",
        scope="",
        roles=["tasks.admin"],
    )
    result = await verifier.verify_token(valid)
    assert result is not None
    assert result.scopes == ["tasks.admin", "tasks.read", "tasks.write"]
    invalid = _token(signing_key, tid="tenant-b", scp="tasks.read")
    assert await verifier.verify_token(invalid) is None
