"""
This is old code containing a hack to implement upserts
It used to be used in models.py to implement a GetOrCreateMixin
The old code did weird stuff with TRANSACTION ISOLATION LEVEL SERIALIZABLE; and a while loop, nobody knows why.
"""

from maskhub import models


def upsert(model, args, *filters):
    """
    Get a database object Object(**args) if it exists, otherwise create it.
    Keys listed in `filters` determine the properties that are used for testing equality.
    """

    filters = {k: v for k, v in args.items() if k in filters and k != "meta"}
    item = models.db.session.query(model).filter_by(**filters).one_or_none()
    if item:
        updated = False
        for k, v in args.items():
            if v is not None and getattr(item, k) != v:
                setattr(item, k, v)
                updated = True

        if updated:
            models.db.session.add(item)
            models.db.session.commit()
        return item
    else:
        obj = model(**args)
        models.db.session.add(obj)
        models.db.session.commit()
        return obj
