Production Environment
----------------------

Servers & databases
===================

.. list-table:: 
   :width: 100%
   :header-rows: 1

   * - Domain
     - Purpose
   * - ``maskhub.psiquantum.com``
     - Production server (EC2: ``i-050f44e97742c52bf``)
   * - ``beta.maskhub.psiquantum.com``
     - Staging server  (EC2: ``i-02426a222c5f97112``)
   * - ``sql.maskhub.psiquantum.com``
     - Production RDS Postgres database instance 
   * - ``read.maskhub.psiquantum.com``
     - Read-Only replicas for RDS Postgres database instance
   * - ``maskhub-staging.cw7zqrdvsqsn.us-west-2.rds.amazonaws.com``
     - Staging RDS Postgres database instance

Read-replica architecture is as follows:

.. image:: images/environment/database_architecture.png


Monitoring
==========

How do we monitor Data Platform apps that are critical to MaskHub's data upload process?
The documentation and setup for the other servers will move to dedicated repositories over time.

Links
~~~~~

- `Grafana Dashboards <https://grafana.psiquantum.com/dashboards/f/pYOtX8n4z/data-platform?query=>`_

Configuration
~~~~~~~~~~~~~

.. list-table::
   :width: 100%
   :header-rows: 1

   * - Server
     - Documentation
     - Promtail Summary
   * - MaskHub
     - `Server Documentation <https://maskhub.psiquantum.com/docs/production_env.html>`_
     - Relevant systemd services and ``/var/log/maskhub/flask-wsgi.log``
   * - Prefect Server
     - `Confluence Documentation <https://psiquantum.atlassian.net/wiki/spaces/PsiDP/pages/1097466230/Server+Configuration>`__
     - Relevant systemd services, Docker Container logs (prefect runs as docker-compose), and ``/var/log/psiq/*.log``
   * - Dask Scheduler
     - `Confluence Documentation <https://psiquantum.atlassian.net/wiki/spaces/PsiDP/pages/2633007117/Dask>`__
     - Relevant systemd services
   * - Dask Worker
     - `Confluence Documentation <https://psiquantum.atlassian.net/wiki/spaces/PsiDP/pages/2633007117/Dask>`__
     - Relevant systemd services, ``/var/log/psida/*.log``, and ``/var/log/psiq/*.log``
   * - JupyterHub
     - `Confluence Documentation <https://psiquantum.atlassian.net/wiki/spaces/PsiDP/pages/1727759313/Jupyterhub+Setup>`__
     - None

Grafana Setup
~~~~~~~~~~~~~

Each server publishes Node Exporter metrics for Prometheus and streams logs to Loki with Promtail.
They are configured using the Ansible playbook in the `Maskhub Project's <https://gitlab.psiquantum.com/hardware/tm/maskhub>`_ monitoring folder.

1. (Initial Setup) Run these commands on an Ubuntu environment with SSH config for each server in ``hosts.yaml``:

.. code-block:: none

   sudo apt update
   sudo add-apt-repository -y --update ppa:ansible/ansible
   sudo apt install -y ansible

2. ``cd monitoring``
3. ``ansible-galaxy install -r requirements.yml``
4. ``ansible-playbook -i hosts.yml playbook.yml``

  - `prometheus-scrape-configuration.yam <https://gitlab.psiquantum.com/DevOps_Infrastructure/observability/-/blob/main/terraform/prometheus-scrape-configuration.yaml?ref_type=heads>`_ configures prometheus to scrape 9101 and 9102 for metrics.

Logz.io Setup
~~~~~~~~~~~~~

- Each server has a metricbeat.service and a filebeat.service. Both are disabled in favor of Grafana.

UNIX users
===================

The admin UNIX user is called ``admin`` on both servers. The user which runs the MaskHub application is called ``mh``. Both servers have passwordless ``sudo``.

Filesystem
===========

The production environments run MaskHub as a WSGI app via Apache.
In both the production and staging environments, the files of interest are as follows:

.. list-table:: 
   :width: 100%
   :header-rows: 1

   * - File
     - Purpose
   * - ``/srv/maskhub``
     - Contains source code and git repository for the application
   * - ``/srv/maskhub/config``
     - Contains configuration files for Apache
   * - ``/srv/maskhub/config/000-maskhub.conf``
     - Apache configuration for production server
   * - ``/srv/maskhub/config/000-maskhub-staging.conf``
     - Apache configuration for staging server
   * - ``/srv/maskhub/config/application.wsgi``
     - WSGI configuration, instantiates the app from Python

AWS S3 credentials are somehow magically inserted into the server, no need to set them anywhere.
