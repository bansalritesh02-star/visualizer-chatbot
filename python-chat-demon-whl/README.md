
## Bundled Frontend + Backend (Single Process)

Both bundled SPAs are built and served at the same time, at different paths.
Run from this directory (`python-chat-demon-whl/`):

```csh
./build_frontend.py
uv run start-bundle
```

- `http://localhost:8765/` — default UI (`vite-app`)
- `http://localhost:8765/v2` — assistant-ui UI (`assistant-ui-app`)

Both frontend and backend run in a single process.

## Building the Wheel

Steps to produce the `chat_package` wheel (and sdist) in `dist/`.

**Prerequisites:** `uv` and `npm` installed.

1. Install Python dependencies:
   ```csh
   uv sync
   ```

2. Run the build script from this directory (`python-chat-demon-whl/`). The build scripts are executable (`chmod +x`), so they can be invoked directly:
   ```csh
   ./build.py
   ```

   This runs, in order:
   - `build_frontend.py` — builds `vite-app` and `assistant-ui-app`, copies their `dist/` output into `src/chat_package/static/`
   - `build_skills.py` — copies the shared `skills/` tree into `src/chat_package/skills/`
   - `uv build` — produces the wheel/sdist in `dist/`

3. Find the built artifacts in `dist/`:
   ```csh
   ls dist/
   ```

**Running steps individually:**
```csh
./build_frontend.py   # build + bundle frontends only
./build_skills.py     # copy skills only
uv build              # build wheel/sdist only
```

## Using the Downloaded `.whl` File

Once built (see above) or downloaded from GitLab, `chat_package-0.1.0-py3-none-any.whl` is a
self-contained package — the frontends and skills are already baked in, so
no `npm`/monorepo checkout is needed to run it elsewhere.

### With `pip`

1. Install it (ideally in a fresh virtualenv):
   ```csh
   pip install dist/chat_package-0.1.0-py3-none-any.whl
   ```

2. This registers three CLI entry points:

   - **`start-sse`** — backend API only, on `http://0.0.0.0:8765`:
     ```csh
     start-sse
     ```

   - **`start-bundle`** — backend + both bundled frontends in one process:
     ```csh
     start-bundle --sessions_work_dir /path/to/workdir [--port 8765] [--log-level warning] [--merge-workspace-resources]
     ```
     - `--sessions_work_dir` (required) — existing directory used as the agent's workspace cwd.
     - `--port` — defaults to `8765`.
     - `--merge-workspace-resources` — merge the workspace's MCP servers/skills with the bundled ones instead of using the bundled ones exclusively.

     Then open `http://localhost:8765/` (default UI) or `http://localhost:8765/v2` (assistant-ui UI).

   - **`start`** — legacy websocket-only demo entry point (`chat_package.main:run`).

3. To use it as a library instead of via the CLI, import from the installed package, e.g.:
   ```python
   from chat_package.bundle import main as start_bundle_app
   ```

### With `uv`

1. Install it (ideally in a fresh venv, e.g. `uv venv` in an empty directory):
   ```csh
   uv pip install dist/chat_package-0.1.0-py3-none-any.whl
   ```

2. This registers three CLI entry points, runnable via `uv run` or directly from the venv's `bin/`:

   - **`start-sse`** — backend API only, on `http://0.0.0.0:8765`:
     ```csh
     uv run start-sse
     ```

   - **`start-bundle`** — backend + both bundled frontends in one process:
     ```csh
     uv run start-bundle --sessions_work_dir /path/to/workdir [--port 8765] [--log-level warning] [--merge-workspace-resources]
     ```
     - `--sessions_work_dir` (required) — existing directory used as the agent's workspace cwd.
     - `--port` — defaults to `8765`.
     - `--merge-workspace-resources` — merge the workspace's MCP servers/skills with the bundled ones instead of using the bundled ones exclusively.

     Then open `http://localhost:8765/` (default UI) or `http://localhost:8765/v2` (assistant-ui UI).

   - **`start`** — legacy websocket-only demo entry point (`chat_package.main:run`).

3. To use it as a library instead of via the CLI, import from the installed package, e.g.:
   ```python
   from chat_package.bundle import main as start_bundle_app
   ```

## GitLab Deployment Strategy

### Deploying to GitLab

The built wheel/sdist in `dist/` can be published to this project's GitLab
PyPI Package Registry (project ID `34565` on `dvt-gitlab.wv.mentorg.com`)
using `twine` (already included as a dependency, see `pyproject.toml`).

The GitLab pipeline automatically builds and publishes the wheel and sdist
when the `version` in `pyproject.toml` changes on the default branch. It uses
`CI_JOB_TOKEN`; no personal access token needs to be configured for the pipeline.

For a manual release, start a pipeline for the default branch with GitLab's
**Run pipeline** action. The `build_wheel` job builds the package; then play
`manual_publish_python_package` to upload its artifacts without checking for a
version change. The registry may reject a version that has already been published.

1. Build the wheel/sdist first (see [Building the Wheel](#building-the-wheel) above), so `dist/` is populated.

2. Create a GitLab personal access token with the `api` scope (or use a
   project/group deploy token), then upload with `twine`:
   ```csh
   uv run twine upload \
     --repository-url https://dvt-gitlab.wv.mentorg.com/api/v4/projects/34565/packages/pypi \
     -u __token__ -p <your_personal_access_token> \
     dist/*
   ```

### Installation from GitLab

Once published (see above), the package can be installed from the GitLab
Package Registry elsewhere:

#### With `pip`

```csh
pip install chat-package --index-url https://__token__:<your_personal_access_token>@dvt-gitlab.wv.mentorg.com/api/v4/projects/34565/packages/pypi/simple
```

To avoid passing the token on the command line every time, store the
index URL (with token embedded) in `pip.conf`:
```ini
[global]
index-url = https://__token__:<your_personal_access_token>@dvt-gitlab.wv.mentorg.com/api/v4/projects/34565/packages/pypi/simple
```

#### With `uv`

`uv` does not honor `pip.conf` index credentials the same way `pip` does, so
use a `~/.netrc` entry instead of embedding the token in the URL:
```
machine dvt-gitlab.wv.mentorg.com
login __token__
password <your_personal_access_token>
```
```csh
chmod 600 ~/.netrc
uv pip install chat-package --index-url https://dvt-gitlab.wv.mentorg.com/api/v4/projects/34565/packages/pypi/simple
```

To avoid passing `--index-url` on every `uv` invocation, register the
registry once in `~/.config/uv/uv.toml` (applies to all `uv` commands on
this machine, credentials still come from `~/.netrc`):
```toml
[[index]]
name = "gitlab"
url = "https://dvt-gitlab.wv.mentorg.com/api/v4/projects/34565/packages/pypi/simple"
default = true
```
or, scoped to just this project, add the same table under
`[[tool.uv.index]]` in its `pyproject.toml` instead:
```toml
[[tool.uv.index]]
name = "gitlab"
url = "https://dvt-gitlab.wv.mentorg.com/api/v4/projects/34565/packages/pypi/simple"
default = true
```

## Tests

See [TESTING.md](TESTING.md) for how to run pytest smoke tests in the `smoke_tests/` directory, including the hang-fix tests for large MCP / ACP JSON lines.


## Sample Command Set

A worked example of testing a built `.whl` from scratch in a throwaway
directory, with `csh`:

<table>
<tr>
<th>With <code>pip</code></th>
<th>With <code>uv</code></th>
</tr>
<tr>
<td>

```csh
mkdir whl-test1
cd whl-test1
cp ../whl-test/chat_package-0.1.0-py3-none-any.whl .
python3 -m venv .venv
source .venv/bin/activate.csh
pip install chat_package-0.1.0-py3-none-any.whl
.venv/bin/start-bundle --help
setenv CHAT_FRONTEND vite-app
.venv/bin/start-bundle --sessions_work_dir .
```

</td>
<td>

```csh
mkdir whl-test1
cd whl-test1
cp ../whl-test/chat_package-0.1.0-py3-none-any.whl .
uv init
uv venv
source .venv/bin/activate.csh
uv pip install chat_package-0.1.0-py3-none-any.whl
.venv/bin/start-bundle --help
setenv CHAT_FRONTEND vite-app
.venv/bin/start-bundle --sessions_work_dir .
```

</td>
</tr>
</table>