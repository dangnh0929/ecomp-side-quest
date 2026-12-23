import { dayRange, addDays, weekday } from '../lib/dates'

const MONTH = new Intl.DateTimeFormat('en-US', { month: 'short', timeZone: 'UTC' })

export function Horizon({ firstDay, horizonDays, currentDay, lateArrivals, disabled, onPick }: {
  firstDay: string
  horizonDays: number
  currentDay: string
  lateArrivals: Map<string, string[]>
  disabled: boolean
  onPick: (day: string) => void
}) {
  const days = dayRange(firstDay, addDays(firstDay, horizonDays - 1))
  const today = days.indexOf(currentDay)
  const columns = { gridTemplateColumns: `repeat(${days.length}, minmax(0, 1fr))` }

  return (
    <div aria-label="Planning horizon" role="group">
      <div className="mb-1 flex items-center justify-between text-xs leading-4 text-ink-3">
        <span>{days.length}-day horizon</span>
        <span className="flex items-center gap-4">
          <span className="flex items-center gap-1.5">
            <span className="h-3 w-0.5 rounded-full bg-accent" />
            Current day
          </span>
          <span className="flex items-center gap-1.5">
            <span className="size-1.5 rounded-full bg-bad" />
            Late PO arrives
          </span>
        </span>
      </div>
      <div className="relative">
        <div className="absolute inset-x-0 bottom-0 h-1 rounded-full bg-raised" />
        <div className="absolute bottom-0 left-0 h-1 rounded-full bg-ink/15" style={{ width: `${((today + 0.5) / days.length) * 100}%` }} />
        <div className="relative grid h-11" style={columns}>
          {days.map((day) => {
            const isToday = day === currentDay
            const late = lateArrivals.get(day)
            const monday = weekday(day) === 'Mon'
            return (
              <button
                key={day}
                type="button"
                disabled={disabled || isToday}
                onClick={() => onPick(day)}
                aria-label={`Go to ${day}`}
                aria-current={isToday ? 'date' : undefined}
                title={`${weekday(day)} ${day}${late ? `: ${late.join(', ')} arrive late` : ''}`}
                className="group relative flex h-full cursor-pointer flex-col items-center justify-end pb-1 disabled:cursor-default"
              >
                {late && <span className="absolute top-1 size-1.5 rounded-full bg-bad" />}
                <span
                  className={`rounded-full transition-colors duration-150 ${
                    isToday ? 'h-8 w-0.5 bg-accent' : `w-px ${monday ? 'h-4 bg-ink-3' : 'h-2.5 bg-ink-3/45'} group-hover:bg-ink group-disabled:group-hover:bg-ink-3/45`
                  }`}
                />
              </button>
            )
          })}
        </div>
      </div>
      <div className="mt-2 grid h-4 text-xs leading-4 text-ink-3" style={columns}>
        {days.map((day, i) =>
          i === 0 || day.endsWith('-01') ? (
            <span key={day} className={`font-mono whitespace-nowrap ${days.length - i < 14 ? 'hidden sm:block' : ''}`} style={{ gridColumnStart: i + 1 }}>
              {MONTH.format(Date.parse(`${day}T00:00:00Z`))} {day.slice(0, 4)}
            </span>
          ) : null,
        )}
      </div>
    </div>
  )
}
