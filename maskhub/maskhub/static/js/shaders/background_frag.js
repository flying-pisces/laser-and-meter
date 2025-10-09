precision mediump float; // HIGHP?
varying vec2 vTex;
uniform sampler2D sampler0;
void main(void){
  gl_FragColor = texture2D(sampler0, vTex);+
};
