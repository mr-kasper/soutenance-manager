import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach, vi } from 'vitest'

const storageStore = new Map<string, string>()
const memoryStorage: Storage = {
  getItem: (key) => (storageStore.has(key) ? storageStore.get(key)! : null),
  setItem: (key, value) => {
    storageStore.set(key, String(value))
  },
  removeItem: (key) => {
    storageStore.delete(key)
  },
  clear: () => {
    storageStore.clear()
  },
  key: (index) => Array.from(storageStore.keys())[index] ?? null,
  get length() {
    return storageStore.size
  },
}

if (
  typeof globalThis.localStorage === 'undefined' ||
  typeof globalThis.localStorage.getItem !== 'function'
) {
  Object.defineProperty(globalThis, 'localStorage', {
    value: memoryStorage,
    writable: true,
    configurable: true,
  })
}
afterEach(() => {
  cleanup()
  localStorage.clear()
  vi.useRealTimers()
})

// jsdom does not implement these browser APIs used by the components.
if (!URL.createObjectURL) {
  Object.defineProperty(URL, 'createObjectURL', { value: vi.fn(() => 'blob:mock'), writable: true })
}
if (!URL.revokeObjectURL) {
  Object.defineProperty(URL, 'revokeObjectURL', { value: vi.fn(), writable: true })
}
