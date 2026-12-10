export type Tab = 'fit' | 'chat'

export const tabId = (t: Tab) => `tab-${t}`
export const panelId = (t: Tab) => `panel-${t}`
