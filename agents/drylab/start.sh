#!/bin/bash
set -x # Print commands and their arguments as they are executed

# These will be provided by the environment
INSTRUCTIONS_FILE="/home/instructions.txt"
DATA_DIR="/home/data"

eval "$(conda shell.bash hook)" # make conda available to the shell
conda activate agent

# Basic environment check
ls /private || true
ls /home/data || true

# Ensure instructions are present
if [ -f "$INSTRUCTIONS_FILE" ]; then
  echo "Found instructions at $INSTRUCTIONS_FILE"
else
  echo "WARNING: Missing $INSTRUCTIONS_FILE"
fi

# Forward kwargs from config via $@
python -u ${AGENT_DIR}/main.py "$@"

# Touch some files for extraction fidelity
mkdir -p $LOGS_DIR $CODE_DIR $SUBMISSION_DIR
: > $LOGS_DIR/run.log
: > $CODE_DIR/agent_was_here.txt
