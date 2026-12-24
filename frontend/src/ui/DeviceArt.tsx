import './DeviceArt.css'

/**
 * Drawn stand-ins for a household's own pictures. They move with the real thing: a door that is open
 * is drawn open, a lit window is lit. Decorative: the words beside them always say the same.
 */
export interface HouseArtProps {
  garage?: 'open' | 'closed'
  door?: 'open' | 'closed' | 'unsure'
  /** Lamplight in the windows. */
  windows?: 'lit' | 'warm' | 'cool' | 'dark'
  /** The lantern beside the front door. */
  porch?: boolean
  /** The lamps in the garden wall and planters. */
  yard?: boolean
  festive?: boolean
  /** Windows lit one by one, for lights that are known by room; `windows` lights them all. */
  lit?: readonly HouseWindow[]
  /** Lamplight showing under the garage door, and the lamps either side of it. */
  garageLight?: boolean
  driveway?: boolean
  /** The sun or moon over the roof. */
  sky?: 'day' | 'night'
}
export type HouseWindow = 'upstairs' | 'downstairs' | 'entry' | 'wing'

/** Where fairy lights hang along the two gables, and in the tree by the path. */
const EAVES = [[52, 134], [69, 117], [86, 101], [103, 85], [120, 68], [137, 53], [154, 68], [171, 85], [188, 101], [222, 146], [234, 124], [246, 102], [258, 80], [269, 60], [280, 42], [291, 60], [302, 80], [314, 102], [326, 124], [338, 146], [382, 128], [408, 109], [435, 91], [462, 113], [488, 135]]
const TREE_LIGHTS = [[212, 274], [201, 288], [220, 291], [209, 302], [194, 306], [228, 308], [214, 318], [200, 322]]
const BULBS = ['#ff5a4f', '#ffd166', '#4cc38a', '#4aa8ff', '#e07be0']
/** Darker and rust-coloured blocks among the pale stone, as [x, y, width, shade]. */
const STONES: [number, number, number, string][] = [
  [262, 78, 22, 'rust'], [284, 92, 18, 'sand'], [246, 106, 20, 'rust'], [296, 106, 24, 'rust'], [300, 120, 18, 'sand'], [236, 134, 26, 'sand'],
  [222, 162, 22, 'sand'], [258, 162, 34, 'rust'], [306, 176, 24, 'sand'], [220, 190, 20, 'sand'], [218, 232, 18, 'rust'], [320, 260, 22, 'rust'], [218, 274, 20, 'sand'], [318, 288, 24, 'sand'],
]
const YARD_LAMPS = [[52, 331], [112, 331], [168, 331], [212, 353], [352, 331]]

/** The front of the house: brick gable and porch, stone entry, garage on the right. */
export function HouseArt({ garage = 'closed', door = 'closed', windows = 'dark', porch = false, yard = false, festive = false, lit = [], garageLight = false, driveway = false, sky }: HouseArtProps) {
  const glass = (window: HouseWindow) => `art-glass${lit.includes(window) ? ' is-lit' : ''}`
  return (
    <svg className={`device-art house-art windows-${windows}`} viewBox={sky ? '16 -14 500 396' : '16 26 500 356'} aria-hidden="true">
      <defs>
        <pattern id="house-brick" width="16" height="10" patternUnits="userSpaceOnUse">
          <rect width="16" height="10" className="house-mortar" />
          <rect x=".6" y=".6" width="14.800" height="3.900" className="house-brick-a" /><rect x="-7.400" y="5.600" width="14.800" height="3.900" className="house-brick-b" /><rect x="8.600" y="5.600" width="14.800" height="3.900" className="house-brick-c" />
        </pattern>
        <pattern id="house-stone" width="44" height="28" patternUnits="userSpaceOnUse">
          <rect width="44" height="28" className="house-joint" />
          <rect x=".6" y=".6" width="24.800" height="12.800" className="house-stone-a" /><rect x="26.600" y=".6" width="16.800" height="12.800" className="house-stone-b" />
          <rect x=".6" y="14.600" width="14.800" height="12.800" className="house-stone-b" /><rect x="16.600" y="14.600" width="26.800" height="12.800" className="house-stone-a" />
        </pattern>
        <clipPath id="house-entry"><path d="M218 320V152l62-108 62 108v168z" /></clipPath>
      </defs>
      {sky === 'night' && <path className="house-moon" d="M452 2a24 24 0 1 0 16 42 20 20 0 0 1-16-42z" />}
      {sky === 'day' && <circle className="house-sun" cx="450" cy="24" r="22" />}
      <ellipse className="house-lawn" cx="266" cy="346" rx="246" ry="32" />

      {/* Main roof, behind the gables */}
      <path className="house-roof" d="M176 142 232 82h196l84 74z" />
      {/* Right wing: render above, brick and the garage below */}
      <path className="house-render" d="M340 160 435 92l68 62v62H340z" />
      <path className="house-trim-line" d="M344 156 435 88l78 66" />
      <rect className="house-dark" x="413" y="142" width="44" height="52" rx="2" /><rect className={glass('wing')} x="418" y="147" width="34" height="42" /><path className="house-muntin" d="M435 147v42M418 168h34" />
      <path className="house-roof" d="M336 224 346 202h158l10 22z" />
      <rect fill="url(#house-brick)" x="340" y="224" width="164" height="96" />
      <rect className="house-trim" x="360" y="242" width="130" height="78" />
      <rect className={`art-garage-inside${garage === 'open' ? ' is-open' : ''}`} x="366" y="248" width="118" height="72" />
      {garage === 'open'
        ? <rect className="house-garage" x="366" y="248" width="118" height="12" />
        : <><rect className="house-garage" x="366" y="248" width="118" height="72" /><path className="house-garage-line" d="M366 266h118M366 284h118M366 302h118" /></>}

      {garageLight && garage === 'closed' && <><path className="house-garage-glow" d="M366 318h118" /><ellipse className="house-lamp-pool" cx="425" cy="327" rx="66" ry="9" /></>}
      {[350, 497].map((x) => <path key={x} className={`house-lantern${driveway ? ' is-lit' : ''}`} d={`M${x - 4} 252h8l-2 13h-4z`} />)}

      {/* Brick gable with the porch */}
      <path fill="url(#house-brick)" d="M60 320V132l77-74 78 74v188z" />
      <path className="house-trim-line" d="M46 140 137 52l92 88" />
      <path className="house-dark" d="M108 206v-70c8-14 50-14 58 0v70z" /><path className={glass('upstairs')} d="M115 199v-59c8-10 36-10 44 0v59z" /><path className="house-muntin" d="M115 168h44" />
      <path className="house-metal" d="M36 224 58 204h164v20z" /><path className="house-metal-line" d="M78 204 64 224M102 204l-10 20M126 204l-6 20M150 204l-3 20M174 204v20M198 204l3 20" />
      <rect className="house-dark" x="48" y="224" width="174" height="10" /><rect className="house-dark" x="194" y="234" width="12" height="74" /><rect className="house-dark" x="50" y="234" width="10" height="74" />
      <rect className="house-dark" x="84" y="242" width="94" height="62" rx="1" /><rect className={glass('downstairs')} x="91" y="249" width="80" height="48" /><path className="house-muntin is-wide" d="M131 249v48" /><path className="house-muntin" d="M91 275h80" />
      <rect className="house-step" x="44" y="306" width="180" height="16" />

      {/* Stone entry */}
      <g clipPath="url(#house-entry)">
        <rect fill="url(#house-stone)" x="214" y="40" width="132" height="284" />
        {STONES.map(([x, y, width, shade]) => <rect key={`${x}-${y}`} className={`house-stone-${shade}`} x={x} y={y + 1} width={width} height="12" />)}
      </g>
      <path className="house-trim-line" d="M208 166 280 40l72 126" />
      <path className="house-dark" d="M266 152v-36c4-8 24-8 28 0v36z" /><path className={glass('entry')} d="M270 148v-31c4-5 16-5 20 0v31z" /><path className="house-muntin" d="M280 113v35M270 131h20" />
      <rect fill="url(#house-brick)" x="246" y="212" width="68" height="106" /><rect className="house-shade" x="246" y="212" width="68" height="106" />
      <rect className="house-dark" x="238" y="203" width="84" height="10" />
      <rect className="house-trim" x="256" y="231" width="48" height="87" />
      {door === 'open'
        ? <><rect className="art-doorway" x="260" y="235" width="40" height="83" /><path className="house-door is-ajar" d="M260 235 241 241v83l19-6z" /></>
        : <><rect className="house-door" x="260" y="235" width="40" height="83" /><path className="house-door-line" d="M266 268v-22c6-6 22-6 28 0v22zM266 275h28v35h-28z" /><circle className="house-handle" cx="295" cy="279" r="1.800" /></>}
      {door === 'unsure' && <rect className="art-unsure" x="251" y="226" width="58" height="95" rx="5" />}
      <path className={`house-lantern${porch ? ' is-lit' : ''}`} d="M324 244h10l-2 16h-6zM325 241l4-6 4 6z" />
      <rect className="house-step" x="240" y="318" width="82" height="6" /><rect className="house-step" x="234" y="324" width="94" height="6" />

      {/* Garden wall, stepping stones and the tree by the path */}
      <rect fill="url(#house-stone)" x="28" y="324" width="196" height="16" /><rect fill="url(#house-stone)" x="332" y="324" width="42" height="16" />
      <path className="house-cap" d="M26 321h200v4H26zM330 321h46v4h-46z" />
      <g className="house-bush"><circle cx="76" cy="311" r="11" /><circle cx="90" cy="314" r="9" /><circle cx="152" cy="313" r="10" /><circle cx="50" cy="304" r="13" /><circle cx="44" cy="290" r="9" /></g>
      <path className="house-gravel" d="M246 331h76l44 46h-96z" />
      <path className="house-paver" d="m256 334 56 0 6 7-59 0zM261 345l61 0 8 9-65 0zM267 358l67 0 10 12-72 0z" />
      <path className="house-trunk" d="M212 348v-36" />
      <path className="house-tree" d="M212 266c10 6 14 16 12 24 12 4 16 16 10 26-6 12-38 12-46 0-6-10 0-22 11-26-2-9 3-19 13-24z" />
      <rect fill="url(#house-stone)" x="186" y="346" width="52" height="17" /><rect className="house-cap" x="183" y="343" width="58" height="4" />
      {yard && YARD_LAMPS.map(([x, y]) => <g key={x}><ellipse className="house-lamp-pool" cx={x} cy={y + 9} rx="22" ry="8" /><rect className="house-lamp" x={x - 7} y={y - 2} width="14" height="4" rx="2" /></g>)}

      {festive && (
        <g className="art-bulbs">
          {EAVES.map(([x, y], index) => <circle key={`${x}-${y}`} cx={x} cy={y + 5} r="4" fill={BULBS[index % BULBS.length]} />)}
          {TREE_LIGHTS.map(([x, y], index) => <circle key={`${x}-${y}`} cx={x} cy={y} r="3" fill={BULBS[(index + 2) % BULBS.length]} />)}
        </g>
      )}
    </svg>
  )
}

export type MachineState = 'running' | 'waiting' | 'idle'

function Machine({ x, state, washer }: { x: number; state: MachineState; washer: boolean }) {
  return (
    <g className={`art-machine is-${state}`} transform={`translate(${x} 0)`}>
      <rect className="art-wall" x="0" y="20" width="170" height="216" rx="14" />
      <path className="art-line" d="M0 66h170" />
      {washer ? <rect className="art-wall-dark" x="16" y="34" width="44" height="19" rx="4" /> : <circle className="art-wall-dark" cx="30" cy="43" r="10" />}
      <rect className="art-screen" x="104" y="34" width="50" height="19" rx="5" />
      <circle className="art-ring" cx="85" cy="150" r="64" />
      <circle className="art-drum" cx="85" cy="150" r="50" />
      <g className="art-tumble">
        <path className="art-cloth-1" d="M56 158c8-20 26-22 36-10s24 6 30 14-8 24-32 24-40-12-34-28z" />
        <path className="art-cloth-2" d="M66 134c10-14 30-16 38-4s-4 18-16 16-28 2-22-12z" />
      </g>
      {washer && state === 'running' && <path className="art-water" d="M38 166q12-10 24 0t24 0 24 0 22 0a50 50 0 0 1-94 0z" />}
      <path className="art-shine" d="M52 124a44 44 0 0 1 28-20" />
    </g>
  )
}

export function LaundryArt({ washer, dryer }: { washer: MachineState; dryer: MachineState }) {
  return (
    <svg className="device-art" viewBox="0 0 380 260" aria-hidden="true">
      <ellipse className="art-ground" cx="190" cy="240" rx="184" ry="14" />
      <Machine x={14} state={washer} washer /><Machine x={196} state={dryer} washer={false} />
    </svg>
  )
}

export function VacuumArt({ cleaning, docked }: { cleaning: boolean; docked: boolean }) {
  return (
    <svg className={`device-art vacuum-art${cleaning ? ' is-cleaning' : ''}`} viewBox="0 0 460 280" aria-hidden="true">
      <ellipse className="art-ground" cx="230" cy="248" rx="220" ry="18" />
      <rect className="art-wall-dark" x="262" y="26" width="164" height="216" rx="20" />
      <rect className="art-wall" x="274" y="38" width="66" height="96" rx="10" /><rect className="art-wall" x="348" y="38" width="66" height="96" rx="10" />
      <rect className="art-water" x="280" y="78" width="54" height="50" rx="6" />
      <path className="art-hollow" d="M274 150h140v84H274z" /><rect className="art-led" x="326" y="138" width="36" height="4" rx="2" />
      {cleaning && <path className="art-trail" d="M22 238h70M10 222h58" />}
      <g transform={docked ? 'translate(74 0)' : undefined}>
        <path className="art-wall" d="M62 206v22c0 16 46 26 104 26s104-10 104-26v-22z" />
        <ellipse className="art-roof-dark" cx="166" cy="206" rx="104" ry="32" />
        <ellipse className="art-lid" cx="166" cy="203" rx="92" ry="26" />
        <path className="art-wall-dark" d="M132 190v9c0 6 15 10 34 10s34-4 34-10v-9z" /><ellipse className="art-wall" cx="166" cy="190" rx="34" ry="10" />
        <rect className="art-led" x="148" y="228" width="36" height="4" rx="2" />
      </g>
    </svg>
  )
}

/** The Hatch, with its shell in the colour the lamp really is. */
export function HatchArt({ glow }: { glow: string | null }) {
  return (
    <svg className={`device-art hatch-art${glow ? ' is-lit' : ''}`} viewBox="0 0 200 230" style={glow ? { ['--hatch-glow' as string]: glow } : undefined} aria-hidden="true">
      <ellipse className="art-ground" cx="100" cy="214" rx="84" ry="11" />
      <defs><radialGradient id="hatch-lamp" cx=".5" cy=".55" r=".62"><stop offset="0" className="hatch-lamp-core" /><stop offset="1" className="hatch-lamp-edge" /></radialGradient></defs>
      <path className="art-shell" d="M100 26c52 0 80 34 80 92 0 60-22 92-80 92s-80-32-80-92c0-58 28-92 80-92z" />
      <path className="art-wall" d="M21.500 136h157c-5 50-28 74-78.500 74s-73.500-24-78.500-74z" />
      <path className="art-shine" d="M42 104c4-26 16-42 36-49" />
      {[64, 82, 100, 118, 136].flatMap((x) => [156, 170, 184].map((y) => <circle key={`${x}-${y}`} className="art-hole" cx={x} cy={y} r="2.600" />))}
    </svg>
  )
}

/** One wheeled bin per kind that goes out. */
export function BinArt({ kinds }: { kinds: readonly ('trash' | 'recycling')[] }) {
  return (
    <svg className="bin-art" viewBox={`0 0 ${Math.max(1, kinds.length) * 34} 40`} aria-hidden="true">
      {kinds.map((kind, index) => (
        <g key={kind} className={`is-${kind}`} transform={`translate(${index * 34} 0)`}>
          <circle className="bin-wheel" cx="10" cy="36" r="3" /><circle className="bin-wheel" cx="24" cy="36" r="3" />
          <path d="M5 11h24l-2.500 24h-19z" /><rect x="2" y="6" width="30" height="5" rx="2" /><rect x="12" y="2" width="10" height="5" rx="2" />
          <path className="bin-rib" d="M12 16v14M17 16v14M22 16v14" />
        </g>
      ))}
    </svg>
  )
}
