#!/bin/sh
# Install this Agent Skills directory into any host's skills directory.
# Usage: scripts/install-for-agent.sh <skills-dir> [folder-name]
# Refuses to overwrite an existing installation.
set -eu

if [ "$#" -lt 1 ] || [ "$#" -gt 2 ]; then
    echo "usage: $0 <skills-dir> [folder-name]" >&2
    exit 2
fi

skills_dir=$1
name=${2:-virtuoso-skill-dev}
src=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
dest=$skills_dir/$name

if [ -e "$dest" ]; then
    echo "refusing to overwrite existing: $dest" >&2
    exit 1
fi

mkdir -p "$skills_dir" "$dest"
for item in SKILL.md README.md LICENSE scripts references examples tests api-finder; do
    if [ -e "$src/$item" ]; then
        cp -R "$src/$item" "$dest/"
    fi
done

echo "installed $name into $skills_dir"
echo "start a new agent/session or reload skills; set SKILL_DIR=$dest"
