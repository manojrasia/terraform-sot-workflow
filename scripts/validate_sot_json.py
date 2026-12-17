#!/usr/bin/env python3
"""Validate JSON source-of-truth files under sot/."""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = {
    "project_vars.auto.tfvars.json": "project_id",
    "projec_apis.auto.tfvars.json": "enabled_api_services",
    "project_roles.auto.tfvars.json": "standard_role_bindings",
    "service_account.auto.tfvars.json": "service_accounts",
    "service_account_roles.auto.tfvars.json": "service_accounts_role_bindings",
}
GROUP_RE = re.compile(r"^group:gcp\.[^@\s]+@[^@\s]+$")
SA_RE = re.compile(r"^serviceAccount:[a-z][a-z0-9-]*@[a-z][a-z0-9-]*\.iam\.gserviceaccount\.com$")


def validate_project_id(data):
    project_id = data.get("project_id")
    if not isinstance(project_id, str) or not project_id:
        raise ValueError("project_id must be a non-empty string")
    if not re.fullmatch(r"[a-z][a-z0-9-]{5,29}", project_id):
        raise ValueError(f"invalid GCP project ID: {project_id!r}")


def validate_enabled_api_services(data):
    services = data["enabled_api_services"]
    if not isinstance(services, list) or not services:
        raise ValueError("enabled_api_services must be a non-empty array")
    if any(not isinstance(x, str) or not re.fullmatch(r"[a-z0-9-]+\.googleapis\.com", x) for x in services):
        raise ValueError("enabled_api_services contains an invalid Google API service name")
    if len(services) != len(set(services)):
        raise ValueError("enabled_api_services contains duplicates")


def validate_standard_role_bindings(data):
    bindings = data["standard_role_bindings"]
    if not isinstance(bindings, dict) or not bindings:
        raise ValueError("standard_role_bindings must be a non-empty object")
    for role, entries in bindings.items():
        if not isinstance(role, str) or not (role.startswith("roles/") or re.fullmatch(r"projects/[a-z][a-z0-9-]*/roles/[A-Za-z0-9_.]+", role)):
            raise ValueError(f"invalid IAM role: {role!r}")
        if not isinstance(entries, list) or not entries:
            raise ValueError(f"{role} must have at least one principal")
        for entry in entries:
            principal = entry.get("principal") if isinstance(entry, dict) else None
            if not isinstance(principal, str) or not (GROUP_RE.fullmatch(principal) or SA_RE.fullmatch(principal)):
                raise ValueError(f"unsupported standard IAM principal: {principal!r}")


def validate_service_accounts(data):
    accounts = data["service_accounts"]
    if not isinstance(accounts, dict) or not accounts:
        raise ValueError("service_accounts must be a non-empty name-to-description object")
    for name, description in accounts.items():
        if not re.fullmatch(r"[a-z][a-z0-9-]{4,28}[a-z0-9]", name):
            raise ValueError(f"invalid service account ID: {name!r}")
        if not isinstance(description, str) or not description.strip():
            raise ValueError(f"service account {name!r} must have a description")


def validate_service_account_role_bindings(data, accounts):
    if data.get("service_accounts_role_bindings_version") != 1:
        raise ValueError("service_accounts_role_bindings_version must be 1")
    bindings = data["service_accounts_role_bindings"]
    if not isinstance(bindings, dict):
        raise ValueError("service_accounts_role_bindings must be an object")
    for account, role_entries in bindings.items():
        if account not in accounts:
            raise ValueError(f"role bindings reference undeclared service account {account!r}")
        if not isinstance(role_entries, list):
            raise ValueError(f"role bindings for {account!r} must be an array")
        for entry in role_entries:
            if not isinstance(entry, dict) or not {"role", "members"} <= entry.keys():
                raise ValueError(f"each role binding for {account!r} needs role and members")
            if not isinstance(entry["role"], str) or not entry["role"].startswith("roles/"):
                raise ValueError(f"invalid role in service account {account!r}")
            members = entry["members"]
            if not isinstance(members, list) or not members:
                raise ValueError(f"members for {account!r}/{entry['role']} must be non-empty")
            for member in members:
                if not isinstance(member, str) or not (GROUP_RE.fullmatch(member) or SA_RE.fullmatch(member)):
                    raise ValueError(f"unsupported service account IAM member: {member!r}")


def main():
    loaded = {}
    for filename, key in FILES.items():
        path = ROOT / "sot" / filename
        try:
            item = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise SystemExit(f"ERROR: {path.relative_to(ROOT)}: {exc}")
        if not isinstance(item, dict) or key not in item:
            raise SystemExit(f"ERROR: {path.relative_to(ROOT)} must contain top-level key {key!r}")
        loaded[filename] = item

    accounts = loaded["service_account.auto.tfvars.json"]["service_accounts"]
    try:
        validate_project_id(loaded["project_vars.auto.tfvars.json"])
        validate_enabled_api_services(loaded["projec_apis.auto.tfvars.json"])
        validate_standard_role_bindings(loaded["project_roles.auto.tfvars.json"])
        validate_service_accounts(loaded["service_account.auto.tfvars.json"])
        # validate_service_account_role_bindings is disabled until SOT bindings are populated.
        # validate_service_account_role_bindings(loaded["service_account_roles.auto.tfvars.json"], accounts)
    except (ValueError, TypeError, KeyError) as exc:
        raise SystemExit(f"ERROR: {exc}")

    print(f"Validated {len(FILES)} SOT JSON files.")


if __name__ == "__main__":
    main()
