#!/bin/bash
set -eu
cd /app
git apply --check /solution/reference.patch
git apply /solution/reference.patch
