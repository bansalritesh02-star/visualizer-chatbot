---
name: fault-masking-rootcause-debug
description: >-
  Methodology for debugging why a signal does NOT show a value deviation
  between GOLD and FAULT qwave.db waveforms even though one of its upstream
  drivers does deviate (i.e. finding the "masking"/"blocking" net that
  absorbs a fault before it reaches the signal of interest). Also documents
  the correct, verified sequence for highlighting/zooming that root-cause
  net in the Schematic window via MCP tools, and several tool-behavior
  gotchas discovered during live debugging (execute_tcl return semantics,
  schematic scope loading, wave add/divider quoting, negative time ranges).
---

# Skill: Fault Masking Root-Cause Debug (GOLD vs FAULT qwave comparison)

## When to use

Use this skill whenever the user says something like:
> "Signal X is not deviating between gold and fault at time T, but its driver might be deviating -- debug what is blocking it, and show the root cause in the wave/schematic window."

This is a **combinational/sequential masking analysis** task: a fault is present somewhere upstream, but logic (AND/OR gates, mux select, data-payload coincidence, clock gating, etc.) prevents it from being observable on the signal the user is watching.

## Standard workflow (fast path)

```
- [ ] 1. Confirm loaded waveforms and their tags: _get_loaded_waveforms
- [ ] 2. Compare target signal GOLD vs FAULT over full range: _do_wave_compare (no from/to = full range)
      -> Expect "No differences" (that's WHY the user is asking)
- [ ] 3. Get RTL driver(s) of target signal: _di_get_drivers_receivers (trace_type=DRIVERS)
      -> Returns scope_name, local_name, stmt_type (cont-assign / flop / always comb), src_info{file,line}
- [ ] 4. Read RTL source around start_line (+-15-20 lines) via _execute_tcl file read+lindex
      -> Identify the RHS expression / operands (all signals feeding the assign/always block)
- [ ] 5. For EACH operand/term in the expression, run _do_wave_compare (GOLD vs FAULT) over the
      full range to find which term(s) actually deviate, and AT WHAT TIME.
- [ ] 6. For the deviating term(s), pull actual values at/around the target time in both tags via
      _get_wave_values (radix bin, tight from_time/to_time window bracketing the event)
      -> Explain the masking logically: AND with 0, OR with 1, mux select pointed elsewhere,
         enable/gate not asserted, or (for flops) captured DATA happens to equal existing/reset value.
- [ ] 7. If a term itself has NO drivers (di_get_drivers_receivers returns empty simulated_nets),
      it is a top-level primary input OR a hierarchical port. Grep the parent module's
      instantiation in its own source file for the port-map connection, then repeat step 3-6
      one level up. Keep walking up until you reach either:
        a) a true internal RTL logic root cause, or
        b) a top-level primary input (stimulus-driven, no internal driver) -- report as final
           root cause ("stimulus/testbench difference, not an RTL bug").
- [ ] 8. Once the full driver chain + the specific blocking/masking net is identified,
      visualize: add the whole chain (both tags) to the Wave window, position cursor at the
      deviation time, zoom to a tight window around it, dock + raise.
- [ ] 9. Highlight the blocking net in the Schematic window using the VERIFIED sequence in the
      "Schematic highlighting" section below (naive `find` on an unloaded scope silently no-ops).
```

## Command patterns that worked

### Driver tracing (DI service)
```python
_di_get_drivers_receivers(sig_names=[<full_hier_path>], trace_type="DRIVERS")
```
- `stmt_type: "cont-assign"` -> look for `assign X = ...;` at `src_info.start_line`
- `stmt_type: "flop"` -> look for `always @(posedge clk ...)` block; note there may be
  **two** entries (reset branch line + data branch line) for the same flop.
- Empty `simulated_nets: []` -> signal is a **primary input / undriven from RTL perspective**
  (module port with no internal driver, or truly a top-level input). Don't treat this as an
  error -- it's the signal you should report as the terminal root cause if reached.

### Reading RTL source around a line (no direct "get lines" tool -- use Tcl file read)
```tcl
set fp [open "<file_name_from_src_info>" r]
set data [read $fp]
close $fp
set lines [split $data "\n"]
set start [expr {<start_line>-20}]
set end   [expr {<start_line>+10}]
set out ""
for {set i $start} {$i <= $end} {incr i} {
    append out "[expr {$i+1}]: [lindex $lines $i]\n"
}
set out
```
This reliably returns real file text through `_execute_tcl` (unlike GUI window sub-commands,
see gotcha below).

### Comparing each RTL term between tags
```python
_do_wave_compare(signal1=<sig>, signal2=<sig>, tag1="GOLD", tag2="FAULT")
```
- Omit `from_time`/`to_time` for a full-range scan first -- narrow down only after you know
  roughly when/where deviations occur.
- "No differences" for a term = it is NOT the source of masking at this level; keep looking at
  other operands in the same expression.
- A term that deviates but at a **different time** than the target signal's window of interest
  may still be relevant (upstream propagation delay) -- don't discard purely on time mismatch,
  cross-check with `_get_wave_values` around the specific target time too.

### Pulling exact values to explain the masking logic
```python
_get_wave_values(tag=<GOLD|FAULT>, signals=[...], from_time=<t-few_cycles>, to_time=<t+few_cycles>,
                  preferred_time_unit="TIME_UNIT_PS", radix="RADIX_BIN")
```

## Constraints / gotchas discovered this session

1. **`_get_wave_values` rejects negative `from_time`.** Error:
   `STATUS_ERROR_INVALID_TIMESPAN: from_time and to_time must be non-negative`.
   Always clamp `from_time` to `>= 0`.

2. **Loaded waveforms can have different total time ranges** (e.g. FAULT run may be shorter
   than GOLD, or vice versa -- check with `_get_time_range` per tag before assuming a signal is
   "flat" for the whole sim; a flat read from `t=0` to `t=0` just means you queried too narrow
   a window, not that the signal never toggles). Use `_get_wave_statistics` (`toggles`, `first`,
   `last`) to sanity-check before concluding a signal never changes.

3. **`_execute_tcl` does not always surface the real Tcl return value.** For basic scripts that
   build a string with `append`/`set` and end with a bare variable reference, the actual content
   is returned. But for many **window sub-commands** (schematic/cone/dut `selection`, `find`,
   etc.), the tool wrapper appears to just report `"OK"` on success / `"Failed: ..."` on error --
   the real Tcl return value (e.g. selection contents) is often NOT visible in the tool output.
   **Do not rely on parsing return text from GUI window sub-commands to verify success.**
   Instead:
   - Use `_get_state` (checks `is_open`, `is_docked`, `is_visible`, `position`, `size`) as the
     objective signal that a window is actually showing.
   - A `position` with large negative coordinates (e.g. `(-1963, -811)`) means the window is
     off-screen/hidden even if `is_docked: True` -- call `_dock` + `_raise_window` again, or ask
     the user to visually confirm.
   - When in doubt, ask the user to confirm visually rather than trusting the Tcl echo.

4. **Schematic `find` only works within the scope/module currently loaded in that schematic
   window.** Calling `<schematic> find <full_hier_path>` on a scope that isn't the schematic's
   current view silently returns `TCL_OK` but does **not** visually navigate there. The reliable
   way to load the correct scope first:
   ```tcl
   view variables
   ::basicWindow::variables0 filter -settext <signal_or_bus_name>
   ::basicWindow::variables0 selection            ;# select filtered item(s)
   ::basicWindow::variables0 show schematic       ;# THIS loads the correct module/scope into schematic
   ```
   or alternatively:
   ```tcl
   view structure
   ::basicWindow::structure0 currscope <full_scope_path>
   view schematic
   ```
   Only **after** the correct scope is loaded should you do:
   ```tcl
   ::basicWindow::schematic0 find {<bit-sliced-or-plain-signal-name>}
   ::basicWindow::schematic0 zoomhighlight
   ```
   Then confirm with `_get_state(window_type="schematic")` that `is_visible: True` with a
   reasonable on-screen `position`, then `_dock` + `_raise_window`.

5. **`wave divider` needs braces/quoting for labels starting with `-`** (e.g. `"--- FAULT ---"`
   gets parsed as a bad option). Use `wave divider {--- FAULT ---}` -- but even braced dashes can
   trip the option parser; safest is to avoid leading `-` characters in divider labels entirely,
   or skip dividers and just group with `wave add -tag GOLD ...` / `wave add -tag FAULT ...`
   blocks back-to-back.

6. **`wave clear` before rebuilding a debug view** to avoid stale/duplicate rows from previous
   analysis steps in the same session.

7. **Multiple waveforms use `-tag <TAG>` on `wave add`** to disambiguate GOLD vs FAULT signals
   with identical hierarchical names -- always tag both when building a comparison view.

## Quick reference: masking-explanation patterns to check

| Logic pattern | What to check when driver deviates but output doesn't |
|---|---|
| `Y = A & B` | Is the *other* operand `0` in both runs at that time? -> masks A's deviation |
| `Y = A | B` | Is the *other* operand `1` in both runs at that time? -> masks A's deviation |
| `Y = sel ? A : B` (mux) | Is `sel` pointing away from the deviating operand in both runs? |
| Flop: `Q <= en ? D : Q` | Does `en` differ, but does `D` happen to equal `Q`'s existing value in both runs? (data-payload coincidence -- very common false-negative case) |
| Flop with async reset | Is reset asserted in one run, masking the data path entirely? |
| Any gating signal (clk-en, power-idle) | Is the block clock-gated/power-gated off during the window in question? |

## Full trace-chain template (for the final report to the user)

```
<root_cause_signal> (deviates -- true fault origin)
   -> <intermediate_signal_1> (propagates deviation)
   -> <intermediate_signal_2> (propagates deviation)
   -> <blocking/masking_net>  <- ALSO deviates or is the coincidental-value term
   -> <target_signal>          (does NOT show deviation -- masked here)

Masking mechanism: <AND/OR/mux/data-coincidence explanation, one sentence>
```
