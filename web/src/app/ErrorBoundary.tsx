import { Component, type ReactNode } from 'react'

interface State {
  broken: boolean
}

/** If the screen itself breaks, say so plainly and offer a reload. Nothing is logged: the
 * error could hold text from a file. */
export class ErrorBoundary extends Component<{ children: ReactNode }, State> {
  override state: State = { broken: false }

  static getDerivedStateFromError(): State {
    return { broken: true }
  }

  override render() {
    if (!this.state.broken) return this.props.children
    return (
      <main className="mx-auto flex max-w-md flex-col gap-4 p-8 text-center">
        <h1 className="text-xl font-semibold">Something went wrong on this page.</h1>
        <p className="text-muted">Your files are still there. Reload the page to carry on.</p>
        <button
          type="button"
          className="mx-auto cursor-pointer rounded-lg bg-accent px-4 py-2 font-medium text-accent-ink"
          onClick={() => window.location.reload()}
        >
          Reload
        </button>
      </main>
    )
  }
}
