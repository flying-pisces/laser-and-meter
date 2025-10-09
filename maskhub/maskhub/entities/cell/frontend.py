"""
Endpoints related to working with cells
"""

import difflib
import json
from maskhub import models
from maskhub.entities.cell import gdspsi
from maskhub.entities.label.api import schemas
from maskhub.core.frontend import cards, crud, tabs, ModelBlueprints
from flask import request, jsonify


class Blueprints(ModelBlueprints):
    def init(bp):
        """Add my URL rules to a blueprint"""
        bp.add_crud_class(CellCrud)
        bp.add_url_rule(
            "/cells/batch_polygons",
            endpoint="batch_polygons",
            view_func=batch_polygons,
        )


class CellCrud(crud.Crud):
    """
    CRUD for cells
    """

    model = models.Cell

    def get_tabs(self):
        """Define tabs"""
        yield CellOverviewTab()
        yield tabs.InfiniteScrollTab(models.Device)
        yield tabs.InfiniteScrollTab(models.CellReference)
        yield tabs.InfiniteScrollTab(models.Label)
        yield tabs.BasicTab(name="polygons", title="Polygons", icon="fas fa-shapes")
        yield tabs.EditTab()
        yield tabs.DeleteTab()


class CellOverviewTab(tabs.OverviewTab):
    def get_cards(self):
        yield cards.Card(template="cell/actions.html")
        yield cards.Card(template="cell/metadata.html")
        yield SimilarCellCard()


def cell_to_polygons(cell, references, labels):
    """Return a JSON-serialized version of a cell"""
    output = {}
    output["id"] = cell.id
    output["name"] = cell.name
    output["polygonsets"] = cell.polygons
    output["visible"] = cell.visible
    output["bbox"] = cell.bbox
    references = [r for r in references if r.parent_id == cell.id]
    output["children"] = [ref_to_json(r) for r in references]
    labels = [l for l in labels if l.cell_id == cell.id]
    labels = [label for label in labels if label.type in ["optical", "electrical"]]
    output["labels"] = schemas.Label(many=True, exclude=["meta"]).dump(labels)
    return output


def ref_to_json(ref):
    """Convert a cell reference to JSON"""
    transform = dict(
        x=ref.x,
        y=ref.y,
        rotation=ref.rotation * gdspsi.DEGREE,
        x_reflection=ref.x_reflection,
    )
    if isinstance(ref, gdspsi.CellArray):
        return dict(
            cell_id=ref.cell_id,
            transform=transform,
            columns=ref.columns,
            rows=ref.rows,
            spacing=ref.spacing,
        )
    else:
        return dict(
            cell_id=ref.cell_id, transform=transform, columns=1, rows=1, spacing=[1, 1]
        )


def batch_polygons():
    """Fetch polygons for multiple cells. Used by map tool."""
    cell_ids = [int(x) for x in request.args.get("cell_ids").split(",")]

    # Fetch the cells
    query = models.db.session.query(
        models.Cell.id,
        models.Cell.name,
        models.Cell.bbox,
        models.Cell.polygons,
        models.Cell.visible,
    )
    query = query.filter(models.Cell.id.in_(cell_ids))
    cells = query.all()

    # Fetch the references
    query = models.CellReference.query
    query = query.filter(models.CellReference.parent_id.in_(cell_ids))
    query = query.enable_eagerloads(False)
    references = query.all()

    # Fetch the labels
    query = models.Label.query
    query = query.filter(models.Label.cell_id.in_(cell_ids))
    query = query.enable_eagerloads(False)
    labels = query.all()

    response = jsonify([cell_to_polygons(c, references, labels) for c in cells])
    response.headers["Cache-Control"] = "max-age=604800"
    return response


class SimilarCellCard(cards.Card):
    name = "similar_cells"
    template = "cell/similar.html"
    empty_message = "No similar cells found in database."

    def is_empty(self, obj, data):
        return not bool(data.get("cells"))

    def load(self, obj):
        query = models.Cell.query
        query = query.filter(models.Cell.name == obj.name)
        query = query.filter(models.Cell.id != obj.id)
        query = query.distinct()
        query = query.limit(100)
        cells = query.all()
        for cell in cells:
            cell.metadata_matches = cell.meta == obj.meta
            if not cell.metadata_matches:
                a, b = [json.dumps(x, indent=2) for x in (obj.meta, cell.meta)]
                diff = difflib.ndiff(a.split("\n"), b.split("\n"))
                diff = [(i, x) for i, x in enumerate(diff) if x[0] in ("-", "+")]
                cell.diff = diff
        return dict(cells=cells)
