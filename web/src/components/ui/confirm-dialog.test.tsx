import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { ConfirmDialog } from './confirm-dialog'

function Harness({ removeOpener = false }: { removeOpener?: boolean }) {
  const [open, setOpen] = useState(false)
  const [gone, setGone] = useState(false)
  return (
    <main id="main" tabIndex={-1}>
      {!gone && <button onClick={() => setOpen(true)}>Remove a.txt</button>}
      <ConfirmDialog
        open={open}
        onOpenChange={setOpen}
        title="Remove a.txt?"
        description="It goes from your scores."
        confirmLabel="Remove"
        onConfirm={() => {
          if (removeOpener) setGone(true)
          setOpen(false)
        }}
      />
    </main>
  )
}

describe('ConfirmDialog focus', () => {
  it('moves focus in, keeps Escape harmless, and returns focus to the opener', async () => {
    const user = userEvent.setup()
    render(<Harness />)
    const opener = screen.getByRole('button', { name: 'Remove a.txt' })
    await user.click(opener)
    expect(screen.getByRole('alertdialog')).toContainElement(document.activeElement as HTMLElement)
    await user.keyboard('{Escape}')
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
    expect(opener).toHaveFocus()
  })

  it('falls back to the main area when the opener is gone', async () => {
    const user = userEvent.setup()
    render(<Harness removeOpener />)
    await user.click(screen.getByRole('button', { name: 'Remove a.txt' }))
    await user.click(screen.getByRole('button', { name: 'Remove' }))
    expect(screen.queryByRole('button', { name: 'Remove a.txt' })).not.toBeInTheDocument()
    expect(screen.getByRole('main')).toHaveFocus()
  })
})
