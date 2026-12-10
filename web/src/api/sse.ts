/** Read Server-Sent Events from a fetch POST reply (EventSource only does GET). */
import { errorFromBody, INTERNAL, ApiError } from './client'
import type { ErrorBody } from './types'

export interface SseEvent {
  event: string
  data: unknown
}

function parseBlock(block: string): SseEvent | null {
  let event = 'message'
  const data: string[] = []
  for (const line of block.split('\n')) {
    if (line.startsWith('event:')) event = line.slice(6).trim()
    else if (line.startsWith('data:')) data.push(line.slice(5).trimStart())
  }
  if (data.length === 0) return null // a ": ping" comment, or an empty block
  return { event, data: JSON.parse(data.join('\n')) }
}

export async function* readSse(res: Response): AsyncGenerator<SseEvent> {
  if (!res.body) return
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += value.replace(/\r\n/g, '\n')
    let cut = buffer.indexOf('\n\n')
    while (cut !== -1) {
      const parsed = parseBlock(buffer.slice(0, cut))
      buffer = buffer.slice(cut + 2)
      if (parsed) {
        if (parsed.event === 'error') throw errorFromBody(500, parsed.data as ErrorBody)
        yield parsed
      }
      cut = buffer.indexOf('\n\n')
    }
  }
  const last = parseBlock(buffer)
  if (last) yield last
}

/** The stream ended without its final event: the connection dropped mid-way. */
export function cutShort(): ApiError {
  return new ApiError(0, 'internal', INTERNAL)
}
