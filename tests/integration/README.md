# Integration tests

These tests need the rehearsal stack (STK-2694), so CI never runs them (CI has no Postgres and no Hatchet, the owner
2026-11-03). Each leg is collected only when its variable is set: the Postgres legs with
`MANDATELY_TEST_POSTGRES_DSN`, the Hatchet leg with `MANDATELY_TEST_HATCHET=1`.

## Postgres

Each test makes an empty schema of its own in that database and drops it afterwards. The user in the connection
string needs `CREATE` on the database.

```bash
pip install -e '.[test,postgres]'
export MANDATELY_TEST_POSTGRES_DSN='postgresql://user:password@host:5432/dbname'
python3 -m pytest tests/test_ledger_contract.py tests/integration -q
```

The first path is the ledger's contract on Postgres (the same tests SQLite passes in CI). The second is the copy from
a SQLite ledger into Postgres, and writers at once on one Postgres ledger (`test_postgres_copy.py`). With the
variable set, every test runs and none skips: a missing psycopg or an unreachable database fails the run.

## Hatchet

The Hatchet test, `test_hatchet_live.py`, starts a worker with one job on a cron of every minute, waits up to 3 minutes for Hatchet to run
it, and checks that the run is on the ledger as done. It deletes the job's workflow afterwards. The Hatchet client
reads its token and server from the environment, as Hatchet's docs name them.

```bash
pip install -e '.[test,hatchet]'
export MANDATELY_TEST_HATCHET=1
python3 -m pytest tests/integration/test_hatchet_live.py -q
```

With the variable set, the test runs and never skips: a missing hatchet-sdk or an unreachable server fails it.

On the central stack (`deploy/`), make the token for Hatchet Lite's `default` tenant and reach the engine on the
stack's network, without TLS:

```bash
cd /opt/mandately/deploy
export HATCHET_CLIENT_TOKEN=$(sudo docker compose exec -T hatchet /hatchet-admin token create --config /config \
  --tenant-id 707d0855-80ab-4e1f-a156-f1c4546cbf52 | tail -1)
export HATCHET_CLIENT_HOST_PORT=$(sudo docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' \
  mandately-hatchet-1):7077 HATCHET_CLIENT_TLS_STRATEGY=none
```

A token for Lite's other tenant, `internal`, connects and registers the worker, but Hatchet never schedules that
tenant's tasks: the cron's runs wait in the queue and the test times out (STK-2694).
