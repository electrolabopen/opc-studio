/** Operations started from more than one place in the UI. */

import { api } from './api/client'
import { useStudio } from './store'

/** Subscribe to a node of a connected server (Value attribute, 500 ms). */
export async function subscribe(conn: string, ref: { node_id: string; display_name: string }) {
  await api.addItem({
    connection_id: conn,
    node_id: ref.node_id,
    display_name: ref.display_name,
    sampling_interval_ms: 500,
  })
}

/** Subscribe to a variable of this tool's own server through the local profile. */
export async function subscribeInClient(nodeId: string, displayName: string): Promise<void> {
  const profile = await api.localProfile()
  const state = useStudio.getState()
  if (state.connections[profile.id]?.state !== 'connected') await api.connect(profile.id)
  const exists = useStudio
    .getState()
    .items.some((i) => i.connection_id === profile.id && i.node_id === nodeId)
  if (!exists)
    await api.addItem({
      connection_id: profile.id,
      node_id: nodeId,
      display_name: displayName,
      sampling_interval_ms: 500,
    })
  useStudio.getState().setTab('client')
}
