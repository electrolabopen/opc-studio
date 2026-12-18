import { useState } from 'react'
import { ICON } from '../../icons'
import { Search } from 'lucide-react'
import { api } from '../../api/client'
import type { Endpoint, Profile, ProfileInput } from '../../api/types'
import { useT } from '../../i18n'
import { Modal } from '../Modal'
import { ErrorLine, Field } from '../ui'

const blank: ProfileInput = {
  name: '',
  endpoint_url: 'opc.tcp://',
  auth: 'anonymous',
  username: '',
  password: '',
  timeout_s: 4,
}

/** Create or edit a connection profile; GetEndpoints lists what the server offers. */
export function ConnectionDialog({ profile, onClose }: { profile?: Profile; onClose: () => void }) {
  const t = useT()
  const [form, setForm] = useState<ProfileInput>(
    profile
      ? {
          name: profile.name,
          endpoint_url: profile.endpoint_url,
          auth: profile.auth,
          username: profile.username,
          password: '',
          timeout_s: profile.timeout_s,
        }
      : blank,
  )
  const [endpoints, setEndpoints] = useState<Endpoint[] | null>(null)
  const [discovering, setDiscovering] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const set = (patch: Partial<ProfileInput>) => setForm((f) => ({ ...f, ...patch }))

  const discover = async () => {
    setError(null)
    setDiscovering(true)
    try {
      setEndpoints(await api.discover(form.endpoint_url))
    } catch (e) {
      setEndpoints(null)
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setDiscovering(false)
    }
  }

  const save = async (connect: boolean) => {
    setError(null)
    setSaving(true)
    const body: ProfileInput = {
      ...form,
      name: form.name.trim() || form.endpoint_url.replace(/^opc\.tcp:\/\//, ''),
    }
    try {
      const saved = profile ? await api.updateProfile(profile.id, body) : await api.createProfile(body)
      if (connect) await api.connect(saved.id)
      onClose()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal
      title={profile ? t('dialog.editConnection') : t('dialog.newConnection')}
      onClose={onClose}
      width={640}
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            {t('dialog.cancel')}
          </button>
          <button type="button" className="btn" disabled={saving} onClick={() => void save(false)}>
            {t('dialog.save')}
          </button>
          <button type="button" className="btn btn-primary" disabled={saving} onClick={() => void save(true)}>
            {t('dialog.saveConnect')}
          </button>
        </>
      }
    >
      <form
        className="form-grid"
        onSubmit={(e) => {
          e.preventDefault()
          void save(true)
        }}
      >
        <Field label={t('dialog.endpoint')} wide>
          <div className="inline-form">
            <input
              className="mono"
              value={form.endpoint_url}
              placeholder="opc.tcp://host:4840"
              onChange={(e) => set({ endpoint_url: e.target.value })}
              autoFocus
            />
            <button type="button" className="btn" disabled={discovering} onClick={() => void discover()}>
              <Search {...ICON} aria-hidden />
              {t('dialog.getEndpoints')}
            </button>
          </div>
        </Field>
        {endpoints && (
          <div className="wide">
            <span className="field-label">{t('dialog.endpoints')}</span>
            <table className="grid compact selectable">
              <thead>
                <tr>
                  <th>{t('dialog.endpoint')}</th>
                  <th>{t('dialog.securityMode')}</th>
                  <th>{t('dialog.securityPolicy')}</th>
                  <th>{t('dialog.userTokens')}</th>
                </tr>
              </thead>
              <tbody>
                {endpoints.map((ep, i) => (
                  <tr
                    key={i}
                    className={ep.supported ? (ep.endpoint_url === form.endpoint_url ? 'selected' : '') : 'unsupported'}
                    title={ep.supported ? undefined : t('dialog.unsupported')}
                    onClick={() => ep.supported && set({ endpoint_url: ep.endpoint_url })}
                  >
                    <td className="mono">{ep.endpoint_url}</td>
                    <td>{ep.security_mode}</td>
                    <td>{ep.security_policy}</td>
                    <td>{ep.user_tokens.join(', ')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <Field label={t('dialog.name')}>
          <input value={form.name} placeholder="PLC línea 1" onChange={(e) => set({ name: e.target.value })} />
        </Field>
        <Field label={t('dialog.timeout')}>
          <input
            type="number"
            className="mono"
            min={0.5}
            max={60}
            step={0.5}
            value={form.timeout_s}
            onChange={(e) => set({ timeout_s: Number(e.target.value) })}
          />
        </Field>
        <Field label={t('settings.policy')}>
          <input className="readonly" readOnly value="None" />
        </Field>
        <Field label={t('dialog.auth')}>
          <select value={form.auth} onChange={(e) => set({ auth: e.target.value as ProfileInput['auth'] })}>
            <option value="anonymous">{t('dialog.anonymous')}</option>
            <option value="username">{t('dialog.userPassword')}</option>
          </select>
        </Field>
        {form.auth === 'username' && (
          <>
            <Field label={t('settings.username')}>
              <input value={form.username} autoComplete="off" onChange={(e) => set({ username: e.target.value })} />
            </Field>
            <Field label={t('settings.password')}>
              <input
                type="password"
                value={form.password}
                autoComplete="new-password"
                placeholder={profile?.has_password ? t('settings.passwordKept') : ''}
                onChange={(e) => set({ password: e.target.value })}
              />
            </Field>
          </>
        )}
        <button type="submit" hidden />
      </form>
      <ErrorLine error={error} />
    </Modal>
  )
}
