# Docker Setup

## Build

```csh
./build_image.csh
```

This builds `rockylinux-chatbot:latest` locally without pushing to a registry.
The wheel files in `../python-chat-demon-whl/dist/` and the testcase archives
referenced by `mydocker.Dockerfile` must be available before building.

## GitLab CI Artifact

The `build_wheel` CI job runs `python-chat-demon-whl/build.py` and uploads
`python-chat-demon-whl/dist/` as an artifact. It uses a Node.js 22 Debian
Bookworm image and installs Python 3.11 and `uv` before building.

The manual `build_docker` job downloads that artifact using `needs`, builds
the image without pushing, saves it as `dockerimage/rockylinux-chatbot.tar`,
and uploads `dockerimage/` as an artifact. Both artifacts are retained for
seven days. Run the Docker job after the wheel job succeeds, before its
artifact expires.

The wheel job needs access to Docker Hub and the package repositories used
by apt, pip, npm, and `uv`. The Docker job's runner image needs Docker CLI,
C shell, access to a Docker daemon, and the tracked testcase archives.
No registry push credentials are required.

Download the artifact from the successful job and load the image locally:

```sh
docker load --input dockerimage/rockylinux-chatbot.tar
```

Ensure the GitLab artifact size limit can accommodate the saved image.

## Run

```csh
./run_image.csh <DISPLAY>
```

For example:

```csh
./run_image.csh localhost:10.0
```

## Push to DVT Registry

Push an already-built or loaded image (defaults to registry tag `1`):

```csh
./push_image.csh
```

To use a different registry tag:

```csh
./push_image.csh 2
```

Both scripts can be invoked from any directory and stop on failure.
If registry authentication is required for pushing, first run
`docker login dvt-dockers.wv.mentorg.com:5555`.

Equivalent manual push commands after building:

```csh
docker tag rockylinux-chatbot:latest dvt-dockers.wv.mentorg.com:5555/va/base-images/rockylinux-chatbot:1
docker push dvt-dockers.wv.mentorg.com:5555/va/base-images/rockylinux-chatbot:1
```

## Pull from DVT Registry

```csh
docker pull dvt-dockers.wv.mentorg.com:5000/va/base-images/rockylinux-chatbot:1
```
