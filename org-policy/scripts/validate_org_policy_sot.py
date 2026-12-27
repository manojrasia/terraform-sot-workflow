#!/usr/bin/env python3
"""Validate org-policy SOT JSON files under org-policy/sot/.

Run with --allow-placeholders to skip the REPLACE_WITH_* check (used for PR
syntax validation before real IDs are filled in).
"""

import json
import re
import sys
from pathlib import Path

SOT = Path(__file__).resolve().parents[1] / "sot"
CONSTRAINT_RE = re.compile(r"^(custom\.)?[A-Za-z0-9.]+$")
SA_ID_RE = re.compile(r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
ROLE_RE = re.compile(r"^(roles/[A-Za-z0-9_.]+|projects/[a-z][a-z0-9-]*/roles/[A-Za-z0-9_.]+)$")
MEMBER_RE = re.compile(r"^(sa:[a-z][a-z0-9-]{4,28}[a-z0-9]|serviceAccount:[^@\s]+@[^@\s]+|group:[^@\s]+@[^@\s]+)$")
COMMON_KEYS = {"enabled", "description"}
LIST_KEYS = {"allowed_values", "denied_values", "allow_all", "deny_all", "inherit_from_parent"} | COMMON_KEYS


def load(name):
    try:
        data = json.loads((SOT / name).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        sys.exit(f"ERROR: sot/{name}: {exc}")
    if not isinstance(data, dict):
        sys.exit(f"ERROR: sot/{name} must be a JSON object")
    return data


def check_constraint(name):
    if name.startswith("constraints/") or not CONSTRAINT_RE.fullmatch(name):
        raise ValueError(f"invalid constraint name {name!r} (omit the 'constraints/' prefix)")


def check_common(name, body):
    if "enabled" in body and not isinstance(body["enabled"], bool):
        raise ValueError(f"{name}: enabled must be true or false")
    if "description" in body and not isinstance(body["description"], str):
        raise ValueError(f"{name}: description must be a string")


def check_boolean(policies, where):
    for name, body in policies.items():
        check_constraint(name)
        if not isinstance(body, dict) or "enforce" not in body or not set(body) <= {"enforce"} | COMMON_KEYS or not isinstance(body["enforce"], bool):
            raise ValueError(f"{where}: boolean policy {name!r} needs \"enforce\": true|false (optional: enabled, description)")
        check_common(name, body)


def check_list(policies, where):
    for name, body in policies.items():
        check_constraint(name)
        if not isinstance(body, dict) or not body or not set(body) <= LIST_KEYS:
            raise ValueError(f"{where}: list policy {name!r} has missing or unknown keys (allowed: {sorted(LIST_KEYS)})")
        check_common(name, body)
        if body.get("enabled") is False:
            continue  # disabled template entries may hold placeholder/empty values
        for key in ("allowed_values", "denied_values"):
            vals = body.get(key, [])
            if not isinstance(vals, list) or any(not isinstance(v, str) or not v for v in vals):
                raise ValueError(f"{where}: {name}.{key} must be a list of non-empty strings")
            if len(vals) != len(set(vals)):
                raise ValueError(f"{where}: {name}.{key} has duplicates")
        modes = [bool(body.get("allow_all")), bool(body.get("deny_all")), bool(body.get("allowed_values") or body.get("denied_values"))]
        if sum(modes) != 1:
            raise ValueError(f"{where}: {name} must set exactly one of allow_all, deny_all, allowed/denied_values")


def check_service_accounts(data):
    accounts = data.get("service_accounts", {})
    if not isinstance(accounts, dict):
        raise ValueError("service_accounts must be an object of id -> description")
    for name, desc in accounts.items():
        if not SA_ID_RE.fullmatch(name):
            raise ValueError(f"invalid service account ID {name!r}")
        if not isinstance(desc, str) or not desc.strip():
            raise ValueError(f"service account {name!r} needs a description")
    bindings = data.get("project_iam_bindings", {})
    if not isinstance(bindings, dict):
        raise ValueError("project_iam_bindings must be an object of role -> members")
    for role, members in bindings.items():
        if not ROLE_RE.fullmatch(role):
            raise ValueError(f"invalid IAM role {role!r}")
        if not isinstance(members, list) or not members or len(members) != len(set(members)):
            raise ValueError(f"{role}: members must be a non-empty list without duplicates")
        for m in members:
            if not isinstance(m, str) or not MEMBER_RE.fullmatch(m):
                raise ValueError(f"{role}: unsupported member {m!r} (use sa:<key>, serviceAccount:, or group:)")
            if m.startswith("sa:") and m[3:] not in accounts:
                raise ValueError(f"{role}: {m!r} references an undeclared service account")


def main():
    allow_placeholders = "--allow-placeholders" in sys.argv
    policies = load("org_policies.auto.tfvars.json")
    settings = policies
    accounts = load("service_accounts.auto.tfvars.json")

    try:
        if not re.fullmatch(r"[a-z][a-z0-9-]{4,28}[a-z0-9]", settings.get("target_project_id", "")):
            raise ValueError("target_project_id must be a valid project ID")
        if not settings.get("quota_project_id"):
            raise ValueError("quota_project_id is required")

        check_service_accounts(accounts)
        booleans = policies.get("boolean_policies", {})
        lists = policies.get("list_policies", {})
        check_boolean(booleans, "baseline")
        check_list(lists, "baseline")
        both = set(booleans) & set(lists)
        if both:
            raise ValueError(f"constraint(s) declared as both boolean and list: {sorted(both)}")
    except ValueError as exc:
        sys.exit(f"ERROR: {exc}")

    if not allow_placeholders:
        def enabled_only(section):
            return {k: v for k, v in section.items() if v.get("enabled", True)}

        raw = json.dumps(
            [enabled_only(booleans), enabled_only(lists), settings.get("target_project_id"), settings.get("quota_project_id"), accounts]
        )
        left = sorted(set(re.findall(r"REPLACE_WITH_[A-Z_]+", raw)))
        if left:
            sys.exit(f"ERROR: unresolved placeholders: {', '.join(left)}")

    print("Org policy SOT is valid.")


if __name__ == "__main__":
    main()
