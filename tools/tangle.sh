#!/usr/bin/env bash
# Preserve the book's extract, verify --strict and status commands.
exec python3 "$(dirname "$0")/edition.py" "$@"
