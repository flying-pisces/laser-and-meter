Search
======

MaskHub allows users to search for various types of data. You can access search pages by clicking on the name of the type of object that you wish to search in the navbar at the top of the UI.

In order to make complex searches, one must have minimum understanding of the relationships between models. The :ref:`database-schema` can be consulted for details.

If you really want advanced control over search beyond what is documented below, you can issue arbitrary
`SQL <http://maskhub.psiquantum.com/api/v2>`_ queries through the web UI.

Complete example
----------------

Here's an example of an unrealistically complex search for measurements in MaskHub::

    ring reso !double lot:123 die.x>0 wafer.name:"PQ" cell.meta["gap"]!=null type="Spectrum IV" measurement.timestamp>2022-11-22 teststation:cm heuristicresult.success=false

This query searches for measurements with the following properties:

    * ``ring`` and ``resonator`` both appear somewhere in the cell name of the measured device
    * ``double`` does *not* appear in the cell name of the device
    * The measurement was performed on silicon from the lot with numeric ID 123.
    * The measurement was performed on a wafer with "PQ" in the name
    * The measurement was performed on a die with ``x`` location greater than zero - i.e. the right-hand side of the wafer
    * The design value of the resonator's ``gap`` parameter was set for the cell
    * The measurement type exactly matches ``Spectrum IV``
    * The measurement was performed sometime after November 22nd 2022
    * ``cm`` appears somewehere in the test station's name 
    * The measurement has at least one failing heuristic

Hopefully from this example you can infer some of the syntax and features of search. Now let's go back to basics and understand the details of how search works.

Simple examples
---------------

Every object that is modelled by MaskHub has a unique numeric (integer) ID. If you want a foolproof way to refer to a specific device, die, measurement etc. the numeric ID is the simplest and most robust way to do it. Most objects also have a ``name``, and many objects have a ``description`` and a ``timestamp``. Names are often unique within some scope. So, for instance, wafer names are guaranteed to be unique within a lot, but are not necessarily unique across separate lots.

By default, search matches against substrings of the ``name`` field. So the query::

    foo

will match against objects whose names contain the string ``foo``. Similarly, the query::

    foo bar

will match against objects whose name contains both ``foo`` and ``bar``. So for instance ``baritone fool`` would match. 

Search understands types, so::

    123

will match against objects with ``id`` equal to 123, rather than matching on ``name``. Similarly, the query::

    2021-01-01

will match against the ``timestamp`` field. MaskHub also understands typed values including ``true``, ``false``, and ``null``. If you really want to match on ``name``, add quotes to tell MaskHub that this is a string::

    "123" "2021-01-01"

Quotes can also be used to input strings with whitespace or special characters::

    "alice bob" "a=b"

In general, search terms can be negated by prefacing the term with ``!``. So::

    foo !bar

will match objects whose name contains ``foo`` but not ``bar``. So ``fool`` will match but ``baritone fool`` will not.

Filtering on specific fields
----------------------------

Often you want to query something other than ``name``, ``id`` or ``timestamp``. You might want to filter on a different property of the search target - such as the type of measurement, the foundry where a lot originated, or whether a run is marked as bad. To specify the field of interest, use the syntax::

    <field><operator><value>

Available operators are shown in the table below.

.. list-table:: 
   :header-rows: 1

   * - Operator
     - Behavior
   * - :
     - Approximate matching on substrings/values
   * - =
     - Exact equality
   * - >
     - Greater than
   * - <
     - Less than
   * - >=
     - Greater than or equal to
   * - <=
     - Less than or equal to
   * - !=
     - Not equal to

So for instance::

    type:spectrum

Will match measurements where ``measurement.type`` has "spectrum" as a substring. More often than not, the ``:`` operator is going to be the one you want - ``=`` checks for an exact match, and is case sensitive.

Of course, these key-value filters can be combined together and negated::

    ring type="Spectrum IV" timestamp>2021-01-01

Filtering on related objects
----------------------------

Very often you will want to filter based on properties of objects which are *related* to the search target. For instance, you might want to see measurements corresponding to a lot with a certain name, or devices related to a certain project. This can be accomplished using the same syntax::

    lot:abc

MaskHub can figure out that ``lot`` is a distant cousin of ``measurement``. It knows how to generate the sequence of SQL joins from ``measurement -> die -> wafer -> lot`` and guesses that you want to match ``abc`` to ``lot.name``. Similarly, if searching devices::

    project:123

will automatically construct a join from ``device -> cell -> mask -> project`` and filter on ``project.id=123``. Of course it's not always the case that you want to match on the ``name`` or ``id`` of a related object, in which case you can explicitly specify the field using the syntax::

    <table>.<field><operator><value>

So, when searching for measurements::

    lot.foundry:gf

Will look for measurements where the ``foundry`` field of the lot contains ``gf`` as a substring. Note that this explicit form can also be used for the search target itself, so for instance when searching for runs, the following queries all do the same thing::

   abc
   name:abc
   run:abc
   run.name:abc

Filtering on JSON fields
------------------------

PostgreSQL supports JSON fields, allowing free-form data to be stored in the database, in addition to the highly constrained and structured information allowed by the database schema. Many objects in the database have a ``meta``, field, which is a "hold-all" for this unstructured information. To filter on a JSON field, use the following syntax::

    <table?><field>["<key1>"]["<key2>"]...<operator><value>

So, for instance, if I want to filter on the JSON metadata of wafers::

    wafer.meta["color"]:red

Or the ``test_meta`` data for measurements::

    test_meta["test_conditions"]["Laser"]["power"]>10

Sorting
-------

Search is configured for each target with a common-sense sort order, but you can sort by any property you like::

    sort:name

Will sort by the ``name`` field of the search target. You can of course sort on properties of related objects::

    sort:wafer.name

To change the sort order, append ``+`` or ``-``::

    sort:wafer.name-

SQL
---

The above might seem kinda complex. You would be justified in asking, why not just use SQL? Why invent new search syntax? Here's the SQL generated by a typical search query::

    SELECT measurement.id, measurement.timestamp, measurement.type, measurement.format, measurement.filename, measurement.lot_id, measurement.wafer_id, measurement.die_id, measurement.device_id, measurement.device_group_id, measurement.teststation_id, measurement.run_id, measurement.owner_id, measurement.is_bad, measurement.process_step_id 
    FROM measurement JOIN device ON device.id = measurement.device_id JOIN cell ON cell.id = device.cell_id JOIN die ON die.id = measurement.die_id JOIN wafer ON wafer.id = die.wafer_id 
    WHERE cell.name ILIKE '%%ring%%' AND cell.name NOT ILIKE '%%double%%' AND wafer.name ILIKE '%%abc%%' AND measurement.timestamp > '2021-01-01' ORDER BY measurement.timestamp DESC

The query to generate the above is::

    ring !double wafer.name:abc timestamp>2021-01-01

MaskHub's search syntax seeks to start simple, with "Google-like" behavior, but also allow very complex queries to be constructed if desired. If you do end up tearing your hair out at MaskHub search, click the "edit" button on any search page to edit the SQL directly and cook up the precise search that your heart desires.

Formal grammar of search queries
--------------------------------

MaskHub's search is implemented using a context-free grammar - the same system (invented by Noam Chomsky) which is used to make sense of pretty much every programming language, formal analysis of human languages, etc. If you are into this sort of thing, here is the formal definition of the grammar in Backus-Naur normal form::


    start: _WS* [term (_WS term)*]

    ?term: body _WS*

    ?body: sort_option
         | filter    

    filter: "!" condition           -> negated_condition
          | condition               -> condition

    condition: path _WS? operator _WS? value           -> key_value
             | value                                   -> anonymous

    sort_option: "sort" _WS? ":" _WS? path sort_order?
    path: dot_path json_path
    json_path: json_key*
    dot_path: NAME ("." NAME)?
    json_key: "[" ESCAPED_STRING "]"

    operator: ":"               -> auto
            | "="               -> eq
            | "!="              -> ne
            | "<"               -> lt
            | ">"               -> gt
            | ">="              -> ge
            | "<="              -> le

    value: ESCAPED_STRING       -> escaped_string
         | SIGNED_INT           -> int
         | SIGNED_FLOAT         -> float
         | DATE                 -> date
         | "true"               -> true
         | "false"              -> false
         | "null"               -> null
         | STRING               -> string

    %import common.LETTER
    %import common.DIGIT
    %import common.SIGNED_FLOAT
    %import common.SIGNED_INT
    %import common.ESCAPED_STRING
    %import common.WS -> _WS
