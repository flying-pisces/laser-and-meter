import io
from flask import current_app, request
from flask_restx import Namespace, Resource
from maskhub import models
from maskhub.core.api.v2 import search
from maskhub.entities.cell import gdspsi
from maskhub.entities.cell.api import parsers, schemas
from maskhub.core.auth.startup import require_api_token


cell_api = Namespace("cells", "GDS cells")


@cell_api.route("/<id>", endpoint="cell")
class CellResource(Resource):
    """Just one cell"""

    def get(self, id):
        """Get a single cell by id"""
        cell = models.Cell.query.get_or_404(id)
        return schemas.Cell().dump(cell)


@cell_api.route("/<id>/meta", endpoint="cell_meta")
class CellMetadataResource(Resource):
    """Cell metadata"""

    def get(self, id):
        """Get meta for a single cell by id"""
        cell = models.Cell.query.get_or_404(id)
        return cell.meta

    @cell_api.expect(parsers.cell_meta)
    @cell_api.doc(security="apikey")
    @require_api_token()
    def put(self, id):
        """Update cell metadata"""
        args = parsers.cell_meta.parse_args()
        cell = models.Cell.query.get_or_404(id)
        cell.meta = args.meta
        models.db.session.add(cell)
        models.db.session.commit()
        return schemas.Cell().dump(cell)


@cell_api.route("/", endpoint="cells")
class CellsResource(Resource):
    """All cells"""

    def get(self):
        """Get Cells matching criteria
        A free-form search which allows you search for various combinations.
        You can search for multiple values for the same field using comma separated list

        Examples:

            /cells/?name=SNSPD2_NW90_8_A&mask_id=884
        """
        # convert comma separated args
        args = {k: v.split(",") if "," in v else v for (k, v) in request.args.items()}

        cell_search = search.Search(app=current_app, model=models.Cell)
        cell_search.top = None
        cell_search.columns = [models.Cell]
        query, args, unmatched_args = cell_search.query(args, None)
        cells = query.all()
        return schemas.Cell(many=True).dump(cells)

    @cell_api.expect(parsers.cell)
    @cell_api.doc(security="apikey")
    @require_api_token()
    def post(self):
        """Create a cell"""
        args = parsers.cell.parse_args()
        cell = models.Cell(**args)
        cell.polygons = {}
        cell.visible = True
        models.db.session.add(cell)
        models.db.session.commit()
        return schemas.Cell().dump(cell)


@cell_api.route("/<id>/geometry", endpoint="cell_geometry")
class CellGeometryResource(Resource):
    """Get full geometry of a cell as JSON, with recursion"""

    def get(self, id):
        """Get geometry of a cell as JSON"""
        topcell = models.Cell.query.get_or_404(id)
        if topcell.gds:
            cells = current_app.metadata.cells_recursive(
                topcell, ("id", "name", "gds", "bbox")
            )
            lib = {}
            for row in cells:
                cell_lib = gdspsi.GdsLibrary()
                cell_lib.read_gds(io.BytesIO(row.gds))
                lib[row.name] = cell_lib.top_cell().to_json()
            return {"top_cell": topcell.name, "lib": lib, "bbox": topcell.bbox}
