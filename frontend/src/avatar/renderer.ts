import { buildMesh, deform } from './mesh'
import type { Pose, Rig } from './rig'

export interface Character {
  /** Transparent where there is no person. */
  picture: TexImageSource
  rig: Rig
}

export interface Renderer {
  draw(pose: Pose): void
  dispose(): void
}

const VERTEX = `
attribute vec2 position;
attribute vec2 uv;
uniform vec2 size;
varying vec2 at;
void main() {
  at = uv;
  gl_Position = vec4(position.x / size.x * 2.0 - 1.0, 1.0 - position.y / size.y * 2.0, 0.0, 1.0);
}`

const FRAGMENT = `
precision mediump float;
uniform sampler2D picture;
uniform float inside; // 1 while filling the open mouth
varying vec2 at;
void main() {
  gl_FragColor = inside > 0.5 ? vec4(0.22, 0.07, 0.09, 1.0) : texture2D(picture, at);
}`

/** Null when this browser cannot draw with WebGL. */
export function createRenderer(canvas: HTMLCanvasElement, character: Character): Renderer | null {
  const gl = canvas.getContext('webgl')
  if (!gl) return null
  const { rig } = character
  const mesh = buildMesh(rig)
  canvas.width = rig.width
  canvas.height = rig.height

  const shader = (type: number, source: string) => {
    const s = gl.createShader(type)!
    gl.shaderSource(s, source)
    gl.compileShader(s)
    return s
  }
  const program = gl.createProgram()!
  const shaders = [shader(gl.VERTEX_SHADER, VERTEX), shader(gl.FRAGMENT_SHADER, FRAGMENT)]
  shaders.forEach((s) => gl.attachShader(program, s))
  gl.linkProgram(program)
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return null
  gl.useProgram(program)

  const buffers: WebGLBuffer[] = []
  const buffer = (target: number, data: ArrayBufferView, usage: number = gl.STATIC_DRAW) => {
    const b = gl.createBuffer()!
    buffers.push(b)
    gl.bindBuffer(target, b)
    gl.bufferData(target, data, usage)
    return b
  }
  const attribute = (name: string, b: WebGLBuffer) => {
    const location = gl.getAttribLocation(program, name)
    gl.bindBuffer(gl.ARRAY_BUFFER, b)
    gl.enableVertexAttribArray(location)
    gl.vertexAttribPointer(location, 2, gl.FLOAT, false, 0, 0)
  }
  const positions = new Float32Array(mesh.rest)
  const position = buffer(gl.ARRAY_BUFFER, positions, gl.DYNAMIC_DRAW)
  attribute('position', position)
  attribute('uv', buffer(gl.ARRAY_BUFFER, mesh.uv))
  const triangles = buffer(gl.ELEMENT_ARRAY_BUFFER, mesh.triangles)
  const gap = buffer(gl.ELEMENT_ARRAY_BUFFER, mesh.gap)

  const texture = gl.createTexture()
  gl.bindTexture(gl.TEXTURE_2D, texture)
  gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true)
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, character.picture)
  for (const [name, value] of [
    [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE],
    [gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR],
  ]) gl.texParameteri(gl.TEXTURE_2D, name, value)

  gl.uniform2f(gl.getUniformLocation(program, 'size'), rig.width, rig.height)
  const inside = gl.getUniformLocation(program, 'inside')
  gl.enable(gl.BLEND)
  gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA)
  gl.viewport(0, 0, rig.width, rig.height)

  return {
    draw(pose) {
      gl.clear(gl.COLOR_BUFFER_BIT)
      gl.bindBuffer(gl.ARRAY_BUFFER, position)
      gl.bufferSubData(gl.ARRAY_BUFFER, 0, deform(mesh, pose, positions))
      gl.uniform1f(inside, 0)
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, triangles)
      gl.drawElements(gl.TRIANGLES, mesh.triangles.length, gl.UNSIGNED_SHORT, 0)
      gl.uniform1f(inside, 1)
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gap)
      gl.drawElements(gl.TRIANGLES, mesh.gap.length, gl.UNSIGNED_SHORT, 0)
    },
    // The context itself stays: the same canvas is reused for the next character.
    dispose() {
      buffers.forEach((b) => gl.deleteBuffer(b))
      shaders.forEach((s) => gl.deleteShader(s))
      gl.deleteProgram(program)
      gl.deleteTexture(texture)
    },
  }
}
