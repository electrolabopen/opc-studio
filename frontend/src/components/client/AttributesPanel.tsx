import { useEffect, useState } from 'react'
import { ICON } from '../../icons'
import { Radio, RefreshCw, Send } from 'lucide-react'
import { api } from '../../api/client'
import type { AttributeRow, Status } from '../../api/types'
import { formatTimestamp, formatValue } from '../../format'
import { useT } from '../../i18n'
import { subscribe } from '../../actions'
import { useStudio } from '../../store'
import { EmptyState, ErrorLine, IconButton, SectionLabel, StatusChip } from '../ui'

export function AttributesPanel() {
  const t = useT()
  const remote = useStudio((s) => s.remote)
  const state = useStudio((s) => (remote ? s.connections[remote.connection]?.state : undefined))
  const utc = useStudio((s) => s.prefs.utc)
  const [rows, setRows] = useState<AttributeRow[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [text, setText] = useState('')
  const [result, setResult] = useState<Status | null>(null)
  const [writeError, setWriteError] = useState<string | null>(null)

  const [reads, setReads] = useState(0)
  const read = () => setReads((n) => n + 1)

  // A new selection starts clean.
  const [shown, setShown] = useState(remote)
  if (shown !== remote) {
    setShown(remote)
    setRows(null)
    setResult(null)
    setWriteError(null)
    setText('')
  }

  // Read the attributes when the selection, its connection or "read again" changes; a
  // late answer for a node no longer selected is dropped.
  useEffect(() => {
    if (!remote || state !== 'connected') return
    let current = true
    api
      .attributes(remote.connection, remote.nodeId)
      .then((rows) => {
        if (!current) return
        setError(null)
        setRows(rows)
      })
      .catch((e: unknown) => {
        if (!current) return
        setRows(null)
        setError(e instanceof Error ? e.message : String(e))
      })
    return () => {
      current = false
    }
  }, [remote, state, reads])

  const attr = (name: string) => rows?.find((r) => r.attribute === name)
  const dataType = String(attr('DataType')?.value ?? '').replace(/ \(.*\)$/, '')
  const rank = Number(String(attr('ValueRank')?.value ?? '-1').split(' ')[0])
  const writable = String(attr('UserAccessLevel')?.value ?? '').includes('CurrentWrite')
  const isVariable = remote?.nodeClass === 'Variable'

  const write = async () => {
    if (!remote) return
    setWriteError(null)
    setResult(null)
    try {
      const res = await api.write(remote.connection, remote.nodeId, text)
      setResult(res.status)
      if (res.status.severity === 'good') read()
    } catch (e) {
      setWriteError(e instanceof Error ? e.message : String(e))
    }
  }

  return (
    <section className="panel" aria-label={t('attrs.title')}>
      <SectionLabel
        right={
          remote && (
            <>
              <span className="mono header-meta" title={remote.nodeId}>
                {remote.nodeId}
              </span>
              {isVariable && (
                <IconButton
                  icon={Radio}
                  label={t('client.subscribe')}
                  onClick={() =>
                    void subscribe(remote.connection, { node_id: remote.nodeId, display_name: remote.displayName }).catch(
                      (e: unknown) => setError(e instanceof Error ? e.message : String(e)),
                    )
                  }
                />
              )}
              <IconButton icon={RefreshCw} label={t('attrs.refresh')} onClick={read} />
            </>
          )
        }
      >
        {t('attrs.title')}
      </SectionLabel>
      <div className="panel-body">
        {!remote ? (
          <EmptyState>{t('attrs.empty')}</EmptyState>
        ) : state !== 'connected' ? (
          <EmptyState>{t('client.notConnected')}</EmptyState>
        ) : (
          <>
            <ErrorLine error={error} />
            {rows && (
              <table className="grid attrs">
                <thead>
                  <tr>
                    <th className="col-attr">{t('attrs.attribute')}</th>
                    <th>{t('attrs.value')}</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row) => (
                    <tr key={row.attribute}>
                      <td>{row.attribute}</td>
                      <td>
                        {row.status.severity === 'good' ? (
                          <span className={row.attribute === 'Value' || row.attribute === 'NodeId' ? 'mono' : undefined}>
                            {formatValue(row.value)}
                          </span>
                        ) : (
                          <StatusChip status={row.status} />
                        )}
                        {row.attribute === 'Value' && (
                          <>
                            {' '}
                            <StatusChip status={row.status} />
                            {row.source_timestamp && (
                              <span className="mono subtle"> {formatTimestamp(row.source_timestamp, utc)}</span>
                            )}
                          </>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            {rows && isVariable && (
              <div className="write-box">
                <span className="section-label">{t('attrs.write')}</span>
                {writable ? (
                  <>
                    <form
                      className="inline-form"
                      onSubmit={(e) => {
                        e.preventDefault()
                        void write()
                      }}
                    >
                      <input
                        className="mono"
                        aria-label={t('attrs.write')}
                        value={text}
                        placeholder={rank >= 0 ? '[1, 2, 3]' : dataType === 'Boolean' ? 'true / false' : ''}
                        onChange={(e) => setText(e.target.value)}
                      />
                      <button type="submit" className="btn btn-primary">
                        <Send {...ICON} aria-hidden />
                        {t('attrs.writeButton')}
                      </button>
                      {result && <StatusChip status={result} />}
                    </form>
                    <p className="field-help">
                      {t('attrs.writeHelp', { type: dataType || '?' })} {rank >= 0 && t('attrs.writeArrayHelp')}
                    </p>
                  </>
                ) : (
                  <p className="field-help">{t('attrs.notWritable')}</p>
                )}
                <ErrorLine error={writeError} />
              </div>
            )}
          </>
        )}
      </div>
    </section>
  )
}
