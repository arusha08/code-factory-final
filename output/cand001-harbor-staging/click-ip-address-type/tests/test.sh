#!/bin/bash
set +e
echo 0 > /logs/verifier/reward.txt
export PYTHONPATH="/app/src"
cd /app
python -c "import click; print('TESTING SOURCE:', click.__file__)"
python -m pytest -W error -q /tests/test_cand_001_ip_address_type.py --junitxml=/logs/verifier/junit.xml
status=$?
if [ "$status" -eq 0 ]; then
    echo 1 > /logs/verifier/reward.txt
else
    echo 0 > /logs/verifier/reward.txt
fi
exit "$status"
