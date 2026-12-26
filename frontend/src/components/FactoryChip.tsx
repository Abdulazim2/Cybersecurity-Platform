import { Factory } from 'lucide-react'

type FactoryChipProps = {
  name: string
  // Shown on hover: tells apart factories that share a name.
  id?: number | null
}

export default function FactoryChip({ name, id }: FactoryChipProps) {
  return (
    <span
      className="inline-flex max-w-[220px] items-center gap-1 rounded-md bg-[#EAF0F4] px-2 py-0.5 align-middle text-[11px] font-semibold text-[#315E79]"
      title={id ? `${name} (factory #${id})` : name}
    >
      <Factory size={11} className="shrink-0" aria-hidden="true" />
      <span className="truncate">{name}</span>
    </span>
  )
}
