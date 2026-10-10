#!/usr/bin/env python3
"""
MCP Server for questaBaseWindowService gRPC operations.

Exposes Questa Visualizer window management operations as MCP tools
that can be invoked by AI assistants (e.g., GitHub Copilot, Claude).

Usage:
    # Start with SSE transport (HTTP):
    python3 mcp_server.py --port 50051 --transport sse --mcp-port 8080

    # Start with stdio transport (for VS Code / local integration):
    python3 mcp_server.py --port 50051 --transport stdio

Prerequisites:
    pip install mcp grpcio grpcio-tools

Before first run, generate the Python stubs from the windowproto file:
    python3 -m grpc_tools.protoc \
        -I../../hdlcommon/visproto_shared \
        --python_out=. \
        --grpc_python_out=. \
        ../../hdlcommon/visproto_shared/window_service.proto

Before first run, generate the Python stubs from the wave proto file:
    python3 -m grpc_tools.protoc \
        -I../../hdlcommon/visproto_shared \
        --python_out=. \
        --grpc_python_out=. \
        ../../hdlcommon/visproto_shared/wave_service.proto

Before first run, generate the Python stubs from the design proto file:
python3 -m grpc_tools.protoc \
    -I../../hdlcommon/visproto_shared \
    --python_out=. \
    --grpc_python_out=. \
    ../../hdlcommon/visproto_shared/design_service.proto \
    ../../hdlcommon/visproto_shared/design_service_messages.proto \
    ../../hdlcommon/visproto_shared/design_common.proto
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import AsyncIterator, Literal

import grpc
import json

from . import window_service_pb2 as pb_msg
from . import window_service_pb2_grpc as pb_grpc

from . import wave_service_pb2_grpc as wave_grpc
from . import wave_service_messages_pb2 as wave_pb
from . import wave_common_pb2 as wc

from . import design_service_pb2_grpc as design_grpc
from . import design_service_messages_pb2 as dm
from . import design_common_pb2 as dc

from . import di_service_pb2 as di_pb
from . import di_service_pb2_grpc as di_grpc
from . import di_service_messages_pb2 as di_msgs
from . import drv_rcv_messages_pb2 as drv_rcv
from . import version_common_pb2 as ver_pb

from mcp.server.fastmcp import FastMCP

# Logs go to stderr so they never interleave with the stdio MCP protocol stream.
logger = logging.getLogger("mcp_server")


@dataclass
class GrpcConnection:
    """Holds the gRPC channel and stub for the window service."""

    channel: grpc.Channel
    wave_channel: grpc.Channel
    stub: pb_grpc.questaBaseWindowServiceStub
    wave_stub: wave_grpc.questaWaveServiceStub
    design_stub: design_grpc.questaDesignServiceStub
    di_stub: di_grpc.questaDIServiceStub


# Global connection; set during lifespan.
_conn: GrpcConnection | None = None


@dataclass
class ServiceAvailability:
    """Records which gRPC services responded at startup."""

    window: bool = False
    wave: bool = False
    design: bool = False
    di: bool = False

    def report(self) -> None:
        """Log a startup availability report."""
        # Use ANSI colors only when stderr is a real terminal.
        use_color = sys.stderr.isatty()
        GREEN = "\033[32m" if use_color else ""
        RED   = "\033[31m" if use_color else ""
        BLUE  = "\033[34m" if use_color else ""
        RESET = "\033[0m"  if use_color else ""

        rows = [
            ("Window service  (window_service)", self.window),
            ("Wave service    (wave_service)",   self.wave),
            ("Design service  (design_service)", self.design),
            ("DI service      (di_service)",     self.di),
        ]
        logger.info("Service availability:")
        for name, ok in rows:
            if ok:
                status = f"{GREEN}UP  \u2713{RESET}"
            else:
                status = f"{RED}DOWN \u2717  (tools NOT registered){RESET}"
            logger.info("  %s%s%s: %s", BLUE, name, RESET, status)


def _probe_service(stub, request_type, timeout: float = 2.0) -> bool:
    """Call GetVersion on *stub* and return True if the service responds."""
    try:
        stub.GetVersion(request_type(), timeout=timeout)
        return True
    except grpc.RpcError:
        return False


def _make_request(window_type: str, window_id: int) -> pb_msg.WindowActionRequest:
    return pb_msg.WindowActionRequest(
        target=pb_msg.WindowId(window_type=window_type, window_id=window_id)
    )


def _run_window_command(action: str, command: int, window_type: str, window_id: int) -> str:
    logger.info("Tool called: %s(window_type='%s', window_id=%s)", action, window_type, window_id)
    reply = _conn.stub.ApplyWindowCommand(
        pb_msg.WindowCommandRequest(
            target=pb_msg.WindowId(window_type=window_type, window_id=window_id),
            command=command,
        )
    )
    if reply.success:
        logger.info("%s succeeded", action)
    else:
        logger.error("%s failed: %s", action, reply.error)
    return _format_action_reply(reply)


def _format_action_reply(reply: pb_msg.WindowActionReply) -> str:
    if reply.success:
        return "OK"
    return f"Failed: {reply.error}"


def _format_state_reply(reply: pb_msg.WindowStateReply) -> str:
    lines = [
        f"target    : type='{reply.target.window_type}', id={reply.target.window_id}",
        f"is_open   : {reply.is_open}",
        f"is_docked : {reply.is_docked}",
        f"is_visible: {reply.is_visible}",
        f"position  : ({reply.x}, {reply.y})",
        f"size      : {reply.width} x {reply.height}",
        f"title     : '{reply.title}'",
    ]
    return "\n".join(lines)


def _enum_name(enum_wrapper, value) -> str:
    """Return the symbolic name for *value*, falling back to the raw number.

    Protobuf raises ValueError for values that are not in the enum, which can
    happen when the service is newer than these generated stubs.
    """
    try:
        return enum_wrapper.Name(value)
    except (ValueError, KeyError):
        return f"<{value}>"


def _pb_json_default(obj):
    """json.dumps fallback for values that are not natively serializable.

    Protobuf messages (e.g. Timepoint) and repeated-field containers are not
    JSON types, so convert them instead of letting json.dumps raise TypeError.
    """
    if hasattr(obj, "DESCRIPTOR") and hasattr(obj, "ListFields"):
        return {f.name: v for f, v in obj.ListFields()}
    if isinstance(obj, (bytes, bytearray)):
        return bytes(obj).decode("utf-8", "replace")
    try:
        return list(obj)
    except TypeError:
        return str(obj)


# ---------------------------------------------------------------------------
# MCP Server
# ---------------------------------------------------------------------------

mcp: FastMCP | None = None

# Common window types for quick reference in tool descriptions.
_COMMON_WINDOWS = (
    "wave, source, structure, transcript, variables, locals, watch, "
    "memory, assertions, breakpoints, files, output, schematic, "
    "library, stack, search, coveragesummary"
)

# Full list of known Visualizer window type names.
WINDOW_TYPES = [
    "activity_plot", "analoglist", "appoutputwindow", "apptraywindow",
    "assertions", "atv", "basicfsm", "basicschematic", "blkdiagschematic",
    "breakpoints", "classes", "instances", "classschematic", "classtrack",
    "combolooptab", "composition", "constconetab", "contextlist",
    "constraintdebug", "copilotfusewindow", "coverageassertions",
    "coveragecovergroup", "coveragedetails", "coveragedirectives",
    "coverageexclusionslist", "coveragefsm", "coveragefsmlist",
    "coverageheatmap", "coverageobjectstoggle", "ccaview",
    "coveragependingexclusion", "coveragepowerawarecheck",
    "coveragepowerstate", "coveragesummary", "coveragetestplantracker",
    "crdcomparereport", "deadlogictab", "deadfloptab", "eventorder",
    "errorwindow", "documentation", "drvrecadv", "structure", "duview",
    "expression", "falconprofileranalysis", "falconprofilerdashboard",
    "falconprofilerdataset", "falconprofilerrefinements",
    "falconprofilerglobalsearch", "falconprofilersessions",
    "falconprofilertimeline", "files", "filesearch", "flownavigator",
    "formalfsm", "fsmview", "fusaalarmlist", "fusafailuremodeslibrary",
    "fusafaultcampaign", "fusafaultlist", "fusafmeda",
    "fusaobservationlist", "fusaproperties", "fusaresources",
    "fusasafetymechanismslibrary", "fusasafetymechanismsmap",
    "fusaflopsfile", "fusasafetymetrics", "fusasetup",
    "fusasimdebugfaultlist", "fusasimgrading", "generallist",
    "library", "locals", "longpathtab", "rtl", "medtreemap",
    "memaddrprofile", "memusage", "memory", "msgviewer", "msnet",
    "sdcmcplist", "sdcmcpviolations", "netaliasestab",
    "netlistvariables", "netlisthierarchy", "csv", "output",
    "pathbrowser", "pacrossing", "padomain", "palib", "pasim",
    "pastates", "pasupplynetwork", "profileranked", "profilecalltree",
    "profilestructural", "profiledesignunit", "profiletimeline",
    "profiledashboard", "stdproperty", "protocolfsm", "pssproject",
    "pssmodelviewer", "pssscenariobuilder", "referenceviewer",
    "regviewer", "releasehighlights", "search", "sequence",
    "signalclipboard", "source", "stack", "suspectedproblemscopes",
    "threads", "tracexlist", "transproperty", "streams", "stripeview",
    "transcript", "treemap", "uvmcone", "uvmconfig", "uvmfactory",
    "uvmregister", "uvmschematic", "testbench", "variables",
    "velocememory", "verificationleasttestcoverage",
    "verificationmosttestcoverage", "verificationzerotestcoverage",
    "verificationnonzerotestcoverage", "verificationtestscoverage",
    "cone", "conntracer", "schematic", "timecone", "watch",
    "wavecmpresults", "wave", "web", "windowsfileassoc", "xdebug",
]


# ---------------------------------------------------------------------------
# Tool / resource functions (plain functions, registered in _register_tools)
# ---------------------------------------------------------------------------

def _list_window_types() -> str:
    """List all known Questa Visualizer window type names that can be used with the window management tools."""
    logger.info("list_window_types succeeded: %d types returned", len(WINDOW_TYPES))
    return "\n".join(sorted(WINDOW_TYPES))


_WINDOW_COMMANDS = {
    "minimize": pb_msg.WindowCommand.WINDOW_COMMAND_MINIMIZE,
    "maximize": pb_msg.WindowCommand.WINDOW_COMMAND_MAXIMIZE,
    "restore": pb_msg.WindowCommand.WINDOW_COMMAND_RESTORE,
    "close": pb_msg.WindowCommand.WINDOW_COMMAND_CLOSE,
    "raise": pb_msg.WindowCommand.WINDOW_COMMAND_RAISE,
    "dock": pb_msg.WindowCommand.WINDOW_COMMAND_DOCK,
    "undock": pb_msg.WindowCommand.WINDOW_COMMAND_UNDOCK,
    "toggle_expand": pb_msg.WindowCommand.WINDOW_COMMAND_TOGGLE_EXPAND,
    "collapse": pb_msg.WindowCommand.WINDOW_COMMAND_COLLAPSE,
}


def _apply_window_command(
    command: Literal[
        "minimize",
        "maximize",
        "restore",
        "close",
        "raise",
        "dock",
        "undock",
        "toggle_expand",
        "collapse",
    ],
    window_type: str = "wave",
    window_id: int = 0,
) -> str:
    """Apply one command to a Visualizer window.

    command:
      minimize: if docked, collapse the dock area; if floating, minimize to the taskbar.
      maximize: if docked, expand to fill the main area; if floating, maximize the window.
      restore: restore from minimized or maximized to normal size.
      close: close (deactivate) the window.
      raise: bring the window to the front and give it focus.
      dock: dock a floating window back into the main window.
      undock: undock a docked window so it floats.
      toggle_expand: expand to fill the main area, or restore if already expanded.
      collapse: collapse all windows in the same dock area. Only works for docked windows.

    Common window_type values: wave, source, structure, transcript, variables, locals, watch, memory, assertions, breakpoints, files, output, schematic, library, stack, search, coveragesummary.
    Use the questa://window-types resource for the full list."""
    proto_command = _WINDOW_COMMANDS.get(command)
    if proto_command is None:
        allowed = ", ".join(_WINDOW_COMMANDS)
        return f"Failed: unsupported window command '{command}'. Expected one of: {allowed}"
    return _run_window_command(command, proto_command, window_type, window_id)


def _get_state(window_type: str = "wave", window_id: int = 0) -> str:
    """Get the current state of a Visualizer window (open, docked, visible, position, size, title).

    Common window_type values: wave, source, structure, transcript, variables, locals, watch, memory, assertions, breakpoints, files, output, schematic, library, stack, search, coveragesummary.
    Use the questa://window-types resource for the full list."""
    logger.info("Tool called: get_state(window_type='%s', window_id=%s)", window_type, window_id)
    reply = _conn.stub.GetState(_make_request(window_type, window_id))
    logger.info("get_state succeeded")
    return _format_state_reply(reply)

def _execute_tcl(command: str = "") -> str:
    """Execute a Tcl command in Visualizer and return its output.

    Note: The Visualizer must have an active application context (a design loaded)
    before TCL commands can execute. Error "Application context not set in service"
    means the Visualizer is running but no design is loaded."""
    logger.info("Tool called: execute_tcl")
    logger.info("TCL Command: %s", command)
    try:
        reply = _conn.stub.TclCommand(pb_msg.ExecuteTclRequest(command=command))
        if reply.ok:
            result = reply.output if reply.output else "OK"
            logger.info("execute_tcl succeeded: %s", result[:200])
            return result
        logger.warning("execute_tcl failed (reply.ok=False): %s", reply.output)
        return f"Failed: {reply.output}"
    except grpc.RpcError as e:
        code = e.code()
        details = e.details()
        logger.error("execute_tcl gRPC error: code=%s, details=%s", code, details)
        return f"gRPC Error [{code}]: {details}"


##################### wave tools #####################

# ---------------------------------------------------------------------------
# Wave service helpers
# ---------------------------------------------------------------------------

def _fmt_status(status) -> str:
    name = wc.StatusCode.Name(status.code)
    return f"{name}: {status.message}" if status.message else name


def _ok(status) -> bool:
    return status.code == wc.STATUS_SUCCESS


# ---------------------------------------------------------------------------
# Wave service tools
# ---------------------------------------------------------------------------

def _load_waveform(filename: str) -> str:
    """Load a waveform file into Visualizer and make it the current waveform.

    Returns the tag assigned to the loaded waveform, which is used to identify
    it in the other wave tools."""
    logger.info("Tool called: load_waveform(filename='%s')", filename)
    reply = _conn.wave_stub.LoadWaveform(wave_pb.LoadWaveformRequest(filename=filename))
    if not _ok(reply.status):
        logger.error("load_waveform failed: %s", _fmt_status(reply.status))
        return f"Failed: {_fmt_status(reply.status)}"
    logger.info("load_waveform succeeded: tag='%s'", reply.tag.tag)
    return f"Loaded '{filename}' as tag '{reply.tag.tag}'"


def _unload_waveform(tag: str = "", filename: str = "") -> str:
    """Unload a loaded waveform. Specify exactly one of tag or filename.
    Fails if neither is given or if only one waveform is loaded."""
    logger.info("Tool called: unload_waveform(tag='%s', filename='%s')", tag, filename)
    req = wave_pb.UnloadWaveformRequest()
    if tag:
        req.tag = tag
    elif filename:
        req.filename = filename
    else:
        return "Failed: specify either a tag or a filename"
    reply = _conn.wave_stub.UnloadWaveform(req)
    if _ok(reply.status):
        logger.info("unload_waveform succeeded")
        return "OK"
    logger.error("unload_waveform failed: %s", _fmt_status(reply.status))
    return f"Failed: {_fmt_status(reply.status)}"


def _get_loaded_waveforms() -> str:
    """List all currently loaded waveforms with their tags and filenames."""
    logger.info("Tool called: get_loaded_waveforms()")
    reply = _conn.wave_stub.GetLoadedWaveforms(wave_pb.GetLoadedWaveformsRequest())
    if not _ok(reply.status):
        logger.error("get_loaded_waveforms failed: %s", _fmt_status(reply.status))
        return f"Failed: {_fmt_status(reply.status)}"
    logger.info("get_loaded_waveforms succeeded: %d waveforms returned", len(reply.waveforms))
    if not reply.waveforms:
        return "No waveforms loaded."
    return "\n".join(f"{w.tag.tag}: {w.filename}" for w in reply.waveforms)


def _get_time_range(tag: str, preferred_time_unit: str = "TIME_UNIT_UNSPECIFIED") -> str:
    """Get the start and end time of a loaded waveform.

    tag: the waveform tag returned by load_waveform / get_loaded_waveforms.
    preferred_time_unit: one of TIME_UNIT_UNSPECIFIED, TIME_UNIT_S, TIME_UNIT_MS,
    TIME_UNIT_US, TIME_UNIT_NS, TIME_UNIT_PS, TIME_UNIT_FS, TIME_UNIT_AS."""
    logger.info("Tool called: get_time_range(tag='%s', preferred_time_unit='%s')", tag, preferred_time_unit)
    req = wave_pb.GetTimeRangeRequest(
        tag=wc.WaveformTag(tag=tag),
        preferred_time_unit=wc.timeUnit.Value(preferred_time_unit),
    )
    reply = _conn.wave_stub.GetTimeRange(req)
    if not _ok(reply.status):
        logger.error("get_time_range failed: %s", _fmt_status(reply.status))
        return f"Failed: {_fmt_status(reply.status)}"
    logger.info("get_time_range succeeded")
    unit = wc.timeUnit.Name(reply.time_unit)
    return (
        f"from : {reply.timespan.from_time}\n"
        f"to   : {reply.timespan.to_time}\n"
        f"unit : {unit}"
    )


def _get_wave_values(
    tag: str,
    signals: list[str],
    radix: str = "RADIX_BIN",
    from_time: float | None = None,
    to_time: float | None = None,
    preferred_time_unit: str = "TIME_UNIT_UNSPECIFIED",
) -> str:
    """Get value changes for one or more signals, optionally within a time range.

    tag: the waveform tag.
    signals: list of full signal path names.
    radix: e.g. RADIX_BIN, RADIX_HEX, RADIX_DEC, RADIX_OCT, RADIX_SIGNED_DEC (see wave_common.proto).
    from_time/to_time: both must be given to restrict the range; otherwise the full range is used."""
    logger.info("Tool called: get_wave_values(tag='%s', signals=%s, radix='%s', from_time=%s, to_time=%s)", tag, signals, radix, from_time, to_time)
    req = wave_pb.GetWaveValuesRangeRequest(
        tag=wc.WaveformTag(tag=tag),
        signal_list=wc.SignalNameList(names=signals),
        radix=wc.RadixType.Value(radix),
        preferred_time_unit=wc.timeUnit.Value(preferred_time_unit),
    )
    if from_time is not None and to_time is not None:
        req.timespan.from_time = from_time
        req.timespan.to_time = to_time
    reply = _conn.wave_stub.GetWaveValuesRange(req)
    if not _ok(reply.status):
        logger.error("get_wave_values failed: %s", _fmt_status(reply.status))
        return f"Failed: {_fmt_status(reply.status)}"
    logger.info("get_wave_values succeeded: %d signals returned", len(reply.entries))
    unit = wc.timeUnit.Name(reply.time_unit)
    radix_name = wc.RadixType.Name(reply.radix)
    lines = [f"time_unit={unit}  radix={radix_name}"]
    for entry in reply.entries:
        lines.append(f"\n{entry.signal_name}:")
        for chg in entry.changes:
            lines.append(f"  {chg.time}: {chg.value}")
    return "\n".join(lines)


def _get_wave_statistics(
    tag: str,
    signals: list[str],
    preferred_time_unit: str = "TIME_UNIT_UNSPECIFIED",
) -> str:
    """Get statistics (first/last activity time and toggle count) for signals."""
    logger.info("Tool called: get_wave_statistics(tag='%s', signals=%s)", tag, signals)
    req = wave_pb.GetWaveStatisticsRequest(
        tag=wc.WaveformTag(tag=tag),
        signal_list=wc.SignalNameList(names=signals),
        preferred_time_unit=wc.timeUnit.Value(preferred_time_unit),
    )
    reply = _conn.wave_stub.GetWaveStatistics(req)
    if not _ok(reply.status):
        logger.error("get_wave_statistics failed: %s", _fmt_status(reply.status))
        return f"Failed: {_fmt_status(reply.status)}"
    logger.info("get_wave_statistics succeeded: %d signals returned", len(reply.statistics))
    unit = wc.timeUnit.Name(reply.time_unit)
    lines = [f"time_unit={unit}"]
    for s in reply.statistics:
        lines.append(
            f"{s.signal_name}: first={s.first_activity} "
            f"last={s.last_activity} toggles={s.toggle_count}"
        )
    return "\n".join(lines)


def _do_wave_compare(
    signal1: str,
    signal2: str,
    tag1: str = "",
    tag2: str = "",
    from_time: float | None = None,
    to_time: float | None = None,
    preferred_time_unit: str = "TIME_UNIT_UNSPECIFIED",
) -> str:
    """Compare two signals and return the times where their values differ.

    signal1/signal2: full signal path names.
    tag1/tag2: optional waveform tags (for comparing across two loaded waveforms).
    from_time/to_time: both must be given to restrict the comparison range."""
    logger.info("Tool called: do_wave_compare(signal1='%s', signal2='%s', tag1='%s', tag2='%s')", signal1, signal2, tag1, tag2)
    s1 = wc.WaveCompareSignal(signal=wc.SignalName(SignalName=signal1))
    if tag1:
        s1.tag.tag = tag1
    s2 = wc.WaveCompareSignal(signal=wc.SignalName(SignalName=signal2))
    if tag2:
        s2.tag.tag = tag2
    req = wave_pb.DoWaveCompareRequest(
        signal1=s1,
        signal2=s2,
        preferred_time_unit=wc.timeUnit.Value(preferred_time_unit),
    )
    if from_time is not None and to_time is not None:
        req.timespan.from_time = from_time
        req.timespan.to_time = to_time
    reply = _conn.wave_stub.DoWaveCompare(req)
    if not _ok(reply.status):
        logger.error("do_wave_compare failed: %s", _fmt_status(reply.status))
        return f"Failed: {_fmt_status(reply.status)}"
    unit = wc.timeUnit.Name(reply.time_unit)
    if not reply.wavediff:
        logger.info("do_wave_compare succeeded: no differences")
        return f"No differences (time_unit={unit})."
    logger.info("do_wave_compare succeeded: %d differences returned", len(reply.wavediff))
    lines = [f"time_unit={unit}"]
    for d in reply.wavediff:
        lines.append(f"  {d.time}: {d.value1} vs {d.value2}")
    return "\n".join(lines)

##################### design tools #####################

# ---------------------------------------------------------------------------
# Design service helpers
# ---------------------------------------------------------------------------

def _design_error(resp) -> str | None:
    """Return a formatted error string if the response carries an error, else None."""
    if resp.HasField("error_msg") and resp.error_msg.message:
        etype = dc.ErrorType.Name(resp.error_msg.error_type)
        return f"{etype}: {resp.error_msg.message}"
    return None


def _make_module_id(module_id: int | None, scope_name: str) -> dc.ModuleId:
    """Build a ModuleId oneof from either a numeric id or a full scope path."""
    mid = dc.ModuleId()
    if scope_name:
        mid.scope_name = scope_name
    elif module_id is not None:
        mid.module_id = module_id
    return mid


def _make_range(start_idx: int | None, max_cnt: int | None) -> dc.Range | None:
    if start_idx is None and max_cnt is None:
        return None
    rng = dc.Range()
    if start_idx is not None:
        rng.start_idx = start_idx
    if max_cnt is not None:
        rng.max_cnt = max_cnt
    return rng


def _make_variable_filter(types, directions, name_filter, limit) -> "dm.VariableFilter | None":
    if not types and not directions and not name_filter and not limit:
        return None
    vf = dm.VariableFilter()
    for t in types or []:
        vf.types.append(dm.VariableType.Value(t))
    for d in directions or []:
        vf.directions.append(dm.VariableDirection.Value(d))
    if name_filter:
        vf.name_filter = name_filter
    if limit:
        vf.data_range.max_cnt = limit
    return vf


def _fmt_file_name(fn) -> str:
    which = fn.WhichOneof("file_selector")
    if which == "file_name":
        return fn.file_name
    if which == "file_id":
        return f"file_id={fn.file_id}"
    return "<unknown>"


def _fmt_src_location(src) -> str:
    return f"{_fmt_file_name(src.file_name)}:{src.start_line}-{src.end_line}"


def _fmt_module_id(mid) -> str:
    which = mid.WhichOneof("module_selector")
    if which == "module_id":
        return f"module_id={mid.module_id}"
    if which == "scope_name":
        return mid.scope_name
    return "<unknown>"


def _fmt_module_info(m) -> str:
    parts = [f"name='{m.name}'", f"id={m.module_id}"]
    if m.has_scope_dependent_child_mod:
        parts.append("scope_dependent_children")
    parts.append(f"kind={_enum_name(dc.ModuleType, m.mod_pkg_info)}")
    parts.append(f"lang={_enum_name(dc.LangType, m.lang_type)}")
    parts.append(f"children={m.num_child_inst}")
    return "  ".join(parts)


def _fmt_variable_info(v) -> str:
    line = (f"{v.name}  type={dm.VariableType.Name(v.var_type)}  "
            f"dir={dm.VariableDirection.Name(v.direction)}")
    if v.full_name:
        line += f"  ({v.full_name})"
    return line


def _fmt_dimension(dim) -> str:
    def rngs(items):
        return "".join(f"[{d.msb}:{d.lsb}]" for d in items) or "[]"
    return f"packed{rngs(dim.packed)} unpacked{rngs(dim.unpacked)}"


# ---------------------------------------------------------------------------
# Design service tools
# ---------------------------------------------------------------------------

def _get_top_modules(
    module_types: list[str] | None = None,
    start_idx: int | None = None,
    max_cnt: int | None = None,
) -> str:
    """List the top-level modules in the design.

    module_types: optional list of ModuleType names to filter by
    (e.g. MOD_TOP, MOD_CELL, MOD_PACKAGE, MOD_SV_INTERFACE).
    start_idx/max_cnt: optional pagination."""
    logger.info("Tool called: get_top_modules(module_types=%s, start_idx=%s, max_cnt=%s)", module_types, start_idx, max_cnt)
    req = dm.GetTopModulesReq()
    for t in module_types or []:
        req.filter.mod_filter.append(dc.ModuleType.Value(t))
    rng = _make_range(start_idx, max_cnt)
    if rng is not None:
        req.data_range.CopyFrom(rng)
    reply = _conn.design_stub.GetTopModules(req)
    err = _design_error(reply)
    if err:
        logger.error("get_top_modules failed: %s", err)
        return f"Failed: {err}"
    logger.info("get_top_modules succeeded: %d modules returned", len(reply.top_module_name))
    if not reply.top_module_name:
        return "No top modules found."
    lines = [_fmt_module_info(m) for m in reply.top_module_name]
    if reply.truncated:
        lines.append("... (more data available; use pagination)")
    return "\n".join(lines)


def _get_child_inst(
    module_id: int | None = None,
    scope_name: str = "",
    full_scope_name: str = "",
    start_idx: int | None = None,
    max_cnt: int | None = None,
) -> str:
    """List the child instances of a module.

    Identify the module by module_id or scope_name (full hierarchical path).
    full_scope_name: needed when the module is multi-instantiated.
    start_idx/max_cnt: optional pagination."""
    logger.info("Tool called: get_child_inst(module_id=%s, scope_name='%s', full_scope_name='%s', start_idx=%s, max_cnt=%s)", module_id, scope_name, full_scope_name, start_idx, max_cnt)
    req = dm.GetChildInstReq(module_id=_make_module_id(module_id, scope_name))
    if full_scope_name:
        req.full_scope_name = full_scope_name
    rng = _make_range(start_idx, max_cnt)
    if rng is not None:
        req.data_range.CopyFrom(rng)
    reply = _conn.design_stub.GetChildInst(req)
    err = _design_error(reply)
    if err:
        logger.error("get_child_inst failed: %s", err)
        return f"Failed: {err}"
    logger.info("get_child_inst succeeded: %d child instances returned", len(reply.child_instances))
    if not reply.child_instances:
        return "No child instances."
    lines = [f"{c.name}  (module_id={c.module_id})" for c in reply.child_instances]
    if reply.truncated:
        lines.append("... (more data available; use pagination)")
    return "\n".join(lines)


def _get_du_instances(
    module_id: int | None = None,
    scope_name: str = "",
    start_idx: int | None = None,
    max_cnt: int | None = None,
) -> str:
    """List all full hierarchical instance paths of a given module (design unit)."""
    logger.info("Tool called: get_du_instances(module_id=%s, scope_name='%s', start_idx=%s, max_cnt=%s)", module_id, scope_name, start_idx, max_cnt)
    req = dm.GetDUInstancesReq(module_id=_make_module_id(module_id, scope_name))
    rng = _make_range(start_idx, max_cnt)
    if rng is not None:
        req.data_range.CopyFrom(rng)
    reply = _conn.design_stub.GetDUInstances(req)
    err = _design_error(reply)
    if err:
        logger.error("get_du_instances failed: %s", err)
        return f"Failed: {err}"
    logger.info("get_du_instances succeeded: %d instances returned", len(reply.scope_name))
    if not reply.scope_name:
        return "No instances found."
    lines = list(reply.scope_name)
    if reply.truncated:
        lines.append("... (more data available; use pagination)")
    return "\n".join(lines)


def _get_module_info(
    module_id: int | None = None,
    scope_name: str = "",
    module_load: bool = False,
) -> str:
    """Get detailed information about a module.

    module_load=True forces the module to be loaded (expensive) so source info is populated."""
    logger.info("Tool called: get_module_info(module_id=%s, scope_name='%s', module_load=%s)", module_id, scope_name, module_load)
    req = dm.GetModuleInfoReq(
        module_id=_make_module_id(module_id, scope_name),
        module_load=module_load,
    )
    reply = _conn.design_stub.GetModuleInfo(req)
    err = _design_error(reply)
    if err:
        logger.error("get_module_info failed: %s", err)
        return f"Failed: {err}"
    logger.info("get_module_info succeeded: 1 module returned")
    m = reply.module_info
    lines = [
        f"name         : {m.name}",
        f"module_id    : {m.module_id}",
        f"module_kind  : {_enum_name(dc.ModuleType, m.mod_pkg_info)}",
        f"lang_type    : {_enum_name(dc.LangType, m.lang_type)}",
        f"num_children : {m.num_child_inst}",
        f"exist_children: {m.exist_children}",
        f"scope_dependent_children: {m.has_scope_dependent_child_mod}",
    ]
    if m.flps_partition_name:
        lines.append(f"flps_partition: {m.flps_partition_name}")
    if m.HasField("src_info"):
        lines.append(f"src          : {_fmt_src_location(m.src_info)}")
    return "\n".join(lines)


def _get_modules() -> str:
    """List all module ids in the design."""
    logger.info("Tool called: get_modules()")
    reply = _conn.design_stub.GetModules(dm.GetModulesRequest())
    err = _design_error(reply)
    if err:
        logger.error("get_modules failed: %s", err)
        return f"Failed: {err}"
    logger.info("get_modules succeeded: %d modules returned", len(reply.module_ids))
    if not reply.module_ids:
        return "No modules found."
    return "\n".join(_fmt_module_id(mid) for mid in reply.module_ids)


def _get_variables(
    scope_path: str,
    types: list[str] | None = None,
    directions: list[str] | None = None,
    name_regex: str = "",
    limit: int = 0,
    traverse_subblock: bool = False,
) -> str:
    """List the variables (signals/regs/ports/params/...) declared in a scope.

    scope_path: full hierarchical scope path.
    types: optional VariableType names (e.g. VARIABLE_TYPE_SIGNAL, VARIABLE_TYPE_PORT).
    directions: optional VariableDirection names (e.g. VARIABLE_DIRECTION_INPUT).
    name_regex: optional regex to filter names.
    limit: max results (0 = no limit).
    traverse_subblock: if true, traverse child scopes/subblocks."""
    logger.info("Tool called: get_variables(scope_path='%s', types=%s, directions=%s, name_regex='%s', limit=%s, traverse_subblock=%s)", scope_path, types, directions, name_regex, limit, traverse_subblock)
    req = dm.GetVariablesRequest(scope_path=scope_path, traverse_subblock=traverse_subblock)
    vf = _make_variable_filter(types, directions, name_regex, limit)
    if vf is not None:
        req.filter.CopyFrom(vf)

    reply = _conn.design_stub.GetVariables(req)
    err = _design_error(reply)
    if err:
        logger.error("get_variables failed: %s", err)
        return f"Failed: {err}"
    logger.info("get_variables succeeded: %d variables returned", len(reply.variables))
    if not reply.variables:
        return "No variables found."
    lines = [_fmt_variable_info(v) for v in reply.variables]
    if reply.truncated:
        lines.append("... (more data available; use pagination)")
    return "\n".join(lines)


def _find_signal_by_name(
    signal_name: str = "",
    scope_path: str = "",
    recursive: bool = False,
    lang_type: str = "",
    types: list[str] | None = None,
    directions: list[str] | None = None,
    name_regex: str = "",
    limit: int = 0,
    case_sensitive: bool = False,
) -> str:
    """Find signals/variables by name pattern (exact, wildcard */?, or full path).

    signal_name: name pattern to search for.
    scope_path: scope to resolve relative names in / search within.
    recursive: descend into child instances.
    lang_type: language type filter (e.g. LANG_SV, LANG_VHDL); empty means all languages.
    types: optional VariableType names (e.g. VARIABLE_TYPE_SIGNAL).
    directions: optional VariableDirection names (e.g. VARIABLE_DIRECTION_INPUT).
    name_regex: optional regex to filter names.
    limit: max results (0 = no limit).
    case_sensitive: if true, regex matching is case-sensitive."""
    logger.info("Tool called: find_signal_by_name(signal_name='%s', scope_path='%s', recursive=%s, lang_type='%s', case_sensitive=%s)", signal_name, scope_path, recursive, lang_type, case_sensitive)
    req = dm.FindSignalByNameRequest(recursive=recursive, case_sensitive=case_sensitive)
    if scope_path:
        req.scope_path = scope_path
    if lang_type:
        req.lang_type = dc.LangType.Value(lang_type)
    # Signal name pattern goes into the filter's name_filter field
    vf = _make_variable_filter(types, directions, signal_name or name_regex, limit)
    if vf is not None:
        req.filter.CopyFrom(vf)
    reply = _conn.design_stub.FindSignalByName(req)
    err = _design_error(reply)
    if err:
        logger.error("find_signal_by_name failed: %s", err)
        return f"Failed: {err}"
    logger.info("find_signal_by_name succeeded: %d matches returned", len(reply.items))
    if not reply.items:
        return "No matches."
    lines = [_fmt_variable_info(v) for v in reply.items]
    if reply.truncated:
        lines.append("... (more data available; use pagination)")
    return "\n".join(lines)


def _get_variable_property(full_name: str) -> str:
    """Get detailed properties of a single variable by its full hierarchical name."""
    logger.info("Tool called: get_variable_property(full_name='%s')", full_name)
    reply = _conn.design_stub.GetVariableProperty(
        dm.GetVariablePropertyRequest(full_name=full_name)
    )
    err = _design_error(reply)
    if err:
        logger.error("get_variable_property failed: %s", err)
        return f"Failed: {err}"
    if not reply.HasField("property"):
        logger.info("get_variable_property succeeded: variable not found")
        return "Variable not found."
    logger.info("get_variable_property succeeded: 1 property returned")
    p = reply.property
    # Identity fields live on the nested VariableInfo, not on VariableProperty.
    v = p.var_info
    lines = [
        f"name       : {v.name}",
        f"full_name  : {v.full_name}",
        f"var_type   : {_enum_name(dm.VariableType, v.var_type)}",
        f"direction  : {_enum_name(dm.VariableDirection, v.direction)}",
        f"kind       : {_enum_name(dm.VariableKind, v.kind)}",
    ]
    if v.display_name:
        lines.append(f"display    : {v.display_name}")
    if p.scope_name:
        lines.append(f"scope_name : {p.scope_name}")
    lines.append(f"type_name  : {p.type_name}")
    lines.append(f"expandable : {p.is_expandable}")
    if p.HasField("dimension"):
        lines.append(f"dimension  : {_fmt_dimension(p.dimension)}")
    if p.HasField("src_info"):
        lines.append(f"src        : {_fmt_src_location(p.src_info)}")
    return "\n".join(lines)


def _get_instance_src_info(scope_name: str) -> str:
    """Get the source-file location of a design instance by its full hierarchical name."""
    logger.info("Tool called: get_instance_src_info(scope_name='%s')", scope_name)
    reply = _conn.design_stub.GetInstanceSrcInfo(
        dm.GetInstanceSrcInfoRequest(scope_name=scope_name)
    )
    err = _design_error(reply)
    if err:
        logger.error("get_instance_src_info failed: %s", err)
        return f"Failed: {err}"
    if not reply.HasField("src_info"):
        logger.info("get_instance_src_info succeeded: instance not found")
        return "Instance not found."
    logger.info("get_instance_src_info succeeded: 1 result returned")
    return _fmt_src_location(reply.src_info)


def _get_signal_expansion(
    full_signal_name: str,
    start_idx: int | None = None,
    max_cnt: int | None = None,
) -> str:
    """Expand a signal into its child items (struct members, array elements, bit-slices).

    full_signal_name: full hierarchical path (e.g. 'sim:/top/dut/my_struct' or '.../bus[7:0]').
    start_idx/max_cnt: pagination — always supply for large vectors/memories."""
    logger.info("Tool called: get_signal_expansion(full_signal_name='%s', start_idx=%s, max_cnt=%s)", full_signal_name, start_idx, max_cnt)
    req = dm.GetSignalExpansionRequest(full_signal_name=full_signal_name)
    rng = _make_range(start_idx, max_cnt)
    if rng is not None:
        req.data_range.CopyFrom(rng)
    reply = _conn.design_stub.GetSignalExpansion(req)
    err = _design_error(reply)
    if err:
        logger.error("get_signal_expansion failed: %s", err)
        return f"Failed: {err}"
    if not reply.is_expandable:
        logger.info("get_signal_expansion succeeded: signal is not expandable")
        return "Signal is not expandable."
    logger.info("get_signal_expansion succeeded: %d items returned", len(reply.items))
    lines = [f"total_count={reply.total_count}"]
    for it in reply.items:
        suffix = " (expandable)" if it.is_expandable else ""
        lines.append(f"  {it.name}{suffix}")
    if reply.truncated:
        lines.append("... (more data available; use pagination)")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# DI (Design Intelligence) service tools
# ---------------------------------------------------------------------------

def _di_get_version() -> str:
    """Return the API version of the DI service.

    Can also be used as a lightweight connectivity test for the DI service."""
    logger.info("Tool called: di_get_version()")
    try:
        reply = _conn.di_stub.GetVersion(ver_pb.GetVersionRequest())
        fields: dict = {
            "major": reply.major,
            "minor": reply.minor,
        }
        if reply.HasField("build_info"):
            fields["build_info"] = reply.build_info
        return json.dumps(fields, indent=2)
    except grpc.RpcError as e:
        return f"gRPC Error [{e.code()}]: {e.details()}"


def _di_get_drivers_receivers(
    sig_names: list[str],
    current_scope: str = "",
    trace_type: str = "DRIVERS",
) -> str:
    """Return the drivers or receivers for the specified signals/nets.

    sig_names: list of full signal/net/port names (wildcards supported).
    current_scope: optional scope to resolve relative names against.
    trace_type: one of DRIVERS, RECEIVERS, DRIVERS_ACTIVE, RECEIVERS_ACTIVE.
        DRIVERS / RECEIVERS use all drivers/loads.
        DRIVERS_ACTIVE / RECEIVERS_ACTIVE limit results to active drivers/loads.
    """
    logger.info("Tool called: di_get_drivers_receivers(sig_names=%s, current_scope='%s', trace_type='%s')", sig_names, current_scope, trace_type)
    if not sig_names:
        return "Failed: sig_names must contain at least one signal/net name"
    # Map trace_type string to enum value
    trace_map = {
        "DRIVERS": 0,
        "RECEIVERS": 1,
        "DRIVERS_ACTIVE": 2,
        "RECEIVERS_ACTIVE": 3,
    }
    type_val = trace_map.get(trace_type.upper())
    if type_val is None:
        return f"Failed: unknown trace_type '{trace_type}'. Use DRIVERS, RECEIVERS, DRIVERS_ACTIVE, or RECEIVERS_ACTIVE"
    try:
        req = di_msgs.DriverReceiverRequest(
            sig_names=sig_names,
            current_scope=current_scope,
            type=type_val,
        )
        reply = _conn.di_stub.GetDriversReceivers(req)
        if reply.error_msgs:
            logger.error("di_get_drivers_receivers failed: %s", "; ".join(reply.error_msgs))
            return "Errors:\n" + "\n".join(reply.error_msgs)
        if not reply.items:
            logger.info("di_get_drivers_receivers succeeded: 0 results returned")
            return "No results."
        out = []
        for result in reply.items:
            entry: dict = {"traced_sig_name": result.traced_sig_name, "simulated_nets": []}
            for net in result.items:
                net_entry: dict = {"simulated_net_name": net.simulated_net_name, "items": []}
                for item in net.items:
                    src = item.src_info
                    net_entry["items"].append({
                        "scope_name": item.scope_name,
                        "local_name": item.local_name,
                        "module_name": item.module_name,
                        "stmt_type": item.stmt_type,
                        "inst_name": item.inst_name,
                        "src_info": {
                            "file_name": src.file_name,
                            "start_line": src.start_line,
                            "end_line": src.end_line,
                        },
                    })
                entry["simulated_nets"].append(net_entry)
            out.append(entry)
        logger.info("di_get_drivers_receivers succeeded: %d results returned", len(out))
        return json.dumps(out, indent=2, default=_pb_json_default)
    except grpc.RpcError as e:
        logger.error("di_get_drivers_receivers gRPC error: code=%s, details=%s", e.code(), e.details())
        return f"gRPC Error [{e.code()}]: {e.details()}"


def _di_get_trace_x_signal_list(
    scope_path: str,
    signal_name: str,
    time: int,
    file_path: str = "",
    line_number: int | None = None,
    max_logic_levels: int | None = None,
    max_time_levels: int | None = None,
    max_parallel_paths: int | None = None,
    stop_at_first_cell: bool | None = None,
    preferred_time_unit: str = "TIME_UNIT_UNSPECIFIED",
) -> str:
    """Trace X value propagation for a signal at a specific time point.

    scope_path: Module instance full path.
    signal_name: Signal to trace.
    time: Time point for trace analysis (in the preferred time unit).
    file_path: Optional source file path.
    line_number: Optional source line number.
    max_logic_levels: Optional max logic levels to trace.
    max_time_levels: Optional max time levels to trace.
    max_parallel_paths: Optional max parallel paths.
    stop_at_first_cell: Optional flag to stop at first cell boundary.
    preferred_time_unit: one of TIME_UNIT_UNSPECIFIED, TIME_UNIT_S, TIME_UNIT_MS,
    TIME_UNIT_US, TIME_UNIT_NS, TIME_UNIT_PS, TIME_UNIT_FS, TIME_UNIT_AS."""
    logger.info("Tool called: di_get_trace_x_signal_list(scope_path='%s', signal_name='%s', time=%s)", scope_path, signal_name, time)
    try:
        req = di_msgs.GetTraceXSignalListRequest(
            scope_path=scope_path,
            signal_name=signal_name,
        )
        # Set the timepoint (must use CopyFrom for protobuf message fields)
        req.time.CopyFrom(wc.Timepoint(
            time=time,
            time_unit=wc.timeUnit.Value(preferred_time_unit),
        ))

        if file_path:
            req.file_path = file_path
        if line_number is not None:
            req.line_number = line_number
        if max_logic_levels is not None:
            req.max_logic_levels = max_logic_levels
        if max_time_levels is not None:
            req.max_time_levels = max_time_levels
        if max_parallel_paths is not None:
            req.max_parallel_paths = max_parallel_paths
        if stop_at_first_cell is not None:
            req.stop_at_first_cell = stop_at_first_cell

        reply = _conn.di_stub.GetTraceXSignalList(req)

        if reply.error_msg:
            logger.error("di_get_trace_x_signal_list failed: %s", reply.error_msg)
            return f"Failed: {reply.error_msg}"

        if not reply.items:
            logger.info("di_get_trace_x_signal_list succeeded: 0 results returned")
            return "No trace results."

        out = []
        for item in reply.items:
            entry: dict = {
                "signal_name": item.signal_name,
                "file_name": item.file_name,
                "wave_tag": item.wave_tag,
                "line_number": item.line_number,
                "end_line_number": item.end_line_number,
                "begin_char": item.begin_char,
                "end_char": item.end_char,
                "remark": item.remark,
                "instance_name": item.instance_name,
            }
            if item.HasField("time"):
                entry["time"] = {
                    "time": item.time.time,
                    "time_unit": _enum_name(wc.timeUnit, item.time.time_unit),
                }
            out.append(entry)
        logger.info("di_get_trace_x_signal_list succeeded: %d results returned", len(out))
        return json.dumps(out, indent=2, default=_pb_json_default)
    except grpc.RpcError as e:
        logger.error("di_get_trace_x_signal_list gRPC error: code=%s, details=%s", e.code(), e.details())
        return f"gRPC Error [{e.code()}]: {e.details()}"
    
def _register_tools(srv: FastMCP, avail: ServiceAvailability, skip_server_mcp_tools: bool = False) -> None:
    """Register tools for each service that is available."""
    # Track tool counts by category
    tool_counts = {
        "Window Tools": 0,
        "Wave Tools": 0,
        "Design Tools": 0,
        "DI Tools": 0,
        "Resources": 0
    }
    
    # Window tools — always register the window-types resource
    srv.resource("questa://window-types")(_list_window_types)
    tool_counts["Resources"] += 1
    
    if avail.window:
        srv.tool()(_apply_window_command)
        srv.tool()(_get_state)
        srv.tool()(_execute_tcl)
        tool_counts["Window Tools"] = 3
     
    # Wave service tools
    if avail.wave and not skip_server_mcp_tools:
        srv.tool()(_load_waveform)
        srv.tool()(_unload_waveform)
        srv.tool()(_get_loaded_waveforms)
        srv.tool()(_get_time_range)
        srv.tool()(_get_wave_values)
        srv.tool()(_get_wave_statistics)
        srv.tool()(_do_wave_compare)
        tool_counts["Wave Tools"] = 7
    
    # Design service tools
    if avail.design and not skip_server_mcp_tools:
        srv.tool()(_get_top_modules)
        srv.tool()(_get_child_inst)
        srv.tool()(_get_du_instances)
        srv.tool()(_get_module_info)
        srv.tool()(_get_modules)
        srv.tool()(_get_variables)
        srv.tool()(_find_signal_by_name)
        srv.tool()(_get_variable_property)
        srv.tool()(_get_instance_src_info)
        srv.tool()(_get_signal_expansion)
        tool_counts["Design Tools"] = 10
    
    # DI (Design Intelligence) service tools
    if avail.di and not skip_server_mcp_tools:
        srv.tool()(_di_get_version)
        srv.tool()(_di_get_drivers_receivers)
        srv.tool()(_di_get_trace_x_signal_list)
        tool_counts["DI Tools"] = 3
    
    # Print tool count summary
    logger.info("Tool Registration Summary:")
    total_tools = 0
    for category, count in tool_counts.items():
        if count > 0:
            logger.info("  %-20s: %3d tools", category, count)
            total_tools += count
    logger.info("  %s", "\u2500" * 30)
    logger.info("  %-20s: %3d tools", "Total", total_tools)

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    global _conn, mcp

    parser = argparse.ArgumentParser(description="MCP server for Questa window service")
    parser.add_argument(
        "--port",
        type=int,
        default=os.getenv("VIS_GRPC_PORT", "50051"),
        help="gRPC server port (env: VIS_GRPC_PORT; fallback: 50051)",
    )
    parser.add_argument(
        "--host", type=str, default="localhost", help="gRPC server host (default: localhost)"
    )
    parser.add_argument(
        "--transport",
        choices=["sse", "stdio"],
        default="stdio",
        help="MCP transport (default: stdio)",
    )
    parser.add_argument(
        "--mcp-port", type=int, default=8080, help="HTTP port for SSE transport (default: 8080)"
    )
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"],
        default="INFO",
        help="Logging level (default: INFO)",
    )
    parser.add_argument(
        "--skip_server_mcp_tools",
        "--skip-server-mcp-tools",
        action="store_true",
        default=os.getenv("VIS_SKIP_SERVER_MCP_TOOLS", "0") == "1",
        help="Skip Wave, Design and DI MCP tools (env: VIS_SKIP_SERVER_MCP_TOOLS=1; default: 0)",
    )
    args = parser.parse_args()

    # Logging goes to stderr; stdout is reserved for the stdio MCP transport.
    logging.basicConfig(
        stream=sys.stderr,
        level=getattr(logging, args.log_level),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    # Connect to the gRPC server
    target = f"{args.host}:{args.port}"
    logger.info("Connecting to gRPC server at %s ...", target)
    channel = grpc.insecure_channel(target)
    channel_wave = grpc.insecure_channel(f"{args.host}:{args.port + 1}")  # Separate channel for wave service . This is +1 to the original port.

    try:
        grpc.channel_ready_future(channel).result(timeout=5)
    except grpc.FutureTimeoutError:
        logger.error("Could not connect to gRPC server at %s", target)
        sys.exit(1)

    logger.info("Connected to gRPC server.")
    _conn = GrpcConnection(
        channel=channel,
        wave_channel=channel_wave,
        stub=pb_grpc.questaBaseWindowServiceStub(channel),
        wave_stub=wave_grpc.questaWaveServiceStub(channel_wave),
        design_stub=design_grpc.questaDesignServiceStub(channel_wave),
        di_stub=di_grpc.questaDIServiceStub(channel_wave),
    )

    # Probe each service and report availability before registering tools.
    logger.info("Probing services ...")
    avail = ServiceAvailability(
        window=_probe_service(_conn.stub,        ver_pb.GetVersionRequest),
        wave=_probe_service(_conn.wave_stub,     ver_pb.GetVersionRequest),
        design=_probe_service(_conn.design_stub, ver_pb.GetVersionRequest),
        di=_probe_service(_conn.di_stub,         ver_pb.GetVersionRequest),
    )
    avail.report()

    # Create the MCP server with host/port from CLI args
    mcp = FastMCP("Questa Window Service", host="0.0.0.0", port=args.mcp_port)
    _register_tools(mcp, avail, skip_server_mcp_tools=args.skip_server_mcp_tools)

    # Run the MCP server
    try:
        if args.transport == "sse":
            logger.info("Starting MCP server (SSE) on http://0.0.0.0:%d/sse", args.mcp_port)
            mcp.run(transport="streamable-http")
        else:
            logger.info("Starting MCP server (stdio)...")
            mcp.run(transport="stdio")
    except KeyboardInterrupt:
        logger.info("Shutting down (Ctrl-C).")
    finally:
        channel.close()
        channel_wave.close()


if __name__ == "__main__":
    main()
