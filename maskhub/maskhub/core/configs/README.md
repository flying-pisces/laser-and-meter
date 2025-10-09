# Configuration

MaskHub uses [`Dynaconf`](https://www.dynaconf.com/) to manage application settings, ensuring a flexible and hierarchical approach to loading configurations.

## Configuration Initialization
The settings are initialized in [`maskhub/core/configs/__init__.py`](https://gitlab.psiquantum.com/hardware/tm/maskhub/-/blob/master/maskhub/core/configs/__init__.py?ref_type=heads). 
Here is the relevant snippet of code:

```python
CONFIG_FILE = _get_environment_configuration_file()
settings = Dynaconf(
    root_path=str(ROOT_PATH),
    settings_files=[
        "maskhub/core/configs/shared.toml",
        CONFIG_FILE,
    ],
    envvar_prefix="MASKHUB",
    load_dotenv=True,
)
```

This configuration defines the order in which Dynaconf loads settings.

---

## Configuration Hierarchy

### 1. Environment Variables (must be `MASKHUB_` prefixed):
Environment variables prefixed with `MASKHUB_` have the highest priority. 
If specified, they override all other sources.

**Example**: Setting `MASKHUB_SQLALCHEMY_DATABASE_URI` within your integrated terminal ensures this value is used, regardless of its presence in other sources.

--- 

### 2. `.env` File

The application looks for an `.env` file in the root directory. 
This file is ideal for local development and allows you to override specific environment variables. 
All variables in the `.env` file should be prefixed with `MASKHUB_`.

Since the `.env `file is not tracked by Git, it is safe for local customization.

To generate a sample `.env` file with placeholders for all possible application settings, run the following command from the root directory of the repository:

```bash
mh setup-env-file
```

Once generated, simply uncomment and update the variables you wish to override.

Note that even an empty variable in the `.env` file will take precedence over lower-priority sources, which could lead to unintended behavior. 
Therefore, only include variables for which you have specific values.

**Example `.env` file for relevant variables**:
```dotenv
MASKHUB_DB=<VALID_SQLALCHEMY_DATABASE_URI>
MASKHUB_DISABLE_AUTH="true"
MASKHUB_STORAGE=<S3_OR_LOCAL_PATH>
```

--- 

### 3. `CONFIG_FILE`

You can set the `MASKHUB_CONFIG` environment variable to point to a specific configuration file. 
The variables on this file do not require the `MASKHUB_` prefix, allowing you to use straightforward naming.

This method is typically used for staging and production environments. 
For local development, it is recommended to generate and use the `.env` file instead.

If you set the `MASKHUB_ENVIRONMENT` environment variable, the application will initialize with the corresponding configuration file.

---

### 4. Shared Configuration File (shared.toml)

The shared configuration file, located at [`maskhub/core/configs/shared.toml`](https://gitlab.psiquantum.com/hardware/tm/maskhub/-/blob/master/maskhub/core/configs/shared.toml?ref_type=heads), acts as the final fallback for any settings not defined in higher-priority sources.

This file contains default values that ensure the application runs smoothly. 
You are unlikely to override the variables in this file unless you are debugging a pesky issue.

---

## Default Configuration

By default, the application sets the `MASKHUB_CONFIG` variable to [`maskhub/core/configs/local.toml`](https://gitlab.psiquantum.com/hardware/tm/maskhub/-/blob/master/maskhub/core/configs/local.toml?ref_type=heads). 
Combined with `shared.toml`, these files provide baseline application settings.

The application also sets default values for the database, storage location, and test data path for local development if the settings are not provided.

If the application environment is set to `staging` or `production`, it will turn on lambda function calls, as opposed to running the background jobs synchronously.

---

## Gunicorn Configuration

MaskHub uses [`gunicorn`](https://docs.gunicorn.org/en/stable/index.html) for serving the application in staging and production. 
The Gunicorn configuration file is located at [`maskhub/core/configs/gunicorn.conf.py`](https://gitlab.psiquantum.com/hardware/tm/maskhub/-/blob/master/maskhub/core/configs/gunicorn.conf.py?ref_type=heads). 
This file is referenced in the task definitions and ensures the appropriate settings are applied when the application is deployed.
