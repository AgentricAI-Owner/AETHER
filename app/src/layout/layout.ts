/**
 * Deterministic manifestation layout.
 *
 * Positions are representation data only — never identity. Reconstruction
 * can recompute them at any time without touching who an entity is.
 */

const GOLDEN_ANGLE = Math.PI * (3 - Math.sqrt(5))

/** Spiral placement: stable, collision-resistant, works for any count. */
export function spiralPosition(index: number, spacing = 190): { x: number; y: number } {
  if (index === 0) return { x: 0, y: 0 }
  const r = spacing * Math.sqrt(index) * 1.12
  const a = index * GOLDEN_ANGLE
  return { x: Math.cos(a) * r, y: Math.sin(a) * r }
}

/** Place an entity near a parent (used for grouping / containment). */
export function satellitePosition(
  parent: { x: number; y: number },
  index: number,
  radius = 130,
): { x: number; y: number } {
  const a = index * GOLDEN_ANGLE
  return {
    x: parent.x + Math.cos(a) * radius * (1 + (index % 3) * 0.35),
    y: parent.y + Math.sin(a) * radius * (1 + (index % 3) * 0.35),
  }
}

/** Deterministic reconstruction layout used by the Identity Reconstruction Protocol. */
export function reconstructionLayout(count: number, index: number, spacing = 200) {
  return spiralPosition(index, spacing)
}

/**
 * Lightweight relaxation pass: pushes overlapping entities apart without a
 * full force simulation. Cheap enough to run on demand (not per frame).
 */
export function relax(
  items: Array<{ x: number; y: number; size: number }>,
  iterations = 30,
  minDist = 120,
): void {
  for (let it = 0; it < iterations; it++) {
    let moved = 0
    for (let i = 0; i < items.length; i++) {
      for (let j = i + 1; j < items.length; j++) {
        const a = items[i]
        const b = items[j]
        const dx = b.x - a.x
        const dy = b.y - a.y
        const d2 = dx * dx + dy * dy
        const want = minDist * (a.size + b.size) * 0.5
        if (d2 < want * want && d2 > 0.0001) {
          const d = Math.sqrt(d2)
          const push = ((want - d) / d) * 0.5
          a.x -= dx * push
          a.y -= dy * push
          b.x += dx * push
          b.y += dy * push
          moved++
        }
      }
    }
    if (!moved) break
  }
}
