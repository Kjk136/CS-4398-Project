# Main CI and the PowerEdge staging hold

Main CI tests pull requests against the proposed merge commit and pushes against the pushed commit. All runners are GitHub-hosted. A successful push to main publishes one candidate archive and signs that archive in a separate job. Pull requests have read-only permissions. Production promotion is disabled. Publishing this workflow does not change the PowerEdge.

## Baseline recorded on November 30, 2026

| Component | Observed source or release |
|---|---|
| Remote main | `e9c0559b00a2391e8850fdec95a639c0230f1e61`, an ancestor of dev by 102 commits |
| Remote dev and public landing page source | `330fca3f0f3b0a62a1691d98ff6cbafea220e0b5` |
| Public landing release | `landing-330fca3f0f3b-0c69c5158c52`, seven files |
| Report layout release | `frontend-7397100aa764-65add89e9362`, two stylesheets |
| Running app | `pending-51cec3e789fd58e1`, image `sha256:1b46f54a35132069fd86d2b85ac0aedc00462cac95ee881965575cd5d23d91ca`, recorded base `0b40e79c17e7371300546fde2b60a1b7f031e3f2` plus uncommitted integration code |
| Running parser | `pending-c16db31fd71e9495` |

Ingress currently serves the Git landing bundle at `/` and the two layout stylesheets ahead of the app image. The other dashboard files, including its versioned API client, come from the hosted app. The public readiness response identified a valid signed sandbox lease. Auth configuration required authentication, enabled Google and disabled local login and registration. Production did not yet serve `/version.json`.

## Source reconciliation before staging

The following comparisons used the actual running release and normalized checkout line endings. The local `Server-Integration` reference is a recovery source. Its base SHA alone does not identify the deployed bytes.

| Required behavior | Reconciliation |
|---|---|
| Google and same-origin API | Use the shared dev landing source. Recover the hosted Google router, trusted-origin checks and session handling from `backend/src/auth/google.js`, `backend/src/auth/session.js`, and `backend/src/middleware/security.js`. These match the integration reference. The Git landing page selects production mode by hostname; a separate staging hostname needs an explicit hosted-mode configuration and its own registered Google callback. |
| Owner-only reports | Main exposes sample detail without an owner check. Recover the hosted app middleware, samples router and owner-scoped store. Test an existing owner's report, denial to a second owner and denial when signed out on staging. Keep provider identities and report data in the persistent volume. |
| Private sandbox and readiness | Recover the hosted sandbox client, signed-lease validation, readiness route, parser socket and controller TLS configuration. Main lacks this path; dev uses a different client. Keep model and controller configuration external. The live `backend/src/adapters/sampleAttribution.js` is absent even from the integration reference and needs source review from the sealed release. |
| Build and ingress | Recover and review the deployed Dockerfile, Compose mounts and runtime requirements including `ML/requirements-unified.txt`. Reconcile the dashboard JavaScript as well as its CSS. Route the candidate website and its version endpoint together, preserving OAuth/API routing and the existing tunnel. Serve mutable HTML, JS, CSS and the version response with revalidation or no-store. Preserve the landing response's no-transform setting. |

Use the production release manifest on the app VM to reconcile other differences before the staging build. Update the runtime allowlist in the same PR as new runtime files. Keep secrets, SQLite, uploads, the deployed model, controller keys and the training dataset outside the candidate. The existing controller and parser have independent release identities.

## Candidate checks and retrieval

The workflow runs the backend, analyzer and tracker suites, plus the repository's dashboard browser suite when present. It installs the packaged backend from its lockfile and opens the packaged website in Chromium. `ci/release.py` reads allowlisted regular blobs from the triggering commit, generates `website/version.json` and a file-hash manifest, and verifies archive inventory and bytes against Git. The extracted runtime tree is the input for staging and any future image build. Use that directory as the build context. Main's current candidate is suitable for CI testing only.

On a staging host, the outbound retrieval command is:

```sh
python3 ci/fetch-candidate.py /var/lib/cfd-staging/candidates
```

It needs Linux, Python 3.11+, GitHub CLI and a credential with read access to repository contents, Actions artifacts and attestations. Supply credentials through protected host configuration. The fetcher selects a successful push run for the current main SHA, downloads its immutable artifact, verifies GitHub's attestation against the repository, workflow, ref and source commit, and rechecks main under a host lock. It writes a revision- and digest-named archive to staging storage. It does not select a running release.

Exercise the exact retrieved candidate against isolated staging data and an appropriate private sandbox configuration. The hosted check uses the verified archive's manifest:

```sh
node ci/verify-hosted.cjs "$STAGING_ORIGIN" "$COMMIT" "$EXTRACTED/release-manifest.json"
```

It checks the public version, backend revision, lease readiness, signed-out API denials, Google authorization redirect, and Git HTML/asset bytes through a normal browser reload. Omit a trailing slash on the origin. Use an approved saved test report for the separate two-owner check.

## Production activation after staging acceptance

The production agent and its timer are intentionally not installed by this change. Once the reconciled main passes staging, bind the verified outbound fetch to the PowerEdge's release transition under one deployment lock. Hold that lock through cutover, public verification and acceptance or rollback. Re-read main immediately before switching; discard a superseded candidate. Retain the previous selected release and validated SQLite online backup before a migration. Use the existing drain, controller requalification and timed rollback procedures required by the affected components. An origin check alone cannot establish that sandbox cleanup completed.

Run the hosted check against `https://app.coinflipdefense.com` after cutover, verify ownership and the expected release on the backend, and disarm rollback only after acceptance. On failure, restore the previous healthy release using its recorded transition and report the production deployment as failed for that commit. Keep the CI result and the later deployment outcome separate. No per-push human approval is needed after the production consumer has been qualified and enabled.

Once the workflow is on GitHub and has run, the main branch ruleset can require the **Test and package** check before merge. A push to main needs GitHub Actions enabled and the signing job's declared OIDC and attestation permissions; repository or organization Actions policy must allow the pinned GitHub-owned actions. No production SSH credential belongs in the workflow.
