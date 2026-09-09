#!/bin/bash

# ============================================================================
# Sequential Terminal Runner
# Runs multiple commands sequentially in the same terminal with configurable delays
# (Modified version of open_terminals_latest.sh)
# ============================================================================

# Command-line argument handling
if [ "$1" = "--kill" ] || [ "$1" = "-k" ] || [ "$1" = "--cleanup" ]; then
    echo "🔪 Killing all processes and closing ports..."
    ~/kill_hdl.sh 2>/dev/null || true
    pkill -f 'uv run start-sse' 2>/dev/null || true
    pkill -f 'npm run dev' 2>/dev/null || true
    pkill -f 'uv run python mcp_server.py' 2>/dev/null || true
    ss -tlnp 2>/dev/null | grep 8765 | grep -oP 'pid=\K[0-9]+' | xargs -r kill -9 2>/dev/null || true
    ss -tlnp 2>/dev/null | grep 8080 | grep -oP 'pid=\K[0-9]+' | xargs -r kill -9 2>/dev/null || true
    ss -tlnp 2>/dev/null | grep 5173 | grep -oP 'pid=\K[0-9]+' | xargs -r kill -9 2>/dev/null || true
    echo "✓ All processes killed and ports closed"
    exit 0
fi

if [ "$1" = "--help" ] || [ "$1" = "-h" ]; then
    echo "Usage: $0 [OPTION]"
    echo ""
    echo "Options:"
    echo "  (no args)        Run all commands sequentially in same terminal"
    echo "  --kill, -k       Kill all processes and close ports"
    echo "  --cleanup        Alias for --kill"
    echo "  --help, -h       Show this help message"
    exit 0
fi

# EDIT these settings
# Start
if [ -z "$MTI_HOME" ]; then
    echo "❌ MTI_HOME is not set. Please export MTI_HOME before running this script."
    exit 1
fi
VISUALIZER_PATH="$(dirname "$MTI_HOME")"  # Base path for visualizer (derived from MTI_HOME)
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VISUALIZER_CHAT_APP_PATH="$(dirname "$SCRIPT_DIR")"  # Parent folder of this script's directory
TEST="cd /home/$USER/agentic_demo/Arteries_debug_demo_2/ ; rm -rf .qsim/ ~/.qsim/ ; qsim design.bin faults_dir/wavefiles/qwave.db +native_ai_support -do chatbot.do"
# End

# CONFIGURATION SECTION - Customize these variables
DELAY_BETWEEN_COMMANDS=2      # Delay in seconds between running each command
CHAT_DAEMON_PATH=$VISUALIZER_CHAT_APP_PATH/python-chat-demon  # Directory for Chat Daemon
export VISUALIZER_PATH CHAT_DAEMON_PATH 

# Define commands: "shell_type|command|description"
# shell_type: bash, csh, zsh, sh, etc.
# command: shell command to run
# description: what this command does (displayed in terminal)
declare -a COMMANDS=(
    "csh|echo 'Running Visualizer'; setenv PATH $VISUALIZER_PATH/modeltech//linux_x86_64:\$PATH ; setenv VIS_AGENT_PYTHON '/home/$USER/python_custom_venvs/python_agentic_package_08_25_2026_v1/venv/bin/python3'; setenv VIS_GRPC_PORT 50051 ; setenv VIS_START_MCP_SERVER 1; setenv VISUALIZER_CHATBOT_BACKEND $CHAT_DAEMON_PATH ; $TEST +external_client+$VISUALIZER_PATH/devapps/visualizer/linux_x86_64/vxcWebEngineChatBot.so|Visualizer (QSIM)"
)

# EXAMPLE configurations (uncomment to use):
# declare -a COMMANDS=(
#     "bash|pwd|Print working directory"
#     "bash|ls -la|List files"
#     "bash|echo 'Test command'|Echo test message"
#     "bash|sleep 5 && echo 'After delay'|Test delay"
# )

# ============================================================================
# SCRIPT LOGIC
# ============================================================================

echo "🚀 Starting sequential command execution in current terminal..."
echo "Delay between commands: ${DELAY_BETWEEN_COMMANDS}s"
echo "============================================================================"

for i in "${!COMMANDS[@]}"; do
    IFS='|' read -r shell cmd description <<< "${COMMANDS[$i]}"

    echo ""
    echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
    echo "📍 Command $(($i + 1))/${#COMMANDS[@]}: $description"
    echo "   Shell: $shell"
    echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

    # Execute command in specified shell
    if [ "$shell" = "bash" ]; then
        bash -c "$cmd"
    elif [ "$shell" = "csh" ]; then
        csh -c "$cmd"
    elif [ "$shell" = "zsh" ]; then
        zsh -c "$cmd"
    elif [ "$shell" = "sh" ]; then
        sh -c "$cmd"
    else
        echo "❌ Unsupported shell: $shell"
        exit 1
    fi

    cmd_status=$?
    if [ $cmd_status -eq 0 ]; then
        echo "✓ Command $(($i + 1)) completed successfully"
    else
        echo "⚠️  Command $(($i + 1)) exited with status $cmd_status"
    fi

    # Add delay before next command (except for last command)
    if [ $i -lt $((${#COMMANDS[@]} - 1)) ]; then
        echo "⏳ Waiting ${DELAY_BETWEEN_COMMANDS}s before next command..."
        sleep $DELAY_BETWEEN_COMMANDS
    fi
done

echo ""
echo "============================================================================"
echo "✓ All commands executed successfully in the same terminal"
echo "============================================================================"
