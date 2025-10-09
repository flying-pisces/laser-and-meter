Debatable tables
================

Here are some notes on tables that cause a bunch of debate and probably need one of renaming, deleting, merging, or using in a different way.  These notes are written by Pete and reflect his biases and distorted perspective on reality -- I hope they are helpful but should not be viewed as authoritative.

Layermap
--------


.. sqla-model:: maskhub.models.Layermap


Layermap currently has a very narrow purpose: it stores Klayout layermaps so that GDSView can render GDS with the right layer colors. Without Layermap, all the layers will get rendered in white on black, which makes it hard to see what is going on in the GDS. That's not the end of the world - layermaps really just enable a small quality-of-life improvement. The table stores layermaps as JSONB, with a representation that is essentially the same as the structure used by Klayout LYP files (basically XML mapped to JSON).

  .. image:: images/debatable_tables/layermaps.png

Layermap is currently under-utilized - there are really only a few Layermaps in the database at present. One thing that would make it more useful would be to go and find layermap files (Klayout LYP) for Skywater, Ligentec, etc. etc. and upload them to Maskhub, so that they can be associated with the relevant masks. This has the side benefit that Maskhub then becomes a centralized repository for Layermaps, making it easy to find and maintain the up-to-date layermap for a given mask.

There are a few planned/potential features which would make Layermap more useful:

* Update the GDSView UI to enable showing/hiding of layers
* Update the GDSView UI to show what layer you are pointing at - "Is this metal, or silicon, or what?"
* Tie layers together with process step/split information. i.e. a wafer split might be missing the metal layers - in the long term you might want to use layers in a layermap as part of the schema for representing that situation


Getting rid of layermaps would not have a huge impact, but I don't think there's anything really wrong with them - suggest leaving in place.

Planned measurement
-------------------

Features in Maskhub are often intended to help answer questions: 

* What did the device look like which generated this data?"
* Which lot did this wafer come from?
* Who measured this device? 

...and so on. PlannedMeasurements were designed to answer two specific questions:

* Is this run complete? Did all the measurements that were supposed to happen, happen? and
* Given a measurement result, what was the *intended* measurement, i.e. how were the tools supposed to be configured, what sort of measurement was supposed to have been done, on which device, on which die, on which wafer etc.

If implemented completely, PlannedMeasurements could also become a source of truth for test runs -- i.e. a teststation could read PlannedMeasurements from Maskhub's API in order to know what measurements to perform.

PlannedMeasurements are currently under-utilized. Firstly, they are treated as "something that should be uploaded along with the measurements themselves" -- which defeats the purpose. Secondly, many testers aren't configured to upload PlannedMeasurements at all.

In order to make PlannedMeasurements genuinely useful, I think that two things would need to be implemented. First, a ``Plan`` model, which groups PlannedMeasurements together into a test plan. This roles is currently filled by RunFiles, which are excel files. The proposal is that ``Plan`` would do pretty much the same thing as a RunFile, but would be stored in the database. For this to be useful, we would also need to build a nice UI for Plans, and extend the schema to model ``Instruments``, ``MeasurementTypes`` and so on, allowing measurement settings to be configured and plans to be designed in the browser. In fact, many of these features were present in early implementations of Maskhub, but were removed in the interest of simplicity.

This is quite a bit of work. My reccomendation is to keep PlannedMeasurements around, not worry about them too much, and try to find the time to implement a graphical RunFile or Plan composer in the browser.

Proposal
~~~~~~~~

.. code-block::

    plan: Table of test plans
    - name: Name of the test plan
    - description: Human-readable description of test plan
    - owner_id -> maskhubuser: Owner of the test plan
    - project_id -> project: Project to which test plan belongs
    - ...

    planned_measurement: Table of planned measurements
    - die_id -> die: Die to be tested
    - device_id -> device: Device to be tested
    - test_conditions: JSONB test conditions

    measurement: Table of measurements
    - planned_measurement_id -> planned_measurement: Pointer to planned measurement that was executed
    - ...

    instrument: Table of test instruments
    - name: Describes an instrument used for testing
    - description: Human-readable description of the instrument
    - ...

    instrument_configuration: Stores configuration options for an instrument
    - instrument_id -> instrument: id of instrument to be configured
    - config: JSONB configuration
    - timestamp (nullable): Timestamp at which the instrument was configured in this way

    planned_measurement_instrument_configuration_association: Many-many association
    - planned_measurement_id -> planned_measurement: Pointer to planned measurement
    - instrument_configuration_id -> instrument_configuration: Pointer to instrument configuration


In this scheme

* Given a measurement, you would be able to lookup the intended instrument configurations as ``measurement.planned_measurement.instrumment_configurations[1].config``
* Given a measurement, you would be able to lookup the actual instrument configurations as ``measurement.instrumment_configurations[1].config``
* Given a plan, you would be able to loop over the planned measurements as ``plan.planned_measurements``, and for each planned measurements you could retrieve the intended instrument configurations for each instrument. 
* If we got around to implementing ports, you could also get coordinate information as e.g. ``planned_measurement.device.ports[0].x``.

Proposal
~~~~~~~~

Here's a proposal to refactor the schema for Splits and ProcessSteps, and a suggested UX to make them more usable.

.. code-block::

    Work in progress


Testsite
--------

.. sqla-model:: maskhub.models.Testsite

Testsites store a wafer coordinate system. This includes information about the X,Y locations of valid dies, as well as subdies or "TEGs". They are also used to store metadata which maps between Maskhub's naming schemes and MES identifiers.

The problems with Testsite are as follows:

* The name is confusing. I think it would be more accurate to refer to this object as a ``WaferCoordinateSystem`` or something like that. Testsite is jargon.
* The die coordinate system is called ``testsite.wafermap`` -- suggest using a name other than ``wafermap``, e.g. ``die_coordinates``.
* Die coordinate information is stored in a JSONB field with a redundant top-level key ``dies``, so that to access the die coordinates one must access ``testsite.wafermap["dies"]`` rather than e.g. ``wafercoordinatesystem.die_coordinates``.
* In the ``testsite.wafermap``, X, Y coordinates of dies are stored as strings - ``"1, 2"`` instead of tuples of integers and must be parsed before use, e.g. with ``str.split(',')``
* Testsite has historically been used as a stand-in for project, i.e. for grouping masks together. This is fine, but not really the intended purpose of the model.
