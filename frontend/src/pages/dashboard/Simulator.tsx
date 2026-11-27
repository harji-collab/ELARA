import { SimulatorChat } from '@/components/SimulatorChat'
import { Card, PageHeader } from '@/components/ui'
import { useTenant } from '@/lib/tenant'

export default function Simulator({ embedded }: { embedded?: boolean }) {
  const { info } = useTenant()
  return (
    <div>
      {!embedded && <PageHeader title="Test your agent" desc="A simulated WhatsApp chat. It runs the real agent, tools and database — nothing is sent to Meta, and it does not count towards your plan." />}
      <div className="grid items-start gap-6 lg:grid-cols-[auto_minmax(0,1fr)]">
        <SimulatorChat agentName={info?.config.agent_name ?? 'Agent'} />
        <div className="space-y-4">
          <Card title="What to try">
            <ul className="space-y-2.5 text-sm text-slate-300">
              {[['Search', 'Ask for a property by area, budget and BHK — in Tamil, Tanglish or English.'], ['Details', 'Reply with a number from the list to get details and photos.'],
                ['Book', 'Ask for a site visit. The agent offers real free slots and books only after you say YES.'], ['Knowledge', 'Ask something from your FAQs or uploaded documents.'],
                ['Limits', 'Ask for something you have not added. The agent should say it does not have that information.'], ['Hand-over', 'Ask for a person, then watch the chat move to your team in Conversations.']]
                .map(([t, d]) => <li key={t} className="flex gap-3"><span className="mt-0.5 w-20 shrink-0 text-xs font-semibold uppercase tracking-wide text-brand-300">{t}</span><span>{d}</span></li>)}
            </ul>
          </Card>
          <Card title="Where test data goes" desc="Simulator chats appear in Conversations, Leads and Appointments marked as “simulator”. Use the reset button on the phone to clear a test customer." />
        </div>
      </div>
    </div>
  )
}
