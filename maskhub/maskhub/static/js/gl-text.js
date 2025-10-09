var glText = {}

glText.initShaders = function () {
  var textVertexShader = ''
  textVertexShader += 'attribute vec2 coordinates;'
  textVertexShader += 'uniform mat4 projection;'
  textVertexShader += 'varying vec2 vTexCoord;'
  textVertexShader += 'void main() {'
  textVertexShader += '   gl_Position = projection * vec4(coordinates, 0, 1);'
  textVertexShader += '   vTexCoord = coordinates;  '
  textVertexShader += '}'

  var textFragmentShader = ''
  textFragmentShader += 'precision mediump float;'
  textFragmentShader += 'uniform sampler2D image;'
  textFragmentShader += 'varying vec2 vTexCoord;'
  textFragmentShader += ''
  textFragmentShader += 'void main() {'
  textFragmentShader += '   gl_FragColor = texture2D(image, vTexCoord);'
  textFragmentShader += '}'

  // Compile the shaders
  glText.shaderProgram = compileShaderProgram(glText.gl, textVertexShader, textFragmentShader)
}

glText.initCanvas = function () {
  // Build a scratch canvas to draw text onto
  var scratch = document.createElement('canvas')
  glText.scratch = scratch
  glText.ctx = scratch.getContext('2d', { antialias: false })
}

glText.clearScratch = function () {
  // Clear the scratch canvas
  glText.ctx.fillStyle = 'rgba(0, 0, 0, .7)'
  glText.ctx.fillRect(0, 0, glText.scratch.width, glText.scratch.height)
}

glText.configureText = function () {
  glText.ctx.textBaseline = 'top'
  glText.ctx.textAlign = 'left'
  glText.ctx.fillStyle = 'white'
  glText.ctx.font = '40px monospace'
}

glText.createTextObject = function (message, x, y) {
  // Write on the scratch canvas
  glText.clearScratch()
  glText.configureText()
  var dimensions = glText.ctx.measureText(message)
  var height = dimensions.actualBoundingBoxDescent + 10
  var width = dimensions.width + 10

  // Configure the canvas and draw
  glText.scratch.width = width
  glText.scratch.height = height
  glText.clearScratch()
  glText.configureText()
  glText.ctx.fillText(message, 5, 5)

  // Create the geometry that we will use
  var geometry = bufferize(glText.gl, quad([[-.02, -.1], [1.02, 1.1]]))

  // Import the texture from the canvas
  geometry.texture = importTexture(glText.gl, glText.shaderProgram, glText.scratch)
  geometry.width = width
  geometry.height = height
  geometry.x = x
  geometry.y = y
  return geometry
}

glText.drawTextObject = function (object, zoomFactor) {
  var newTransform = glMatrix.mat4.create()
  var scale = 0.35 / zoomFactor;
  glMatrix.mat4.translate(newTransform, newTransform, [object.x, object.y, 0])
  glMatrix.mat4.rotate(newTransform, newTransform, -object.rotateAngle - Math.PI/8, object.rotateAxis)
  glMatrix.mat4.translate(newTransform, newTransform, [-scale * object.width / 2, scale * object.height / 2, 0])
  glMatrix.mat4.scale(newTransform, newTransform, [scale * object.width, -scale * object.height, 1])
  glMatrix.mat4.mul(newTransform, object.projection, newTransform)

  prepare(glText.gl, glText.shaderProgram, object, newTransform)
  glText.gl.drawElements(glText.gl.TRIANGLE_STRIP, 6, glText.gl.UNSIGNED_SHORT, 0)
}

glText.init = function (gl) {
  glText.gl = gl
  glText.initShaders()
  glText.initCanvas()
}
