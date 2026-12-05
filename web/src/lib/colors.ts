// The farm's filament colour names: exactly the names src/printfarm/filament.py gives the colours a printer reports
// (tests/test_filament_sync.py keeps the two lists equal). A job only goes to a printer loaded with its colour, so
// every colour a printer can report must be one a product or an order can have.
export const FILAMENT_COLORS = [
  'black', 'white', 'grey', 'red', 'orange', 'brown', 'yellow', 'gold', 'green', 'cyan', 'blue', 'purple', 'pink', 'clear',
] as const

/** A swatch for each colour name (Home, Settings: what is loaded on a printer). */
export const SWATCH: Record<string, string> = {
  black: '#232323', white: '#f4f4f4', grey: '#9a9a9a', red: '#d63a3a', orange: '#f08a24', brown: '#8b5a2b',
  yellow: '#f2cd1f', gold: '#c9a227', green: '#2e9e44', cyan: '#19b5c9', blue: '#1f6fd6', purple: '#7b3fbf',
  pink: '#ef6aa8', clear: 'transparent',
}

/** "PLA black" → { material: 'PLA', color: 'black' } (the colour is the last word the farm knows, if any). */
export function splitFilament(s: string): { material: string; color: string } {
  const words = s.trim().split(/\s+/)
  const last = words[words.length - 1]?.toLowerCase() ?? ''
  if (words.length > 1 && last in SWATCH) return { material: words.slice(0, -1).join(' '), color: last }
  return { material: s.trim(), color: '' }
}
