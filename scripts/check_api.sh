#!/usr/bin/env bash
set -euo pipefail

curl -s http://localhost:8000/health | python -m json.tool
curl -s http://localhost:8000/jobs/status | python -m json.tool
