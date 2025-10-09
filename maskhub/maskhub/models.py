"""
Defines SQLAlchemy models for everything in Maskhub.
While it is very tempting to add all sorts of useful
methods to these models, let's try to avoid doing that if possible -
it will make models.py extremely long and hard to parse.

Instead of doing:

    models.py:
        class MyModel(db.Model):
            name = db.Column(...)

            def special_method(self):
                ...

Please try to do:

    models.py:
        class MyModel(db.Model):
            name = db.Column(...)

    mymodel.py:
        def special_method(obj):
            ...

If possible!

"""

from enum import Enum

import sqlalchemy
from sqlalchemy.sql import func
from flask_sqlalchemy import SQLAlchemy
from flask_sqlalchemy.model import Model
from sqlalchemy.dialects.postgresql.json import JSONB
from sqlalchemy.ext.declarative import declared_attr
from sqlalchemy.schema import CheckConstraint, Index


# Lookup table
LOOKUP = {}


class BaseClass(Model):
    """
    Base class for all Maskhub models.
    All Maskhub models have a numeric id, which is automatically
    generated and guaranteed to be unique on a per-table basis.
    If you want to point to an object - use the ID, not the name!
    """

    id = sqlalchemy.Column(sqlalchemy.Integer, primary_key=True, doc="Unique numeric ID & primary key")

    def __repr__(self):
        try:
            return f"<{self.__class__.__name__} #{self.id}>"
        except sqlalchemy.orm.exc.DetachedInstanceError:
            return f"<{self.__class__.__name__} not bound>"

    @declared_attr
    def model(cls):
        """The model - nicer than obj.__class__"""
        return cls

    @declared_attr
    def model_name(cls):
        """The name of the model"""
        # TODO: it would be nice to replace this with model.__table__.__name__
        # But it will make a _big_ mess
        return cls.__name__.lower()


db = SQLAlchemy(model_class=BaseClass)
JSON = JSONB().with_variant(sqlalchemy.JSON(), "sqlite")


class NameMixin(object):
    """Add a standardized name field"""

    name = db.Column(db.String(256), index=True, nullable=False, doc="Name of the object")


class UniqueNameMixin(object):
    """Add a standardized name field which must be unique"""

    name = db.Column(
        db.String(256),
        unique=True,
        index=True,
        nullable=False,
        doc="Name of the object, must be unique",
    )


class DescriptionMixin(object):
    """Add a standardized description field"""

    description = db.Column(db.Text, doc="Human-readable description. Markdown is supported")


class NameDescriptionMixin(NameMixin, DescriptionMixin):
    """Name and description at once"""


class MetaMixin(object):
    """Adds Json metadata field"""

    @declared_attr
    def meta(cls):
        return db.deferred(db.Column(JSON, doc="JSON metadata"))


class TimestampMixin(object):
    """Add a standardized timestamp field"""

    timestamp = db.Column(
        db.DateTime,
        nullable=False,
        default=func.now(),
        index=True,
        doc="Timestamp (UTC)",
    )


class DualTimestampMixin(object):
    """Adds created and updated timestamp fields to a db model"""

    created_date = db.Column(
        db.DateTime,
        nullable=False,
        default=func.now(),
        index=True,
        doc="Created Timestamp (UTC)",
    )
    updated_date = db.Column(
        db.DateTime,
        nullable=False,
        default=func.now(),
        index=True,
        doc="Updated Timestamp (UTC)",
    )


class DualUserMixin(object):
    """Adds created and updated user fields to a db model"""

    maskhub_user_id = db.Column(
        db.ForeignKey("maskhub_user.id"),
        nullable=True,
        index=True,
        doc="User who created the test request group.",
    )
    updated_maskhub_user_id = db.Column(
        db.ForeignKey("maskhub_user.id"),
        nullable=True,
        index=True,
        doc="User who recently updated the test request group.",
    )

    @declared_attr
    def maskhub_user(cls):
        return db.relationship("MaskhubUser", foreign_keys=[cls.maskhub_user_id])

    @declared_attr
    def updated_maskhub_user(cls):
        return db.relationship("MaskhubUser", foreign_keys=[cls.updated_maskhub_user_id])


measurement_associations = db.Table(
    "measurement_associations",
    db.Column(
        "measurement_id",
        db.ForeignKey("measurement.id", name="fkey_master_measurement_association", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    db.Column(
        "reference_measurement_id",
        db.ForeignKey("measurement.id", name="fkey_self_reference_measurement_association", ondelete="CASCADE"),
        index=True,
    ),
    db.Column(
        "subassembly_id",
        db.ForeignKey("subassembly.id", name="fkey_subassembly_measurement_association", ondelete="CASCADE"),
        index=True,
    ),
    db.Column(
        "device_id",
        db.ForeignKey("device.id", name="fkey_device_measurement_association", ondelete="CASCADE"),
        index=True,
    ),
    db.Column(
        "optical_path_id",
        db.ForeignKey("optical_path.id", name="fkey_optical_path_measurement_association", ondelete="CASCADE"),
        index=True,
    ),
    db.Column(
        "box_id",
        db.ForeignKey("box.id", name="fkey_box_measurement_association", ondelete="CASCADE"),
        index=True,
    ),
    db.Column(
        "chip_id",
        db.ForeignKey("chip.id", name="fkey_chip_measurement_association", ondelete="CASCADE"),
        index=True,
    ),
    db.Column(
        "die_id",
        db.ForeignKey("die.id", name="fkey_die_measurement_association", ondelete="CASCADE"),
        index=True,
    ),
    db.CheckConstraint(
        "reference_measurement_id != measurement_id",
        name="cannot_self_associate_measurements",
    ),
    db.UniqueConstraint("reference_measurement_id", "measurement_id", name="unique_self_measurement_association"),
    db.UniqueConstraint("device_id", "measurement_id", name="unique_device_measurement_association"),
    db.UniqueConstraint("subassembly_id", "measurement_id", name="unique_subassembly_measurement_association"),
    db.UniqueConstraint("optical_path_id", "measurement_id", name="unique_optical_path_measurement_association"),
    db.UniqueConstraint("box_id", "measurement_id", name="unique_box_measurement_association"),
    db.UniqueConstraint("chip_id", "measurement_id", name="unique_chip_measurement_association"),
    db.UniqueConstraint("die_id", "measurement_id", name="unique_die_measurement_association"),
)


class Project(db.Model, NameDescriptionMixin):
    """Collects masks etc together into a project"""

    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(
        db.ForeignKey("maskhub_user.id"),
        nullable=False,
        index=True,
        doc="User who owns the project",
    )
    owner = db.relationship(
        "MaskhubUser",
        backref=db.backref("projects"),
        foreign_keys=[owner_id],
    )
    is_protected = db.deferred(
        db.Column(
            db.Boolean,
            default=True,
            nullable=False,
            index=True,
            doc="True if project should not contain sensitive design data",
        )
    )


test_request_standard_test_association = db.Table(
    "test_request_standard_test_association",
    db.Model.metadata,
    db.Column(
        "test_request_id",
        db.Integer,
        db.ForeignKey("test_request.id", ondelete="CASCADE"),
        index=True,
    ),
    db.Column(
        "standard_test_id",
        db.Integer,
        db.ForeignKey("standard_test.id", ondelete="CASCADE"),
        index=True,
    ),
)


test_request_station_compatibility = db.Table(
    "test_request_station_compatibility",
    db.Column(
        "test_request_id",
        db.Integer,
        db.ForeignKey("test_request.id", ondelete="CASCADE"),
        index=True,
    ),
    db.Column(
        "test_station_id",
        db.Integer,
        db.ForeignKey("test_station.id", ondelete="CASCADE"),
        index=True,
    ),
)

data_set_test_request_association = db.Table(
    "data_set_test_request_association",
    db.Column(
        "data_set_id",
        db.ForeignKey("data_set.id", name="fkey_data_set_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    ),
    db.Column(
        "test_request_id",
        db.ForeignKey("test_request.id", name="fkey_test_request_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    ),
)


test_request_material_associations = db.Table(
    "test_request_material_associations",
    db.Column(
        "test_request_id",
        db.Integer,
        db.ForeignKey("test_request.id", ondelete="CASCADE"),
        index=True,
    ),
    db.Column(
        "wafer_id",
        db.Integer,
        db.ForeignKey("wafer.id", ondelete="CASCADE"),
        index=True,
    ),
    db.Column(
        "die_id",
        db.Integer,
        db.ForeignKey("die.id", ondelete="CASCADE"),
        index=True,
    ),
    db.Column("priority", db.Integer, index=True, default=None),
    db.Column("is_completed", db.Boolean, default=False, index=True),
    db.Column(
        "completion_date",
        db.DateTime,
        nullable=True,
        default=None,
    ),
)


class TestRequest(db.Model):
    """Stores the reference to a request to T&M to set up and run a test."""

    __table_args__ = (
        db.UniqueConstraint(
            "test_request_group_id",
            "test_request_group_order",
            name="unique_order_by_test_request_group_record",
        ),
    )

    requestor_id = db.Column(
        db.ForeignKey("maskhub_user.id"),
        nullable=True,
        index=True,
        doc="User who submitted this test request.",
    )
    requestor = db.relationship("MaskhubUser", backref=db.backref("testrequest"), foreign_keys=[requestor_id])
    created = db.Column(
        db.DateTime,
        nullable=False,
        default=func.now(),
        index=True,
        doc="Created Timestamp (UTC)",
    )
    updated = db.Column(
        db.DateTime,
        nullable=False,
        default=func.now(),
        index=True,
        doc="Updated Timestamp (UTC)",
    )
    meta = db.deferred(db.Column(JSON, doc="JSON metadata"))
    description = db.Column(db.Text, doc="Description to help coordinate tests with Ops")
    test_instructions = db.Column(db.Text, doc="Test guidelines filled by T&M on how to conduct the test")
    mask_id = db.Column(
        db.Integer,
        db.ForeignKey("mask.id"),
        nullable=True,
        index=True,
        doc="Mask under test",
    )
    mask = db.relationship("Mask", backref=db.backref("test_requests"))
    test_contact_id = db.Column(
        db.ForeignKey("maskhub_user.id"),
        nullable=True,
        doc="T&M User who approved this test request and owns the run file",
    )
    test_contact = db.relationship(
        "MaskhubUser",
        foreign_keys=[test_contact_id],
    )
    operations_contact_id = db.Column(
        db.ForeignKey("maskhub_user.id"),
        nullable=True,
        doc="Operations User who approved this test request and owns operating the test",
    )
    operations_contact = db.relationship(
        "MaskhubUser",
        foreign_keys=[operations_contact_id],
    )
    status = db.Column(
        db.String,
        nullable=False,
        default="archived",
        index=True,
        doc="The current step for the Test Request.",
    )
    compatible_stations = db.relationship(
        "TestStation",
        secondary=test_request_station_compatibility,
        back_populates="test_requests",
    )
    test_time = db.Column(db.Float, index=True, doc="Est. test time in hours (e.g. 1.5)")
    priority = db.Column(
        db.Integer,
        default=50,
        index=True,
        doc="Relative priority of the request. The higher the value, the more critical the test.",
    )
    needed_by_date = db.Column(
        db.DateTime,
        nullable=True,
        index=True,
        doc="When the test request needs to be completed by",
    )
    on_hold = db.Column(
        db.Boolean,
        default=False,
        nullable=True,
        doc="True if this test request is on hold",
    )
    test_request_group_id = db.Column(db.Integer, db.ForeignKey("test_request_group.id"))
    test_request_group_order = db.Column(
        db.Integer,
        nullable=True,
        doc="Order of the element in the test request group - unique per group",
    )
    test_request_group = db.relationship("TestRequestGroup", back_populates="test_requests")
    standard_tests = db.relationship(
        "StandardTest",
        secondary=test_request_standard_test_association,
        back_populates="test_requests",
    )
    dispatcher_priority = db.Column(
        db.Integer,
        index=True,
        nullable=True,
        doc="Dispatcher priority of the request. The lower the value, the more critical the test.",
    )
    dispatcher_comments = db.Column(db.Text, doc="Comments of the dipatcher for the test request")
    test_goal = db.Column(db.Text, doc="High-level objective of the test, such as Screening, Process Learning, or Device Learning.")
    has_runfile = db.Column(
        db.Boolean,
        default=False,
        nullable=True,
        doc="True if test request has a runfile",
    )
    completed_test_cycle_time = db.Column(
        db.Float, index=True, doc="Time from first measurement on the request to the last measurement before it was marked as completed."
    )
    ran_on_test_station_id = db.Column(
        db.Integer,
        db.ForeignKey("test_station.id", name="test_request_ran_on_test_station_id_id_fkey"),
        index=True,
        doc="Test station used for this test request",
    )
    is_planned = db.Column(
        db.Boolean,
        default=False,
        nullable=True,
        doc="Denotes whether or not the test request has been planned in the weekly operations scheduler.",
    )
    is_moved = db.Column(
        db.Boolean,
        default=False,
        nullable=True,
        doc="Denotes whether or not the material on the test request has been moved to testing location; set by S&R.",
    )
    is_npi = db.Column(
        db.Boolean,
        default=False,
        nullable=True,
        doc="True if the Test Request is a npi test request",
    )
    bad_runfile = db.Column(
        db.Boolean,
        default=False,
        nullable=True,
        doc="True if the Test Request had a bad runfile",
    )
    total_active_run_time = db.Column(
        db.Float,
        index=True,
        nullable=True,
        doc="Sums the duration of each individual run of the request before it was marked as completed.",
    )
    data_sets = db.relationship(
        "DataSet",
        secondary=data_set_test_request_association,
        back_populates="test_requests",
    )
    wafers = db.relationship(
        "Wafer",
        secondary=test_request_material_associations,
        back_populates="test_requests",
        overlaps="dies",
    )
    dies = db.relationship(
        "Die",
        secondary=test_request_material_associations,
        back_populates="test_requests",
        overlaps="wafers",
    )

    @property
    def name(self):
        try:
            form_data = self.meta.get("form_data")
            test_type = form_data["test_type"]
            test_sub_type = form_data.get("test_details").get("test_subtype")
            run_name = form_data.get("run_name")
            name = test_type
            if test_sub_type:
                name += f"-{test_sub_type}"
            if form_data.get("material_details"):
                lot_id = self.meta["form_data"]["material_details"]["lot_id"]
            else:
                lot_id = self.meta["form_data"]["material"]["lot_id"]
            name += f" Test of {self.mask.name} {lot_id}"
            if run_name:
                name += f": {run_name}"
            return name
        except (KeyError, AttributeError, TypeError):
            return f"TestRequest#{self.id}"


class TestRequestGroup(db.Model, NameDescriptionMixin, MetaMixin):
    """Stores a group of test request together"""

    created = db.Column(
        db.DateTime,
        nullable=False,
        default=func.now(),
        index=True,
        doc="Created Timestamp (UTC)",
    )
    updated = db.Column(
        db.DateTime,
        nullable=False,
        default=func.now(),
        index=True,
        doc="Updated Timestamp (UTC)",
    )
    user_id = db.Column(
        db.ForeignKey("maskhub_user.id"),
        nullable=True,
        index=True,
        doc="User who created the test request group.",
    )
    user = db.relationship(
        "MaskhubUser",
        backref=db.backref("TestRequestGroup"),
        foreign_keys=[user_id],
    )
    updated_user_id = db.Column(
        db.ForeignKey("maskhub_user.id"),
        nullable=True,
        index=True,
        doc="User who recently updated the test request group.",
    )
    updated_user = db.relationship(
        "MaskhubUser",
        backref=db.backref("TestRequestGroupUpdater"),
        foreign_keys=[updated_user_id],
    )
    test_requests = db.relationship("TestRequest", back_populates="test_request_group")


class TestRequestStatusChange(db.Model):
    """Stores each time a test request changed status"""

    timestamp = db.Column(
        db.DateTime,
        nullable=False,
        default=func.now(),
        index=True,
        doc="Timestamp of the status change (UTC).",
    )
    status = db.Column(
        db.String,
        nullable=False,
        default="archived",
        doc="The new status of the test request.",
    )
    test_request_id = db.Column(
        db.ForeignKey("test_request.id"),
        nullable=False,
        index=True,
        doc="The test request whose status changed.",
    )
    test_request = db.relationship(
        "TestRequest",
        backref=db.backref("status_changes", cascade="delete"),
        foreign_keys=[test_request_id],
    )
    user_id = db.Column(
        db.ForeignKey("maskhub_user.id"),
        nullable=False,
        index=True,
        doc="User who made the status change.",
    )
    user = db.relationship("MaskhubUser", foreign_keys=[user_id])


class TestMethod(db.Model, UniqueNameMixin, DescriptionMixin, DualTimestampMixin):
    is_active = db.Column(
        db.Boolean,
        nullable=False,
        doc="True if the test method exists in the current Psiqtest version.",
    )
    test_duration = db.Column(db.Float, default=10, doc="The appromixate test duration of the test method in seconds.")


class TestSetting(db.Model, UniqueNameMixin, DescriptionMixin):
    test_method_id = db.Column(
        db.ForeignKey("test_method.id", name="test_setting_test_method_fkey"),
        index=True,
        doc="The test method parent.",
    )
    test_method = db.relationship(
        "TestMethod",
        backref=db.backref("test_settings", cascade="delete"),
        foreign_keys=[test_method_id],
    )
    test_setting = db.Column(
        JSON,
        default=[],
        nullable=True,
        doc="Test settings for use with device groups. Must be in key-value format with both a value and units",
    )
    is_ready_for_test = db.Column(
        db.Boolean,
        default=False,
        nullable=False,
        doc="True if T&M has reviewed the setting. To be automated in the future.",
    )
    test_time_multiplier = db.Column(
        db.Float, default=1, doc="A scaling value to improve test time estimation for test requests and standard tests"
    )


standard_test_device_group_association = db.Table(
    "standard_test_device_group_association",
    db.Column(
        "standard_test_id",
        db.Integer,
        db.ForeignKey("standard_test.id", ondelete="CASCADE"),
        index=True,
    ),
    db.Column(
        "device_group_id",
        db.Integer,
        db.ForeignKey("device_group.id", ondelete="CASCADE"),
        index=True,
    ),
)


standard_test_device_method_setting_association = db.Table(
    "standard_test_device_method_setting_association",
    db.Column(
        "standard_test_id",
        db.Integer,
        db.ForeignKey("standard_test.id", name="std_dev_mthd_set_assoc_std_id_fkey", ondelete="CASCADE"),
    ),
    db.Column(
        "device_id",
        db.Integer,
        db.ForeignKey("device.id", name="std_dev_mthd_set_assoc_dev_id_fkey", ondelete="CASCADE"),
    ),
    db.Column(
        "test_method_id",
        db.Integer,
        db.ForeignKey("test_method.id", name="std_dev_mthd_set_assoc_mthd_id_fkey", ondelete="CASCADE"),
    ),
    db.Column(
        "test_setting_id",
        db.Integer,
        db.ForeignKey("test_setting.id", name="std_dev_mthd_set_assoc_set_id_fkey", ondelete="CASCADE"),
    ),
)


Index("ix_std_dev_mthd_set_assoc_std_id", standard_test_device_method_setting_association.c.standard_test_id)
Index("ix_std_dev_mthd_set_assoc_dev_id", standard_test_device_method_setting_association.c.device_id)
Index("ix_std_dev_mthd_set_assoc_mthd_id", standard_test_device_method_setting_association.c.test_method_id)
Index("ix_std_dev_mthd_set_assoc_set_id", standard_test_device_method_setting_association.c.test_setting_id)


standard_test_test_station_association = db.Table(
    "standard_test_test_station_association",
    db.Column(
        "standard_test_id",
        db.Integer,
        db.ForeignKey("standard_test.id", ondelete="CASCADE", name="fkey_st_ts_association_st_id"),
        index=True,
    ),
    db.Column(
        "test_station_id",
        db.Integer,
        db.ForeignKey("test_station.id", ondelete="CASCADE", name="fkey_st_ts_association_ts_id"),
        index=True,
    ),
)

standard_test_subdie_association = db.Table(
    "standard_test_subdie_association",
    db.Column(
        "standard_test_id",
        db.ForeignKey("standard_test.id", name="fkey_standard_test_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    ),
    db.Column(
        "subdie_id",
        db.ForeignKey("subdie.id", name="fkey_subdie_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    ),
)


class StandardTest(db.Model, NameDescriptionMixin):
    "Pre-defined test associated with each mask"

    __table_args__ = (db.UniqueConstraint("name", "mask_id", name="test_name_unique_under_mask"),)
    device_groups = db.relationship(
        "DeviceGroup",
        secondary=standard_test_device_group_association,
        back_populates="standard_tests",
    )
    devices = db.relationship(
        "Device",
        secondary=standard_test_device_method_setting_association,
        back_populates="standard_tests",
    )
    mask_id = db.Column(
        db.ForeignKey("mask.id"),
        nullable=True,
        index=True,
        doc="ID of the mask that the standard test is under.",
    )
    mask = db.relationship("Mask", backref=db.backref("standard_tests"))
    test_requests = db.relationship(
        "TestRequest",
        secondary=test_request_standard_test_association,
        back_populates="standard_tests",
    )
    compatible_stations = db.relationship(
        "TestStation",
        secondary=standard_test_test_station_association,
        back_populates="standard_tests",
    )
    subdies = db.relationship(
        "Subdie",
        secondary=standard_test_subdie_association,
        back_populates="standard_tests",
    )


class StandardTestStatusChange(db.Model, DescriptionMixin):
    """Stores each time a standard test was modified or created"""

    timestamp = db.Column(
        db.DateTime,
        nullable=False,
        default=func.now(),
        index=True,
        doc="Timestamp of the status change (UTC).",
    )
    standard_test_id = db.Column(
        db.ForeignKey("standard_test.id"),
        nullable=False,
        index=True,
        doc="The test that was modified.",
    )
    standard_test = db.relationship(
        "StandardTest",
        backref=db.backref("status_changes", cascade="delete"),
        foreign_keys=[standard_test_id],
    )
    user_id = db.Column(
        db.ForeignKey("maskhub_user.id"),
        nullable=True,
        index=True,
        doc="User who made the status change.",
    )
    user = db.relationship("MaskhubUser", foreign_keys=[user_id])


class Mask(db.Model, NameDescriptionMixin, TimestampMixin):
    """Stores a mask or mask set in the database"""

    __table_args__ = (db.UniqueConstraint("name", "project_id", name="mask_name_unique_under_project"),)
    mes_id = db.Column(
        db.String,
        nullable=True,
        doc=(
            "Wafer product name in MES. Defaults to mask name for newer masks. "
            "Relevant to tie older masks entered separately in MES and MaskHub. "
            "Required for mask to appear in the test request form."
        ),
    )
    meta = db.deferred(db.Column(JSON, doc="Freeform metadata"))
    tags = db.Column(db.String(512), doc="Comma-separated tags, e.g. gold, broken")
    repo = db.Column(
        db.String(512),
        doc="URL for a git repository containing source code for this mask",
    )
    git_hash = db.Column(db.String(512), doc="The git hash of the repo used to create this mask")
    width = db.Column(db.Float, nullable=True, doc="Width, in microns")
    height = db.Column(db.Float, nullable=True, doc="Height, in microns")
    bbox = db.Column(JSON, nullable=True, doc="Bounding box")
    screenshot = db.deferred(db.Column(db.LargeBinary(), nullable=True, doc="Thumbnail image"))
    project_id = db.Column(
        db.Integer,
        db.ForeignKey("project.id"),
        nullable=False,
        index=True,
        doc="Parent project",
    )
    project = db.relationship("Project", backref=db.backref("masks"), lazy="joined")
    has_gds = db.Column(
        db.Boolean,
        default=False,
        nullable=False,
        doc="True if GDS CAD file is available",
    )
    has_json = db.Column(
        db.Boolean,
        default=False,
        nullable=False,
        doc="True if JSON metadata is available",
    )
    has_manifest = db.Column(db.Boolean, default=False, nullable=False, doc="True if a manifest is available")
    has_device_locations = db.Column(
        db.Boolean,
        default=False,
        nullable=True,
        doc="True if device locations are specified",
    )
    has_study_file = db.Column(
        db.Boolean,
        default=False,
        nullable=True,
        doc="True if mask study file is available",
    )
    enable_gdsview = db.Column(db.Boolean, default=False, nullable=False, doc="Enables interactive GDS viewer")

    top_cell_id = db.Column(db.Integer, nullable=True, doc="Top cell, often 'TOP'")
    layermap_id = db.Column(
        db.Integer,
        db.ForeignKey("layermap.id"),
        nullable=True,
        index=True,
        doc="Layermap used for rendering in frontend",
    )
    layermap = db.relationship("Layermap", backref=db.backref("masks"))
    display_rotation = db.Column(
        db.Integer,
        nullable=False,
        default=0,
        doc="Applies a default rotation to interactive GDS viewer",
    )
    testsite_id = db.Column(
        db.Integer,
        db.ForeignKey("testsite.id"),
        index=True,
        doc="Test site or die coordinate system",
    )
    testsite = db.relationship("Testsite", backref=db.backref("masks"))
    is_under_active_testing = db.Column(
        db.Boolean,
        default=False,
        nullable=True,
        doc="True if this mask should be supported in the Test Request form."
        + "\nAssumes the required data is set and T&M and Operations are ready.",
    )
    home_device_id = db.Column(
        db.Integer,
        db.ForeignKey("device.id", use_alter=True),
        nullable=True,
        doc="Home reference position for wafer prober testing",
    )
    notch_angle_rotation = db.Column(
        db.Integer,
        nullable=True,
        doc="Notch loading angle. [0, 90, 180, 270] degrees. Where 0 degree angle is oriented notch down with respect to the prober.",  # noqa
    )
    mask_to_dft_rotation = db.Column(
        db.Integer,
        nullable=True,
        doc="Rotation of the gds with respect to the movement axis of the prober. [0, 90, 180, 270] degrees.",
    )
    chip_map_submitted_to_mes = db.Column(
        db.Boolean,
        default=False,
        nullable=True,
        doc="True if the mask chip map has been submitted to MES",
    )
    validation_lots = db.relationship(
        "ValidationLot",
        back_populates="mask",
        cascade="all, delete",
    )
    tapeout_date = db.Column(
        db.DateTime,
        index=True,
        nullable=True,
        doc="When the final design is completed and sent off for manufacturing.",
    )


class ValidationLotStatusChange(db.Model, TimestampMixin):
    """Stores each time a validation lot changed status"""

    status = db.Column(
        db.String,
        nullable=False,
        doc="The new status of the validation lot.",
    )
    gated_reason = db.Column(db.Text, nullable=True, doc="Reason the validation lot was put on gated.")
    validation_lot_id = db.Column(
        db.ForeignKey("validation_lot.id", name="validation_lot_status_change_vl_id_fkey", ondelete="CASCADE"),
        nullable=False,
        index=True,
        doc="The validation lot whose status changed.",
    )
    validation_lot = db.relationship(
        "ValidationLot",
        back_populates="status_changes",
        foreign_keys=[validation_lot_id],
    )
    user_id = db.Column(
        db.ForeignKey("maskhub_user.id", name="validation_lot_status_change_user_id_fkey"),
        nullable=False,
        index=True,
        doc="User who made the status change.",
    )
    user = db.relationship("MaskhubUser", foreign_keys=[user_id])


class ValidationLot(db.Model, NameDescriptionMixin, TimestampMixin, DualUserMixin):
    __table_args__ = (db.UniqueConstraint("name", "mask_id", name="validation_lot_name_unique_under_mask"),)
    mask_id = db.Column(
        db.Integer,
        db.ForeignKey("mask.id", name="validation_lot_mask_id_fkey", ondelete="CASCADE"),
        nullable=False,
        index=True,
        doc="Mask for which the validation lot was specified.",
    )
    mask = db.relationship("Mask", back_populates="validation_lots")
    expected_number_of_wafers = db.Column(db.Integer, index=True, nullable=False, doc="Number of wafers expected for the validation lot.")
    estimated_arrival_date = db.Column(
        db.DateTime,
        index=True,
        nullable=False,
        doc="Expected arrival date of the validation lot.",
    )
    wafer_type = db.Column(db.String, nullable=True, doc="Wafer type for the batch of wafers belonging to this validation lot.")
    box_thickness_um = db.Column(db.Float, doc="Bottom oxide layer thickness in um")
    tox_thickness_um = db.Column(db.Float, doc="Top oxide layer thickness in um")
    status = db.Column(
        db.String,
        nullable=False,
        default="Planning",
        index=True,
        doc="Current status of the validation lot.",
    )
    status_changes = db.relationship("ValidationLotStatusChange", back_populates="validation_lot")
    wafer_receive_requests = db.relationship(
        "WaferReceiveRequest",
        back_populates="validation_lot",
        cascade="all, delete",
    )


subdie_subassembly_definition_association = db.Table(
    "subdie_subassembly_definition_association",
    db.Column(
        "subdie_id",
        db.ForeignKey("subdie.id", name="subdie_id_subdie_subassembly_definition_association_fkey", ondelete="CASCADE"),
        index=True,
        nullable=False,
    ),
    db.Column(
        "subassembly_definition_id",
        db.ForeignKey("subassembly_definition.id", name="sad_id_subdie_subassembly_definition_association_fkey", ondelete="CASCADE"),
        index=True,
        nullable=False,
    ),
    db.Column(
        "quantity",
        db.Integer,
        index=True,
        nullable=True,
        default=1,
        doc="Number of instances of this subdie used for the subassembly definition product.",
    ),
)


class Subdie(db.Model, NameDescriptionMixin):
    __table_args__ = (
        db.UniqueConstraint("name", "mask_id", name="subdie_name_unique_under_mask"),
        db.UniqueConstraint("mes_id", "mask_id", name="subdie_mes_id_unique_under_mask"),
    )
    mes_id = db.Column(db.String(2), nullable=False, doc="Chip identifier for MES")
    mask_id = db.Column(
        db.Integer,
        db.ForeignKey("mask.id"),
        nullable=False,
        index=True,
        doc="Parent mask",
    )
    mask = db.relationship(
        "Mask",
        backref=db.backref("subdies"),
        foreign_keys=[mask_id],
    )
    lower_left_x = db.Column(
        db.Float,
        nullable=False,
        doc=("X coordinate of the lower left corner of the bounding box in the GDS"),
    )
    lower_left_y = db.Column(
        db.Float,
        nullable=False,
        doc=("Y coordinate of the lower left corner of the bounding box in the GDS"),
    )
    length_x_um = db.Column(db.Float, nullable=False, doc="Length of the subdie along the x-axis in microns")
    length_y_um = db.Column(db.Float, nullable=False, doc="Length of the subdie along the y-axis in microns")
    arena_part_number = db.Column(db.String, doc="Part number in Arena")
    analysis = db.relationship("Analysis", back_populates="subdie", cascade="all, delete")
    circuits = db.relationship(
        "Circuit",
        back_populates="subdie",
        lazy="select",
        cascade="all, delete",
    )
    chips = db.relationship(
        "Chip",
        back_populates="subdie",
        lazy="select",
        cascade="all, delete",
    )
    subassembly_definitions = db.relationship(
        "SubassemblyDefinition",
        secondary=subdie_subassembly_definition_association,
        back_populates="subdies",
    )
    analysis_configs = db.Column(
        JSON,
        nullable=True,
        doc=(
            "A JSON object defining the configuration for querying `analysis_functions`, which are used by the `circuit_screening`function."
        ),
    )
    fom_netlist = db.Column(
        JSON,
        nullable=True,
        doc=(
            "A JSON object specifying the netlist of figures of merit (FOMs) "
            "to be computed by the `circuit_screening` function. Defines "
            "which FOMs are included and their calculation order or "
            "dependencies, if applicable."
        ),
    )
    bins = db.Column(
        JSON,
        nullable=True,
        doc=("A JSON object defining bins by the `circuit_screening`function."),
    )

    standard_tests = db.relationship(
        "StandardTest",
        secondary=standard_test_subdie_association,
        back_populates="subdies",
    )


fiber_array_unit_subassembly_definition_association = db.Table(
    "fiber_array_unit_subassembly_definition_association",
    db.Column(
        "fiber_array_unit_id",
        db.ForeignKey("fiber_array_unit.id", name="fau_id_fau_subassembly_definition_association_fkey", ondelete="CASCADE"),
        index=True,
        nullable=False,
    ),
    db.Column(
        "subassembly_definition_id",
        db.ForeignKey("subassembly_definition.id", name="sad_id_fau_subassembly_definition_association_fkey", ondelete="CASCADE"),
        index=True,
        nullable=False,
    ),
    db.Column(
        "quantity",
        db.Integer,
        index=True,
        nullable=True,
        default=1,
        doc="Number of instances of this FAU used for the subassembly definition product.",
    ),
)


class FiberArrayUnit(db.Model, DescriptionMixin):
    fau_model = db.Column(db.String, unique=True, nullable=False, doc="Model name of the fiber array")
    part_number = db.Column(db.String, unique=True, nullable=True, doc="Arena part number - required to push FAU to MES")
    pitch = db.Column(db.Float, doc="Pitch of the fibers in the array in um")
    core_diameter = db.Column(db.Float, doc="Diameter of the fiber core in um")
    cladding_diameter = db.Column(db.Float, doc="Diameter of the fiber cladding in um")
    vendor_part_number = db.Column(db.String(128), doc="Manufacturing part number of the FAU")
    subassembly_definitions = db.relationship(
        "SubassemblyDefinition",
        secondary=fiber_array_unit_subassembly_definition_association,
        back_populates="fiber_array_units",
    )

    @property
    def name(self):
        return f"{self.fau_model} ({self.part_number})" if self.part_number and self.fau_model != self.part_number else self.fau_model


optical_path_segment_association = db.Table(
    "optical_path_segment_association",
    db.Model.metadata,
    db.Column(
        "optical_path_id",
        db.ForeignKey("optical_path.id", ondelete="CASCADE"),
        index=True,
        doc="Included optical path",
    ),
    db.Column(
        "port_id",
        db.ForeignKey("port.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
        doc="Included port",
    ),
    db.Column(
        "fiber_id",
        db.ForeignKey("fiber.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
        doc="Included fiber",
    ),
    db.Column(
        "order",
        db.Integer,
        nullable=False,
        doc="Order of the element in the optical path segment (Low to High)",
    ),
    db.Column("meta", JSON, doc="JSON metadata"),
    db.UniqueConstraint("optical_path_id", "order", name="unique_order_by_optical_path_segment_record"),
    db.CheckConstraint(
        "1 = (CASE WHEN port_id IS NOT NULL THEN 1 ELSE 0 END + \
              CASE WHEN fiber_id IS NOT NULL THEN 1 ELSE 0 END)",
        name="one_element_per_optical_path_segment",
    ),
)


class FauPart(db.Model, DualTimestampMixin, DualUserMixin):
    serial_number = db.Column(db.String, unique=True, nullable=False, doc="Serial number of the fiber array")
    fau_id = db.Column(
        db.Integer,
        db.ForeignKey("fiber_array_unit.id", name="fkey_fau_fau_part"),
        nullable=False,
        index=True,
        doc="Parent Fiber Array Unit",
    )
    fau = db.relationship("FiberArrayUnit", backref=db.backref("fau_parts"), foreign_keys=[fau_id])

    @property
    def name(self):
        return self.serial_number


class Fiber(db.Model):
    __table_args__ = (db.UniqueConstraint("channel", "fau_id", name="channel_unique_under_fau"),)

    channel = db.Column(db.Integer, nullable=False, doc="Position of the fiber in the FAU")
    connector_type = db.Column(
        db.String,
        nullable=True,
        doc="Type of connector i.e FC/APC or MPO",
    )

    connector_index = db.Column(db.String, nullable=False, doc="Connector index and label")
    fiber_in_connector_index = db.Column(db.String, nullable=False, doc="Index of fiber inside connector")

    ribbon_index = db.Column(db.String, nullable=True, doc="Ribbon index and label")
    fiber_in_ribbon_index = db.Column(db.String, nullable=True, doc="Index of fiber inside ribbon")

    fau_id = db.Column(
        db.Integer,
        db.ForeignKey("fiber_array_unit.id"),
        nullable=False,
        index=True,
        doc="Parent Fiber Array Unit",
    )
    fau = db.relationship("FiberArrayUnit", backref=db.backref("fibers"), foreign_keys=[fau_id])
    optical_paths = db.relationship(
        "OpticalPath",
        secondary=optical_path_segment_association,
        back_populates="fibers",
        lazy="select",
        overlaps="optical_paths",
    )

    @property
    def name(self):
        return f"Fiber {self.channel}"


class Port(db.Model, NameMixin):
    __table_args__ = (
        db.UniqueConstraint("name", "subdie_id", name="name_unique_under_subdie"),
        db.UniqueConstraint("x", "y", "subdie_id", name="location_unique_under_subdie"),
    )
    port_group_name = db.Column(
        db.String,
        nullable=True,
        doc=" Name of group of ports. Example: 'HSPS W-E Bright Side' or 'QA FAU2 CA.14 CA.15'",
    )
    x = db.Column(db.Float, doc="X location on mask, microns")
    y = db.Column(db.Float, doc="Y location on mask, microns")
    subdie_id = db.Column(
        db.Integer,
        db.ForeignKey("subdie.id"),
        nullable=False,
        index=True,
        doc="Parent subdie",
    )
    subdie = db.relationship(
        "Subdie",
        backref=db.backref("ports", cascade="all, delete"),
        foreign_keys=[subdie_id],
    )
    optical_paths = db.relationship(
        "OpticalPath",
        secondary=optical_path_segment_association,
        back_populates="ports",
        lazy="select",
        overlaps="optical_paths",
    )


subassembly_definition_subassembly_definition_association = db.Table(
    "subassembly_definition_subassembly_definition_association",
    db.Column(
        "reference_subassembly_definition_id",
        db.ForeignKey("subassembly_definition.id", name="fkey_self_reference_subassembly_definition", ondelete="CASCADE"),
        index=True,
        nullable=False,
    ),
    db.Column(
        "dependent_subassembly_definition_id",
        db.ForeignKey("subassembly_definition.id", name="fkey_self_dependent_subassembly_definition", ondelete="CASCADE"),
        index=True,
        nullable=False,
    ),
    db.Column(
        "quantity",
        db.Integer,
        index=True,
        nullable=True,
        default=1,
        doc="Number of instances of this reference SAD used for the subassembly definition product.",
    ),
    db.CheckConstraint(
        "reference_subassembly_definition_id != dependent_subassembly_definition_id",
        name="cannot_self_associate_definitions",
    ),
    db.UniqueConstraint(
        "reference_subassembly_definition_id", "dependent_subassembly_definition_id", name="unique_self_subassembly_definition_association"
    ),
)


optical_path_subassembly_definition_association = db.Table(
    "optical_path_subassembly_definition_association",
    db.Model.metadata,
    db.Column(
        "optical_path_id",
        db.ForeignKey("optical_path.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    ),
    db.Column(
        "subassembly_definition_id",
        db.ForeignKey("subassembly_definition.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    ),
)


class OpticalPath(db.Model, UniqueNameMixin, DescriptionMixin, MetaMixin):
    ports = db.relationship(
        "Port",
        secondary=optical_path_segment_association,
        back_populates="optical_paths",
        lazy="select",
        overlaps="optical_paths",
    )
    fibers = db.relationship(
        "Fiber",
        secondary=optical_path_segment_association,
        back_populates="optical_paths",
        lazy="select",
        overlaps="optical_paths, ports",
    )
    subassembly_definitions = db.relationship(
        "SubassemblyDefinition",
        secondary=optical_path_subassembly_definition_association,
        back_populates="optical_paths",
    )
    measurements = db.relationship(
        "Measurement",
        secondary=measurement_associations,
        back_populates="optical_paths",
        foreign_keys=[measurement_associations.c.optical_path_id, measurement_associations.c.measurement_id],
    )


class StandardTestRunFile(db.Model):
    __table_args__ = (db.UniqueConstraint("filename", "standardtest_id", name="unique_filename_under_standardtest"),)
    filename = db.Column(db.String(256), doc="Filename of the test run file")
    hash = db.Column(db.String(256), doc="Hash string for idempotency")
    is_por = db.Column(
        db.Boolean,
        default=False,
        nullable=False,
        index=True,
        doc="True if the runfile is known to be a plan of record",
    )
    standardtest_id = db.Column(
        db.Integer,
        db.ForeignKey("standard_test.id"),
        nullable=False,
        index=True,
        doc="Parent test request",
    )
    standardtest = db.relationship("StandardTest", backref=db.backref("runfile"), foreign_keys=[standardtest_id])
    test_duration = db.Column(
        db.Integer,
        doc="Estimated test duration per die (seconds)",
    )


class TestRequestRunFileValidator(db.Model, TimestampMixin):
    __table_args__ = (db.UniqueConstraint("hash", "testrequest_id", name="unique_test_runfile_hash_under_test_request"),)
    validator_version = db.Column(db.String, doc="Psiqtest version for tracking validator changes.")
    hash = db.Column(db.String(256), doc="Hash string for idempotency")
    report = db.Column(JSON, doc="JSONified report for TRF validation")
    testrequest_id = db.Column(
        db.Integer,
        db.ForeignKey("test_request.id"),
        nullable=False,
        index=True,
        doc="Parent test request",
    )
    testrequest = db.relationship("TestRequest", backref=db.backref("runfiles"))


class Study(db.Model, NameDescriptionMixin, TimestampMixin):
    """Stores design and analytical experiments on a mask"""

    mask_id = db.Column(
        db.Integer,
        db.ForeignKey("mask.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        doc="Parent mask",
    )
    mask = db.relationship(
        "Mask",
        backref=db.backref(
            "studies",
            lazy="select",
            order_by="desc(Study.timestamp)",
            cascade="all, delete",
        ),
    )


class Cell(db.Model, NameDescriptionMixin, MetaMixin):
    """Stores a cell in the database"""

    gds = db.deferred(db.Column(db.LargeBinary(), doc="Deprecated"))
    bbox = db.Column(JSON, doc="Bounding box")
    klass = db.Column(db.String(256), doc="Python class")
    module = db.Column(db.String(256), doc="Python module")
    visible = db.Column(db.Boolean, index=True, default=False, doc="Show cell in search results")
    mask_id = db.Column(
        db.Integer,
        db.ForeignKey("mask.id"),
        nullable=False,
        index=True,
        doc="Parent mask",
    )
    mask = db.relationship("Mask", backref=db.backref("cells"), lazy="joined")
    polygons = db.deferred(db.Column(JSON, doc="Polygon data"))


class Device(db.Model):
    """
    A device is a pointer to a specific piece of geometry,
    instantiated at some location on the mask
    """

    x = db.Column(db.Float, doc="X location on mask, microns")
    y = db.Column(db.Float, doc="Y location on mask, microns")
    transform_relative = db.Column(JSON, doc="Affine transform relative to parent cell")
    transform_global = db.Column(JSON, doc="Affine transform relative to mask")
    bbox = db.Column(JSON, doc="Bounding box")

    cell_id = db.Column(db.Integer, db.ForeignKey("cell.id"), index=True, nullable=False, doc="GDS cell")
    cell = db.relationship("Cell", backref=db.backref("devices"), lazy="joined")
    standard_tests = db.relationship(
        "StandardTest",
        secondary=standard_test_device_method_setting_association,
        back_populates="devices",
    )
    measurements = db.relationship(
        "Measurement",
        secondary=measurement_associations,
        back_populates="devices",
        foreign_keys=[measurement_associations.c.device_id, measurement_associations.c.measurement_id],
        overlaps="measurements",
    )
    analysis = db.relationship("Analysis", back_populates="device", cascade="all, delete")


class CellReference(db.Model):
    """A GDS cell reference, only for internal use"""

    x = db.Column(db.Float, nullable=False, default=0.0, doc="X offset")
    y = db.Column(db.Float, nullable=False, default=0.0, doc="Y offset")
    rotation = db.Column(db.Float, nullable=False, default=0, doc="Rotation, degrees")
    magnification = db.Column(db.Float, nullable=False, default=1, doc="Magnification")
    x_reflection = db.Column(db.Boolean, nullable=False, default=False, doc="X reflection")
    rows = db.Column(db.Integer, doc="Number of rows")
    columns = db.Column(db.Integer, doc="Number of columns")
    spacing = db.Column(db.Float, doc="Spacing between rows/columns")

    parent_id = db.Column(
        db.Integer,
        db.ForeignKey("cell.id"),
        index=True,
        nullable=False,
        doc="Parent cell",
    )
    parent = db.relationship("Cell", backref=db.backref("children"), foreign_keys=[parent_id])
    cell_id = db.Column(
        db.Integer,
        db.ForeignKey("cell.id"),
        index=True,
        nullable=False,
        doc="Cell to be instantiated",
    )
    cell = db.relationship("Cell", backref=db.backref("references"), foreign_keys=[cell_id], lazy="joined")


class Measurement(db.Model, TimestampMixin, MetaMixin):
    """Stores a measurement or analysis in the database"""

    __table_args__ = (
        sqlalchemy.Index(
            "teststation_run_composite_idx",
            "teststation_id",
            "run_id",
        ),
        sqlalchemy.Index(
            "ix_measurement_teststation_timestamp_id",
            "teststation_id",
            "timestamp",
            "id",
        ),
        sqlalchemy.Index("ix_measurement_run_id_desc", "run_id"),
        db.CheckConstraint(
            "(optical_path_id IS NULL) OR (optical_path_id IS NOT NULL AND subassembly_id IS NOT NULL)",  # noqa
            name="optical_path_requires_subassembly",
        ),
    )

    test_meta = db.deferred(db.Column(JSON, doc="State of the test equipment during this measurement"))
    type = db.Column(db.String(256), nullable=False, index=True, doc="Type of measurement")
    format = db.Column(db.String(256), doc="Data format e.g. CSV, JSON")
    filename = db.Column(db.String(256), doc="File path in AWS S3")

    die_id = db.Column(
        db.Integer,
        db.ForeignKey("die.id"),
        index=True,
        nullable=True,
        doc="Die under test",
    )

    device_id = db.Column(
        db.Integer,
        db.ForeignKey("device.id"),
        index=True,
        doc="Device under test",
        nullable=True,
    )

    teststation_id = db.Column(
        db.Integer,
        db.ForeignKey("test_station.id"),
        index=True,
        doc="Test station used for this measurement",
    )
    teststation = db.relationship(
        "TestStation",
        backref=db.backref(
            "measurements",
            lazy="dynamic",
            order_by="desc(Measurement.timestamp)",
            cascade_backrefs=False,
        ),
        lazy="joined",
    )

    run_id = db.Column(db.Integer, db.ForeignKey("run.id"), index=True, doc="Parent test run")
    run = db.relationship("Run", backref=db.backref("measurements"), lazy="joined")

    sequence = db.Column(db.Integer, nullable=True, doc="Sequence within the parent run")

    owner_id = db.Column(
        db.ForeignKey("maskhub_user.id"),
        nullable=True,
        index=True,
        doc="User who owns this measurement",
    )
    owner = db.relationship("MaskhubUser", backref=db.backref("measurements"), foreign_keys=[owner_id])

    subassembly_id = db.Column(
        db.Integer,
        db.ForeignKey("subassembly.id", name="fkey_measurement_subassembly"),
        index=True,
        nullable=True,
        doc="Parent subassembly",
    )

    optical_path_id = db.Column(
        db.Integer,
        db.ForeignKey("optical_path.id"),
        index=True,
        nullable=True,
        doc="Parent optical path",
    )

    is_bad = db.Column(
        db.Boolean,
        default=False,
        nullable=False,
        index=True,
        doc="True if the measurement is known to have failed",
    )

    is_por = db.Column(
        db.Boolean,
        default=False,
        nullable=False,
        index=True,
        doc="True if the measurement is known to be a plan of record",
    )

    has_bad_da1 = db.Column(
        db.Boolean,
        default=False,
        nullable=True,
        index=True,
        doc="True if the measurement is known to have bad da1 PsiDA analysis",
    )

    idempotency_hash = db.Column(
        db.String(512),
        nullable=False,
        index=True,
        doc="Combined hash of the metadata and test metadata",
    )
    size = db.Column(db.Integer, nullable=True, index=True, doc="Size of measurement data in bytes")
    start_time = db.Column(
        db.DateTime,
        nullable=True,
        index=True,
        doc="Time the measurement started on the tester in UTC",
    )
    end_time = db.Column(
        db.DateTime,
        nullable=True,
        index=True,
        doc="Time the measurement stopped on the tester in UTC",
    )
    reference_measurements = db.relationship(
        "Measurement",
        secondary=measurement_associations,
        primaryjoin="measurement_associations.c.measurement_id == Measurement.id",
        secondaryjoin="measurement_associations.c.reference_measurement_id == Measurement.id",
        overlaps="measurements,measurements",
        lazy="joined",
    )
    dependent_measurements = db.relationship(
        "Measurement",
        secondary=measurement_associations,
        primaryjoin="measurement_associations.c.reference_measurement_id == Measurement.id",
        secondaryjoin="measurement_associations.c.measurement_id == Measurement.id",
        overlaps="measurements,measurements,reference_measurements",
        lazy="joined",
    )
    devices = db.relationship(
        "Device",
        secondary=measurement_associations,
        back_populates="measurements",
        foreign_keys=[measurement_associations.c.measurement_id, measurement_associations.c.device_id],
        overlaps="boxes,chips,measurements,optical_paths,subassemblies,dependent_measurements,reference_measurements",
        lazy="selectin",
    )
    subassemblies = db.relationship(
        "Subassembly",
        secondary=measurement_associations,
        back_populates="measurements",
        foreign_keys=[measurement_associations.c.measurement_id, measurement_associations.c.subassembly_id],
        overlaps="boxes,chips,devices,measurements,optical_paths,dependent_measurements,reference_measurements",
        lazy="selectin",
    )
    optical_paths = db.relationship(
        "OpticalPath",
        secondary=measurement_associations,
        back_populates="measurements",
        foreign_keys=[measurement_associations.c.measurement_id, measurement_associations.c.optical_path_id],
        overlaps="boxes,chips,devices,measurements,subassemblies,dependent_measurements,reference_measurements",
        lazy="selectin",
    )
    chips = db.relationship(
        "Chip",
        secondary=measurement_associations,
        back_populates="measurements",
        foreign_keys=[measurement_associations.c.measurement_id, measurement_associations.c.chip_id],
        overlaps="boxes,devices,measurements,optical_paths,subassemblies,dependent_measurements,reference_measurements",
        lazy="selectin",
    )
    boxes = db.relationship(
        "Box",
        secondary=measurement_associations,
        back_populates="measurements",
        foreign_keys=[measurement_associations.c.measurement_id, measurement_associations.c.box_id],
        overlaps="chips,devices,measurements,optical_paths,subassemblies,dependent_measurements,reference_measurements",
        lazy="selectin",
    )
    dies = db.relationship(
        "Die",
        secondary=measurement_associations,
        back_populates="measurements",
        foreign_keys=[measurement_associations.c.measurement_id, measurement_associations.c.die_id],
        overlaps="boxes,chips,devices,measurements,optical_paths,subassemblies,dependent_measurements,reference_measurements",
        lazy="selectin",
    )

    @property
    def device(self):
        return self.devices[0] if self.devices else None

    @property
    def subassembly(self):
        return self.subassemblies[0] if self.subassemblies else None

    @property
    def optical_path(self):
        return self.optical_paths[0] if self.optical_paths else None

    @property
    def chip(self):
        return self.chips[0] if self.chips else None

    @property
    def box(self):
        return self.boxes[0] if self.boxes else None

    @property
    def die(self):
        return self.dies[0] if self.dies else None


class Lot(db.Model, NameDescriptionMixin, MetaMixin, TimestampMixin):
    """A bunch of wafers"""

    __table_args__ = (db.UniqueConstraint("name", "project_id", name="lot_name_unique"),)
    project_id = db.Column(
        db.Integer,
        db.ForeignKey("project.id"),
        nullable=False,
        index=True,
        doc="Parent project",
    )
    project = db.relationship("Project", backref=db.backref("lots"), lazy="joined")


wafer_wafer_association = db.Table(
    "wafer_wafer_association",
    db.Column(
        "reference_wafer_id",
        db.ForeignKey("wafer.id", name="fkey_self_reference_wafer", ondelete="CASCADE"),
        index=True,
        nullable=False,
    ),
    db.Column(
        "dependent_wafer_id",
        db.ForeignKey("wafer.id", name="fkey_self_dependent_wafer", ondelete="CASCADE"),
        index=True,
        nullable=False,
    ),
    db.CheckConstraint(
        "reference_wafer_id != dependent_wafer_id",
        name="cannot_self_associate_definitions",
    ),
    db.UniqueConstraint("reference_wafer_id", "dependent_wafer_id", name="unique_self_wafer_association"),
)


class Wafer(db.Model, NameDescriptionMixin, MetaMixin):
    """A silicon wafer"""

    __table_args__ = (db.UniqueConstraint("name", "lot_id", name="wafer_name_unique"),)
    lot_id = db.Column(
        db.Integer,
        db.ForeignKey("lot.id"),
        nullable=False,
        index=True,
        doc="Parent lot",
    )
    lot = db.relationship("Lot", backref=db.backref("wafers", cascade="delete"), lazy="joined")
    validation_lot_name = db.Column(
        db.String(128),
        index=True,
        nullable=True,
        doc="Name of the validation lot association with the wafer.",
    )
    slot = db.Column(
        db.Integer,
        nullable=True,
        index=True,
        doc="Slot number the wafer was received. Typically propagated from the storage request corresponding to the wafer lot.",
    )
    reference_wafers = db.relationship(
        "Wafer",
        secondary=wafer_wafer_association,
        primaryjoin="wafer_wafer_association.c.dependent_wafer_id == Wafer.id",
        secondaryjoin="wafer_wafer_association.c.reference_wafer_id == Wafer.id",
    )
    dependent_wafers = db.relationship(
        "Wafer",
        secondary=wafer_wafer_association,
        primaryjoin="wafer_wafer_association.c.reference_wafer_id == Wafer.id",
        secondaryjoin="wafer_wafer_association.c.dependent_wafer_id == Wafer.id",
        overlaps="reference_wafers",
    )
    wafer_receive_request_id = db.Column(
        db.Integer,
        db.ForeignKey("wafer_receive_request.id"),
        nullable=True,
        index=True,
        doc="Wafer receive request corresponding to the lot",
    )
    wafer_receive_request = db.relationship(
        "WaferReceiveRequest",
    )
    timestamp = db.Column(
        db.DateTime,
        nullable=True,
        default=func.now(),
        index=True,
        doc="Created timestamp (UTC)",
    )
    test_requests = db.relationship(
        "TestRequest", secondary=test_request_material_associations, back_populates="wafers", overlaps="test_requests,dies"
    )


class Die(db.Model, NameDescriptionMixin, MetaMixin):
    """A silicon die"""

    __table_args__ = (db.UniqueConstraint("name", "wafer_id", name="die_name_unique"),)
    x = db.Column(db.Integer, doc="X coordinate relative to wafer origin")
    y = db.Column(db.Integer, doc="Y coordinate relative to wafer origin")
    wafer_id = db.Column(
        db.Integer,
        db.ForeignKey("wafer.id"),
        nullable=False,
        index=True,
        doc="Parent wafer",
    )
    wafer = db.relationship("Wafer", backref=db.backref("dies"), lazy="joined")
    chips = db.relationship(
        "Chip",
        back_populates="die",
        lazy="select",
        cascade="all, delete",
    )
    measurements = db.relationship(
        "Measurement",
        secondary=measurement_associations,
        back_populates="dies",
        foreign_keys=[measurement_associations.c.die_id, measurement_associations.c.measurement_id],
        overlaps="boxes,chips,devices,measurements,optical_paths,dependent_measurements,reference_measurements",
    )
    test_requests = db.relationship(
        "TestRequest", secondary=test_request_material_associations, back_populates="dies", overlaps="test_requests,wafers"
    )


class Run(db.Model, UniqueNameMixin, DescriptionMixin, TimestampMixin):
    """A consecutive run of measurements"""

    __table_args__ = (
        db.CheckConstraint(
            "(test_software_name IS NULL AND test_software_version IS NULL) OR (test_software_name IS NOT NULL AND test_software_version IS NOT NULL)",  # noqa
            name="test_software_name_and_version_check",
        ),
    )

    project_id = db.Column(
        db.Integer,
        db.ForeignKey("project.id"),
        nullable=False,
        index=True,
        doc="Parent project",
    )
    project = db.relationship("Project", backref=db.backref("runs"), lazy="joined")
    config = db.deferred(db.Column(JSON, nullable=True, doc="Configuration metadata"))
    calibration = db.deferred(db.Column(JSON, nullable=True, doc="Calibration metadata"))
    is_bad = db.Column(db.Boolean, default=False, nullable=False, doc="True if the run is known to be bad")
    is_por = db.Column(
        db.Boolean,
        default=False,
        nullable=False,
        doc="True if the run is known to be plan of record",
    )
    is_spc = db.Column(
        db.Boolean,
        default=False,
        nullable=True,
        doc="True if run is known to be SPC",
    )
    run_completed = db.Column(
        db.Boolean,
        default=False,
        nullable=True,
        doc="True if all the data for the run tried to be uploaded",
    )
    target_merge_run = db.Column(
        db.Integer,
        nullable=True,
        index=False,
        doc="Target run used for merging",
    )
    has_runfile = db.Column(db.Boolean, default=False, nullable=False, doc="True if a run file is available")
    test_request_id = db.Column(
        db.Integer,
        db.ForeignKey("test_request.id"),
        index=True,
        doc="The Test Request that this run is designed to fulfill",
    )
    test_request = db.relationship("TestRequest", backref=db.backref("runs"))
    subassembly_test_request_id = db.Column(
        db.Integer,
        db.ForeignKey("subassembly_test_request.id"),
        index=True,
        doc="The Subassembly Test Request that this run is designed to fulfill",
    )
    subassembly_test_request = db.relationship("SubassemblyTestRequest", back_populates="runs")
    test_quality_flags = db.Column(
        db.String(255),
        default=None,
        nullable=True,
        index=True,
        doc="Flag set by test if an issue was found on the run",
    )
    expected_measurement_count = db.Column(
        db.Integer,
        nullable=True,
        index=True,
        doc="Expected count of the number of measurements",
    )
    expected_material_counts = db.deferred(db.Column(JSON, doc="Expected count of the number of measurements for a given material"))
    test_software_name = db.Column(
        db.String,
        nullable=True,
        index=True,
        doc="Name of the test software",
    )
    test_software_version = db.Column(
        db.String,
        nullable=True,
        index=True,
        doc="Version of the test software",
    )
    test_software_guid = db.Column(
        db.String,
        nullable=True,
        index=True,
        doc="Idempotency hash for the run calculated by the test software",
    )
    total_active_run_time = db.Column(
        db.Float, index=True, nullable=True, doc="The actual run duration of individual run before it was marked as completed."
    )


device_device_group_association = db.Table(
    "device_device_group_association",
    db.Model.metadata,
    db.Column("device_group_id", db.Integer, db.ForeignKey("device_group.id"), index=True),
    db.Column("device_id", db.Integer, db.ForeignKey("device.id"), index=True),
)


class DeviceGroup(db.Model, NameDescriptionMixin):
    """A DEVICEGROUP consisting of a bunch of devices"""

    type = db.Column(db.String(256), doc="Devicegroup type")
    owner = db.Column(db.String(256), doc="User responsible for this devicegroup")
    mask_id = db.Column(
        db.Integer,
        db.ForeignKey("mask.id"),
        nullable=False,
        index=True,
        doc="Parent mask",
    )
    mask = db.relationship("Mask", backref=db.backref("device_groups"), lazy="joined")
    test_setting_id = db.Column(
        db.Integer,
        db.ForeignKey("test_setting.id"),
        nullable=True,
        index=True,
        doc="Parent test setting",
    )
    test_setting = db.relationship("TestSetting", backref=db.backref("device_groups"))
    devices = db.relationship(
        "Device",
        secondary=device_device_group_association,
        backref=db.backref("device_groups", lazy="selectin"),
    )
    standard_tests = db.relationship(
        "StandardTest",
        secondary=standard_test_device_group_association,
        back_populates="device_groups",
    )
    analysis = db.relationship("Analysis", back_populates="device_group", cascade="all, delete")


measurement_dataset_association = db.Table(
    "measurement_dataset_association",
    db.Model.metadata,
    db.Column(
        "measurement_id",
        db.ForeignKey("measurement.id", ondelete="CASCADE"),
        index=True,
    ),
    db.Column("data_set_id", db.ForeignKey("data_set.id", ondelete="CASCADE"), index=True),
    db.Column(
        "die_id",
        db.ForeignKey("die.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    ),
    db.Column(
        "status",
        db.String(256),
        nullable=True,
        index=True,
        doc="Completion status for dataset die - either Measured, Raw Data Completed, or Analysis Completed",
    ),
)


class DataSet(db.Model, NameDescriptionMixin, TimestampMixin):
    """A dataset is a human-curated set of measurements"""

    owner_id = db.Column(
        db.ForeignKey("maskhub_user.id"),
        nullable=True,
        index=True,
        doc="User who owns the project",
    )
    owner = db.relationship(
        "MaskhubUser",
        backref=db.backref("data_sets"),
        foreign_keys=[owner_id],
    )
    project_id = db.Column(
        db.Integer,
        db.ForeignKey("project.id"),
        nullable=False,
        index=True,
        doc="Parent project",
    )
    project = db.relationship("Project", backref=db.backref("data_sets"))
    study_id = db.Column(
        db.Integer,
        db.ForeignKey("study.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
        doc="Parent study",
    )
    study = db.relationship("Study", backref=db.backref("data_sets", cascade="all, delete"))
    study_meta = db.deferred(
        db.Column(
            JSON,
            doc="""Used to automatically or on-demand add measurements to the dataset. Valid arguments: device_group_name, device_ids, measurement_type_name, temperatures, stations, run_ids, and is_por.""",  # noqa
        )
    )
    measurements = db.relationship(
        "Measurement",
        secondary=measurement_dataset_association,
        backref=db.backref("data_sets", lazy="selectin"),
    )
    experiment_name = db.Column(
        db.String(256),
        default=None,
        nullable=True,
        index=True,
        doc="The name of the experiment this dataset is used to track",
    )
    has_experiment_recipe = db.Column(
        db.Boolean,
        default=False,
        nullable=False,
        index=True,
        doc="Whether or not the dataset contains an experiment recipe",
    )
    allow_failed = db.Column(
        db.Boolean,
        default=False,
        nullable=False,
        doc="True if this dataset allows failed measurements",
    )
    allow_bad = db.Column(
        db.Boolean,
        default=False,
        nullable=False,
        doc="True if this dataset allows bad measurements",
    )
    analysis = db.relationship("Analysis", back_populates="dataset", cascade="all, delete")
    test_requests = db.relationship(
        "TestRequest",
        secondary=data_set_test_request_association,
        back_populates="data_sets",
    )


class Label(db.Model, MetaMixin):
    """A text label, not designated as a port"""

    text = db.Column(db.String(256), doc="Label text")
    x = db.Column(db.Float, doc="Relative X location")
    y = db.Column(db.Float, doc="Relative Y location")
    type = db.Column(db.String(256), doc="Label type")
    is_input = db.Column(
        db.Boolean,
        default=False,
        nullable=False,
        doc="True if this label annotates an input port",
    )

    cell_id = db.Column(
        db.Integer,
        db.ForeignKey("cell.id"),
        index=True,
        nullable=False,
        doc="Parent cell",
    )
    cell = db.relationship("Cell", backref=db.backref("labels"))


class Layermap(db.Model, NameDescriptionMixin):
    """A layer map, imported from Klayout"""

    mapping = db.Column(JSON, doc="Klayout LYP data represented as JSON")
    raw = db.deferred(db.Column(db.Text, doc="Raw Klayout LYP (XML) data"))


maskhubuser_project_association = db.Table(
    "maskhubuser_project_association",
    db.Model.metadata,
    db.Column(
        "maskhub_user_id",
        db.Integer,
        db.ForeignKey("maskhub_user.id", ondelete="CASCADE"),
        index=True,
    ),
    db.Column(
        "project_id",
        db.Integer,
        db.ForeignKey("project.id", ondelete="CASCADE"),
        index=True,
    ),
)


class MaskhubUser(db.Model):
    """User information, such as the API access token"""

    username = db.Column(db.String(256), nullable=False, unique=True, doc="Username")
    name = db.Column(db.String(256), nullable=False, doc="Name")
    service_account = db.Column(
        db.Boolean,
        default=False,
        nullable=False,
        doc="True if this is a service account",
    )
    last_login = db.Column(
        db.DateTime(),
        default=func.now(),
        nullable=False,
        doc="Timestamp of most recent login",
    )
    jwt = db.Column(db.String(1024), nullable=False, doc="JSON Web Token")
    favourites = db.relationship(
        "Project",
        secondary=maskhubuser_project_association,
    )
    pinned_models = db.Column(
        db.Text,
        nullable=True,
        default="mask,teststation,measurement,wafer,run,testrequest",
        doc="Controls display of links in the WebUI sidebar",
    )
    sidebar_preference = db.Column(db.String, nullable=False, default="auto", doc="Hide/collapse/auto sidebar")


class Testsite(db.Model, UniqueNameMixin, DescriptionMixin, MetaMixin):
    """Testsite information"""

    __table_args__ = (
        CheckConstraint(
            """
            (wafer_dies IS NULL OR wafer_dies = 'null' OR wafer_dies = '[]')
            OR
            (
            die_size_x IS NOT NULL AND
            die_size_y IS NOT NULL AND
            die_offset_x IS NOT NULL AND
            die_offset_y IS NOT NULL
            )
            """,
            name="check_wafer_dies_requires_die_fields",
        ),
    )

    project_id = db.Column(
        db.Integer,
        db.ForeignKey("project.id"),
        nullable=False,
        index=True,
        doc="Parent project",
    )
    project = db.relationship("Project", backref=db.backref("testsites"))
    wafer_dies = db.Column(
        JSON,
        default=[],
        nullable=True,
        doc='List of dies in the wafer map. JSON Structure: [{"mes_id": 1, "x": 0, "y": 1}, ...] where "mes_id" is an integer identifier and x and y are coordinates. Leave empty for testsites that only come as individual dies.',  # noqa
    )
    die_size_x = db.Column(
        db.Float,
        nullable=True,
        doc=(
            "Horizontal pitch between adjacent dies on the wafer map, including any spacing or scribe lines, in mm. "
            'REQUIRED if "Wafer Dies" are selected.'
        ),
    )
    die_size_y = db.Column(
        db.Float,
        nullable=True,
        doc=(
            "Vertical pitch between adjacent dies on the wafer map, including any spacing or scribe lines, in mm. "
            'REQUIRED if "Wafer Dies" are selected.'
        ),
    )
    die_offset_x = db.Column(
        db.Float,
        nullable=True,
        doc=(
            "Offset from the center of the wafer to the bottom-left of the (0,0) die in mm. "
            'REQUIRED if "Wafer Dies" are selected. '
            "To ensure proper scaling in plots, values with an absolute magnitude greater than 1 will be normalized relative to die_size_x in the database."  # noqa
        ),
    )
    die_offset_y = db.Column(
        db.Float,
        nullable=True,
        doc=(
            "Offset from the center of the wafer to the bottom-left of the (0,0) die in mm. "
            'REQUIRED if "Wafer Dies" are selected. '
            "To ensure proper scaling in plots, values with an absolute magnitude greater than 1 will be normalized relative to die_size_y in the database."  # noqa
        ),
    )
    die_selection_presets = db.Column(
        JSON,
        default=[],
        nullable=True,
        doc=(
            "This is a list of die selection options in JSON format. "
            "The structure follows: [{'name': 'Default (12 Dies)', 'value': [[-1, 1], ...]}, ...], "
            "where 'name' represents the display text and 'value' is a list of x and y die coordinates. "
            "If left empty, a default value including all dies will be added automatically."
        ),
    )
    wafer_map_submitted_to_mes = db.Column(
        db.Boolean,
        default=False,
        nullable=True,
        doc="True if the testsite wafer map has been submitted to MES",
    )
    has_wafer_map = db.Column(
        db.Boolean,
        default=False,
        nullable=True,
        doc="True if the testsite has a wafer map image attached.",
    )


subassembly_definition_standard_test_test_station_association = db.Table(
    "subassembly_definition_standard_test_test_station_association",
    db.Column(
        "subassembly_definition_standard_test_id",
        db.Integer,
        db.ForeignKey("subassembly_definition_standard_test.id", ondelete="CASCADE", name="fkey_sadst_ts_association_sadst_id"),
    ),
    db.Column(
        "test_station_id",
        db.Integer,
        db.ForeignKey("test_station.id", ondelete="CASCADE", name="fkey_sadst_ts_association_ts_id"),
    ),
)

Index(
    "ix_sadst_test_station_association_test_station_id",
    subassembly_definition_standard_test_test_station_association.c.test_station_id,
)
Index(
    "ix_sadst_test_station_association_sadst_id",
    subassembly_definition_standard_test_test_station_association.c.subassembly_definition_standard_test_id,
)


test_station_test_station_group_association = db.Table(
    "test_station_test_station_group_association",
    db.Column(
        "test_station_group_id",
        db.Integer,
        db.ForeignKey("test_station_group.id", name="fkey_test_station_group_group_id"),
    ),
    db.Column(
        "test_station_id",
        db.Integer,
        db.ForeignKey("test_station.id", name="fkey_test_station_group_station_id"),
    ),
)

Index(
    "ix_test_station_group_group_id",
    test_station_test_station_group_association.c.test_station_group_id,
)
Index(
    "ix_test_station_group_test_station_id",
    test_station_test_station_group_association.c.test_station_id,
)


class TestStation(db.Model, UniqueNameMixin, DescriptionMixin, MetaMixin):
    """A test station which is used to and gather experimental data"""

    status = db.Column(
        db.Text,
        nullable=False,
        default="No status set",
        index=True,
        doc="Status string",
    )
    code = db.Column(
        db.Integer,
        nullable=False,
        default=0,
        doc="Values less than zero represent an error state",
    )
    last_updated = db.Column(db.DateTime, default=func.now(), doc="Timestamp of last update")
    version = db.Column(db.String(256), doc="PsiQTest version used for most recent update")
    signal = db.Column(
        db.DateTime,
        default=None,
        nullable=True,
        index=True,
        doc="Last time a signal (real heartbeat) was pushed to a teststation",
    )
    hostname = db.Column(
        db.String,
        default=None,
        nullable=True,
        index=True,
        doc="Non-static teststation address used to trigger runs from test request",
    )
    spc_days_overdue = db.Column(
        db.Integer,
        default=10,
        nullable=True,
        index=True,
        doc="Threshold days for a SPC to be overdue",
    )
    test_requests = db.relationship(
        "TestRequest",
        secondary=test_request_station_compatibility,
        back_populates="compatible_stations",
    )
    standard_tests = db.relationship(
        "StandardTest",
        secondary=standard_test_test_station_association,
        back_populates="compatible_stations",
    )
    subassembly_standard_tests = db.relationship(
        "SubassemblyDefinitionStandardTest",
        secondary=subassembly_definition_standard_test_test_station_association,
        back_populates="compatible_stations",
    )
    test_station_groups = db.relationship(
        "TestStationGroup",
        secondary=test_station_test_station_group_association,
        back_populates="test_stations",
    )


class TestStationGroup(db.Model, UniqueNameMixin, DescriptionMixin):
    test_stations = db.relationship(
        "TestStation",
        secondary=test_station_test_station_group_association,
        back_populates="test_station_groups",
    )


class Heuristic(db.Model, NameDescriptionMixin):
    """Models a heuristic which checks measurements"""

    message = db.Column(db.Text, nullable=False, doc="Message shown on error")
    function = db.Column(
        db.String(256),
        nullable=False,
        doc="Name of Python function used to compute heuristic value",
    )
    criteria = db.Column(JSON, nullable=False, doc="Criteria to select relevant measurements")
    parameters = db.Column(JSON, nullable=False, doc="Parameters to pass to the heuristic function")


class HeuristicResult(db.Model, MetaMixin, TimestampMixin):
    """The result of calculating a heuristic on some measurement"""

    measurement_id = db.Column(
        db.Integer,
        db.ForeignKey("measurement.id"),
        index=True,
        nullable=False,
        doc="Measurement under evaluation",
    )
    measurement = db.relationship(
        "Measurement",
        backref=db.backref("heuristic_results", lazy="joined"),
        cascade_backrefs=False,
    )
    heuristic_id = db.Column(
        db.Integer,
        db.ForeignKey("heuristic.id"),
        nullable=False,
        index=True,
        doc="Heuristic used",
    )
    heuristic = db.relationship(
        "Heuristic",
        backref=db.backref("heuristic_results", cascade="delete"),
        lazy="joined",
    )
    success = db.Column(
        db.Boolean,
        nullable=True,
        index=True,
        doc="True if the measurement passed the heuristic test",
    )
    exception = db.Column(
        db.Text,
        nullable=True,
        doc="Stack trace in event of exception during heuristic evaluation",
    )


class BinListStrategies(Enum):
    list_first = "First in List"
    list_median = "List Median"
    list_mean = "List Mean"
    list_min = "List Minimum"
    list_max = "List Maximum"


class Spec(db.Model, UniqueNameMixin, DescriptionMixin):
    pass


class SpecLimit(db.Model, DescriptionMixin):
    __table_args__ = (
        db.UniqueConstraint(
            "spec_id",
            "analysis_function",
            "analysis_key",
            "thread_number",
            "is_latest",
            name="unique_is_latest_throughout_spec_limit_revisions",
        ),  # noqa
    )
    user_id = db.Column(
        db.ForeignKey("maskhub_user.id"),
        nullable=False,
        index=True,
        doc="User who created the spec limit revision.",
    )
    user = db.relationship(
        "MaskhubUser",
        backref=db.backref("spec_limits"),
        foreign_keys=[user_id],
    )
    spec_id = db.Column(
        db.Integer,
        db.ForeignKey("spec.id", name="fkey_spec_limit_limit_id"),
        nullable=False,
        index=True,
        doc="Parent Spec",
    )
    spec = db.relationship("Spec", backref=db.backref("limits"))
    analysis_function = db.Column(
        db.String(256),
        nullable=False,
        doc="Name of Python function used to compute analysis keys",
    )
    analysis_key = db.Column(
        db.String(256),
        nullable=False,
        doc="Name of analysis key used to compute the spec result",
    )
    bin_list_strategy = db.Column(
        db.String,
        default=BinListStrategies.list_first.value,
        doc="Determines the strategy used for grading if the value returned by the analysis key is a list or iterable",
    )
    bin_limits = db.Column(
        JSON,
        nullable=False,
        doc="List = [A', A, B, C, ...] bin values with the same units as the analysis key output. Comparisons at bin limit boundaries choose the higher bin (So a value equal to A' will return an F grading). List must be monotonically increasing or decreasing.",  # noqa
    )
    criteria = db.Column(JSON, default={}, doc="Criteria to select relevant analyses")
    hash = db.Column(
        db.String(256),
        nullable=False,
        index=True,
        doc="Hash of parameters and criteria",
    )
    thread_number = db.Column(db.Integer, doc="An number that ties all revisions of a spec limit")
    revision = db.Column(db.Integer, nullable=False, default=0, doc="Number of revisions on limit")
    is_latest = db.Column(
        db.Boolean,
        doc="True if the spec limit or associated measurements are known to have bad data",
    )
    maskhub_version = db.Column(
        db.String(64),
        nullable=False,
        doc="Maskhub version at the time of spec limit revision",
    )

    @property
    def name(self):
        return f"{self.analysis_function}_{self.analysis_key}"


class SpecLimitResult(db.Model, TimestampMixin):
    spec_limit_id = db.Column(
        db.Integer,
        db.ForeignKey("spec_limit.id", name="fkey_spec_limit_results_limit_id"),
        nullable=False,
        index=True,
        doc="Parent Spec Limit",
    )
    spec_limit = db.relationship("SpecLimit", backref=db.backref("spec_limit_results"))
    analysis_id = db.Column(
        db.Integer,
        db.ForeignKey("analysis.id", name="fkey_spec_limit_result_analysis_id"),
        nullable=False,
        index=True,
        doc="Parent Analysis",
    )
    analysis = db.relationship("Analysis", backref=db.backref("spec_limit_results"))
    grade = db.Column(
        db.String(8),
        nullable=False,
        index=True,
        doc="Bin Grade",
    )

    @property
    def name(self):
        return f"Result on {self.spec_limit.name}"


class Heartbeat(db.Model, MetaMixin, TimestampMixin):
    """Status of a test station at some point in time"""

    __table_args__ = (sqlalchemy.Index("ix_heartbeat_teststation_timestamp_id", "teststation_id", "timestamp", "id"),)

    wafer_id = db.Column(
        db.ForeignKey("wafer.id", ondelete="CASCADE", name="fkey_heartbeat_wafer"),
        nullable=True,
        index=True,
        doc="The wafer.",
    )
    wafer = db.relationship("Wafer", backref=db.backref("heartbeats", cascade="all, delete"), foreign_keys=[wafer_id])

    die_id = db.Column(
        db.ForeignKey("die.id", ondelete="CASCADE", name="fkey_heartbeat_die"),
        nullable=True,
        index=True,
        doc="The die.",
    )
    die = db.relationship(
        "Die",
        backref=db.backref(
            "heartbeats",
            cascade="all, delete",
        ),
        foreign_keys=[die_id],
    )

    teststation_id = db.Column(
        db.Integer,
        db.ForeignKey("test_station.id", ondelete="CASCADE", name="heartbeat_test_station_id_fkey"),
        nullable=False,
        index=True,
        doc="Test station",
    )

    teststation = db.relationship(
        TestStation,
        backref=db.backref(
            "heartbeats",
            lazy="dynamic",
            order_by="desc(Heartbeat.timestamp)",
            cascade="all, delete",
        ),
    )

    run_id = db.Column(
        db.Integer, db.ForeignKey("run.id", ondelete="CASCADE", name="heartbeat_run_id_fkey"), nullable=True, index=True, doc="Run"
    )
    run = db.relationship(
        Run,
        backref=db.backref(
            "heartbeats",
            cascade="all, delete",
        ),
    )

    status = db.Column(db.Text, nullable=False, doc="Status string")
    code = db.Column(db.Integer, nullable=False, doc="Negative values indicate an error state")
    exception = db.Column(db.Text, doc="Stack trace in event of error")
    current_iteration = db.Column(db.Integer, doc="Current iteration number")
    total_iterations = db.Column(db.Integer, doc="Total iterations in run")
    failed_iterations = db.Column(db.Integer, doc="Cumulative number of failed iterations")
    version = db.Column(db.String(256), doc="PsiQTest version number")


class CloudJobStatus(Enum):
    submitted = "Submitted"
    running = "Running"
    failed = "Failed"
    completed = "Completed"


class CloudJobType(Enum):
    storage = "App Storage"
    analysis = "Analysis"
    heuristic = "Heuristic"
    spec = "Spec"


class CloudJob(db.Model, NameMixin):
    """Cloud architecture jobs submitted and their status"""

    submitter_id = db.Column(
        db.ForeignKey("maskhub_user.id"),
        nullable=True,
        index=True,
        doc="User who triggered this cloud job",
    )

    submitter = db.relationship("MaskhubUser", backref=db.backref("cloudjob"), foreign_keys=[submitter_id])

    submitted_at = db.Column(
        db.DateTime,
        nullable=False,
        default=func.now(),
        doc="Submitted timestamp (UTC)",
    )

    updated_at = db.Column(
        db.DateTime,
        nullable=False,
        default=func.now(),
        index=True,
        doc="Last updated timestamp (UTC)",
    )

    job_type = db.Column(
        db.Text,
        index=True,
        nullable=False,
        doc="Specifies job type - i.e., analysis, storage, machine learning",
    )

    target_model = db.Column(
        db.Text,
        index=True,
        nullable=False,
        doc="Model class for which the job was submitted for - i.e. Mask, Run, Wafer",
    )

    status = db.Column(db.String, nullable=False, index=True, doc="The current status of the job.")

    step = db.Column(db.String, nullable=True, doc="Job step")

    percent_complete = db.Column(db.Integer, nullable=True, doc="Job percent completion")

    exception = db.Column(db.Text, nullable=True, doc="Stack trace in event of error")

    cold_start_duration = db.Column(
        db.Interval,
        nullable=True,
        doc="Duration of the job from when it was submitted until it started running",
    )

    duration = db.Column(
        db.Interval,
        nullable=True,
        index=True,
        doc="Total duration of the job in seconds",
    )

    message_body = db.Column(
        JSON,
        nullable=True,
        doc="Message body sent to the queue that acts as job context data",
    )

    context_meta = db.Column(
        JSON,
        nullable=True,
        doc="Lambda function metadata received from its context",
    )


measurement_analysis_association = db.Table(
    "measurement_analysis_association",
    db.Model.metadata,
    db.Column(
        "measurement_id",
        db.ForeignKey("measurement.id", ondelete="CASCADE"),
        index=True,
    ),
    db.Column("analysis_id", db.ForeignKey("analysis.id", ondelete="CASCADE"), index=True),
)


analysis_analysis_association = db.Table(
    "analysis_analysis_association",
    db.Column(
        "reference_analysis_id",
        db.ForeignKey("analysis.id", name="fkey_self_reference_analysis", ondelete="CASCADE"),
        index=True,
        nullable=False,
    ),
    db.Column(
        "dependent_analysis_id",
        db.ForeignKey("analysis.id", name="fkey_self_dependent_analysis", ondelete="CASCADE"),
        index=True,
        nullable=False,
    ),
    db.CheckConstraint(
        "reference_analysis_id != dependent_analysis_id",
        name="cannot_self_associate_analyses",
    ),
    db.UniqueConstraint("reference_analysis_id", "dependent_analysis_id", name="unique_self_analysis_association"),
)


class Analysis(db.Model):
    """Stores analysis data"""

    __table_args__ = (
        CheckConstraint(
            "1 = (CASE WHEN measurement_id IS NOT NULL THEN 1 ELSE 0 END + \
                              CASE WHEN die_id IS NOT NULL THEN 1 ELSE 0 END + \
                              CASE WHEN subassembly_id IS NOT NULL THEN 1 ELSE 0 END + \
                              CASE WHEN dataset_id IS NOT NULL THEN 1 ELSE 0 END + \
                              CASE WHEN wafer_id IS NOT NULL THEN 1 ELSE 0 END + \
                              CASE WHEN run_id IS NOT NULL THEN 1 ELSE 0 END + \
                              CASE WHEN device_id IS NOT NULL THEN 1 ELSE 0 END + \
                              CASE WHEN device_group_id IS NOT NULL THEN 1 ELSE 0 END + \
                              CASE WHEN attachment_id IS NOT NULL THEN 1 ELSE 0 END)",
            name="analysis_ids_xor_constraint",
        ),
    )
    timestamp = db.Column(
        db.DateTime,
        nullable=False,
        default=func.now(),
        index=True,
        doc="Timestamp (UTC) for when the analysis was first calculated",
    )
    meta = db.deferred(db.Column(JSON, doc="Metadata that contextualizes output"))
    output = db.deferred(db.Column(JSON, doc="Output of analysis", nullable=False))
    function_name = db.Column(
        db.String(256),
        index=True,
        nullable=False,
        doc="Name given to analysis function",
    )
    parameters = db.deferred(db.Column(JSON, doc="Parameters passed to the function", nullable=False))
    software_name = db.Column(
        db.String,
        nullable=True,
        index=True,
        default="maskhub",
        doc="Software application or framework used to execute the analysis.",
    )
    version = db.Column(
        db.String(256),
        index=False,
        nullable=False,
        doc="Software version the analysis code executed on.",
    )
    input_hash = db.Column(
        db.String(32),
        nullable=False,
        index=True,
        doc="Hash of parameters and function name",
    )
    result_hash = db.Column(
        db.String(32),
        nullable=False,
        index=True,
        doc="Hash of output and meta",
    )
    is_bad = db.Column(
        db.Boolean,
        default=False,
        nullable=False,
        index=True,
        doc="True if the analysis or associated measurements are known to have bad data",
    )
    is_por = db.Column(
        db.Boolean,
        default=False,
        nullable=False,
        index=True,
        doc="True if the analysis is known to be a plan of record",
    )
    is_latest = db.Column(
        db.Boolean,
        default=True,
        nullable=True,
        index=True,
        doc="True if the analysis is latest for given configuration (manifest or measurement type map)",
    )
    is_flagged = db.Column(
        db.Boolean,
        default=False,
        nullable=True,
        index=True,
        doc="Indicates whether the analysis caught flags during its execution",
    )
    is_api_submission = db.Column(
        db.Boolean,
        default=False,
        nullable=True,
        index=True,
        doc="True if the analysis was submitted via the API.",
    )
    has_report = db.Column(
        db.Boolean,
        default=False,
        doc="True if the analysis has an associated screening report - valid for wafer-level functions",
    )
    supplementary_plots = db.deferred(
        db.Column(
            JSON,
            doc="Paths for where the intermediary plots that contextualize analysis steps are stored",
        )
    )
    summary_plot = db.Column(
        db.String(256),
        index=False,
        nullable=False,
        doc="Path where the analysis summary plot is stored",
    )
    measurement_id = db.Column(
        db.Integer,
        db.ForeignKey("measurement.id", name="analysis_measurement_id_fkey", ondelete="CASCADE"),
        index=True,
        nullable=True,
        doc="Measurement ID the analysis was triggered for",
    )
    measurements = db.relationship(
        "Measurement",
        secondary=measurement_analysis_association,
        backref=db.backref("analysis", lazy="select", cascade="all, delete"),
    )
    die_id = db.Column(
        db.Integer,
        db.ForeignKey("die.id", name="analysis_die_id_fkey", ondelete="CASCADE"),
        index=True,
        nullable=True,
        doc="Die ID the analysis was triggered for",
    )
    die = db.relationship("Die", backref=db.backref("analysis", cascade="all, delete"))
    wafer_id = db.Column(
        db.Integer,
        db.ForeignKey("wafer.id", name="analysis_wafer_id_fkey", ondelete="CASCADE"),
        index=True,
        nullable=True,
        doc="Wafer ID the analysis was triggered for",
    )
    wafer = db.relationship("Wafer", backref=db.backref("analysis", cascade="all, delete"))
    run_id = db.Column(
        db.Integer,
        db.ForeignKey("run.id", name="analysis_run_id_fkey", ondelete="CASCADE"),
        index=True,
        nullable=True,
        doc="Run ID the analysis was triggered for",
    )
    run = db.relationship("Run", backref=db.backref("analysis", cascade="all, delete"))
    subdie_id = db.Column(
        db.Integer,
        db.ForeignKey("subdie.id", name="analysis_subdie_id_fkey", ondelete="CASCADE"),
        index=True,
        nullable=True,
        doc="Subdie ID the analysis was triggered for",
    )
    subdie = db.relationship("Subdie", back_populates="analysis")
    subassembly_id = db.Column(
        db.Integer,
        db.ForeignKey("subassembly.id", name="analysis_subassembly_id_fkey", ondelete="CASCADE"),
        index=True,
        nullable=True,
        doc="Subassembly ID the analysis was triggered for",
    )
    subassembly = db.relationship("Subassembly", back_populates="analysis")
    dataset_id = db.Column(
        db.Integer,
        db.ForeignKey("data_set.id", name="analysis_data_set_id_fkey", ondelete="CASCADE"),
        index=True,
        nullable=True,
        doc="Dataset ID the analysis was triggered for",
    )
    dataset = db.relationship("DataSet", back_populates="analysis")
    device_id = db.Column(
        db.Integer,
        db.ForeignKey("device.id", name="analysis_device_id_fkey", ondelete="CASCADE"),
        index=True,
        nullable=True,
        doc="Device ID the analysis was triggered for",
    )
    device = db.relationship("Device", back_populates="analysis")
    device_group_id = db.Column(
        db.Integer,
        db.ForeignKey("device_group.id", name="analysis_device_group_id_fkey", ondelete="CASCADE"),
        index=True,
        nullable=True,
        doc="Device group ID the analysis was triggered for",
    )
    device_group = db.relationship("DeviceGroup", back_populates="analysis")
    attachment_id = db.Column(
        db.Integer,
        db.ForeignKey("attachment.id", name="analysis_attachment_id_fkey", ondelete="CASCADE"),
        index=True,
        nullable=True,
        doc="Attachment ID the analysis was triggered for",
    )
    attachment = db.relationship("Attachment", back_populates="analysis")

    reference_analyses = db.relationship(
        "Analysis",
        secondary=analysis_analysis_association,
        primaryjoin="analysis_analysis_association.c.dependent_analysis_id == Analysis.id",
        secondaryjoin="analysis_analysis_association.c.reference_analysis_id == Analysis.id",
    )
    dependent_analyses = db.relationship(
        "Analysis",
        secondary=analysis_analysis_association,
        primaryjoin="analysis_analysis_association.c.reference_analysis_id == Analysis.id",
        secondaryjoin="analysis_analysis_association.c.dependent_analysis_id == Analysis.id",
        overlaps="reference_analyses",
    )

    @property
    def name(self):
        mapping = {
            "Measurement": self.measurement_id,
            "Device": self.device_id,
            "Device Group": self.device_group_id,
            "Run": self.run_id,
            "Die": self.die_id,
            "Wafer": self.wafer_id,
            "Subassembly": self.subassembly_id,
            "Dataset": self.dataset_id,
            "Attachment": self.attachment_id,
        }
        model_id = f"{[str(k) + ' #' + str(v) for k, v in mapping.items() if v][0]}"
        return f"{self.function_name} on {model_id}"

    @property
    def measurement(self):
        if self.measurements:
            return self.measurements[0]
        elif self.measurement_id:
            return self.query.get(self.measurement_id)
        return None


class MetrologyTestStatusCode(Enum):
    waiting_for_wafer_test = "Waiting For Wafer-Level Test"
    waiting_for_previous_test = "Waiting For Previous Test"
    ready = "Ready For Testing"
    in_progress = "In Progress"
    completed = "Completed"
    moved_out = "Moved out"

    @classmethod
    def is_valid_sql_constraint(cls):
        return "(" + ",".join(map(lambda x: f"'{x.value}'", cls)) + ")"

    @classmethod
    def values(cls):
        return (status.value for status in cls)


metrology_request_step_association = db.Table(
    "metrology_request_step_association",
    db.Model.metadata,
    db.Column(
        "metrology_request_id",
        db.ForeignKey("metrology_request.id", ondelete="CASCADE"),
        nullable=False,
    ),
    db.Column(
        "metrology_step_id",
        db.ForeignKey("metrology_step.id", ondelete="CASCADE"),
        index=True,
        unique=True,
        nullable=False,
    ),
    db.Column(
        "step_number",
        db.Integer(),
        index=True,
        nullable=False,
    ),
    db.UniqueConstraint("metrology_request_id", "step_number", name="uix_request_has_unique_order"),
)


class MetrologyRequest(db.Model, MetaMixin):
    """Request for metrology tests"""

    __table_args__ = (
        sqlalchemy.Index(
            "ix_wafer_name_chip_unique",
            "wafer_name",
            (sqlalchemy.text("COALESCE(chip, 392714)")),
            unique=True,
        ),
        db.CheckConstraint(f"status_code IN {MetrologyTestStatusCode.is_valid_sql_constraint()}"),
        db.CheckConstraint("LENGTH(wafer_name) == 10 OR LENGTH(wafer_name) == 12"),
    )

    request_name = db.Column(db.String, nullable=False, index=True, doc="Name of request")
    requester_id = db.Column(
        db.ForeignKey("maskhub_user.id"),
        nullable=True,
        index=True,
        doc="User who submitted this metrology request",
    )
    requester = db.relationship(MaskhubUser, backref=db.backref("maskhub_user"), foreign_keys=[requester_id])
    priority = db.Column(
        db.Integer,
        nullable=False,
        index=True,
        doc="Test priority from 0 (high) to 2 (low)",
    )
    wafer_name = db.Column(db.String, index=True, nullable=False, doc="Wafer ID")
    chip = db.Column(db.Integer, index=True, nullable=True, doc="Chip number")
    created = db.Column(
        db.DateTime,
        nullable=False,
        default=func.now(),
        index=True,
        doc="Created Timestamp (UTC)",
    )
    last_updated = db.Column(
        db.DateTime,
        nullable=False,
        default=func.now(),
        index=True,
        doc="Updated Timestamp (UTC)",
    )
    status_code = db.Column(
        db.String,
        nullable=False,
        index=True,
        doc="Status of request",
    )
    process_type = db.Column(db.String, default="Unspecified", doc="Process used to create this film")
    material_size = db.Column(db.String, default="", doc="Size/geometry of material")
    program = db.Column(
        db.String,
        default="",
        doc="Program of this wafer",
    )
    project_id = db.Column(
        db.Integer,
        db.ForeignKey("project.id"),
        nullable=True,
        doc="Parent project",
    )
    requested_completion_date = db.Column(
        db.DateTime,
        nullable=True,
        default=None,
        doc="Date when this request should be fully tested",
    )
    is_bad = db.Column(
        db.Boolean,
        default=False,
        nullable=True,
        index=True,
        doc="True if the material is known to have failed",
    )
    metrology_steps = db.relationship(
        "MetrologyStep",
        secondary=metrology_request_step_association,
        back_populates="metrology_request",
        cascade="all, delete",
        lazy="select",
    )

    @property
    def name(self):
        chip_str = f"-{self.chip}".zfill(4) if self.chip is not None else ""
        request_str = f":: {self.request_name}" if len(self.request_name) else ""
        return f"{self.wafer_name}{chip_str} {request_str}"


class MetrologyStationStatusCode(Enum):
    unscheduled_time = "Unscheduled Time"
    unscheduled_down = "Unscheduled Down"
    scheduled_down = "Scheduled Down"
    engineering = "Engineering"
    standby = "Standby"
    productive = "Productive"

    @classmethod
    def is_valid_sql_constraint(cls):
        return "(" + ",".join(map(lambda x: f"'{x.value}'", cls)) + ")"

    @classmethod
    def values(cls):
        return (status.value for status in cls)


class MetrologyStation(db.Model):
    """A metrology tool that measures material properties"""

    __table_args__ = (db.CheckConstraint(f"status_code IN {MetrologyStationStatusCode.is_valid_sql_constraint()}"),)

    name = db.Column(
        db.String,
        nullable=False,
        unique=True,
        index=True,
        doc="Name of metrology station",
    )
    status_code = db.Column(
        db.String,
        index=True,
        default=MetrologyStationStatusCode.unscheduled_time.value,
        doc="Status code to track productivity",
    )
    status = db.Column(
        db.String,
        index=False,
        default="",
        doc="Status of metrology station",
    )
    last_updated = db.Column(
        db.DateTime,
        default=func.now(),
        nullable=False,
        doc="Timestamp of latest update",
    )


class MetrologyStationUpdate(db.Model):
    """Record of events related to MetrologyStation status_code or status"""

    __table_args__ = (db.CheckConstraint(f"status_code IN {MetrologyStationStatusCode.is_valid_sql_constraint()}"),)

    station_name = db.Column(
        db.String,
        db.ForeignKey("metrology_station.name", ondelete="CASCADE"),
        nullable=False,
        index=True,
        doc="Station for metrology test",
    )
    station = db.relationship(
        MetrologyStation,
        backref=db.backref(
            "metrology_station_update",
            lazy="dynamic",
            cascade="all, delete",
        ),
    )
    status_code = db.Column(
        db.String,
        index=True,
        doc="Status code from MetrologyStationStatusCode",
    )
    status = db.Column(
        db.String,
        index=False,
        doc="Status of metrology station",
    )
    timestamp = db.Column(
        db.DateTime,
        default=func.now(),
        nullable=False,
        doc="Timestamp of last update",
    )


class MetrologyStep(db.Model):
    """Individual test on a metrology station"""

    __table_args__ = (db.CheckConstraint(f"status_code IN {MetrologyTestStatusCode.is_valid_sql_constraint()}"),)

    recipe = db.Column(db.Text, nullable=False, index=False, doc="Recipe to use on tool")
    instruction = db.Column(db.Text, nullable=False, index=False, doc="Operator instructions")
    notes = db.Column(
        db.Text,
        nullable=False,
        index=False,
        default="",
        doc="Operator notes from testing",
    )
    move_in = db.Column(
        db.DateTime,
        nullable=True,
        index=False,
        doc="Time material arrived at station",
    )
    start = db.Column(
        db.DateTime,
        nullable=True,
        index=False,
        doc="Time test started",
    )
    stop = db.Column(
        db.DateTime,
        nullable=True,
        index=False,
        doc="Time test completed",
    )
    move_out = db.Column(
        db.DateTime,
        nullable=True,
        index=False,
        doc="Time material left station",
    )
    status_code = db.Column(
        db.String,
        nullable=False,
        index=True,
        doc="Status of step",
    )

    station_name = db.Column(
        db.String,
        db.ForeignKey("metrology_station.name", ondelete="CASCADE"),
        nullable=False,
        index=True,
        doc="Tool for metrology test",
    )
    station = db.relationship(
        MetrologyStation,
        backref=db.backref(
            "metrology_step",
            lazy="dynamic",
            cascade="all, delete",
        ),
    )
    metrology_request = db.relationship(
        "MetrologyRequest",
        secondary=metrology_request_step_association,
        back_populates="metrology_steps",
        lazy="select",
        uselist=False,
    )
    additional_fields = db.Column(
        JSON,
        default={},
        doc="Additional fields",
    )

    @property
    def name(self):
        return f"{self.metrology_request.name}'s {self.station_name} step"


class MetrologyData(db.Model):
    """Data associated with a MetrologyStep"""

    filename = db.Column(
        db.String,
        nullable=False,
        index=True,
        unique=True,
        doc="Filepath associated with this step",
    )
    data = db.deferred(db.Column(JSON, nullable=False, default={}, doc="Data extracted from file"))
    metrology_step_id = db.Column(
        db.Integer,
        db.ForeignKey("metrology_step.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
        doc="Step associated with data",
    )
    metrology_step = db.relationship(
        MetrologyStep,
        backref=db.backref(
            "metrology_data",
            lazy="dynamic",
            cascade="all, delete",
        ),
    )
    timestamp = db.Column(
        db.DateTime,
        default=func.now(),
        nullable=False,
        doc="Timestamp of last update",
    )


sad_standard_test_subassembly_definition_association = db.Table(
    "sad_standard_test_subassembly_definition_association",
    db.Model.metadata,
    db.Column(
        "subassembly_definition_id",
        db.Integer,
        db.ForeignKey("subassembly_definition.id", ondelete="CASCADE", name="fkey_sad_sadst_association_sad_id"),
    ),
    db.Column(
        "subassembly_definition_standard_test_id",
        db.Integer,
        db.ForeignKey("subassembly_definition_standard_test.id", ondelete="CASCADE", name="fkey_sad_sadst_association_sadst_id"),
    ),
)


class SubassemblyDefinition(db.Model):
    name = db.Column(
        db.String(30),
        unique=True,
        index=True,
        nullable=False,
        doc="Name of the object, must be unique across the table and less than 30 characters",
    )
    purpose = db.Column(db.Text, nullable=False, doc="Human-readable description. Markdown is supported")
    created_date = db.Column(
        db.DateTime,
        nullable=False,
        default=func.now(),
        index=True,
        doc="Time the subassembly definition was first ingested into TMDB",
    )
    description = db.Column(db.String(255), doc="Human-readable description", nullable=False)
    bom_name = db.Column(
        db.String(100),
        index=True,
        nullable=True,
        doc="BOM associated with the subassembly definition",
    )
    workflow_name = db.Column(
        db.String(100),
        index=True,
        nullable=True,
        doc="Workflow associated with the subassembly definition",
    )
    mes_last_changed_date = db.Column(
        db.DateTime,
        nullable=True,
        index=True,
        doc="Last time the manufacturing order ID for the subassembly definition was changed in MES (if applicable).",
    )
    last_changed_date = db.Column(
        db.DateTime,
        nullable=False,
        default=func.now(),
        index=True,
        doc="Time the subassembly definition was last updated on TMDB",
    )
    need_by_date = db.Column(
        db.DateTime,
        index=True,
        doc="Date the subassembly definition needs to be completed.",
    )
    reference_subassembly_definitions = db.relationship(
        "SubassemblyDefinition",
        secondary=subassembly_definition_subassembly_definition_association,
        primaryjoin="subassembly_definition_subassembly_definition_association.c.dependent_subassembly_definition_id == SubassemblyDefinition.id",  # noqa
        secondaryjoin="subassembly_definition_subassembly_definition_association.c.reference_subassembly_definition_id == SubassemblyDefinition.id",  # noqa
    )
    dependent_subassembly_definitions = db.relationship(
        "SubassemblyDefinition",
        secondary=subassembly_definition_subassembly_definition_association,
        primaryjoin="subassembly_definition_subassembly_definition_association.c.reference_subassembly_definition_id == SubassemblyDefinition.id",  # noqa
        secondaryjoin="subassembly_definition_subassembly_definition_association.c.dependent_subassembly_definition_id == SubassemblyDefinition.id",  # noqa
        overlaps="reference_subassembly_definitions",
    )
    optical_paths = db.relationship(
        "OpticalPath",
        secondary=optical_path_subassembly_definition_association,
        back_populates="subassembly_definitions",
    )
    subdies = db.relationship(
        "Subdie",
        secondary=subdie_subassembly_definition_association,
        back_populates="subassembly_definitions",
    )
    subassembly_requests = db.relationship(
        "SubassemblyRequest",
        back_populates="subassembly_definition",
        lazy="select",
        cascade="all, delete",
    )
    creator_id = db.Column(
        db.ForeignKey(
            "maskhub_user.id",
            name="subassembly_definition_creator_fkey",
        ),
        index=True,
        doc="User that created the subassembly definition.",
    )
    creator = db.relationship("MaskhubUser", foreign_keys=[creator_id])
    approval_status = db.Column(db.Boolean, index=True, doc="Un-reviewed if value is None, approved if True, and rejected if False")
    reviewer_id = db.Column(
        db.ForeignKey(
            "maskhub_user.id",
            name="subassembly_definition_reviewer_fkey",
        ),
        index=True,
        doc="User that reviewed the subassembly definition.",
    )
    reviewer = db.relationship("MaskhubUser", foreign_keys=[reviewer_id])
    review_timestamp = db.Column(
        db.DateTime,
        index=True,
        doc="Timestamp when the subassembly definition was reviewed (UTC)",
    )
    priority = db.Column(
        db.Integer,
        index=True,
        nullable=True,
        doc="Dispatcher priority of the definition. The lower the value, the more critical the test.",
    )
    designer_id = db.Column(
        db.ForeignKey(
            "maskhub_user.id",
            name="subassembly_definition_designer_fkey",
        ),
        index=True,
        doc="User that designed the subassembly definition.",
    )
    designer = db.relationship("MaskhubUser", foreign_keys=[designer_id])
    standard_tests = db.relationship(
        "SubassemblyDefinitionStandardTest",
        secondary=sad_standard_test_subassembly_definition_association,
        back_populates="subassembly_definitions",
    )
    fiber_array_units = db.relationship(
        "FiberArrayUnit",
        secondary=fiber_array_unit_subassembly_definition_association,
        back_populates="subassembly_definitions",
    )


subassembly_test_request_sad_standard_test_association = db.Table(
    "subassembly_test_request_sad_standard_test_association",
    db.Model.metadata,
    db.Column(
        "subassembly_test_request_id",
        db.Integer,
        db.ForeignKey("subassembly_test_request.id", ondelete="CASCADE", name="fkey_sadst_str_association_str_id"),
    ),
    db.Column(
        "subassembly_definition_standard_test_id",
        db.Integer,
        db.ForeignKey("subassembly_definition_standard_test.id", ondelete="CASCADE", name="fkey_sadst_str_association_sadst_id"),
    ),
)

Index(
    "ix_satr_sadst_association_sad_standard_test_id",
    subassembly_test_request_sad_standard_test_association.c.subassembly_definition_standard_test_id,
)
Index(
    "ix_satr_sadst_association_sa_test_request_id",
    subassembly_test_request_sad_standard_test_association.c.subassembly_test_request_id,
)


class SubassemblyDefinitionStandardTest(db.Model, NameDescriptionMixin):
    "Pre-defined test associated with each subassembly definition"

    subassembly_definitions = db.relationship(
        "SubassemblyDefinition",
        secondary=sad_standard_test_subassembly_definition_association,
        back_populates="standard_tests",
    )
    subassembly_test_requests = db.relationship(
        "SubassemblyTestRequest",
        secondary=subassembly_test_request_sad_standard_test_association,
        back_populates="standard_tests",
    )
    compatible_stations = db.relationship(
        "TestStation",
        secondary=subassembly_definition_standard_test_test_station_association,
        back_populates="subassembly_standard_tests",
    )
    status_changes = db.relationship("SubassemblyDefinitionStandardTestStatusChange", back_populates="standard_test")
    runfiles = db.relationship("SubassemblyDefinitionStandardTestRunfile", back_populates="standard_test")


class SubassemblyDefinitionStandardTestStatusChange(db.Model, DescriptionMixin):
    """Stores each time a subassembly definition standard test was modified or created"""

    __table_args__ = (
        sqlalchemy.Index("ix_sadst_status_change_standard_test_id", "standard_test_id"),
        sqlalchemy.Index("ix_sadst_status_change_timestamp", "timestamp"),
        sqlalchemy.Index("ix_sadst_status_change_user_id", "user_id"),
    )
    standard_test_id = db.Column(
        db.ForeignKey("subassembly_definition_standard_test.id", name="fkey_sadst_sadstsc_sadst_id"),
        nullable=False,
        doc="The test that was modified.",
    )
    standard_test = db.relationship(
        "SubassemblyDefinitionStandardTest",
        back_populates="status_changes",
    )
    user_id = db.Column(
        db.ForeignKey("maskhub_user.id", name="fkey_sadstsc_user_user_id"),
        nullable=True,
        doc="User who made the status change.",
    )
    user = db.relationship("MaskhubUser", foreign_keys=[user_id])
    timestamp = db.Column(
        db.DateTime,
        nullable=False,
        default=func.now(),
        doc="Timestamp (UTC)",
    )


class SubassemblyDefinitionStandardTestRunfile(db.Model):
    __table_args__ = (sqlalchemy.Index("ix_sadst_runfile_standard_test_id", "standard_test_id"),)
    filename = db.Column(db.String(256), doc="Filename of the test run file")
    hash = db.Column(db.String(256), doc="Hash string for idempotency")
    is_por = db.Column(
        db.Boolean,
        default=False,
        nullable=False,
        index=True,
        doc="True if the runfile is known to be a plan of record",
    )
    standard_test_id = db.Column(
        db.Integer,
        db.ForeignKey("subassembly_definition_standard_test.id", name="fkey_sadst_sadstrf_sadst_id"),
        nullable=False,
        doc="Parent subassembly definition standard test",
    )
    standard_test = db.relationship("SubassemblyDefinitionStandardTest", back_populates="runfiles")


class SubassemblyRequest(db.Model, NameDescriptionMixin, DualTimestampMixin, DualUserMixin):
    subassembly_definition_id = db.Column(
        db.Integer,
        db.ForeignKey("subassembly_definition.id"),
        nullable=False,
        index=True,
        doc="Subassembly definition from which to build the subassemblies.",
    )
    subassembly_definition = db.relationship(
        "SubassemblyDefinition",
        back_populates="subassembly_requests",
        lazy="select",
    )
    quantity = db.Column(
        db.Integer,
        nullable=False,
        doc="How many subassemblies to build.",
    )
    validation_lot_name = db.Column(
        db.String, nullable=False, doc="Validation lot name assigned to tapeout material on the PsiQ DOE validation sheet."
    )
    system = db.Column(
        db.String(256),
        index=True,
        nullable=False,
        doc="System the subassemblies will be used for.",
    )
    subassembly_process = db.Column(
        db.String(256),
        index=True,
        nullable=False,
        doc="Temperature at which to build the subassemblies.",
    )
    chip_selector_id = db.Column(
        db.ForeignKey("maskhub_user.id"),
        nullable=False,
        index=True,
        doc="User that will select the chips to use for the subassembly request.",
    )
    chip_selector = db.relationship("MaskhubUser", foreign_keys=[chip_selector_id])
    post_fab_processing_requirements = db.Column(
        db.Text,
        nullable=True,
        doc="Include specific details on how to build the subassemblies. Markdown is supported. To create a link, use the syntax [link text](url).",  # noqa
    )
    is_approved = db.Column(
        db.Boolean,
        default=False,
        nullable=False,
        index=True,
        doc="True if the subassembly request has been approved by the design team.",
    )
    subassemblies = db.relationship(
        "Subassembly",
        back_populates="subassembly_request",
        lazy="select",
        cascade="all, delete",
    )
    die_selection_instructions = db.Column(
        db.Text,
        nullable=True,
        doc="Include specific details on how to select the dies for this request. Markdown is supported. To create a link, use the syntax [link text](url).",  # noqa
    )
    priority = db.Column(
        db.Integer,
        index=True,
        nullable=True,
        doc="Dispatcher priority of the request. The lower the value, the more critical the test.",
    )
    is_archived = db.Column(
        db.Boolean,
        default=False,
        nullable=True,
        index=True,
        doc="True if the subassembly request has been archived.",
    )


box_subassembly_association = db.Table(
    "box_subassembly_association",
    db.Column(
        "box_id",
        db.Integer,
        db.ForeignKey("box.id", ondelete="CASCADE", name="box_subassembly_association_box_id_fkey"),
        index=True,
    ),
    db.Column(
        "subassembly_id",
        db.Integer,
        db.ForeignKey(
            "subassembly.id",
            name="box_subassembly_association_subassembly_id_fkey",
            ondelete="CASCADE",
        ),
        index=True,
    ),
)


subassembly_subassembly_test_request_association = db.Table(
    "subassembly_subassembly_test_request_association",
    db.Column(
        "subassembly_id",
        db.Integer,
        db.ForeignKey("subassembly.id", ondelete="CASCADE", name="sa_sa_test_request_association_sa_id_fkey"),
        index=True,
    ),
    db.Column(
        "subassembly_test_request_id",
        db.Integer,
        db.ForeignKey(
            "subassembly_test_request.id",
            name="sa_sa_test_request_association_sa_test_request_id_fkey",
            ondelete="CASCADE",
        ),
        index=True,
    ),
)


class Subassembly(db.Model, DescriptionMixin, MetaMixin):
    container_id = db.Column(
        db.String(16),
        unique=True,
        index=True,
        nullable=True,
        doc="MES container ID associated with the subassembly",
    )
    created_date = db.Column(
        db.DateTime,
        nullable=False,
        default=func.now(),
        index=True,
        doc="Time the subassembly was first ingested into TMDB",
    )
    container_name = db.Column(
        db.String(30),
        index=True,
        nullable=False,
        doc="Subassembly container name",
    )
    product_name = db.Column(
        db.String(100),
        index=True,
        nullable=True,
        doc="Subassembly product name",
    )
    mes_last_changed_date = db.Column(
        db.DateTime,
        nullable=False,
        index=True,
        doc="Last time the container ID for the subassembly was changed in MES",
    )
    last_changed_date = db.Column(
        db.DateTime,
        nullable=False,
        default=func.now(),
        index=True,
        doc="Time the subassembly was last updated on TMDB",
    )
    subassembly_request_id = db.Column(
        db.Integer,
        db.ForeignKey("subassembly_request.id", name="subassembly_subassembly_request_id_fkey"),
        nullable=False,
        index=True,
        doc="Parent subassembly request ID",
    )
    subassembly_request = db.relationship(
        "SubassemblyRequest",
        back_populates="subassemblies",
        lazy="select",
    )
    measurements = db.relationship(
        "Measurement",
        secondary=measurement_associations,
        back_populates="subassemblies",
        foreign_keys=[measurement_associations.c.subassembly_id, measurement_associations.c.measurement_id],
        overlaps="devices,boxes,chips,optical_paths,measurements,dependent_measurements,reference_measurements",
    )
    chips = db.relationship(
        "Chip",
        back_populates="subassembly",
        lazy="select",
        cascade="all, delete",
    )
    analysis = db.relationship("Analysis", back_populates="subassembly", cascade="all, delete")
    boxes = db.relationship(
        "Box",
        secondary=box_subassembly_association,
        back_populates="subassemblies",
    )
    purpose = db.Column(db.Text, doc="Human-readable description. Markdown is supported")
    name = sqlalchemy.orm.synonym("container_name")
    passed_specs_status = db.Column(
        db.Boolean, index=True, nullable=True, doc="Flag that determines whether the subassembly passed its specs"
    )
    subassembly_test_requests = db.relationship(
        "SubassemblyTestRequest",
        secondary=subassembly_subassembly_test_request_association,
        back_populates="subassemblies",
    )


class SubassemblyTestRequestStatusChange(db.Model, TimestampMixin):
    """Stores each time a subassembly test request changed status"""

    status = db.Column(
        db.String,
        nullable=False,
        doc="The new status of the subassembly test request.",
    )
    subassembly_test_request_id = db.Column(
        db.ForeignKey("subassembly_test_request.id", name="satr_status_change_satr_id_fkey", ondelete="CASCADE"),
        nullable=False,
        index=True,
        doc="The subassembly test request whose status changed.",
    )
    subassembly_test_request = db.relationship(
        "SubassemblyTestRequest",
        back_populates="status_changes",
        foreign_keys=[subassembly_test_request_id],
    )
    user_id = db.Column(
        db.ForeignKey("maskhub_user.id", name="satr_status_change_user_id_fkey"),
        nullable=False,
        index=True,
        doc="User who made the status change.",
    )
    user = db.relationship("MaskhubUser", foreign_keys=[user_id])


class SubassemblyTestRequest(db.Model, NameMixin, DualUserMixin, DualTimestampMixin):
    """Stores the reference to a request for Subsystem Validation team to set up and run on specific subassemblies."""

    need_by_date = db.Column(
        db.DateTime,
        index=True,
        nullable=True,
        doc="Date the subassembly definition needs to be completed.",
    )
    subsystem_contact_id = db.Column(
        db.ForeignKey("maskhub_user.id", name="satr_subsystem_contact_user_id_fkey"),
        nullable=True,
        doc="Subsystem validation contact who approved this test request",
    )
    subsystem_contact = db.relationship(
        "MaskhubUser",
        foreign_keys=[subsystem_contact_id],
    )
    status = db.Column(
        db.String,
        nullable=False,
        index=True,
        doc="The current step for the Test Request.",
    )
    priority = db.Column(
        db.String,
        index=True,
        nullable=False,
        doc="Relative priority of the request.",
    )
    test_objective = db.Column(db.Text, nullable=False, doc="Objective of the subassembly test request")
    test_instructions = db.Column(db.Text, doc="Test guidelines on how to conduct the test")
    rejected_reason = db.Column(db.Text, nullable=True, doc="Reason the test request by rejected by subsystem contact")
    runs = db.relationship("Run", back_populates="subassembly_test_request")
    subassemblies = db.relationship(
        "Subassembly",
        secondary=subassembly_subassembly_test_request_association,
        back_populates="subassembly_test_requests",
    )
    status_changes = db.relationship(
        "SubassemblyTestRequestStatusChange",
        back_populates="subassembly_test_request",
        lazy="select",
        cascade="all, delete",
    )
    standard_tests = db.relationship(
        "SubassemblyDefinitionStandardTest",
        secondary=subassembly_test_request_sad_standard_test_association,
        back_populates="subassembly_test_requests",
    )

    @property
    def name(self):
        return f"Subassembly Test Request - {self.id}"


class Circuit(db.Model):
    __table_args__ = (db.UniqueConstraint("name", "subdie_id", name="circuit_name_unique_under_subdie"),)
    name = db.Column(
        db.String(256),
        unique=True,
        index=True,
        nullable=False,
        doc="Name of the circuit, must be unique under a subdie",
    )
    circuit_type = db.Column(
        db.String(256),
        index=True,
        nullable=False,
        doc="Type of circuit",
    )
    meta = db.deferred(db.Column(JSON, doc="Metadata that contextualizes the circuit settings"))
    subdie_id = db.Column(
        db.Integer,
        db.ForeignKey("subdie.id"),
        nullable=False,
        index=True,
        doc="Parent subdie",
    )
    created_at = db.Column(
        db.DateTime,
        nullable=False,
        default=func.now(),
        index=True,
        doc="Timestamp when the circuit was ingested (UTC)",
    )
    updated_at = db.Column(
        db.DateTime,
        nullable=False,
        default=func.now(),
        index=True,
        doc="Timestamp when the circuit was last updated (UTC)",
    )
    subdie = db.relationship(
        "Subdie",
        back_populates="circuits",
        lazy="select",
    )


class Box(
    db.Model,
    UniqueNameMixin,
    DescriptionMixin,
    DualUserMixin,
    DualTimestampMixin,
    MetaMixin,
):
    purpose = sqlalchemy.orm.synonym("description")
    arena_part_number = db.Column(
        db.String(256),
        nullable=False,
        doc="Related BOM number from Arena",
    )
    assembled = db.Column(
        db.Boolean,
        default=True,
        nullable=False,
        index=True,
        doc="Indicates whether the current box is assembled or not",
    )
    experimental = db.Column(
        db.Boolean,
        default=False,
        nullable=False,
        index=True,
        doc="Indicates whether the current box is going to be used for experiment or production",
    )
    subassemblies = db.relationship(
        "Subassembly",
        secondary=box_subassembly_association,
        back_populates="boxes",
    )
    measurements = db.relationship(
        "Measurement",
        secondary=measurement_associations,
        back_populates="boxes",
        foreign_keys=[measurement_associations.c.box_id, measurement_associations.c.measurement_id],
        overlaps="chips,devices,measurements,measurements,measurements,optical_paths,dependent_measurements,reference_measurements",  # noqa
    )


class Attachment(db.Model, NameDescriptionMixin, MetaMixin, DualTimestampMixin):
    """A generic file attached to a database model instance."""

    __table_args__ = (
        db.CheckConstraint(
            "target_model_name <> 'attachment'",
            name="target_model_name_not_attachment",
        ),
        db.CheckConstraint(
            "size IS NULL OR size <= 524288000",
            name="attachment_size_less_than_five_hundred_mb",
        ),
    )
    target_model_name = db.Column(
        db.Text,
        index=True,
        nullable=False,
        doc="Model class for which the file was attached - i.e. Mask, Run, Wafer",
    )
    target_model_id = db.Column(
        db.Integer,
        index=True,
        nullable=False,
        doc="Model class ID associated with the target model the file was attached to",
    )
    path = db.Column(db.String, nullable=False, doc="File path to attachment in AWS S3")
    extension = db.Column(db.String, nullable=False, index=True, doc="Attachment file extension")
    size = db.Column(db.Integer, index=True, doc="Attachment file size")
    maskhub_user_id = db.Column(
        db.ForeignKey("maskhub_user.id"),
        nullable=False,
        index=True,
        doc="User who last updated the attachment",
    )
    maskhub_user = db.relationship(
        "MaskhubUser",
        backref=db.backref("Attachment"),
        foreign_keys=[maskhub_user_id],
    )
    analysis = db.relationship("Analysis", back_populates="attachment", cascade="all, delete")


class Chip(db.Model, NameDescriptionMixin, MetaMixin, DualTimestampMixin, DualUserMixin):
    """Physical instantiation of a subdie."""

    __table_args__ = (db.UniqueConstraint("name", "subdie_id", "die_id", name="subdie_id_name_die_id_unique"),)
    subassembly_id = db.Column(
        db.Integer,
        db.ForeignKey("subassembly.id", name="fkey_chip_subassembly"),
        index=True,
        nullable=True,
        doc="Parent subassembly",
    )
    subassembly = db.relationship(
        "Subassembly",
        back_populates="chips",
        lazy="select",
    )
    die_id = db.Column(
        db.Integer,
        db.ForeignKey("die.id"),
        index=True,
        nullable=False,
        doc="Parent Die",
    )
    die = db.relationship(
        "Die",
        back_populates="chips",
        lazy="select",
    )
    subdie_id = db.Column(
        db.Integer,
        db.ForeignKey("subdie.id"),
        nullable=False,
        index=True,
        doc="Subdie",
    )
    subdie = db.relationship(
        "Subdie",
        back_populates="chips",
        lazy="select",
    )
    status = db.Column(
        db.String,
        index=True,
        nullable=False,
        doc="Status of the chip",
    )
    measurements = db.relationship(
        "Measurement",
        secondary=measurement_associations,
        back_populates="chips",
        foreign_keys=[measurement_associations.c.chip_id, measurement_associations.c.measurement_id],
        overlaps="boxes,devices,measurements,measurements,measurements,measurements,optical_paths,dependent_measurements,reference_measurements",  # noqa
    )


class WaferReceiveRequest(db.Model, DescriptionMixin, DualTimestampMixin, DualUserMixin):
    validation_lot_id = db.Column(
        db.Integer,
        db.ForeignKey("validation_lot.id", name="wrr_validation_lot_id_fkey"),
        nullable=False,
        index=True,
        doc="The MaskHub primary key associated with the validation lot model corresponding to this wafer receive request.",
    )
    validation_lot = db.relationship("ValidationLot")
    estimated_arrival_date = db.Column(
        db.DateTime,
        index=True,
        nullable=False,
        doc="Expected arrival date of the material.",
    )
    foundry = db.Column(
        db.String(128),
        index=True,
        nullable=False,
        doc="Name of the foundry where the lot will be fabricated.",
    )
    tracking_id = db.Column(
        db.String,
        nullable=False,
        doc="Tracking identifier for the shipment associated with this wafer receive request.",
    )
    receiver_id = db.Column(
        db.ForeignKey("maskhub_user.id"),
        nullable=True,
        index=True,
        doc="User who received this wafer receive request.",
    )
    receiver = db.relationship("MaskhubUser", backref=db.backref("wafer_receive_request"), foreign_keys=[receiver_id])
    received_date = db.Column(
        db.DateTime,
        nullable=True,
        index=True,
        doc="UTC timestamp the wafer receive request was received on",
    )
    vendor_lot_name = db.Column(
        db.String,
        nullable=False,
        index=True,
        doc="Vendor Lot ID corresponding to this wafer receive request.",
    )
    wafers = db.relationship(
        "Wafer",
        back_populates="wafer_receive_request",
        cascade="all, delete",
    )

    @property
    def name(self):
        return f"WRR #{self.id}"


def init_app(app):
    """Builds a lookup table from strings to models"""
    for mapper in db.Model.registry.mappers:
        LOOKUP[mapper.class_.model_name] = mapper.class_


def lookup(name):
    """Looks up a model from a string"""
    try:
        return LOOKUP[str(name).lower()]
    except KeyError:
        return None
