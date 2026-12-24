#!/usr/bin/env bash

set -Eeuo pipefail

cd "$(git rev-parse --show-toplevel)"
cycle=$(sed -nE 's/^FROM python:([0-9]+\.[0-9]+)\.[0-9]+-slim$/\1/p' Dockerfile)
version=$(curl -fsSL https://endoflife.date/api/python.json |
    jq -er --arg cycle "$cycle" '.[] | select(.cycle == $cycle) | .latest')

if [[ ! $version =~ ^[0-9]+\.[0-9]+\.[0-9]+$ || ${version%.*} != "$cycle" ]]; then
    echo "Invalid Python version for $cycle: $version" >&2
    exit 1
fi

perl -pi -e "s/^FROM python:[0-9.]+-slim$/FROM python:$version-slim/" Dockerfile
git diff -- Dockerfile
