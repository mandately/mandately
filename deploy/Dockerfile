# The mandately and dashboards services: the package, with git for reading the rules repository, OpenSSH's client
# for ssh-keygen, which signs the record the owner exports from the page, and openssl, which signs a GitHub App's token.
# Built by deploy/compose.yml with the repository root as its context, or by `mand up` with the installed package laid
# out the same way (pyproject.toml, README.md, LICENSE and src/ beside deploy/), so this file serves both.
FROM python:3.12.16-slim-bookworm

RUN apt-get update \
 && apt-get install -y --no-install-recommends git ca-certificates openssh-client openssl \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --uid 10001 --create-home --shell /usr/sbin/nologin mandately \
 && mkdir -p /state /work /team-grafana/dashboards \
 && chown mandately:mandately /state /work /team-grafana /team-grafana/dashboards \
 && chmod 0700 /state

WORKDIR /opt/mandately/src
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
# With psycopg: `mand dashboards` writes into the stack's Postgres. With cryptography: the page's sessions outlive a
# restart (cli/signin.py).
RUN pip install --no-cache-dir '.[postgres,sessions]' && cd / && rm -rf /opt/mandately/src

# psycopg's binary wheel carries its own libpq and OpenSSL, which look for the system's roots where they were built, not
# in Debian's bundle: a connection with `sslrootcert=system` (postgres_costs on a managed Postgres, Azure's) failed with
# "certificate verify failed" until OpenSSL was pointed at the bundle ca-certificates installs.
ENV SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt

COPY deploy/entrypoint.sh deploy/state_backup.py /opt/mandately/deploy/
RUN chmod 0755 /opt/mandately/deploy/entrypoint.sh

USER mandately
WORKDIR /work
ENTRYPOINT ["/opt/mandately/deploy/entrypoint.sh"]
CMD ["watch"]
