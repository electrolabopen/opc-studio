import { useEffect, useState } from 'react'
import './App.css'
import { getHealth, getToken, setToken } from './api/client'
import { connectSocket } from './api/socket'
import { ClientView } from './components/client/ClientView'
import { Modal } from './components/Modal'
import { ServerView } from './components/server/ServerView'
import { TopBar } from './components/TopBar'
import { Field } from './components/ui'
import { useT } from './i18n'
import { useStudio } from './store'

function TokenDialog({ onDone }: { onDone: () => void }) {
  const t = useT()
  const [value, setValue] = useState('')
  return (
    <Modal title={t('app.token.title')} onClose={() => undefined} width={380}>
      <form
        className="form-grid"
        onSubmit={(e) => {
          e.preventDefault()
          setToken(value)
          onDone()
        }}
      >
        <p className="wide field-help">{t('app.token.help')}</p>
        <Field label={t('app.token.title')} wide>
          <input type="password" value={value} onChange={(e) => setValue(e.target.value)} autoFocus />
        </Field>
        <div className="wide">
          <button type="submit" className="btn btn-primary">
            {t('app.token.submit')}
          </button>
        </div>
      </form>
    </Modal>
  )
}

export default function App() {
  const tab = useStudio((s) => s.tab)
  const link = useStudio((s) => s.link)
  const [askToken, setAskToken] = useState(false)
  const needToken = askToken || link === 'unauthorized'
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    let close: (() => void) | undefined
    let cancelled = false
    getHealth()
      .then((health) => {
        if (cancelled) return
        if (health.auth && !getToken()) setAskToken(true)
        else close = connectSocket()
      })
      .catch(() => {
        if (!cancelled) close = connectSocket()
      })
    return () => {
      cancelled = true
      close?.()
    }
  }, [attempt])

  useEffect(() => {
    if (link === 'unauthorized') setToken(null)
  }, [link])

  return (
    <div className="app">
      <TopBar />
      <main className="main">{tab === 'server' ? <ServerView /> : <ClientView />}</main>
      {needToken && (
        <TokenDialog
          onDone={() => {
            setAskToken(false)
            useStudio.getState().setLink('connecting')
            setAttempt((n) => n + 1)
          }}
        />
      )}
    </div>
  )
}
