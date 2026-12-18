import { useEffect, useState } from 'react'
import { ICON } from '../../icons'
import { Plus, X } from 'lucide-react'
import { api } from '../../api/client'
import type { ServerConfigInput, ServerConfigView } from '../../api/types'
import { useT } from '../../i18n'
import { useStudio } from '../../store'
import { ErrorLine, Field, IconButton, SaveBar, SectionLabel } from '../ui'
import { useSavedFlag } from '../../useSavedFlag'

const toInput = (c: ServerConfigView): ServerConfigInput => ({
  name: c.name,
  host: c.host,
  port: c.port,
  namespaces: [...c.namespaces],
  allow_anonymous: c.allow_anonymous,
  users: c.users.map((u) => ({ username: u.username, password: '' })),
})

/** Settings of the OPC UA server (shown when Objects is selected in the tree). */
export function ServerSettings() {
  const t = useT()
  const config = useStudio((s) => s.config)
  const [draft, setDraft] = useState<ServerConfigInput | null>(config ? toInput(config) : null)
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [saved, markSaved, clearSaved] = useSavedFlag()

  const original = config ? toInput(config) : null
  const dirty = JSON.stringify(draft) !== JSON.stringify(original)

  // Follow the server's settings while there is nothing unsaved.
  const [synced, setSynced] = useState(config)
  if (synced !== config) {
    setSynced(config)
    const clean = JSON.stringify(draft) === JSON.stringify(synced ? toInput(synced) : null)
    if (config && clean) setDraft(toInput(config))
  }

  const save = async () => {
    if (!draft) return
    setError(null)
    clearSaved()
    setSaving(true)
    try {
      const result = await api.saveServerConfig(draft)
      useStudio.setState({ config: result.config })
      setDraft(toInput(result.config))
      markSaved()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setSaving(false)
    }
  }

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

  if (!draft || !config) return null
  const set = (patch: Partial<ServerConfigInput>) => setDraft({ ...draft, ...patch })
  const keptPassword = (name: string) => config.users.some((u) => u.username === name && u.has_password)

  return (
    <section className="panel editor" aria-label={t('settings.title')}>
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
        {t('settings.title')}
      </SectionLabel>
      <div className="editor-body">
        <ErrorLine error={error} />
        <p className="field-help">{t('settings.applyNote')}</p>
        <fieldset className="group">
          <legend className="section-label">{t('server.endpoint')}</legend>
          <div className="form-grid">
            <Field label={t('settings.name')}>
              <input value={draft.name} onChange={(e) => set({ name: e.target.value })} />
            </Field>
            <Field label={t('settings.host')} help={t('settings.hostHelp')}>
              <input className="mono" value={draft.host} onChange={(e) => set({ host: e.target.value })} />
            </Field>
            <Field label={t('settings.port')}>
              <input
                className="mono"
                type="number"
                min={1}
                max={65535}
                value={draft.port}
                onChange={(e) => set({ port: Number(e.target.value) })}
              />
            </Field>
          </div>
        </fieldset>
        <fieldset className="group">
          <legend className="section-label">{t('settings.namespaces')}</legend>
          <table className="grid compact">
            <tbody>
              {draft.namespaces.map((uri, i) => (
                <tr key={i}>
                  <td className="mono narrow">ns={i + 2}</td>
                  <td>
                    <input
                      className="mono cell-input"
                      aria-label={`ns=${i + 2}`}
                      value={uri}
                      onChange={(e) =>
                        set({ namespaces: draft.namespaces.map((u, j) => (j === i ? e.target.value : u)) })
                      }
                    />
                  </td>
                  <td className="narrow">
                    <IconButton
                      icon={X}
                      label={t('settings.remove')}
                      disabled={draft.namespaces.length === 1 || i < draft.namespaces.length - 1}
                      onClick={() => set({ namespaces: draft.namespaces.slice(0, -1) })}
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <button
            type="button"
            className="btn"
            onClick={() => set({ namespaces: [...draft.namespaces, `urn:opc-studio:ns${draft.namespaces.length + 2}`] })}
          >
            <Plus {...ICON} aria-hidden />
            {t('settings.addNamespace')}
          </button>
        </fieldset>
        <fieldset className="group">
          <legend className="section-label">{t('settings.security')}</legend>
          <div className="form-grid">
            <Field label={t('settings.policy')} wide>
              <input className="readonly" readOnly value={t('settings.policyNone')} />
            </Field>
          </div>
          <label className="check">
            <input
              type="checkbox"
              checked={draft.allow_anonymous}
              onChange={(e) => set({ allow_anonymous: e.target.checked })}
            />
            {t('settings.anonymous')}
          </label>
          <h3 className="sub-label">{t('settings.users')}</h3>
          {draft.users.length > 0 && (
            <table className="grid compact">
              <thead>
                <tr>
                  <th>{t('settings.username')}</th>
                  <th>{t('settings.password')}</th>
                  <th className="narrow" />
                </tr>
              </thead>
              <tbody>
                {draft.users.map((u, i) => (
                  <tr key={i}>
                    <td>
                      <input
                        className="cell-input"
                        aria-label={t('settings.username')}
                        value={u.username}
                        autoComplete="off"
                        onChange={(e) =>
                          set({ users: draft.users.map((x, j) => (j === i ? { ...x, username: e.target.value } : x)) })
                        }
                      />
                    </td>
                    <td>
                      <input
                        className="cell-input"
                        type="password"
                        aria-label={t('settings.password')}
                        value={u.password}
                        autoComplete="new-password"
                        placeholder={keptPassword(u.username) ? t('settings.passwordKept') : ''}
                        onChange={(e) =>
                          set({ users: draft.users.map((x, j) => (j === i ? { ...x, password: e.target.value } : x)) })
                        }
                      />
                    </td>
                    <td className="narrow">
                      <IconButton
                        icon={X}
                        label={t('settings.remove')}
                        onClick={() => set({ users: draft.users.filter((_, j) => j !== i) })}
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <button type="button" className="btn" onClick={() => set({ users: [...draft.users, { username: '', password: '' }] })}>
            <Plus {...ICON} aria-hidden />
            {t('settings.addUser')}
          </button>
          {draft.users.length > 0 && <p className="field-help">{t('settings.plainPassword')}</p>}
        </fieldset>
      </div>
    </section>
  )
}
