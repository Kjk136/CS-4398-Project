# Fork release path

The team reviews `VinnyBitties/CS-4398-Project:dev-branch → main`. Import the accepted upstream `main` with a cross-repository merge PR into `Kjk136/CS-4398-Project:dev`. Open a release PR from this fork's `dev` into its `main`. Use merge commits to retain the identity and ancestry of imported commits.

**Test and package** runs on GitHub-hosted runners against the proposed merge on either target. The fork's main accepts release PRs from the fork's dev branch. All PRs and dev pushes have read-only testing permissions. The backend runs with SQLite and a disposable PostgreSQL service. Parser tests fetch the four pinned historical consumer revisions from the upstream repository. Browser tests exercise the dashboard and the extracted package.

Only a successful push to `Kjk136/CS-4398-Project:main` may publish and attest the exact tested archive for deployment. The outbound fetcher also requires an associated merged release PR from fork dev whose merge commit is precisely the current fork main. Source and attestation are checked against the fork. No production credential is available to the workflow.

The isolated HTTPS application is based on the verified PowerEdge integration `cc0c07f`, private v3 fixes through `ee93a6a`, and the accepted test release `f40417f`. The isolated application's landing-page source is **website/index.html**. Its same-host private route is accessible from the team-preview launcher. The ordinary public site uses separate landing and layout overlays and the qualified app/parser release `pending-bbdc239052772006`. No fork release selects that public deployment.

Use `ci/release.py build COMMIT candidate.tar` and `ci/release.py verify COMMIT candidate.tar --extract DIR` to produce and check a package from the allowlisted Git blobs. The checkout itself is excluded by the root Docker ignore file. Build contexts are verified extracted packages. Models, training data, captures, databases, private keys and uploads remain external.

Bootstrap has no automatic switch. Backend, parser, database, model, ingress or controller changes must undergo their corresponding qualification and backup procedures. Fresh Windows acceptance requires independent staged Windows capacity and a qualified staging client identity. A saved replay verifies report handling only.

## Automatic private frontend delivery

The PowerEdge polls outbound using the fork's read-only Actions, attestation, contents and PR access. The host installs reviewed control code independently of the downloaded artifact. The service account can write only the private frontend store. It has no Docker access, production credentials or sandbox client identity. A single lock covers fetch, isolated trial, acceptance, selection and rollback. A second verification downloads and validates the signed archive again immediately before the team-preview switch. Each rename rechecks fork main.

The first successful release merge can establish a baseline only if its frontend bytes match the already accepted private site. It never switches a site during that enrollment. Future UI-only releases stage the exact files from the verified archive on the private trial listener, check all served assets and the existing backend/authentication identity, then repeat on the team-preview listener. A failed live check restores the prior selector. A journal restores interrupted switches and rejects a previously failed candidate. Only files in the fixed private website route can be selected. The public production listener has no mount in this system.

`/frontend-version.json` on the private route reports the frontend main SHA and tested archive SHA-256. `/version.json` and `/api/ready` continue to identify the independently running backend. Routine promotion does not run Docker, restart the parser, access Windows or update the database. A release touching other components waits for qualification. A later independently tested UI-only release may proceed if its parent frontend still matches the accepted baseline.

The controller's protected host configuration is under `/etc/cfd-fork-preview`, its root-owned code under `/opt/cfd-fork-preview/control`, and its isolated state under `/var/lib/cfd-fork-preview`. The `cfd-fork-preview.timer` polls every 90 seconds. The service requires both the enable marker and its host-only credential file. To reverse an accepted automatic release on the app VM, run:

```sh
sudo -u cfd-preview-fetch /usr/bin/python3 -B /opt/cfd-fork-preview/control/promote-preview.py rollback
```

This command reacquires the deployment lock, restores the previous private frontend and verifies the HTTPS response. The failed or rolled-back candidate stays rejected. A new reviewed release can supersede it. Stop the polling timer with `sudo systemctl stop cfd-fork-preview.timer` if an operator has to investigate.

Fork setup uses required PRs, the GitHub Actions **Test and package** check, resolved review conversations, merge commits and no bypass actors. The rules do not require writing the fork's dev commits back into Vinny's main. CI explicitly checks out the proposed merge object rather than the contributor branch alone. The post-merge gate checks the actual fork main commit again.

On a reopened import, GitHub can briefly retain a merge ref for the previous base. CI waits for the advertised merge to contain the current fork base and the event’s source commit, checks out that exact revision, and verifies its parents and tree again after the packaged browser smoke. A superseded source or changed base fails the check. Push runs always use the event commit.
