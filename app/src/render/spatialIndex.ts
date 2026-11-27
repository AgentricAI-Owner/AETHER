import type { Rect } from './camera'

/**
 * Uniform-grid spatial index.
 *
 * Culling, hit-testing and neighbour queries all run through this structure,
 * which is what lets the workspace hold tens of thousands of entities while
 * only touching the ones that are actually on screen.
 */

const DEFAULT_CELL = 240

export class SpatialIndex {
  private cells = new Map<number, number[]>()
  private ids: string[] = []
  private positions: Float64Array = new Float64Array(0)
  private cellSize = DEFAULT_CELL

  get size(): number {
    return this.ids.length
  }

  private key(cx: number, cy: number): number {
    // Injective packing of both cell axes into one exact integer.
    // (An XOR hash collides: two cells sharing a key merge into one bucket,
    // and every query spanning both then reports their entities twice —
    // duplicate instances, duplicate hits, inflated draw counts.)
    // ±2^20 cells at the default 240-unit cell size = ±2.5e8 world units.
    return (cx + 0x100000) * 0x200000 + (cy + 0x100000)
  }

  private cellOf(x: number, y: number): [number, number] {
    return [Math.floor(x / this.cellSize), Math.floor(y / this.cellSize)]
  }

  rebuild(entries: Array<{ id: string; x: number; y: number }>, cellSize = DEFAULT_CELL): void {
    this.cellSize = cellSize
    this.cells.clear()
    this.ids = entries.map((e) => e.id)
    this.positions = new Float64Array(entries.length * 2)
    for (let i = 0; i < entries.length; i++) {
      const e = entries[i]
      this.positions[i * 2] = e.x
      this.positions[i * 2 + 1] = e.y
      const [cx, cy] = this.cellOf(e.x, e.y)
      const k = this.key(cx, cy)
      const bucket = this.cells.get(k)
      if (bucket) bucket.push(i)
      else this.cells.set(k, [i])
    }
  }

  /** All ids whose position falls inside the rectangle. */
  query(rect: Rect): string[] {
    const out: string[] = []
    const cx0 = Math.floor(rect.x0 / this.cellSize)
    const cy0 = Math.floor(rect.y0 / this.cellSize)
    const cx1 = Math.floor(rect.x1 / this.cellSize)
    const cy1 = Math.floor(rect.y1 / this.cellSize)
    for (let cx = cx0; cx <= cx1; cx++) {
      for (let cy = cy0; cy <= cy1; cy++) {
        const bucket = this.cells.get(this.key(cx, cy))
        if (!bucket) continue
        for (const i of bucket) {
          const x = this.positions[i * 2]
          const y = this.positions[i * 2 + 1]
          if (x >= rect.x0 && x <= rect.x1 && y >= rect.y0 && y <= rect.y1) out.push(this.ids[i])
        }
      }
    }
    return out
  }

  /** Query callback variant to avoid allocating strings on the hot path. */
  forEachInRect(rect: Rect, fn: (id: string, index: number, x: number, y: number) => void): void {
    const cx0 = Math.floor(rect.x0 / this.cellSize)
    const cy0 = Math.floor(rect.y0 / this.cellSize)
    const cx1 = Math.floor(rect.x1 / this.cellSize)
    const cy1 = Math.floor(rect.y1 / this.cellSize)
    for (let cx = cx0; cx <= cx1; cx++) {
      for (let cy = cy0; cy <= cy1; cy++) {
        const bucket = this.cells.get(this.key(cx, cy))
        if (!bucket) continue
        for (const i of bucket) {
          const x = this.positions[i * 2]
          const y = this.positions[i * 2 + 1]
          if (x >= rect.x0 && x <= rect.x1 && y >= rect.y0 && y <= rect.y1)
            fn(this.ids[i], i, x, y)
        }
      }
    }
  }

  /** Nearest entity to a world point, within `maxDist` world units. */
  nearest(x: number, y: number, maxDist: number): { id: string; dist: number } | null {
    const rect: Rect = { x0: x - maxDist, y0: y - maxDist, x1: x + maxDist, y1: y + maxDist }
    let best: { id: string; dist: number } | null = null
    this.forEachInRect(rect, (id, _i, ex, ey) => {
      const d = Math.hypot(ex - x, ey - y)
      if (d <= maxDist && (!best || d < best.dist)) best = { id, dist: d }
    })
    return best
  }

  clear(): void {
    this.cells.clear()
    this.ids = []
    this.positions = new Float64Array(0)
  }
}
