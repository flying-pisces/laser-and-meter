.. _database-schema:

Database schema
----------------

Various different types of object are understood by MaskHub. The following nomenclature is used throughout the system:

.. list-table::
   :header-rows: 1
   :widths: 20 80

   * - Table
     - Purpose
   * - project
     - Used to group masks, lots, and runs together into a project.
   * - mask
     - CAD files for a maskset including a manifest and potentialy a GDS file.
   * - validation_lot_status_change
     - Stores each time a validation lot changed status.
   * - validation_lot
     - Batch of wafers processed together to verify and qualify a new mask
   * - layermap
     - A layer map for a GDS, usually imported from Klayout.
   * - label
     - A GDS text label, often used to mark I/O points.
   * - subdie
     - Abstract chip, ”cut out” of a full GDS mask.
   * - circuit
     - A circuit integrated within a subdie, designed for a specific function or type of operation.
   * - port
     - A port located within a subdie.
   * - cell
     - A cell within the GDS file. Can contain polygons, labels, and references to other cells.
   * - cell_reference
     - Models a CellReference in GDSII format. Used for rendering GDS - contains hierarchical cell information.
   * - device
     - One cell can be instantiated multiple times, at different locations, in the same mask.
   * - device_group
     - A group of devices.
   * - testsite
     - Defines the coordinate system for dies on wafers for a mask.
   * - wafer_receive_request
     - Logs the receipt of lots and wafers into inventory.
   * - lot
     - A group of wafers.
   * - wafer
     - A silicon wafer.
   * - die
     - A rectangular chunk of wafer, after dicing.
   * - chip
     - Physical instantiation of a die/subdie.
   * - box
     - Grouping of subassembly definitions.
   * - subassembly_definition
     - Abstract design or specification of a subassembly definition, references assembly instructions in MES.
   * - subassembly_request
     - Request to build a specified number of subassemblies from a given definition and corresponding material.
   * - subassembly
     - A physical built product based on a subassembly request. Includes the assembly of die and subdie components.
   * - subassembly_test_request_status_change
     - Stores each time a subassembly test request changed status.
   * - subassembly_test_request
     - Stores the reference to a request for Subsystem Validation team to set up and run on specific subassemblies.
   * - fiber_array_unit
     - Device or module that contains multiple fibers arranged in an array.
   * - fiber
     - An optical fiber with connector information within a fiber array unit.
   * - optical_path
     - An ordered segment consisting of ports and fibers which can be linked to a subassembly.
   * - test_station
     - A test station in the lab.
   * - test_station_group
     - A logical grouping of test stations.
   * - measurement
     - A measurement taken on a test station, including metadata and a pointer to the raw data in AWS S3.
   * - heuristic
     - Defines a heuristic which can be applied to measurements to check for successful measurement. Note: this is not intended to tell you anything about the quality of the device itself, just the success of the measurement!
   * - heuristic_result
     - Stores the result of evaluating a heuristic against a specific measurement.
   * - run
     - A logical group of measurements, for example an evening's work, or a debugging attempt.
   * - heartbeat
     - Test stations emit heartbeats when running to report on uptime, state etc.
   * - data_set
     - A manually curated bucket of measurements.
   * - study
     - Creates pre-defined datasets based on experiments to be conducted on a mask.
   * - analysis
     - Transforms raw or processed data into parameters for simulations or compact models. Can be applied on many MaskHub models - including itself!
   * - test_request
     - Stores the reference to a request to T&M to set up and run a test.
   * - test_request_status_change
     - Stores each time a test request changed status.
   * - test_request_run_file_validator
     - Report which is generated each time a run file is uploaded to a test request.
   * - test_request_group
     - A logical group of test requests to complete
   * - test_setting
     - Used to set measurement settings for different test methods that can be reviewed by T&M.
   * - standard_test
     - Pre-defined set of device groups that can be selected during test request.
   * - standard_test_status_change
     - Stores each time a standard test was modified or created.
   * - standard_test_run_file
     - Stores individual runfiles for a standard test.
   * - metrology_request
     - Stores the reference to a request to Metrology teams to set up and process a wafer/chip.
   * - metrology_station
     - A metrology tool that measures material properties.
   * - metrology_station_update
     - Record of events related to metrology station status_code or status.
   * - metrology_step
     - Individual test on a metrology station.
   * - metrology_data
     - Data associated with a metrology step.
   * - maskhub_user
     - A user, a person.
   * - cloud_job
     - Tracks MaskHub AWS Lambda background jobs.
   * - attachment
     - Generic file attached to a database model instance.

Here is the full SQL schema (click to view fullsize).

.. image:: images/schema.svg
   :target: _images/schema.svg

Model reference
---------------

Project
^^^^^^^

.. sqla-model:: maskhub.models.Project

Mask
^^^^

.. sqla-model:: maskhub.models.Mask

ValidationLotStatusChange
^^^^^^^^^^^^^^^^^^^^^^^^^

.. sqla-model:: maskhub.models.ValidationLotStatusChange

ValidationLot
^^^^^^^^^^^^^

.. sqla-model:: maskhub.models.ValidationLot

Layermap
^^^^^^^^

.. sqla-model:: maskhub.models.Layermap

Label
^^^^^

.. sqla-model:: maskhub.models.Label

Subdie
^^^^^^

.. sqla-model:: maskhub.models.Subdie

Circuit
^^^^^^^

.. sqla-model:: maskhub.models.Circuit

Port
^^^^

.. sqla-model:: maskhub.models.Port

Cell
^^^^

.. sqla-model:: maskhub.models.Cell

CellReference
^^^^^^^^^^^^^

.. sqla-model:: maskhub.models.CellReference

Device
^^^^^^

.. sqla-model:: maskhub.models.Device

DeviceGroup
^^^^^^^^^^^

.. sqla-model:: maskhub.models.DeviceGroup

Testsite
^^^^^^^^

.. sqla-model:: maskhub.models.Testsite

WaferReceiveRequest
^^^^^^^^^^^^^^^^^^^

.. sqla-model:: maskhub.models.WaferReceiveRequest

Lot
^^^

.. sqla-model:: maskhub.models.Lot

Wafer
^^^^^

.. sqla-model:: maskhub.models.Wafer

Die
^^^

.. sqla-model:: maskhub.models.Die

Chip
^^^^

.. sqla-model:: maskhub.models.Chip

Box
^^^

.. sqla-model:: maskhub.models.Box

SubassemblyDefinition
^^^^^^^^^^^^^^^^^^^^^

.. sqla-model:: maskhub.models.SubassemblyDefinition

SubassemblyRequest
^^^^^^^^^^^^^^^^^^

.. sqla-model:: maskhub.models.SubassemblyRequest

Subassembly
^^^^^^^^^^^

.. sqla-model:: maskhub.models.Subassembly

SubassemblyTestRequestStatusChange
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

.. sqla-model:: maskhub.models.SubassemblyTestRequestStatusChange

SubassemblyTestRequest
^^^^^^^^^^^^^^^^^^^^^^

.. sqla-model:: maskhub.models.SubassemblyTestRequest

FiberArrayUnit
^^^^^^^^^^^^^^

.. sqla-model:: maskhub.models.FiberArrayUnit

Fiber
^^^^^

.. sqla-model:: maskhub.models.Fiber

OpticalPath
^^^^^^^^^^^

.. sqla-model:: maskhub.models.OpticalPath

TestStation
^^^^^^^^^^^

.. sqla-model:: maskhub.models.TestStation

TestStationGroup
^^^^^^^^^^^^^^^^

.. sqla-model:: maskhub.models.TestStationGroup


Measurement
^^^^^^^^^^^

.. sqla-model:: maskhub.models.Measurement

Heuristic
^^^^^^^^^

.. sqla-model:: maskhub.models.Heuristic

HeuristicResult
^^^^^^^^^^^^^^^

.. sqla-model:: maskhub.models.HeuristicResult

Run
^^^

.. sqla-model:: maskhub.models.Run

Heartbeat
^^^^^^^^^

.. sqla-model:: maskhub.models.Heartbeat

DataSet
^^^^^^^

.. sqla-model:: maskhub.models.DataSet

Study
^^^^^

.. sqla-model:: maskhub.models.Study

Analysis
^^^^^^^^

.. sqla-model:: maskhub.models.Analysis

TestRequest
^^^^^^^^^^^

.. sqla-model:: maskhub.models.TestRequest

TestRequestStatusChange
^^^^^^^^^^^^^^^^^^^^^^^

.. sqla-model:: maskhub.models.TestRequestStatusChange

TestRequestRunFileValidator
^^^^^^^^^^^^^^^^^^^^^^^^^^^

.. sqla-model:: maskhub.models.TestRequestRunFileValidator

TestRequestGroup
^^^^^^^^^^^^^^^^

.. sqla-model:: maskhub.models.TestRequestGroup

TestSetting
^^^^^^^^^^^

.. sqla-model:: maskhub.models.TestSetting

StandardTestStatusChange
^^^^^^^^^^^^^^^^^^^^^^^^

.. sqla-model:: maskhub.models.StandardTestStatusChange

StandardTestRunFile
^^^^^^^^^^^^^^^^^^^

.. sqla-model:: maskhub.models.StandardTestRunFile

MetrologyRequest
^^^^^^^^^^^^^^^^

.. sqla-model:: maskhub.models.MetrologyRequest

MetrologyStation
^^^^^^^^^^^^^^^^

.. sqla-model:: maskhub.models.MetrologyStation

MetrologyStationUpdate
^^^^^^^^^^^^^^^^^^^^^^

.. sqla-model:: maskhub.models.MetrologyStationUpdate

MetrologyStep
^^^^^^^^^^^^^

.. sqla-model:: maskhub.models.MetrologyStep

MetrologyData
^^^^^^^^^^^^^

.. sqla-model:: maskhub.models.MetrologyData

MaskhubUser
^^^^^^^^^^^

.. sqla-model:: maskhub.models.MaskhubUser

CloudJob
^^^^^^^^

.. sqla-model:: maskhub.models.CloudJob

Attachment
^^^^^^^^^^

.. sqla-model:: maskhub.models.Attachment
