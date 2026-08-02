---
name: visualizer-tcl-commands-user
description: >-
  User-facing Tcl command reference for the Visualizer GUI (Questa/ModelSim waveform viewer).
  Comprehensive command set covering VCM framework, window management (vwm::), command introspection (vcm::),
  design scope operations (env), preferences, themes, layouts, and complete base/utility commands.
  Use for scripting, automation, GUI interaction, and design scope/hierarchy operations.
---

# Visualizer Tcl Command Reference

## Quick Navigation

- **Window Management** — `vwm::` commands for dock areas, window lifecycle
- **Command Introspection** — `vcm::` commands to query and manage VCM commands
- **Design Scope** — `Atd::Environment` and related commands for hierarchy/scope management
- **Preferences** — `pref::` namespace for user settings
- **User-Visible Commands** — Global namespace commands (theme, layout, view, etc.)
- **Time Operations** — Time math and simulation control
- **Session Management** — Load/save Visualizer state
- **Actions, Menus, Toolbars** — GUI customization
- **Wave/Waveform** — Signal viewing and manipulation
- **FSM/Schematic** — State machine and schematic viewing
- **Debugging/Profiling** — Trace drivers, cone of influence, performance analysis

## When to Use This Skill

Use this skill for:

- Comprehensive Visualizer Tcl command help and reference
- VCM framework architecture and command structure
- Window management and docking operations
- Design scope and environment (hierarchy) operations — especially `Atd::Environment`
- Building custom GUI extensions with actions, menus, toolbars
- Preferences, themes, and layout customization
- Session and project scripting
- Command introspection with `vcm::` utilities
- Time math and simulation stepping/running commands
- FSM and schematic visualization automation

## Key Namespaces

- **vwm::** — Visualizer Window Manager (dock areas, window state)
- **vcm::** — Visualizer Command Manager (command registry, introspection, meta)
- **pref::** — Preferences system (get/set user settings)
- **Atd::** — Internal commands (many user-facing via other namespaces)
- **Visualizer::** — Visualizer-specific operations (command routing, RPC, state)
- **theme::** — Theme management
- **vxcapi::** — External Client API
- **Report::** — Reporting and logging
- **qa::** — QA automation helpers

## Notes

- This reference includes comprehensive coverage of base utility commands
- Focus on practical usage: design scope operations, window lifecycle, command introspection
- Emphasizes `vwm::` and `vcm::` as critical command families
- Includes `Atd::Environment` for design scope/hierarchy changes — see Design Scope section
- For detailed examples and patterns, see the full command reference
