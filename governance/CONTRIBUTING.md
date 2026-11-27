# AETHER — Contributing

Thank you for helping evolve AETHER. Read `GOVERNANCE.md` first: it defines the
architectural laws every contribution must respect. This document defines the
process.

---

## 1. Before you start

1. Read, in order: `README.md` → `GENESIS_RELEASE.md` → `governance/GOVERNANCE.md`.
2. For historical context: `history/HISTORY.md` and `history/MILESTONES.md`.
3. Check whether your idea is a **defect fix**, an **improvement**, or a
   **scope expansion**. Genesis is in maintenance: defect fixes, tests,
   documentation, and hardening are welcome; arbitrary feature expansion and
   architecture redesigns are not.

**The one sentence to remember:** *Identity may evolve. Identity may not be
replaced.*

---

## 2. Development setup

```powershell
# one-time: frontend dependencies
cd app
npm install
cd ..

# run the engine + frontend in development
python -m server            # http://127.0.0.1:8765
cd app
npm run dev                 # http://127.0.0.1:5173 (proxies /api)
```

Or launch the built app: `.\aether.bat`

Everything runs locally. No cloud accounts, no external services. Ollama is
optional and auto-detected; without it a deterministic offline embedder is used.

---

## 3. Making a change

- **Match the surrounding style.** TypeScript is strict (`npx tsc --noEmit`
  must be clean); Python targets 3.14 with type hints.
- **Keep the separation of concerns.** Semantic logic lives in `app/src/core`
  and `server/`; rendering lives in `app/src/render` and must stay
  semantics-agnostic.
- **Never bypass the engines.** New capabilities must compile to deterministic
  operations executed by the same engines direct manipulation uses.
- **Never weaken persistence.** Deletions are explicit records; the offline
  queue must reconcile; tombstones survive import.
- **Keep coordinates consistent.** WebGPU (WGSL) and WebGL2 (GLSL) paths must
  convert clip space identically — a mismatch renders the universe mirrored.
- **No machine-specific content.** No local IPs beyond documented localhost
  defaults, no absolute developer paths, no usernames, no temp/build artifacts.

---

## 4. Verify before you propose

Every contribution must state how it was verified. The baseline checks:

```powershell
python scripts\smoke_test.py    # acceptance suite — must be 87/87
cd app
npm run typecheck               # strict TypeScript, must be clean
npm run build                   # production build must pass
```

Additional expectations by change type:

| Change type | Extra verification |
| --- | --- |
| Identity / reconstruction | Show the entity id before and after; all five phases reported |
| Persistence / op pipeline | Demonstrate offline → reconnect replay or queue reconciliation |
| Renderer | Pixel-level position check on **both** WebGPU and WebGL2 |
| Scale / performance | Note FPS and engine responsiveness under load |
| Config / dependency docs | Confirm `server/requirements.txt` and `app/package.json` match actual imports |

---

## 5. Proposing the change

Open a pull request (or issue for discussion of anything under section 6) with:

1. **What** — a precise description of the change.
2. **Why** — which problem or governance-aligned goal it serves.
3. **Verification** — commands run and results (exact numbers, e.g.
   "smoke 87/87").
4. **Impact** — laws affected (see GOVERNANCE Law 1–10), especially identity,
   persistence, and rendering.

### Review criteria

- Laws 1–10 respected (no Genesis-law drift).
- Acceptance suite, typecheck, and build pass.
- No data-loss path introduced (including import, delete, reconnect).
- Documentation updated in the same change (`README.md`,
  `GENESIS_RELEASE.md`, `governance/`, `history/` as applicable).
- Nothing merged without verification.

---

## 6. Changes that require owner decision

Do not attempt these via ordinary pull requests — propose them as written
rationale first:

- Any change to the Core Five or to Laws 1–10 in `GOVERNANCE.md`.
- New runtime dependencies (Sovereignty Law 6).
- Persistence schema or operation-pipeline redesign (Law 8).
- Renderer coordinate or backend architecture changes (Laws 5, 7).
- Anything that would make identity replaceable, reconstructible-without-
  continuity, or dependent on a remote service (Law 2).

---

## 7. Documentation and history

- Update the docs in the same change you make; docs are part of "done".
- `history/` is **append-only** and evidence-based: record only verified
  milestones. Never rewrite existing entries.
- Public-facing wording follows `branding/BRAND.md`.

## 8. Conduct

Be precise, be evidence-driven, be respectful. AETHER's standard is: claims
come with verification, and identity continuity is never traded for convenience.
