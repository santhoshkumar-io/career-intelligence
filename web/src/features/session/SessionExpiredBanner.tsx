import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { useSession } from './session-context'

/** The expiry message, and the "can't reach the app" state while no session can start. */
export function SessionExpiredBanner() {
  const { expiredMessage, dismissExpired, startError, retryStart } = useSession()
  if (startError) {
    return (
      <Alert
        tone="error"
        action={
          <Button size="sm" variant="secondary" onClick={retryStart}>
            Try again
          </Button>
        }
      >
        {startError}
      </Alert>
    )
  }
  if (!expiredMessage) return null
  return (
    <Alert tone="warning" onDismiss={dismissExpired}>
      {expiredMessage}
    </Alert>
  )
}
