# The runner's image (STK-3009): `mand runner start` beside your agents, with git for reading the rules repository and
# the docker client for starting each agent in a container of its zone. Built from the repository root:
#     docker build -t mandately-runner .
# It starts as the central stack's image does (deploy/Dockerfile): deploy/entrypoint.sh keeps a clone of your rules
# repository (MANDATELY_RULES_REPO) in /work/rules and runs the verb against it, with the ledger in /state. No key goes
# into the image: the runner reads each zone's key file from /keys and its own keys from its environment, both given
# when it starts (docs/concepts/runner.md).
FROM python:3.12.16-slim-bookworm AS build
WORKDIR /src
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
COPY deploy ./deploy
RUN pip wheel --no-cache-dir --no-deps -w /wheel .

FROM python:3.12.16-slim-bookworm
COPY --from=docker:29.9.3-cli /usr/local/bin/docker /usr/local/bin/docker
RUN apt-get update \
 && apt-get install -y --no-install-recommends git ca-certificates \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --uid 10001 --create-home --shell /usr/sbin/nologin mandately \
 && mkdir -p /state /work /keys \
 && chown mandately:mandately /state /work \
 && chmod 0700 /state
# With psycopg: the ledger can be the stack's Postgres (MANDATELY_LEDGER_URL), as `mand up` sets it on its server.
COPY --from=build /wheel /tmp/wheel
RUN pip install --no-cache-dir "$(ls /tmp/wheel/mandately-*.whl)[postgres]" && rm -rf /tmp/wheel

COPY deploy/entrypoint.sh deploy/git-credential-env /opt/mandately/deploy/
RUN chmod 0755 /opt/mandately/deploy/entrypoint.sh /opt/mandately/deploy/git-credential-env

ENV MANDATELY_KEYS_DIR=/keys
USER mandately
WORKDIR /work
ENTRYPOINT ["/opt/mandately/deploy/entrypoint.sh"]
CMD ["runner", "start"]
