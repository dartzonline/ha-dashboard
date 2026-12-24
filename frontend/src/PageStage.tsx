import { useEffect, useState } from 'react'
import { houseStory, type StageStory } from './houseStage'
import { adguardStory, batteryStory, comfortStory, fridgeStory, lightsStory, purifierStory, type RoomWarmth } from './pageStories'
import type { HAEntity } from './types'
import { readHouse, type SilentDevice } from './useHouseChecks'
import { BinArt, HouseArt } from './ui/DeviceArt'
import { DeviceStage } from './ui/DeviceStage'
import { BatteryArt, FridgeArt, MeterArt, PurifierArt, ShieldArt } from './ui/PageArt'

/** The pages that carry one of these pictures down their left side. */
export type PicturePage = 'lights' | 'scenes' | 'comfort' | 'log' | 'habits' | 'health' | 'maintenance' | 'morning' | 'energy' | 'adguard'

interface PageStageProps {
  page: PicturePage
  entities: Map<string, HAEntity>
  silent: ReadonlyMap<string, SilentDevice>
  lightIds: string[]
  mode?: { label: string; hint: string }
  bins: { kinds: ('trash' | 'recycling')[]; title: string } | null
  /** This month's use on the whole-home meter, and what it comes to. */
  energy: { kwh: number | null; cost: number | null }
}

const Words = ({ story }: { story: StageStory }) => <p className={`stage-story is-${story.light}`}><strong>{story.title}</strong><span>{story.detail}</span></p>

function ComfortStage() {
  const [report, setReport] = useState<{ rooms: RoomWarmth[]; reference: { current: number | null } | null } | null>(null)
  useEffect(() => {
    const abort = new AbortController()
    readHouse<{ rooms: RoomWarmth[]; reference: { current: number | null } | null }>('comfort', abort.signal).then(setReport, () => undefined)
    return () => abort.abort()
  }, [])
  const story = comfortStory(report?.rooms ?? [], report?.reference?.current ?? null)
  return <DeviceStage slot="house" alt="Front of the house" layout="column" drawn light={story.light} placeholder={<HouseArt windows={story.windows} />}>{report && <Words story={story} />}</DeviceStage>
}

export function PageStage({ page, entities, silent, lightIds, mode, bins, energy }: PageStageProps) {
  if (page === 'comfort') return <ComfortStage />
  const stage = (slot: string, alt: string, art: React.ReactNode, story: StageStory) => (
    <DeviceStage slot={slot} alt={alt} layout="column" drawn light={story.light} placeholder={art}><Words story={story} /></DeviceStage>
  )
  const night = entities.get('sun.sun')?.state === 'below_horizon'
  const { lit, porch, driveway, garageLight, yard, ...story } = lightsStory(entities, lightIds)
  const front = { lit, porch, driveway, garageLight, yard }
  switch (page) {
    case 'lights': return stage('house', 'Front of the house', <HouseArt {...front} />, story)
    case 'scenes': return stage('house', 'Front of the house', <HouseArt {...front} sky={night ? 'night' : 'day'} />, { light: 'off', title: mode ? `${mode.label} mode` : 'Scenes', detail: mode?.hint ?? 'One tap sets several things' })
    case 'log': {
      const story = houseStory(entities, silent)
      return stage('house', 'Front of the house', <HouseArt garage={story.garage} door={story.door} porch={story.porch} yard={story.yard} windows={story.lit ? 'lit' : 'dark'} />, { ...story, detail: `Now: ${story.detail}` })
    }
    case 'habits': { const story = fridgeStory(entities); return stage('fridge', 'Fridge', <FridgeArt open={story.open} />, story) }
    case 'health': { const story = batteryStory(entities); return stage('battery', 'Lowest battery', <BatteryArt percent={story.percent} />, story) }
    case 'maintenance': { const story = purifierStory(entities); return stage('purifier', 'Air purifier', <PurifierArt running={story.running} filter={story.filter} />, story) }
    case 'adguard': { const story = adguardStory(entities); return stage('adguard', 'AdGuard', <ShieldArt on={story.on} percent={story.percent} />, story) }
    case 'energy': return stage('meter', 'Electricity meter', <MeterArt reading={energy.kwh === null ? '----' : String(Math.round(energy.kwh))} />, { light: 'off', title: energy.kwh === null ? 'No meter found' : `${Math.round(energy.kwh).toLocaleString()} kWh`, detail: energy.kwh === null ? 'No whole-home meter is reporting' : `This month${energy.cost === null ? '' : ` · about $${Math.round(energy.cost)} of use`}` })
    case 'morning': return bins
      ? stage('morning', 'Bins', <BinArt kinds={bins.kinds} />, { light: 'off', title: bins.title, detail: 'Bins to the curb' })
      : stage('house', 'Front of the house', <HouseArt {...front} sky={night ? 'night' : 'day'} />, { light: 'off', title: night ? 'Still dark out' : 'The sun is up', detail: 'No bins to put out' })
  }
}
