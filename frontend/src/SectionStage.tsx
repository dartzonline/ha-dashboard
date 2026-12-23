import type { ReactNode } from 'react'
import { ChevronRight } from 'lucide-react'
import type { HAEntity } from './types'
import { climateLight, houseStory, laundryLight } from './houseStage'
import type { LaundryMachine, SilentDevice } from './useHouseChecks'
import { DeviceStage } from './ui/DeviceStage'
import { HouseArt, LaundryArt } from './ui/DeviceArt'

/** The front of the house beside the Security tiles. */
export function SecurityStage({ entities, silent, onInspect }: { entities: Map<string, HAEntity>; silent: ReadonlyMap<string, SilentDevice>; onInspect: () => void }) {
  const story = houseStory(entities, silent)
  return (
    <DeviceStage slot="house" alt="Front of the house" layout="column" drawn light={story.light} placeholder={<HouseArt garage={story.garage} door={story.door} porch={story.porch} yard={story.yard} windows={story.lit ? 'lit' : 'dark'} />}>
      <button type="button" className={`stage-story is-${story.light}`} onClick={onInspect}>
        <strong>{story.title}</strong><span>{story.detail}</span><ChevronRight aria-hidden="true" />
      </button>
    </DeviceStage>
  )
}

/** The house above the thermostat, warm while it heats and cool while it cools. */
export function ClimateStage({ thermostat, children }: { thermostat: HAEntity; children: ReactNode }) {
  const story = climateLight(thermostat)
  return (
    <DeviceStage slot="climate" alt="Climate" layout="column" drawn light={story.light} active={story.light !== 'off'} asleep={thermostat.state === 'unavailable'} placeholder={<HouseArt windows={story.windows} />}>
      {children}
    </DeviceStage>
  )
}

export function LaundryStage({ machines, onOpen }: { machines: LaundryMachine[]; onOpen: () => void }) {
  const state = (kind: LaundryMachine['kind']) => machines.find((machine) => machine.kind === kind)?.status ?? 'idle'
  const light = laundryLight(machines)
  return (
    <DeviceStage slot="laundry" alt="Washer and dryer" layout="column" drawn light={light} active={machines.some((machine) => machine.status === 'running')} placeholder={<LaundryArt washer={state('washer')} dryer={state('dryer')} />}>
      <button type="button" className="stage-machines" onClick={onOpen}>
        {machines.map((machine) => (
          <span key={machine.id} className={`is-${machine.late ? 'late' : machine.status}`}>
            <strong>{machine.name}{machine.status === 'waiting' ? ' is done' : ''}</strong><small>{machine.detail}</small>
          </span>
        ))}
      </button>
    </DeviceStage>
  )
}
