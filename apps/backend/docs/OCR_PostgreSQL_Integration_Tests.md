# Isolated OCR PostgreSQL integration tests

These tests exercise the PostgreSQL implementation of the OCR-result upsert.
They are separate from the safe, database-free unit tests in
`tests/test_postgres_ocr_upsert.py`. Integration tests do not create their
database or apply migrations automatically. Provision the dedicated test
database and migrate it explicitly before running them.

## Isolation contract

The only supported target is PostgreSQL at `127.0.0.1:5433`, database
`mass_mutual_ocr_test`, using login role `mass_mutual_ocr_test`. The
integration URL is supplied through `MERIDIAN_TEST_DATABASE_URL`, and tests
are enabled only by `MERIDIAN_ENABLE_POSTGRES_INTEGRATION_TESTS=1`.

The URL validator rejects a missing flag, missing/malformed URL, any other
driver, host, port, database, role, embedded password, or URL query options
before an engine is created. It does not fall back to `DATABASE_URL` or the
application `.env`. Alembic uses the same validated URL only in explicit
integration mode; otherwise its existing application configuration is
unchanged. Integration tests use their own SQLAlchemy engine and session
factory, not the application repository factory.

Each test creates a parent cheque with a fresh `OCRIT-<UUID>` ID. Teardown
deletes only that ID's OCR result and cheque row, with no `TRUNCATE`, cascade,
or table-wide cleanup. The test database itself can be removed manually
afterward with the fixed `dropdb ... mass_mutual_ocr_test` command below.

## Create the dedicated role and database (one time)

Open CMD at the repository root and change to the backend directory. Ensure
the PostgreSQL 18 command-line tools (`psql.exe` and `dropdb.exe`) are on
`PATH`. Set `REPLACE_WITH_POSTGRES_ADMIN_ROLE` to the local PostgreSQL
administrator role. If server authentication prompts for its password, enter
it at the hidden prompt; never put it in the command line.

```cmd
cd /d apps\backend
set "PG_ADMIN_ROLE=REPLACE_WITH_POSTGRES_ADMIN_ROLE"
psql.exe -X -h 127.0.0.1 -p 5433 -U "%PG_ADMIN_ROLE%" -d postgres -v ON_ERROR_STOP=1
```

At the interactive `psql` prompt, create the unprivileged login role, set its
password using the hidden prompts from `\password`, then create a database
owned by that role:

```sql
CREATE ROLE mass_mutual_ocr_test LOGIN;
\password mass_mutual_ocr_test
CREATE DATABASE mass_mutual_ocr_test OWNER mass_mutual_ocr_test;
\q
```

This setup fails if the role already exists rather than changing it. It does
not reference `mass_mutual_db`.

## Configure password-file authentication

Use a dedicated PostgreSQL password file so the test password is absent from
source files, `.env`, URLs, and command arguments. The password file should
contain one line, with the password entered locally using the value set by
the hidden `psql \password` prompts:

```text
127.0.0.1:5433:mass_mutual_ocr_test:mass_mutual_ocr_test:<password entered locally>
```

In CMD, create the directory, set the file path for this session, open the
file for local editing, and restrict its ACL to the current Windows user:

```cmd
if not exist "%APPDATA%\postgresql" mkdir "%APPDATA%\postgresql"
set "PGPASSFILE=%APPDATA%\postgresql\pgpass.conf"
notepad "%PGPASSFILE%"
icacls "%PGPASSFILE%" /inheritance:r /grant:r "%USERNAME%:(R,W)"
```

If the password contains `:` or `\`, escape those characters with a
backslash in the password-file entry. Do not paste the password into a shell
command.

## Validate, migrate, and run only the integration tests

In the same CMD window, set the password-free test URL and explicit opt-in.
The following preflight prints only the validated host, port, and database
name; it opens no database connection.

```cmd
set "MERIDIAN_ENABLE_POSTGRES_INTEGRATION_TESTS=1"
set "MERIDIAN_TEST_DATABASE_URL=postgresql+psycopg://mass_mutual_ocr_test@127.0.0.1:5433/mass_mutual_ocr_test"
.\.venv311\Scripts\python.exe -c "from app.core.ocr_test_database import validated_ocr_test_database_url as v; u=v(); print(f'{u.host}:{u.port}/{u.database}')"
```

Only after that prints `127.0.0.1:5433/mass_mutual_ocr_test`, apply migrations
to that dedicated database and run the focused tests:

```cmd
.\.venv311\Scripts\python.exe -m alembic upgrade head
.\.venv311\Scripts\python.exe -m pytest tests\test_postgres_ocr_integration.py -q
```

Normal unit tests do not set the integration flag, do not require a test URL,
and do not run migrations. The PostgreSQL integration module is skipped in
that default mode. No integration test calls a global repository cleanup.

The six database-backed cases cover first insert, repeat update with stable
row identity, extraction update on the same row, duplicate plain-insert
rejection by the unique constraint, simultaneous writes from independent
sessions, and rollback after an injected failure following the OCR upsert.

## Verify the target and clean up

The URL validator checks the configured database name before connecting; the
fixture then verifies `current_database()`, server address, port, and
PostgreSQL major version. The URL cannot target `mass_mutual_db`. The test
database and test role are separate from application data and credentials.

After tests complete and all test connections close, remove only the
dedicated test database with the literal database name:

```cmd
dropdb.exe -h 127.0.0.1 -p 5433 -U "%PG_ADMIN_ROLE%" mass_mutual_ocr_test
```

This command does not use a URL or variable for its database target, has no
force option, and cannot select `mass_mutual_db`. Optionally remove the
dedicated role afterward from a `psql` session connected to `postgres`:

```sql
DROP ROLE mass_mutual_ocr_test;
```
