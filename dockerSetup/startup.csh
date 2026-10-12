#!/bin/csh -f

echo "========================================="
echo "  Container startup"
echo "========================================="

# Use container-local npm cache to avoid writing to read-only home
setenv npm_config_cache /opt/npm-tools/.npm-cache

echo "[*] Injecting API key into Claude Code settings..."
sed -i "s|<RANDOM_KEY>|$ANTHROPIC_API_KEY|g" /root/.claude/settings.json
echo "[+] Claude Code settings configured."

echo "[*] Installing CLI tools (copilot, claude-code, codex)..."
cd /opt/npm-tools
npm init -y >& /dev/null
npm install @github/copilot @anthropic-ai/claude-code @openai/codex
setenv PATH /opt/npm-tools/node_modules/.bin:$PATH
echo "[+] CLI tools installed."

cd /opt/visualizer-chatbot-demo-package
echo "[+] Working directory: /opt/visualizer-chatbot-demo-package"

echo "========================================="
echo "  Startup complete. Launching shell."
echo "========================================="

# Start interactive shell
exec /bin/csh
