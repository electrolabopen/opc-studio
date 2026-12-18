import { Moon, Sun } from 'lucide-react'
import { ICON } from '../icons'
import { displayEndpoint } from '../format'
import { useT } from '../i18n'
import { useStudio, type Tab } from '../store'

export function TopBar() {
  const t = useT()
  const tab = useStudio((s) => s.tab)
  const setTab = useStudio((s) => s.setTab)
  const server = useStudio((s) => s.server)
  const link = useStudio((s) => s.link)
  const prefs = useStudio((s) => s.prefs)
  const setPrefs = useStudio((s) => s.setPrefs)

  const tabs: { id: Tab; label: string }[] = [
    { id: 'server', label: t('app.server') },
    { id: 'client', label: t('app.client') },
  ]
  const running = server?.running ?? false

  return (
    <header className="topbar">
      <div className="logo-pill">
        <img src="/pycmatech-logo.png" alt="PYCMATECH" height={22} />
      </div>
      <span className="product">opc-studio</span>
      <nav className="tabs" role="tablist" aria-label="opc-studio">
        {tabs.map((item) => (
          <button
            key={item.id}
            type="button"
            role="tab"
            aria-selected={tab === item.id}
            className={`tab${tab === item.id ? ' active' : ''}`}
            onClick={() => setTab(item.id)}
          >
            {item.label}
          </button>
        ))}
      </nav>
      <div className="spacer" />
      {link !== 'open' && (
        <span className="link-warning" role="status">
          {t(`app.link.${link === 'unauthorized' ? 'unauthorized' : link === 'closed' ? 'closed' : 'connecting'}`)}
        </span>
      )}
      {server && (
        <div className="server-state" title={server.error ?? undefined}>
          <span className={`dot${running ? ' live' : server.error ? ' bad' : ''}`} aria-hidden />
          <span className="server-state-label">
            {running ? t('server.running') : t('server.stopped')}
          </span>
          <span className="mono endpoint">{displayEndpoint(server.endpoint)}</span>
        </div>
      )}
      <div className="segmented on-dark" role="group" aria-label={t('app.timezone')}>
        <button type="button" aria-pressed={!prefs.utc} onClick={() => setPrefs({ utc: false })}>
          {t('app.local')}
        </button>
        <button type="button" aria-pressed={prefs.utc} onClick={() => setPrefs({ utc: true })}>
          {t('app.utc')}
        </button>
      </div>
      <div className="segmented on-dark" role="group" aria-label={t('app.language')}>
        <button type="button" aria-pressed={prefs.lang === 'es'} onClick={() => setPrefs({ lang: 'es' })}>
          ES
        </button>
        <button type="button" aria-pressed={prefs.lang === 'en'} onClick={() => setPrefs({ lang: 'en' })}>
          EN
        </button>
      </div>
      <button
        type="button"
        className="icon-btn on-dark"
        title={t('app.theme')}
        aria-label={t('app.theme')}
        onClick={() => setPrefs({ theme: prefs.theme === 'dark' ? 'light' : 'dark' })}
      >
        {prefs.theme === 'dark' ? <Sun {...ICON} aria-hidden /> : <Moon {...ICON} aria-hidden />}
      </button>
    </header>
  )
}
