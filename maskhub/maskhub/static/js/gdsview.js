var gdsViewer = {}

// This is the vertex shader for the background image.
// It really just multiplies coordinates by a matrix
var backgroundVertexShader = ''
backgroundVertexShader += 'attribute vec2 coordinates;'
backgroundVertexShader += 'uniform mat4 projection;'
backgroundVertexShader += 'varying vec2 vTexCoord;'
backgroundVertexShader += 'void main() {'
backgroundVertexShader += '   gl_Position = projection * vec4(coordinates, 0, 1);'
backgroundVertexShader += '   vTexCoord = coordinates;'
backgroundVertexShader += '}'

// This is the fragment shader for the background image.
// It just samples from a texture - that's it
var backgroundFragmentShader = ''
backgroundFragmentShader += 'precision mediump float;'
backgroundFragmentShader += 'uniform sampler2D image;'
backgroundFragmentShader += 'varying vec2 vTexCoord;'
backgroundFragmentShader += 'uniform float intensity;'
backgroundFragmentShader += 'void main() {'
backgroundFragmentShader += '   gl_FragColor = mix(texture2D(image, vTexCoord), vec4(0.0, 0.0, 0.0, 1.0), intensity);'
backgroundFragmentShader += '}'

// This is the vertex shader for a polygon
// It just converts the GDS position to screen space
var polygonVertexShader = ''
polygonVertexShader += 'attribute vec2 coordinates;'
polygonVertexShader += 'attribute vec3 colors;'
polygonVertexShader += 'uniform mat4 projection;'
polygonVertexShader += 'varying mediump vec3 vColor;'
polygonVertexShader += 'void main(void) {'
polygonVertexShader += '    gl_Position = projection * vec4(coordinates, 0.0, 1.0);'
polygonVertexShader += '    vColor = colors;'
polygonVertexShader += '}'

// This is the fragment shader for the polygon.
// It just takes the color for the vertex and draws in that color.
var polygonFragmentShader = ''
polygonFragmentShader += 'precision mediump float;'
polygonFragmentShader += 'varying mediump vec3 vColor;'
polygonFragmentShader += 'uniform float alpha;'
polygonFragmentShader += 'void main(void) {'
polygonFragmentShader += '   gl_FragColor = vec4(vColor, alpha);'
polygonFragmentShader += '}'

// Fragment shader with dots
var fuzzyFragmentShader = ''
fuzzyFragmentShader += 'precision mediump float;'
fuzzyFragmentShader += 'varying mediump vec3 vColor;'
fuzzyFragmentShader += 'void main(void) {'
fuzzyFragmentShader += '   float xset = float((gl_FragCoord.x - 1.5 * floor(gl_FragCoord.x/1.5)) < 1.0);'
fuzzyFragmentShader += '   float yset = float((gl_FragCoord.y - 1.5 * floor(gl_FragCoord.y/1.5)) < 1.0);'
fuzzyFragmentShader += '   gl_FragColor = vec4(vColor, xset * yset);'
fuzzyFragmentShader += '}'

gdsViewer.init = async function (maskID, then) {
  // Important state
  gdsViewer.cells = {}
  gdsViewer.maxRecursion = 5
  gdsViewer.center = { x: 0, y: 0 }
  gdsViewer.mouseLocation = [0, 0]
  gdsViewer.zoom = -5
  gdsViewer.activeDevice = undefined
  gdsViewer.needRedraw = false
  gdsViewer.mouseMoved = false
  gdsViewer.enableHover = true
  gdsViewer.batchSize = 100
  gdsViewer.previousMouseLocation = [0, 0]
  gdsViewer.requiredCells = new Set([])
  gdsViewer.loading = false
  gdsViewer.palette = [[0.86, 0.3712, 0.34], [0.86, 0.7612, 0.34], [0.5688, 0.86, 0.34], [0.34, 0.86, 0.5012], [0.34, 0.8288, 0.86], [0.34, 0.4388, 0.86], [0.6312, 0.34, 0.86], [0.86 , 0.34, 0.6988]];


  // Fix this up at some point
  // document.body.style.cursor = "grab";

  // Initialize a bunch of stuff
  gdsViewer.initCanvas()
  gdsViewer.initGL()

  // Load a bunch more stuff
  console.log("Loading mask")
  gdsViewer.showLoadingMessage('Loading mask...')
  await gdsViewer.loadMask(maskID)
  console.log("Loading layermap")
  gdsViewer.showLoadingMessage('Loading layer map...')
  await gdsViewer.loadLayerMap()
  console.log("Loading topcell")
  gdsViewer.showLoadingMessage('Loading topcell...')
  await gdsViewer.loadCells([gdsViewer.mask.top_cell_id])
  console.log("Loading thumbnail")
  gdsViewer.showLoadingMessage('Loading thumbnail...')
  try { await gdsViewer.loadBackground() } catch (ex) {};
  console.log("Loading devices")
  gdsViewer.showLoadingMessage('Loading devices...')
  await gdsViewer.loadDevices(maskID)
  gdsViewer.hideLoadingMessage()
  console.log("Done")

  // Start listening for events
  gdsViewer.initEvents()

  // Do whatever comes next
  then()
}

gdsViewer.initEvents = function () {
  gdsViewer.canvas.addEventListener('mousemove', gdsViewer.onMouseMove)
  gdsViewer.canvas.addEventListener('mousedown', gdsViewer.onMouseDown)
  gdsViewer.canvas.addEventListener('mouseup', gdsViewer.onMouseUp)
  gdsViewer.canvas.addEventListener('mouseleave', gdsViewer.onMouseUp)
  gdsViewer.canvas.addEventListener('wheel', gdsViewer.onWheel)
  gdsViewer.canvas.addEventListener('scroll', function (e) { e.preventDefault(); console.log('Prevented scroll') })
  gdsViewer.canvas.addEventListener('click', gdsViewer.onClick)
  window.addEventListener('resize', gdsViewer.onWindowResize)
  setInterval(gdsViewer.loadCellBatch, 100)
}

gdsViewer.hover = function () {
  // Runs an update if the mouse has moved and we are not scrolling or whatever
  if (gdsViewer.mouseMoved === false) { return }
  if (gdsViewer.enableHover === false) { return }
  gdsViewer.update(false)
  gdsViewer.mouseMoved = false
}

gdsViewer.initCanvas = function () {
  var canvas = document.getElementById('canvas')
  canvas.width = canvas.clientWidth
  canvas.height = canvas.clientHeight
  gdsViewer.canvas = canvas
  gdsViewer.hoverPanel = document.getElementById('hover')
  gdsViewer.hoverTitle = document.getElementById('hover-title')
  gdsViewer.hoverContent = document.getElementById('hover-content')
}

gdsViewer.initGL = function () {
  var gl = gdsViewer.canvas.getContext('webgl', { antialias: false, preserveDrawingBuffer: true, alpha: false})
  gl.disable(gl.DEPTH_TEST)

  // Configure blend mode
  gl.enable(gl.BLEND)
  gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);

  gl.clearColor(0.3, 0.3, 0.3, 1)
  gl.clear(gl.COLOR_BUFFER_BIT)
  gdsViewer.polygonShader = compileShaderProgram(gl, polygonVertexShader, polygonFragmentShader)
  gdsViewer.backgroundShader = compileShaderProgram(gl, backgroundVertexShader, backgroundFragmentShader)
  gdsViewer.polygonShader.projectionLocation = gl.getUniformLocation(gdsViewer.polygonShader, 'projection')
  gdsViewer.fuzzyShader = compileShaderProgram(gl, polygonVertexShader, fuzzyFragmentShader)
  gdsViewer.fuzzyShader.projectionLocation = gl.getUniformLocation(gdsViewer.polygonShader, 'projection')
  gdsViewer.gl = gl
  glText.init(gl)
}

gdsViewer.focus = function (bbox, buffer = 0.1) {
  // Transform the bounding box
  bbox = transformBoundingBox(gdsViewer.globalTransform, bbox);

  // Figure out the center point
  var width = bbox[1][0] - bbox[0][0]
  var height = bbox[1][1] - bbox[0][1]
  gdsViewer.center.x = bbox[0][0] + width / 2
  gdsViewer.center.y = bbox[0][1] + height / 2

  // Figure out the right zoom level
  gdsViewer.computeViewport()
  //var pointA = transformPoint(gdsViewer.mapProjection, width/2, 0)
  //var pointB = transformPoint(gdsViewer.mapProjection, 0, height/2)
  //console.log(pointA);
  //console.log(pointB);
  //var dimensionA = Math.sqrt(Math.pow(pointA[0], 2) + Math.pow(pointA[1], 2))
  //var dimensionB = Math.sqrt(Math.pow(pointB[0], 2) + Math.pow(pointB[1], 2))
  //var dimension = Math.max(dimensionA, dimensionB);
  //console.log(gdsViewer.zoom);
  //dimension = Math.max(width, height) * gdsViewer.zoomFactor / 1000;
  //console.log(dimension);
  gdsViewer.zoom = Math.log2(1 / (Math.max(width, height)/300)) - buffer

  // Potentially update the display
  gdsViewer.update(true)

  // TODO: this is somewhat inefficient
  gdsViewer.createDeviceGeometry();
  gdsViewer.update(true)
}

gdsViewer.loadMask = async function (maskId) {
  const response = await fetch('/api/v2/masks/' + maskId)
  gdsViewer.mask = await response.json()
  gdsViewer.globalTransform = constructMat2d({ x: 0, y: 0, rotation: 0, x_reflection: false })
  glMatrix.mat4.rotate(gdsViewer.globalTransform, gdsViewer.globalTransform, - gdsViewer.mask.display_rotation * Math.PI/2, [0, 0, 1])
  gdsViewer.computeViewport()
}

gdsViewer.loadDevices = async function (maskId) {
  const response = await fetch('/api/v2/masks/' + maskId + '/devices/?visible=true&limit=5000')
  gdsViewer.deviceData = await response.json()
  await gdsViewer.setDeviceColors();
  await gdsViewer.createDeviceGeometry();
}

gdsViewer.setDeviceColors = async function(){
  device_groups = new Set([]);
  for (var device of gdsViewer.deviceData) {
      device.color = [1, .5, 0];
      if (device.device_groups.length > 0) {
          if (device_groups.has(device.device_groups[0])) {
          } else {
              device_groups.add(device.device_groups[0]);
          }
          var color = gdsViewer.palette[device_groups.size % gdsViewer.palette.length];
          device.color = color;
      }
  }
}

gdsViewer.createDeviceGeometry = async function(){
  if (gdsViewer.deviceData == undefined){
      return;
  }
  gdsViewer.devicedCellIds = new Set([])
  gdsViewer.devices = {}

  // Prebuild the bounding box geometry
  var deviceBboxGeometry = { coordinates: [], indeces: [], colors: [] }
  var index = 0;
  for (var device of gdsViewer.deviceData) {
    if (device.bbox) {
        // Keep track of which cells have devices
        gdsViewer.devicedCellIds.add(device.cell_id)
        var color = [0.2, 0.2, 0.2];
        if (device.color){
            color = device.color;
        }

        // Set to gray if there is a main device
        if (gdsViewer.mainDevice) {
            color = [0.4, 0.4, 0.4];
        }

        // Make a lookup table
        gdsViewer.devices[device.id] = device

        // Set up the webgl buffer for drawing
        var bbox = device.bbox
        //var glData = bboxBuffers(bbox, [1, .3, 0], index)
        var delta = 2 / gdsViewer.zoomFactor;
        quad([[bbox[0][0]-delta, bbox[0][1]], [bbox[1][0]+delta, bbox[0][1] - delta]], color, deviceBboxGeometry);
        quad([[bbox[0][0]-delta, bbox[1][1]], [bbox[1][0]+delta, bbox[1][1] + delta]], color, deviceBboxGeometry);
        quad([[bbox[0][0], bbox[0][1]], [bbox[0][0] - delta, bbox[1][1]]], color, deviceBboxGeometry);
        quad([[bbox[1][0], bbox[0][1]], [bbox[1][0] + delta, bbox[1][1]]], color, deviceBboxGeometry);
    }
    if (device.x != undefined && device.y != undefined) {
        var size = 5 / gdsViewer.zoomFactor;
        quad([[device.x-size/4, device.y-size], [device.x+size/4, device.y+size]], color, deviceBboxGeometry);
        quad([[device.x-size, device.y-size/4], [device.x+size, device.y+size/4]], color, deviceBboxGeometry);
    }
  }
  gdsViewer.deviceBboxGeometry = bufferize(gdsViewer.gl, deviceBboxGeometry);
}

gdsViewer.drawDeviceBoundingBoxes = function () {
  // gdsViewer.createDeviceGeometry();
  if (gdsViewer.deviceBboxGeometry === undefined) { return }

  // Prepare, set alpha, draw
  prepare(gdsViewer.gl, gdsViewer.polygonShader, gdsViewer.deviceBboxGeometry, gdsViewer.mapProjection);
  var alphaLocation = gdsViewer.gl.getUniformLocation(gdsViewer.polygonShader, 'alpha')
  gdsViewer.gl.uniform1f(alphaLocation, 1)
  gdsViewer.gl.drawElements(gdsViewer.gl.TRIANGLES, 
      gdsViewer.deviceBboxGeometry.indeces.length, 
      gdsViewer.gl.UNSIGNED_SHORT, 0)

  // Draw all the labels
}

gdsViewer.loadLayerMap = async function () {
  if (gdsViewer.mask.layermap_id == undefined) {return}
  var layermapId = gdsViewer.mask.layermap_id
  const response = await fetch('/api/v2/layermaps/' + layermapId)
  if (response.ok) {
    var json = await response.json()
    var layermap = json.mapping
    for (var key of Object.keys(layermap)) {
      layermap[key]['frame-color'] = hexToRgb(layermap[key]['frame-color'])
      layermap[key]['fill-color'] = hexToRgb(layermap[key]['fill-color'])
    };
    gdsViewer.layermap = layermap
  }
}

gdsViewer.loadBackground = async function () {
  return new Promise((resolve, reject) => {
    gdsViewer.backgroundImage = new Image()
    gdsViewer.backgroundImage.onload = function () {
      gdsViewer.backgroundTexture = importTexture(gdsViewer.gl, gdsViewer.backgroundShader, gdsViewer.backgroundImage)
      resolve()
    }
    gdsViewer.backgroundImage.onerror = reject
    gdsViewer.backgroundImage.src = '/masks/' + gdsViewer.mask.id + '/thumbnail?size=1000'
  })
}

gdsViewer.selectDevice = function () {
    if (gdsViewer.devices == undefined){ return; }

    // Search for devices
    for (device of gdsViewer.deviceData){
        if (device.bbox != undefined) {
            if (bboxContains(device.bbox, gdsViewer.mouseLocation)) {
                gdsViewer.setActiveDevice(device);
                return;
            }
        } else if (device.x != undefined && device.y != undefined) {
            var delta = 10 / gdsViewer.zoomFactor;
            if (bboxContains([[device.x - delta, device.y-delta], [device.x + delta, device.y + delta]], gdsViewer.mouseLocation)) {
                gdsViewer.setActiveDevice(device);
                return;
            }
        }
    }
    gdsViewer.setActiveDevice(undefined);
}

gdsViewer.analyze = function (initialDevice) {
  // Start iterating over waves of devices
  var wave = [initialDevice]
  var activeCellDepth = 0
  var waves = []
  var cellIdsTouched = new Set([])

  // Recurse over the visible devices
  for (var depth = 0; depth < gdsViewer.maxRecursion; depth++) {
    // First figure out which cells we need to render and where
    const newWave = []

    // For each device in the current wave of devices
    for (const i in wave) {
      if (!gdsViewer.cells.hasOwnProperty(wave[i][0])) { continue }
      const references = gdsViewer.cells[wave[i][0]].children
      const deviceTransform = wave[i][1]
      var bbox = transformBoundingBox(deviceTransform, gdsViewer.cells[wave[i][0]].bbox)
      cellIdsTouched.add(wave[i][0])

      // Only draw and recurse if the cell intersects with the viewport and the cell is going to be big enough
      var dimension = gdsViewer.cells[wave[i][0]].size * gdsViewer.zoomFactor
      if ((dimension > 10) && rectangleIntersection(gdsViewer.viewport, bbox)) {
        // Iterate over all the references
        for (const j in references) {
          const globalTransform = constructMat2d(references[j].transform)
          glMatrix.mat4.mul(globalTransform, deviceTransform, globalTransform)
          const newDevice = [references[j].cell_id, globalTransform]
          cellIdsTouched.add(references[j].cell_id)
          newWave.push(newDevice)
        }

        // If the bounding box contains the mouse, and it is the deepest component, select the cell
        if (bboxContains(bbox, gdsViewer.mouseLocation) && !bboxContainsBbox(bbox, gdsViewer.viewport)) {
          if (depth > activeCellDepth) {
            var activeCell = wave[i]
            activeCellDepth = depth
          }
        }
      }
    }
    // Move to the next step
    wave = newWave
    waves.push(newWave)
  }

  // Return a structure with all the interesting data inside
  return { waves: waves, cellIdsTouched: cellIdsTouched }
}

gdsViewer.update = async function (needRedraw = false) {
  // Compute the viewport
  gdsViewer.needRedraw = needRedraw;
  gdsViewer.enableHover = false
  gdsViewer.computeViewport()

  // Check to see if we are touching an device
  gdsViewer.selectDevice()

  // Analyze the visible viewport
  var transform = constructMat2d({ x: 0, y: 0, rotation: 0, x_reflection: false })
  var analysis = gdsViewer.analyze([gdsViewer.mask.top_cell_id, transform, false])

  // Load the cells - unless this was triggered by mouse motion
  for (var cellId of analysis.cellIdsTouched) {
    if (!gdsViewer.cells.hasOwnProperty(cellId)) {
      gdsViewer.requiredCells.add(cellId)
    }
  }

  // If a redraw is needed, do it
  if (gdsViewer.needRedraw) {
      gdsViewer.redraw(analysis)
  }

  // Re-enable hovering
  gdsViewer.enableHover = true
}

gdsViewer.drawDevices = function(analysis){
    // Group the devices to avoid rebinding
    var sorted = {}
    var cellIds = new Set()
    for (const wave of analysis.waves) {
      for (const device of wave) {
        cellIds.add(device[0])
        if (sorted.hasOwnProperty(device[0])) {
          sorted[device[0]].push(device)
        } else {
          sorted[device[0]] = [device]
        }
      }
    }

    // Set up the shader
    gdsViewer.gl.useProgram(gdsViewer.polygonShader);
    var alphaLocation = gdsViewer.gl.getUniformLocation(gdsViewer.polygonShader, 'alpha')
    gdsViewer.gl.uniform1f(alphaLocation, .8)

    // Draw all the devices
    for (const cellId of cellIds) {
      for (const device of sorted[cellId]) {
        gdsViewer.drawDevice(device)
      }
    }
}

gdsViewer.drawTextLabels = function(analysis) {
    if (gdsViewer.zoomFactor > .8) {
      for (var i in analysis.waves)  {
        for (var j in analysis.waves[i]) {
          var cell = gdsViewer.cells[analysis.waves[i][j][0]]
          if (cell !== undefined) {
            if (cell.textObjects.length > 0) {
              for (var k in cell.textObjects) {
                var text = cell.textObjects[k];
                if (text.placeholder == true) {
                    // Actually create the text object
                    var textObject = glText.createTextObject(text.text, text.x, text.y)
                    cell.textObjects[k] = textObject;
                }

                // Unravel any rotation (TODO-no need to calculate this over and over again)
                var deviceTransform = analysis.waves[i][j][1];
                var deviceProjection = glMatrix.mat4.create();
                glMatrix.mat4.mul(deviceProjection, gdsViewer.mapProjection, deviceTransform);
                var rotation = glMatrix.quat.create();
                glMatrix.mat4.getRotation(rotation, deviceProjection);
                var rotateAxis = glMatrix.mat3.create();
                var rotateAngle = glMatrix.quat.getAxisAngle(rotateAxis, rotation);

                // Hack
                if (rotateAngle == 0) {
                    rotateAxis = glMatrix.mat3.fromValues(0, 0, -1.3802688121795654, 0, 1, 0, 0, 0, 1);
                }
                cell.textObjects[k].projection = deviceProjection;
                cell.textObjects[k].rotateAngle = rotateAngle;
                cell.textObjects[k].rotateAxis = rotateAxis;

                // Render
                var text = cell.textObjects[k];
                glText.drawTextObject(text, gdsViewer.zoomFactor)
              }
            }
          }
        }
      }
    }
}

gdsViewer.redraw = function (analysis) {
    // Clear the screen, draw the background, render the image
    gdsViewer.drawBackground()
    gdsViewer.gl.useProgram(gdsViewer.polygonShader)
    gdsViewer.drawDevices(analysis)
    gdsViewer.drawDeviceHighlight()
    gdsViewer.drawDeviceBoundingBoxes()
    gdsViewer.drawOpticalIO(analysis)
    gdsViewer.drawTextLabels(analysis)
    gdsViewer.drawMainDevice()
}

gdsViewer.setActiveDevice = function (device) {
  // Sets the active device
  gdsViewer.needRedraw = gdsViewer.needRedraw || (device !== gdsViewer.activeDevice)
  gdsViewer.activeDevice = device
  gdsViewer.hoverPanel.hidden = true
    
  // If device is undefined, no work to do
  if (device === undefined) {
      gdsViewer.deviceHighlight = undefined;
      return
  }

  // Set up the label
  var highlightColor = [0, .3, .9]
  if (device.color) {
      highlightColor = device.color;
  }
  gdsViewer.hoverTitle.innerHTML = device.cell_name
  gdsViewer.hoverContent.innerHTML = ""
  if (device.description) {
    gdsViewer.hoverContent.innerHTML += device.description
  }
  if (device.device_groups) {
    gdsViewer.hoverContent.innerHTML += device.device_groups
  }
  gdsViewer.hoverPanel.hidden = false

  // Build the quad
  if (device.bbox != undefined) {
      var geometry = quad(device.bbox, highlightColor)
      gdsViewer.deviceHighlight = bufferize(gdsViewer.gl, geometry)
  } else if (device.x != undefined && device.y != undefined) {
      var delta = 10 / gdsViewer.zoomFactor
      var geometry = quad([[device.x - delta, device.y - delta], [device.x + delta, device.y + delta]], highlightColor)
      gdsViewer.deviceHighlight = bufferize(gdsViewer.gl, geometry)
  } else {
      gdsViewer.deviceHighlight = undefined;
  }

  return false
}

gdsViewer.setMainDevice = function (device) {
  // Sets the main device
  var bbox = undefined;
  if (device.bbox != undefined) {
      bbox = device.bbox
  } else if (device.x != undefined && device.y != undefined) {
      var delta = 10 / gdsViewer.zoomFactor
      bbox = [[device.x - delta, device.y - delta], [device.x + delta, device.y + delta]]
  } else {
      return
  }

  // Make a big red box
  var color = [1, 0, 0];
  var delta = 1 / gdsViewer.zoomFactor
  var geometry = { coordinates: [], indeces: [], colors: [] }
  quad([[bbox[0][0]-delta, bbox[0][1]], [bbox[1][0]+delta, bbox[0][1] - delta]], color, geometry);
  quad([[bbox[0][0]-delta, bbox[1][1]], [bbox[1][0]+delta, bbox[1][1] + delta]], color, geometry);
  quad([[bbox[0][0], bbox[0][1]], [bbox[0][0] - delta, bbox[1][1]]], color, geometry);
  quad([[bbox[1][0], bbox[0][1]], [bbox[1][0] + delta, bbox[1][1]]], color, geometry);
  gdsViewer.mainDevice = bufferize(gdsViewer.gl, geometry)
  return false
}

gdsViewer.drawDeviceHighlight = function () {
  if (gdsViewer.deviceHighlight == undefined) { return }

  // Configure the shader
  gdsViewer.gl.useProgram(gdsViewer.fuzzyShader);
  prepare(gdsViewer.gl, gdsViewer.fuzzyShader, gdsViewer.deviceHighlight, gdsViewer.mapProjection)
  gdsViewer.gl.drawElements(gdsViewer.gl.TRIANGLE_STRIP, 6, gdsViewer.gl.UNSIGNED_SHORT, 0)
}

gdsViewer.drawMainDevice = function () {
  if (gdsViewer.mainDevice == undefined) { return }

  // Configure the shader
  gdsViewer.gl.useProgram(gdsViewer.polygonShader);
  prepare(gdsViewer.gl, gdsViewer.polygonShader, gdsViewer.mainDevice, gdsViewer.mapProjection)
  gdsViewer.gl.drawElements(gdsViewer.gl.TRIANGLES, gdsViewer.mainDevice.indeces.length, gdsViewer.gl.UNSIGNED_SHORT, 0)
}

gdsViewer.drawDevice = function (device) {
  // If the cell isn't loaded yet, we can't draw it
  if (!gdsViewer.cells.hasOwnProperty(device[0])) {
    return
  }

  // Pointer to the cell used by gdsViewer device
  var cell = gdsViewer.cells[device[0]]

  // If too small, don't draw
  var dimension = cell.size * gdsViewer.zoomFactor
  if (dimension < 5) {
    return
  }

  // Bind the coordinates, colors and indeces, if not already bound
  if (gdsViewer.lastDrawn != device[0]) {
    bindAttribute(gdsViewer.gl, gdsViewer.polygonShader, cell.coordinates, 'coordinates', 2)
    bindAttribute(gdsViewer.gl, gdsViewer.polygonShader, cell.colors, 'colors', 3)
    gdsViewer.gl.bindBuffer(gdsViewer.gl.ELEMENT_ARRAY_BUFFER, cell.indeces)
  }

  // Keep track of the last bound device to avoid redraws
  gdsViewer.lastDrawn = device[0]

  // Set the projection matrix
  var deviceProjection = glMatrix.mat4.create()
  glMatrix.mat4.mul(deviceProjection, gdsViewer.mapProjection, device[1])
  gdsViewer.gl.uniformMatrix4fv(gdsViewer.polygonShader.projectionLocation, false, deviceProjection)

  // Actually do the drawing
  gdsViewer.gl.drawElements(gdsViewer.gl.LINES, cell.index_count, gdsViewer.gl.UNSIGNED_SHORT, 0)
}

gdsViewer.drawOpticalIO = function (analysis) {
  // Collect up all the I/O
  var geometry = { coordinates: [], colors: [], indeces: [] }

  // Put the geometry into a buffer
  for (var wave of analysis.waves) {
    for (var device of wave) {
      if (gdsViewer.cells.hasOwnProperty(device[0])) {
        var cell = gdsViewer.cells[device[0]]
        appendIoTriangles(geometry, cell.labels, device[1])
      }
    }
  }

  // Make buffers
  geometry = bufferize(gdsViewer.gl, geometry)
  prepare(gdsViewer.gl, gdsViewer.polygonShader, geometry, gdsViewer.mapProjection)
  gdsViewer.gl.drawElements(gdsViewer.gl.TRIANGLES, geometry.indeces.length, gdsViewer.gl.UNSIGNED_SHORT, 0)
}

gdsViewer.drawBackground = function (minimumIntensity = 0) {
  // Clear the screen and compute the viewport
  gdsViewer.gl.clearColor(0.3, 0.3, 0.3, 1.0)
  gdsViewer.gl.clear(gdsViewer.gl.COLOR_BUFFER_BIT)
  gdsViewer.computeViewport()

  // Compute the intensity - threshold either side, depend on zoom level
  var intensity = Math.max(0.1, Math.min((1 - minimumIntensity), (2 + Math.min(0, gdsViewer.zoom)) / 2.0))
  if (intensity === 0) {
    return
  }

  // Get a quad
  geometry = bufferize(gdsViewer.gl, quad([[0, 0], [1, 1]], [1, 1, 1]))
  geometry.texture = gdsViewer.backgroundTexture

  // Set up the transform
  var topcell = gdsViewer.cells[gdsViewer.mask.top_cell_id]
  var bgBbox = topcell.bbox
  var clipWidth = bgBbox[1][0] - bgBbox[0][0]
  var clipHeight = bgBbox[1][1] - bgBbox[0][1]

  var transform = glMatrix.mat4.create() 
  glMatrix.mat4.mul(transform, transform, gdsViewer.mapProjection)
  glMatrix.mat4.translate(transform, transform, [bgBbox[0][0], bgBbox[1][1], 0])
  glMatrix.mat4.scale(transform, transform, [clipWidth, -clipHeight, 1])

  // Prepare and draw
  if (gdsViewer.backgroundTexture) {
      geometry.colors = undefined;
      prepare(gdsViewer.gl, gdsViewer.backgroundShader, geometry, transform)
      var intensityLocation = gdsViewer.gl.getUniformLocation(gdsViewer.backgroundShader, 'intensity')
      gdsViewer.gl.uniform1f(intensityLocation, intensity)
  }
    else {
      geometry.texture = undefined;
      prepare(gdsViewer.gl, gdsViewer.polygonShader, geometry, transform)
    }
  gdsViewer.gl.drawElements(gdsViewer.gl.TRIANGLE_STRIP, 6, gdsViewer.gl.UNSIGNED_SHORT, 0)
}

gdsViewer.loadCellBatch = function () {
  // Gets called on an interval, loads the a batch of needed cells from the database
  if (gdsViewer.requiredCells.size === 0) {
    gdsViewer.hideLoadingMessage()
    return
  }
  gdsViewer.showLoadingMessage('Loading ' + gdsViewer.requiredCells.size + ' cells...')
  if (gdsViewer.loading) {
    return
  }
  var cellIdsToLoad = []
  for (var i of gdsViewer.requiredCells) {
    cellIdsToLoad.push(i)
    if (cellIdsToLoad.length >= gdsViewer.batchSize) {
      break
    }
  }
  gdsViewer.loadCells(cellIdsToLoad)
}

gdsViewer.loadCells = async function (cell_ids) {
  // Loads a group of cells into memory, precomputing vertex buffers
  if (cell_ids.length === 0) { return }
  gdsViewer.loading = true
    
  const params = new URLSearchParams({ cell_ids: cell_ids.join() });

  // GET from the maskhub frontend
  try {
    const response = await fetch('/cells/batch_polygons?' + params);
    if (response.ok) {
      const cells = await response.json()
      for (var i in cells) {
        gdsViewer.importCell(cells[i])
      }
    }

    // Hide the loading message
    gdsViewer.loading = false
    gdsViewer.update(true);
  } catch (ex) {
  }
}

gdsViewer.showLoadingMessage = function (message) {
  var loadingMessage = document.getElementById('loading_message')
  loadingMessage.hidden = false
  var loadingContent = document.getElementById('loading_content')
  loadingContent.innerHTML = message
}

gdsViewer.hideLoadingMessage = function (message) {
  var loadingMessage = document.getElementById('loading_message')
  loadingMessage.hidden = true
}

gdsViewer.showMetadata = function (message) {
  var metadata = document.getElementById('cell_metadata')
  metadata.hidden = false
  metadata.innerHTML = message
}

gdsViewer.hideMetadata = function (message) {
  var metadata = document.getElementById('loading_message')
  metadata.hidden = true
}

gdsViewer.setDebugText = function () {
  debug_mouselocation.innerHTML = gdsViewer.mouseLocation[0].toFixed(0) + ', ' + gdsViewer.mouseLocation[1].toFixed(0)
}

gdsViewer.importCell = function (cell) {
  // Imports a cell into memory, precomputing vertex buffers and so on

  // Optimistically remove from list of required cells
  gdsViewer.requiredCells.delete(cell.id)

  // Quit early if there's nothing to do
  if (gdsViewer.cells.hasOwnProperty(cell.id) || cell.bbox === null) {
    return
  }

  // Create the cell object
  gdsViewer.cells[cell.id] = { name: cell.name, bbox: cell.bbox, children: cell.children, labels: cell.labels }
  var coordinates = []
  var colors = []
  var indeces = []

  // Iterate over all the polygonsets
  var index = 0
  for (var i in cell.polygonsets) {
    // Get the polygonset and the layer information
    const polygonset = cell.polygonsets[i]
    const key = polygonset.layer + '/' + polygonset.datatype

    // Choose the color to draw with
    var color = [1, 1, 1]
    var visible = true;
    if (gdsViewer.layermap) {
        var tech_layer = gdsViewer.layermap[key]
        if (tech_layer != undefined) {
          color = tech_layer['frame-color']
          visible = tech_layer['visible'];
        }
    }

    if (visible) {
        // Push data into the vertex, index and color buffers
        for (var j in polygonset.polygons) {
          const polygon = polygonset.polygons[j]
          var polygonstart = index
          for (var k = 0; k < polygon.length; k += 2) {
            // Push data into the buffers
            coordinates.push(polygon[k], polygon[k + 1])
            colors.push(color[0], color[1], color[2])
            indeces.push(index)
            if (k > 2) { indeces.push(index - 1) }
            index += 1
          }

          // Close the loop
          indeces.push(index - 1, polygonstart)
        }
    }
  }

  // Create buffers for the coordinates, colors and indeces
  gdsViewer.cells[cell.id].coordinates = createBuffer(gdsViewer.gl, coordinates, gdsViewer.gl.ARRAY_BUFFER, Float32Array)
  gdsViewer.cells[cell.id].colors = createBuffer(gdsViewer.gl, colors, gdsViewer.gl.ARRAY_BUFFER, Float32Array)
  gdsViewer.cells[cell.id].indeces = createBuffer(gdsViewer.gl, indeces, gdsViewer.gl.ELEMENT_ARRAY_BUFFER, Uint16Array)
  gdsViewer.cells[cell.id].index_count = indeces.length

  // Figure out the size of the cell, used to cull small objects
  var width = cell.bbox[1][0] - cell.bbox[0][0]
  var height = cell.bbox[1][1] - cell.bbox[0][1]
  gdsViewer.cells[cell.id].size = Math.max(width, height)

  // Create a text object for each label in the cell
  gdsViewer.cells[cell.id].textObjects = []
  for (label of gdsViewer.cells[cell.id].labels) {
      gdsViewer.cells[cell.id].textObjects.push({text: label.text, x: label.x, y: label.y, placeholder:true})
  }
}


gdsViewer.computeViewport = function () {
  // Zooming is logarithmic
  gdsViewer.zoomFactor = Math.pow(2, gdsViewer.zoom)
  gdsViewer.width = gdsViewer.gl.canvas.width / gdsViewer.zoomFactor
  gdsViewer.height = gdsViewer.gl.canvas.height / gdsViewer.zoomFactor

  // Compute the tranform
  gdsViewer.mapProjection = glMatrix.mat4.create()
  glMatrix.mat4.scale(gdsViewer.mapProjection, gdsViewer.mapProjection, [2 / gdsViewer.width, 2 / gdsViewer.height, 1, 1])
  glMatrix.mat4.translate(gdsViewer.mapProjection, gdsViewer.mapProjection, [-gdsViewer.center.x, -gdsViewer.center.y, 0.0, 0.0])
  glMatrix.mat4.mul(gdsViewer.mapProjection, gdsViewer.mapProjection, gdsViewer.globalTransform);

  // Compute the inverse map projection
  gdsViewer.inverseMapProjection = glMatrix.mat4.create()
  glMatrix.mat4.invert(gdsViewer.inverseMapProjection, gdsViewer.mapProjection)

  // Viewport
  gdsViewer.viewport = transformBoundingBox(gdsViewer.inverseMapProjection, [[-1, -1], [1, 1]]);

  // Set the debug text and the max recursion
  gdsViewer.setDebugText()
  gdsViewer.maxRecursion = gdsViewer.zoom + 10;
}

gdsViewer.onWheel = function (e) {
  // Don't scroll the page
  e.preventDefault()

  // Get the mouse location - TODO can be dropped
  var x = e.layerX
  var y = e.layerY
  x = 2 * (x / gdsViewer.gl.canvas.width) - 1
  y = 1 - 2 * (y / gdsViewer.gl.canvas.height)

  // Used to keep the mouse in the same location
  oldMouseLocation = transformPoint(gdsViewer.inverseMapProjection, x, y)

  // Actually change the zoom
  if (e.deltaY > 0) { gdsViewer.zoom -= 0.1 }
  if (e.deltaY < 0) { gdsViewer.zoom += 0.1 }

  // Keep the mouse in the same place
  gdsViewer.computeViewport()
  newMouseLocation = transformPoint(gdsViewer.inverseMapProjection, x, y)
  var delta = [oldMouseLocation[0] - newMouseLocation[0], oldMouseLocation[1] - newMouseLocation[1]]
  delta = transformPoint(gdsViewer.globalTransform, delta[0], delta[1])
  gdsViewer.center.x += delta[0]
  gdsViewer.center.y += delta[1]

  // Reconstruct the selection
  gdsViewer.selectDevice(gdsViewer.activeDevice);

  // Redraw the devices
  gdsViewer.createDeviceGeometry();

  // Redraw
  gdsViewer.drawBackground()
  gdsViewer.update(true)
}

gdsViewer.onClick = function () {
  if (gdsViewer.mouseMoved) { return };
  if (gdsViewer.activeDevice != undefined) 
  { 
    window.location.href = "/devices/" + gdsViewer.activeDevice.id;
  };
}

gdsViewer.onMouseDown = function (e) {
  gdsViewer.enableHover = false
}

gdsViewer.onMouseUp = function (e) {
  gdsViewer.enableHover = false
  gdsViewer.update(true)
}

gdsViewer.onWindowResize = function (e) {
  gdsViewer.gl.canvas.width = gdsViewer.gl.canvas.clientWidth
  gdsViewer.gl.canvas.height = gdsViewer.gl.canvas.clientHeight
  gdsViewer.gl.viewport(0, 0, gdsViewer.gl.canvas.width, gdsViewer.gl.canvas.height)
  gdsViewer.update(true)
}

gdsViewer.setMouseLocation = function (e) {
  // Sets the mouse location in WebGL coordinates
  var x = e.layerX
  var y = e.layerY
  x = 2 * (x / gdsViewer.gl.canvas.width) - 1
  y = 1 - 2 * (y / gdsViewer.gl.canvas.height)
  gdsViewer.mouseLocation = transformPoint(gdsViewer.inverseMapProjection, x, y)
}

gdsViewer.onMouseMove = function (e) {
  // Get the mouse location and show in UI
  gdsViewer.setMouseLocation(e)
  gdsViewer.mouseMoved = true
  gdsViewer.setDebugText()

  // Hide the hoverpanel if no device is active
  if (gdsViewer.activeDevice != undefined) {
    gdsViewer.hoverPanel.hidden = false
  }

  // If no button pressed, nothing left to do - return
  if (e.buttons == 0) {
    gdsViewer.hover()
    return
  }

  // Don't show the hover panel if we are moving
  gdsViewer.hoverPanel.hidden = true

  // Scale the delta into WebGL space
  var delta = [gdsViewer.width * e.movementX / gdsViewer.gl.canvas.width, gdsViewer.height * e.movementY / gdsViewer.gl.canvas.height]

  // Actually move the camera
  gdsViewer.center.x -= delta[0]
  gdsViewer.center.y += delta[1]

  // Redraw the canvas
  gdsViewer.drawBackground(0.4)
}

gdsViewer.getCellsToLoad = function (cellIdsTouched) {
  // Just get a list of cells which haven't already been loaded
  var output = []
  for (const cellId of cellIdsTouched) {
    if (!gdsViewer.cells.hasOwnProperty(cellId)) {
      output.push(cellId)
    }
  }
  return output
}

gdsViewer.deviceSearchURL = function (device) {
  const url = new URL(window.location.origin + '/devices/find')
  url.searchParams.append('mask_id', gdsViewer.mask.id)
  url.searchParams.append('cell_name', gdsViewer.cells[device[0]].name)

  // TODO: This is a hack
  var point = transformPoint(device[1], 0, 0)
  url.searchParams.append('x', point[0].toFixed(4))
  url.searchParams.append('y', point[1].toFixed(4))
  return url.href
}

setEquality = function (a, b) {
  const A = new Set(a)
  return A.size === b.size && [...A].every(value => b.has(value))
}

setDifference = function (a, b) {
  const _difference = new Set(a)
  for (const elem of b) {
    _difference.delete(elem)
  }
  return _difference
}
