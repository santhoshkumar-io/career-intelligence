/** jsdom's File can't be read by Node's fetch in tests (the upload body arrives empty or
 * breaks), so tests encode a FormData body to plain bytes first, as a browser would. Test
 * plumbing only: the app sends FormData as is. */

function readBytes(blob: Blob): Promise<Uint8Array> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(new Uint8Array(reader.result as ArrayBuffer))
    reader.onerror = () => reject(reader.error ?? new Error('read failed'))
    reader.readAsArrayBuffer(blob)
  })
}

export async function encodeMultipart(
  form: FormData,
): Promise<{ body: Uint8Array<ArrayBuffer>; type: string }> {
  const boundary = `----test${Math.random().toString(16).slice(2)}`
  const enc = new TextEncoder()
  const parts: Uint8Array[] = []
  for (const [name, value] of form.entries()) {
    if (typeof value === 'string') {
      parts.push(
        enc.encode(`--${boundary}\r\nContent-Disposition: form-data; name="${name}"\r\n\r\n`),
        enc.encode(`${value}\r\n`),
      )
    } else {
      parts.push(
        enc.encode(
          `--${boundary}\r\nContent-Disposition: form-data; name="${name}"; filename="${value.name}"\r\n` +
            `Content-Type: ${value.type || 'application/octet-stream'}\r\n\r\n`,
        ),
        await readBytes(value),
        enc.encode('\r\n'),
      )
    }
  }
  parts.push(enc.encode(`--${boundary}--\r\n`))
  const body = new Uint8Array(parts.reduce((n, p) => n + p.length, 0))
  let at = 0
  for (const p of parts) {
    body.set(p, at)
    at += p.length
  }
  return { body, type: `multipart/form-data; boundary=${boundary}` }
}

/** Wrap fetch (after MSW has patched it) so FormData bodies go as bytes. */
export function sendFormDataAsBytes(): () => void {
  const inner = globalThis.fetch
  globalThis.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
    if (init?.body instanceof FormData) {
      const { body, type } = await encodeMultipart(init.body)
      const headers = new Headers(init.headers)
      headers.set('Content-Type', type)
      return inner(input, { ...init, body, headers })
    }
    return inner(input, init)
  }
  return () => {
    globalThis.fetch = inner
  }
}
