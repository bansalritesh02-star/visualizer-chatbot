#!/bin/bash

# ============================================================================
# Multi-Tab Terminal Launcher
# Opens multiple terminals in separate tabs with configurable delays and commands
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
    echo "  (no args)        Open all tabs with commands"
    echo "  --kill, -k       Kill all processes and close ports (no tabs)"
    echo "  --cleanup        Alias for --kill"
    echo "  --help, -h       Show this help message"
    exit 0
fi

#EDIT these  settings
#Start
if [ -z "$MTI_HOME" ]; then
    echo "❌ MTI_HOME is not set. Please export MTI_HOME before running this script."
    exit 1
fi
VISUALIZER_PATH="$(dirname "$MTI_HOME")"  # Base path for visualizer (derived from MTI_HOME)
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VISUALIZER_CHAT_APP_PATH="$(dirname "$SCRIPT_DIR")"  # Parent folder of this script's directory
ARTERIS_DEMO_PATH="/bata/rbansal/ks3_debug/Arteries_debug_demo_Daily_use"
#TEST="cd /bata/rbansal/ks3_debug/Arteries_debug_demo_Daily_use ; rm -rf .qsim/ ~/.qsim/ ; qsim design.bin faults_dir/wavefiles/qwave.db -do chatbot.do"
TEST="cd /bata/rbansal/ks3_debug/Arteries_debug_demo_Daily_use ; rm -rf ~/.qsim .qsim; qsim +designfile+design.bin +fusadebugdb=faults_dir/arteris.fdb::questa_session -do chatbot.do"
#End


# CONFIGURATION SECTION - Customize these variables
DELAY_BETWEEN_TABS=5        # Delay in seconds between opening each tab
TERMINAL_EMULATOR="xfce4-terminal"  # Options: gnome-terminal, xfce4-terminal, konsole
VITE_APP_PATH=$VISUALIZER_CHAT_APP_PATH/vite-app  # Directory for Vite app
CHAT_DAEMON_PATH=$VISUALIZER_CHAT_APP_PATH/python-chat-demon  # Directory for Chat Daemon
export VISUALIZER_PATH CHAT_DAEMON_PATH VITE_APP_PATH  # Export so subshells can access it

# Define tabs: "shell_type|command|title"
# shell_type: bash, csh, zsh, etc.
# command: shell command to run (empty "" = just open shell prompt)
# title: tab title/name
declare -a TABS=(
    #"bash|~/kill_hdl.sh; pkill -f 'uv run start-sse' 2>/dev/null; pkill -f 'npm run dev' 2>/dev/null; pkill -f 'uv run python mcp_server.py' 2>/dev/null; ss -tlnp 2>/dev/null | grep 8765 | grep -oP 'pid=\K[0-9]+' | xargs -r kill -9 2>/dev/null; ss -tlnp 2>/dev/null | grep 8080 | grep -oP 'pid=\K[0-9]+' | xargs -r kill -9 2>/dev/null; ss -tlnp 2>/dev/null | grep 5173 | grep -oP 'pid=\K[0-9]+' | xargs -r kill -9 2>/dev/null|Cleanup & HDL"                     # Tab 1: BASH - cleanup all
    "csh|echo 'Running Visualizer'; setenv SKIP_LIMITED_FEATURES_KEY 1;setenv PATH $VISUALIZER_PATH/modeltech/linux_x86_64:\$PATH ; setenv VIS_GRPC_PORT 50051 ; $TEST  +external_client+$VISUALIZER_PATH/devapps/visualizer/linux_x86_64/vxcWebEngineChatBot.so|Visualizer (QSIM)"                                        # Tab 2: CSH - run qsim
    "csh|echo 'Running MCP server'; cd $VISUALIZER_PATH/src/hdlclient/grpc_client;  uv run python mcp_server.py|MCP Server"                          # Tab 3: CSH shell
    "bash|cd $CHAT_DAEMON_PATH && source ~/.env; uv run start-sse|Chat Daemon (SSE)"                         # Tab 4: BASH shell
    "bash|cd $VITE_APP_PATH && npm run dev|Vite App"                         # Tab 5: BASH shell
)

# EXAMPLE configurations (uncomment to use):
# declare -a TABS=(
#     "csh|pwd"                       # Run pwd in CSH
#     "csh|ls -la"                    # Run ls in CSH
#     "bash|echo 'Tab 3 - BASH'"      # Echo message in BASH
#     "bash|tail -f /var/log/syslog"  # Monitor log file in BASH
# )

# ============================================================================
# SCRIPT LOGIC
# ============================================================================

case "$TERMINAL_EMULATOR" in
    gnome-terminal)
        for i in "${!TABS[@]}"; do
            IFS='|' read -r shell cmd title <<< "${TABS[$i]}"

            if [ $i -eq 0 ]; then
                # First tab: open new window
                if [ -z "$cmd" ]; then
                    gnome-terminal --title="$title" -- $shell &
                else
                    if [ "$shell" = "bash" ]; then
                        gnome-terminal --title="$title" -- bash -ic "$cmd; bash" &
                    else
                        gnome-terminal --title="$title" -- $shell -c "$cmd" &
                    fi
                fi
            else
                # Wait before opening next tab
                sleep $DELAY_BETWEEN_TABS
                # Subsequent tabs: add to existing window
                if [ -z "$cmd" ]; then
                    gnome-terminal --tab --title="$title" -- $shell &
                else
                    if [ "$shell" = "bash" ]; then
                        gnome-terminal --tab --title="$title" -- bash -ic "$cmd; bash" &
                    else
                        gnome-terminal --tab --title="$title" -- $shell -c "$cmd" &
                    fi
                fi
            fi
        done
        ;;

    xfce4-terminal)
        for i in "${!TABS[@]}"; do
            IFS='|' read -r shell cmd title <<< "${TABS[$i]}"

            if [ $i -eq 0 ]; then
                if [ -z "$cmd" ]; then
                    xfce4-terminal -T "$title" -e $shell &
                else
                    if [ "$shell" = "bash" ]; then
                        xfce4-terminal -T "$title" -e "bash -ic \"$cmd; bash\"" &
                    else
                        xfce4-terminal -T "$title" -e "$shell -c \"$cmd\"" &
                    fi
                fi
            else
                sleep $DELAY_BETWEEN_TABS
                if [ -z "$cmd" ]; then
                    xfce4-terminal --tab -T "$title" -e $shell &
                else
                    if [ "$shell" = "bash" ]; then
                        xfce4-terminal --tab -T "$title" -e "bash -ic \"$cmd; bash\"" &
                    else
                        xfce4-terminal --tab -T "$title" -e "$shell -c \"$cmd\"" &
                    fi
                fi
            fi
        done
        ;;

    konsole)
        for i in "${!TABS[@]}"; do
            IFS='|' read -r shell cmd title <<< "${TABS[$i]}"

            if [ $i -eq 0 ]; then
                if [ -z "$cmd" ]; then
                    konsole -p tabtitle="$title" -e $shell &
                else
                    if [ "$shell" = "bash" ]; then
                        konsole -p tabtitle="$title" -e "bash -ic \"$cmd; bash\"" &
                    else
                        konsole -p tabtitle="$title" -e "$shell -c \"$cmd\"" &
                    fi
                fi
            else
                sleep $DELAY_BETWEEN_TABS
                if [ -z "$cmd" ]; then
                    konsole --new-tab -p tabtitle="$title" -e $shell &
                else
                    if [ "$shell" = "bash" ]; then
                        konsole --new-tab -p tabtitle="$title" -e "bash -ic \"$cmd; bash\"" &
                    else
                        konsole --new-tab -p tabtitle="$title" -e "$shell -c \"$cmd\"" &
                    fi
                fi
            fi
        done
        ;;

    *)
        echo "❌ Unsupported terminal emulator: $TERMINAL_EMULATOR"
        echo "Supported options:"
        echo "  - gnome-terminal (GNOME)"
        echo "  - xfce4-terminal (XFCE)"
        echo "  - konsole (KDE)"
        exit 1
        ;;
esac

wait
echo "✓ All tabs opened successfully"
