# Wave Window Tcl Commands — Skill Reference

This document describes every Tcl command exposed by the **wave window** in Visualizer.
All commands begin with the `wave` prefix. Arguments can usually be abbreviated to their
shortest unique prefix (e.g. `-r` for `-recursive`, `pri` for `primary`).

Source: `waveFormWinCmd.cxx` / `waveFormWinCmd.h`, `hdlstudioCls.cxx`

---

## Command Visibility Flags

| Flag | Meaning |
|------|---------|
| (none) | Public, fully supported |
| HID | Hidden — works but not advertised |
| DEP | Deprecated |
| TBD | To be done — not yet implemented |

---

## `wave activate`

Activate a wave window or report the active one.

```tcl
wave activate [-help]           ;# This message
wave activate [wavename]        ;# Activate the named wave window
wave activate                   ;# Return the name of the active wave window
wave activate -tag <tagname>    ;# Activate by tag name
```

**Returns:** Name of the active wave window.
**See also:** `wave list`, `wave cget`, `wave configure`

---

## `wave add`

Add signals to the wave window. This is the primary command for populating the wave display.

```tcl
wave add [-help] [-helpcolor] [-helpradix] [-helprepresentation]
         [-backgroundcolor <color>] [-foregroundcolor <color>]
         [-expand] [-group "name of group"] [-insertpoint]
         [-radix <radix>] [-representation <rep>] [-enumnumeric | -enumsymbolic]
         [-display <analogfull | analogcurrent | analogzoom max min>]
         [-color <color>] [-alias <label>] [-label <label>]
         [-height <pixels>] [-split <0|1>]
         [-recursive | -r] [-count] [-depth <num>] [-limit <num>]
         [-in] [-out] [-ports]
         [-tag <tagname>]
         [-divider [<label>]]
         [-noupdate]
         [-subitemconfig <config>]
         [-select]
         {sig1 sig2 ...}
```

### Key Switches

| Switch | Description |
|--------|-------------|
| `-radix <radix>` | `Binary`, `Hexadecimal`, `Octal`, `Decimal`, `String`, `Mnemonic`, `Strength`, `Symbolic` |
| `-representation <rep>` | `Unsigned`, `OnesComp`, `TwosComp`, `SignedMagnitude` |
| `-display analogfull` | Show analog display filling row height |
| `-display analogcurrent` | Show analog display at current zoom |
| `-display analogzoom max min` | Analog with explicit Y-axis range |
| `-group "GroupName"` | Add signal into an existing group |
| `-recursive` / `-r` | Recursively add signals from hierarchy |
| `-depth <n>` | Limit recursion depth |
| `-limit <n>` | Max number of signals to add |
| `-tag <tagname>` | Override the wave-file tag prefix |
| `-divider [label]` | Insert a divider (use `wave divider` instead) |
| `-noupdate` | Suppress redraws until command finishes |
| `-select` | Select the added signal(s) |
| `-insertpoint` | Add at the current insert point |
| `-expand` | Expand bus bits immediately |
| `-ports` | Add only ports |
| `-in` / `-out` | Filter to input or output ports |
| `-backgroundcolor <color>` | Row background color |
| `-foregroundcolor <color>` | Name pane foreground color |
| `-color <color>` | Waveform drawing color |
| `-height <px>` | Row height in pixels |
| `-alias <name>` | Display label (alias) for the signal |
| `-split <0\|1>` | Split bus into individual bits |

**Signal name resolution:** Relative names are resolved against the current `env`.
Tag prefix (`F0.`, `F1.`, etc.) is mapped via `wave tags`.

---

## `wave annotate` *(HID)*

Add color-highlighted time-range annotations overlaid on a signal row.

```tcl
wave annotate help | -help
wave annotate examples
wave annotate add <BeginTime> <EndTime> [-rowindex <n>] [-color <color>]
                  [-text {String}] [-pattern <BrushStyle>]
wave annotate delete [<annoindex>] [-rowindex <n>]
wave annotate deleteall
wave annotate hideall
wave annotate hidealltext
wave annotate unhideall
wave annotate unhidealltext
wave annotate list [-rowindex <n>]
wave annotate listall
wave annotate goto <annoindex> [-rowindex <n>]
wave annotate view <annoindex> [-rowindex <n>]
```

- Times: integer, `100ns`, `primary`, `secondary` (cursor shortcuts).
- `-rowindex beforeinsert` — row relative to current insert point.
- Brush styles: `SolidPattern`, `Dense1..7Pattern`, `HorPattern`, `VerPattern`,
  `CrossPattern`, `BDiagPattern`, `FDiagPattern`, `DiagCrossPattern` (default: `Dense4Pattern`).
- Returns annotation index (suppress with `-quiet`).

---

## `wave assertions` *(HID)*

Navigate assertion failures.

```tcl
wave assertions help | -help
wave assertions goto <AssertionName> [-time {time}]
wave assertions next <AssertionName> [-time {time}]
wave assertions prev <AssertionName> [-time {time}]
```

### Wave Window Operations

```tcl
wave add /tb/clk               # Add signal to active wave window
wave zoom full                 # Zoom to full view
wave cursor add                # Add cursor
left                           # Jump to previous transition
right                          # Jump to next transition
left -rising                   # Jump to previous rising edge
right -falling                 # Jump to next falling edge
```
---

### **left** — Search Left for Transitions

Search left (previous) for signal transitions in the active wave window.

```tcl
left [-falling] [-rising]
```

**Options:**
- `-falling` — search for falling edge only
- `-rising` — search for rising edge only
- No flags — search for any transition

> ⚠️ **Important:** These are **standalone** Tcl commands — do NOT prefix with `wave`.
> - ✅ `right -falling` — correct: finds next falling edge AND moves the cursor there in one call
> - ❌ `wave right -falling` — wrong: returns a time value but does NOT move the cursor

---

### **right** — Search Right for Transitions

Search right (next) for signal transitions in the active wave window.

```tcl
right [-falling] [-rising]
```

Same option structure as `left`. Both `right` and `left` find the edge **and** move the primary cursor atomically — no additional `wave positioncursor` call needed.

---


---

## `wave biometricsearch`

Set or clear Biometric search values.

```tcl
wave biometricsearch set   <value> [<color>]
wave biometricsearch clear <value>
wave biometricsearch clearall
wave biometricsearch list
```

---

## `wave blank` *(DEP)*

Deprecated. No-op placeholder.

---

## `wave bookmark`

Manage named view bookmarks (zoom range + scroll position).

```tcl
wave bookmark help | -help
wave bookmark examples
wave bookmark add [BeginTime EndTime] [-id <n>] [-label {String}]
                  [-pane0top <n>] ... [-pane3top <n>]
wave bookmark delete [-id <n>] | [-label {String}]
wave bookmark deleteall
wave bookmark goto <n> | {String}
wave bookmark list
```

---

## `wave cget`

Return a single configuration property of the wave window.

```tcl
wave cget -dock | -height | -title | -width | -x | -y
```

---

## `wave clear`

Remove all signals from the active wave window.

```tcl
wave clear [-help]
```

---

## `wave clearselection`

Deselect everything in the active wave window.

```tcl
wave clearselection [-help]
```

---

## `wave collapse`

Collapse an expanded bus or group row.

```tcl
wave collapse [-help]
wave collapse <integer>            ;# 0-based row index
wave collapse [ wave find <name> ] ;# use find result
```

**See also:** `wave expand`, `wave collapseall`

---

## `wave collapseall`

Collapse every expandable row in the wave window.

```tcl
wave collapseall
```

---

## `wave comment`

Insert a comment (text-only) row at the current insert point.

```tcl
wave comment [-help] [-color <color>] {Comment Text}
```

---

## `wave compare`

Highlight differences between two signal rows.

```tcl
wave compare -help
wave compare -clearall
wave compare -clearselected
wave compare <integer1> <integer2>   ;# compare by row index
wave compare <name1> <name2>         ;# compare by signal name
wave compare                          ;# compare two currently selected signals
```

---

## `wave concatenate`

Create a concatenation signal from all currently selected signals.

```tcl
wave concatenate
```

---

## `wave configure`

Query or set window geometry and dock state.

```tcl
wave configure -dock | -height | -title | -width | -x | -y
wave configure -<option> <value>
```

---

## `wave connect`

Attach a Tcl callback to primary cursor movement.

```tcl
wave connect <tclProcName>   ;# proc called on every primary cursor move
wave connect {}              ;# clear the callback
```

---

## `wave count`

Count events, edges, transitions, or duty cycle for selected signal(s).

```tcl
wave count [events|edges|times|dutycycle] [-help]
           [-range cursor|simulation|view|custom]
           [-start <time>] [-end <time>]
           [-from <value>] [-to <value>]
```

| Subcommand | Returns |
|-----------|---------|
| `events` | Count of value changes |
| `edges` | Rising/falling edge counts |
| `times` | Timestamps of transitions |
| `dutycycle` | High/low duty cycle percentage |

---

## `wave cursor`

Create, configure, and navigate cursors.

```tcl
wave cursor active [-window <win>] [<cursor-num | cursor-name>]
wave cursor add    [-window <win>] [-time <time>] [-name <name>]
wave cursor delete [<cursor-num | cursor-name>]
wave cursor configure [<cursor-num | cursor-name>] [-name <n>] [-time <t>] [-lock]
wave cursor see    [-window <win>] [-at <percent>]
wave cursor time   [-window <win>] [-time <time>] [<cursor-num | cursor-name>]
wave cursor group  [-window <win>] [-name <group-name>] <cursor-name>
wave cursor ungroup [-window <win>] [-name <group-name>] [cursor-name]
```

**Examples:**
```tcl
wave cursor add -name temp -time "500 ps"
wave cursor configure 9 -name POI -lock
wave cursor time -time "400 ns" Tracker
wave cursor group -name "Group 1" "Cursor 1"
```

---

## `wave deleteselected`

Delete (remove from wave window) all currently selected rows.

```tcl
wave deleteselected
```

---

## `wave divider`

Insert a horizontal divider line with an optional label.

```tcl
wave divider [-help] [-color <color>] [-height <n>] [<label>]
```

---

## `wave driver`

Show the source driver for a given row at a given time.

```tcl
wave driver <rowindex> <time>
```

---

## `wave end`

Return the 0-based index of the last row in the wave window.

```tcl
wave end
```

---

## `wave expand`

Expand a collapsed bus or group row.

```tcl
wave expand [-help]
wave expand <integer>              ;# 0-based row index
wave expand [ wave find <name> ]   ;# use find result
```

Returns `1` if expanded, `0` if already expanded or not expandable.

---

## `wave expandall`

Expand every collapsible row.

```tcl
wave expandall
```

---

## `wave export`

Export waveform data to a file.

```tcl
wave export [-help]
            [-format <csv|tabular|vcd>]
            [-file <outfilename>]
            [-starttime <time>] [-endtime <time>]
            [-signals <selected|all>]
            [-radix <Binary|Hexadecimal|Octal|Decimal|String|Mnemonic|Symbolic>]
            [-siglist <filename>]
            [-triggersig <signal name>]
            [-triggercond <posedge|negedge|anyedge|true|false>]
```

Note: `-siglist` and `-signals` are mutually exclusive.

---

## `wave expression`

Create a virtual computed expression signal.

```tcl
wave expression [-help] [-alias <name>] [-group <group>]
                [-insertpoint] [-select] [-expand]
                <expression>
```

---

## `wave filter`

Apply or remove a name-filter on the signal list.

```tcl
wave filter help | -help
wave filter on <pattern>
wave filter off
wave filter settings -pattern <pattern>
```

---

## `wave find`

Find the row index of a signal by name (wraps at end of list).

```tcl
wave find [-help]
wave find <name>              ;# partial name match
wave find -exact <name>       ;# full-path exact match
wave find -exact Group1:Group2
```

**Returns:** 0-based row index, or error if not found.

---

## `wave get`

Get names and/or values of signals.

```tcl
wave get all|selection|<integer> [both|name|value]
wave get <integer> color <pixelrow>
```

---

## `wave grid`

Toggle or clear the time grid overlay.

```tcl
wave grid [-clear] [-help]
```

---

## `wave group`

Create a new signal group or modify an existing one.

```tcl
wave group [-help]
wave group <groupname>
wave group <groupname> -backgroundcolor <#hexcolor|colorname>
wave group <groupname> -header {Header String}
wave group <groupname> -editmode <0|1|2|3>
wave group -collapse <groupname>
wave group -expand   <groupname>
```

Group name hierarchy uses `:` as separator: `{Top:Sub}`.

---

## `wave grouprename`

Rename an existing group.

```tcl
wave grouprename {Current Name} {New Name}
```

---

## `wave index`

Get the index of the selection, insert point, or end.

```tcl
wave index end
wave index insertpoint
wave index selected
```

---

## `wave insertion`

Set the insert point (where next `wave add` will place signals).

```tcl
wave insertion begin
wave insertion end
wave insertion <integer>
```

---

## `wave list`

Return a list of all open wave window names.

```tcl
wave list
```

---

## `wave marker`

Create, navigate, and manage time markers (vertical lines with labels).

```tcl
wave marker [-help]
wave marker add <name> <time> <color> [-lock]
wave marker delete index|name|time <value>
wave marker goto   <index>
wave marker list
wave marker lock   index|name|time <value>
wave marker unlock index|name|time <value>
wave marker view   <index>
```

**Examples:**
```tcl
wave marker add MyMarker 100 Blue
wave marker add {My Orange Marker} 1000 Orange
wave marker list
wave marker goto 1
wave marker delete name MyMarker
```

---

## `wave name`

Get or set the active wave window's display name.

```tcl
wave name                  ;# return current name
wave name [<new_name>]     ;# rename the window
```

---

## `wave optimize`

Optimize display rendering for all or selected signals.

```tcl
wave optimize
wave optimize -selected
```

---

## `wave pane` *(TBD)*

Add, delete, or configure panes within the wave window. Not yet fully implemented.

```tcl
wave pane [-help]
```

---

## `wave positioncursor`

Move the primary or secondary cursor to an absolute time.

```tcl
wave positioncursor primary   <time>
wave positioncursor secondary <time>
```

Time formats: `1000`, `100ns`, `{40 us}`.

---

## `wave print`

Render the current wave view to a file.

```tcl
wave print -file <filename> [-format <pdf|png|svg|...>]
```

---

## `wave radix`

Get or set the display radix for a signal row.

```tcl
wave radix <index>              ;# get current radix
wave radix <index> <radix>      ;# set radix

# Valid radix values:
# Binary, Hexadecimal, Octal, Decimal, String, Mnemonic, Strength, Symbolic
```

---

## `wave redo`

Redo the last undone wave-window edit.

```tcl
wave redo
```

---

## `wave refresh`

Force a full redraw of the wave window.

```tcl
wave refresh
```

---

## `wave remove`

Unload a `.qwave.db` file from Visualizer.

```tcl
wave remove <filename>
```

---

## `wave save`

Save the current wave window layout (signal list, groups, radix, etc.) to a Tcl `.do` file.

```tcl
wave save [-help] <filename>
wave save wave.do
```

---

## `wave see` *(HID)*

Scroll the wave window so that a particular row is visible.

```tcl
wave see <integer>    ;# 0-based row index
```

---

## `wave seetime`

Pan the wave display to center on a particular simulation time.

```tcl
wave seetime <time>
wave seetime <time> -at <percent>   ;# position time at <percent> of window width

# Examples:
wave seetime 1000
wave seetime 1000ns
wave seetime {40 us}
wave seetime -at 20 1000     ;# time 1000, at 20% from left
```

---

## `wave selectall`

Select all rows in the active wave window.

```tcl
wave selectall
```

---

## `wave selection`

Programmatically set or clear the row selection.

```tcl
wave selection                             ;# return selected indexes
wave selection set   <first> [<last>]      ;# select range [first..last]
wave selection clear <first> [<last>]      ;# deselect range
wave selection lset  <index_list>          ;# set selection from list
```

---

## `wave spacer`

Insert a blank spacer row.

```tcl
wave spacer [-help] [-color <color>] [-height <n>] [<label>]
```

---

## `wave t1t2`

Set or get the T1/T2 time range (used in Veloce mode).

```tcl
wave t1t2 get
wave t1t2 set -t1 <t1value> -t2 <t2value>
wave t1t2 set full
```

---

## `wave tags`

Manage wave-file tag mappings (used to prefix signal names when multiple `.qwave.db`
files are loaded simultaneously).

```tcl
wave tags                              ;# return current tag list
wave tags -help
wave tags -mapping                     ;# show current tag→file mapping
wave tags -clear                       ;# clear all mappings
wave tags <tag> [<tag> ...]            ;# define tag names for subsequent wave add
wave tags <newtag>=<currenttag> [...]  ;# create tag alias mappings

# Examples:
wave tags F0 F1 F2
wave tags REF=F0 TEST=F1
```

Signal names can embed the tag as a prefix: `F0.top.dut.clk` or `REF/top/clk`.

---

## `wave undo`

Undo the last wave-window edit command.

```tcl
wave undo
```

---

## `wave update`

Enable or disable the wave window's rendering updates (useful for batching many `wave add` calls).

```tcl
wave update on
wave update off
```

---

## `wave updateall`

Refresh all open wave windows.

```tcl
wave updateall
```

---

## `wave zoom`

Control the zoom level.

```tcl
wave zoom in  [<factor>]
wave zoom out [<factor>]
wave zoom full
wave zoom last
wave zoom range cursors
wave zoom range <time1> <time2>
wave zoom cursor
```

**Shorthand commands (equivalent):**

| Command | Equivalent |
|---------|-----------|
| `wave zoomin [factor]` | `wave zoom in [factor]` |
| `wave zoomout [factor]` | `wave zoom out [factor]` |
| `wave zoomfull` | `wave zoom full` |
| `wave zoomlast` | `wave zoom last` |
| `wave zoomrange [cursors\|t1 t2]` | `wave zoom range ...` |
| `wave zoomcursor` | `wave zoom cursor` |

---

## Complete Command Reference Table

| Command | Description | Flags |
|---------|-------------|-------|
| `wave action` | Execute or modify an action on the window | |
| `wave activate` | Activate a window or report the active one | |
| `wave add` | Add signals to the wave window | |
| `wave annotate` | Add color-range annotations to a signal row | HID |
| `wave assertions` | Navigate assertion failures | HID |
| `wave biometricsearch` | Set/clear Biometric search values | |
| `wave blank` | (no-op) | DEP |
| `wave bookmark` | Manage view bookmarks | |
| `wave cget` | Return a window configuration property | |
| `wave clear` | Remove all rows from the wave window | |
| `wave clearselection` | Deselect all rows | |
| `wave collapse` | Collapse a bus/group row by index | |
| `wave collapseall` | Collapse all expandable rows | |
| `wave comment` | Insert a text comment row | |
| `wave compare` | Highlight differences between two signals | |
| `wave concatenate` | Create a concatenation of selected signals | |
| `wave connect` | Bind a Tcl proc to primary cursor movement | |
| `wave configure` | Query/set window geometry | |
| `wave count` | Count events/edges/duty-cycle for selected signals | |
| `wave cursor` | Create and manage cursors | |
| `wave deleteselected` | Delete selected rows | |
| `wave divider` | Insert a divider row | |
| `wave driver` | Show driver of a row at a time | |
| `wave end` | Return the index of the last row | |
| `wave expand` | Expand a bus/group row by index | |
| `wave expandall` | Expand all collapsible rows | |
| `wave export` | Export waveform data (CSV/tabular/VCD) | |
| `wave expression` | Create a computed expression signal | |
| `wave filter` | Apply/remove a signal-name filter | |
| `wave find` | Find a row index by signal name | |
| `wave get` | Get signal name/value by index | |
| `wave grid` | Show/clear time grid | |
| `wave group` | Create or modify a signal group | |
| `wave grouprename` | Rename a group | |
| `wave index` | Get index of selection/insertpoint/end | |
| `wave insertion` | Set the insert-point row | |
| `wave list` | List all open wave windows | |
| `wave loadfullwave` | Load all wave data (Veloce) | HID |
| `wave marker` | Create/manage time markers | |
| `wave name` | Get or set the window name | |
| `wave optimize` | Optimize wave display rendering | |
| `wave pane` | Add/configure panes | TBD |
| `wave positioncursor` | Move primary/secondary cursor to a time | |
| `wave print` | Print the wave view to a file | |
| `wave radix` | Get/set signal display radix | |
| `wave redo` | Redo the last undone edit | |
| `wave refresh` | Redraw the wave window | |
| `wave remove` | Unload a qwave.db file | |
| `wave save` | Save wave layout to a .do file | |
| `wave see` | Scroll to a row by index | HID |
| `wave seetime` | Pan to a simulation time | |
| `wave selectall` | Select all rows | |
| `wave selection` | Programmatic row selection | |
| `wave spacer` | Insert a blank spacer row | |
| `wave t1t2` | Set/get T1–T2 range (Veloce) | |
| `wave tags` | Manage wave-file tag mappings | |
| `wave undo` | Undo the last edit | |
| `wave update` | Enable/disable rendering updates | |
| `wave updateall` | Refresh all wave windows | |
| `wave zoom` | Control zoom level | |
| `wave zoomcursor` | Zoom in at primary cursor | |
| `wave zoomfull` | Zoom to full simulation time | |
| `wave zoomin` | Zoom in by optional factor | |
| `wave zoomlast` | Return to previous zoom range | |
| `wave zoomout` | Zoom out by optional factor | |
| `wave zoomrange` | Zoom to a specific time range | |
| `right [-rising\|-falling]` | Jump cursor to next transition / rising / falling edge of selected signal | |
| `left [-rising\|-falling]` | Jump cursor to previous transition / rising / falling edge of selected signal | |

---

## Common Patterns for Agentic Use

### Add signals then save layout
```tcl
wave update off
wave add -group "Clock Domain" -radix hexadecimal /tb/dut/clk /tb/dut/rst_n
wave add -group "Data Bus" -radix hexadecimal -recursive /tb/dut/data_bus
wave update on
wave save my_view.do
```

### Navigate to next / previous edge of selected signal

Use `right` / `left` as **standalone** commands (NOT `wave right` / `wave left`).
They find the edge AND move the primary cursor in a single call:
```tcl
right              ;# jump cursor to next transition (any edge)
right -rising      ;# jump cursor to next rising edge
right -falling     ;# jump cursor to next falling edge
left               ;# jump cursor to previous transition (any edge)
left -rising       ;# jump cursor to previous rising edge
left -falling      ;# jump cursor to previous falling edge
```
> ❌ Do NOT use `wave right -falling` — it returns a time value but does not move the cursor.

### Navigate to a time of interest
```tcl
wave zoomrange 1000ns 5000ns
wave positioncursor primary 2500ns
wave seetime 2500ns
```

### Inspect a signal by name
```tcl
set idx [wave find top.dut.data_valid]
wave get $idx both          ;# returns {name value}
wave radix $idx Hexadecimal
```

### Batch export to CSV
```tcl
wave export -format csv -file results.csv \
            -starttime 0 -endtime 10000ns \
            -signals all -radix Hexadecimal
```

### Create a group hierarchy
```tcl
wave group "Top"
wave group {Top:AXI Master}
wave add -group {Top:AXI Master} /tb/axi_m/awvalid /tb/axi_m/awready
wave group {Top:AXI Slave}
wave add -group {Top:AXI Slave}  /tb/axi_s/arvalid /tb/axi_s/arready
```

### Annotate a region of interest
```tcl
set row [wave find top.dut.err_flag]
wave annotate add 5000ns 6000ns -rowindex $row \
    -color Red -text {Error Window} -pattern CrossPattern
```

### Use multiple wave files with tags
```tcl
wave tags REF=F0 DUT=F1
wave add -tag REF /top/clk
wave add -tag DUT /top/clk
wave compare [wave find REF.top.clk] [wave find DUT.top.clk]
```
