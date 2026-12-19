const BUTTON = 'inline-flex h-9 items-center justify-center gap-2 rounded-lg px-4 text-sm font-medium transition-[background-color,border-color,transform] duration-150 ease-out active:scale-[0.98] disabled:pointer-events-none disabled:opacity-50'

export const PRIMARY = `${BUTTON} bg-accent text-white shadow-[inset_0_1px_0_rgb(255_255_255/0.14)] hover:bg-accent-hover`

export const SECONDARY = `${BUTTON} border border-line-strong bg-surface text-ink hover:border-ink-3 hover:bg-canvas`

export const INPUT =
  'mt-1.5 block h-9 w-full rounded-lg border border-line-strong bg-surface px-2.5 text-sm transition-colors duration-150 hover:border-ink-3 disabled:opacity-50'
