#!/usr/bin/env bash
# Check the project setup for potential problems
# execute as Utils/check.sh

# abort on the first failing check, so that the script fails as well
set -e

# activate virtualenv when necessary
if [ -z ${VIRTUAL_ENV+x} ]; then
    source venv/bin/activate
fi

# enable really all warnings, some of them are silenced by default
if [[ "$*" == *"--all"* ]]; then
    export PYTHONWARNINGS=all
fi

# in case of checking production setup
if [[ "$*" == *"--prod"* ]]; then
    export DJANGO_SETTINGS_MODULE=dachor.settings_production
    ./manage.py check --deploy
fi

./manage.py check
./manage.py makemigrations --dry-run --check
