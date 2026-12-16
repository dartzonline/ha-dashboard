import type { ReactNode } from 'react'
import { DoorOpen, Home, Moon, Palmtree, Users } from 'lucide-react'
import type { HomeModeId } from './useHomeMode'

export const MODE_INFO: Record<HomeModeId, { label: string; icon: ReactNode; hint: string }> = {
  home: { label: 'Home', icon: <Home />, hint: 'Everything as usual' },
  away: { label: 'Away', icon: <DoorOpen />, hint: 'Nobody home' },
  night: { label: 'Night', icon: <Moon />, hint: 'Everyone in bed' },
  guest: { label: 'Guest', icon: <Users />, hint: 'Personal pages hidden' },
  vacation: { label: 'Vacation', icon: <Palmtree />, hint: 'Away for days, lights look lived in' },
}
