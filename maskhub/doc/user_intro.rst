User guide
----------

This is a basic introduction to MaskHub. It is still work in progress but hopefully will be helpful to understand the basic concepts and systems.

Database, frontend, API
=======================

MaskHub stores most of its data in a relational database (Postgres), rather than using a familiar hierarchical filesystem with files and directories. This makes it easier to model non-hierarchical relationships between objects, and also enables the use of SQL queries to search, filter and join data in the database.

.. image:: images/architecture.png
   :target: _images/schema.svg

At the lowest level, you can read and write to the MaskHub database using anything that speaks SQL, such as ``pgcli``, or a library for your favorite programming language such as ``psycopg2``.

However, directly reading and writing SQL can get complicated, and despite database integrity checks it is possible to make a mess - hence we also expose an HTTP API which can be used for higher-level read/write access to the data. You can access this API using anything that speaks HTTP, including ``curl``, or an HTTP request library for your favorite programming language - such as ``requests``.

Finally, in order to visualize all this data, we have a web frontend which you can access through your browser. This lets you view the data, browse the metadata, search, and perform some basic uploading/editing tasks.

Remember that this is not a commercial tool - it is always work in progress, but we love adding features, so if something is missing, file a feature request in Jira. And if you have questions about the way the system works, just ask on the `#data_platform Slack channel <https://psi-corp.slack.com/archives/C016APHJ9PE>`_ - someone will be delighted to help you out.

Obtaining Access
================

Users need to have been granted access to the MaskHub application through their Okta account. To test if you are a registered user:

1. Navigate to https://maskhub.psiquantum.com/
2. | On the top-right corner of the application, you should see a `Log In` button. Click the button and try to access the application using your company (Okta-verified) user id and password.

  .. image:: images/user_guide/obtaining_access/maskhub_login.png

If you get an error similar to this - ``access_denied: User is not assigned to the client application``, you have to `submit an IT Support ticket <https://psiquantum.atlassian.net/servicedesk/customer/portal/3>`_ to add MaskHub to your Okta applications:

3. Choose the `Okta - Software Request` option for the category and click on the add application icon

.. image:: images/user_guide/obtaining_access/okta_software_request.png

4. After clicking the option, you will be asked for more details. Instructions on what to submit for each field are below:

  * `Summary`: Need either ``USER``, ``MEASUREMENT_ADMIN``, or ``ADMIN`` access to MaskHub application (`learn about MaskHub access groups <https://maskhub.psiquantum.com/docs/account.html#roles>`_)
  * `Applications`: choose `Maskhub` from drop-down
  * `Error Message`: type or copy the error message displayed on the application (text or screenshot)
  * `Description`: provide a brief description as to why you need access
  * `Approvers`: type your manager's name or email

5. | Click send and wait for IT to confirm you have access (can take up to 48 hours)

.. note::
  You have to be either on VPN or on-premises to access the application.

Projects
========

Creating a project is a prerequisite for entering fresh data into MaskHub. You can scroll down the home page or search for the tapeouts or `Projects` defined within MaskHub.

Most objects in MaskHub are ultimately tied to a Project, including Masks, Measurements, Lots, Wafers, Dies, and Runs. The only purpose of projects is to logically group these objects together and keep things organized. For instance, it is common to have a few different revisions of a single mask layout, and perhaps some measurements and silicon derived from those different revisions - projects allow you to logically group all that data together.

----------------------------
Creating Projects in MaskHub
----------------------------

If the tapeout you are looking for is not listed, then you have to follow the steps below to create a new project:

1. On the middle-right side of the home page, click on the `Create Project` button

  .. image:: images/user_guide/projects/create_project_button.png

2. A form will pop up for you to fill in some basic fields describing the new tapeout:

  * `Name`
  * `Description`
  * `Owner ID`

  Example is provided below:

    .. image:: images/user_guide/projects/project_creation_form.png

  .. note::
          Provide a detailed description of what the tapeout is being used for. MaskHub requires users enter a value for `Owner ID` - you can find yours by searching `MaskHub's users <https://maskhub.psiquantum.com/maskhubuser/search>`_ (the number that appears to the right of your name is your `Owner ID`) .

3. Verify the details and click done
4. The application will then direct you to the tapeout/project you just created. It is important you make note of the `Project ID` (appears next to the tapeout name and is highlighted below)

  .. image:: images/user_guide/projects/newly_created_project.png

After choosing or creating the tapeout/project, you have to choose or create a mask.

Masks
=====

The mask or reticle is a pattern transferring device. It transfers the pattern to all the dies within a given chip. Masks configuration vary drastically by the testsite/tapeout (aka Project). Before testing the tapeout, there is a lot of work that goes into describing the system to allow for measurement and analysis data to be collected.

You can upload GDS files and manifests to MaskHub via the project interface using masks to collect experiment data. Masks are the main sub-level of tapeouts within the application. When a user selects a project, all masks tied to that project are listed and given a unique ID.

-------------------------
Creating Masks in MaskHub
-------------------------

If the mask is not listed, then you have to follow the steps below to create it:

1. On the middle-right side on the project's home page, click on the `Create Mask` button

  .. image:: images/user_guide/masks/create_mask_button.png

2. A form will pop up for you to fill in some basic fields describing the new mask:

  * `Name`
  * `Description`
  * `Tags`
  * `Repo`
  * `Git Hash`
  * `Project ID`
  * Whether or not to enable GDS rendering (as a checkbox)
  * `Layermap ID`
  * `Display Rotation`
  * `Testsite`

  .. note::
        Most of these fields are optional. Please provide a name and a description on how this mask differs from the others in the tapeout.

        The application should tie the `Project ID` to the tapeout the mask is being created for, but please verify it is under the correct ID. Do not forget to choose the testsite for the tapeout.

3. Verify the details and click done
4. The application will then direct you to the mask you just created and assign it a unique ID

  .. image:: images/user_guide/masks/newly_created_mask.png

GDS Files
=========

GDS files are integrated circuit designs used to render the CAD layout of the chip; planar geometric shapes, text labels, and other information about the chip layout are encoded within these files in hierarchical form. GDS files are needed for the fabs to manufacture the chips.

The primary reason to include CAD data in the database is precision - by having a model of the CAD file, we can precisely specify which device was measured and keep a linked record of the geometry and context of that device.

-----------------
Cells vs. Devices
-----------------

When dealing with GDS data, one frequently confusing problem is the distinction between Cells and Devices. This distinction is important to insert data correctly into MaskHub. The bottom line is this: when a measurement is made on a particular piece of silicon, the specific object that was measured can be identified by the combination of the Device ID and the Die ID.

There are a number of discrete concepts that are captured by the database schema, including Cells and Devices. The difference is as follows:

  * A Cell consists of some geometry (polygons) and some references to other Cells (SRefs). Cells may be re-used many times in a single GDS file.
  * A Device is a single instantiation of that Cell at precise coordinates, having a specific global affine transform.

For example, the geometry for a grating coupler is typically only defined once in the mask, perhaps in a Cell called ``GC``. This geometry is then re-used many times by ``SRefs``, pointers from other cells which instantate the grating coupler cell at certain locations.

--------------
GDS Guidelines
--------------

The GDS is the source of truth provided to the foundry. As such, it should exhaustively model and provide reticle information through the following:

  * Cells with geometry describing devices and associated structures
  * Cell references that are used as guides or mappings for devices and other cells
  * Cell labels, used to mark I/O points and alignment, that might encode other information (i.e., device groups, polarization, grating coupler number, etc.)
  * Devices to be linked and measured through experimentation
  * Probe cages, such as optical ports or electrical pads, that are electronically linked to a tester and mechanically docked to a prober
  * Layers that describe certain material, dimensions, entry points, and thickness of devices, waveguides, or other components

.. note::
  Due to the the rapid evolution of PsiQ tapeouts, standards for ``.gds`` files are defined by each design team and their respective stakeholders.
  Organizational guidelines exist to some extent, but, as far as MaskHub is concerned, no
  restrictions are imposed on ``.gds`` files other than unique cell names and I/O devices being designated by `OPT` or `ELEC`.

------------------------
Uploading GDS to MaskHub
------------------------

Cells allow GDSII to describe extremely complex geometries with limited memory or disk space. GDS files should not be flattened before being uploaded.

The following is a series of steps to follow to upload a GDS and tie it to a mask:

1. Click the `Upload GDS` button which appears to the right of the second row in the `Overview` section within the mask sub-page

  .. image:: images/user_guide/gds/upload_gds_button.png

2. After clicking on the `Upload GDS` button, a pop-up will appear with the option to browse through the machine for a valid file

  .. image:: images/user_guide/gds/upload_file_button.png

3. After selecting a ``.gds`` file, click the `Upload` button to confirm the selection. Once uploaded, you can refresh the page and should see the button now highlighted in green with an updated message. You can click on the button to download the GDS:

  .. image:: images/user_guide/gds/download_file_button.png

-----------------------
GDS Analysis on MaskHub
-----------------------

After a GDS is uploaded and stored in the application, there are three jobs that will run in the background to analyze the file:

  1. ``analyze_geometry``: deletes any existing cell references that were derived from a manifest, extracts the bounding box out of the top cell, finds all cells within the ``.gds`` file, and updates the database for new cells, cell references, and labels on the mask.

    .. note::
      Cells that have been extracted from a manifest, as opposed to cell references, will not be deleted but instead appended due to potential mismatches.

  2. ``make_thumbnail``: renders a layer map of the GDS to allow for visual verification and not need users to download the file to analyze its content. This job will also create a thumbnail of the layout used for the mask in the UI.

  3. ``generate_manifest``: generates and uploads a manifest from a GDS file if and only if device labels follow this naming scheme::

     {OPT/ELEC}_{WL}_{POLARIZATION}_(DEVICE_BLOCK)_{PORT}_[{IN/OUT}]_[ALIGN{IN/OUT}]

    Say a device block deemed ``WG800_MBGC_TE_AT`` by the design team exists. Within the GDS, the team might label the individual devices of that block as follows::

      OPT_1560_TE_(WG800_MBGC_TE_AT)_0
      OPT_1560_TE_(WG800_MBGC_TE_AT)_1_ALIGNIN
      OPT_1560_TE_(WG800_MBGC_TE_AT)_2_IN
      OPT_1560_TE_(WG800_MBGC_TE_AT)_3_OUT
      OPT_1560_TE_(WG800_MBGC_TE_AT)_4_ALIGNOUT
      OPT_1035_TE_(WG800_MBGC_TE_AT)_5_ALIGNIN
      OPT_1035_TE_(WG800_MBGC_TE_AT)_6
      OPT_1035_TE_(WG800_MBGC_TE_AT)_7_IN
      OPT_1035_TE_(WG800_MBGC_TE_AT)_8_OUT
      OPT_1035_TE_(WG800_MBGC_TE_AT)_9_ALIGNOUT

    It is also possible to have individual devices whose ports are both entry or exit probe cage ports and an alignment port::

      OPT_1560_TE_(WG800_PMF_SIGNAL_ARRAY_4ports_1)_1_IN_ALIGNIN

    As you can see above, the elements separated by an underscore in the labels should be:

      1. I/O passing through the device (``OPT`` **or** ``ELEC``)
      2. Wavelength (nm) shined through the device
      3. Polarization (``TE`` **or** ``TM``)
      4. Device block - contained within parentheses
      5. Port number referenced from the FAU
      6. (Optional) Whether it is an entry or exit optical port on the probe cage (``IN`` **or** ``OUT``)
      7. (Optional) Whether it is an alignment optical port (``ALIGNIN`` **or** ``ALIGNOUT``)

    This is enough to upload a test-ready manifest on the same mask with the following fields:

      * device_group_id
      * device_id
      * #_gc (number of grating couplers in the device group)
      * wavelength_nm
      * polarization
      * TEG
      * probe_cage_optical_ports
      * device_mask_x_um
      * device_mask_y_um
      * alignment_optical_ports
      * alignment_electrical_pads

    .. note::
      Device labels **are** case-sensitive and **need to be ordered**. The current implementation does not work with ``.gds`` containing electrical I/O.

      The program inherently makes some assumptions to extract positions:

        * Distance between a group of grating couplers is the same
        * Grating couplers output facing East and are aligned on the horizontal axis

      The ``device_id`` field in the manifest will be a combination of the device group, wavelength specified in the label, and TEG name found within the GDS.

Depending on the size and complexity of the GDS, it may take a while for MaskHub to analyze it. Users can see whether a job was successful or not, as well as its progress, by browsing to the `jobs page on MaskHub <https://maskhub.psiquantum.com/cloudjob/search>`_.

The name of the jobs will be ``Analyze <mask_name> GDS``, ``Thumbnail <mask_name>``, and ``Generating GDS manifest on <mask_name>``, respectively.
These jobs will show up for an hour after they were submitted on the mask overview tab.

Test Requests
===========================

-----------------------
Creating a Test Request
-----------------------

Use `the new Test Request form <https://maskhub.psiquantum.com/testrequests/new>`_ to request a T&M test of existing material.
If your project and mask are not in the list, contact Brennan Peterson to help prepare for testing.

Most of the form fields are not required.
If you don't know how to fill something out, try leaving it blank or contact Brennan Peterson.

On each test request, there is a "Copy" button that will open the new test request form with all of the fields pre-populated with the data for the current request.

When the test is requested, you will receive an email including the relevant T&M and Operations contacts for your request.
For any questions on an active request, use the email conversation or `the #test_request_work Slack Channel <https://psi-corp.slack.com/archives/C052E82EJ3B>`_.

----------------------
Test Request Lifecycle
----------------------

The test request status is updated automatically in most cases.
To manually update the status of a test request, use the dropdown and click the matching "Save" button.
The requestor and primary contacts will get an email whenever the status of the test request changes.

Test requests can also be moved to the `Archive <https://maskhub.psiquantum.com/testrequest/search?search=status:archived>`_ if they were canceled or filed incorrectly.

#. New test requests start in the `MES Import Inbox <https://maskhub.psiquantum.com/testrequest/search?search=status:mes_import_inbox>`_.
#. After an Operator sees the new request notification, imports the Traveler into MES, and starts the MES Lot, they will set the "PsiD" in MaskHub.
   Then, the request moves to the `T&M Inbox <https://maskhub.psiquantum.com/testrequest/search?search=status:test_definition_inbox>`_.
#. T&M engineers can click on the ``Generate run file`` button to trigger a visible batch job that will try to generate and upload a run file using the request.
   It currently only works on optical tests.
   After a T&M engineer downloads, updates, and verifies the run file, they will select the stations compatible with the test.
   They become the T&M Contact and the request moves to the `Operations Inbox <https://maskhub.psiquantum.com/testrequest/search?search=status:operations_inbox>`_.
   The T&M contact should set any instructions for operators using the "T&M Instructions" text box.

   * Use ``Ctrl+Click`` or ``Cmd+Click`` to select multiple stations.

#. When an Operator approves the request, they become the Operations Contact and the request moves to the `Test Queue <https://maskhub.psiquantum.com/testrequest/search?search=status:test_queue>`_.

   * Requests in the Test Queue are shown in the "Test Queue" tab for each station they are compatible with.

#. T&M will then pick up the request and manually update the status to `Engineering Testing <https://maskhub.psiquantum.com/testrequest/search?search=status:engineering_testing>`_.

#. When the first Run is completed, the status will automatically update to `In Progress <https://maskhub.psiquantum.com/testrequest/search?search=status:testing_in_progress>`_.

   * Run files downloaded from a test request will automatically create runs that link to the original test request.
   * Operators can manually update a run to associate it with a test request if the link was not included in the run file.

#. After all tests are complete, the Operator will manually update the status to `Engineering Review <https://maskhub.psiquantum.com/testrequest/search?search=status:engineering_review>`_ for T&M to review.

#. Upon reviewing, T&M will manually update the status to `Completed <https://maskhub.psiquantum.com/testrequest/search?search=status:completed>`_, and the data will be available from the Test Request.

This screenshot shows a newly completed test request.

.. image:: images/user_guide/requests/test_request_view.png


----------------------------------------
Getting a Mask in the Test Request Form
----------------------------------------

Masks with "Is Under Active Testing" checked show the new Test Request form.
Checking that box also requires other data to be set on the Mask and its Testsite.
Refer to the edit pages for Masks and Testsites for details.

The Testsite view page includes buttons to upload and download a static Wafer and Chip map image to include in related Test Request Travelers.

Ask a MaskHub developer if you have trouble setting "Is Under Active Testing" or seeing a Mask in the New Test Request form.


---------------------------------------------
Setting up a Standard Test for a Test Request
---------------------------------------------

Before creating a test request you have the option of creating a standard test.

1. Navigate to https://maskhub.psiquantum.com/standardtest/search
2. Click the New Standard Test button at the top left
3. Fill in the initial form - the mask selection cannot be updated later, so please select the correct mask

After completing and submitting the form, a standard test will be created under the mask.
Initially there will be no device groups associated to the test, but you can update this using the edit tab.
When the standard test is selected in a test request, the test run file (TRF) generator will automatically populate the TRF with the devices in the standard test.
You can create multiple standard tests under a mask and can select multiple on the request.


Design of Experiments (DOE)
===========================

GDS files are designed with the goal to collect measured data. For some devices within the GDS, the design team sets combinations of parameters to test and analyze once measurements are gathered.

-----------------
DOE Current State
-----------------

Currently, the design team will store DOEs separately (not in MaskHub), encode the DOE specs in labels, and set the different parameters for each device within the GDS. Once data is collected, the design team will use the DOE to learn more about how devices behave under varying conditions, determine the best parameters to design a circuit, and replicate experiments for newer tapeouts.

DOE standards are set per team. An example of how a DOE might be currently produced is as follows:

  1. Determine a block of devices to vary parameters
  2. Store combinations of parameters to test in Excel spreadsheet or PowerPoint presentation

  .. list-table:: Non-structured DOE metadata for two blocks of devices
    :widths: 25 25 50
    :header-rows: 1

    * - Device Block
      - Parameters
      - Values
    * - WG350_AMZI_HERALD
      - FSR1, FSR2
      - 200, 225
    * - WG360_AMZI_HERALD
      - FSR1, FSR2
      - 250, 300

  3. Assign the devices the determined parameters when designing the GDS
  4. Within the GDS, use labels to reference DOE specs (i.e., ``WG350_AMZI_HERALD_FSR1``, ``WG360_AMZI_HERALD_FSR1``, etc.)
  5. Use the spreadsheet or presentation to map the spec to the parameter value and analyze the data post-testing

The current state lacks traceability and confuses those analyzing the GDS.

----------------
DOE Future State
----------------

Although T&M and Data Platform do not require DOEs to fulfill their duties, MaskHub should provide the design team a centralized way to define and store DOEs for all to consume and understand the goals of the experiment.

To ensure information is not lost as data is being collected, a future state for producing DOEs might follow the sequence below:

  1. Determine a block of devices to vary parameters
  2. Store DOE metadata in a ``.json`` file

    .. code-block::

      {
          "devices": {
            "device_block_1": {
              "design_parameters": {
                "fsr": [value1, value2, ...]
              }
            },

            "device_block_2": {
              "design_parameters": {
                "ring_radius": [value1, value2, ...],
                "fsr": [value1, value2, ...]
              }
            }
          }
      }

  3. Assign the devices the determined parameters when designing the GDS
  4. After gathering data and iterating on parameters, upload the ``.json`` file to the relevant mask on MaskHub

That is, the masks in MaskHub should store the GDS, as well as the accompanying DOE, device manifest, and analysis configuration.

Manifests
=========

Manifests are CSVs files containing definitions of devices and device groups. You can upload a manifest in place of, or in addition to, a GDS file. Since manifests are used to extract the devices in a mask, it is crucial for masks to have a corresponding manifest.

From a data collection perspective, MaskHub does not create a database entry for every Device - it creates database entries for devices deemed "interesting" (i.e. those having optical or electronic I/O). Those should be the ones specified in the manifest.

----------
Guidelines
----------

Before uploading a manifest, please ensure it meets the following requirements:

  * Must be a comma-separated value (`.csv`) file
  * A valid manifest, at bare minimum, must contain the following **case-sensitive** keys (columns):

    * `device_id` (string): **unique** name of devices located on mask

    * `device_group_id` (string): higher-level category which contains a set of devices

    * `device_mask_x_um` (float): device group's input alignment port lateral coordinate

    * `device_mask_y_um` (float): device group's input alignment port vertical coordinate

    .. note::
      If the `align_optical_mask_x_um` column is found, then it and `align_optical_mask_y_um` will be used as coordinates.
      However, if these are empty and `align_electrical_mask_x_um` is found, then it and `align_electrical_mask_y_um` will be used instead.

  * | The file submitted should not contain spaces between rows. Hence, the whole manifest file should only be one table

  * All other metadata (columns) will be stored with the devices but are not needed for data collection. Please ensure all other manifest columns follow the `snake_case <https://en.wikipedia.org/wiki/Snake_case>`_ styling format

    * For example, `Prob Cage Ports` would be changed to `prob_cage_ports`

------------------
Additional Columns
------------------

Even tough the aformentioned columns are the only ones needed to upload data to MaskHub's internal database, users may want to specify others needed to conduct a test or perform automated data analysis.

As far as T&M is concerned, the I/O points and alignment, probe cage placement with offsets (as determined by the fiber array), and the relevant device coordinates needed for alignment are the only strict requirements to generate a test run file.

For automated analysis (PsiDA), the following additional columns are needed:

  * `analysis_keys`: used for metadata reduction - needs to be within brackets and only certain values are supported. See examples and details below:

    .. image:: images/user_guide/manifests/analysis_keys_format.png

  * `deembed_device_group_id` or `deembed_device_id`: list of devices or device groups to reference for de-embedding

  * `polarization_input`: only specify for optical devices

  * `polarization_mix`: only specify if optical devices have I/Os with different polarization

    * Example 1 - If input in port 1 has TE polarization, output in port 2 has TE polarization, and output in port 3 has TM polarization: ``[1, 3]``
    * Example 2 - If input in port 1 has TE polarization and output in ports 2 and 3 have TM polarization: ``[[1,2],[1,3]]``

-----------------------------
Uploading Manifest to MaskHub
-----------------------------

1. Click the `Upload manifest` button which appears to the right of the first row in the `Overview` section within the mask sub-page

  .. image:: images/user_guide/manifests/upload_manifest_button.png

2. After you click on the `Upload manifest` button, a pop-up will appear with the option to browse through your machine for a valid file

  .. image:: images/user_guide/manifests/upload_file_button.png

3. After selecting the manifest (``.csv file``), click the `Upload` button to confirm the file selected. Once uploaded, you can refresh the page and should see the button now highlighted in green with an updated message. You can click on the button to download the manifest:

  .. image:: images/user_guide/manifests/download_manifest_button.png

4. If for some reason, you need to update the manifest after uploading, you can click on the `Update manifest` button to be prompted for another upload. You can confirm the right manifest was updated by downloading the file after refreshing the page

  .. image:: images/user_guide/manifests/update_manifest_button.png

  .. note::
    Any devices with measurement data must be in the new manifest.

----------------------------
Manifest Analysis on MaskHub
----------------------------
After a manifest is uploaded and stored in the application, there is one job, ``analyze_manifest``, that will run in the background to analyze the file. This job performs the following steps in sequence:

  1. Checks to see if the current mask devices obtained from a previous manifest have measurement data. If they do, then the job is terminated
  2. Gets all cells tied to the mask derived from a previous manifest or GDS
  3. Loads devices, device groups, and coordinate values in-memory
  4. Checks to see if a top-cell exists. If it does, loads the top cell. If it does not, creates a dummy top cell to use until a GDS is uploaded
  5. Creates new cells or updates existing cells derived from a GDS or previous manifest by mapping devices and adding the description specified in the manifest
  6. Checks to see if a GDS has been uploaded. If it has, loads cell references. If it has not, deletes and creates cell references from top cell
  7. Deletes existing devices and device groups to create new device groups specified in the manifest
  8. Updates old devices or creates new ones - setting the location and metadata on them
  9. Gets all devices in the mask and ensures they are tied to the device groups specified in the manifest

Depending on the manifest and current data loaded into the mask, it may take a while for MaskHub to analyze it. Users can see whether a job was successful or not, as well as its progress, by browsing to the `jobs page on MaskHub <https://maskhub.psiquantum.com/cloudjob/search>`_.

The name of the job will be ``Analyze <mask_name> manifest``, and it will show up for an hour after it is submitted on the mask overview tab.

Test Stations and Heartbeats
============================

When uploading a measurement, you can specify a ``teststation_id``, indicating the unique ID of the test station (measurement apparatus) used to perform the measurement. It is then possible to remotely monitor the status and history of a test station through the web frontend.

In addition, test stations can send a "heartbeat" signal, originating from code running on the tester itself, to allow centralized monitoring of the status of the teststation.

Here's an example of code that could be used to send heartbeats from a test station::

    import requests
    API = "http://localhost:5000/api/v2"
    HEADERS = {"X-API-KEY": "<Insert your API key>"}

    # Lookup the teststation ID by name
    params = dict(name="Cascade ATE")
    response = requests.get(f"{API}/teststations/", params=params, headers=HEADERS)
    teststation_id = response.json()[0]["id"]

    # Send a heartbeat to the teststation
    data = dict(teststation_id=teststation_id, status="All good", code=0)
    response = requests.post(f"{API}/heartbeats/", data, headers=HEADERS)
    print(response.json())


Heuristics
==========

-------
Summary
-------
Heuristics are standards used to evaluate raw data from a measurement.
They are applied during measurement collection and provide a pass/fail check based on measurable tool conditions such as noise.
Heuristics can also process data to return information on why they failed.
They typically are defined with a pass/fail criteria and metadata to guide further testing.

The following data models on MaskHub are relevant to heuristics:

1. heuristic: defines a heuristic which can be applied to measurements
2. heuristic_result: stores the result of evaluating a heuristic against a specific measurement

All heuristic results for a measurement can be viewed by clicking its ``Quality`` tab.
For example, the image below depicts three pass heuristics and one failed heuristic evaluated on a measurement:

.. image:: images/user_guide/heuristics/display.png

.. note::
  Clicking on a heuristic result ID provides users with more information about the heuristic.
  In addition, users can click on the link `when searching heuristics <https://maskhub.psiquantum.com/heuristic/search>`_ to see all the measurements it was applied to and their results.

-------------------------
Specifying New Heuristics
-------------------------

Use the `the new Heuristic form <https://maskhub.psiquantum.com/heuristics/new>`_ to specify a heuristic on collected measurements.
Follow the steps below to fill out the form.

1. Choose the function you want to evaluate from the drop-down field.
2. Give the function a descriptive name that references its parameters and criteria as there might be more than one of the same heuristic.
3. Provide a brief description of what the heuristic does and a message to display if it fails.
4. Specify the function's parameters and criteria.

Both the ``parameters`` and ``criteria`` fields must be valid JSON. Below is an example of a valid parameter specification for a heuristic::

  {"threshold_percentage": 5, "optical_dBm_threshold": 20}

If you do not know which parameters should be specified for a heuristic, contact the MaskHub developers or search for the function in the `heuristics folder <https://gitlab.psiquantum.com/hardware/tm/maskhub/-/tree/master/maskhub/heuristics>`_.

The criteria field determines whether a heuristic should be applied to a measurement.
To specify a criteria, users need to be familiar with  `MaskHub's database schema <https://maskhub.psiquantum.com/docs/schema.html>`_.
Think of the criteria as a way of navigating a graph to reach a specific measurement.
Since heuristics are applied at the measurement level, the criteria starts at the node corresponding to that database table.


Below is an example of a criteria that applies to all measurements of "Spectrum IV" or "Spectrum" type belonging
to masks whose ``name`` field is "Example1" or "Example2"::

  {"type": ["Spectrum IV", "Spectrum"], "device.cell.mask.name": ["Example1", "Example2"]}


In this case, we have to transverse the schema to apply the heuristic to specific ``name`` field values in the mask table.
The schema foreign keys help go from measurement -> device -> cell -> mask.

As demonstrated in the example above, we can concatenate conditions using square brackets and commas.
We do not need to enclode single value condition fields in brackets.

----------------------------------
Updating and Triggering Heuristics
----------------------------------

Heuristics are triggered when measurements are collected.
They are not designed for data processing.
Users can manually trigger heuristics later by clicking the "Evaluate heuristics" button on a run.

Once a heuristic has been triggered on a measurement, it cannot be re-triggered.
To ensure database integrity, we do not allow editing of the main function or its parameters.

To update a heuristic, users can use the "Copy" button to open a new form with all fields pre-populated with the current data, including the ``parameters`` and ``function`` fields.
Specifying a new heuristic via the "Copy" function is the recommended way to update a heuristic.

--------------------------
Developing a New Heuristic
--------------------------

If users want to develop a new heuristic, they need to either submit an MR updating the `heuristics folder <https://gitlab.psiquantum.com/hardware/tm/maskhub/-/tree/master/maskhub/heuristics>`_ or provide MaskHub developers with code or pseudocode that applies the heuristic, as well as test data for pass/fail conditions.

Examples on heuristics can be found on the `main heuristic functions module <https://gitlab.psiquantum.com/hardware/tm/maskhub/-/blob/master/maskhub/heuristics/functions.py>`_.
If the heuristic is more complicated, then it can live within its own module or folder.
Heuristic functions are added to the dropdown using the `initialization file <https://gitlab.psiquantum.com/hardware/tm/maskhub/-/blob/master/maskhub/heuristics/__init__.py>`_. Some guidelines on developing heuristics are as follows:

1. Always test your heuristic and try to mock data as opposed to reference measurements. Try to test the pass/fail boundary conditions to ensure your heuristic is working as expected.

  .. note::
    Tests for specific heuristic functions are provided `here <https://gitlab.psiquantum.com/hardware/tm/maskhub/-/blob/master/tests/apiv2/test_heuristics.py>`_.

2. Mirror how the raw data for a particular measurement is collected when evaluating a heuristic. An example using API V2 is provided below::

    import io
    import pandas as pd

    API_URL = "https://maskhub.psiquantum.com/api/v2"
    measurement_id = # type in a valid measurement ID
    ENDPOINT = f"measurements/{measurement_id}/raw"

    requests_url = '/'.join([API_URL, ENDPOINT])
    bytes_content = requests.get(requests_url).content

    try:
      raw_df = pd.DataFrame(**json.loads(bytes_content.decode())["data"])

    except UnicodeDecodeError:
      raw_df = pd.read_parquet(io.BytesIO(bytes_content))

3. Heuristics should return a dictionary with the following keys:

  * ``success``: whether the heuristic passed or failed
  * ``meta``: supplemental key-value pairs that might help troubleshoot the heuristic result; added to the heuristic_result table and shown in the UI


Datasets
========

-------
Summary
-------

A dataset on MaskHub refers to a manually curated bucket of measurements.
Datasets provide users with the ability to cherry-pick measurements from various sources, such as runs, wafers, lots, and dies, and group them under the same umbrella.

Datasets save users a significant amount of time by eliminating the need for excessive scrolling and linking views on MaskHub, especially when they need to perform post-processing or query seemingly unrelated sets of measurements.
Datasets are designed to be created by humans but are equipped with a variety of tools and features to make the creation process as easy as possible.

------------------
Creating a dataset
------------------

There are currently two ways to create a dataset on MaskHub:

1. Manually creating a dataset through the `dataset search page <https://maskhub.psiquantum.com/dataset/search>`_
2. Creating a dataset from a run by clicking on the "Create a dataset" button on the overview tab:

  .. image:: images/user_guide/datasets/create_from_run_view.png

When manually creating a dataset from the search results, you are only required to pass a name, owner ID, and project ID.
Additionally, you can choose to disable clean-up features by preemptively allowing measurements marked as bad or those that failed at least one heuristic.

Creating a dataset from a run automatically names the dataset based on the run and includes a link to the run in its description.
Regardless of how a dataset is created, you can always add or remove measurements to the dataset.

--------------------------------
Adding measurements to a dataset
--------------------------------

Two options to add data will be shown in the "Overview" (if no measurements are found) or the "Add data" tabs:

1. Select from a drop-down of runs in the project.
2. Enter a MaskHub search string to add possible matching measurements to the dataset.

To add data, choose one of the options and click the "Add to dataset" button.
This will populate the dataset with the relevant measurements.

When typing out the measurement search query, MaskHub should display a preview of all measurements that would be added to the dataset:

.. image:: images/user_guide/datasets/measurement_search_query.png

.. note::
  The search feature enables users to specify multiple conditions and transverse the MaskHub database schema.
  For example, to add all measurements with a specific run ID **and** die ID of 1, you can pass in ``die_id=1 run_id=1``.

------------------------------------
Removing measurements from a dataset
------------------------------------

To filter and exclude measurements that are no longer relevant for a dataset, you have several options available.

If you did not select the "Allow Bad" or "Allow Failed" options when creating the dataset, you will see buttons for cleaning up the dataset by filtering out measurements marked as bad or those that have failed a heuristic.
Here's an example:

.. image:: images/user_guide/datasets/clean_up_options.png

Clicking on the "Clean up" button will remove all such measurements from the dataset.
Conversely, if you click on "Ignore", these options will be disabled, and MaskHub will assume that the dataset allows bad and/or failed measurements.

Another way to remove measurements is doing so manually.
In the overview tab, you can scroll through the measurements and find buttons to mark individual measurements as bad or good and remove them from the dataset.

.. image:: images/user_guide/datasets/measurement_detail.png

Additionally, you can use other tabs such as lots, wafers, dies, etc., to further refine the dataset by subsetting measurements to a specific object or removing all measurements belonging to that object using the "Filter" and "Remove" buttons, respectively.

.. image:: images/user_guide/datasets/filter_or_remove_using_objects.png

All these features are designed to ensure that editing measurements in datasets is a streamlined and efficient process.

-------------------
Additional Features
-------------------

In addition to the core functionalities, datasets in MaskHub provide several additional features that enhance the organization and accessibility of your experiments:

* You can mark a dataset as complete or incomplete based on your own defined criteria to keep track of your experiments and identify which datasets are ready for analysis or further actions.
* You can upload, download, and update Excel files that can contain valuable information to help you organize and document your dataset effectively.
* You have the option to annotate your dataset with a description to provide contextual information relevant to the dataset.
* You can easily share the dataset with others by providing them with a direct link.
* You can download all the measurement data within the dataset by clicking on the "Download" button.

With these additional features, MaskHub datasets offer enhanced functionality and convenience, empowering you to manage and utilize your experimental data more efficiently.


Analysis
========

-------
Summary
-------

Analysis functions transform measurement raw data into parameters for simulations or compact models.
Some of these parameter outputs may be considered as figures of merit that can be compared with specs at component or circuit level.
Analysis functions are applied on demand and may be triggered on various levels (e.g. measurement, die, wafer).

Analysis functions generally follow two different types:

1. **Low level**: operates on the measurement data and calculates a specific parameter (e.g., loss, cross split fraction, extinction ratio, etc.).
2. **High level**: a meta-analysis that operates on a low level analysis, usually with device group or device type parameter to filter out irrelevant data (e.g., wafer map, average over mask).

Understanding the differences between low-level and high-level analyses will help avoid duplication in analysis function code.

--------------------------------
Updating and Triggering Analysis
--------------------------------

Analysis functions may be triggered using either the user interface or a batch endpoint.

**************
User Interface
**************

1. Navigate to the target model for which you want to run an analysis. In this case, consider a measurement.
You will arrive at a page for which you will have the option to (red) analyze the data or (green) view the analyses run for this specific measurement.

.. image:: images/user_guide/analysis_functions/analyze_data_button.png

2. Let's first look at what happens when you click "Analyze Data" (red).
You will be directed to a page where you pick an analysis function and its parameters for the target model (in this case to calculate extinction ratio for the measurement data).
Then, click "Trigger" to run the analysis or "Cancel" to navigate away.

.. image:: images/user_guide/analysis_functions/analysis_form.png

.. note::
  Parameters for the function picked are auto-populated after a few seconds.
  Please, edit the parameter field as needed using `analytics function docs <analysis_functions.html>`_ as a reference.

3. You can also navigate to the analysis tab which contains the list of analyses (function name, summary plot, and params) for some measurement. Here we computed two analyses: :code:`total_power_dbm` and :code:`device_group_column_mean`.

.. image:: images/user_guide/analysis_functions/analysis_tab.png

4. Finally, each analysis object will have a page that shows output (:code:`output`), metadata (:code:`meta`), summary plots, supplementary plots, traceability, bad/POR annotations, and a delete button.

.. note::
  The traceability tab provides the MaskHub version as well as the associated commit hash and python dependencies for the environment on the deployed app when the analysis was run so developers can reproduce the analysis.

**************
Batch Endpoint
**************

The analysis form (Step 2) is meant for testing out individual analyses.
Most users need to trigger many analysis jobs at once. Triggering batch job(s) through an endpoint is designed for this scenario.

.. important::
  This is useful, for instance, for loss cutback analysis functions where a loss must be computed at a die-level given a cutback device group for many wafers and/or masks.
  In this case, the user would run the batch job calculating the loss at the die level, and then run an aggregation analysis to construct wafer maps, a two-step process.

Here is an example of a batch endpoint call for our dummy example function :code:`device_group_column_mean`, which computes the mean value along some measurement data column:

.. code-block:: python

  import json
  import requests

  MASKHUB_URL = "https://maskhub.psiquantum.com/api/v2"

  measurement_ids = [1, 2, 3, 4, 5, 6, 7]
  measurement_ids = ','.join([str(i) for i in measurement_ids])

  params = {
    "target_model": "measurement",
    "function_name": "device_group_column_mean"
  }
  data = {
    "parameters": json.dumps({
        "col_name": "wavelength_m",
        "device_group_names": ["ALL"]
    }),
    "ids": measurement_ids
  }

  response = requests.post(f"{MASKHUB_URL}/analysis/batch", params=params, data=data)

You can get the IDs using a number of methods including SQL queries or through a search on the MaskHub UI.
The batch endpoint returns a job ID per call for which you can query the Job Queue to see whether your analysis ran successfully.

The same can be run through the :code:`maskhub.lambda_utils.api` as follows, which calls the batch endpoint underneath:

.. code-block:: python

  from maskhub.entities.analysis.api_utils import analysis_batch_job

  response = analysis_batch_job(
    target_model='measurement',
    function_name='device_group_column_mean',
    ids=[1, 2, 3, 4, 5, 6, 7],
    col_name='wavelength_m',
    device_group_names=['ALL']
  )

.. note::
  MaskHub developers are thinking of potential ways to model dependencies for high level analyses and will deploy a solution in the coming months.

**********************
Analysis Configuration
**********************

To configure measurement analysis, users have two options. 
If the analysis and default parameters are predefined by the measurement types, users can include or request the addition of triggering based on the `measurement type map <https://gitlab.psiquantum.com/hardware/tm/maskhub/-/blob/master/maskhub/analysis_functions/measurement/__init__.py>`_. 
Alternatively, for per-device measurement analysis or other types of analyses, users must configure the analyses within the manifest.

.. important::
  When a measurement is uploaded or batch analysis is triggered, MaskHub first checks the measurement type map for analysis functions. 
  If a specific device configuration exists, it overrides any overlapping functions in the type map. 
  Otherwise, MaskHub triggers all functions from both the type map and the device manifest.

For automatic and batch triggering of analysis, the manifest configuration must include the following columns:

* ``measurement_analysis``: A list of measurement analysis function names to trigger.
* ``measurement_analysis_parameters``: These parameters must correspond one-to-one with the entries in ``measurement_analysis`` and specify the keyword arguments to trigger the analysis.
* ``die_analysis``: A list of die analysis function names to trigger.
* ``die_analysis_parameters``: These parameters must align with the entries in ``die_analysis`` and specify the keyword arguments necessary to trigger the analysis.

For a list of guidelines to follow when defining analyses types, please reach out to Sunil Pai or Mehdi Jadidi. Below is an example of valid analysis configuration on a manifest:

.. list-table::
   :width: 100%
   :header-rows: 1

   * - device_group_id
     - device_id
     - measurement_analysis
     - measurement_analysis_parameters
     - die_analysis
     - die_analysis_parameters
   * - example_device_group
     - example_cell_1
     - [envelope_gc, pnrd_iv]
     - [{"fit_order": 3}, {}]
     - [loss_cutback]
     - [{"device_group": ["example_device_group"]}]

In this example, when a measurement is collected on the cell name specified in the ``device_id`` column, MaskHub triggers two analysis functions for that measurement:

  - ``envelope_gc`` with the ``fit_order`` keyword argument set to a value of 3 and the other keyword arguments set to their defaults.
  - ``pnrd_iv`` with all of its keyword arguments set to their defaults.

Subsequently, upon completion of a run, a query will search for the cells within that run and trigger the die analyses on all dies in which the corresponding cell was measured.
In the example above, ``loss_cutback`` would be triggered with all its default keyword arguments, except for ``device_group``.

.. important::
  * The analysis function and their parameters columns must be enclosed in brackets (``[]``).

  * If no analysis should be run for a given cell or device group, leave the column value empty.

  * To understand all possible keyword arguments for the analysis functions, please refer to the `analysis function docs <analysis_functions.html>`_.

  * MaskHub will pass in the required model arguments. For die functions, it will also set the ``run_id`` and ``device_group_id`` keyword arguments automatically.

  * Each element in the ``measurement_analysis_parameters`` or ``die_analysis_parameters`` columns must be valid JSON.

  * If a manifest is uploaded with analysis configurations that won't be able to run, MaskHub will block the upload and describe the error.

  * After uploading or updating your manifest, use the ``Analysis Config`` tab on a mask to verify your analysis configuration.

--------------
Analysis Views
--------------

Through some of MaskHub's data models, you will find ``Analyses`` tabs within the individual model object views (i.e., on a measurement, run, die overview tabs).

The tabs display all analyses for data that was measured within those individual models. 
For example, MaskHub will show all analyses which were triggered on measurements posted on a run or all analyses an individual measurement was used for.

Analyses are only shown on these tabs if they are marked as latest and non-bad. 
If you wish to see all analyses triggered for a data model, feel free to filter for the object of interest in the `analysis search page <https://maskhub.psiquantum.com/analysis/search>`_.

-----------------------
Analysis Latest Marking
-----------------------

There are three trigger types for production analysis at PsiQuantum:

  1. Analysis associated with a measurement ID (per device process settings)
  2. Analysis associated with a die ID, run ID, and device group name (per group of devices on a single run/die)
  3. Analysis associated with a die ID and dataset ID (might encompass multiple runs and groups of devices)

MaskHub operates with the assumption that there should only be one result for each analysis function on an individual analysis trigger type. 
However, MaskHub allows the same analysis function to be run multiple times to allow flexibility when defining analysis parameters.

When a new analysis is added, MaskHub gets all analyses of the same trigger type and function name to mark as non-latest
before the new analysis (the one which will be marked as ``is_latest``) is committed to the database.
