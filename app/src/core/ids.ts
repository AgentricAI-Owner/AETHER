/**
 * Identity minting.
 *
 * IDs are locally generated so the universe can be authored offline and
 * reconciled later. Format: `<prefix>_<26-char Crockford-ish base32>` similar
 * to ULID: time-sortable, globally unique, no coordination required.
 */

const ALPHABET = '0123456789abcdefghjkmnpqrstvwxyz'

let lastTime = 0
let lastRandom: number[] = []

function randomChars(n: number): string {
  const bytes = new Uint8Array(n)
  if (typeof crypto !== 'undefined' && crypto.getRandomValues) {
    crypto.getRandomValues(bytes)
  } else {
    for (let i = 0; i < n; i++) bytes[i] = Math.floor(Math.random() * 256)
  }
  let out = ''
  for (let i = 0; i < n; i++) out += ALPHABET[bytes[i] % ALPHABET.length]
  return out
}

function timestampChars(): string {
  let t = Date.now()
  let out = ''
  for (let i = 0; i < 10; i++) {
    out = ALPHABET[t % 32] + out
    t = Math.floor(t / 32)
  }
  return out
}

function monotonicId(): string {
  const now = Date.now()
  if (now === lastTime) {
    for (let i = lastRandom.length - 1; i >= 0; i--) {
      if (lastRandom[i] < 31) {
        lastRandom[i]++
        break
      }
      lastRandom[i] = 0
    }
  } else {
    lastTime = now
    lastRandom = Array.from({ length: 12 }, () => Math.floor(Math.random() * 32))
  }
  return timestampChars() + lastRandom.map((v) => ALPHABET[v]).join('')
}

export function newId(prefix: 'ent' | 'rel' | 'op' | 'st' | 'evo' | 'lin'): string {
  return `${prefix}_${monotonicId()}`
}

export function nowIso(): string {
  return new Date().toISOString()
}
