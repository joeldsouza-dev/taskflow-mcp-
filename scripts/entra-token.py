#!/usr/bin/env python3
"""Acquire an Entra access token using device-code flow."""

import argparse
import sys

import msal
from pydantic_settings import BaseSettings, SettingsConfigDict


class EntraSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env.entra", extra="ignore")

    entra_tenant_id: str
    entra_test_client_id: str
    entra_api_client_id: str


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--admin", action="store_true")
    args = parser.parse_args()
    settings = EntraSettings()
    scopes = [
        f"api://{settings.entra_api_client_id}/tasks.read",
        f"api://{settings.entra_api_client_id}/tasks.write",
    ]
    if args.admin:
        scopes.append(f"api://{settings.entra_api_client_id}/tasks.admin")
    app = msal.PublicClientApplication(
        settings.entra_test_client_id,
        authority=f"https://login.microsoftonline.com/{settings.entra_tenant_id}",
    )
    flow = app.initiate_device_flow(scopes=scopes)
    if "user_code" not in flow:
        raise RuntimeError("Could not start device code flow")
    print(flow["message"], file=sys.stderr)
    result = app.acquire_token_by_device_flow(flow)
    if "access_token" not in result:
        raise RuntimeError("Entra did not return an access token")
    print(result["access_token"])


if __name__ == "__main__":
    main()
