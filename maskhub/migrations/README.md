# Migrations

Database schema updates should **never** be run directly with SQL commands. 
[`flask-migrate`](https://flask-migrate.readthedocs.io/en/latest/) provides a convenient and lightweight interface for managing database schema changes using [`alembic`](https://alembic.sqlalchemy.org/en/latest/tutorial.html).

Configuration for migrations on MaskHub are found on the scripts within the [migrations folder](https://gitlab.psiquantum.com/hardware/tm/maskhub/-/tree/master/migrations/?ref_type=heads) and [`maskhub/migrate.py`](https://gitlab.psiquantum.com/hardware/tm/maskhub/-/blob/master/maskhub/core/migrate.py?ref_type=heads).

## Workflow for Schema Changes

1. **Modify `models.py`:**
   - Make changes to your model tables in [`maskhub/models.py`](https://gitlab.psiquantum.com/hardware/tm/maskhub/-/blob/master/maskhub/models.py?ref_type=heads) on a separate branch.
   - If not changing table schemas, you can skip this step.

2. **Set the database environment variable:**
   - Point `MASKHUB_DB` to the staging or production database.
        ```
        MASKHUB_DB=postgresql://<username>:<password>@<domain>/<database>
        ```
   This allows `alembic` to compare the pointed database schema with your local sqlite database changes.

3. **Generate a migration script:**
   - Run `flask db migrate -m "<message>"` to create a migration script based on deviations from `models.py`.
   - Run `flask db revision -m "<message>"` to create a blank migration script (useful for creating new views).

   Both commands create a new file in [`migrations/versions`](https://gitlab.psiquantum.com/hardware/tm/maskhub/-/tree/master/migrations/versions?ref_type=heads) with a unique hash.

4. Unset or set the database environment variable back to your local sqlite database

5. **Submit for review:**
   - Add the migration script to your merge request. 
     * The test pipelines will run `flask db upgrade -x dry-run` on both staging and production databases to simulate the migration. 
     If it fails, your pipeline will fail. 
     If it succeeds, your pipeline will pass and the migration will rollback.

**Note:** Only include one migration per merge request. Be careful when running a migration as you will need full access to the database!

## Troubleshooting Failed Migrations

Migrations can fail for various reasons, such as the database not aligning with the latest schema changes. 
In these situations, it may be necessary to run a script to make the database backward-compatible before proceeding with the migration.

Often, another team member may have deployed a migration before you, rendering the targeted revision invalid. 
In such cases, you will need to rebuild your local sqlite database and recreate the migration.

## Useful Commands

Most commands can be found in the [`alembic` documentation](https://alembic.sqlalchemy.org/en/latest/tutorial.html). 
Replace `alembic` with `flask db` for the commands to work.
Here are some particularly helpful commands.

- **Create migration from table schema changes**:
  ```
  flask db migrate -m "<message>"
  ```

- **Create new blank migration for views**:
  ```
  flask db revision -m "<message>"
  ```

- **Run any command as a dry-run**:
  ```
  flask db <command> -x dry-run
  ```

- **Check current database migration:**
  ```
  flask db current
  ```

- **Point database to latest migration:**
    ```
    flask db stamp head
    ```

- **Upgrade to the next chain of migrations:**
    ```
    flask db upgrade
    ```

- **Upgrade up to a specific revision:**
    ```
    flask db upgrade <revision_id>
    ```

- **Downgrade to the last migration**
  ```
  flask db downgrade
  ```
