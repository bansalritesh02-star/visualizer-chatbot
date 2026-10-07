#!/bin/bash

# ============================================================================
# Visualizer (QSIM) Launcher
# Cleans up stale processes/ports, then runs QSIM in this shell
# ============================================================================

kill_hdl_processes() {
    echo "Stopping HDL processes for user: $USER"
    for proc in hdlclient hdlserver; do
        echo "Attempting graceful shutdown of $proc..."
        pkill -u "$USER" -TERM "$proc" 2>/dev/null || true
        sleep 2
        if pgrep -u "$USER" "$proc" >/dev/null; then
            echo "$proc still running. Force killing..."
            pkill -u "$USER" -KILL "$proc" 2>/dev/null || true
        else
            echo "$proc stopped successfully."
        fi
    done
}

kill_all_processes() {
    echo "🔪 Killing existing running hdlclient, mcp and frontend processes and closing ports..."
    kill_hdl_processes
    pkill -f 'uv run start-sse' 2>/dev/null || true
    pkill -f 'npm run dev' 2>/dev/null || true
    pkill -f 'uv run python mcp_server.py' 2>/dev/null || true
    for port in 8765 8080 5173; do
        ss -tlnp 2>/dev/null | grep "$port" | grep -oP 'pid=\K[0-9]+' | xargs -r kill -9 2>/dev/null || true
    done
    echo "✓ All processes killed and ports closed"
}

# Command-line argument handling
if [ "$1" = "--help" ] || [ "$1" = "-h" ]; then
    echo "Usage: $0 <DESIGN_TESTCASE_PATH> <VISUALIZER_CHAT_APP_PATH> [OPTION]"
    echo ""
    echo "Arguments (mandatory):"
    echo "  DESIGN_TESTCASE_PATH      Path to design testcase directory (cd target)"
    echo "  VISUALIZER_CHAT_APP_PATH  Path to visualizer chat app"
    echo ""
    echo "Options:"
    echo "  --kill, -k                Kill all processes and close ports only"
    echo "  --cleanup                 Alias for --kill"
    echo "  --help, -h                Show this help message"
    exit 0
fi

if [ "$1" = "--kill" ] || [ "$1" = "-k" ] || [ "$1" = "--cleanup" ]; then
    kill_all_processes
    exit 0
fi

# Check for mandatory arguments
if [ $# -lt 2 ]; then
    echo "❌ Missing required arguments"
    echo "Usage: $0 <DESIGN_TESTCASE_PATH> <VISUALIZER_CHAT_APP_PATH>"
    echo "Use '$0 --help' for more information"
    exit 1
fi

DESIGN_TESTCASE_PATH="$1"
VISUALIZER_CHAT_APP_PATH="$2"

# Validate that paths exist
if [ ! -d "$DESIGN_TESTCASE_PATH" ]; then
    echo "❌ DESIGN_TESTCASE_PATH does not exist: $DESIGN_TESTCASE_PATH"
    exit 1
fi

if [ ! -d "$VISUALIZER_CHAT_APP_PATH" ]; then
    echo "❌ VISUALIZER_CHAT_APP_PATH does not exist: $VISUALIZER_CHAT_APP_PATH"
    exit 1
fi


kill_all_processes


#EDIT these  settings
#Start
if [ -z "$MTI_HOME" ]; then
    echo "❌ MTI_HOME is not set. Please export MTI_HOME before running this script."
    exit 1
fi
VISUALIZER_PATH="$(dirname "$MTI_HOME")"  # Base path for visualizer (derived from MTI_HOME)
TEST="cd $DESIGN_TESTCASE_PATH ; rm -rf .qsim/ ~/.qsim/ ; qsim design.bin gold.qwave.db +native_ai_support +skip_server_mcp_tools -do chatbot.do"
#TEST="cd $DESIGN_TESTCASE_PATH ; rm -rf .qsim/ ~/.qsim/ ; qsim design.bin faults_dir/wavefiles/qwave.db +native_ai_support -do chatbot.do"

#End


# CONFIGURATION SECTION - Customize these variables
CHAT_DAEMON_PACKAGE_PATH=$VISUALIZER_CHAT_APP_PATH  # Directory/file for Chat Daemon
#export PYTHONPATH="$CHAT_DAEMON_PACKAGE_PATH/.venv/lib64/python3.11/site-packages/"

# ============================================================================
# SCRIPT LOGIC - run Visualizer/QSIM directly in this shell (no extra csh/tab)
# ============================================================================

echo "Running Visualizer"

export PATH="$VISUALIZER_PATH/modeltech/linux_x86_64:$PATH"
export VIS_GRPC_PORT=50051

export VISUALIZER_CHATBOT_BACKEND="$CHAT_DAEMON_PACKAGE_PATH"
export VIS_START_MCP_SERVER=1
#if .q1atk then 1 else 0
#export VIS_SKIP_SERVER_MCP_TOOLS 1
export CHAT_FRONTEND="assistant-ui-app"
#export CHAT_FRONTEND="vite-app"
#export VIS_AGENT_PYTHON="/home/$USER/python_custom_venvs/python_agentic_package_09_09_2026_v1/venv/bin/python3"
export VIS_AGENT_PYTHON="$CHAT_DAEMON_PACKAGE_PATH/.venv/bin/python3"

#export AGENT_WORKSPACE_CWD="$DESIGN_TESTCASE_PATH" 
#if .q1atk then 1 else 0
export AGENT_MERGE_WORKSPACE_RESOURCES=1

eval "$TEST +external_client+$VISUALIZER_PATH/devapps/visualizer/linux_x86_64/vxcWebEngineChatBot.so"

echo "✓ Visualizer (QSIM) session finished"
