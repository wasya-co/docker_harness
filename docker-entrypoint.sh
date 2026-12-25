#!/bin/bash
set -e

echo "+++ +++ running docker-entrypoint.sh"

python3 /usr/local/bin/cdp-proxy.py &

exec "$@"
