# Container packaging

The existing Dockerfile builds the SCP API. The GitHub Actions workflow
`.github/workflows/container.yml` builds the image, checks Python imports and
publishes a commit-tagged image to GitHub Container Registry (GHCR).
Pushes to main also update the `latest` tag. The packaging branch publishes
commit tags only.

Image: `ghcr.io/wachub/scientific-consensus-protocol`

```sh
docker pull ghcr.io/wachub/scientific-consensus-protocol:sha-<commit-sha>
```

For private packages, authenticate to GHCR with a classic personal access
token with `read:packages` permission before pulling. Package visibility is
managed in GitHub package settings.

The image contains the API only. A running PostgreSQL database, database
credentials and an administrator token are still required. See
`compose.yaml` and `DEPLOYMENT.md` for the existing deployment configuration.
The Compose configuration currently builds locally. To use the published
image, replace the API service's `build: .` with
`image: ghcr.io/wachub/scientific-consensus-protocol:sha-<commit-sha>`
in your deployment copy of the Compose file. Keep credentials outside images.
