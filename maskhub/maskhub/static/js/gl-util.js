// Constructs a matrix from a transform expressed in terms of rotations and translations
function constructMat2d (t) {
  var output = glMatrix.mat4.create()
  glMatrix.mat4.translate(output, output, [t.x, t.y, 0])
  glMatrix.mat4.rotate(output, output, t.rotation, [0, 0, 1])
  if (t.x_reflection) { glMatrix.mat4.scale(output, output, [1, -1, 0]) }
  return output
}

// Transforms a point by an affine transform
function transformPoint (t, x, y) {
  var point = glMatrix.vec3.fromValues(x, y, 0)
  glMatrix.vec3.transformMat4(point, point, t)
  return [point[0], point[1]]
}

// Transforms a whole bounding box in one go
function transformBoundingBox (t, bbox) {
  var newBbox = [transformPoint(t, bbox[0][0], bbox[0][1]), transformPoint(t, bbox[1][0], bbox[1][1])]
  newBbox = sanitizeBoundingBox(newBbox)
  return newBbox
}

function rectangleIntersection (rect1, rect2) {
  var minAx = rect1[0][0]
  var minAy = rect1[0][1]
  var maxAx = rect1[1][0]
  var maxAy = rect1[1][1]
  var minBx = rect2[0][0]
  var minBy = rect2[0][1]
  var maxBx = rect2[1][0]
  var maxBy = rect2[1][1]

  var aLeftOfB = maxAx < minBx
  var aRightOfB = minAx > maxBx
  var aAboveB = minAy > maxBy
  var aBelowB = maxAy < minBy
  var output = !(aLeftOfB || aRightOfB || aAboveB || aBelowB)
  return output
}

function ShaderException (message) {
  this.message = message
  this.name = 'ShaderException'
}

// Compiles a WebGL shader and shows errors
function compileShader (gl, code, shaderType) {
  var shader = gl.createShader(shaderType)
  gl.shaderSource(shader, code)
  gl.compileShader(shader)
  var success = gl.getShaderParameter(shader, gl.COMPILE_STATUS)
  if (!success) {
    throw new ShaderException('could not compile shader:' + gl.getShaderInfoLog(shader))
  }
  return shader
}

// Link a shader program from pointers to the vertex and fragment shader scripts
function compileShaderProgram (gl, vertCode, fragCode) {
  var shaderProgram = gl.createProgram()
  gl.attachShader(shaderProgram, compileShader(gl, vertCode, gl.VERTEX_SHADER))
  gl.attachShader(shaderProgram, compileShader(gl, fragCode, gl.FRAGMENT_SHADER))
  gl.linkProgram(shaderProgram)
  var success = gl.getProgramParameter(shaderProgram, gl.LINK_STATUS)
  if (!success) {
    throw new ShaderException('could not compile shader:' + gl.getShaderInfoLog(shaderProgram))
  }
  return shaderProgram
}

function sanitizeBoundingBox (bbox) {
  return [[Math.min(bbox[0][0], bbox[1][0]), Math.min(bbox[0][1], bbox[1][1])],
    [Math.max(bbox[0][0], bbox[1][0]), Math.max(bbox[0][1], bbox[1][1])]]
}

function createBuffer (gl, data, target, Format) {
  var output = gl.createBuffer()
  gl.bindBuffer(target, output)
  gl.bufferData(target, new Format(data), gl.STATIC_DRAW)
  gl.bindBuffer(target, null)
  return output
}

function bindAttribute (gl, shaderProgram, buffer, target, count) {
  gl.bindBuffer(gl.ARRAY_BUFFER, buffer)
  var targetLocation = gl.getAttribLocation(shaderProgram, target)
  gl.vertexAttribPointer(targetLocation, count, gl.FLOAT, false, 0, 0)
  gl.enableVertexAttribArray(targetLocation)
}

function hexToRgb (hex) {
  var result = /^#?([a-f\d]{2})([a-f\d]{2})([a-f\d]{2})$/i.exec(hex)
  return result ? [parseInt(result[1], 16),
    parseInt(result[2], 16),
    parseInt(result[3], 16)] : null
}

function importTexture (gl, shaderProgram, image) {
  // Load the texture into GPU memory
  gl.useProgram(shaderProgram)

  // Create the texture
  var texture = gl.createTexture()
  gl.bindTexture(gl.TEXTURE_2D, texture)

  // Set the parameters so we can render any size image.
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE)
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE)
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR)
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR)
  gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true)

  // Upload the image into the texture.
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, image)

  // Return the texture
  return texture
}

function bboxContains (bbox, point) {
  if (point[0] < bbox[0][0]) { return false }
  if (point[0] > bbox[1][0]) { return false }
  if (point[1] < bbox[0][1]) { return false }
  if (point[1] > bbox[1][1]) { return false }
  return true
}

function bboxBuffers (bbox, color, indexStart) {
  var coordinates = [bbox[0][0], bbox[0][1],
    bbox[1][0], bbox[0][1],
    bbox[1][0], bbox[1][1],
    bbox[0][0], bbox[1][1]]
  var indeces = [0, 1, 1, 2, 2, 3, 3, 0, 0, 2, 1, 3]
  indeces = indeces.map(function (i) { return i + indexStart })
  var colors = [color[0], color[1], color[2],
    color[0], color[1], color[2],
    color[0], color[1], color[2],
    color[0], color[1], color[2]]
  return { coordinates: coordinates, indeces: indeces, colors: colors }
}

function bboxContainsBbox (a, b) {
  if (b[0][0] < a[0][0]) { return false }
  if (b[0][1] < a[0][1]) { return false }
  if (b[1][0] > a[1][0]) { return false }
  if (b[1][1] > a[1][1]) { return false }
  return true
}

function quad (bbox, color = undefined, target = undefined) {
  if (target === undefined) {
    target = { coordinates: [], colors: [], indeces: [] }
  }

  // Create the coordinate buffer
  var indexStart = target.coordinates.length / 2
  target.coordinates.push(bbox[0][0], bbox[0][1],
    bbox[1][0], bbox[0][1],
    bbox[0][0], bbox[1][1],
    bbox[1][0], bbox[1][1])

  // Create the indeces
  for (var i of [0, 1, 2, 1, 2, 3]) {
    target.indeces.push(indexStart + i)
  }

  // Create the colors
  if (color !== undefined) {
    target.colors.push(color[0], color[1], color[2],
      color[0], color[1], color[2],
      color[0], color[1], color[2],
      color[0], color[1], color[2])
  }
  return target
}

function bufferize (gl, geometry) {
  geometry.coordinate_buffer = createBuffer(gl, geometry.coordinates, gl.ARRAY_BUFFER, Float32Array)
  geometry.color_buffer = createBuffer(gl, geometry.colors, gl.ARRAY_BUFFER, Float32Array)
  geometry.index_buffer = createBuffer(gl, geometry.indeces, gl.ELEMENT_ARRAY_BUFFER, Uint16Array)
  return geometry
}

function prepare (gl, shaderProgram, geometry, transform) {
  gl.useProgram(shaderProgram)
  bindAttribute(gl, shaderProgram, geometry.coordinate_buffer, 'coordinates', 2)
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, geometry.index_buffer)

  // Optional stuff like colors
  if (geometry.colors && geometry.colors.length > 0) {
    bindAttribute(gl, shaderProgram, geometry.color_buffer, 'colors', 3)
  }

  // And texture
  if (geometry.texture !== undefined) {
    gl.bindTexture(gl.TEXTURE_2D, geometry.texture)
  }

  // Set the projection matrix
  var projectionLocation = gl.getUniformLocation(shaderProgram, 'projection')
  gl.uniformMatrix4fv(projectionLocation, false, transform)
}

function appendIoTriangles (target, labels, transform) {
  for (var l of labels) {
    var delta = 10
    var p = transformPoint(transform, l.x, l.y)

    if (l.is_input) {
      target.coordinates.push(p[0], p[1], p[0] - delta / 2, p[1] + delta, p[0] + delta / 2, p[1] + delta)
    } else {
      target.coordinates.push(p[0], p[1], p[0] - delta / 2, p[1] - delta, p[0] + delta / 2, p[1] - delta)
    }

    var len = target.indeces.length
    target.indeces.push(len, len + 1, len + 2)
    if (l.type === 'optical') {
      target.colors.push(1, 0, 0, 1, 0, 0, 1, 0, 0)
    } else {
      target.colors.push(0, 0, 1, 0, 0, 1, 0, 0, 1)
    }
  }
}
