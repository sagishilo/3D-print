// Display preferences of the signed-in person: theme, density and Simple / Expert mode. Saved on the gateway
// (gateway.users.prefs), so they follow the person to every device; applied to <html> as data-theme / data-density.
import { defineStore } from 'pinia'
import { computed } from 'vue'

import { api, errorText } from '@/lib/api'
import { useAuth } from '@/stores/auth'
import { useToasts } from '@/stores/toasts'

export type Theme = 'system' | 'light' | 'dark'
export type Density = 'comfortable' | 'compact'
export type Mode = 'simple' | 'expert'

export interface Prefs {
  theme?: Theme
  density?: Density
  mode?: Mode
  lang?: 'en' | 'he' // W2-D: the dashboard's language (src/i18n/index.ts)
  niche?: string // a niche slug, or 'all' (stores/niche.ts)
}

/** Everyone starts in Simple mode, the owner too: plain words and one obvious action. Expert is one click away
 * (Settings, or the account menu) and shows every technical panel. The role no longer decides. */
export const defaultMode = (_role?: string | null): Mode => 'simple'

/** Put the theme and density on <html> (tokens.css reads them). "system" leaves the OS preference in charge. */
export function applyToDocument(p: Prefs, root: HTMLElement = document.documentElement): void {
  if (p.theme === 'light' || p.theme === 'dark') root.dataset.theme = p.theme
  else delete root.dataset.theme
  if (p.density === 'compact') root.dataset.density = 'compact'
  else delete root.dataset.density
}

export const usePrefs = defineStore('prefs', () => {
  const auth = useAuth()

  const theme = computed<Theme>(() => (auth.prefs.theme as Theme) ?? 'system')
  const density = computed<Density>(() => (auth.prefs.density as Density) ?? 'comfortable')
  const mode = computed<Mode>(() => (auth.prefs.mode as Mode) ?? defaultMode(auth.role))
  const expert = computed(() => mode.value === 'expert')

  /** Change one or more preferences: applied at once, then saved (rolled back if the gateway refuses). */
  // Two quick changes in a row: the answer to the first may arrive after the second was applied. Only the answer to
  // the latest change is taken as it is; an older one never undoes a newer choice.
  let latest = 0
  async function set(change: Prefs): Promise<void> {
    const before = { ...auth.prefs }
    const n = ++latest
    auth.prefs = { ...auth.prefs, ...change }
    try {
      const me = await api<{ prefs: Prefs }>('/api/v1/auth/prefs', { method: 'PATCH', body: change })
      if (n === latest) auth.prefs = { ...me.prefs }
    } catch (err) {
      if (n === latest) auth.prefs = before
      useToasts().error('Could not save the setting', errorText(err))
    }
  }

  return { theme, density, mode, expert, set }
})
