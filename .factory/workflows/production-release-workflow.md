# Production Release Workflow

Use this workflow for projects that maintain a branch recording the source
revision running in production. Put both branch roles in the project's
`.factory-state/factory.yaml` as in the following example.

```yaml
integration_branch: develop
production_branch: main
```

These names are examples. Omit `production_branch` to leave this workflow
disabled. The repository host's default branch is an independent setting.
Base feature branches and task PRs on the configured integration branch.

## Prepare And Deploy A Candidate

1. Fetch the integration and production refs. Select a specific commit from
   the integration branch and package it by commit SHA. Record the release
   version, source SHA, and package or image digests when available.
2. If a production branch already exists, check that its tip is an ancestor
   of the candidate so the branch can fast-forward. An existing branch can
   be initialized during repository setup. Its presence alone does not
   verify that anything has been deployed. If adopting this workflow for an
   existing deployment, verify the running release's source SHA before
   recording the production baseline. Ask the owner to resolve any baseline
   that would require rewriting the production branch.
3. Confirm CI and release acceptance checks for the candidate and obtain
   explicit owner approval to deploy. Deploy the verified package. Verify the
   running source revision and run the project's production smoke checks.

## Record The Outcome

- After verification passes, create the production branch at the deployed
  source SHA or fast-forward it to that exact SHA. Re-fetch and check the
  production ref before updating it. If it advanced during deployment,
  reconcile the current deployment and branch state with the release owner
  before proceeding. Never force-push the production branch.
- If rollout fails, leave the production ref unchanged. When there is a
  prior release, restore it as needed and verify that it is running. To
  roll back a previously verified release, integrate a rollback change
  and apply the same packaging, approval, and verification steps.
- Record the release outcome, running SHA, and verification evidence in the
  project's delivery records. A successful build or merge to the integration
  branch alone is insufficient to establish a production baseline.
