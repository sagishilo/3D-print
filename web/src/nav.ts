// Sidebar navigation. Six main places everyone uses every day (`main`), then "More" for the rest. Screens with a
// `phase` are not built yet and say so; screens with a `minRole` are shown only to that role and above (the router
// and the gateway check it too).
// Labels come from the i18n catalogue (src/i18n/en.ts, key nav.<id>): the sidebar translates them live; `label` is
// the English text for code that needs a plain string (search, page titles).
import { en } from '@/i18n/en'
import type { Role } from '@/lib/roles'

export type NavId = Exclude<keyof typeof en.nav, 'groups' | 'agents' | 'more' | 'moreHint'>

export interface NavItem {
  id: NavId
  to: string
  label: string
  icon: string
  main: boolean
  phase?: number
  blurb?: string
  minRole?: Role
}

const item = (main: boolean) => (id: NavId, to: string, icon: string, minRole?: Role): NavItem =>
  ({ id, to, label: en.nav[id], icon, main, ...(minRole ? { minRole } : {}) })
const main = item(true)
const more = item(false)

export const NAV: NavItem[] = [
  main('today', '/today', 'home'),
  main('fleet', '/fleet', 'monitor'),
  main('catalog', '/catalog', 'grid'),
  main('orders', '/orders', 'columns'),
  main('inventory', '/filament', 'disc'),
  main('settings', '/settings', 'sliders'),
  more('finance', '/finance', 'bars', 'operator'),
  more('store', '/store', 'cart', 'operator'),
  more('social', '/social', 'activity'),
  more('pricing', '/pricing', 'calc', 'operator'),
  more('niches', '/niches', 'tag', 'owner'),
  more('scorecard', '/scorecard', 'activity', 'operator'),
  more('schedule', '/schedule', 'clock'),
  more('live', '/live', 'live'),
  more('system', '/system', 'gear', 'operator'),
  more('integrations', '/integrations', 'external', 'owner'),
  more('users', '/users', 'users', 'owner'),
]

/** Is this path one of the screens under "More" (the sidebar opens More when you are on one)? */
export const inMore = (path: string): boolean =>
  NAV.some((n) => !n.main && (path === n.to || path.startsWith(`${n.to}/`)))
