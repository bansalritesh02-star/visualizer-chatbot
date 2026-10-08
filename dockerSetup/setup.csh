#!/bin/csh

# Step 1: Install Node + npm from binary
curl -L -o /tmp/node.tar.gz https://nodejs.org/dist/v20.18.0/node-v20.18.0-linux-x64.tar.gz
tar xzf /tmp/node.tar.gz -C /usr/local --strip-components=1
rm /tmp/node.tar.gz

# Step 2: Add to PATH
setenv PATH /usr/local/bin:$PATH

# Step 3: Verify
echo "Node version:"
node --version
echo "npm version:"
npm --version
echo "uv version:"
uv --version

# Step 4: Fix frontend native bindings
cd /TEST_DIR/visualizer-chatbot/vite-app
rm -rf node_modules package-lock.json
npm install --force
npm install @rolldown/binding-linux-x64-gnu

cd /TEST_DIR/visualizer-chatbot/assistant-ui-app
rm -rf node_modules package-lock.json
npm install --force
npm install @rolldown/binding-linux-x64-gnu

# Step 5: Build frontends
cd /TEST_DIR/visualizer-chatbot/python-chat-demon-whl
python build_frontend.py
