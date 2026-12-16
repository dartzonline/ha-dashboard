import { useEffect, useMemo, useState } from 'react'
import { Wifi } from 'lucide-react'
import { apiUrl } from './api'
import { qrMatrix, wifiQrPayload } from './qr'
import './GuestWelcome.css'

/** The QR as one path, the same drawing as the Share sheet's: a run of dark modules is one rectangle. */
function qrPath(matrix: boolean[][], quiet: number): string {
  const parts: string[] = []
  matrix.forEach((row, y) => {
    for (let x = 0; x < row.length; x++) {
      if (!row[x]) continue
      let end = x
      while (end + 1 < row.length && row[end + 1]) end++
      parts.push(`M${x + quiet} ${y + quiet}h${end - x + 1}v1h-${end - x + 1}z`)
      x = end
    }
  })
  return parts.join('')
}

interface WifiDetails { ssid: string; password: string; security: 'WPA' | 'WEP' | 'nopass'; hidden: boolean }

/** The Home page's first card in Guest mode: a welcome and the guest Wi-Fi as a QR code. */
export function GuestWelcome() {
  const [wifi, setWifi] = useState<WifiDetails | null | undefined>(undefined)

  useEffect(() => {
    const abort = new AbortController()
    fetch(apiUrl('wifi'), { cache: 'no-store', signal: abort.signal })
      .then((response) => (response.ok ? response.json() : Promise.reject(new Error('Wi-Fi unavailable'))))
      .then((data: { configured: boolean } & Partial<WifiDetails>) => {
        setWifi(data.configured && data.ssid ? { ssid: data.ssid, password: data.password ?? '', security: data.security ?? 'WPA', hidden: Boolean(data.hidden) } : null)
      })
      .catch(() => { if (!abort.signal.aborted) setWifi(null) })
    return () => abort.abort()
  }, [])

  const matrix = useMemo(() => {
    if (!wifi) return null
    try { return qrMatrix(wifiQrPayload(wifi)) } catch { return null }
  }, [wifi])
  const quiet = 4

  return (
    <section className="guest-welcome glass" aria-labelledby="guest-welcome-title">
      <div className="guest-welcome-copy">
        <h2 id="guest-welcome-title">Welcome, make yourself at home</h2>
        <p>Lights, the thermostat and music work as usual. Doors, the garage and Settings ask for the family&apos;s PIN.</p>
        {wifi && (
          <p className="guest-welcome-wifi"><Wifi size={18} aria-hidden="true" /><span>To join the Wi-Fi, point your phone camera at the code. Network: <strong>{wifi.ssid}</strong></span></p>
        )}
        {wifi === null && <p className="guest-welcome-wifi"><Wifi size={18} aria-hidden="true" /><span>Ask the family for the Wi-Fi details.</span></p>}
      </div>
      {matrix && (
        <svg className="guest-welcome-qr" viewBox={`0 0 ${matrix.length + quiet * 2} ${matrix.length + quiet * 2}`} shapeRendering="crispEdges" role="img" aria-label={`QR code to join ${wifi?.ssid}`}>
          <rect width="100%" height="100%" fill="#fff" />
          <path d={qrPath(matrix, quiet)} fill="#000" />
        </svg>
      )}
    </section>
  )
}
