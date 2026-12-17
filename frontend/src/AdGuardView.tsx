import { ShieldCheck } from 'lucide-react'
import { AdGuardTab } from './AdGuardTab'
import type { HAEntity } from './types'
import { PageFrame } from './ui/PageFrame'

interface AdGuardViewProps {
  entities: Map<string, HAEntity>
  onService: (domain: string, service: string, data: Record<string, unknown>) => Promise<unknown>
}

/** AdGuard Home as its own page in the Menu (it is also a tab on Network). Loaded only when opened. */
export function AdGuardView({ entities, onService }: AdGuardViewProps) {
  return (
    <PageFrame className="adguard-view" eyebrow="Network" title="AdGuard" icon={<ShieldCheck />}>
      <AdGuardTab entities={entities} onService={onService} />
    </PageFrame>
  )
}
