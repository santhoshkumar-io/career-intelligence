import { createContext, useContext } from 'react'

export interface ToastValue {
  /** Confirm something that happened out of view ("… was removed."). */
  toast: (message: string) => void
}

export const ToastContext = createContext<ToastValue>({ toast: () => {} })

export function useToast(): ToastValue {
  return useContext(ToastContext)
}
