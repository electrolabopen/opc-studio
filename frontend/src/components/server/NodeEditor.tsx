import { useEffect, useState } from 'react'
import { api } from '../../api/client'
import {
  DATA_TYPES,
  SIM_KINDS,
  type AddressNode,
  type DataType,
  type SimKind,
  type SimSpec,
  type ValueSource,
} from '../../api/types'
import { valueToInput } from '../../format'
import { useT, type Key } from '../../i18n'
import { useStudio } from '../../store'
import { splitNodeId } from '../../tree'
import { ErrorLine, Field, FlashValue, SaveBar, SectionLabel } from '../ui'
import { useSavedFlag } from '../../useSavedFlag'

const DEFAULT_SIM: Omit<SimSpec, 'kind'> = {
  interval_ms: 1000,
  amplitude: 10,
  offset: 0,
  period_s: 60,
  min: 0,
  max: 100,
  step: 1,
}

/** Which generator settings apply to each kind. */
const SIM_FIELDS: Record<SimKind, (keyof SimSpec)[]> = {
  sine: ['offset', 'amplitude', 'period_s'],
  ramp: ['min', 'max', 'period_s'],
  random: ['min', 'max'],
  step: ['min', 'max', 'period_s'],
  counter: ['min', 'max', 'step'],
  toggle: [],
}
const SIM_LABEL: Record<string, Key> = {
  offset: 'node.sim.offset',
  amplitude: 'node.sim.amplitude',
  period_s: 'node.sim.period',
  min: 'node.sim.min',
  max: 'node.sim.max',
  step: 'node.sim.step.inc',
}

function defaultValueText(type: DataType): string {
  if (type === 'Boolean') return 'false'
  if (type === 'String') return ''
  if (type === 'DateTime') return new Date().toISOString()
  return '0'
}

interface Draft {
  node: AddressNode
  valueText: string
}

const toDraft = (node: AddressNode): Draft => ({ node, valueText: valueToInput(node.value) })

export function NodeEditor({ node }: { node: AddressNode }) {
  const t = useT()
  const config = useStudio((s) => s.config)
  const value = useStudio((s) => s.values[node.id])
  const [draft, setDraft] = useState<Draft>(() => toDraft(node))
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [saved, markSaved, clearSaved] = useSavedFlag()
  const [manual, setManual] = useState('')
  const [manualError, setManualError] = useState<string | null>(null)

  const original = toDraft(node)
  const dirty = JSON.stringify(draft) !== JSON.stringify(original)

  // A change from elsewhere (rename in the tree, another browser) replaces a clean draft.
  const [synced, setSynced] = useState(node)
  if (synced !== node) {
    setSynced(node)
    if (JSON.stringify(draft) === JSON.stringify(toDraft(synced))) setDraft(toDraft(node))
  }

  const n = draft.node
  const set = (patch: Partial<AddressNode>) => setDraft((d) => ({ ...d, node: { ...d.node, ...patch } }))
  const id = splitNodeId(n.node_id)
  const setId = (patch: Partial<typeof id>) => {
    const next = { ...id, ...patch }
    set({ node_id: `ns=${next.ns};${next.kind}=${next.ident}` })
  }
  const namespaces = config?.namespaces ?? []

  const setType = (type: DataType) => {
    const kinds = SIM_KINDS[type]
    let { source, sim } = n
    if (source === 'simulated' && (!sim || !kinds.includes(sim.kind))) {
      if (kinds.length) sim = { ...(sim ?? DEFAULT_SIM), kind: kinds[0] }
      else source = 'static'
    }
    setDraft((d) => ({
      node: { ...d.node, data_type: type, source, sim },
      valueText: defaultValueText(type),
    }))
  }

  const setSource = (source: ValueSource) => {
    const patch: Partial<AddressNode> = { source }
    if (source === 'client') patch.access = 'RW'
    if (source === 'simulated' && !n.sim && n.data_type)
      patch.sim = { ...DEFAULT_SIM, kind: SIM_KINDS[n.data_type][0] }
    set(patch)
  }

  const setSim = (patch: Partial<SimSpec>) => set({ sim: { ...(n.sim ?? { ...DEFAULT_SIM, kind: 'sine' }), ...patch } })

  const save = async () => {
    setError(null)
    clearSaved()
    setSaving(true)
    try {
      const body = { ...n, value: n.node_class === 'Variable' ? draft.valueText : null }
      const result = await api.updateNode(node.id, body as AddressNode)
      setDraft(toDraft(result))
      markSaved()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setSaving(false)
    }
  }

  const setValue = async () => {
    setManualError(null)
    try {
      await api.setValue(node.id, type === 'Boolean' ? manual || 'false' : manual)
      setManual('')
    } catch (e) {
      setManualError(e instanceof Error ? e.message : String(e))
    }
  }

  // Ctrl+S saves, wherever the focus is.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
        e.preventDefault()
        if (dirty && !saving) void save()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  const isVar = n.node_class === 'Variable'
  const type = n.data_type ?? 'Double'
  const kinds = SIM_KINDS[type]

  const valueInput = (text: string, onChange: (v: string) => void, label: string) =>
    type === 'Boolean' ? (
      <select aria-label={label} value={text === 'true' ? 'true' : 'false'} onChange={(e) => onChange(e.target.value)}>
        <option value="false">false</option>
        <option value="true">true</option>
      </select>
    ) : (
      <input
        aria-label={label}
        className="mono"
        value={text}
        inputMode={type === 'String' || type === 'DateTime' ? 'text' : 'decimal'}
        placeholder={type === 'DateTime' ? '2026-12-18T10:00:00Z' : undefined}
        onChange={(e) => onChange(e.target.value)}
      />
    )

  return (
    <section className="panel editor" aria-label={n.display_name || n.browse_name}>
      <SectionLabel
        right={
          <>
            <SaveBar
              dirty={dirty}
              saving={saving}
              saved={saved}
              onSave={() => void save()}
              onDiscard={() => setDraft(original)}
            />
          </>
        }
      >
        {n.display_name || n.browse_name}
      </SectionLabel>
      <div className="editor-body">
        <ErrorLine error={error} />
        <fieldset className="group">
          <legend className="section-label">{t('node.general')}</legend>
          <div className="form-grid">
            <Field label={t('node.nodeClass')}>
              <input value={n.node_class} readOnly className="readonly" />
            </Field>
            <Field label={t('node.nodeId')} wide help={<span className="mono">{n.node_id}</span>}>
              <div className="nodeid-input">
                <select
                  aria-label={t('node.namespace')}
                  value={id.ns}
                  onChange={(e) => setId({ ns: Number(e.target.value) })}
                  title={namespaces[id.ns - 2]}
                >
                  {namespaces.map((uri, i) => (
                    <option key={uri} value={i + 2}>
                      ns={i + 2}
                    </option>
                  ))}
                </select>
                <select
                  aria-label={t('node.idType')}
                  value={id.kind}
                  onChange={(e) => setId({ kind: e.target.value as 's' | 'i' })}
                >
                  <option value="s">{t('node.idString')}</option>
                  <option value="i">{t('node.idNumeric')}</option>
                </select>
                <input
                  aria-label={t('node.identifier')}
                  className="mono"
                  value={id.ident}
                  inputMode={id.kind === 'i' ? 'numeric' : 'text'}
                  onChange={(e) => setId({ ident: e.target.value })}
                />
              </div>
            </Field>
            <Field label={t('node.browseName')}>
              <input value={n.browse_name} onChange={(e) => set({ browse_name: e.target.value })} />
            </Field>
            <Field label={t('node.displayName')}>
              <input
                value={n.display_name}
                placeholder={n.browse_name}
                onChange={(e) => set({ display_name: e.target.value })}
              />
            </Field>
            <Field label={t('node.description')} wide>
              <textarea rows={2} value={n.description} onChange={(e) => set({ description: e.target.value })} />
            </Field>
          </div>
        </fieldset>

        {isVar && (
          <fieldset className="group">
            <legend className="section-label">{t('node.variable')}</legend>
            <div className="form-grid">
              <Field label={t('node.dataType')}>
                <select value={type} onChange={(e) => setType(e.target.value as DataType)}>
                  {DATA_TYPES.map((dt) => (
                    <option key={dt} value={dt}>
                      {dt}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label={t('node.accessLevel')}>
                <div className="segmented" role="group" aria-label={t('node.accessLevel')}>
                  <button
                    type="button"
                    aria-pressed={n.access === 'R'}
                    disabled={n.source === 'client'}
                    onClick={() => set({ access: 'R' })}
                  >
                    {t('node.accessR')}
                  </button>
                  <button type="button" aria-pressed={n.access === 'RW'} onClick={() => set({ access: 'RW' })}>
                    {t('node.accessRW')}
                  </button>
                </div>
              </Field>
              <Field label={t('node.unit')}>
                <input value={n.unit} placeholder="°C, bar, %, m³/h" onChange={(e) => set({ unit: e.target.value })} />
              </Field>
              <Field label={t('node.source')}>
                <select value={n.source} onChange={(e) => setSource(e.target.value as ValueSource)}>
                  <option value="static">{t('node.source.static')}</option>
                  <option value="simulated" disabled={kinds.length === 0}>
                    {t('node.source.simulated')}
                  </option>
                  <option value="client">{t('node.source.client')}</option>
                </select>
              </Field>
              {n.source !== 'simulated' ? (
                <Field label={t('node.initialValue')}>
                  {valueInput(draft.valueText, (v) => setDraft((d) => ({ ...d, valueText: v })), t('node.initialValue'))}
                </Field>
              ) : (
                <>
                  <Field label={t('node.sim.kind')}>
                    <select value={n.sim?.kind ?? kinds[0]} onChange={(e) => setSim({ kind: e.target.value as SimKind })}>
                      {kinds.map((k) => (
                        <option key={k} value={k}>
                          {t(`node.sim.${k}` as Key)}
                        </option>
                      ))}
                    </select>
                  </Field>
                  <Field label={t('node.sim.interval')}>
                    <input
                      type="number"
                      min={100}
                      step={100}
                      className="mono"
                      value={n.sim?.interval_ms ?? 1000}
                      onChange={(e) => setSim({ interval_ms: Number(e.target.value) })}
                    />
                  </Field>
                  {SIM_FIELDS[n.sim?.kind ?? kinds[0]].map((field) => (
                    <Field key={field} label={t(SIM_LABEL[field])}>
                      <input
                        type="number"
                        className="mono"
                        step="any"
                        value={n.sim?.[field] ?? 0}
                        onChange={(e) => setSim({ [field]: Number(e.target.value) })}
                      />
                    </Field>
                  ))}
                </>
              )}
            </div>
          </fieldset>
        )}

        {isVar && (
          <fieldset className="group">
            <legend className="section-label">{t('node.value')}</legend>
            <div className="live-value">
              <span className="field-label">{t('node.current')}</span>
              <FlashValue value={value} className="big" />
              {node.unit && <span className="unit">{node.unit}</span>}
            </div>
            <div className="inline-form">
              {valueInput(manual, setManual, t('node.setValue'))}
              <button type="button" className="btn" onClick={() => void setValue()} disabled={type !== 'String' && type !== 'Boolean' && manual === ''}>
                {t('node.setValue')}
              </button>
            </div>
            {node.source === 'simulated' && <p className="field-help">{t('node.setValueHelp')}</p>}
            <ErrorLine error={manualError} />
          </fieldset>
        )}
      </div>
    </section>
  )
}
