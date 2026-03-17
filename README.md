# zenpulse

Standalone Django analytics application for ZenHub + GitHub + Excel performance reporting.

## Quickstart

1. Create and activate Python 3.12+ virtual environment.
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Copy environment file:
   ```bash
   cp .env.example .env
   ```
4. Export environment variables (or use a loader):
   ```bash
   set -a; source .env; set +a
   ```
5. Run migrations:
   ```bash
   python manage.py makemigrations
   python manage.py migrate
   ```
6. Create admin user:
   ```bash
   python manage.py seed_demo_admin --username admin --password admin123 --email admin@example.com
   ```
7. Configure repository defaults:
   ```bash
   python manage.py create_default_repo_config
   ```
8. Start server:
   ```bash
   python manage.py runserver
   ```

## Core commands

- `python manage.py sync_all_sources`
- `python manage.py import_excel`
- `python manage.py recompute_snapshots`
- `python manage.py backfill_snapshots --start-date 2026-01-01 --end-date 2026-01-31`

## Token scope guidance

GitHub fine-grained PAT for `G4-AURA/Entrega-S1` should include:

- Metadata: Read
- Contents: Read
- Issues: Read
- Pull requests: Read

ZenHub requires a personal API key for GraphQL access.
