# MaskHub 2.98.27

Database and web frontend for storing and retrieving silicon chip designs and assemblies with their test plans, measurement data, and analysis.

## Environment Setup

### Repository Setup

First step is always to clone the maskhub repository using HTTPS or SSH and navigate to the project folder.

Using HTTPS:
```bash
git clone https://gitlab.psiquantum.com/hardware/tm/maskhub.git 
cd maskhub
```  

Using SSH:
```bash
git clone git@gitlab.psiquantum.com:hardware/tm/maskhub.git
cd maskhub
```
---------------------

### Installing MaskHub

#### Windows:

1. [Install Python 3.11 or 3.12](https://www.python.org/downloads/)
   - Do not install from the Microsoft Store.
2. [Install uv](https://docs.astral.sh/uv/getting-started/installation/#__tabbed_1_1)
3. Create and activate a virtual environment:
    ```shell
    uv venv env --python=3.11
    source env/bin/activate
    ```
4. Install the necessary packages:
   - Bash or CMD: `uv pip install -e ."[analysis, dev]"`
   - Powershell: `uv pip install -e '.[analysis, dev]'` 

#### macOS:

1. [Install homebrew](https://brew.sh/)

2. Use Homebrew to install the required dependencies for MaskHub:
    ```shell
    brew install python3 postgresql redis graphviz cairo pkg-config freetds krb5
    ```

3. By default, MaskHub uses port 5000, which can clash with macOS's AirPlay Receiver. You can either:

    * **Disable AirPlay Receiver** (recommended):
    Go to System Preferences → Sharing, and uncheck the “AirPlay Receiver” checkbox.

    * **Change MaskHub's port**:
    Set the `FLASK_RUN_PORT` environment variable to use a different port.

4. [Install uv](https://docs.astral.sh/uv/getting-started/installation/#__tabbed_1_1)

5. Create and activate a virtual environment:
    ```shell
    uv venv env --python=3.11
    source env/bin/activate
    ```

6. Install the necessary packages:
   ```shell
   uv pip install -e ."[analysis, dev]"
   ```

#### Debian/Ubuntu:

1. Install the required dependencies for MaskHub:

    ```shell
    sudo apt-get install python3 python3-dev python3-pip graphviz postgresql libpq-dev libcairo2-dev libjpeg-dev libgif-dev pkg-config redis-server freetds-dev libkrb5-dev
    ```

2. [Install uv](https://docs.astral.sh/uv/getting-started/installation/#__tabbed_1_1)

3. Create and activate a virtual environment:
    ```shell
    uv venv env --python=3.11
    source env/bin/activate
    ```

4. Install the necessary packages:
   ```shell
   uv pip install -e ."[analysis, dev]"
   ```

--------------------

### AWS Access Setup

1. [Install awscli](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html).

2. Submit an IT ticket requesting a user with CLI access. 
   Be sure to include a request for an AWS access key ID and secret access key.

    **Analysis Devs**:
    
    Specify your user needs to have the following policy attached: `psi-tmdb_psida-staging_psida-results_staging-tmdb__ReadOnlyAccess`.

    **Core Devs**:
    
    Create an MR to add your aws username to maskhub admins in [aws-core-infrastructure](https://gitlab.psiquantum.com/DevOps_Infrastructure/aws-core-infrastructure/-/blob/master/maskhub.tf?ref_type=heads#L5).

3. After receiving the credentials, configure AWS by running `aws_configure`

    * Enter the access key ID and secret access key you got from IT when prompted.
    * Set the region to `us-west-2`.
    * Leave any other fields blank by pressing enter.

## Analysis Function Configuation (MAAF Developers)

Create the `.env` file by running `touch .env`
add the following to the .env file:
```shell
MASKHUB_DB="postgresql://readonly:porygon@read.maskhub.psiquantum.com/tmdb"
MASKHUB_STORAGE="s3://psi-tmdb"
```

Your environment is now set up to contribute directly to the MaskHub application! 🎉 

## Docker

If you are a core developer, you can skip setting the configurations and run the Docker container to start working with the codebase.

1. Docker expects the `.env` file to exist in the project directory. 
    You can set up a useful configuration once familiar with the codebase by running:
    ```shell
    uv pip install -e ."[dev]" && mh setup-env-file
    ```

2. Run `docker-compose up`

3. Browse to http://localhost:5000

## Contributing 
To learn more about how to contribute to the project and explore in-depth topics, please familiarize yourself with our [contributing documentation](CONTRIBUTING.md).

## Core Devs Quickstart

MaskHub relies on two binaries that can be challenging to install:

* [``pygraphviz``](https://pygraphviz.github.io/documentation/stable/install.html) – Required for rendering the ER diagram. Follow the link to install it. Run `uv pip install ."[docs]"` to see if any issues arise.
* ``pymssql`` – Needed for MES-related development and Microsoft SQL database access.

    * If importing `pymssql` fails after running ``uv pip install ."[mes]"``, try running the commands below and importing it again:

        ```shell
        uv pip uninstall pymssql
        uv pip install --no-binary :all: pymssql --no-cache
        ```

After setting up your environment, you can configure the database and blob storage locations:

```shell
export MASKHUB_DB=<VALID_SQLALCHEMY_DATABASE_URI>       # e.g. sqlite:///$HOME/maskhub.db
export MASKHUB_STORAGE=<S3_OR_LOCAL_PATH>
 ```

To test new features with real data, use read-only credentials instead.

```
export MASKHUB_DB=postgresql://<user>:<password>@<host>/<database>
```  

Start Redis:

```shell
redis-server &
```

Initialize the database:

```shell
mh db create
```

Run the application:

```shell
export MASKHUB_DISABLE_AUTH=True # disable authentication
export FLASK_APP=maskhub/core/startup.py
export FLASK_DEBUG=1
flask run
```

Optionally, start an instance and populate dummy data into the newly-created database in a separate worker while the application is running:

```shell
mh db populate
```

After initial creation of the database, you can run ``mh db rebuild`` which will delete the database on file, create a new one, and populate it. The application must be running for this to work.

## Linting and Formatting

Improperly formatted code will cause the GitLab `lint` job to fail. You can run this command locally to check your code before pushing:

``ruff check``

Most team members use the Ruff autoformatter to automatically correct formatting issues flagged by `ruff`. Ruff can be installed via a VSCode extension or through `pip`.

Pre-commit hooks are a set of checks that run **before** a commit is finalized (when you run ``git commit``). Maskhub is configured to automatically run the `ruff` and the `djlint` linters as well as the Ruff formatter via pre-commit, as long as the hook has been installed using the following commands:

```bash
uv pip install ruff
uv pip install pre-commit
uv pip install djlint
pre-commit install
```

``ruff``, ``djlint`` and ``pre-commit`` are dev dependancies that should have already been installed through the above step ``uv pip install -e ."[dev]"``

If any of the pre-commit steps fail, for example the files being committed are improperly formatted, the commit will fail and display formatting violations.

To bypass the pre-commit hooks, developers can use the ``--no-verify`` flag during the ``git commit`` command:

``git commit -m "Commit message" --no-verify``

## Docs
A rough user guide as well as methods and function documentation can be found on [this webpage](https://maskhub.psiquantum.com/docs/).