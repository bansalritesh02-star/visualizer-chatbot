---
name: wave-operation-guide
description: >-
  Decision guide for wave window operations in Questa/Siemens Visualizer.
  Maps every user intent (open window, add signals, navigate, zoom, cursor,
  marker, export, group, radix, compare, filter, next/prev edge, etc.) to
  the exact MCP tool or Tcl command to use. Consult this skill FIRST before
  attempting any wave window action.
---

# Wave Operation Guide — Tool & Command Decision Reference

> **Rule:** Always read this guide before executing any wave operation.
> It tells you whether to use an **MCP tool** or a **`wave` Tcl command via `_execute_tcl`**.

---

## Decision Rule: MCP Tool vs. Tcl Command

| Category | Use |
|----------|-----|
| Window chrome (open, close, dock, undock, raise, minimize, maximize, expand) | **MCP tool** (`_raise_window`, `_dock`, etc.) with `window_type: "wave"` |
| All wave content operations (signals, cursor, zoom, radix, groups, export…) | **`_execute_tcl`** with `wave <subcommand>` |

---

## 1. Window Management

| Goal | Tool / Command |
|------|---------------|
| Open / activate wave window | `_execute_tcl`: `view wave` |
| Raise wave window to front | MCP: `_raise_window` `window_type="wave"` |
| Dock floating wave window | MCP: `_dock` `window_type="wave"` |
| Undock wave window | MCP: `_undock` `window_type="wave"` |
| Close wave window | MCP: `_close_window` `window_type="wave"` |
| Minimize wave window | MCP: `_minimize` `window_type="wave"` |
| Maximize wave window | MCP: `_maximize` `window_type="wave"` |
| Toggle expand/restore | MCP: `_toggle_expand` `window_type="wave"` |
| Get window state | MCP: `_get_state` `window_type="wave"` |
| List all open wave windows | `_execute_tcl`: `wave list` |
| Activate a named wave window | `_execute_tcl`: `wave activate [name]` |
| Rename wave window | `_execute_tcl`: `wave name <new_name>` |

---

## 2. Adding Signals

| Goal | Command |
|------|---------|
| Add one or more signals | `wave add <sig1> <sig2> ...` |
| Add with radix | `wave add -radix Hexadecimal <sig>` |
| Add all signals recursively | `wave add -r /scope/*` |
| Add with depth limit | `wave add -r -depth 2 /scope/*` |
| Add into a group | `wave add -group "GroupName" <sig>` |
| Add ports only (inputs) | `wave add -in <scope>` |
| Add ports only (outputs) | `wave add -out <scope>` |
| Add with alias label | `wave add -alias "MyLabel" <sig>` |
| Batch add (suppress redraws) | `wave update off` → adds → `wave update on` → `wave refresh` |
| Remove all signals | `wave clear` |
| Remove selected signals | `wave deleteselected` |

---

## 3. Cursor Navigation

| Goal | Command |
|------|---------|
| Get current cursor time | `wave cursor time` |
| Move cursor to absolute time | `wave positioncursor primary <time>` |
| Move secondary cursor | `wave positioncursor secondary <time>` |
| Add a named cursor | `wave cursor add -name <n> -time <t>` |
| Delete a cursor | `wave cursor delete <name\|index>` |
| Configure cursor (rename/lock) | `wave cursor configure <n\|name> -name <n> [-lock]` |
| Get active cursor | `wave cursor active` |
| Scroll view to cursor | `wave cursor see` |

### Navigate to Next / Previous Edge of Selected Signal

**Always use `right` / `left` first** — these are the simplest, most direct commands and operate on the currently selected signal:

```tcl
right              ;# jump cursor to next transition (any edge)
right -rising      ;# jump cursor to next rising edge
right -falling     ;# jump cursor to next falling edge

left               ;# jump cursor to previous transition (any edge)
left -rising       ;# jump cursor to previous rising edge
left -falling      ;# jump cursor to previous falling edge
```

For analog signals:
```tcl
wave action next-peak             ;# move to next peak
wave action prev-peak             ;# move to previous peak
wave action next-trough           ;# move to next trough
wave action prev-trough           ;# move to previous trough
wave action next-0-crossover      ;# move to next zero crossing
wave action prev-0-crossover      ;# move to previous zero crossing
```

**Fallback pattern** (only when `right`/`left` are insufficient — e.g. cross-signal logic or exact time computation):

```tcl
# Step 1 — get current cursor time
set cur [wave cursor time]

# Step 2 — get all transition times for selected signal
set result [wave count times -range simulation]
# parse the "Time@N: <value>" lines from $result

# Step 3 — find the first transition time > $cur (next) or < $cur (prev)

# Step 4 — move cursor
wave positioncursor primary <next_time>
```

---

## 4. Zoom & Pan

| Goal | Command |
|------|---------|
| Zoom to full simulation | `wave zoomfull` |
| Zoom in | `wave zoomin [<factor>]` |
| Zoom out | `wave zoomout [<factor>]` |
| Zoom to time range | `wave zoomrange <t1> <t2>` |
| Zoom to cursor range | `wave zoomrange cursors` |
| Zoom in at cursor | `wave zoomcursor` |
| Return to previous zoom | `wave zoomlast` |
| Pan to a simulation time | `wave seetime <time>` |
| Pan with position control | `wave seetime -at <pct> <time>` |
| Show/clear time grid | `wave grid` / `wave grid -clear` |

---

## 5. Signal Display & Radix

| Goal | Command |
|------|---------|
| Get row index by name | `wave find <name>` |
| Get row index (exact path) | `wave find -exact <full_path>` |
| Get signal name + value | `wave get <index> both` |
| Get only value | `wave get <index> value` |
| Set radix for a row | `wave radix <index> Hexadecimal` |
| Valid radix values | `Binary`, `Hexadecimal`, `Octal`, `Decimal`, `String`, `Mnemonic`, `Strength`, `Symbolic` |
| Expand bus row | `wave expand <index>` |
| Collapse bus row | `wave collapse <index>` |
| Expand all | `wave expandall` |
| Collapse all | `wave collapseall` |
| Scroll to a row | `wave see <index>` *(HID)* |
| Optimize rendering | `wave optimize` / `wave optimize -selected` |
| Force redraw | `wave refresh` |

---

## 6. Grouping & Layout

| Goal | Command |
|------|---------|
| Create a group | `wave group "GroupName"` |
| Add signal into group | `wave add -group "GroupName" <sig>` |
| Rename a group | `wave grouprename "Old" "New"` |
| Expand/collapse group | `wave group -expand "Name"` / `wave group -collapse "Name"` |
| Insert divider | `wave divider [-color <c>] [<label>]` |
| Insert comment row | `wave comment {Text}` |
| Insert blank spacer | `wave spacer [-height <n>]` |
| Set insert point | `wave insertion begin\|end\|<index>` |
| Get insert point | `wave index insertpoint` |

---

## 7. Selection

| Goal | Command |
|------|---------|
| Select all rows | `wave selectall` |
| Deselect all | `wave clearselection` |
| Select range | `wave selection set <first> [<last>]` |
| Deselect range | `wave selection clear <first> [<last>]` |
| Get selected indices | `wave selection` |
| Get last row index | `wave end` or `wave index end` |

---

## 8. Cursors & Markers

| Goal | Command |
|------|---------|
| Add a time marker | `wave marker add <name> <time> <color>` |
| Delete marker | `wave marker delete name\|index\|time <val>` |
| Jump to marker | `wave marker goto <index>` |
| List markers | `wave marker list` |
| Lock/unlock marker | `wave marker lock\|unlock name\|index <val>` |
| Add cursor callback | `wave connect <tclProcName>` |
| Clear cursor callback | `wave connect {}` |

---

## 9. Analysis & Counting

| Goal | Command |
|------|---------|
| Count value-change events | `wave count events [-range simulation\|view\|cursor\|custom]` |
| Count rising/falling edges | `wave count edges [-range ...]` |
| Get all transition timestamps | `wave count times [-range simulation]` |
| Get duty cycle | `wave count dutycycle [-range ...]` |
| Compare two signals | `wave compare <name1> <name2>` |
| Clear comparison | `wave compare -clearall` |
| Show driver at time | `wave driver <rowindex> <time>` |

---

## 10. Filter

| Goal | Command |
|------|---------|
| Filter signal list by pattern | `wave filter on <pattern>` |
| Remove filter | `wave filter off` |

---

## 11. Annotations

| Goal | Command |
|------|---------|
| Add color annotation to row | `wave annotate add <t1> <t2> -rowindex <n> -color <c> -text {Txt}` *(HID)* |
| Delete annotation | `wave annotate delete <idx> -rowindex <n>` *(HID)* |
| Delete all annotations | `wave annotate deleteall` *(HID)* |
| List annotations on row | `wave annotate list -rowindex <n>` *(HID)* |
| Jump to annotation | `wave annotate goto <idx> -rowindex <n>` *(HID)* |

---

## 12. Bookmarks

| Goal | Command |
|------|---------|
| Add bookmark | `wave bookmark add [t1 t2] -label {Name}` |
| Jump to bookmark | `wave bookmark goto <n\|label>` |
| Delete bookmark | `wave bookmark delete -label {Name}` |
| List bookmarks | `wave bookmark list` |

---

## 13. Assertions Navigation

| Goal | Command |
|------|---------|
| Go to assertion time | `wave assertions goto <name> [-time <t>]` *(HID)* |
| Next assertion failure | `wave assertions next <name> [-time <t>]` *(HID)* |
| Prev assertion failure | `wave assertions prev <name> [-time <t>]` *(HID)* |

---

## 14. Tags (Multi-Wavefile)

| Goal | Command |
|------|---------|
| Define tags for loaded files | `wave tags F0 F1 F2` |
| Create alias mapping | `wave tags REF=F0 TEST=F1` |
| Show tag→file mapping | `wave tags -mapping` |
| Clear all tag mappings | `wave tags -clear` |

---

## 15. Export & Save

| Goal | Command |
|------|---------|
| Export to CSV | `wave export -format csv -file <f> -signals all` |
| Export to VCD | `wave export -format vcd -file <f>` |
| Export selected signals | `wave export -signals selected -file <f>` |
| Export time range | `wave export -starttime <t1> -endtime <t2> -file <f>` |
| Save layout to .do file | `wave save <file.do>` |
| Print to PDF/PNG/SVG | `wave print -file <f> -format pdf` |

---

## 16. Undo / Redo

| Goal | Command |
|------|---------|
| Undo last edit | `wave undo` |
| Redo last undone edit | `wave redo` |

---

## Common Multi-Step Patterns

### Add all signals in current scope and fit view
```tcl
wave update off
wave add -r /Scope/*
wave update on
wave zoomfull
```

### Navigate cursor to next edge of selected signal

**Preferred — use `right` / `left` directly:**
```tcl
right              ;# next transition (any edge)
right -rising      ;# next rising edge
right -falling     ;# next falling edge
left               ;# previous transition (any edge)
left -rising       ;# previous rising edge
left -falling      ;# previous falling edge
```

**Fallback only** (when exact time computation is needed):
```tcl
set cur [wave cursor time]
set result [wave count times -range simulation]
# parse Time@N lines, find first time > $cur
wave positioncursor primary <next_time>
```

### Compare gold vs. fault signal
```tcl
set idx1 [wave find -exact /top/gold/sig]
set idx2 [wave find -exact /top/fault/sig]
wave compare $idx1 $idx2
```

### Export visible time range to CSV
```tcl
wave export -format csv -file /tmp/out.csv \
            -starttime [wave lefttime] \
            -endtime   [wave righttime] \
            -signals all
```

---

## Constraints

- `wave blank` — deprecated, no-op.
- `wave pane` — not fully implemented.
- `wave annotate`, `wave see`, `wave assertions`, `wave loadfullwave` — hidden (HID) but functional.
- Signal names resolve against current `env`; prefix with tag (`F0.`) when multiple wavefiles loaded.
- `wave count` only works on **selected** signal(s) in the wave window.
- Window chrome operations (dock/undock/raise/minimize) must use **MCP tools**, not Tcl.
