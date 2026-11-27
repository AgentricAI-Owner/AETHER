import type { Entity, Relationship } from '../core/types'
import { store } from '../core/store'
import { relationshipColor, stateColor } from '../core/primitives'
import type { GpuBackend } from './backend'
import { createBackend } from './backend'
import { Camera } from './camera'
import { SpatialIndex } from './spatialIndex'
import type { RenderFrame } from './shaders'
import { EDGE_STRIDE, NODE_STRIDE, pushEdge, pushNode } from './shaders'

/** Shape ids must match the SDF tables in shaders.ts */
const SHAPE_IDS: Record<string, number> = {
  orb: 0,
  node: 1,
  sphere: 0,
  cube: 2,
  box: 2,
  prism: 3,
  diamond: 3,
  ring: 4,
  core: 5,
}

const BASE_RADIUS = 13

export interface RendererStats {
  backend: string
  fps: number
  entities: number
  drawnNodes: number
  drawnEdges: number
  zoom: number
}

export type FilterFn = (entity: Entity) => boolean
export type RelationshipFilterFn = (relationship: Relationship) => boolean

const rgbCache = new Map<string, [number, number, number]>()

function hexToRgb(hex: string): [number, number, number] {
  const cached = rgbCache.get(hex)
  if (cached) return cached
  let out: [number, number, number] = [0.4, 0.45, 0.5]
  const m = /^#?([0-9a-f]{6}|[0-9a-f]{3})$/i.exec(hex ?? '')
  if (m) {
    let h = m[1]
    if (h.length === 3) h = h[0] + h[0] + h[1] + h[1] + h[2] + h[2]
    out = [
      parseInt(h.slice(0, 2), 16) / 255,
      parseInt(h.slice(2, 4), 16) / 255,
      parseInt(h.slice(4, 6), 16) / 255,
    ]
  }
  rgbCache.set(hex, out)
  return out
}

function hash01(id: string): number {
  let h = 2166136261
  for (let i = 0; i < id.length; i++) {
    h ^= id.charCodeAt(i)
    h = Math.imul(h, 16777619)
  }
  return ((h >>> 0) % 1000) / 1000
}

/**
 * UniverseRenderer — GPU-accelerated reflection of semantic reality.
 *
 * It never invents data: entities and relationships arrive from the
 * UniverseStore, are culled against the camera, packed into typed instance
 * buffers and handed to the GPU backend. WebGPU first, WebGL2 fallback.
 */
export class UniverseRenderer {
  readonly camera = new Camera()
  private gpuCanvas: HTMLCanvasElement
  private labelCanvas: HTMLCanvasElement
  private labelCtx: CanvasRenderingContext2D | null = null
  private backend: GpuBackend | null = null
  private index = new SpatialIndex()
  private indexVersion = -1
  private dirty = true
  private disposed = false

  private selection = new Set<string>()
  private hovered: string | null = null
  private filter: FilterFn | null = null
  private relFilter: RelationshipFilterFn | null = null
  private fadeIds: Set<string> | null = null

  private nodes = new Float32Array(0)
  private edges = new Float32Array(0)
  private nodeCount = 0
  private edgeCount = 0
  private built = { cx: 1e9, cy: 1e9, zoom: -1, storeVersion: -1, filterKey: '' }

  private visibleIds: string[] = []
  private visibleEntities: Entity[] = []
  private raf = 0
  private lastT = 0
  private fpsSamples: number[] = []
  private statsListeners = new Set<(s: RendererStats) => void>()
  backendLabel = 'initialising'

  constructor(gpuCanvas: HTMLCanvasElement, labelCanvas: HTMLCanvasElement) {
    this.gpuCanvas = gpuCanvas
    this.labelCanvas = labelCanvas
    this.labelCtx = labelCanvas.getContext('2d')
  }

  async init(): Promise<void> {
    this.backend = await createBackend(this.gpuCanvas)
    this.backendLabel = this.backend.label
    window.addEventListener('resize', this.handleResize)
    this.handleResize()
    this.lastT = performance.now()
    this.loop()
  }

  onStats(fn: (s: RendererStats) => void): () => void {
    this.statsListeners.add(fn)
    return () => this.statsListeners.delete(fn)
  }

  private handleResize = (): void => {
    const rect = this.gpuCanvas.getBoundingClientRect()
    const dpr = Math.min(window.devicePixelRatio || 1, 2)
    const w = rect.width || window.innerWidth
    const h = rect.height || window.innerHeight
    this.camera.resize(w, h)
    this.backend?.resize(w, h, dpr)
    const lw = Math.max(1, Math.floor(w * dpr))
    const lh = Math.max(1, Math.floor(h * dpr))
    if (this.labelCanvas.width !== lw || this.labelCanvas.height !== lh) {
      this.labelCanvas.width = lw
      this.labelCanvas.height = lh
    }
    this.dirty = true
  }

  // -------------------------------------------------------------- external

  setSelection(ids: Set<string>): void {
    this.selection = ids
    this.dirty = true
  }

  setHovered(id: string | null): void {
    if (this.hovered === id) return
    this.hovered = id
    this.dirty = true
  }

  setFilter(fn: FilterFn | null, key = ''): void {
    this.filter = fn
    this.built.filterKey = key
    this.dirty = true
  }

  setRelationshipFilter(fn: RelationshipFilterFn | null): void {
    this.relFilter = fn
    this.dirty = true
  }

  /** Entities to de-emphasise (search results, neighbourhood focus). */
  setEmphasis(ids: Set<string> | null): void {
    this.fadeIds = ids
    this.dirty = true
  }

  markDirty(): void {
    this.dirty = true
  }

  onStoreChange = (): void => {
    this.dirty = true
  }

  focusOn(id: string): void {
    const e = store.entity(id)
    if (e) this.camera.focusOn(e.representation.x, e.representation.y, Math.max(this.camera.zoom, 0.9))
  }

  // -------------------------------------------------------------- picking

  pickEntity(screenX: number, screenY: number): string | null {
    const w = this.camera.screenToWorld(screenX, screenY)
    const pad = 8 / this.camera.zoom + 64
    let best: { id: string; d: number } | null = null
    this.index.forEachInRect(
      { x0: w.x - pad, y0: w.y - pad, x1: w.x + pad, y1: w.y + pad },
      (id) => {
        const e = store.entity(id)
        if (!e || (this.filter && !this.filter(e))) return
        const worldRadius = Math.max(this.radiusOf(e), 1.7 / this.camera.zoom)
        const r = worldRadius + 6 / this.camera.zoom
        const d = Math.hypot(e.representation.x - w.x, e.representation.y - w.y)
        if (d <= r && (!best || d < best.d)) best = { id, d }
      },
    )
    return best ? (best as { id: string }).id : null
  }

  pickRelationship(screenX: number, screenY: number): Relationship | null {
    const w = this.camera.screenToWorld(screenX, screenY)
    const tol = 9 / this.camera.zoom
    let best: { rel: Relationship; d: number } | null = null
    for (const r of store.relationships.values()) {
      if (this.relFilter && !this.relFilter(r)) continue
      const a = store.entity(r.source)
      const b = store.entity(r.target)
      if (!a || !b) continue
      const d = pointSegmentDistance(
        w.x,
        w.y,
        a.representation.x,
        a.representation.y,
        b.representation.x,
        b.representation.y,
      )
      if (d <= tol && (!best || d < best.d)) best = { rel: r, d }
    }
    return best ? (best as { rel: Relationship }).rel : null
  }

  private radiusOf(e: Entity): number {
    return BASE_RADIUS * (e.representation?.size ?? 1)
  }

  // ---------------------------------------------------------- frame building

  private ensureRebuildIndex(): void {
    if (this.indexVersion === store.version) return
    const entries: Array<{ id: string; x: number; y: number }> = []
    for (const e of store.entities.values()) {
      entries.push({ id: e.id, x: e.representation.x, y: e.representation.y })
    }
    this.index.rebuild(entries)
    this.indexVersion = store.version
  }

  private needsBuild(): boolean {
    if (this.dirty) return true
    if (this.built.storeVersion !== store.version) return true
    if (this.built.zoom !== this.camera.zoom) return true
    const dx = Math.abs(this.camera.cx - this.built.cx)
    const dy = Math.abs(this.camera.cy - this.built.cy)
    return dx > this.camera.width / this.camera.zoom / 6 || dy > this.camera.height / this.camera.zoom / 6
  }

  private buildFrame(): void {
    this.ensureRebuildIndex()
    const rect = this.camera.visibleRect(200)
    const wideRect = {
      x0: this.camera.cx - this.camera.width / this.camera.zoom * 1.5,
      y0: this.camera.cy - this.camera.height / this.camera.zoom * 1.5,
      x1: this.camera.cx + this.camera.width / this.camera.zoom * 1.5,
      y1: this.camera.cy + this.camera.height / this.camera.zoom * 1.5,
    }

    const ids: string[] = []
    const entities: Entity[] = []
    this.index.forEachInRect(rect, (id) => {
      const e = store.entity(id)
      if (!e) return
      if (this.filter && !this.filter(e)) return
      if (e.representation?.hidden) return
      ids.push(id)
      entities.push(e)
    })

    // ---- nodes (entities + relationship arrowheads) ----
    const visibleSet = new Set(ids)
    const nodeCap = (entities.length + store.relationships.size) * NODE_STRIDE
    if (this.nodes.length < nodeCap) this.nodes = new Float32Array(Math.ceil(nodeCap * 1.3) + 512 * NODE_STRIDE)

    let n = 0
    for (const e of entities) {
      const rep = e.representation
      const hex = rep.color ?? stateColor(store.config, e.state)
      const [r, g, b] = hexToRgb(hex)
      const selected = this.selection.has(e.id) || this.hovered === e.id ? 1 : 0
      const dim = this.fadeIds && !this.fadeIds.has(e.id) ? 0.35 : 1
      const pulseStates = /learning|evolving|rebuilding|failed|corrupted/i.test(e.state)
      const glow =
        /failed|corrupted/i.test(e.state) ? 1 : /rebuilding/i.test(e.state) ? 0.7 : /healthy|active/i.test(e.state) ? 0.35 : 0.18
      pushNode(
        this.nodes,
        n++,
        rep.x,
        rep.y,
        this.radiusOf(e),
        dim,
        r,
        g,
        b,
        selected,
        hash01(e.id),
        SHAPE_IDS[rep.shape] ?? 0,
        0,
        glow,
      )
    }

    // ---- relationships ----
    const seen = new Set<string>()
    const rels: Relationship[] = []
    for (const id of ids) {
      for (const rel of store.relationshipsOf(id)) {
        if (seen.has(rel.id)) continue
        seen.add(rel.id)
        if (this.relFilter && !this.relFilter(rel)) continue
        const a = store.entity(rel.source)
        const b = store.entity(rel.target)
        if (!a || !b || a.representation.hidden || b.representation.hidden) continue
        const inWide =
          (visibleSet.has(a.id) && visibleSet.has(b.id)) ||
          pointInRect(a.representation.x, a.representation.y, wideRect) ||
          pointInRect(b.representation.x, b.representation.y, wideRect)
        if (!inWide) continue
        rels.push(rel)
      }
    }

    const edgeCap = rels.length * EDGE_STRIDE
    if (this.edges.length < edgeCap) this.edges = new Float32Array(Math.ceil(edgeCap * 1.3) + 512 * EDGE_STRIDE)

    let m = 0
    for (const rel of rels) {
      const a = store.entity(rel.source)!
      const b = store.entity(rel.target)!
      const [r, g, bcol] = hexToRgb(relationshipColor(store.config, rel.type))
      const bothVisible = visibleSet.has(a.id) && visibleSet.has(b.id)
      const highlighted =
        this.selection.has(a.id) ||
        this.selection.has(b.id) ||
        this.hovered === a.id ||
        this.hovered === b.id
      const dim = this.fadeIds && !(this.fadeIds.has(a.id) && this.fadeIds.has(b.id)) ? 0.3 : 1
      const isActive = /failed|corrupted|learning|rebuilding|evolving/i.test(rel.state)
      pushEdge(
        this.edges,
        m++,
        a.representation.x,
        a.representation.y,
        b.representation.x,
        b.representation.y,
        highlighted ? 3.2 : 1.9,
        r,
        g,
        bcol,
        (highlighted ? 0.95 : 0.5) * dim * (bothVisible ? 1 : 0.65),
        hash01(rel.id),
        1,
        isActive ? 1 : 0,
      )

      // arrowhead as a rotated node instance
      const dx = b.representation.x - a.representation.x
      const dy = b.representation.y - a.representation.y
      const len = Math.hypot(dx, dy) || 1
      const stop = len - (BASE_RADIUS * (b.representation.size ?? 1) + 4) / 1
      if (stop > 6 && visibleSet.has(b.id)) {
        const ux = dx / len
        const uy = dy / len
        pushNode(
          this.nodes,
          n++,
          a.representation.x + ux * stop,
          a.representation.y + uy * stop,
          4.6,
          dim,
          r,
          g,
          bcol,
          0,
          0,
          6,
          Math.atan2(dy, dx),
          0,
        )
      }
    }

    this.nodeCount = n
    this.edgeCount = m
    this.visibleIds = ids
    this.visibleEntities = entities
    this.built = {
      cx: this.camera.cx,
      cy: this.camera.cy,
      zoom: this.camera.zoom,
      storeVersion: store.version,
      filterKey: this.built.filterKey,
    }
    this.dirty = false
  }

  // ------------------------------------------------------------------ loop

  private loop = (): void => {
    if (this.disposed) return
    this.raf = requestAnimationFrame(this.loop)
    const now = performance.now()
    const dt = Math.min((now - this.lastT) / 1000, 0.1)
    this.lastT = now

    this.camera.update(dt)
    if (this.needsBuild()) this.buildFrame()

    const frame: RenderFrame = {
      time: now / 1000,
      camX: this.camera.cx,
      camY: this.camera.cy,
      zoom: this.camera.zoom,
      viewW: this.camera.width,
      viewH: this.camera.height,
      nodes: this.nodes,
      nodeCount: this.nodeCount,
      edges: this.edges,
      edgeCount: this.edgeCount,
    }
    this.backend?.render(frame)
    this.drawLabels()

    // stats
    this.fpsSamples.push(1 / Math.max(dt, 1e-4))
    if (this.fpsSamples.length > 30) this.fpsSamples.shift()
    if (this.statsListeners.size && this.fpsSamples.length % 10 === 0) {
      const fps = this.fpsSamples.reduce((a, b) => a + b, 0) / this.fpsSamples.length
      const stats: RendererStats = {
        backend: this.backend?.label ?? 'none',
        fps,
        entities: store.entities.size,
        drawnNodes: this.nodeCount,
        drawnEdges: this.edgeCount,
        zoom: this.camera.zoom,
      }
      for (const fn of this.statsListeners) fn(stats)
    }
  }

  /** Text layer: crisp labels drawn above the GPU surface. */
  private drawLabels(): void {
    const ctx = this.labelCtx
    if (!ctx) return
    const dpr = Math.min(window.devicePixelRatio || 1, 2)
    ctx.setTransform(1, 0, 0, 1, 0, 0)
    ctx.clearRect(0, 0, this.labelCanvas.width, this.labelCanvas.height)
    ctx.scale(dpr, dpr)

    const zoom = this.camera.zoom
    const list = this.visibleEntities
    if (!list.length) return

    type Cand = { e: Entity; sx: number; sy: number; r: number; selected: number }
    const cands: Cand[] = []
    for (const e of list) {
      const r = this.radiusOf(e) * zoom
      if (r < 3.5) continue
      const s = this.camera.worldToScreen(e.representation.x, e.representation.y)
      if (s.x < -160 || s.y < -60 || s.x > this.camera.width + 160 || s.y > this.camera.height + 60) continue
      cands.push({
        e,
        sx: s.x,
        sy: s.y,
        r,
        selected: this.selection.has(e.id) || this.hovered === e.id ? 1 : 0,
      })
    }
    cands.sort((a, b) => b.r - a.r)
    const limit = zoom < 0.35 ? 90 : zoom < 0.8 ? 220 : 600

    ctx.textAlign = 'center'
    ctx.textBaseline = 'top'
    for (let i = 0; i < cands.length && i < limit; i++) {
      const c = cands[i]
      const base = Math.min(Math.max(c.r * 0.62, 10), 15)
      const fontSize = c.selected ? base + 2 : base
      const dim = this.fadeIds && !this.fadeIds.has(c.e.id) ? 0.35 : 1
      const alpha = dim * (c.selected ? 1 : c.r > 14 ? 0.92 : 0.7)
      ctx.font = `${c.selected ? '600' : '400'} ${fontSize.toFixed(1)}px Inter, "Segoe UI", system-ui, sans-serif`
      const y = c.sy + c.r + 6
      ctx.fillStyle = `rgba(3,6,12,${0.72 * alpha})`
      ctx.fillText(c.e.name, c.sx + 1, y + 1)
      ctx.fillStyle =
        c.selected || c.r > 12
          ? `rgba(226,232,240,${alpha})`
          : `rgba(160,175,196,${alpha})`
      ctx.fillText(c.e.name, c.sx, y)

      // state caption when zoomed in
      if (c.r > 26 && fontSize >= 13) {
        ctx.font = `500 ${Math.min(fontSize - 2, 11)}px Inter, "Segoe UI", system-ui, sans-serif`
        ctx.fillStyle = `rgba(120,135,155,${0.75 * alpha})`
        ctx.fillText(`${c.e.type} · ${c.e.state}`, c.sx, y + fontSize + 2)
      }
    }
  }

  /** Visible entity ids (used by the UI for neighbourhood ops). */
  get visibleEntityIds(): string[] {
    return this.visibleIds
  }

  dispose(): void {
    this.disposed = true
    cancelAnimationFrame(this.raf)
    window.removeEventListener('resize', this.handleResize)
    this.backend?.dispose()
    this.backend = null
  }
}

function pointInRect(x: number, y: number, r: { x0: number; y0: number; x1: number; y1: number }): boolean {
  return x >= r.x0 && x <= r.x1 && y >= r.y0 && y <= r.y1
}

function pointSegmentDistance(
  px: number,
  py: number,
  x0: number,
  y0: number,
  x1: number,
  y1: number,
): number {
  const dx = x1 - x0
  const dy = y1 - y0
  const len2 = dx * dx + dy * dy
  if (len2 === 0) return Math.hypot(px - x0, py - y0)
  let t = ((px - x0) * dx + (py - y0) * dy) / len2
  t = t < 0 ? 0 : t > 1 ? 1 : t
  return Math.hypot(px - (x0 + t * dx), py - (y0 + t * dy))
}
