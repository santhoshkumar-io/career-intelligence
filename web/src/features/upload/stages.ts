import type { Box, Stage } from '@/api/types'

export type RowStage = Stage | 'sending'

/** What a file row says while the upload runs: Checking → Reading → Matching → Done. */
export function stageLabel(stage: RowStage, box: Box): string {
  switch (stage) {
    case 'sending':
      return 'Checking'
    case 'checked':
      return 'Reading'
    case 'form_done':
      return box === 'jobs' ? 'Matching' : 'Read'
    case 'matched':
      return 'Scored'
    case 'kept':
      return 'Done'
    case 'ask':
      return 'Needs your answer'
    case 'removed':
      return 'Not added'
    case 'failed':
      return "Couldn't read"
  }
}

export function isFinal(stage: RowStage): boolean {
  return stage === 'kept' || stage === 'ask' || stage === 'removed' || stage === 'failed'
}

export function stageTone(stage: RowStage): 'neutral' | 'accent' | 'good' | 'warn' | 'bad' {
  if (stage === 'kept') return 'good'
  if (stage === 'ask' || stage === 'removed') return 'warn'
  if (stage === 'failed') return 'bad'
  return 'accent'
}
