import type { LucideIcon } from 'lucide-react'
import {
  Baby, Battery, Sunrise, BedDouble, Bot, BriefcaseBusiness, Car, ChartNoAxesCombined, CircleDot, CloudSun,
  DoorOpen, Droplets, Filter, Gauge, Globe2, Home, Image, Lamp, Lightbulb, Lock, Moon, NotebookText, Plane, Projector, Refrigerator,
  RotateCw, ScanLine, ScrollText, Server, Shield, ShieldCheck, Stethoscope, Sparkles, Sprout, Thermometer, ThermometerSun, Tv, Warehouse, WashingMachine, Waves, Wifi, Wind, Workflow, Wrench, Zap,
} from 'lucide-react'

/** Keyed by the `icon` string stored in tile config, so tiles can reference an icon by name in JSON. */
export const icons: Record<string, LucideIcon> = {
  baby: Baby, battery: Battery, bed: BedDouble, bot: Bot, briefcase: BriefcaseBusiness,
  car: Car, 'circle-dot': CircleDot, 'cloud-sun': CloudSun, 'door-open': DoorOpen,
  droplets: Droplets, filter: Filter, gauge: Gauge, lamp: Lamp, lightbulb: Lightbulb, lock: Lock,
  moon: Moon, projector: Projector, refrigerator: Refrigerator, 'rotate-cw': RotateCw,
  scan: ScanLine, shield: Shield, sparkles: Sparkles, thermometer: Thermometer,
  sprout: Sprout, tv: Tv, warehouse: Warehouse, waves: Waves, 'washing-machine': WashingMachine, wifi: Wifi, wind: Wind,
}

export const sectionIcons: Record<string, LucideIcon> = {
  morning: Sunrise,
  insights: ChartNoAxesCombined,
  home: Home,
  world: Globe2,
  flights: Plane,
  health: Stethoscope,
  maintenance: Wrench,
  network: Wifi,
  adguard: ShieldCheck,
  habits: Refrigerator,
  comfort: ThermometerSun,
  review: NotebookText,
  energy: Zap,
  volvo: Car,
  weather: CloudSun,
  climate: Thermometer,
  security: Shield,
  lights: Lightbulb,
  appliances: WashingMachine,
  hatch: Baby,
  log: ScrollText,
  holiday: Sparkles,
  system: Server,
  rules: Workflow,
  roborock: Bot,
  scenes: Sparkles,
  photos: Image,
}
