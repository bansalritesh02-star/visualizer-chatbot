#!/bin/csh -f

if ($#argv > 1) then
    echo "Usage: $0 [registry-tag]"
    exit 1
endif

set registry_tag = "1"
if ($#argv == 1) set registry_tag = "$argv[1]"

if ("$registry_tag" == "--help" || "$registry_tag" == "-h") then
    echo "Usage: $0 [registry-tag]"
    echo "Default registry-tag: 1"
    exit 0
endif

printf '%s\n' "$registry_tag" | grep -Eq '^[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,127}$'
if ($status != 0) then
    echo "Invalid Docker tag: $registry_tag"
    exit 1
endif

set registry_image = "dvt-dockers.wv.mentorg.com:5555/va/base-images/rockylinux-chatbot:${registry_tag}"

docker tag rockylinux-chatbot:latest "$registry_image"
set command_status = $status
if ($command_status != 0) exit $command_status

docker push "$registry_image"
set command_status = $status
if ($command_status != 0) exit $command_status

echo "Pushed $registry_image"