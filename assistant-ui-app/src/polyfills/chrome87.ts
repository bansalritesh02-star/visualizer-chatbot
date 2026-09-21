/**
 * Polyfills for Qt WebEngine / Chromium ~87 (vite build target chrome87).
 * Keep this imported first from main.tsx.
 */

if (typeof Object.hasOwn !== 'function') {
  Object.hasOwn = function hasOwnPolyfill(object: object, property: PropertyKey): boolean {
    return Object.prototype.hasOwnProperty.call(Object(object), property)
  }
}

function atPolyfill<T>(this: ArrayLike<T>, index: number): T | undefined {
  const length = this.length >>> 0
  let relativeIndex = Math.trunc(index) || 0
  if (relativeIndex < 0) {
    relativeIndex += length
  }
  if (relativeIndex < 0 || relativeIndex >= length) {
    return undefined
  }
  return this[relativeIndex]
}

if (typeof Array.prototype.at !== 'function') {
  // eslint-disable-next-line no-extend-native
  Object.defineProperty(Array.prototype, 'at', {
    value: atPolyfill,
    writable: true,
    configurable: true,
  })
}

if (typeof String.prototype.at !== 'function') {
  // eslint-disable-next-line no-extend-native
  Object.defineProperty(String.prototype, 'at', {
    value: atPolyfill,
    writable: true,
    configurable: true,
  })
}

if (typeof Array.prototype.findLast !== 'function') {
  // eslint-disable-next-line no-extend-native
  Object.defineProperty(Array.prototype, 'findLast', {
    value: function findLastPolyfill<T>(
      this: T[],
      predicate: (value: T, index: number, array: T[]) => unknown,
      thisArg?: unknown,
    ): T | undefined {
      for (let i = this.length - 1; i >= 0; i -= 1) {
        if (predicate.call(thisArg, this[i], i, this)) {
          return this[i]
        }
      }
      return undefined
    },
    writable: true,
    configurable: true,
  })
}

if (typeof Array.prototype.findLastIndex !== 'function') {
  // eslint-disable-next-line no-extend-native
  Object.defineProperty(Array.prototype, 'findLastIndex', {
    value: function findLastIndexPolyfill<T>(
      this: T[],
      predicate: (value: T, index: number, array: T[]) => unknown,
      thisArg?: unknown,
    ): number {
      for (let i = this.length - 1; i >= 0; i -= 1) {
        if (predicate.call(thisArg, this[i], i, this)) {
          return i
        }
      }
      return -1
    },
    writable: true,
    configurable: true,
  })
}

if (typeof globalThis.structuredClone !== 'function') {
  globalThis.structuredClone = function structuredClonePolyfill<T>(value: T): T {
    return JSON.parse(JSON.stringify(value)) as T
  }
}

if (typeof crypto !== 'undefined' && typeof crypto.randomUUID !== 'function') {
  crypto.randomUUID = function randomUUIDPolyfill(): `${string}-${string}-${string}-${string}-${string}` {
    const bytes = new Uint8Array(16)
    crypto.getRandomValues(bytes)
    bytes[6] = (bytes[6] & 0x0f) | 0x40
    bytes[8] = (bytes[8] & 0x3f) | 0x80
    const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('')
    return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}` as `${string}-${string}-${string}-${string}-${string}`
  }
}
