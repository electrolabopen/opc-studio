import { useState } from 'react'
import { useT } from '../../i18n'
import { BottomPanel, LogTable } from '../BottomPanel'
import { Split } from '../Split'
import { AttributesPanel } from './AttributesPanel'
import { ConnectionTree } from './ConnectionTree'
import { ItemsTable } from './ItemsTable'
import { TrendChart } from './TrendChart'

export function ClientView() {
  const t = useT()
  const [tab, setTab] = useState('trend')
  const [collapsed, setCollapsed] = useState(false)
  return (
    <div className="view">
      <Split direction="row" initial={340} min={240} max={720} storageKey="client-tree">
        <ConnectionTree />
        <Split
          direction="column"
          fixed="second"
          initial={260}
          min={90}
          max={700}
          storageKey="client-bottom"
          collapsed={collapsed}
          collapsedSize={30}
        >
          <Split direction="column" initial={300} min={120} max={800} storageKey="client-attrs">
            <AttributesPanel />
            <ItemsTable />
          </Split>
          <BottomPanel
            active={tab}
            onActive={setTab}
            collapsed={collapsed}
            onCollapsed={setCollapsed}
            tabs={[
              { id: 'trend', label: t('bottom.trend'), content: <TrendChart /> },
              { id: 'log', label: t('bottom.log'), content: <LogTable source="client" /> },
            ]}
          />
        </Split>
      </Split>
    </div>
  )
}
