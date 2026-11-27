import type { GpuBackend } from './backend'
import type { RenderFrame } from './shaders'
import { EDGE_STRIDE, NODE_STRIDE, WGSL_EDGE_SHADER, WGSL_NODE_SHADER } from './shaders'

/**
 * WebGPU primary backend.
 * Instanced drawing of relationship quads then entity quads, all hardware
 * accelerated, with state pulse / selection computed in the shader.
 */
export class WebGpuBackend implements GpuBackend {
  readonly kind = 'webgpu' as const
  readonly label = 'WebGPU'

  private canvas: HTMLCanvasElement | null = null
  private device: GPUDevice | null = null
  private context: GPUCanvasContext | null = null
  private format: GPUTextureFormat = 'bgra8unorm'

  private nodePipeline!: GPURenderPipeline
  private edgePipeline!: GPURenderPipeline
  private uniformBuffer!: GPUBuffer
  private nodeBind!: GPUBindGroup
  private edgeBind!: GPUBindGroup

  private nodeInstance: GPUBuffer | null = null
  private edgeInstance: GPUBuffer | null = null
   private nodeCapacity = 0
  private edgeCapacity = 0

  async init(canvas: HTMLCanvasElement): Promise<void> {
    if (!navigator.gpu) throw new Error('navigator.gpu missing')
    const adapter = await navigator.gpu.requestAdapter({ powerPreference: 'high-performance' })
    if (!adapter) throw new Error('No WebGPU adapter')
    const device = await adapter.requestDevice()
    const context = canvas.getContext('webgpu')
    if (!context) throw new Error('webgpu context unavailable')

    this.canvas = canvas
    this.device = device
    this.context = context
    this.format = navigator.gpu.getPreferredCanvasFormat()
    context.configure({ device, format: this.format, alphaMode: 'opaque' })

    this.uniformBuffer = device.createBuffer({
      size: 32,
      usage: GPUBufferUsage.UNIFORM | GPUBufferUsage.COPY_DST,
    })

    this.nodePipeline = this.buildPipeline(WGSL_NODE_SHADER, 'aether-nodes')
    this.edgePipeline = this.buildPipeline(WGSL_EDGE_SHADER, 'aether-edges')

    this.nodeBind = device.createBindGroup({
      layout: this.nodePipeline.getBindGroupLayout(0),
      entries: [{ binding: 0, resource: { buffer: this.uniformBuffer } }],
    })
    this.edgeBind = device.createBindGroup({
      layout: this.edgePipeline.getBindGroupLayout(0),
      entries: [{ binding: 0, resource: { buffer: this.uniformBuffer } }],
    })
  }

  private buildPipeline(code: string, label: string): GPURenderPipeline {
    const device = this.device!
    const module = device.createShaderModule({ label, code })
    return device.createRenderPipeline({
      label,
      layout: 'auto',
      vertex: {
        module,
        entryPoint: 'vs_main',
        buffers: [
          {
            arrayStride: 8,
            attributes: [{ shaderLocation: 0, offset: 0, format: 'float32x2' }],
          },
          {
            arrayStride: 16 * 3,
            stepMode: 'instance',
            attributes: [
              { shaderLocation: 1, offset: 0, format: 'float32x4' },
              { shaderLocation: 2, offset: 16, format: 'float32x4' },
              { shaderLocation: 3, offset: 32, format: 'float32x4' },
            ],
          },
        ],
      },
      fragment: {
        module,
        entryPoint: 'fs_main',
        targets: [
          {
            format: this.format,
            blend: {
              color: { srcFactor: 'src-alpha', dstFactor: 'one-minus-src-alpha' },
              alpha: { srcFactor: 'src-alpha', dstFactor: 'one-minus-src-alpha' },
            },
          },
        ],
      },
      primitive: { topology: 'triangle-strip' },
    })
  }

  private ensureInstanceBuffer(kind: 'node' | 'edge', bytes: number): GPUBuffer | null {
    const device = this.device
    if (!device || bytes === 0) return null
    const capKey = kind === 'node' ? 'nodeCapacity' : 'edgeCapacity'
    let buf = kind === 'node' ? this.nodeInstance : this.edgeInstance
    let cap = kind === 'node' ? this.nodeCapacity : this.edgeCapacity
    if (!buf || cap < bytes) {
      cap = Math.max(Math.ceil(bytes * 1.4), 4096)
      buf?.destroy()
      buf = device.createBuffer({
        label: `aether-${kind}-instances`,
        size: cap,
        usage: GPUBufferUsage.VERTEX | GPUBufferUsage.COPY_DST,
      })
      if (kind === 'node') {
        this.nodeInstance = buf
        this.nodeCapacity = cap
      } else {
        this.edgeInstance = buf
        this.edgeCapacity = cap
      }
    }
    if (kind === 'node') this.nodeCapacity = cap
    else this.edgeCapacity = cap
    return buf
  }

  resize(width: number, height: number, dpr: number): void {
    const canvas = this.canvas
    if (!canvas) return
    const w = Math.max(1, Math.floor(width * dpr))
    const h = Math.max(1, Math.floor(height * dpr))
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w
      canvas.height = h
    }
  }

  render(frame: RenderFrame): void {
    const device = this.device
    const context = this.context
    if (!device || !context) return

    const uniforms = new Float32Array([
      frame.camX,
      frame.camY,
      frame.viewW,
      frame.viewH,
      frame.zoom,
      frame.time,
      0,
      0,
    ])
    device.queue.writeBuffer(this.uniformBuffer, 0, uniforms)

    const edgeBytes = frame.edgeCount * EDGE_STRIDE * 4
    const nodeBytes = frame.nodeCount * NODE_STRIDE * 4
    const edgeBuf = this.ensureInstanceBuffer('edge', edgeBytes)
    const nodeBuf = this.ensureInstanceBuffer('node', nodeBytes)
    if (edgeBuf && edgeBytes > 0) {
      device.queue.writeBuffer(edgeBuf, 0, frame.edges, 0, frame.edgeCount * EDGE_STRIDE)
    }
    if (nodeBuf && nodeBytes > 0) {
      device.queue.writeBuffer(nodeBuf, 0, frame.nodes, 0, frame.nodeCount * NODE_STRIDE)
    }

    const encoder = device.createCommandEncoder({ label: 'aether-frame' })
    const pass = encoder.beginRenderPass({
      colorAttachments: [
        {
          view: context.getCurrentTexture().createView(),
          clearValue: { r: 0.0196, g: 0.0275, b: 0.0471, a: 1 },
          loadOp: 'clear',
          storeOp: 'store',
        },
      ],
    })

    if (edgeBuf && frame.edgeCount > 0) {
      pass.setPipeline(this.edgePipeline)
      pass.setBindGroup(0, this.edgeBind)
      pass.setVertexBuffer(0, this.quadBuffer())
      pass.setVertexBuffer(1, edgeBuf)
      pass.draw(4, frame.edgeCount)
    }
    if (nodeBuf && frame.nodeCount > 0) {
      pass.setPipeline(this.nodePipeline)
      pass.setBindGroup(0, this.nodeBind)
      pass.setVertexBuffer(0, this.quadBuffer())
      pass.setVertexBuffer(1, nodeBuf)
      pass.draw(4, frame.nodeCount)
    }

    pass.end()
    device.queue.submit([encoder.finish()])
  }

  private quadGpu: GPUBuffer | null = null
  private quadBuffer(): GPUBuffer {
    if (!this.quadGpu) {
      this.quadGpu = this.device!.createBuffer({
        label: 'aether-quad',
        size: 8 * 4,
        usage: GPUBufferUsage.VERTEX | GPUBufferUsage.COPY_DST,
      })
      this.device!.queue.writeBuffer(this.quadGpu, 0, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]))
    }
    return this.quadGpu
  }

  dispose(): void {
    this.nodeInstance?.destroy()
    this.edgeInstance?.destroy()
    this.quadGpu?.destroy()
    this.uniformBuffer?.destroy()
    this.device?.destroy()
    this.nodeInstance = null
    this.edgeInstance = null
    this.quadGpu = null
    this.device = null
    this.context = null
  }
}
