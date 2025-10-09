Developer reference
-------------------

API
===

MaskHub is divided into an API intended for external clients and one focused on its web-based interface. 
The web-based interface API seldomly uses the external one and its foundations are defined in the `maskhub.crud.Crud class <https://gitlab.psiquantum.com/hardware/tm/maskhub/-/blob/master/maskhub/crud.py>`_.

The API intended for external clients uses two different packages for processing incoming versus outgoing data.

For processing incoming data, it currently uses the ``reqparse.RequestParser`` class that the ``flask-restx`` package provides. 
All of the parsers for incoming data are defined in `parsers.py for specific namespaces <https://gitlab.psiquantum.com/hardware/tm/maskhub/-/blob/master/maskhub/api/v2/measurements/parsers.py>`_. 
This package also provides automatic Swagger documentation.

For processing outgoing data, it uses the ``marshmallow`` package. 
All of the deserializers for outgoing data are defined in `schemas.py for specific namespaces <https://gitlab.psiquantum.com/hardware/tm/maskhub/-/blob/master/maskhub/api/v2/measurements/schemas.py>`_.

To contribute to MaskHub's external REST API, you first need to define a marshmallow schema that generally inherits fields from `MaskHub's main SQLAlchemy data models <https://gitlab.psiquantum.com/hardware/tm/maskhub/-/blob/master/maskhub/models.py>`_. 
Then, add the parsers for incoming data and define the `endpoints for a given namespace <https://gitlab.psiquantum.com/hardware/tm/maskhub/-/blob/master/maskhub/api/v2/measurements/__init__.py>`_.

Semantic Versioning and deployments
===================================

Follow `semver guidelines <https://semver.org/>`_ for versioning. MaskHub uses versioning to reset some of its Redis cache.

After an MR has been approved and merged into master, the CI pipeline will display manual buttons for developers to bump the version number once tests pass:

.. image:: images/developer_intro/bumpversion_buttons.png

Clicking one of the buttons will initiate a child pipeline that performs the following tasks:

1. Pushes a commit to the master branch, which bumps the version
2. Triggers the ``container-push`` job that loads the Docker image from the previous tests and pushes it to AWS ECR
3. Runs a Terraform plan on both the staging and production environments in parallel to the ``container-push`` job
4. If all trigger jobs succeed, the CI successively upgrades migration, infrastructure, and code changes to the staging environment automatically

Once everything is successfully deployed to staging, developers can manually initiate the ``prod-migrate`` job to successively upgrade migration, infrastructure, and code changes to the production environment.

Running background jobs
=======================

Architecture
^^^^^^^^^^^^

At times, developers may introduce features to the application that require significant computational resources or result in delays in the application's responsiveness, which can affect the user experience. 
Developers can define jobs to be executed on a backend driven by microservices, instead of burdening the application with these resource-intensive tasks. 
The image below depicts the architecture MaskHub strives to follow.

.. image:: images/developer_intro/broader_lambda_jobs_architecture.png

In this architecture, users send messages through the application to AWS queues.
The queues trigger individual Lambda functions to perform specific tasks. 
Each function is decoupled from one another, with no overlap of tasks or shared queue, and inititiates their own application context that enables independent interaction with the database and application. 
The image below illustrates the individual components of each Lambda function:

.. image:: images/developer_intro/individual_lambda_architecture.png

Continuous deployment
^^^^^^^^^^^^^^^^^^^^^

As developers commit code to the repository, the ``containerize`` job on Gitlab builds a Docker image with the latest changes and all necessary dependencies, which is then pushed to AWS ECR. 
Each Lambda function points to the latest image. 
In addition to the image, the Lambda functions have access to pull AWS secrets, have their own API token specified in the configuration, can commit sessions to the RDS instances, and push logs to AWS CloudWatch.

This approach enhances portability and simplifies the deployment process, allowing developers to easily update functionality while minimizing disruptions to the existing infrastructure. 
As Lambda handlers are updated, CI triggers the ``staging-infra-apply`` and ``prod-infra-apply`` jobs to ensure lambdas have access to the latest code.

New background job example
^^^^^^^^^^^^^^^^^^^^^^^^^^

To create a new background job, developers need to make use of the ``enqueue_or_trigger`` and ``set_progress`` functions in the `jobs module <https://gitlab.psiquantum.com/hardware/tm/maskhub/-/blob/master/maskhub/jobs.py>`_.

Below is an example of developing a job that sets a particular measurement's ``is_bad`` flag to true::

  from maskhub import models
  from maskhub.jobs import (
    enqueue_or_trigger,
    set_progress
  )


  def set_measurement_to_bad(measurement_id: int, job_id=none):
     set_progress(0, "Loading measurement", job_id)
     measurement = (
      models.Measurement.query
      .filter(models.Measurement.id == measurement_id)
      .one()
     )

     if not measurement.is_bad:
      data.is_bad = True
      models.db.session.add(data)
      models.db.session.commit()

    set_progress(100, "Done", job_id)
  

  def trigger_set_bad_measurement_job(measurement):
    job_type = models.CloudJobType.storage.value
    
    meta = {
      "measurement_id": measurement.id,
      "job_type": job_type,
      "target_model": models.Measurement.model_name
    }

    jobs.enqueue_or_trigger(
      function=_set_measurement_to_bad,
      args=(measurement.id),
      description=f"Set bad flag on measurement {measurement.id}",
      meta=meta
    )

Assuming the above function is integrated somewhere a ``models.Measurement`` object is accessible, then it is enough to trigger a job locally and use for testing. 
A couple of additional steps are needed to have CI generate a Lambda function.

1. Add a handler in a specific folder and wrap it with the ``@lambda_background_job`` decorator. 
For the above example, we would add the following script under ``maskhub/lambdas/app_storage/set_measurement_to_bad.py``::
  
  from maskhub.<path_to_function> import set_measurement_to_bad
  from maskhub.lambdas import lambda_background_job
  

  @lambda_background_job(logger_name=__name__)
  def lambda_handler(message_body, job_id):
    measurement_id = message_body["measurement_id"]
    set_measurement_to_bad(measurement_id, job_id=job_id)


2. Specify the Lambda function and corresponding queue creation within the ``terraform/`` directory. Follow this `example <https://gitlab.psiquantum.com/hardware/tm/maskhub/-/blob/master/terraform/event_lambda_functions.tf>`_ but pass it your Lambda function name, configuration, and handler directory.

3. Add the core Lambda function name to the ``ENABLED_LAMBDA_BACKGROUND_FUNCTIONS`` list in the relevant environment configuration class.

.. important::
  Lambda jobs need explicit triggers. These triggers can be any of the following types:

  a. A frontend endpoint that is manually triggered by the user (i.e., ``trigger_run_heuristics_job`` in `run frontend <https://gitlab.psiquantum.com/hardware/tm/maskhub/-/blob/master/maskhub/frontend/run.py>`_).
  b. An API endpoint triggered automatically (i.e., ``JobTestResource`` in `API V2 endpoints <https://gitlab.psiquantum.com/hardware/tm/maskhub/-/blob/master/maskhub/api/v2/__init__.py>`_)

Guidelines
^^^^^^^^^^

* Separate the job function from its trigger function to make it as modular as possible.
* Give the job function a descriptive unique name via the ``description`` parameter. Lambda handler and job function must be named the same.
* Do not add a Lambda function to the ``Local`` or ``Testing`` configuration classes,
  you can test them by setting ``MASKHUB_ENVIRONMENT`` instead.
* Do not deploy a Lambda function call to production without testing it in staging.
* Add your function to the terraform file that creates the SQS queue and corresponding Lambda
  ``terraform/lambda_functions.tf``.
* Name the python script located in the ``maskhub/lambdas`` directory that makes
  the handler call ``<function_name>.py`` for easy tracability.
* Add unit tests for queue triggers and simple Lambda handler call verification under
  ``maskhub/tests/test_lambdas/test_<function_name>.py`` - the job function
  can be comprehensively tested elsewhere.
* Recall that for Lambda functions there is tradeoff on computational expenditure,
  total runtime, and uptime based on the ``memory_size`` set. It might require
  additional tinkering to get the desired performance.

.. note::
  Use the `lambdas Terraform module <https://gitlab.psiquantum.com/hardware/tm/maskhub/-/tree/master/terraform/lambdas>`_ to ensure queues and functions have all the neccessary permissions and trigger successfully in the respective environment.

Running background jobs locally
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

When running background jobs in a local development server, the jobs will by default run synchronously. Flask will block while the job is running. We had to remove RQ because it was throwing segfaults on macOS and hasn't been supported for years.

Job configuration settings
^^^^^^^^^^^^^^^^^^^^^^^^^^

The Lambda functions interact with three configuration parameters in the staging and production environments:

.. list-table:: 
   :width: 100%
   :header-rows: 1

   * - Variable Name
     - Purpose
   * - LAMBDA_API_TOKEN
     - Token to use to interact with MaskHub's API (full ADMIN permissions to every project)
   * - ENABLED_LAMBDA_BACKGROUND_FUNCTIONS
     - List of functions to trigger messages for dedicated SQS queues instead of evaluating them in-app
   * - ENVIRONMENT
     - Helps application determine whether to send messages to the staging or production version of the function's SQS queue 

To learn more about how these functions and settings differ and behave within the application, you can follow these repository paths:

  * `Job wrapping module <https://gitlab.psiquantum.com/hardware/tm/maskhub/-/blob/master/maskhub/jobs.py>`_
  * `Lambda utility functions <https://gitlab.psiquantum.com/hardware/tm/maskhub/-/blob/master/maskhub/lambda_utils>`_
  * `Lambda handlers <https://gitlab.psiquantum.com/hardware/tm/maskhub/-/tree/master/maskhub/lambdas>`_

.. note::
  Developers can easily distinguish whether or not the application is running in a Lambda context using ``current_app.is_lambda_context``, which is set when a Lambda is initialized.

Tracking
^^^^^^^^
Application users can track Lambda jobs following the ``/cloudjob/search`` application URL path.

Scheduled batch jobs
====================
By leveraging the lambdas Terraform module, you can also configure lambda functions to run on a schedule. 
These jobs are reserved for tasks that are not typically handled by the server or application, such as updating database views or cleaning database tables. 

All you need to do is set the ``scheduled_function`` variable to ``true`` and define a ``schedule_expression`` variable which denotes the cadence at which the function should run (see `cloudwatch events schedule expressions <https://docs.aws.amazon.com/lambda/latest/dg/services-cloudwatchevents-expressions.html>`_). 

Click `here <https://gitlab.psiquantum.com/hardware/tm/maskhub/-/blob/master/terraform/scheduled_lambda_functions.tf>`_ to see all scheduled lambda functions that run for MaskHub.

.. important::
  If creating a view, you must first create the view for both the staging and production databases and separately grant access to the ``readonly`` user in both environments.

Analysis Functions
==================

.. _analysis-functions-format:

Analysis Functions Format
^^^^^^^^^^^^^^^^^^^^^^^^^

Each analysis function should return an instance of the following named tuple:

.. automodule:: maskhub.analysis_functions.format
   :members:
   :exclude-members: output, summary_plot, meta, supplementary_plots, is_bad, is_por, measurement_id, device_id, device_group_id, die_id, run_id, wafer_id, lot_id, mask_id, subassembly_id, report_contents, dataset_id, device_id, device_group_id, attachment_id

Aggregation analyses will typically access :code:`output` fields to aid in reporting of metrics.

Developing Analysis Functions
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

.. warning::
  Make sure that your function adds sufficiently different functionality to be considered an independent analysis. 
  Communicate your intention to add an analysis with other developers as there may be some overlap with the existing functions and a modification may be more appropriate.

To create a new analysis, you will need to add python functions within the :code:`maskhub.analysis_functions` submodule. 
The submodule is organized according to the different trigger models that you may use. 

.. important::
   Analysis functions are NOT globally unique, but they ARE unique to a specific target model, which means you cannot define two functions with the same name for a given target model. 

   To build analysis functions to act on measurement data, it is recommended to write SQLAlchemy queries (see `docs <https://docs.sqlalchemy.org/en/14/orm/query.html>`_) to load the data. 
   Users must be familiar with the `TMDB data model <schema.html>`_. 
   Typically, an analysis function will not span more than the following data tables:

     - models.Measurement
     - models.Device
     - models.Cell
     - models.device_device_group_association (access columns using ``.c.<column_name>``)
     - models.DeviceGroup
     - models.Die
     - models.Run
     - models.Wafer
     - models.Lot
     - models.Mask
     - models.Analysis (for high-level analysis)

Here are the steps to get you started (you want a 3.11 python/conda environment).

1. **Repository setup:** Clone MaskHub repository and navigate to folder

  .. code-block:: bash

    git clone https://gitlab.psiquantum.com/hardware/tm/maskhub.git
    cd maskhub

2. **Installation and dependencies:** Create a virtual environment and install MaskHub and its dependencies.

  .. code-block:: bash

    conda create -n maskhub_env python=3.11 -y
    conda activate maskhub_env
    conda install pycairo uv -y
  
Install package on Windows:

    .. code-block:: bash

      uv pip install -e .[analysis, dev]

Install package on MacOS:

    .. code-block:: bash

        uv pip install -e .'[analysis, dev]'

3. **Development location:** Create a jupyter notebook or python script in the folder you wish to add an analysis function (for example, :code:`maskhub/analysis_functions/measurement`).

  .. note::
    The top-level folder has modules with generic names that might cause conflict with package imports.

4. **Environment:** At the top of the notebook or python script, import the following to set up your application and environment variables:

  .. code-block:: python

    %load_ext autoreload
    %autoreload 2
    import os

    os.environ["MASKHUB_DB"] = f"postgresql://{username}:{password}@read.maskhub.psiquantum.com/tmdb"
    os.environ["MASKHUB_STORAGE"] = "s3://psi-tmdb"

  .. important::
    Please request :code:`username` and :code:`password` from the developers. 
    **NEVER** submit an MR with visible credentials.

    You do not need these lines of code when comitting your code to the repository.

5. **Initialize app:**

  .. code-block:: python

    from maskhub import create_app
    # Newer Mac OS's Jupyter kernels are incompatible with interactive plots
    %matplotlib widget
    app = create_app()
    context = app.app_context().push()
  
  .. note::
    Pushing the app context will cause database transactions to roll back if there are query errors. 
    To avoid having to constantly restart your kernel, you can test your query logic in a with statement:

    .. code-block:: python

      with app.app_context():
          # query logic here

6. **Implementation:** Create your function. 
   Here is an example of such a function, which calculates the average value of a column in some measurement and checks if the measurement device group belongs to some pre-specified list of device group name options:

  .. code-block:: python

    import matplotlib.pyplot as plt
    import pandas as pd
    from maskhub import models
    from maskhub.analysis_functions.format import AnalysisFunctionOutput
    from maskhub.analysis_functions.measurement.utils import measurement_to_dataframe
    from maskhub.analysis_functions.utils.plotting import (
        matplotlib_fig_dict_to_png_dict,
        matplotlib_fig_to_png
    )
    from maskhub.analysis_functions.wrapper import validate_analysis_function_result
    from matplotlib.figure import Figure


    def _matches_device_group_names(measurement_id: int, device_group_names: list[str]) -> bool:
        measurement_query = (
            models.Measurement.query
            .join(models.Device)
            .join(models.device_device_group_association)
            .join(models.DeviceGroup)
            .filter(models.Measurement.id == measurement_id)
        )

        if device_group_names:
            measurement_query = measurement_query.filter(models.DeviceGroup.name.in_(device_group_names))

        return True if measurement_query.one_or_none() else False


    def _plot_column_values(column_data: pd.Series) -> Figure:
        fig = plt.figure(figsize=(6.4, 4.8))
        plt.plot(column_data)
        plt.title("Column Line Plot")
        plt.close()

        return fig


    def _plot_column_hist(column_data: pd.Series) -> Figure:
        fig = plt.figure(figsize=(6.4, 4.8))
        plt.hist(column_data)
        plt.close()

        return fig


    def device_group_column_mean(
      measurement_id: int,
      col_name: str = "",
      device_group_names: list[str] = [],
    ):

      if not _matches_device_group_names(measurement_id, device_group_names):
          raise LookupError("Measurement is not measured on any of the specified device group names.")

      measurement = models.Measurement.query.get(measurement_id)
      measurement_data = measurement_to_dataframe(measurement)

      mean_value = measurement_data[col_name].mean().astype(float)
      summary_plot = (
          matplotlib_fig_to_png(_plot_column_values(measurement_data[col_name]))
      )
      supplementary_plots = (
          matplotlib_fig_dict_to_png_dict({"Column Histogram": _plot_column_hist(measurement_data[col_name])})
      )

      return AnalysisFunctionOutput(
          output={'mean': mean_value},
          meta={"device_id": measurement.device.id},
          summary_plot=summary_plot,
          supplementary_plots=supplementary_plots,
          measurement_id=measurement_id
      )

7. **Usage:** Next, verify and run the function as follows:

  .. code-block:: python

    from maskhub.analysis_functions.wrapper import validate_analysis_function_result
    
    result = device_group_column_mean(
      measurement_id=4382936,
      col_name="optical_power_dBm",
      device_group_names=["STANDALONE_SPLITTER_WITH_GC_COUPLER_BLOCK_TB4"]
    )

    validate_analysis_function_result(result)

  If the validation passes, then you should be good to go! 
  You can visualize your function plots by accessing :code:`result.show_summary_plot()` and :code:`result.show_supplementary_plots()`. 

  .. note::
    The recommended figure size for plots on MaskHub is a width of 6.4 and a height of 4.8 inches, respectively. 
    A figure can contain more than one plot by using subplots.

8. **Activating Function:** Once you have tested your function in a jupyter notebook, you can add your function as a python script into ``maskhub/analysis_functions/{model_name}`` where ``model_name`` denotes the model your analysis function will be triggered on. 
   In the ``__init__.py`` file, you need to import your function and add it to the ``FUNCTIONS`` list.

  .. important::
    If an analysis function has not been created yet for that model, you would need to add a new folder as well as the function lookup to its initialization file. 
    Then, you would need to import the model functions in ``maskhub/analysis_functions/__init__.py`` and add them to ``MODEL_FUNCTION_MAPPING``.

9. **Tests:** The next step is to test your analysis function. 
   In MaskHub, you want to add a test to :code:`tests/test_analysis_functions/functions/test_{model_name}_functions.py`.  
   For the new analysis function, add the function, args, kwargs, and output to the ``FUNCTION_PARAMETERS`` dictionary. 
   You can access your function output by running:

  .. code-block::

    result._asdict()["output"]

  .. note::
    If your test case works with the default kwargs, you can pass an empty dictionary :code:`dict()`. 

    If your output is too long, consider adding a :code:`.json` file under :code:`test_data/analysis_functions/{model_name}/{module_name}.json`. 
    See example `file <https://gitlab.psiquantum.com/hardware/tm/maskhub/-/blob/master/test_data/analysis_functions/die/ivrsqda2.json>`_ and `test code <https://gitlab.psiquantum.com/hardware/tm/maskhub/-/blob/master/tests/test_analysis_functions/functions/test_die_functions.py>`_.

10. **Add function docstring:** You must document your functions so others understand how they can be used. 
    This means following Google-style documentation for your analysis function (see `Google style guide <https://google.github.io/styleguide/pyguide.html>`_). 
    A template for documenting your function is below:

    .. code:: python
    
      """
      The main routine. Takes spectrumIV data by applying tuning power to the source and extracts FSR / peak position.

      Args:
          measurement_id (int): Measurement ID to run this function.
          target_wavelength_m (float): pump wavelength in meters.
          plot_result (bool): plot resonance position vs tuning power.
          plot_spectra (bool): plot intermediate peak fitting results on each of the spectra.
          min_dP (float): minimum tuning power step size that good.

      Returns:
          The Analysis output given the measurement id.

          The :code:`output` fields is specified as follows:

          :code:`output`: ::

              {
                  'tuning_power_W': list,             # for a x-step spectrumIV, we will have x tuning powers
                  'resonant_wavelengths_m': list,     # for each sweep, we get a list of founded resonance peaks
                  'tracked_resonances_m': list,       # the lowest wavelength real or virtual peak of each sweep 
                  'phase_offset_rad': float,          # the phase offset from the neareat peak to the target
                  'wl_offset_m': float,               # the distance we need to tune the wavelenth
                  'fitting_residuals_nm': float,      #shows the fitting resudual, can indicate if the fitting is bad.
                  'tuning_efficiency_rad_W': float,   # the calculated tuning efficiency in rad/W, usually 300-400
                  'tuning_efficiency_nm_W': float,    # the calculated tuning efficiency in nm/W
                  'target_wavelength_m': float,       # target wavelength, an input value
                  'expected_tuning_power_W': float,   # the power we need to apply in order to tune the peak to target wl
                  '_2pi_power_W': float,              # the power to do 2-pi tuning
                  'FSR_Hz': list,                     # the FSR in each applied tuning power
              }
      """

11. **Update MaskHub documentation:** Add the following to :code:`maskhub/doc/analysis_functions.rst`:

    .. code-block:: rst

      ---------------
      Function Header
      ---------------

      .. automodule:: maskhub.analysis_functions.<target_model>.<module_name>
        :members:
    

    .. important::
      This will try to import all functions within the module. 
      To avoid redundant documentation, consider utilizing hidden functions for everything except the core analysis function. 

      Verify documentation on Windows:

      .. code-block:: bash

          sphinx-build doc doc/_build
          start .\doc\_build\analysis_functions.html

      Verify documentation on Ubuntu:

      .. code-block:: bash

          make html -C doc
          open doc/_build/html/analysis_functions.html

      You will have to re-run the sphinx-build or make command every time you change the docs and refresh the page as needed.

12. **Create merge request:** Create a merge request with your changes in a branch and assign one of the main developers as a reviewer.

Submitting Analysis through the API
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

To support fast iteration and lightweight workflows, MaskHub's API allows direct submission of analysis results — no packages, commits, or deployment needed. 
This is ideal for exploratory or non-deployable outputs (e.g. estimator fits).

To stay consistent with the analysis structure, include the following fields in your API call:

* function_name: str — Identifier for the analysis type.
* target_model_name: str —  Name of the model the analysis is attached to (e.g. "run").
* target_model_id: str — ID of the model instance.
* parameters: str — JSON string of input parameters.
* result: str — JSON string with output values, matching the expected :ref:`analysis-functions-format` structure (excluding plotting arguments).
* files: list[tuple[Literal["files"], tuple[str, io.BytesIO]]] — One or more plot files. One must be named "summary_plot".
* software_name: Optional[str] — Name of the software used. Defaults to "maskhub".
* version: Optional[str] — Required if software_name is given.

Below is an example of an analysis that extracts and visualizes key parameters from the PNRD initialization config of a specific run, then posts the results and summary plots to the MaskHub API:

.. code-block:: python

  import json
  import matplotlib.pyplot as plt
  import numpy as np
  import requests
  from io import BytesIO

  # Constants analysis uses to push
  RUN_ID = 9024
  MEASUREMENT_IDS = [1831907, 1831906, 1831905, 1831904, 1831903]
  API_BASE = "https://beta.maskhub.psiquantum.com/api/v2"
  API_KEY = "<ADMIN_API_KEY>"  # Replace with your actual API key
  
  # Fetch run configuration
  response = requests.get(f"{API_BASE}/runs/{RUN_ID}")
  pnrd_init = response.json()["config"]["pic_config"]["pnrd"]["init"]
  
  # Flatten and normalize config values
  filtered_vals = {
    k: v if isinstance(v, (int, float)) else list(v.values())[0]
    for k, v in pnrd_init.items()
    if not isinstance(v, str)
  }
  sum_result = {
    k: sum([vi for vi in v if vi]) if isinstance(v, (list, tuple)) else v
    for k, v in filtered_vals.items()
  }
  
  # Simple plot 1: Physical Parameters
  phys_keys = ['voltage_limit', 'current_limit_a', 'switching_current', 'contact_resistance']
  phys_vals = [sum_result[k] for k in phys_keys]
  
  plt.figure(figsize=(8, 5))
  plt.bar(phys_keys, phys_vals, color='skyblue')
  plt.yscale('log')
  plt.title('PNRD Physical Parameters')
  plt.grid(True, which='both', linestyle='--')
  plt.tight_layout()
  physical_img = BytesIO()
  plt.savefig(physical_img, format='png')
  physical_img.seek(0)
  plt.close()
  
  # Simple plot 2: Thresholds and Criteria
  crit_keys = ['detector_rt_iv_analysis_criteria', 'detector_switching_current_criteria']
  crit_vals = [sum_result[k] for k in crit_keys]
  plt.figure(figsize=(8, 5))
  plt.bar(crit_keys, crit_vals, color='orange')
  plt.title('PNRD Thresholds and Criteria')
  plt.grid(True, linestyle='--', axis='y')
  plt.tight_layout()
  criteria_img = BytesIO()
  plt.savefig(criteria_img, format='png')
  criteria_img.seek(0)
  plt.close()
  
  # Prepare upload
  files = [
    ("files", ("summary_plot", physical_img)),
    ("files", ("criteria_bar_plot", criteria_img)),
  ]
  payload = {
      "function_name": "unpack-pnrd-config",
      "software_name": "demo-analysis-post",
      "version": "0.0.1",
      "result": json.dumps({
          "output": sum_result,
          "meta": {"measurement_ids": MEASUREMENT_IDS}
      }),
      "parameters": json.dumps({"run_id": RUN_ID}),
      "target_model_name": "run",
      "target_model_id": RUN_ID,
  }
  
  headers = {"X-API-KEY": API_KEY}
  response = requests.post(f"{API_BASE}/analysis", data=payload, files=files, headers=headers)
  analysis_id = response.json()["id"]

.. note::
  Analyses submitted via the API will have the ``is_api_submission`` flag set to ``True``.

Authentication
==============

MaskHub can connect to an OAuth provider to authenticate users. No user credentials are stored in the MaskHub database.  
Authentication is used to enable tracability and granular permissions, for example with measurement data and projects.  In production, we will use Okta as an identity provider. 

To see a working example, take a look at ``docker-compose-keycloak.yml``.
You can get a development instance with authentication backed by Keycloak as follows::

    $ docker-compose -f docker-compose-keycloak.yml up -d

This will spin up a Keycloak instance additionally to the normal docker setup. Keycloak is then reachable at ``http://localhost:8080/auth``.  The login credentials can be found in the docker-compose file. Defaults are:

.. code-block:: none

    user: psiq
    password: psiq@123

The Keycloak instance loads a realm with two users:

.. code-block:: none

    user: maskhub_admin
    password: test
    roles: admin, user

    user: maskhub_user
    password: test
    roles: user

Disaster Recovery
=================

Developers regularly update database records for a variety of reasons, including correcting user errors and preparing data for testing and analysis.

The method of updating the database (e.g. Alembic, python scripts, manual SQL queries) is a matter of preference. 
However, any errors made during the update process can result in significant problems. 
To recover the RDS database instance to a specific point in time `follow the RDS restoration user guide on AWS <https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_PIT.html>`_.

After completion, you will be taken to the RDS database navigation page where you can observe the creation of your recovery database.

When the database is successfully created and available, you can either connect to it (by using its endpoint as a host) to resolve any issues or switch to it entirely by changing the MaskHub secrets used for its configuration.

Module reference
================

Below is automatically generated documentation for some of the modules that you might encounter if writing code for MaskHub.

Joins
^^^^^

.. automodule:: maskhub.joins
    :members:

Links
^^^^^

.. automodule:: maskhub.links
    :members:


Search
^^^^^^

.. automodule:: maskhub.core.search
    :members:


Jobs
^^^^

.. automodule:: maskhub.jobs
    :members:


API
^^^

.. automodule:: maskhub.core.api.v3.crud
    :members:

.. automodule:: maskhub.core.api.v3.namespace
    :members:
