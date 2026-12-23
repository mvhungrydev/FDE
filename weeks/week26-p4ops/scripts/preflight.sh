#!/bin/sh
# Run the Week 23 preflight from inside the VPC (as a one-off ECS task).
set -eu
exec aws ecs run-task --cluster "${P3_CLUSTER:-p3}" --task-definition p3-preflight \
    --launch-type FARGATE --network-configuration "$P3_NETWORK"
