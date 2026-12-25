# Container packaging

The packaged deployment uses two images on a private Compose network. The API
and PostgreSQL have separate lifecycles. The database image initializes the
existing schema and restricted API role on a fresh data volume.

From a checkout of this branch, generate runtime credentials once:

```sh
python scripts/init_env.py
```

Set the same published commit tag for both images in your shell, then start:

```sh
export SCP_IMAGE_TAG=sha-<published-commit-sha>
docker compose -f compose.packaged.yaml pull
docker compose -f compose.packaged.yaml up -d --wait
```

Replace the placeholder with the full SHA from a successful container workflow
run. The main branch also publishes a moving `latest` tag after merging this
workflow. Keep `.env` private. Existing credentials must match the existing
volume. Initialization runs only when the database volume is empty.

For private packages, log in to ghcr.io using a classic personal access token
with `read:packages` before pulling. Package visibility is managed in GitHub.

The API is available at http://127.0.0.1:8000 by default. The database has no
host port. This Compose file is for local use. See `DEPLOYMENT.md` for HTTPS
and access controls. Stop with `docker compose -f compose.packaged.yaml down`
to retain the database volume. Removing the volume deletes its data.

The workflow builds and checks both images before publishing. The packaging
branch publishes commit tags only.
