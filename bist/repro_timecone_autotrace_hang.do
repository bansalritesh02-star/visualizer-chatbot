# Reproducer: "<timecone_win> autotrace on" never returns.
#
# Observed 2026-08-24 against DI build "Aug 23 2026".
# Every other time cone sub-command (showvalues / extendlogiclevel / zoomfull)
# returns immediately on the same window handle; only autotrace hangs, and it
# takes the Visualizer Tcl interpreter down with it (subsequent commands, even
# "echo alive", never return, so the GUI has to be restarted).
#
# Run inside Visualizer:
#     do /path/to/repro_timecone_autotrace_hang.do
#
# The script prints a numbered STEP line before every command. The hang is
# confirmed when STEP 9 prints and STEP 9-DONE never does.
#
# To exercise only the steps that work (setup + the three good sub-commands),
# set this to 1 before sourcing:
#     set ::REPRO_SKIP_HANG 1

if {![info exists ::REPRO_SKIP_HANG]} { set ::REPRO_SKIP_HANG 0 }

# ---------------------------------------------------------------------------
# Design-specific settings. Change these to retarget the reproducer.
# ---------------------------------------------------------------------------
# WAVE_DB   waveform containing an X at CURSOR_TIME
# TOP       top-level design scope
# X_SIGNAL  net that is X at CURSOR_TIME; this is the one the cone traces
# X_SOURCE  where the X actually comes from (per _di_get_trace_x_signal_list)
# CURSOR_TIME / ZOOM_END are in SIMULATION time units (ps for this design).
#   The X on this design only exists in the first 2 ps, i.e. 0 - 0.002 ns,
#   so zooming to the full 2872000 ps range makes it invisible.
set WAVE_DB     /home/asingh/agentic_demo/Arteries_debug_demo_2/faults_dir/wavefiles/qwave.db
set TOP         Specification_Architecture_Structure
set X_SIGNAL    $TOP/dp_Switch1Resp_to_initiatorSocket0_I_Head
set X_BUS       $TOP/dp_Switch1Resp_to_initiatorSocket0_I_Data
set X_SOURCE    $TOP/Switch1Resp_main/uDtpTxNoPipe_initiatorSocket0_I/Tx1_Head
set CURSOR_TIME 1
set ZOOM_END    10
set CONE_DEPTH  5

proc step {n msg} { echo "STEP $n: $msg" }
proc done {n}     { echo "STEP $n-DONE" }

# ---------------------------------------------------------------------------
# Setup
# ---------------------------------------------------------------------------
step 1 "open wave window"
view wave
done 1

step 2 "add signals"
wave clear
wave add $TOP/Clk $TOP/RstN $X_SIGNAL
wave add -radix Hexadecimal $X_BUS $X_SOURCE
done 2

step 3 "zoom to the X region (0 - $ZOOM_END sim units)"
wave zoomrange 0 $ZOOM_END
done 3

step 4 "put cursor on the X at t=$CURSOR_TIME"
wave positioncursor primary $CURSOR_TIME
done 4

step 5 "confirm the signal really is X at the cursor"
set idx [wave find [file tail $X_SIGNAL]]
echo "        row $idx -> [wave get $idx both]"
done 5

step 6 "select the X row"
wave clearselection
wave selection set $idx $idx
done 6

# ---------------------------------------------------------------------------
# Time cone
# ---------------------------------------------------------------------------
step 7 "open time cone"
set cone [view timecone]
echo "        cone handle: $cone"
done 7

step 8 "sub-commands that DO return"
$cone showvalues on
$cone extendlogiclevel $CONE_DEPTH
$cone zoomfull
done 8

if {$::REPRO_SKIP_HANG} {
    echo "STEP 9: skipped (REPRO_SKIP_HANG=1)"
    echo "REPRO: setup completed, hang not triggered"
    return
}

# ---------------------------------------------------------------------------
# The hang. Nothing after this point executes.
# ---------------------------------------------------------------------------
step 9 "autotrace on   <-- expected to hang here"
$cone autotrace on
done 9

echo "REPRO: autotrace returned - the bug did NOT reproduce this run"
