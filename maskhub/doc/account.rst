Accounts
--------

Account Permissions
===================

In ``maskhub/config/access.py`` fine-grained access can be configured by defining the roles that are recognized by MaskHub and the requirements for endpoints.

Roles
=====

In MaskHub, users can be assigned one of two roles:

  * ``USER``: grants read-only permissions and allows users to download data from the application
  * ``ADMIN``: not limited to any task - can change database entries and run asynchronous jobs

To find out which access group you are assigned, you can navigate to the user profile page on MaskHub:

  1. After providing your credentials, on the top-right corner of the application, you should see the email associated with your MaskHub account. Click the email to access your user profile. 

    .. image:: images/account/roles/user_profile_link.png
  
  2. You will then be redirected to your profile page. In the table, you should see which ``Role`` is assigned to you (whether ``USER`` or ``ADMIN``).

    .. image:: images/account/roles/user_profile_metadata.png

Some elements may be hidden if a user does not belong to the ``ADMIN`` access group. For example, we compare what the different access groups see when they navigate to an individual measurement:

  .. image:: images/account/roles/measurement_user_view.png 

|

  .. image:: images/account/roles/measurement_admin_view.png

As can be seen above, the ``USER`` access group view (top) does not show the delete nor edit buttons shown in the ``ADMIN`` access group view (bottom). This is an example of an explicit feature masking, but there are a host of features within the application subtly masked from the ``USER`` access group.

If you **need** to change data and/or execute jobs through the user interface, we implore you to `request admin access <https://maskhub.psiquantum.com/docs/user_intro.html#obtaining-access>`_ to MaskHub.

.. note::
        Although it is easy to add arbitrary groups and configure permissions, we do not foresee a need to distinguish more than two access groups in the immediate future.

Endpoints
=========

There are two types of endpoints for permissions.
Static endpoints are found in ``endpoints`` and wildcards in ``wildcard_endpoints``.
One (wildcard) endpoint permission can only have one role assigned.
If multiple roles are desired, please use the identity provider to configure an
inheritance (e.g. ``ADMIN`` will automatically inherit ``USER`` permissions).


Static endpoints apply to one specific endpoint, for example ``/``
will apply only to ``<base_url>/`` but not any deeper urls, e.g. ``<base_url>/masks``.


Wildcard enpoints on the other hand will apply to anything between
the base_url and the string defined, e.g. ``new`` will apply to ``<base_url>/**/new``.

Urls can be added multiple times (with the same or different regex). If they are present multiple times, any of the roles applying to the url will allow access.

Service Accounts
================

Service accounts are a special type used for automatically uploading/processing data.
Service account is a boolean flag passed by the identity provider.
If it is ``True``, the API key of the account will not expire.

Admins can see if this flag is set for a user in ``<base_url>/maskhubusers/<user_id>``

.. image:: images/maskhubuserpage.png
   :target: _images/maskhubuserpage.png

Okta
====

In Okta, a custom attribute has to be added to the profile mapping of the application
(application -> Sign On -> Configure profile mapping) with type ``boolean`` and named
``service_account`` with the ``User personal`` scope activated.

.. image:: images/customattribute.png
   :target: _images/customattribute.png


.. image:: images/addattribute.png
   :target: _images/addattribute.png


Add a mapping in ``Mappings`` ``user.userType == 'service'? True : False`` mapped to ``service_account`` with the setting ``Apply mapping on user create and update``.


.. image:: images/profilemapping.png
   :target: _images/profilemapping.png

Make user a service account
===========================
To make an okta user a service account change the user's attribute ``user.UserType`` to ``service``.
