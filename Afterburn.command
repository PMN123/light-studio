#!/bin/sh
set -eu
cd "$(dirname "$0")"
exec ./lights live --afterburn
