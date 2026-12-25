// Findet in der Oberfläche Namen, die es nicht gibt (sonst fällt so etwas erst beim Benutzen auf).
// npx --yes eslint@9.39.5 -c tests/eslint.config.mjs addon/orca_server_beta/app/static addon/orca_cad_beta/app/static
const browser = `window document navigator localStorage sessionStorage location fetch setTimeout clearTimeout setInterval clearInterval requestAnimationFrame
  cancelAnimationFrame console URL URLSearchParams Blob File FileReader FormData XMLHttpRequest Image Event CustomEvent EventTarget KeyboardEvent PointerEvent
  ResizeObserver IntersectionObserver MutationObserver AbortController AbortSignal TextDecoder TextEncoder DecompressionStream CompressionStream Response devicePixelRatio
  getComputedStyle matchMedia performance history crypto CSS Worker self postMessage alert confirm prompt innerWidth innerHeight addEventListener
  createImageBitmap OffscreenCanvas structuredClone queueMicrotask WebSocket EventSource DOMParser Node HTMLElement Path2D ImageData atob btoa caches clients
  removeEventListener dispatchEvent open scrollTo screen visualViewport Option Notification`.split(/\s+/);
export default [
  { ignores: ['**/vendor/**'] },
  { files: ['**/*.js'], languageOptions: { ecmaVersion: 2023, sourceType: 'module', globals: Object.fromEntries(browser.map(b => [b, 'readonly'])) },
    rules: { 'no-undef': 'error', 'no-const-assign': 'error' } },
];
