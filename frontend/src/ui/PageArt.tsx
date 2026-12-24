import './PageArt.css'

/**
 * Drawings for the pages about the house as a whole. Like ui/DeviceArt they follow the real thing
 * and are decorative: the words under each picture always say the same.
 */
/** The computer, the shield its traffic goes through, and the world beyond. */
export function VpnArt({ state }: { state: 'on' | 'off' | 'silent' | 'exposed' }) {
  return (
    <svg className={`page-art vpn-art is-${state}`} viewBox="0 0 420 200" aria-hidden="true">
      <ellipse className="art-ground" cx="70" cy="168" rx="62" ry="8" /><ellipse className="art-ground" cx="352" cy="172" rx="52" ry="8" />
      <rect className="router-side" x="14" y="56" width="112" height="76" rx="8" /><rect className="vpn-screen" x="22" y="64" width="96" height="60" rx="3" /><path className="router-side" d="M60 132h20l5 26H55zM42 156h56v7H42z" />
      <path className="vpn-arrow" d="M70 78v24m-11-10 11 11 11-11M52 112h36" />
      <path className="vpn-line" d="M130 96h166" />
      <path className="vpn-shield" d="M212 32c18 12 34 16 50 16 0 54-14 88-50 108-36-20-50-54-50-108 16 0 32-4 50-16z" /><path className="vpn-shield-edge" d="M212 44c14 9 27 12 40 13-2 44-14 70-40 87z" />
      {state === 'on' ? <path className="vpn-mark" d="m192 94 15 16 27-31" /> : state === 'silent' ? <path className="vpn-mark" d="M202 82c0-14 22-14 22 0 0 9-12 9-12 20M212 118v1" /> : <path className="vpn-mark" d="m198 80 28 30m0-30-28 30" />}
      <circle className="vpn-sea" cx="352" cy="96" r="54" /><path className="vpn-land" d="M318 62c12-14 26-18 38-14 4 10-8 12-6 20s-10 8-8 18-12 14-16 4-10-14-8-28zM362 92c12-8 30-4 38 6-2 22-14 36-28 44-8-8-2-18-8-26s-10-16-2-24zM384 58c6 4 12 12 15 20-8 2-16-2-18-8s0-8 3-12z" /><path className="art-shine" d="M314 82c3-12 9-20 18-26" />
    </svg>
  )
}

/** A shield with the share it turned away drawn round it. */
export function ShieldArt({ on, percent }: { on: boolean; percent: number | null }) {
  return (
    <svg className={`page-art shield-art${on ? ' is-on' : ''}`} viewBox="0 0 320 320" aria-hidden="true">
      <circle className="shield-track" cx="160" cy="156" r="132" />
      {on && percent !== null && percent > 0 && <circle className="shield-share" cx="160" cy="156" r="132" pathLength="100" strokeDasharray={`${Math.min(100, percent)} 100`} transform="rotate(-90 160 156)" />}
      <path className="shield-body" d="M160 52c28 18 52 25 80 26 0 80-22 132-80 164-58-32-80-84-80-164 28-1 52-8 80-26z" /><path className="shield-half" d="M160 52c28 18 52 25 80 26 0 80-22 132-80 164z" /><path className="shield-edge" d="M160 72c22 13 42 19 63 21-2 64-19 104-63 130-44-26-61-66-63-130 21-2 41-8 63-21z" />
      {on ? <path className="shield-mark" d="m128 150 24 26 44-52" /> : <path className="shield-mark" d="m136 126 48 50m0-50-48 50" />}
    </svg>
  )
}

/** The electricity meter on the outside wall. */
export function MeterArt({ reading }: { reading: string }) {
  return (
    <svg className="page-art meter-art" viewBox="0 0 300 330" aria-hidden="true">
      <path className="meter-pipe" d="M138 0h24v50h-24zM138 280h24v50h-24z" /><rect className="meter-box" x="42" y="40" width="216" height="248" rx="18" /><path className="meter-screw" d="M60 58h.1M240 58h.1M60 270h.1M240 270h.1" />
      <circle className="meter-ring" cx="150" cy="164" r="98" /><circle className="meter-face" cx="150" cy="164" r="86" />
      <rect className="meter-lcd" x="86" y="112" width="128" height="48" rx="5" /><text className="meter-digits" x="150" y="146" textAnchor="middle">{reading}</text><text className="meter-unit" x="150" y="178" textAnchor="middle">kWh</text>
      <rect className="meter-slot" x="92" y="190" width="116" height="16" rx="8" /><path className="meter-disc" d="M94 198h112" />
      <path className="meter-bolt" d="m153 214-14 19h10l-4 15 16-20h-10z" /><path className="art-shine" d="M82 128c10-22 26-36 46-41" />
    </svg>
  )
}

/** The fridge, open when it is really open. */
export function FridgeArt({ open }: { open: boolean }) {
  return (
    <svg className={`page-art fridge-art${open ? ' is-open' : ''}`} viewBox="0 0 320 340" aria-hidden="true">
      <ellipse className="art-ground" cx="160" cy="322" rx="132" ry="13" /><rect className="fridge-body" x="62" y="14" width="196" height="304" rx="12" />
      {open ? <>
        <rect className="fridge-inside" x="72" y="24" width="176" height="180" rx="4" /><path className="fridge-shelf" d="M72 82h176M72 142h176" />
        <path fill="#e9eef0" d="M86 46h16v36H86z" /><path fill="#4a9ee8" d="M86 58h16v10H86z" /><path fill="#d9553f" d="M110 54h12v28h-12z" /><path fill="#e8b64c" d="M132 62h34v20h-34z" /><path fill="#7a4d2b" d="M184 42h10v40h-10z" /><path fill="#4c8a4a" d="M200 48h12v34h-12zM86 120c0-14 34-14 34 0v22H86z" /><path fill="#c9d3d6" d="M132 118h40v24h-40z" /><circle fill="#e36f3c" cx="194" cy="131" r="11" /><circle fill="#e36f3c" cx="216" cy="131" r="11" /><circle fill="#d9443c" cx="205" cy="117" r="10" /><path fill="#8fc06a" d="M84 170h70v28H84z" /><path fill="#d98b5a" d="M166 170h70v28h-70z" />
        <path className="fridge-door" d="M72 22 22 42v176l50-14zM248 22l50 20v176l-50-14z" /><path className="fridge-handle" d="M30 100v64M290 100v64" />
      </> : <><path className="fridge-door" d="M68 20h90v186H68zM162 20h90v186h-90z" /><path className="fridge-handle" d="M150 78v80M170 78v80" /><rect className="fridge-dispenser" x="86" y="86" width="42" height="62" rx="5" /><rect className="fridge-display" x="92" y="92" width="30" height="9" rx="2" /></>}
      <path className="fridge-door" d="M68 212h184v98H68z" /><path className="fridge-handle" d="M104 228h112" />
    </svg>
  )
}

/** One cell, filled to the lowest level in the house. */
export function BatteryArt({ percent }: { percent: number | null }) {
  const level = Math.max(0, Math.min(100, percent ?? 0))
  const tall = level * 2.16
  return (
    <svg className={`page-art battery-art is-${percent === null ? 'unknown' : level <= 15 ? 'low' : level <= 30 ? 'warn' : 'good'}`} viewBox="0 0 240 330" aria-hidden="true">
      <ellipse className="art-ground" cx="120" cy="306" rx="84" ry="12" /><rect className="battery-cap" x="90" y="14" width="60" height="26" rx="7" /><rect className="battery-shell" x="48" y="34" width="144" height="268" rx="22" /><rect className="battery-well" x="62" y="56" width="116" height="232" rx="12" />
      <rect className="battery-fill" x="70" y={280 - tall} width="100" height={Math.max(4, tall)} rx="6" /><path className="battery-tick" d="M150 118h20M150 172h20M150 226h20" /><path className="art-shine" d="M76 78v120" />
    </svg>
  )
}

/** The air purifier, with its filter filled to what is left of it. */
export function PurifierArt({ running, filter }: { running: boolean; filter: number | null }) {
  const left = Math.max(0, Math.min(100, filter ?? 0))
  return (
    <svg className={`page-art purifier-art${running ? ' is-running' : ''}${filter !== null && left <= 10 ? ' is-spent' : ''}`} viewBox="0 0 240 350" aria-hidden="true">
      <ellipse className="art-ground" cx="120" cy="330" rx="86" ry="12" />
      <path className="purifier-loop" fillRule="evenodd" d="M120 8c40 0 62 26 62 66v98c0 24-22 34-62 34s-62-10-62-34V74c0-40 22-66 62-66zm0 18c-30 0-44 18-44 48v94c0 14 14 20 44 20s44-6 44-20V74c0-30-14-48-44-48z" /><path className="purifier-slot" d="M67 78c0-36 18-60 53-60M173 78c0-36-18-60-53-60" />
      <g className="purifier-air"><path d="M96 84c12-8 24 8 36 0s12-4 14-4" /><path d="M94 116c12-8 24 8 36 0s14-4 18-4" /><path d="M96 148c12-8 24 8 36 0s12-4 14-4" /></g>
      <path className="purifier-base" d="M72 206h96l8 100c0 14-24 22-56 22s-56-8-56-22z" /><path className="purifier-well" d="M78 222h84l5 74c0 8-20 14-47 14s-47-6-47-14z" />
      <clipPath id="purifier-left"><rect x="60" y={310 - left * .88} width="120" height={left * .88 + 2} /></clipPath><path className="purifier-filter" clipPath="url(#purifier-left)" d="M78 222h84l5 74c0 8-20 14-47 14s-47-6-47-14z" /><path className="purifier-pleat" d="M88 224v80M100 224v84M112 224v86M124 224v86M136 224v85M148 224v82" />
    </svg>
  )
}

/** Three frames on a wall, waiting for photographs. */
export function FramesArt() {
  return (
    <svg className="page-art frames-art" viewBox="0 0 420 210" aria-hidden="true">
      <g className="frames-hang"><path d="M94 28 72 48M94 28l22 20M214 12l-30 24M214 12l30 24M338 34l-22 18M338 34l22 18" /></g>
      <rect className="frames-wood" x="34" y="48" width="120" height="96" rx="4" /><rect className="frames-wood" x="168" y="36" width="92" height="150" rx="4" /><rect className="frames-wood" x="276" y="52" width="124" height="104" rx="4" />
      <path fill="#8cc4e0" d="M44 58h100v76H44z" /><circle fill="#ffd98a" cx="122" cy="78" r="10" /><path fill="#5c8a5e" d="m44 134 32-42 22 26 14-14 32 30z" />
      <path fill="#e9d9c0" d="M178 46h72v130h-72z" /><path fill="#b0704a" d="M200 128h28l-4 40h-20z" /><path fill="#4c7a4c" d="M214 128c-4-30-16-42-26-42 0 22 10 38 26 42zM214 128c0-34 14-50 28-54 0 28-10 48-28 54zM214 128c-8-32-4-52 2-64 10 20 8 46-2 64z" />
      <path fill="#2e4a6a" d="M286 62h104v84H286z" /><path fill="#f3e2b0" d="M356 74a14 14 0 1 0 10 24 12 12 0 0 1-10-24z" /><path fill="#1d3048" d="M286 146v-22c18-12 36-10 52 0s34 8 52-4v26z" />
    </svg>
  )
}
