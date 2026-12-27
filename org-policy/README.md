# GCP Org Policy – SOT Terraform (project scope)

Applies org-policy constraints (and the service accounts / IAM bindings that manage them) to one GCP project. JSON files in `sot/` are the source of truth; Terraform applies them; GitHub Actions plans on pull requests and applies on `main` after approval.

```text
org-policy/
├── sot/
│   ├── org_policies.auto.tfvars.json       target project, quota project, policies
│   └── service_accounts.auto.tfvars.json   service accounts + project IAM bindings
├── terraform/                              root module (reads sot/)
│   ├── versions.tf  provider + GCS backend
│   ├── variables.tf inputs
│   ├── main.tf      calls the module
│   ├── service_accounts.tf  service accounts + IAM bindings
│   └── outputs.tf
├── modules/org_policy/                     reusable module (org / folder / project)
└── scripts/validate_org_policy_sot.py      JSON validator
.github/workflows/terraform-org-policy.yml  CI (validate → plan on PR → apply on main)
```

Current target: `cs-hc-a2be1b13e9214ce68c1ed28d` (Hybrid Connectivity).

---

## How it works

1. You edit JSON in `sot/`.
2. `validate_org_policy_sot.py` checks the JSON (names, types, no placeholders).
3. Terraform reads both JSON files as variable files:
   - `module "baseline"` creates one `google_org_policy_policy` per constraint on `projects/<target_project_id>`.
   - `service_accounts.tf` creates service accounts and additive `google_project_iam_member` bindings.
4. On a PR, CI runs `terraform plan`. On merge to `main`, CI runs `plan` + `apply` after the `gcp-org-policy` environment approval.

---

## Setup from scratch (do once)

You need: `gcloud`, `terraform` (>= 1.5), `python3`, `jq`, and `gh` (optional), plus a user with Owner (or equivalent) on the project.

### Step 1 – Log in and select the project

```bash
gcloud auth login
export P=cs-hc-a2be1b13e9214ce68c1ed28d
gcloud config set project $P
```

### Step 2 – Enable the required APIs

```bash
gcloud services enable \
  orgpolicy.googleapis.com \
  cloudresourcemanager.googleapis.com \
  iam.googleapis.com \
  iamcredentials.googleapis.com \
  sts.googleapis.com \
  storage.googleapis.com \
  --project $P
```

`orgpolicy` = policy API, `cloudresourcemanager`/`iam` = project IAM and service accounts, `iamcredentials`/`sts` = GitHub Workload Identity Federation, `storage` = state bucket.

### Step 3 – Create the Terraform state bucket

Pick a globally unique name and a region.

```bash
export BUCKET=<globally-unique-bucket-name>
gcloud storage buckets create gs://$BUCKET --project=$P --location=asia-south1 \
  --uniform-bucket-level-access --public-access-prevention
gcloud storage buckets update gs://$BUCKET --versioning
```

### Step 4 – Create the CI service account (the identity Terraform runs as)

Terraform cannot create the identity it runs as, so this one is created by hand. It is **not** in the SOT.

```bash
gcloud iam service-accounts create terraform-ci --project $P --display-name "Terraform CI (org policy)"
export CI=terraform-ci@$P.iam.gserviceaccount.com

for r in orgpolicy.policyAdmin iam.serviceAccountAdmin resourcemanager.projectIamAdmin serviceusage.serviceUsageConsumer; do
  gcloud projects add-iam-policy-binding $P --member serviceAccount:$CI --role roles/$r
done

gcloud storage buckets add-iam-policy-binding gs://$BUCKET \
  --member serviceAccount:$CI --role roles/storage.objectAdmin
```

| Role | Why |
|---|---|
| `orgpolicy.policyAdmin` | create/update org policies on the project |
| `iam.serviceAccountAdmin` | create the service accounts listed in the SOT |
| `resourcemanager.projectIamAdmin` | grant the project roles listed in the SOT |
| `serviceusage.serviceUsageConsumer` | use the project as API quota project |
| `storage.objectAdmin` (bucket) | read/write Terraform state |

### Step 5 – Set up GitHub Workload Identity Federation (no JSON keys)

Replace `<owner>/<repo>` with your GitHub repository (e.g. `myuser/terraform-sot-workflow`).

```bash
export REPO=<owner>/<repo>
export PROJECT_NUMBER=$(gcloud projects describe $P --format='value(projectNumber)')

gcloud iam workload-identity-pools create github-pool \
  --project=$P --location=global --display-name="GitHub"

gcloud iam workload-identity-pools providers create-oidc github-provider \
  --project=$P --location=global --workload-identity-pool=github-pool \
  --issuer-uri="https://token.actions.githubusercontent.com" \
  --attribute-mapping="google.subject=assertion.sub,attribute.repository=assertion.repository,attribute.ref=assertion.ref" \
  --attribute-condition="assertion.repository=='$REPO'"

gcloud iam service-accounts add-iam-policy-binding $CI --project=$P \
  --role=roles/iam.workloadIdentityUser \
  --member="principalSet://iam.googleapis.com/projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/github-pool/attribute.repository/$REPO"

# value for GCP_WIF_PROVIDER:
echo "projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/github-pool/providers/github-provider"
```

The attribute condition limits the provider to your repository only.

### Step 6 – Configure GitHub

Repository **variables** (Settings → Secrets and variables → Actions → Variables), or with `gh`:

```bash
gh variable set GCP_WIF_PROVIDER  --body "projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/github-pool/providers/github-provider"
gh variable set GCP_TERRAFORM_SA  --body "$CI"
gh variable set TF_STATE_BUCKET   --body "$BUCKET"
```

Then create an **Environment** named `gcp-org-policy` (Settings → Environments) and add yourself as a required reviewer. Protect the `main` branch (require PRs).

### Step 7 – Fill in the SOT

Edit `sot/org_policies.auto.tfvars.json`:

| Key | Meaning |
|---|---|
| `target_project_id` | project that receives the policies |
| `quota_project_id` | project used for Org Policy API quota (can be the same) |
| `boolean_policies` | `"<constraint>": { "enforce": true }` |
| `list_policies` | `"<constraint>": { "allowed_values": [...] }`, or `denied_values`, or `"allow_all": true` / `"deny_all": true` |

Constraint names are written **without** the `constraints/` prefix (`compute.requireOsLogin`).

Every policy entry also accepts two optional fields:

| Field | Default | Meaning |
|---|---|---|
| `enabled` | `true` | `false` keeps the entry in the template but Terraform ignores it (nothing is created, or the policy is removed if it was applied before) |
| `description` | empty | free-text note for reviewers; not sent to GCP |

The file ships as a template: the safe baseline is `enabled: true`, and policies that need your own values (VPN peer IPs, Interconnect resources, VPC peering, Cloud NAT, trusted image projects, allowed APIs) are `enabled: false` with `REPLACE_WITH_*` placeholders. To turn one on, replace the placeholder with your real value and set `"enabled": true`. The validator rejects an enabled entry that still has a placeholder.

Edit `sot/service_accounts.auto.tfvars.json`:

```json
{
  "service_accounts": { "org-policy-admin": "Applies org policies on this project (used by CI)" },
  "project_iam_bindings": {
    "roles/orgpolicy.policyAdmin": ["sa:org-policy-admin"]
  }
}
```

`sa:<key>` refers to an account declared in `service_accounts`. `serviceAccount:...@...` and `group:...@...` members also work. Bindings are additive; existing project IAM is never removed.

### Step 8 – Validate locally

```bash
python3 org-policy/scripts/validate_org_policy_sot.py
terraform fmt -check -recursive org-policy
terraform -chdir=org-policy/terraform init -backend=false && terraform -chdir=org-policy/terraform validate
```

### Step 9 – First plan (local, as yourself)

```bash
gcloud auth application-default login
terraform -chdir=org-policy/terraform init -backend-config="bucket=$BUCKET"
terraform -chdir=org-policy/terraform plan \
  -var-file=../sot/org_policies.auto.tfvars.json \
  -var-file=../sot/service_accounts.auto.tfvars.json
```

Review the plan. Org policies only affect **new** changes; existing resources are not modified, but they can block future updates to them.

### Step 10 – Apply through Git

```bash
git checkout -b add-baseline-policies
git add . && git commit -m "Add org policy baseline"
git push -u origin add-baseline-policies
```

Open a PR targeting `org` (or `main`) → CI validates and posts the plan in the job summary → merge → the push to `org`/`main` triggers CI to plan again and apply, after approval of the `gcp-org-policy` environment. Remove the required reviewers from that environment if you want the apply to run automatically with no approval.

(You can also apply locally by adding `-out=tfplan` to the plan command and running `terraform -chdir=org-policy/terraform apply tfplan`.)

### Step 11 – Verify

```bash
gcloud org-policies list --project=$P
gcloud org-policies describe compute.requireOsLogin --project=$P --effective
gcloud iam service-accounts list --project=$P
```

---

## SOT reference with examples

All fields below go in `sot/org_policies.auto.tfvars.json`. Constraint names never include the `constraints/` prefix.

### Boolean policies

A boolean constraint is either enforced or not. Fields: `enforce` (required), `enabled`, `description`.

```json
{
  "boolean_policies": {
    "compute.requireOsLogin": {
      "enforce": true,
      "enabled": true,
      "description": "Require OS Login on VMs"
    },
    "compute.disableNestedVirtualization": {
      "enforce": false,
      "description": "Explicitly NOT enforced on this project (overrides a parent that enforces it)"
    },
    "compute.disableAllIpv6": {
      "enforce": true,
      "enabled": false,
      "description": "Kept in the file but ignored by Terraform until enabled is true"
    }
  }
}
```

| Case | Result |
|---|---|
| `enforce: true` | constraint is enforced on the project |
| `enforce: false` | policy is created and explicitly turns the constraint off here, even if a parent enforces it |
| `enabled: false` | entry is ignored; no policy is created (or it is deleted if applied earlier), so the parent/default applies |
| `enabled` omitted | same as `true` |

### List policies

A list constraint restricts a set of values. Use **exactly one** of: `allowed_values` and/or `denied_values`, `allow_all`, or `deny_all`. Fields: `allowed_values`, `denied_values`, `allow_all`, `deny_all`, `inherit_from_parent`, `enabled`, `description`.

```json
{
  "list_policies": {
    "iam.allowedPolicyMemberDomains": {
      "allowed_values": ["C028lzj12"],
      "description": "Allow list: only this directory customer ID"
    },
    "gcp.restrictTLSVersion": {
      "denied_values": ["TLS_VERSION_1", "TLS_VERSION_1_1"],
      "description": "Deny list: block these values, allow everything else"
    },
    "compute.vmExternalIpAccess": {
      "deny_all": true,
      "description": "Deny every value (no VM may have an external IP)"
    },
    "compute.restrictVpcPeering": {
      "allow_all": true,
      "description": "Allow every value (removes a restriction set by a parent)"
    },
    "gcp.resourceLocations": {
      "allowed_values": ["in:us-locations", "us-central1"],
      "inherit_from_parent": true,
      "description": "Merge these values with the parent's allowed values"
    },
    "compute.restrictVpnPeerIPs": {
      "allowed_values": ["203.0.113.10", "203.0.113.11"],
      "enabled": false,
      "description": "Template entry, turn on after putting real peer IPs and setting enabled to true"
    }
  }
}
```

| Field | Meaning |
|---|---|
| `allowed_values` | only these values are permitted |
| `denied_values` | these values are blocked, all others permitted |
| `allow_all: true` | no restriction on the constraint |
| `deny_all: true` | nothing is permitted |
| `inherit_from_parent: true` | combine with the parent's values instead of replacing them (cannot be used with `allow_all` / `deny_all`) |

Common value formats:

| Format | Example | Used by |
|---|---|---|
| value group | `in:us-locations`, `in:eu-locations` | `gcp.resourceLocations` |
| region / zone | `us-central1`, `us-central1-a` | `gcp.resourceLocations` |
| project subtree | `under:projects/my-project` | VPC peering, Interconnect, Shared VPC |
| exact resource | `is:projects/my-project/global/networks/vpc1` | many `compute.*` constraints |
| instance path | `projects/my-project/zones/us-central1-a/instances/bastion` | `compute.vmExternalIpAccess` |
| directory customer ID | `C028lzj12` | `iam.allowedPolicyMemberDomains` |
| IP address | `203.0.113.10` | `compute.restrictVpnPeerIPs` |
| API name | `compute.googleapis.com` | `gcp.restrictServiceUsage` |

Check the exact value format for a constraint before using it:

```bash
gcloud org-policies describe <constraint> --project=$P --effective
```

Exempt one VM from the external IP block instead of using `deny_all`:

```json
"compute.vmExternalIpAccess": {
  "allowed_values": ["projects/cs-hc-a2be1b13e9214ce68c1ed28d/zones/us-central1-a/instances/bastion"]
}
```

### Project settings

```json
{
  "target_project_id": "cs-hc-a2be1b13e9214ce68c1ed28d",
  "quota_project_id": "cs-hc-a2be1b13e9214ce68c1ed28d"
}
```

### Service accounts and IAM bindings (`sot/service_accounts.auto.tfvars.json`)

```json
{
  "service_accounts": {
    "org-policy-admin": "Applies org policies on this project (used by CI)",
    "network-auditor": "Read-only network auditing"
  },
  "project_iam_bindings": {
    "roles/orgpolicy.policyAdmin": ["sa:org-policy-admin"],
    "roles/compute.networkViewer": [
      "sa:network-auditor",
      "serviceAccount:existing-sa@other-project.iam.gserviceaccount.com",
      "group:gcp.hybrid.netops@cloudworksforme.in"
    ]
  }
}
```

| Member format | Meaning |
|---|---|
| `sa:<key>` | a service account declared in `service_accounts` (email resolved by Terraform) |
| `serviceAccount:<email>` | an existing service account |
| `group:<email>` | a Google group |

Service account IDs are 6-30 characters, lowercase letters, digits and hyphens. Bindings are additive and never remove existing project IAM. Users (`user:`) are not accepted.

### How the JSON is used (JSON → Terraform → GCP)

Each entry becomes one `google_org_policy_policy` resource named `projects/<target_project_id>/policies/<constraint>`. The module reads the JSON keys like this:

```text
boolean_policies["compute.requireOsLogin"] = { "enforce": true }
  -> google_org_policy_policy.boolean["compute.requireOsLogin"]
     spec { rules { enforce = "TRUE" } }

list_policies["iam.allowedPolicyMemberDomains"] = { "allowed_values": ["C028lzj12"] }
  -> google_org_policy_policy.list["iam.allowedPolicyMemberDomains"]
     spec { rules { values { allowed_values = ["C028lzj12"] } } }

list_policies["compute.vmExternalIpAccess"] = { "deny_all": true }
  -> spec { rules { deny_all = "TRUE" } }

list_policies["compute.restrictVpcPeering"] = { "allow_all": true }
  -> spec { rules { allow_all = "TRUE" } }

list_policies["gcp.resourceLocations"] = { "allowed_values": [...], "inherit_from_parent": true }
  -> spec { inherit_from_parent = true  rules { values { allowed_values = [...] } } }

any entry with "enabled": false
  -> no resource is created (a previously created one is destroyed)

service_accounts["network-auditor"] = "description"
  -> google_service_account  (account_id = network-auditor)

project_iam_bindings["roles/compute.networkViewer"] = ["sa:network-auditor", "group:..."]
  -> one google_project_iam_member per role + member
     (sa:network-auditor is replaced by serviceAccount:network-auditor@<project>.iam.gserviceaccount.com)
```

The same policy as seen by `gcloud org-policies describe` after apply:

```yaml
name: projects/<project-number>/policies/iam.allowedPolicyMemberDomains
spec:
  rules:
  - values:
      allowedValues:
      - C028lzj12
```

**Worked example: add a bastion exemption and block a TLS version**

1. Edit the JSON:

```json
{
  "list_policies": {
    "compute.vmExternalIpAccess": {
      "allowed_values": ["projects/cs-hc-a2be1b13e9214ce68c1ed28d/zones/us-central1-a/instances/bastion"],
      "description": "Only the bastion may have an external IP"
    },
    "gcp.restrictTLSVersion": {
      "denied_values": ["TLS_VERSION_1", "TLS_VERSION_1_1"]
    }
  }
}
```

(In the real file these sit beside your other `list_policies` entries, replacing the earlier `deny_all` for `compute.vmExternalIpAccess`.)

2. Validate: `python3 org-policy/scripts/validate_org_policy_sot.py`
3. Plan: the output shows `~ update in-place` for `compute.vmExternalIpAccess` (deny_all becomes an allow list) and nothing else.
4. Push a PR → CI shows the same plan → merge → approve → applied.
5. Confirm: `gcloud org-policies describe compute.vmExternalIpAccess --project=$P --effective`

**Typical edits**

| Goal | JSON change |
|---|---|
| Enforce a new boolean | add `"<constraint>": { "enforce": true }` |
| Turn a policy off but keep it in the file | `"enabled": false` |
| Allow one extra region | add it to `gcp.resourceLocations.allowed_values` |
| Add a VPN peer | put the IP in `compute.restrictVpnPeerIPs.allowed_values` and set `"enabled": true` |
| New service account with a role | add it to `service_accounts` and `"roles/<role>": ["sa:<key>"]` to `project_iam_bindings` |
| Remove a policy completely | delete the entry (or `"enabled": false`), then apply |

### Rules the validator enforces

- Constraint names have no `constraints/` prefix and are not declared as both boolean and list.
- A list policy sets exactly one of `allowed_values`/`denied_values`, `allow_all`, `deny_all`.
- Enabled entries contain no `REPLACE_WITH_*` placeholders.
- `sa:<key>` members refer to a declared service account; roles look like `roles/...`.

## Day-to-day tasks

**Find constraints you can apply**

```bash
curl -s -H "Authorization: Bearer $(gcloud auth print-access-token)" -H "x-goog-user-project: $P" \
  "https://orgpolicy.googleapis.com/v2/projects/$P/constraints?pageSize=1000" \
  | jq -r '.constraints[] | [(if .booleanConstraint then "BOOLEAN" else "LIST" end),
      (.name | sub(".*/constraints/";"")), .displayName] | @tsv' | sort | column -t -s$'\t'
```

**Add a policy** – add the constraint to `boolean_policies` or `list_policies` in the SOT, validate, open a PR.

**Relax a policy for this project** – set `"enabled": false` (or remove the entry). The project-level policy is deleted, so the parent/default applies. Set `"enforce": false` instead to explicitly turn a boolean constraint off at this project.

**Add a service account** – add it to `service_accounts` and its roles to `project_iam_bindings`.

**Use as a template for another project** – copy the repo, change only `sot/*.json`, re-run Steps 1–6 for the new project. To target a folder or org, change `parent` in `terraform/main.tf` to `folders/ID` or `organizations/ID`.

**Tear down** – `terraform -chdir=org-policy/terraform destroy` with the same `-var-file` flags. Policies and SOT-managed accounts are removed.

---

## Policies currently enabled

Only two policies are in the SOT, so every other constraint stays at Google's default (no policy set on the project):

- `sql.restrictPublicIp` (boolean): Cloud SQL instances cannot have a public IP.
- `gcp.resourceLocations` (list): new resources can only be created in `asia-south1` (Mumbai) and `asia-south2` (Delhi), using the value groups `in:asia-south1-locations` and `in:asia-south2-locations`.

To add another policy, copy an example from "SOT reference with examples" into `sot/org_policies.auto.tfvars.json`.

## Things to check before applying

- `gcp.resourceLocations` only allows `asia-south1` and `asia-south2`. Creating anything in another region (including a state bucket) will fail, so create the state bucket in `asia-south1`.

## Troubleshooting

| Error | Fix |
|---|---|
| `API [orgpolicy.googleapis.com] not enabled` | Step 2 |
| `403 ... orgpolicy.policies.create` | `terraform-ci` is missing `roles/orgpolicy.policyAdmin` (Step 4) |
| `quota project` / `SERVICE_DISABLED` | quota project lacks the APIs or `serviceUsageConsumer` |
| `Error acquiring the state lock` | another run is active; wait, or `terraform force-unlock <id>` if stale |
| `unresolved placeholders: REPLACE_WITH_...` | fill the value in `sot/*.json` |
| `Invalid constraint name` | remove the `constraints/` prefix |
| GitHub auth fails | check `GCP_WIF_PROVIDER`, `GCP_TERRAFORM_SA`, and that the repo in the attribute condition matches |
