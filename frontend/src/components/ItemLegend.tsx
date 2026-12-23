import { itemColor, itemFamily } from '../lib/items'

export function ItemLegend({ items }: { items: string[] }) {
  const families = [...new Set(items.map(itemFamily))].sort()
  return families.map((family) => (
    <span key={family} className="flex flex-wrap items-center gap-1">
      <span className="mr-1 text-ink-3">{family}</span>
      {items
        .filter((item) => itemFamily(item) === family)
        .map((item) => {
          const swatch = itemColor(item)
          return (
            <span key={item} className="inline-flex h-5 items-center rounded-md border px-1.5 font-mono" style={{ background: swatch.background, borderColor: swatch.border, color: swatch.text }}>
              {item.replace(/^TV\d{2}_/, '')}
            </span>
          )
        })}
    </span>
  ))
}
