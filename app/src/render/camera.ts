/**
 * Infinite spatial workspace camera.
 *
 * World units are arbitrary; 1 world unit ≈ 1 "semantic meter".
 * Screen coordinates are CSS pixels, y increases downward (DOM convention).
 */
export interface Rect {
  x0: number
  y0: number
  x1: number
  y1: number
}

export const MIN_ZOOM = 0.04
export const MAX_ZOOM = 6

export class Camera {
  cx = 0
  cy = 0
  zoom = 1

  private tcx = 0
  private tcy = 0
  private tzoom = 1
  private smoothing = 1

  width = 1
  height = 1

  resize(w: number, h: number): void {
    this.width = Math.max(1, w)
    this.height = Math.max(1, h)
  }

  // ------------------------------------------------------------- targeting

  /** Snap immediately (used on hydrate / selection jumps). */
  jumpTo(cx: number, cy: number, zoom = this.zoom): void {
    this.cx = this.tcx = cx
    this.cy = this.tcy = cy
    this.zoom = this.tzoom = clamp(zoom, MIN_ZOOM, MAX_ZOOM)
    this.smoothing = 1
  }

  /** Animate toward a point. */
  focusOn(cx: number, cy: number, zoom?: number): void {
    this.tcx = cx
    this.tcy = cy
    if (zoom !== undefined) this.tzoom = clamp(zoom, MIN_ZOOM, MAX_ZOOM)
    this.smoothing = 0
  }

  get isAnimating(): boolean {
    return (
      this.smoothing < 1 ||
      Math.abs(this.cx - this.tcx) > 0.1 ||
      Math.abs(this.cy - this.tcy) > 0.1 ||
      Math.abs(this.zoom - this.tzoom) > 0.0005
    )
  }

  update(dt: number): void {
    if (!this.isAnimating) return
    const k = 1 - Math.pow(0.001, Math.min(dt, 0.05)) // framerate independent
    this.cx += (this.tcx - this.cx) * k
    this.cy += (this.tcy - this.cy) * k
    this.zoom += (this.tzoom - this.zoom) * k
    if (!this.isAnimating) {
      this.cx = this.tcx
      this.cy = this.tcy
      this.zoom = this.tzoom
      this.smoothing = 1
    }
  }

  // ------------------------------------------------------------ direct input

  panBy(dxScreen: number, dyScreen: number): void {
    this.cx -= dxScreen / this.zoom
    this.cy -= dyScreen / this.zoom
    this.tcx = this.cx
    this.tcy = this.cy
  }

  /** Zoom keeping a fixed screen point anchored on the same world point. */
  zoomAt(factor: number, screenX: number, screenY: number): void {
    const before = this.screenToWorld(screenX, screenY)
    const nz = clamp(this.zoom * factor, MIN_ZOOM, MAX_ZOOM)
    if (nz === this.zoom) return
    this.zoom = nz
    this.tzoom = nz
    const after = this.screenToWorld(screenX, screenY)
    this.cx += before.x - after.x
    this.cy += before.y - after.y
    this.tcx = this.cx
    this.tcy = this.cy
    this.smoothing = 1
  }

  // -------------------------------------------------------------- transforms

  screenToWorld(px: number, py: number): { x: number; y: number } {
    return {
      x: this.cx + (px - this.width / 2) / this.zoom,
      y: this.cy + (py - this.height / 2) / this.zoom,
    }
  }

  worldToScreen(wx: number, wy: number): { x: number; y: number } {
    return {
      x: (wx - this.cx) * this.zoom + this.width / 2,
      y: (wy - this.cy) * this.zoom + this.height / 2,
    }
  }

  /** Visible world rectangle with a margin for pop-in avoidance. */
  visibleRect(marginPx = 160): Rect {
    const m = marginPx / this.zoom
    const hw = this.width / 2 / this.zoom
    const hh = this.height / 2 / this.zoom
    return { x0: this.cx - hw - m, y0: this.cy - hh - m, x1: this.cx + hw + m, y1: this.cy + hh + m }
  }
}

function clamp(v: number, lo: number, hi: number): number {
  return v < lo ? lo : v > hi ? hi : v
}
