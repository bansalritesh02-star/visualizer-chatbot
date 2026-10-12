#!/bin/csh -f

set script_dir = "$0:h"
cd "$script_dir"
if ($status != 0) exit 1

cp -r /home/${USER}/visualizer-chatbot-demo-package ./visualizer-chatbot-demo-package/
if ($status != 0) exit 1

docker build -f mydocker.Dockerfile -t rockylinux-chatbot:latest .
set build_status = $status

rm -rf ./visualizer-chatbot-demo-package/
exit $build_status