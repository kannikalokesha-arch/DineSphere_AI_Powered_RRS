#!/bin/sh
set -eu

# One active web container per Compose deployment. For horizontal scaling, run
# this migration command once in the release pipeline, not once per replica.
flask --app wsgi:app db upgrade
exec "$@"
