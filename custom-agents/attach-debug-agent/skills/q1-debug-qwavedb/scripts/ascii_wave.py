#!/usr/bin/env python3
"""Generate a Unicode waveform from signal transition data supplied via stdin or a JSON file.

Input JSON format:
{
    "title": "optional title string",
    "width": 100,
    "signals": {
        "signal_name": [[timepoint, "value"], ...],
        ...
    }
}

Usage:
    python3 ascii_wave.py [input.json]
    echo '{"signals": {...}}' | python3 ascii_wave.py
"""

import json
import sys


def render_bit(name, transitions, end_time, width):
    """Two-row rendering for single-bit signals using box-drawing chars.

    top row:  high rail  (─, ┌, ┐)
    bot row:  low rail   (─, └, ┘)  — signal name printed here
    """
    scale = end_time / width
    top, bot = [], []
    t_idx = 0
    cur = None
    prev = None

    for col in range(width):
        t = col * scale
        while t_idx < len(transitions) and transitions[t_idx][0] <= t:
            cur = transitions[t_idx][1]
            t_idx += 1

        if cur is None:
            top.append("?")
            bot.append("?")
        elif prev is None or cur == prev:
            top.append("─" if cur == "1" else " ")
            bot.append(" " if cur == "1" else "─")
        elif cur == "1":   # rising edge
            top.append("┌")
            bot.append("┘")
        else:              # falling edge
            top.append("┐")
            bot.append("└")
        prev = cur

    pad = " " * 14
    print(pad + "".join(top))
    print(f"{name:<14}" + "".join(bot))


def render_bus(name, transitions, end_time, width):
    """Single-row rendering for multi-bit signals with hex value labels."""
    scale = end_time / width
    chars = []
    t_idx = 0
    cur = None
    prev = None
    label_remaining = ""

    for col in range(width):
        t = col * scale
        while t_idx < len(transitions) and transitions[t_idx][0] <= t:
            cur = transitions[t_idx][1]
            t_idx += 1

        if cur is None:
            chars.append("?")
            label_remaining = ""
        elif cur != prev:
            hex_val = f"{int(cur, 2):X}" if all(c in "01" for c in cur) else cur
            label_remaining = hex_val
            chars.append("╪")
        elif label_remaining:
            chars.append(label_remaining[0])
            label_remaining = label_remaining[1:]
        else:
            chars.append("═")
        prev = cur

    print(f"{name:<14}" + "".join(chars))


def timebar(end_time, width):
    pad = " " * 14
    marks = "".join(str(int(i * end_time / width)).ljust(10) for i in range(0, width, 10))
    ticks = "┬" + ("─" * 9 + "┬") * (width // 10 - 1)
    print(pad + marks[:width])
    print(pad + ticks[:width])


def divider(width):
    print("─" * (14 + width))


def main():
    if len(sys.argv) > 1:
        with open(sys.argv[1]) as f:
            data = json.load(f)
    else:
        data = json.load(sys.stdin)

    signals = data.get("signals", {})
    title   = data.get("title", "Waveform")
    width   = data.get("width", 100)

    if not signals:
        print("No signals found in input.", file=sys.stderr)
        sys.exit(1)

    end_time = max(t for rows in signals.values() for t, _ in rows)
    scale = end_time / width

    print(f"\n  {title}  (0 – {end_time} time units)")
    divider(width)
    timebar(end_time, width)

    for name, transitions in signals.items():
        divider(width)
        is_bit = all(len(v) == 1 for _, v in transitions)
        if is_bit and len(transitions) >= 2:
            period = transitions[1][0] - transitions[0][0]
            if period < scale:
                print(f"  ⚠  '{name}' period ({period} tu) < column resolution ({scale:.1f} tu/col) — compressed")
        if is_bit:
            render_bit(name, transitions, end_time, width)
        else:
            render_bus(name, transitions, end_time, width)

    divider(width)
    print()


if __name__ == "__main__":
    main()
