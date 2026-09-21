#!/bin/csh


pushd vite-app
npm install --registry=https://registry.npmjs.org/
popd

pushd assistant-ui-app
npm install --registry=https://registry.npmjs.org/
popd

pushd python-chat-demon
ln -sf $HOME/.env .env
ln -sf $HOME/.fuse_pat.json .
uv sync
popd
