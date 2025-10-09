from flask import abort, flash, request
from flask_sqlalchemy.model import DefaultMeta
from maskhub.core.frontend.filters import plural, to_snake_case
from maskhub import counting, models
from sqlalchemy import delete, insert
import pandas as pd
import re
from collections import defaultdict


def get_object_ids_to_link(object_model: str, form=None, label=None) -> list | dict:
    """Extracts the form data from the request and formats them for use with many-to-many association"""
    form = form or request.form
    object_ids = defaultdict(dict)
    label = label or f"{to_snake_case(object_model.__name__)}_id"
    pattern = re.compile(rf"^{re.escape(label)}-(\d+)-(.+)$")  # Used for matching the expandable fiedlist form values
    for key, value in form.items():
        if value:
            primary_key = secondary_key = None
            if key == label or key == plural(label):
                primary_key = secondary_key = label
            elif pattern.match(key) and not key.endswith("csrf_token"):
                primary_key = key[: len(label) + 3]
                secondary_key = key[len(primary_key) :]
            if primary_key and secondary_key:
                if isinstance(value, list):
                    for i, v in enumerate(value):
                        object_ids[f"primary_key-{i}"][secondary_key] = v
                else:
                    object_ids[primary_key][secondary_key] = value
    # If the form contains only integer values for the object_model foreign keys, then combine into a list of ID's
    if all(len(value.keys()) == 1 for key, value in object_ids.items()):
        object_ids = [[i for i in v.values()] for k, v in object_ids.items()]
        object_ids = [item for sublist in object_ids for item in (sublist if isinstance(sublist, list) else [sublist])]
        return [int(oid) for oid in set(object_ids) if oid]

    # Else return a list of dictionaries containing keys that are expected to be equivalent to the association table column names
    return [v for v in object_ids.values()]


def associate_references_to_dependent_model(dependent: DefaultMeta, association_rows: list[dict[str, str | DefaultMeta | list[int]]]):
    associate(dependent, association_rows, "reference")


def associate_dependents_to_reference_model(reference: DefaultMeta, association_rows: list[dict[str, str | DefaultMeta | list[int]]]):
    associate(reference, association_rows, "dependent")


def associate(source: DefaultMeta, association_rows: list[dict[str, str | DefaultMeta | list[int]]], target_type: str = "reference"):
    try:
        association_rows = _validate_association_rows(association_rows, target_type)
        for association in association_rows:
            # Get the relationship between the object model and reference model in the association by overlap
            #       Overlap of 1 if they are different tables and more if they are the same table
            #    ***Fails if we ever build multiple association tables between the same two models***
            source_rel = _get_relationship(source.model, association[f"{target_type}_model"], _n(target_type))
            source_assoc_attr = [c.name for pc, c in source_rel.secondary_synchronize_pairs if c.table == source_rel.secondary][0]  # noqa

            target_rel = _get_relationship(association[f"{target_type}_model"], source.model, target_type)
            target_assoc_attr = [c.name for pc, c in target_rel.secondary_synchronize_pairs if c.table == target_rel.secondary][0]  # noqa

            # Remove existing associations
            delete_statement = delete(source_rel.secondary)
            delete_statement = delete_statement.where(getattr(source_rel.secondary.c, source_assoc_attr) == source.id)
            delete_statement = delete_statement.where(getattr(source_rel.secondary.c, target_assoc_attr).is_not(None))
            models.db.session.execute(delete_statement)

            # Format association data for the insert execution - json_normalize to prevent pandas from flattening lists
            associations_df = pd.json_normalize(association, record_path=None, sep="_", errors="ignore")
            target_ids = getattr(associations_df, f"{target_type}_ids")[0]
            # Check if `{target_type}_ids` is a list of IDs or dictionary of items with IDs
            if target_ids and isinstance(target_ids[0], int):
                # Case when the association row only contains the list of integer primary keys for the target model
                target_ids = getattr(associations_df, f"{target_type}_ids").apply(
                    lambda x: str(x).replace("[", "").replace("]", "") if x != [] else None
                )
                target_ids = target_ids.str.split(",", expand=True)
                if not target_ids.dropna().empty:
                    insert_rows = []
                    for index in range(len(target_ids.columns)):
                        row_dict = {
                            target_assoc_attr: int(target_ids[target_ids.columns[index]][i])
                            for i in associations_df.index
                            if target_ids[target_ids.columns[index]][i]
                        }
                        row_dict[source_assoc_attr] = source.id
                        insert_rows.append(row_dict)
                    insert_statement = insert(source_rel.secondary).values(insert_rows)
                    models.db.session.execute(insert_statement)
            else:
                # Case when the association row contains a dictionary of integer primary keys AND additional column data on the target association # noqa
                if target_ids:
                    for item in target_ids:
                        item[source_assoc_attr] = source.id
                    insert_statement = insert(source_rel.secondary).values(target_ids)
                    models.db.session.execute(insert_statement)
            models.db.session.commit()
            counting.delete_cached(source.model, source.id, None)
    except Exception as e:
        models.db.session.rollback()
        message = f"Error occured while associating objects to {source.model.__name__} #{source.id}'. {str(e)}"  # noqa
        abort(404, message) if not request.referrer else flash(message, category="danger")


def _validate_association_rows(association_rows: list[dict[str, str | DefaultMeta | list[int]]], name: str) -> None:
    """Checks the typing for the association rows on the associate functions"""
    keys = {f"{name}_ids", f"{name}_model"}
    if not all(keys or set(r.keys()) == keys for r in association_rows):
        raise ValueError(f"Each row must specify {keys}.")

    for r in association_rows:
        if not isinstance(r[f"{name}_ids"], list):
            raise ValueError(f"`{name}_ids` must be a list for the {name} model not {r[f'{name}_ids']}.")

        if not all(not isinstance(i, int) for i in r[f"{name}_ids"]) and not all(not isinstance(i, dict) for i in r[f"{name}_ids"]):
            raise ValueError(
                f"`{name}_ids` must be a list of all primary keys or a dictionary including the primary keys for the the association of the {name} model not {r[f'{name}_ids']}."  # noqa
            )  # noqa

        if not isinstance(r[f"{name}_model"], DefaultMeta):
            raise ValueError(f"`{name}_model` must be a a valid Maskhub model not {r[f'{name}_model']}.")

    return association_rows


def _get_relationship(model: DefaultMeta, target_model: DefaultMeta, relationship_type: str | None = None):
    relationships = [r for r in target_model.__mapper__.relationships if r.secondary is not None and r.target == model.__table__]
    if len(relationships) == 1:
        # Case when the object and target models are NOT the same
        rel = relationships[0]
    else:
        # Case when the object and target models ARE the same (self-referencing relationship)
        target_name = plural(to_snake_case(target_model.__name__))
        relationships = [r for r in relationships if r.key == f"{relationship_type}_{target_name}" or r.key == target_name]
        if len(relationships) == 1:
            rel = relationships[0]
        else:
            raise ValueError(
                f"Multiple relationships found between the object and target models, but 'dependent/reference' columns were not specified: {[r.key for r in relationships]}"  # noqa
            )  # noqa
    return rel


def _n(type_str: str) -> str:
    if type_str == "reference":
        return "dependent"
    elif type_str == "dependent":
        return "reference"
    else:
        raise ValueError("Association type must either be 'reference' or 'dependent'")
