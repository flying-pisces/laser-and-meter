API
===

Full documentation for the API is provided by Swagger, at `<http://maskhub.psiquantum.com/api/v2>`_.

Authentication Token
--------------------
When calling an API endpoint, the HTTP request must contain ``X-API-KEY``
header to allow authentication of the request. Value for this header can
be provided in 2 ways:

1. Visit the ``/profile`` page and use the API token from your user profile
2. For applications a special API token will be created by the software team

Examples
--------
.. note::
    Following examples use MaskHub Staging site as the target.
    When ready to use the production environment, make sure to update the URL.

GET Example
~~~~~~~~~~~
Following example uses ``curl`` to call a ``GET`` API::

    curl -H 'X-API-KEY: <REDACTED_API_KEY>' 'https://maskhub.psiquantum.com/api/v2/masks/1'

POST Example
~~~~~~~~~~~~

Following example uses ``curl`` to call a ``POST`` API to create a new Wafer for ``lot_id=1``::

    curl -H 'X-API-KEY: <REDACTED_API_KEY>' -X POST 'https://maskhub.psiquantum.com/api/v2/wafers/?name=my_test_wafer&lot_id=1'

Python Example
~~~~~~~~~~~~~~

The following example uses python's ``requests`` library to call a ``PUT`` API to modify a measurement for ``measurement_id=1``

.. code-block:: python

    from requests import request
    measurement_id = 1
    api_key = "<Key Redacted>"
    params=dict(is_bad=False)
    request (url=f"http://localhost:5000/api/v2/measurements/{measurement_id}",method="PUT", headers={"X-API-KEY":api_key}, params={"is_bad":False})
