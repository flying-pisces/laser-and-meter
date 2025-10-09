# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

MaskHub is a Flask-based database and web application for managing silicon chip designs, test plans, measurement data, and analysis. It's used for tracking integrated circuit chip designs through the fabrication and testing pipeline.

**Key Technologies:**
- Python 3.11/3.12 with Flask 3.x
- SQLAlchemy 2.x for ORM
- PostgreSQL (production), SQLite (local dev)
- Redis for caching
- HTMX for frontend interactivity (minimal JavaScript)
- S3/local filesystem for blob storage
- `uv` for package management
- Dynaconf for configuration management

## Common Commands

### Setup and Installation
```bash
# Create and activate virtual environment
uv venv env --python=3.11
source env/bin/activate  # On Windows: source env/bin/activate (bash) or env\Scripts\activate

# Install dependencies
uv pip install -e ".[analysis, dev]"  # Full install
uv pip install -e ".[dev]"           # Core dev install

# Install pre-commit hooks
pre-commit install
```

### Database Management
```bash
# Create database
mh db create

# Populate with dummy data (app must be running)
mh db populate

# Rebuild database (delete + create + populate)
mh db rebuild

# Database migrations (using flask-migrate)
flask db migrate -m "migration message"  # Generate migration
flask db upgrade                         # Apply migrations
flask db current                         # Check current migration
flask db stamp head                      # Mark DB as up-to-date
```

### Running the Application
```bash
# Start Redis (required)
redis-server &

# Run Flask application
export MASKHUB_DISABLE_AUTH=True
export FLASK_APP=maskhub/core/startup.py
export FLASK_DEBUG=1
flask run  # Runs on http://localhost:5000
```

### Testing
```bash
# Run all tests
pytest

# Run specific test file
pytest tests/test_entities/test_chip/test_chip_crud.py

# Run with coverage
pytest --cov=maskhub
```

### Linting and Formatting
```bash
# Check code with Ruff
ruff check

# Format code with Ruff
ruff format

# Format HTML templates
djlint --reformat maskhub/**/*.html
```

### Docker
```bash
# Setup environment file for Docker
mh setup-env-file

# Start application with Docker
docker-compose up  # Access at http://localhost:5000
```

## Architecture

### Core Philosophy
- **IDs not names**: Always reference objects by their integer primary key (`id`), never by name. Names are mutable and not guaranteed unique.
- **Minimal JavaScript**: Use HTMX for interactivity; write Python and Jinja templates instead of JavaScript where possible.
- **Boring functions over OOP**: Prefer simple functions over complex class hierarchies.
- **API and frontend are separate**: Frontend serves HTML, API serves JSON. Frontend does not consume the API.
- **Offline-first**: Application must run on a laptop without internet connection (with mock data).

### Directory Structure

**Core Application (`maskhub/core/`):**
- `configs/` - Configuration management (Dynaconf)
- `api/` - API infrastructure (v2 and v3)
- `frontend/` - Frontend infrastructure (CRUD, blueprints, views)
- `auth/` - Authentication and authorization
- `search/` - Search functionality
- `startup.py` - Flask app entry point

**Entity Modules (`maskhub/entities/<model_name>/`):**
Each entity (Chip, Wafer, Measurement, etc.) follows this structure:
```
maskhub/entities/<model_name>/
├── __init__.py
├── frontend.py       # Contains class Blueprints(ModelBlueprints)
├── apiv2.py         # Contains class APIEndpoints(ModelAPIv2)
├── apiv3.py         # Contains class APIEndpoints(ModelAPIv3)
└── search.py        # Contains class Search(search.Search)
```

These classes are automatically registered by the application at startup.

**Analysis Functions (`maskhub/analysis_functions/`):**
Analysis functions organized by data level (measurement, die, device, wafer, etc.).

**Database Models:**
- `maskhub/models.py` - All SQLAlchemy models (sacrosanct file - changes are difficult to revert)
- All models inherit from `BaseClass` with auto-incrementing `id` field
- Common mixins: `NameMixin`, `UniqueNameMixin`, `DescriptionMixin`
- Most models have: `id` (int), `name` (str), `description` (text), `meta` (JSONB)

**Scripts:**
- `scripts/maskhub.py` - CLI tool (`mh` command)

**Tests (`tests/`):**
Follow similar structure to `maskhub/` with tests organized by entity and functionality.

### Configuration System

Configuration hierarchy (highest to lowest priority):
1. Environment variables prefixed with `MASKHUB_` (e.g., `MASKHUB_DB`)
2. `.env` file in root directory (variables must have `MASKHUB_` prefix)
3. `MASKHUB_CONFIG` file (if set)
4. `maskhub/core/configs/shared.toml` (defaults)

Key environment variables:
- `MASKHUB_DB` - Database URI (e.g., `sqlite:///path/to/db` or `postgresql://user:pass@host/db`)
- `MASKHUB_STORAGE` - Storage location (S3 bucket or local path)
- `MASKHUB_DISABLE_AUTH` - Disable authentication for local dev
- `FLASK_APP` - Should be `maskhub/core/startup.py`
- `FLASK_DEBUG` - Enable debug mode (1 or 0)

### Important Development Guidelines

**Working with `models.py`:**
- Changes to `models.py` get frozen into the database via migrations - think carefully
- Always use database migrations (never run raw SQL to change schema)
- Read the top comment in `models.py` before making changes
- Keep methods out of model classes - define functions separately instead
- After changing models, generate migration: `flask db migrate -m "description"`

**Entity Development Pattern:**
When creating/modifying entities:
1. Define model in `models.py` (or reference existing model)
2. Create entity folder: `maskhub/entities/<model_name>/`
3. Add `frontend.py` with `Blueprints` class
4. Add `apiv2.py` and/or `apiv3.py` with `APIEndpoints` class
5. Add `search.py` with `Search` class
6. Application automatically registers these at startup

**Pre-commit Hooks:**
- Ruff (linting and formatting)
- DjLint (HTML template formatting)
- Run automatically on `git commit`
- Bypass with `--no-verify` flag if needed

**Line Length:**
- Ruff configured for 140 character line length

## Analysis Functions

Analysis functions are specialized Python functions that process measurement data at different levels (measurement, die, device, wafer, etc.). They're stored in `maskhub/analysis_functions/<level>/` and are automatically discovered and registered by MaskHub.

Each analysis function:
- Takes specific input parameters defined in its signature
- Returns processed data, plots, or metrics
- Can be triggered manually or automatically based on measurement uploads
- Results are cached and versioned

## Testing Notes

- Test database uses SQLite with in-memory option
- Tests use fixtures defined in `conftest.py` files
- `fakeredis` used for Redis mocking in tests
- Line number format in pytest output: `file_path:line_number`
