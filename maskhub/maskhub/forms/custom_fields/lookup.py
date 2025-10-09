"""
Defines a field which is basically just an input with type number,
but which allows lookups via search
"""

from flask import render_template
from sqlalchemy.orm import RelationshipProperty
from wtforms.fields import IntegerField
from wtforms import validators


class LookupWidget:
    def __init__(self, target, base_filter=None, *args, **kwargs):
        self.target = target
        self.base_filter = base_filter

    def __call__(self, field, parent=None, **kwargs):
        # Join up to project and then back down
        """
        query = self.target.query
        for r in joins.path(self.target, models.Project):
            query = query.join(r)
        for r in joins.path(models.Project, parent.model):
            query = query.join(r)
        query = query.filter(parent.model.id == parent.id)
        query = query.options(lazyload("*"))
        query = query.options(load_only("id", "name"))
        query = query.limit(100)
        options = query.all()
        """
        base_filter_value = self.base_filter() if callable(self.base_filter) else self.base_filter
        return render_template(
            "lookup/field.html",
            target=self.target,
            parent=parent,
            field=field,
            base_filter=base_filter_value,
            **kwargs,
        )


class LookupField(IntegerField):
    def __init__(self, unbound_field, target, nullable=False, base_filter=None, **kwargs):
        self.nullable = target.class_attribute.expression.right.nullable if isinstance(target, RelationshipProperty) else nullable
        vals = ((validators.Optional() if self.nullable else validators.DataRequired()),)
        super().__init__(
            unbound_field,
            widget=LookupWidget(target, base_filter),
            validators=vals,
            **kwargs,
        )
        self.target = target

    def __call__(self, **kwargs):
        return super().__call__(
            **kwargs,
        )
