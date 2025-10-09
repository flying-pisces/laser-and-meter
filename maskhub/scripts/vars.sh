#!/bin/bash
if [[ -z "${MASKHUB_DB}" ]]; then
  echo "MASKHUB_DB environment variable is not set, default value will be used"
else
  echo "MASKHUB_DB=$MASKHUB_DB"
fi

if [[ -z "${MASKHUB_STORAGE}" ]]; then
  echo "MASKHUB_STORAGE environment variable is not set, default value will be used"
else
  echo "MASKHUB_STORAGE=$MASKHUB_STORAGE"
fi

export FLASK_APP="maskhub/core/startup.py"
export FLASK_DEBUG=1
export MASKHUB_DISABLE_AUTH=1
export MASKHUB_STRICT_LOCAL=1
export MASKHUB_DB_OPTIONS="{}"
export WERKZEUG_DEBUG_PIN=off
