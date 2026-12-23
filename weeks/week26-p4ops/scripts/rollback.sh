#!/bin/sh
# Roll P3 back to the last known-good task definition. Usage: scripts/rollback.sh "<reason>"
set -eu
exec p4ops rollback --cluster "${P3_CLUSTER:-p3}" --service "${P3_SERVICE:-p3-triage}" \
    --known-good /p3/known-good-task-definition --reason "${1:?give a reason}" \
    --operator "${P3_OPERATOR:?set P3_OPERATOR to your name}"
