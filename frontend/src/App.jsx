import { useState } from 'react'
import LiveTab from './tabs/LiveTab'
import FinesTab from './tabs/FinesTab'
import ClipsTab from './tabs/ClipsTab'
import './App.css'

const TABS = ['LIVE', 'FINES', 'CLIPS']

export default function App() {
  const [tab, setTab] = useState('LIVE')

  return (
    <div className="app">
      <header className="header">
        <div className="logo">
          <span className="logo-dot" />
          <span className="logo-text">LITTER<span>WATCH</span></span>
        </div>
        <nav className="nav">
          {TABS.map(t => (
            <button
              key={t}
              className={`nav-btn ${tab === t ? 'active' : ''}`}
              onClick={() => setTab(t)}
            >
              {t}
            </button>
          ))}
        </nav>
        <div className="header-right">
          <span className="status-dot" />
          <span className="status-label">SYSTEM ONLINE</span>
        </div>
      </header>

      <main className="main">
        {tab === 'LIVE'  && <LiveTab />}
        {tab === 'FINES' && <FinesTab />}
        {tab === 'CLIPS' && <ClipsTab />}
      </main>
    </div>
  )
}
