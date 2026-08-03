#!/bin/csh
ln -sf $HOME/.env .env

pushd vite-app
npm install --registry=https://registry.npmjs.org/
popd

pushd python-chat-demon
uv sync
popd
