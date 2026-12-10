/** Numbers as the score cards show them: one decimal, no trailing ".0" on whole years. */
export function points(n: number): string {
  return n.toFixed(1)
}

export function years(n: number): string {
  return Number.isInteger(n) ? String(n) : n.toFixed(1)
}

export function plural(n: number, one: string, many = `${one}s`): string {
  return `${n} ${n === 1 ? one : many}`
}

export function minutes(seconds: number): string {
  const m = Math.max(1, Math.ceil(seconds / 60))
  return m === 1 ? '1 minute' : `${m} minutes`
}
