attribute vec2 coordinates;
uniform mat4 mapProjection;
void main(void) {
 gl_Position = mapProjection * vec4(coordinates, 0.0, 1.0);
};

