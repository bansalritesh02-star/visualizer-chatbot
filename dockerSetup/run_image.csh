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
    -e QTWEBENGINE_CHROMIUM_FLAGS="--no-sandbox --disable-gpu" \
    -e QTWEBENGINE_DISABLE_SANDBOX=1 \
    --security-opt seccomp=unconfined \
    -v /tmp/.X11-unix:/tmp/.X11-unix \
    -v ${DOCKER_XAUTH}:/tmp/.docker.xauth:ro \
    -v /u/release/q1sfv/V2026.2.linux_x86_64:/mnt/q1sfv:ro \
    -v /u/prod_dev/qdc/0.0.3/visualizer:/mnt/qdc:ro \
    -v /u/release/q1atk/models:/mnt/q1atk_models:ro \
    -v /bata/rbansal:/bata/rbansal \
    -v /bata/asingh:/bata/asingh \
    -v /u/release/q1atk:/u/release/q1atk:ro \
    --net=host \
    rockylinux-chatbot

    dvt-dockers.wv.mentorg.com:5000/va/base-images/rockylinux-chatbot:1
