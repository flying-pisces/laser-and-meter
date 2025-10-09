var gds = {};
gds.layermap = {};

gds.load_layermap = async function(layermap_id){
    if (layermap_id == "None") {return}
    var key = "layermap/"+layermap_id;
    const response = await fetch("/api/v2/layermaps/"+layermap_id);
    if (response.ok) {
        gds.layermap = await response.json();
    }
}

gds.render_recursive = function(lib, ctx, cell_name) {
    const cell = lib[cell_name];
	if (cell == undefined) {return;}

    // Draw the polygons
    for (i in cell.polygonsets)
    {
        const polygonset = cell.polygonsets[i];
        ctx.beginPath();
        key = polygonset.layer + "/" + polygonset.datatype;
        tech_layer = gds.layermap[key];
        if (tech_layer == undefined){
            ctx.strokeStyle = "#000000";
            ctx.fillStyle = "#cccccc";
        } else {
            ctx.strokeStyle = tech_layer["frame-color"];
            ctx.fillStyle = tech_layer["fill-color"];
        }

        // Draw the polygon
        for (j in polygonset.polygons)
        {
            var polygon = polygonset.polygons[j];
            ctx.moveTo(polygon[0], polygon[1]);
            for (k=2 ; k < polygon.length-1; k+=2)
            {
                ctx.lineTo(polygon[k] , polygon[k+1]);
            }
        }
        ctx.closePath();
        ctx.globalAlpha = .1;
        ctx.fill();
        ctx.globalAlpha = 1;
        ctx.stroke();
    }
    
    // Draw the references
    for (i in cell.references)
    {
        const reference = cell.references[i];
        ctx.save();
        ctx.translate(reference.origin[0], reference.origin[1]);
        ctx.rotate(Math.PI*2*reference.rotation/360.);
        if (reference.x_reflection) {ctx.scale(1, -1);}
        gds.render_recursive(lib, ctx, reference.ref_cell);
        ctx.restore();
    }
}

gds.build_canvas = function(bbox, cell_id, anchor, size, padding=10) {
    const width = bbox[1][0] - bbox[0][0];
    const height = bbox[1][1] - bbox[0][1];
    // var maxDimension = Math.max(width, height);
    const canvas = document.createElement("canvas");
    canvas.id = "cell_canvas_"+cell_id;
    const aspect_ratio = width/height;
    let scale = undefined;

    if (width > height) {
        canvas.width = size;
        canvas.height = size / aspect_ratio;
        scale = (canvas.width / width)/1000;
    } else {
        canvas.width = size * aspect_ratio;
        canvas.height = size;
        scale = (canvas.height / height)/1000;
    }

    canvas.width += padding*2;
    canvas.height += padding*2;

    anchor.appendChild(canvas);    
    // canvas.classList.add("img-thumbnail");

    const ctx = canvas.getContext('2d');

    ctx.translate(padding, -padding);
    ctx.translate(0, canvas.height);
    ctx.scale(1, -1);
    ctx.scale(scale, scale);
    ctx.translate(-bbox[0][0]*1000, -bbox[0][1]*1000);
    ctx.lineWidth = .4/scale;
    return ctx;
}

gds.draw_cell = async function(cell_id, anchor, size=200) {
    // Load the geometry
    const response = await fetch("/api/v2/cells/"+cell_id+"/geometry");

    if (response.ok) {
        const geometry = await response.json();
        if (geometry) {
            const bbox = geometry.bbox;
            const ctx = gds.build_canvas(bbox, cell_id, anchor, size=size);
            gds.render_recursive(geometry.lib, ctx, geometry.top_cell)
        }
    }
};
