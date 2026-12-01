# Fork release path

The team reviews `VinnyBitties/CS-4398-Project:dev-branch → main`. Import the accepted upstream `main` with a cross-repository merge PR into `Kjk136/CS-4398-Project:dev`. Open a release PR from this fork's `dev` into its `main`. Use merge commits to retain the identity and ancestry of imported commits.

**Test and package** runs on GitHub-hosted runners against the proposed merge on either target. The fork's main accepts release PRs from the fork's dev branch. All PRs and dev pushes have read-only testing permissions. The backend runs with SQLite and a disposable PostgreSQL service. Parser tests fetch the four pinned historical consumer revisions from the upstream repository. Browser tests exercise the dashboard and the extracted package.

Only a successful push to `Kjk136/CS-4398-Project:main` may publish and attest the exact tested archive for deployment. The outbound fetcher also requires an associated merged release PR from fork dev whose merge commit is precisely the current fork main. Source and attestation are checked against the fork. No production credential is available to the workflow.

The isolated HTTPS application is based on the verified PowerEdge integration `cc0c07f`, private v3 fixes through `ee93a6a`, and the accepted test release `f40417f`. The isolated application's landing-page source is **website/index.html**. Its same-host private route is accessible from the team-preview launcher. The ordinary public site uses separate landing and layout overlays and the qualified app/parser release `pending-bbdc239052772006`. No fork release selects that public deployment.

Use `ci/release.py build COMMIT candidate.tar` and `ci/release.py verify COMMIT candidate.tar --extract DIR` to produce and check a package from the allowlisted Git blobs. The checkout itself is excluded by the root Docker ignore file. Build contexts are verified extracted packages. Models, training data, captures, databases, private keys and uploads remain external.

Bootstrap has no automatic switch. Backend, parser, database, model, ingress or controller changes must undergo their corresponding qualification and backup procedures. Fresh Windows acceptance requires independent staged Windows capacity and a qualified staging client identity. A saved replay verifies report handling only.
