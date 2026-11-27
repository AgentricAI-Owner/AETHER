import type { RenderFrame } from './shaders'

export interface GpuBackend {
  readonly kind: 'webgpu' | 'webgl2'
  readonly label: string
  init(canvas: HTMLCanvasElement): Promise<void>
  resize(width: number, height: number, dpr: number): void
  render(frame: RenderFrame): void
  dispose(): void
}

export type BackendKind = 'webgpu' | 'webgl2'

/** Ask for WebGPU first, fall back to WebGL2 automatically.
 *  `?renderer=webgl` forces the fallback path (useful for validation and
 *  machines with WebGPU disabled). */
export async function createBackend(canvas: HTMLCanvasElement): Promise<GpuBackend> {
  const forced = (() => {
    try {
      return new URLSearchParams(window.location.search).get('renderer')
    } catch {
      return null
    }
  })()
  const canWebGpu =
    forced !== 'webgl' && forced !== 'webgl2' && typeof navigator !== 'undefined' && 'gpu' in navigator
  if (canWebGpu) {
    try {
      const { WebGpuBackend } = await import('./webgpuBackend')
      const backend = new WebGpuBackend()
      await backend.init(canvas)
      return backend
    } catch (err) {
      console.warn('[aether] WebGPU unavailable, falling back to WebGL2:', err)
    }
  }
  const { WebGLBackend } = await import('./webglBackend')
  const backend = new WebGLBackend()
  await backend.init(canvas)
  return backend
}
