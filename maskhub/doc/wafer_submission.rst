Wafer Submission
----------------

This is a introduction to add new wafer into Maskhub yourself by creating testsite, mask, subdies.

Prerequisite
============

Ensure you have a complete wafer submission document with all the main fields populated as seen in the sample image below.

.. image:: images/wafer_submission/sample_wafer_submission_document.png

Create Testsite
===============

First, we will start by creating a testsite. This step is straightforward if a testsite needs to be reused. Go on the particular testsite and use the Copy button on it to create a Testsite copy for the new mask.

.. image:: images/wafer_submission/testsite_copy.png

If new Testsite is to be created then use the new button on Testsite page and provide details like Name, Project ID, Die Size X, Die Size Y, Die Offset X, Die Offset Y directly from the wafer submission document.

.. note::
    The die size and die offset alter the wafer image displayed on the test request page, most of the times the offset needs to be modified so that wafer images appears correctly.

    .. image:: images/wafer_submission/wafer_image.png
        :width: 700px

The value of Wafer Dies needs to a made in the form of::

     [{"mes_id": 1, "x": 0, "y": 1}, ...] 

by taking Mes Die ID, X, Y Shotmap information from document.

Similarly, take same values we need to create values for Die Selection Presets in the form of::
    
     [{"name": "Default (12 Dies)", "value": [[-1, 1], ...]}, ...] 

This will create our testsite. Note the test site number since that will be required while creating Mask.

Next Step is creating Mask.

Create Mask
===========

Click on the New button on Mask page and provide Name, MES Id, Project ID from document and Testsite ID from the testsite we created. Be sure to check the 'Is Under Active Testing' checkbox if test request will be created for this Mask and hit done.

Create Subdie
=============

Next step is to create Subdie on the Mask page based on the information in document. 

.. image:: images/wafer_submission/subdie.png

.. note::
    Minimum 1 subdie is needed for the Mask to show up in Test requests. If there is no subdies for the mask then create a dummy subdie.

Upload Documents
================

Last step is to upload the wafer submission document to the testsite page as an attachment and update the wafer/die map in test site page.

Sanity Check
============

To ensure everything was done correctly, we can do a sanity check and see if the new Mask shows up on the new test request page. If it doesn't show up then we missed something.

.. image:: images/wafer_submission/sanity_check.png