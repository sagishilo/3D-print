// The farm's filament colour names: exactly the names src/printfarm/filament.py gives the colours a printer reports
// (tests/test_filament_sync.py keeps the two lists equal). A job only goes to a printer loaded with its colour, so
// every colour a printer can report must be one a product or an order can have.
export const FILAMENT_COLORS = [
  'black', 'white', 'grey', 'red', 'orange', 'brown', 'yellow', 'gold', 'green', 'cyan', 'blue', 'purple', 'pink', 'clear',
] as const
