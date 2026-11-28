import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { store } from './core/store'
import { parseCommand } from './core/commandParser'
import { createEntity, deleteEntity, editEntity } from './core/entityEngine'
import { createRelationship, deleteRelationship, neighbors, traverse } from './core/relationshipEngine'
import { setEntityState } from './core/stateEngine'
import { evolveEntity } from './core/evolutionEngine'
import { runReconstruction } from './core/reconstruction'
import { search } from './core/search'
import { semanticIndex } from './ai/semanticIndex'
import { UniverseRenderer, type RendererStats } from './render/renderer'
import type { ReconstructReport, UniverseSnapshot } from './core/types'
import { useUniverse } from './ui/useStore'
import { TopBar } from './ui/TopBar'
import { LeftPanel } from './ui/LeftPanel'
import { Inspector, type InspectorTab } from './ui/Inspector'
import { CommandDock } from './ui/CommandDock'
import { ContextMenu } from './ui/ContextMenu'
import { HelpDialog } from './ui/HelpDialog'
import { ImportConfirmDialog } from './ui/ImportConfirmDialog'
import { HistoryPanel } from './ui/HistoryPanel'
import { IngestDialog } from './ui/IngestDialog'
import { Legend } from './ui/Legend'

type Toast = { id: number; msg: string; kind: 'info' | 'error' | 'good' }

type Drag =
  | { mode: 'pan'; lastX: number; lastY: number; startX: number; startY: number; moved: boolean }
  | {
      mode: 'node'
      id: string
      startX: number
      startY: number
      offsetX: number
      offsetY: number
      moved: boolean
    }
  | { mode: 'link'; fromId: string; startX: number; startY: number; moved: boolean }
  | null

export default function App() {
  const universe = useUniverse()

  const gpuRef = useRef<HTMLCanvasElement>(null)
  const labelRef = useRef<HTMLCanvasElement>(null)
  const gridRef = useRef<HTMLDivElement>(null)
  const fileRef = useRef<HTMLInputElement>(null)
  const rendererRef = useRef<UniverseRenderer | null>(null)
  const dragRef = useRef<Drag>(null)
  const spaceRef = useRef(false)
  const toastId = useRef(1)

  const [ready, setReady] = useState(false)
  const [gpuLabel, setGpuLabel] = useState('initialising')
  const [stats, setStats] = useState<RendererStats | null>(null)
  const [selection, setSelection] = useState<Set<string>>(new Set())
  const selectionRef = useRef<Set<string>>(new Set())
  const [hovered, setHovered] = useState<string | null>(null)
  const [tab, setTab] = useState<InspectorTab>('identity')
  const [leftOpen, setLeftOpen] = useState(() => typeof window !== 'undefined' && window.innerWidth >= 1100)
  const [rightOpen, setRightOpen] = useState(false)
  const [helpOpen, setHelpOpen] = useState(false)
  const [toasts, setToasts] = useState<Toast[]>([])
  const [menu, setMenu] = useState<{ x: number; y: number; entityId: string | null } | null>(null)
  const [link, setLink] = useState<{ fromId: string; x: number; y: number } | null>(null)
  const [stateFilter, setStateFilter] = useState<string | null>(null)
  const [relFilter, setRelFilter] = useState<string | null>(null)
  const stateFilterRef = useRef<string | null>(null)
  const relFilterRef = useRef<string | null>(null)
  const [report, setReport] = useState<ReconstructReport | null>(null)
  const [historyOpen, setHistoryOpen] = useState(false)
  const [ingestOpen, setIngestOpen] = useState(false)
  const [pendingImport, setPendingImport] = useState<{ universe: UniverseSnapshot; name: string } | null>(null)
  const [focusToken, setFocusToken] = useState(0)
  const [dragging, setDragging] = useState(false)
  const toast = useCallback((msg: string, kind: Toast['kind'] = 'info') => {
    const id = toastId.current++
    setToasts((t) => [...t.slice(-3), { id, msg, kind }])
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 4200)
  }, [])

  // ------------------------------------------------------------ renderer boot

  useEffect(() => {
    if (!gpuRef.current || !labelRef.current) return
    const renderer = new UniverseRenderer(gpuRef.current, labelRef.current)
    rendererRef.current = renderer
    let alive = true
    renderer
      .init()
      .then(() => {
        if (!alive) return
        setGpuLabel(renderer.backendLabel)
        setReady(true)
        renderer.onStats((s) => setStats(s))
      })
      .catch((err) => {
        console.error(err)
        toast('GPU initialisation failed: ' + String(err), 'error')
      })

    const unsub = store.subscribe(() => renderer.onStoreChange())
    void store.hydrate()

    // Automation / diagnostics bridge. Lets the browser audit (and future
    // regression tests) assert against real engine state — selection, camera,
    // store contents — instead of scraped pixels. Read-only by convention.
    ;(window as any).__aether = {
      store,
      renderer,
      get camera() {
        return renderer.camera
      },
      get selection() {
        return [...selectionRef.current]
      },
      get stateFilter() {
        return stateFilterRef.current
      },
      get relFilter() {
        return relFilterRef.current
      },
      get ready() {
        return true
      },
    }

    // grid parallax follows the camera
    let raf = 0
    const tick = () => {
      raf = requestAnimationFrame(tick)
      const g = gridRef.current
      if (!g) return
      const c = renderer.camera
      const size = Math.max(60, 220 * c.zoom)
      const ox = -c.cx * c.zoom + c.width / 2
      const oy = -c.cy * c.zoom + c.height / 2
      g.style.backgroundSize = `${size}px ${size}px, ${size}px ${size}px, 100% 100%`
      g.style.backgroundPosition = `${ox}px ${oy}px, ${ox}px ${oy}px, 0 0`
    }
    raf = requestAnimationFrame(tick)

    return () => {
      alive = false
      cancelAnimationFrame(raf)
      unsub()
      renderer.dispose()
      rendererRef.current = null
    }
  }, [toast])

  // ------------------------------------------------------------- filter sync

  useEffect(() => {
    const r = rendererRef.current
    if (!r) return
    selectionRef.current = selection
    stateFilterRef.current = stateFilter
    relFilterRef.current = relFilter
    r.setSelection(selection)
    r.setFilter(
      stateFilter ? (e) => e.state === stateFilter : null,
      `state:${stateFilter ?? 'all'}`,
    )
    r.setRelationshipFilter(relFilter ? (rel) => rel.type === relFilter : null)
  }, [selection, stateFilter, relFilter, ready])

  useEffect(() => {
    rendererRef.current?.setHovered(hovered)
  }, [hovered])

  // ------------------------------------------------------------ interactions

  const canvasPoint = (e: { clientX: number; clientY: number }) => {
    const canvas = gpuRef.current!
    const rect = canvas.getBoundingClientRect()
    return { x: e.clientX - rect.left, y: e.clientY - rect.top }
  }

  const onPointerDown = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (menu) setMenu(null)
    const r = rendererRef.current
    if (!r) return
    ;(e.target as HTMLCanvasElement).setPointerCapture(e.pointerId)
    const p = canvasPoint(e)

    // shift-drag from an entity starts a relationship
    const hit = r.pickEntity(p.x, p.y)
    if (e.shiftKey && hit && e.button === 0) {
      dragRef.current = { mode: 'link', fromId: hit, startX: p.x, startY: p.y, moved: false }
      setLink({ fromId: hit, x: p.x, y: p.y })
      return
    }

    if (e.button === 1 || spaceRef.current || !hit) {
      dragRef.current = { mode: 'pan', lastX: p.x, lastY: p.y, startX: p.x, startY: p.y, moved: false }
      setDragging(true)
      if (!hit && e.button === 0 && !e.shiftKey) setSelection(new Set())
      return
    }

    if (e.button === 0) {
      if (e.shiftKey || e.metaKey || e.ctrlKey) {
        const next = new Set(selection)
        if (next.has(hit)) next.delete(hit)
        else next.add(hit)
        setSelection(next)
      } else if (!selection.has(hit)) {
        setSelection(new Set([hit]))
      }
      const world = r.camera.screenToWorld(p.x, p.y)
      const ent = store.entity(hit)
      if (ent) {
        dragRef.current = {
          mode: 'node',
          id: hit,
          startX: p.x,
          startY: p.y,
          offsetX: world.x - ent.representation.x,
          offsetY: world.y - ent.representation.y,
          moved: false,
        }
      }
      setDragging(true)
    }
  }

  const onPointerMove = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const r = rendererRef.current
    if (!r) return
    const p = canvasPoint(e)
    const drag = dragRef.current

    if (!drag) {
      const hit = r.pickEntity(p.x, p.y)
      setHovered((h) => (h === hit ? h : hit))
      return
    }

    const dist = Math.hypot(p.x - drag.startX, p.y - drag.startY)
    if (dist > 3) drag.moved = true

    if (drag.mode === 'pan') {
      r.camera.panBy(p.x - drag.lastX, p.y - drag.lastY)
      drag.lastX = p.x
      drag.lastY = p.y
      return
    }

    if (drag.mode === 'link') {
      setLink({ fromId: drag.fromId, x: p.x, y: p.y })
      return
    }

    if (drag.mode === 'node') {
      const world = r.camera.screenToWorld(p.x, p.y)
      const ent = store.entity(drag.id)
      if (ent) {
        ent.representation.x = Math.round(world.x - drag.offsetX)
        ent.representation.y = Math.round(world.y - drag.offsetY)
        r.markDirty()
      }
    }
  }

  const onPointerUp = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const r = rendererRef.current
    const drag = dragRef.current
    dragRef.current = null
    setDragging(false)
    setLink(null)
    if (!r || !drag) return
    const p = canvasPoint(e)

    if (drag.mode === 'node' && drag.moved) {
      const ent = store.entity(drag.id)
      if (ent) {
        void store.dispatch([
          {
            id: `op_move_${Date.now()}`,
            kind: 'move_entity',
            payload: { id: ent.id, x: ent.representation.x, y: ent.representation.y },
          },
        ])
      }
    }

    if (drag.mode === 'link' && drag.moved) {
      const target = r.pickEntity(p.x, p.y)
      if (!target) {
        toast('Release over another entity to create the relationship', 'error')
      } else if (target === drag.fromId) {
        toast('An entity cannot relate to itself', 'error')
      } else {
        const a = store.entity(drag.fromId)
        const b = store.entity(target)
        const rel = createRelationship({ type: 'Connected_To', source: drag.fromId, target })
        if (rel && a && b) {
          toast(`Relationship created: ${a.name} → ${b.name}`, 'good')
          setSelection(new Set([drag.fromId, target]))
        } else {
          toast('Relationship already exists or endpoint missing', 'error')
        }
      }
    }
  }

  // wheel zoom (non-passive)
  useEffect(() => {
    const canvas = gpuRef.current
    if (!canvas) return
    const onWheel = (e: WheelEvent) => {
      e.preventDefault()
      const r = rendererRef.current
      if (!r) return
      const rect = canvas.getBoundingClientRect()
      const factor = Math.exp(-e.deltaY * 0.0016)
      r.camera.zoomAt(factor, e.clientX - rect.left, e.clientY - rect.top)
    }
    const onContext = (e: MouseEvent) => {
      e.preventDefault()
      const r = rendererRef.current
      if (!r) return
      const rect = canvas.getBoundingClientRect()
      const x = e.clientX - rect.left
      const y = e.clientY - rect.top
      const hit = r.pickEntity(x, y)
      setMenu({ x: e.clientX, y: e.clientY, entityId: hit })
      if (hit) setSelection(new Set([hit]))
    }
    const onDblClick = (e: MouseEvent) => {
      const r = rendererRef.current
      if (!r) return
      const rect = canvas.getBoundingClientRect()
      const x = e.clientX - rect.left
      const y = e.clientY - rect.top
      const hit = r.pickEntity(x, y)
      if (hit) {
        setSelection(new Set([hit]))
        setRightOpen(true)
        setTab('identity')
        const el = document.getElementById('aether-name-input') as HTMLInputElement | null
        el?.focus()
        el?.select()
      } else {
        const world = r.camera.screenToWorld(x, y)
        const entity = createEntity({
          name: `Entity ${store.entities.size + 1}`,
          type: 'Node',
          purpose: '',
          x: Math.round(world.x),
          y: Math.round(world.y),
        })
        if (entity) {
          setSelection(new Set([entity.id]))
          setRightOpen(true)
          setTab('identity')
          toast(`Entity created: ${entity.name}`, 'good')
          setTimeout(() => {
            const el = document.getElementById('aether-name-input') as HTMLInputElement | null
            el?.focus()
            el?.select()
          }, 60)
        }
      }
    }
    canvas.addEventListener('wheel', onWheel, { passive: false })
    canvas.addEventListener('contextmenu', onContext)
    canvas.addEventListener('dblclick', onDblClick)
    return () => {
      canvas.removeEventListener('wheel', onWheel)
      canvas.removeEventListener('contextmenu', onContext)
      canvas.removeEventListener('dblclick', onDblClick)
    }
  }, [toast])

  const fitAll = useCallback(() => {
    const r = rendererRef.current
    if (!r) return
    const list = [...store.entities.values()]
    if (!list.length) {
      r.camera.focusOn(0, 0, 1)
      return
    }
    let x0 = Infinity
    let y0 = Infinity
    let x1 = -Infinity
    let y1 = -Infinity
    for (const e of list) {
      x0 = Math.min(x0, e.representation.x)
      y0 = Math.min(y0, e.representation.y)
      x1 = Math.max(x1, e.representation.x)
      y1 = Math.max(y1, e.representation.y)
    }
    const pad = 140
    const w = Math.max(x1 - x0 + pad * 2, 200)
    const h = Math.max(y1 - y0 + pad * 2, 200)
    const zoom = Math.min(r.camera.width / w, r.camera.height / h, 1.6)
    r.camera.focusOn((x0 + x1) / 2, (y0 + y1) / 2, Math.max(0.08, zoom))
  }, [])

  const focusEntity = useCallback((id: string) => {
    rendererRef.current?.focusOn(id)
    setSelection(new Set([id]))
    setRightOpen(true)
  }, [])

  // -------------------------------------------------------------- keyboard

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement)?.tagName
      const typing = tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT'
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setFocusToken((t) => t + 1)
        return
      }
      if (e.key === ' ' && !typing) {
        spaceRef.current = true
      }
      if (typing) return
      if (e.key === 'Escape') {
        setMenu(null)
        setLink(null)
        dragRef.current = null
        setSelection(new Set())
        setHelpOpen(false)
        setReport(null)
        return
      }
      const k = e.key.toLowerCase()
      if (k === 'f') fitAll()
      if (e.key === '0') rendererRef.current?.camera.jumpTo(0, 0, 1)
      if (e.key === '?' || (e.key === '/' && e.shiftKey)) setHelpOpen(true)
      if (e.key === 'i' && selection.size === 1) {
        setRightOpen(true)
        setTab('identity')
      }
      if (e.key === 'l' && selection.size === 1) {
        setRightOpen(true)
        setTab('lineage')
      }
      if (e.key === 'r' && !e.ctrlKey && !e.metaKey) setFocusToken((t) => t + 1)
      if (e.key === 'Delete' || e.key === 'Backspace') {
        if (selection.size) {
          for (const id of selection) deleteEntity(id)
          toast(`${selection.size} manifestation(s) deleted · identities retained`)
          setSelection(new Set())
        }
      }
    }
    const onKeyUp = (e: KeyboardEvent) => {
      if (e.key === ' ') spaceRef.current = false
    }
    window.addEventListener('keydown', onKey)
    window.addEventListener('keyup', onKeyUp)
    return () => {
      window.removeEventListener('keydown', onKey)
      window.removeEventListener('keyup', onKeyUp)
    }
  }, [fitAll, selection, toast])

  // ------------------------------------------------------- command execution

  const runCommand = useCallback(
    async (text: string) => {
      const intent = parseCommand(text)
      switch (intent.kind) {
        case 'create_entity': {
          const entity = createEntity(intent.input)
          if (entity) {
            setSelection(new Set([entity.id]))
            setRightOpen(true)
            setTab('identity')
            toast(`Entity created: ${entity.name}`, 'good')
          } else toast('Could not create entity', 'error')
          break
        }
        case 'create_relationship': {
          const a = store.resolve(intent.source)
          const b = store.resolve(intent.target)
          if (!a || !b) {
            toast(
              `Unknown ${!a ? 'source' : 'target'} entity — "${!a ? intent.source : intent.target}". Try Show Relationships.`,
              'error',
            )
            break
          }
          const rel = createRelationship({ type: intent.type, source: a.id, target: b.id })
          if (rel) {
            toast(`${a.name} —${intent.type}→ ${b.name}`, 'good')
            setSelection(new Set([a.id, b.id]))
          } else toast(`Relationship exists or endpoints are identical`, 'error')
          break
        }
        case 'delete_entity': {
          const e = store.resolve(intent.ref)
          if (!e) return toast(`Unknown entity "${intent.ref}"`, 'error')
          deleteEntity(e.id)
          toast(`Deleted "${e.name}" · identity retained as tombstone`)
          break
        }
        case 'delete_relationship': {
          const a = store.resolve(intent.source)
          const b = store.resolve(intent.target)
          if (!a || !b) return toast('Unknown endpoint', 'error')
          const rel = store
            .relationshipsOf(a.id)
            .find((r) => r.source === b.id || r.target === b.id)
          if (!rel) return toast('No relationship between those entities', 'error')
          deleteRelationship(rel.id)
          toast('Relationship deleted')
          break
        }
        case 'rename': {
          const e = store.resolve(intent.ref)
          if (!e) return toast(`Unknown entity "${intent.ref}"`, 'error')
          editEntity(e.id, { name: intent.name })
          toast(`Renamed → ${intent.name} (identity ${e.id} unchanged)`, 'good')
          break
        }
        case 'set_state': {
          const e = store.resolve(intent.ref)
          if (!e) return toast(`Unknown entity "${intent.ref}"`, 'error')
          setEntityState(e.id, intent.state, 'command')
          toast(`${e.name} → ${intent.state}`, 'good')
          break
        }
        case 'show_state': {
          const e = store.resolve(intent.ref)
          if (!e) return toast(`Unknown entity "${intent.ref}"`, 'error')
          setSelection(new Set([e.id]))
          setRightOpen(true)
          setTab('state')
          break
        }
        case 'inspect': {
          const e = store.resolve(intent.ref)
          if (!e) return toast(`Unknown entity "${intent.ref}"`, 'error')
          focusEntity(e.id)
          setTab('identity')
          break
        }
        case 'show_relationships': {
          if (intent.ref) {
            const e = store.resolve(intent.ref)
            if (!e) return toast(`Unknown entity "${intent.ref}"`, 'error')
            const ids = new Set<string>([e.id])
            for (const { entity } of neighbors(e.id)) ids.add(entity)
            const depth = traverse(e.id, 2)
            for (const id of depth.keys()) ids.add(id)
            rendererRef.current?.setEmphasis(ids)
            setSelection(new Set([e.id]))
            toast(`Relationships of ${e.name}: ${store.relationshipsOf(e.id).length} direct · neighbourhood ${ids.size}`)
          } else {
            rendererRef.current?.setEmphasis(null)
            setRelFilter(null)
            toast(`Showing all ${store.relationships.size} relationships`)
          }
          break
        }
        case 'lineage': {
          const e = store.resolve(intent.ref)
          if (!e) return toast(`Unknown entity "${intent.ref}"`, 'error')
          focusEntity(e.id)
          setTab('lineage')
          break
        }
        case 'evolve': {
          const e = store.resolve(intent.ref)
          if (!e) return toast(`Unknown entity "${intent.ref}"`, 'error')
          evolveEntity(e.id, intent.patch as any, intent.note)
          toast(`${e.name} evolved to generation ${e.lineage.generation + 1} · identity preserved`, 'good')
          break
        }
        case 'group': {
          const refs = intent.refs
            .map((ref) => store.resolve(ref))
            .filter((e): e is NonNullable<typeof e> => Boolean(e))
          if (!refs.length) return toast('No entities matched for grouping', 'error')
          const cx = refs.reduce((s, e) => s + e.representation.x, 0) / refs.length
          const cy = refs.reduce((s, e) => s + e.representation.y, 0) / refs.length
          const group = createEntity({
            name: intent.name ?? 'Cluster',
            type: 'Group',
            purpose: 'Container established by grouping',
            x: Math.round(cx + 150),
            y: Math.round(cy + 150),
            size: 1.5,
            shape: 'ring',
          })
          if (group) {
            for (const e of refs)
              createRelationship({ type: 'Contains', source: group.id, target: e.id })
            setSelection(new Set([group.id]))
            toast(`Grouped ${refs.length} entities into ${group.name}`, 'good')
          }
          break
        }
        case 'search': {
          const results = await search(intent.query)
          // merge in the local vector index (semantic similarity)
          const known = new Set(results.map((r) => r.id))
          for (const hit of semanticIndex.query(intent.query, 10)) {
            if (hit.score < 0.08 || known.has(hit.id)) continue
            const e = store.entity(hit.id)
            if (!e) continue
            results.push({
              kind: 'entity',
              id: e.id,
              name: e.name,
              type: e.type,
              score: hit.score,
              snippet: `semantic · ${e.type} · ${e.state}`,
            })
          }
          if (!results.length) return toast(`No matches for "${intent.query}"`, 'error')
          const ids = new Set(results.filter((r) => r.kind === 'entity').map((r) => r.id))
          rendererRef.current?.setEmphasis(ids)
          setSelection(new Set(ids))
          toast(
            `${results.length} matches for "${intent.query}" (${semanticIndex.size} vectors · ${semanticIndex.provider}) — press Esc to clear focus`,
          )
          break
        }
        case 'reconstruct': {
          toast('Running Identity Reconstruction Protocol…')
          const r = await runReconstruction()
          setReport(r)
          toast(
            r.identity_continuity
              ? 'Identity continuity verified'
              : 'Reconstruction completed with issues',
            r.identity_continuity ? 'good' : 'error',
          )
          break
        }
        case 'export': {
          const snap = (await store.persistence.exportUniverse()) ?? store.toSnapshot()
          const blob = new Blob([JSON.stringify(snap, null, 2)], { type: 'application/json' })
          const url = URL.createObjectURL(blob)
          const a = document.createElement('a')
          a.href = url
          a.download = `aether-universe-${new Date().toISOString().slice(0, 19).replace(/[:T]/g, '')}.json`
          a.click()
          URL.revokeObjectURL(url)
          toast(`Exported ${snap.entities.length} entities · ${snap.relationships.length} relationships`, 'good')
          break
        }
        case 'import': {
          fileRef.current?.click()
          break
        }
        case 'help':
          setHelpOpen(true)
          break
        case 'unknown':
          toast(intent.message, 'error')
          break
        default:
          break
      }
    },
    [focusEntity, toast],
  )

  const onImportFile = async (file: File) => {
    try {
      const data = JSON.parse(await file.text())
      const snap = data.universe ?? data
      if (!Array.isArray(snap.entities)) throw new Error('not a universe bundle')
      // Importing replaces the universe — ask before the workspace is cleared.
      setPendingImport({ universe: snap, name: file.name })
    } catch (err) {
      toast(`Import failed: ${err instanceof Error ? err.message : err}`, 'error')
    }
  }

  const applyImport = async (snap: UniverseSnapshot) => {
    try {
      const ok = await store.persistence.importUniverse(snap)
      if (ok) await store.resync()
      else store.applySnapshot(snap)
      toast(`Imported ${snap.entities.length} entities · universe replaced`, 'good')
      setTimeout(fitAll, 300)
    } catch (err) {
      toast(`Import failed: ${err instanceof Error ? err.message : err}`, 'error')
    }
  }

  const selectedId = selection.size === 1 ? [...selection][0] : null
  const counts = universe.counts()

  return (
    <div className="app">
      <canvas
        ref={gpuRef}
        className={`gpu-canvas ${dragging ? 'dragging' : ''} ${link ? 'linking' : ''}`}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
        onPointerLeave={() => setHovered(null)}
      />
      <div ref={gridRef} className="grid-overlay" />
      <canvas ref={labelRef} className="label-canvas" />

      <svg className="interact-svg">
        {link &&
          (() => {
            const from = store.entity(link.fromId)
            const r = rendererRef.current
            if (!from || !r) return null
            const s = r.camera.worldToScreen(from.representation.x, from.representation.y)
            return (
              <g>
                <line
                  x1={s.x}
                  y1={s.y}
                  x2={link.x}
                  y2={link.y}
                  stroke="#38bdf8"
                  strokeWidth={2}
                  strokeDasharray="7 6"
                  opacity={0.9}
                />
                <circle cx={s.x} cy={s.y} r={7} fill="none" stroke="#38bdf8" strokeWidth={2} />
                <circle cx={link.x} cy={link.y} r={5} fill="#38bdf8" />
              </g>
            )
          })()}
      </svg>

      {store.entities.size === 0 && ready && (
        <div
          className="empty-state"
          style={leftOpen ? { left: 'calc(50% + 150px)' } : undefined}
        >
          <h1>THE UNIVERSE IS EMPTY</h1>
          <p>
            Five primitives are waiting: Identity · Relationship · State · Evolution · Persistence.
            <br />
            Type <code style={{ color: '#a5e3ff' }}>Create Entity Alpha</code> in the command bar, or double-click
            anywhere in the workspace to mint your first identity.
          </p>
        </div>
      )}

      <TopBar
        stats={stats}
        status={universe.connection}
        revision={universe.revision}
        counts={{ entities: counts.entities, relationships: counts.relationships }}
        gpuLabel={gpuLabel}
        leftOpen={leftOpen}
        rightOpen={rightOpen}
        onToggleLeft={() => setLeftOpen((v) => !v)}
        onToggleRight={() => setRightOpen((v) => !v)}
        onFit={fitAll}
        onHelp={() => setHelpOpen(true)}
        onHistory={() => setHistoryOpen(true)}
        onIngest={() => setIngestOpen(true)}
        onReconstruct={() => runCommand('reconstruct')}
        onExport={() => runCommand('export')}
        onImport={() => fileRef.current?.click()}
      />

      {leftOpen && (
        <LeftPanel
          selection={selection}
          relFilter={relFilter}
          onRelFilter={setRelFilter}
          onSelect={(id, additive) =>
            setSelection((prev) => {
              if (!additive) return new Set([id])
              const next = new Set(prev)
              if (next.has(id)) next.delete(id)
              else next.add(id)
              return next
            })
          }
          onToast={toast}
        />
      )}

      {rightOpen && (
        <Inspector
          entityId={selectedId}
          tab={tab}
          onTab={setTab}
          onClose={() => setRightOpen(false)}
          onFocus={focusEntity}
          onToast={toast}
        />
      )}

      <Legend stateFilter={stateFilter} onFilter={setStateFilter} />

      <CommandDock
        onSubmit={(text) => void runCommand(text)}
        onPick={(id) => focusEntity(id)}
        focusToken={focusToken}
      />

      <div className="toasts">
        {toasts.map((t) => (
          <div key={t.id} className={`toast ${t.kind === 'error' ? 'error' : t.kind === 'good' ? 'good' : ''}`}>
            {t.msg}
          </div>
        ))}
      </div>

      {menu && (
        <ContextMenu
          x={menu.x}
          y={menu.y}
          entityId={menu.entityId}
          onInspect={(id) => {
            setSelection(new Set([id]))
            setRightOpen(true)
            setTab('identity')
          }}
          onFocus={focusEntity}
          onSetState={(id, s) => {
            setEntityState(id, s, 'context menu')
            toast(`State → ${s}`, 'good')
          }}
          onStartLink={(id) => {
            toast(`Shift-drag from "${store.entity(id)?.name}" onto another entity to connect`)
          }}
          onDelete={(id) => {
            deleteEntity(id)
            setSelection(new Set())
            toast('Manifestation deleted · identity retained')
          }}
          onCreateAt={(x, y) => {
            const r = rendererRef.current
            if (!r) return
            const rect = gpuRef.current!.getBoundingClientRect()
            const world = r.camera.screenToWorld(x - rect.left, y - rect.top)
            const entity = createEntity({
              name: `Entity ${store.entities.size + 1}`,
              x: Math.round(world.x),
              y: Math.round(world.y),
            })
            if (entity) {
              setSelection(new Set([entity.id]))
              setRightOpen(true)
              toast(`Entity created: ${entity.name}`, 'good')
            }
          }}
          onFit={fitAll}
          onClose={() => setMenu(null)}
        />
      )}

      {helpOpen && <HelpDialog onClose={() => setHelpOpen(false)} onRun={(c) => void runCommand(c)} />}

      {historyOpen && (
        <HistoryPanel
          onClose={() => setHistoryOpen(false)}
          onFocusEntity={(id) => {
            setHistoryOpen(false)
            focusEntity(id)
          }}
          onToast={toast}
        />
      )}

      {ingestOpen && (
        <IngestDialog
          onClose={() => setIngestOpen(false)}
          onToast={toast}
          onIngested={() => {
            void store.resync()
            setTimeout(fitAll, 350)
          }}
        />
      )}

      {pendingImport && (
        <ImportConfirmDialog
          incomingEntities={pendingImport.universe.entities.length}
          incomingRelationships={pendingImport.universe.relationships?.length ?? 0}
          currentEntities={store.entities.size}
          currentRelationships={store.relationships.size}
          onCancel={() => setPendingImport(null)}
          onConfirm={() => {
            const snap = pendingImport.universe
            setPendingImport(null)
            void applyImport(snap)
          }}
        />
      )}

      {report && (
        <div className="overlay" onClick={() => setReport(null)}>
          <div className="panel dialog" onClick={(e) => e.stopPropagation()}>
            <h2>Identity Reconstruction Protocol</h2>
            <p>{report.summary}</p>
            <div className="phase-list">
              {report.phases.map((p, i) => (
                <div className="phase" key={p.phase}>
                  <span className={`status ${p.ok ? '' : 'fail'}`} />
                  <b style={{ width: 118 }}>
                    {i + 1}. {p.phase}
                  </b>
                  <span style={{ color: 'var(--muted)' }}>
                    {p.issues.length ? p.issues.join(' · ') : 'ok'}
                  </span>
                  <span className="count">recovered {p.recovered}</span>
                </div>
              ))}
            </div>
            <p style={{ marginTop: 16 }}>
              Identity continuity:{' '}
              <b style={{ color: report.identity_continuity ? 'var(--good)' : 'var(--bad)' }}>
                {report.identity_continuity ? 'VERIFIED' : 'BROKEN'}
              </b>
            </p>
            <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 14 }}>
              <button className="icon-btn" onClick={() => setReport(null)}>
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      <div className="footer-hint">
        <div>
          <kbd>drag</kbd> pan · <kbd>scroll</kbd> zoom · <kbd>shift+drag</kbd> connect
        </div>
        <div>
          <kbd>dblclick</kbd> create · <kbd>F</kbd> fit · <kbd>Ctrl+K</kbd> command · <kbd>?</kbd> help
        </div>
      </div>

      <input
        ref={fileRef}
        type="file"
        accept="application/json,.json"
        style={{ display: 'none' }}
        onChange={(e) => {
          const f = e.target.files?.[0]
          if (f) void onImportFile(f)
          e.target.value = ''
        }}
      />
    </div>
  )
}
