import type { GpuBackend } from './backend'
import type { RenderFrame } from './shaders'
import { EDGE_STRIDE, GLSL_EDGE_FS, GLSL_EDGE_VS, GLSL_NODE_FS, GLSL_NODE_VS, NODE_STRIDE } from './shaders'

/**
 * WebGL2 fallback backend.
 * Instanced rendering: one quad primitive, all instances from GPU buffers.
 */
export class WebGLBackend implements GpuBackend {
  readonly kind = 'webgl2' as const
  readonly label = 'WebGL2'

  private gl: WebGL2RenderingContext | null = null
  private canvas: HTMLCanvasElement | null = null
  private nodeProgram!: WebGLProgram
  private edgeProgram!: WebGLProgram
  private quad!: WebGLBuffer
  private nodeInstance!: WebGLBuffer
  private edgeInstance!: WebGLBuffer
  private nodeCapacity = 0
  private edgeCapacity = 0
  private nodeU = {} as Record<string, WebGLUniformLocation | null>
  private edgeU = {} as Record<string, WebGLUniformLocation | null>

  async init(canvas: HTMLCanvasElement): Promise<void> {
    const gl = canvas.getContext('webgl2', {
      antialias: true,
      alpha: false,
      depth: false,
      stencil: false,
      premultipliedAlpha: false,
      powerPreference: 'high-performance',
      preserveDrawingBuffer: false,
    })
    if (!gl) throw new Error('WebGL2 not supported')
    this.gl = gl
    this.canvas = canvas

    this.nodeProgram = this.link(GLSL_NODE_VS, GLSL_NODE_FS)
    this.edgeProgram = this.link(GLSL_EDGE_VS, GLSL_EDGE_FS)

    this.quad = gl.createBuffer()!
    gl.bindBuffer(gl.ARRAY_BUFFER, this.quad)
    gl.bufferData(
      gl.ARRAY_BUFFER,
      new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]),
      gl.STATIC_DRAW,
    )

    this.nodeInstance = gl.createBuffer()!
    this.edgeInstance = gl.createBuffer()!

    gl.disable(gl.DEPTH_TEST)
    gl.enable(gl.BLEND)
    gl.blendFuncSeparate(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.ONE, gl.ONE_MINUS_SRC_ALPHA)

    this.nodeU = {
      u_cam: gl.getUniformLocation(this.nodeProgram, 'u_cam'),
      u_viewport: gl.getUniformLocation(this.nodeProgram, 'u_viewport'),
      u_zoom: gl.getUniformLocation(this.nodeProgram, 'u_zoom'),
      u_time: gl.getUniformLocation(this.nodeProgram, 'u_time'),
    }
    this.edgeU = {
      u_cam: gl.getUniformLocation(this.edgeProgram, 'u_cam'),
      u_viewport: gl.getUniformLocation(this.edgeProgram, 'u_viewport'),
      u_zoom: gl.getUniformLocation(this.edgeProgram, 'u_zoom'),
      u_time: gl.getUniformLocation(this.edgeProgram, 'u_time'),
    }
  }

  private link(vsSrc: string, fsSrc: string): WebGLProgram {
    const gl = this.gl!
    const compile = (type: number, src: string): WebGLShader => {
      const shader = gl.createShader(type)!
      gl.shaderSource(shader, src)
      gl.compileShader(shader)
      if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
        const log = gl.getShaderInfoLog(shader)
        gl.deleteShader(shader)
        throw new Error(`shader compile failed: ${log}`)
      }
      return shader
    }
    const vs = compile(gl.VERTEX_SHADER, vsSrc)
    const fs = compile(gl.FRAGMENT_SHADER, fsSrc)
    const prog = gl.createProgram()!
    gl.attachShader(prog, vs)
    gl.attachShader(prog, fs)
    gl.linkProgram(prog)
    gl.deleteShader(vs)
    gl.deleteShader(fs)
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) {
      const log = gl.getProgramInfoLog(prog)
      throw new Error(`program link failed: ${log}`)
    }
    return prog
  }

  resize(width: number, height: number, dpr: number): void {
    const canvas = this.canvas
    const gl = this.gl
    if (!canvas || !gl) return
    const w = Math.max(1, Math.floor(width * dpr))
    const h = Math.max(1, Math.floor(height * dpr))
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w
      canvas.height = h
    }
    gl.viewport(0, 0, w, h)
  }

  private upload(
    buffer: WebGLBuffer,
    data: Float32Array,
    count: number,
    stride: number,
    capacityRef: 'nodeCapacity' | 'edgeCapacity',
  ): number {
    const gl = this.gl!
    const needed = count * stride
    if (needed === 0) return 0
    let cap = this[capacityRef]
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer)
    if (cap < needed) {
      cap = Math.max(Math.ceil(needed * 1.4), 256 * stride)
      gl.bufferData(gl.ARRAY_BUFFER, cap * 4, gl.DYNAMIC_DRAW)
      this[capacityRef] = cap
    }
    gl.bufferSubData(gl.ARRAY_BUFFER, 0, data, 0, needed)
    return count
  }

  private bindInstance(locationBase: number, buffer: WebGLBuffer): void {
    const gl = this.gl!
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer)
    const stride = NODE_STRIDE * 4
    for (let i = 0; i < 3; i++) {
      gl.enableVertexAttribArray(locationBase + i)
      gl.vertexAttribPointer(locationBase + i, 4, gl.FLOAT, false, stride, i * 16)
      gl.vertexAttribDivisor(locationBase + i, 1)
    }
  }

  render(frame: RenderFrame): void {
    const gl = this.gl
    if (!gl) return

    gl.clearColor(0.0196, 0.0275, 0.0471, 1)
    gl.clear(gl.COLOR_BUFFER_BIT)

    const cam = [frame.camX, frame.camY]
    const viewport = [frame.viewW, frame.viewH]

    // --- relationships (drawn under entities) ---
    if (frame.edgeCount > 0) {
      const drawn = this.upload(this.edgeInstance, frame.edges, frame.edgeCount, EDGE_STRIDE, 'edgeCapacity')
      if (drawn > 0) {
        gl.useProgram(this.edgeProgram)
        gl.uniform2fv(this.edgeU.u_cam!, cam)
        gl.uniform2fv(this.edgeU.u_viewport!, viewport)
        gl.uniform1f(this.edgeU.u_zoom!, frame.zoom)
        gl.uniform1f(this.edgeU.u_time!, frame.time)
        gl.bindBuffer(gl.ARRAY_BUFFER, this.quad)
        gl.enableVertexAttribArray(0)
        gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0)
        gl.vertexAttribDivisor(0, 0)
        this.bindInstance(1, this.edgeInstance)
        gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, drawn)
      }
    }

    // --- entities ---
    if (frame.nodeCount > 0) {
      const drawn = this.upload(this.nodeInstance, frame.nodes, frame.nodeCount, NODE_STRIDE, 'nodeCapacity')
      if (drawn > 0) {
        gl.useProgram(this.nodeProgram)
        gl.uniform2fv(this.nodeU.u_cam!, cam)
        gl.uniform2fv(this.nodeU.u_viewport!, viewport)
        gl.uniform1f(this.nodeU.u_zoom!, frame.zoom)
        gl.uniform1f(this.nodeU.u_time!, frame.time)
        gl.bindBuffer(gl.ARRAY_BUFFER, this.quad)
        gl.enableVertexAttribArray(0)
        gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0)
        gl.vertexAttribDivisor(0, 0)
        this.bindInstance(1, this.nodeInstance)
        gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, drawn)
      }
    }
  }

  dispose(): void {
    const gl = this.gl
    if (!gl) return
    gl.deleteBuffer(this.quad)
    gl.deleteBuffer(this.nodeInstance)
    gl.deleteBuffer(this.edgeInstance)
    gl.deleteProgram(this.nodeProgram)
    gl.deleteProgram(this.edgeProgram)
    this.gl = null
  }
}
