MaskHub v2.98.27
====================

Database and web frontend for storing and retrieving silicon chip designs along with their corresponding measurement data and analysis.

Here are some of the object categories that the system can work with:

* Raw measurement data in Parquet or JSON format
* Metadata concerning dies, wafers and wafer lots
* Metadata concerning semiconductor process steps
* GDS files containing designs for chips
* GDS metadata, such as design parameters of a cell
* Manifests describing devices and groups of devices on a chip

Maskhub allows these objects to be linked together to record connections between things. It can be used via a web frontend, programmatically via an HTTP API, or by talking directly to the database backend.

MaskHub runs on top of a regular PostgreSQL relational database and is built to handle all of the above at wafer-scale (millions of measurements).  The tool is in active development at `<http://gitlab.psiquantum.lan/hardware/tm/maskhub>`_. Please log bugs or feature requests through the issue tracker.

To get data out of Maskhub, we recommend either `maskhub_sql_client <https://gitlab.psiquantum.com/hardware/maskhub_sql_client>`_, which is a lightweight object-oriented interface to the database and API, or `basil <https://gitlab.psiquantum.com/architecture/sysarch/basil>`_, which provides higher-level functions for data analysis.


Where next
------------

.. toctree::
   :maxdepth: 1

   user_intro
   analysis_functions
   searching
   schema
   analysis_views
   api
   account
   production_env
   developer_intro
   unpopular_tables
   wafer_submission
