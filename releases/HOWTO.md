# How to Create and Download a Release

## Creating a Release

Pushing a version tag triggers the release CI/CD pipeline automatically. The tag must match the pattern `v<MAJOR>.<MINOR>.<PATCH>` (with an optional pre-release suffix).

```bash
# Tag the commit you want to release
git tag v0.2.1

# Push the tag to GitLab
git push origin v0.2.1
```

This will:

1. Build the `chat_package` Python wheel.
2. Bundle the wheel with the installer scripts, MCP config, and README into `package-<VERSION>.tar.gz`.
3. Create a GitLab Release named "Package \<VERSION\>" with the tarball attached as an asset.

You can monitor the pipeline at: `https://<GITLAB_HOST>/<PROJECT_PATH>/-/pipelines`

## Downloading a Release

### From the GitLab UI

Go to **Deploy > Releases** in the project sidebar and download the `package-<VERSION>.tar.gz` asset link.

### Using curl

Replace `<GITLAB_HOST>`, `<PROJECT_PATH>`, `<VERSION>`, and `<TOKEN>` with your values.

**Download via the Releases API:**

```bash
# List available releases
curl --header "PRIVATE-TOKEN: <TOKEN>" \
  "https://<GITLAB_HOST>/api/v4/projects/<PROJECT_ID>/releases"

# Download a specific release asset
curl --location --header "PRIVATE-TOKEN: <TOKEN>" \
  --output "package-<VERSION>.tar.gz" \
  "https://<GITLAB_HOST>/api/v4/projects/<PROJECT_ID>/releases/v<VERSION>/downloads/package-<VERSION>.tar.gz"
```

**Download via job artifacts (if the release asset link is not available):**

```bash
curl --location --header "PRIVATE-TOKEN: <TOKEN>" \
  --output "package-<VERSION>.tar.gz" \
  "https://<GITLAB_HOST>/api/v4/projects/<PROJECT_ID>/jobs/artifacts/v<VERSION>/raw/package-<VERSION>.tar.gz?job=release_package"
```

### Extract and install

```bash
tar -xzf package-<VERSION>.tar.gz
cd package-<VERSION>
python3.11 install.py
```

See the `README.md` inside the extracted package for full setup instructions.
