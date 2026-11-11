#!/usr/bin/env python3.11
"""Copy metadata skills and agent definitions into coding-agent folders in a design directory."""

import argparse
import logging
import os
import shutil
import sys

CODING_AGENT_DIRS = (".github", ".claude", ".cursor", ".vscode", ".codex")
AGENT_SEARCH_STRING = "q1-debug-agent"

logger = logging.getLogger(__name__)


def _get_metadata_dir():
    """Return $VISAGENT_HOME/metadata, or None if the env var is unset."""
    visagent_home = os.environ.get("VISAGENT_HOME")
    if not visagent_home:
        return None
    return os.path.join(visagent_home, "metadata")


def _find_coding_agent_skills_dirs(design_path):
    """Yield paths to existing skills/ directories under coding-agent folders."""
    found = []
    for name in CODING_AGENT_DIRS:
        skills_dir = os.path.join(design_path, name, "skills")
        if os.path.isdir(skills_dir):
            found.append(skills_dir)
    return found


def _find_agent_files(design_path):
    """Yield paths to agent files whose name contains the search string."""
    found = []
    for name in CODING_AGENT_DIRS:
        agents_dir = os.path.join(design_path, name, "agents")
        if not os.path.isdir(agents_dir):
            continue
        for filename in os.listdir(agents_dir):
            if AGENT_SEARCH_STRING in filename:
                found.append(os.path.join(agents_dir, filename))
    return found


def copy_skills(design_path, metadata_path):
    """Copy metadata/skills/* into each coding-agent skills directory."""
    source_skills = os.path.join(metadata_path, "skills")
    if not os.path.isdir(source_skills):
        print(f"Error: metadata skills directory not found: {source_skills}", file=sys.stderr)
        return []

    targets = _find_coding_agent_skills_dirs(design_path)
    if not targets:
        print("No existing coding-agent skills directories found.")
        return []

    updated = []
    for target_dir in targets:
        for entry in os.listdir(source_skills):
            src = os.path.join(source_skills, entry)
            dst = os.path.join(target_dir, entry)
            try:
                if os.path.isdir(src):
                    if os.path.exists(dst):
                        shutil.rmtree(dst)
                    shutil.copytree(src, dst)
                else:
                    shutil.copy2(src, dst)
                logger.info("Copied %s -> %s", src, dst)
            except OSError as error:
                print(f"Skipping {src} -> {dst}: {error}", file=sys.stderr)
                continue
        updated.append(target_dir)
        print(f"Updated skills in: {target_dir}")

    return updated


def _create_agent_files(design_path, agent_content, source_agent):
    """Copy the template agent file into each coding-agent agents/ directory."""
    source_name = os.path.basename(source_agent)
    updated = []
    for name in CODING_AGENT_DIRS:
        agents_dir = os.path.join(design_path, name, "agents")
        if not os.path.isdir(agents_dir):
            continue
        target_file = os.path.join(agents_dir, source_name)
        if os.path.realpath(target_file) == os.path.realpath(source_agent):
            logger.info("Skipping source file itself: %s", target_file)
            continue
        try:
            with open(target_file, "w", encoding="utf-8") as f:
                f.write(agent_content)
            updated.append(target_file)
            print(f"Created agent file: {target_file}")
        except OSError as error:
            print(f"Skipping {target_file}: {error}", file=sys.stderr)
    return updated


def patch_agents(design_path, metadata_path):
    """Overwrite agent files matching the search string with metadata content.

    If .q1atk does not exist in the design directory, copy the template agent
    file into every coding-agent agents/ directory instead.
    """
    source_agent = os.path.join(metadata_path, "agents", f"{AGENT_SEARCH_STRING}.agent.md")
    if not os.path.isfile(source_agent):
        print(f"Error: metadata agent file not found: {source_agent}", file=sys.stderr)
        return []

    with open(source_agent, encoding="utf-8") as f:
        agent_content = f.read()

    q1atk_dir = os.path.join(design_path, ".q1atk")
    if not os.path.isdir(q1atk_dir):
        print(".q1atk not found; copying template agent file into coding-agent folders.")
        return _create_agent_files(design_path, agent_content, source_agent)

    targets = _find_agent_files(design_path)
    if not targets:
        print(f"No agent files matching '{AGENT_SEARCH_STRING}' found.")
        return []

    updated = []
    for target_file in targets:
        if os.path.realpath(target_file) == os.path.realpath(source_agent):
            logger.info("Skipping source file itself: %s", target_file)
            continue
        if os.path.islink(target_file):
            print(f"Skipping linked agent file: {target_file}")
            continue
        try:
            with open(target_file, "w", encoding="utf-8") as f:
                f.write(agent_content)
            updated.append(target_file)
            print(f"Updated agent file: {target_file}")
        except OSError as error:
            print(f"Skipping {target_file}: {error}", file=sys.stderr)

    return updated


def update_skills_and_agents(metadata_path):
    """Run both skills copy and agent patching on the current working directory."""
    design_path = os.getcwd()
    if not os.path.isdir(metadata_path):
        raise NotADirectoryError(f"Metadata directory not found: {metadata_path}")

    updated_skills = copy_skills(design_path, metadata_path)
    updated_agents = patch_agents(design_path, metadata_path)
    return updated_skills, updated_agents


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    args = parser.parse_args(argv)

    metadata_path = _get_metadata_dir()
    if metadata_path is None:
        print("Error: VISAGENT_HOME is not set. Set VISAGENT_HOME before running this script.",
              file=sys.stderr)
        return 1

    try:
        skills, agents = update_skills_and_agents(metadata_path)
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    print(f"\nUpdated {len(skills)} skills directory(ies) and {len(agents)} agent file(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
