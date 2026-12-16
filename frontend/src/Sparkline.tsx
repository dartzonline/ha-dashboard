import { useEffect, useRef, useState } from 'react'

export interface SparkPoint {
  time: number
  value: number
}

interface SparklineProps {
  points: SparkPoint[]
  height?: number
}

/** Inline 24-hour trend: 2px line in the first series colour, ~10% area wash, end-dot ringed in the
 *  solid surface colour (the tile itself is translucent, so a translucent ring would show the line
 *  through it). Decorative — the tile text carries the value. */
export function Sparkline({ points, height: fallbackHeight = 34 }: SparklineProps) {
  const containerRef = useRef<HTMLDivElement>(null)
  const [size, setSize] = useState({ width: 0, height: 0 })

  useEffect(() => {
    const node = containerRef.current
    if (!node) return
    const observer = new ResizeObserver((entries) => {
      const box = entries[0]?.contentRect
      setSize({ width: Math.round(box?.width ?? 0), height: Math.round(box?.height ?? 0) })
    })
    observer.observe(node)
    return () => observer.disconnect()
  }, [])

  // Tiles stretch to fill the wall layout, so the trend takes whatever height the tile gives it.
  const width = size.width
  const height = size.height > 16 ? size.height : fallbackHeight
  const drawable = width > 24 && points.length > 1
  let linePath = ''
  let areaPath = ''
  let endX = 0
  let endY = 0

  if (drawable) {
    const padY = 5
    const dotSpace = 7
    const values = points.map((point) => point.value)
    const minValue = Math.min(...values)
    const maxValue = Math.max(...values)
    const spread = maxValue - minValue
    const firstTime = points[0].time
    const lastTime = points[points.length - 1].time
    const timeSpan = Math.max(1, lastTime - firstTime)
    const plotWidth = width - dotSpace
    const coords = points.map((point) => {
      const x = ((point.time - firstTime) / timeSpan) * plotWidth
      const y = spread === 0
        ? height / 2
        : padY + (1 - (point.value - minValue) / spread) * (height - padY * 2)
      return [x, y] as const
    })
    linePath = coords.map(([x, y], index) => `${index === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`).join(' ')
    areaPath = `${linePath} L${coords[coords.length - 1][0].toFixed(1)},${height} L${coords[0][0].toFixed(1)},${height} Z`
    ;[endX, endY] = coords[coords.length - 1]
  }

  return (
    <div ref={containerRef} className="tile-spark" aria-hidden="true">
      {drawable && (
        <svg width={width} height={height}>
          <path d={areaPath} fill="var(--spark, var(--chart-1))" fillOpacity=".12" />
          <path d={linePath} fill="none" stroke="var(--spark, var(--chart-1))" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
          <circle cx={endX} cy={endY} r="4" fill="var(--spark, var(--chart-1))" stroke="var(--surface-solid)" strokeWidth="2" />
        </svg>
      )}
    </div>
  )
}
