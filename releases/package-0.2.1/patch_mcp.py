#!/usr/bin/env python3.11
"""Merge a template into existing MCP configurations in a design directory."""

import argparse
from datetime import date, datetime, time
import json
import logging
import math
import os
import re
from string import Template
import sys
import tomllib

def _find_mcp_template():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    for directory in (
        os.getcwd(),
        os.path.dirname(os.getcwd()),
        script_dir,
        os.path.dirname(script_dir),
    ):
        path = os.path.join(directory, "mcp.json")
        if os.path.isfile(path):
            return path
    return os.path.join(os.getcwd(), "mcp.json")


MCP_TEMPLATE_PATH = _find_mcp_template()
MCP_CONFIG_FILENAMES = ("mcp.json", ".mcp.json", ",mcp.json")
logger = logging.getLogger(__name__)
_TOML_BARE_KEY = re.compile(r"^[A-Za-z0-9_-]+$")


def _expand_environment_variables(value):
    if isinstance(value, str):
        return Template(value).safe_substitute(os.environ)
    if isinstance(value, list):
        return [_expand_environment_variables(item) for item in value]
    if isinstance(value, dict):
        return {name: _expand_environment_variables(item) for name, item in value.items()}
    return value


def _toml_key(value):
    if _TOML_BARE_KEY.fullmatch(value):
        return value
    return json.dumps(value, ensure_ascii=False)


def _toml_value(value):
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if math.isnan(value):
            return "nan"
        if math.isinf(value):
            return "inf" if value > 0 else "-inf"
        return repr(value)
    if isinstance(value, (date, datetime, time)):
        return value.isoformat()
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(item) for item in value) + "]"
    if isinstance(value, dict):
        items = ", ".join(
            f"{_toml_key(key)} = {_toml_value(item)}" for key, item in value.items()
        )
        return "{ " + items + " }" if items else "{}"
    raise ValueError(f"Unsupported value for TOML: {value!r}")


def _dump_toml(config):
    lines = []

    def write_table(table, path):
        if path:
            if lines:
                lines.append("")
            heading = ".".join(_toml_key(part) for part in path)
            lines.append(f"[{heading}]")
        for key, value in table.items():
            if not isinstance(value, dict):
                lines.append(f"{_toml_key(key)} = {_toml_value(value)}")
        for key, value in table.items():
            if isinstance(value, dict):
                write_table(value, (*path, key))

    write_table(config, ())
    return "\n".join(lines).rstrip() + "\n"


def _update_codex_config(design_path, server_entries):
    path = os.path.join(design_path, ".codex", "config.toml")
    if os.path.islink(path):
        logger.info("Skipping linked Codex config: %s", path)
        print(f"Skipping linked Codex config: {path}")
        return None

    existed = os.path.exists(path)
    try:
        if existed:
            with open(path, "rb") as config_file:
                config = tomllib.load(config_file)
            if not isinstance(config, dict):
                raise ValueError("Codex configuration must be a TOML table")
        else:
            config = {}

        servers = config.get("mcp_servers", {})
        if not isinstance(servers, dict):
            raise ValueError("Codex mcp_servers must be a TOML table")
        changed = not existed
        for name, entry in server_entries.items():
            codex_entry = {key: value for key, value in entry.items() if key != "type"}
            if servers.get(name) != codex_entry:
                servers[name] = codex_entry
                changed = True
        if not changed:
            logger.info("Codex config already up to date: %s", path)
            print(f"Codex config already up to date: {path}")
            return None

        config["mcp_servers"] = servers
        toml_content = _dump_toml(config)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as config_file:
            config_file.write(toml_content)
    except (OSError, ValueError) as error:
        logger.warning("Skipping Codex config %s: %s", path, error)
        print(f"Skipping {path}: {error}", file=sys.stderr)
        return None

    action = "Updated" if existed else "Created"
    logger.info("%s Codex config: %s", action, path)
    print(f"{action} Codex MCP config: {path}")
    return path


def update_mcp_configs(design_path, template_path=None):
    """Merge existing MCP configs, or create all defaults when none exist."""
    design_path = os.path.abspath(os.path.expanduser(design_path))
    if not os.path.isdir(design_path):
        raise NotADirectoryError(design_path)

    template_path = os.path.abspath(os.path.expanduser(template_path or MCP_TEMPLATE_PATH))
    with open(template_path, encoding="utf-8") as template_file:
        server_entries = json.load(template_file)
    if not isinstance(server_entries, dict) or not all(
        isinstance(entry, dict) for entry in server_entries.values()
    ):
        raise ValueError("MCP template must be a JSON object containing server entries")

    server_entries = _expand_environment_variables(server_entries)
    updated_paths = []
    found_config = False
    existing_config_paths = []
    for directory, _, filenames in os.walk(design_path):
        for filename in MCP_CONFIG_FILENAMES:
            if filename not in filenames:
                continue
            path = os.path.join(directory, filename)
            if os.path.realpath(path) == os.path.realpath(template_path):
                logger.info("Skipping linked MCP config or template: %s", path)
                continue
            found_config = True
            existing_config_paths.append(path)
            if os.path.islink(path):
                logger.info("Skipping linked MCP config: %s", path)
                print(f"Skipping linked MCP config: {path}")
                continue
            try:
                with open(path, encoding="utf-8") as config_file:
                    config = json.load(config_file)
                if not isinstance(config, dict):
                    raise ValueError("MCP configuration must be a JSON object")
                servers = config
                for key in ("mcpServers", "servers"):
                    if key in config:
                        servers = config[key]
                        break
                if not isinstance(servers, dict):
                    raise ValueError("MCP server entries must be a JSON object")
                if all(servers.get(name) == entry for name, entry in server_entries.items()):
                    logger.info("MCP config already up to date: %s", path)
                    print(f"MCP config already up to date: {path}")
                    continue
                servers.update(server_entries)
                with open(path, "w", encoding="utf-8") as config_file:
                    json.dump(config, config_file, indent=2)
                    config_file.write("\n")
            except (OSError, ValueError) as error:
                logger.warning("Skipping MCP config %s: %s", path, error)
                print(f"Skipping {path}: {error}", file=sys.stderr)
                continue
            updated_paths.append(path)
            logger.info("Updated MCP config: %s", path)
            print(f"Updated MCP config: {path}")
    codex_config_path = os.path.join(design_path, ".codex", "config.toml")
    codex_config_exists = os.path.lexists(codex_config_path)
    if codex_config_exists:
        existing_config_paths.append(codex_config_path)
    create_defaults = not found_config and not codex_config_exists
    if create_defaults:
        for relative_path, wrapper in (
            (os.path.join(".vscode", "mcp.json"), "servers"),
            (".mcp.json", "mcpServers"),
            (os.path.join(".cursor", "mcp.json"), "mcpServers"),
        ):
            path = os.path.join(design_path, relative_path)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "x", encoding="utf-8") as config_file:
                json.dump({wrapper: server_entries}, config_file, indent=2)
                config_file.write("\n")
            updated_paths.append(path)
            logger.info("Created MCP config: %s", path)
            print(f"Created MCP config: {path}")
    else:
        existing_paths = ", ".join(existing_config_paths)
        message = f"Not creating default MCP configs; existing config(s) found: {existing_paths}"
        logger.info(message)
        print(message)
    if create_defaults or codex_config_exists:
        codex_path = _update_codex_config(design_path, server_entries)
        if codex_path:
            updated_paths.append(codex_path)
    logger.info("MCP config update complete: %d files updated", len(updated_paths))
    return updated_paths


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "design_path", nargs="?", default=os.getcwd(),
        help="Design directory to search recursively (default: current directory).",
    )
    parser.add_argument(
        "--template", default=MCP_TEMPLATE_PATH,
        help="Template JSON file (default: mcp.json beside this script).",
    )
    args = parser.parse_args(argv)
    if not os.environ.get("MTI_HOME"):
        print("Error: MTI_HOME is not set. Set MTI_HOME before running this script.", file=sys.stderr)
        return 1
    try:
        updated = update_mcp_configs(args.design_path, template_path=args.template)
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    print(f"Updated {len(updated)} MCP configuration file(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
