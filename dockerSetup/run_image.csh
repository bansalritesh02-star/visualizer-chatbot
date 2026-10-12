#!/bin/csh

if ($#argv < 1) then
    echo "Usage: ./run_image.csh <DISPLAY>"
    echo "Example: ./run_image.csh localhost:10.0"
    exit 1
endif

set DISP = $1

# Create a permissive Xauthority file for the container
set DOCKER_XAUTH = /tmp/.docker.xauth
xauth nlist $DISP | sed -e 's/^..../ffff/' | xauth -f $DOCKER_XAUTH nmerge -
chmod 644 $DOCKER_XAUTH

docker run -it \
    -e DISPLAY=$DISP \
    -e XAUTHORITY=/tmp/.docker.xauth \
    -e ANTHROPIC_API_KEY=$ANTHROPIC_API_KEY \
    -e ANTHROPIC_BASE_URL=$ANTHROPIC_BASE_URL \
    -e CODE_SCAN_TOKEN=$CODE_SCAN_TOKEN \
    -e OPENAI_API_KEY=$OPENAI_API_KEY \
    -e QTWEBENGINE_CHROMIUM_FLAGS="--no-sandbox --disable-gpu" \
    -e QTWEBENGINE_DISABLE_SANDBOX=1 \
    --security-opt seccomp=unconfined \
    -v /tmp/.X11-unix:/tmp/.X11-unix \
    -v ${DOCKER_XAUTH}:/tmp/.docker.xauth:ro \
    -v /u/release/q1sfv/V2026.2.linux_x86_64:/mnt/q1sfv:ro \
    -v /u/prod_dev/qdc:/u/prod_dev/qdc:ro \
    -v /u/release/q1atk/models:/mnt/q1atk_models:ro \
    -v /bata/${USER}:/bata/${USER} \
    -v /home/${USER}:/home/${USER}:ro \
    -v /u/release/q1atk:/u/release/q1atk:ro \
    -v /u/prod/inhouse_tools/uv/0.9.26:/u/prod/inhouse_tools/uv/0.9.26:ro \
    -v /u/prod/inhouse_tools/node/node-v22.12.0-linux-x64:/u/prod/inhouse_tools/node/node-v22.12.0-linux-x64:ro \
    -p 8766:8765 \
    dvt-dockers.wv.mentorg.com:5555/va/base-images/rockylinux-chatbot:1
