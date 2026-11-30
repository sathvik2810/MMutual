# Backend Python and tests

- Use the project's existing Python 3.11.9 virtual environment. From this directory, run tests with `.\.venv311\Scripts\python.exe -m pytest ...`.
- Do not substitute a different Python version or recreate `.venv311` when its base interpreter is unavailable. Confirm that Python 3.11.9 is installed, then repair the venv using that installation.
- If the sandbox cannot access that installed interpreter, request an escalated run for the exact read-only Python or pytest command. Keep the working directory at `apps/backend` and never broaden a requested test selection.
- Do not run migrations, seed scripts, or commands that write to PostgreSQL as part of ordinary test verification. Live PostgreSQL integration scenarios require an explicitly isolated test database and `MERIDIAN_ENABLE_POSTGRES_INTEGRATION_TESTS=1`.
