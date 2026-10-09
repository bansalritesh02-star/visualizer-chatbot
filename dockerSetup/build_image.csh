#!/bin/csh -f

set script_dir = "$0:h"
cd "$script_dir"
if ($status != 0) exit 1

cp -r ../python-chat-demon-whl/dist/ ./dist/
if ($status != 0) exit 1
cp -r ../agentic_scripts/ ./agentic_scripts/
if ($status != 0) then
    rm -rf ./dist/
    exit 1
endif

docker build -f mydocker.Dockerfile -t rockylinux-chatbot:latest .
set build_status = $status

rm -rf ./dist/ ./agentic_scripts/
exit $build_status