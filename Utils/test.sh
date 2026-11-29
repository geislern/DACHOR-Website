#!/usr/bin/env bash
# run unit tests
# execute as Utils/test.sh [--all] [arguments for manage.py test, such as test labels]

# activate virtualenv when necessary
if [ -z ${VIRTUAL_ENV+x} ]; then
    source venv/bin/activate || exit 1
fi

# enable really all warnings, some of them are silenced by default, and fail on
# deprecations, exactly as CI does; every other argument is passed on to the test runner
args=()
for arg in "$@"; do
    if [[ "$arg" == "--all" ]]; then
        export PYTHONWARNINGS=all,error::DeprecationWarning
    else
        args+=("$arg")
    fi
done

./manage.py test "${args[@]}"
