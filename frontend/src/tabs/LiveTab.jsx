import { useEffect, useState } from 'react'
import './LiveTab.css'

export default function LiveTab() {
  const [events, setEvents] = useState([])
  const [connected, setConnected] = useState(false)

  useEffect(() => {
    const es = new EventSource('/events')
    es.onopen = () => setConnected(true)
    es.onerror = () => setConnected(false)
    es.onmessage = (e) => {
      try {
        const data = JSON.parse(e.data)
        setEvents(prev => [data, ...prev].slice(0, 120))
      } catch {}
    }
    return () => es.close()
  }, [])

  const getEventStyle = (type) => {
    if (type === 'fine')  return 'event-fine'
    if (type === 'alert') return 'event-alert'
    return 'event-info'
  }

  const formatTime = (iso) => {
    try { return new Date(iso).toLocaleTimeString() } catch { return '' }
  }

  return (
    <div className="live-layout">
      {/* ── Feed ── */}
      <div className="feed-panel">
        <div className="panel-header">
          <span>CAMERA FEED</span>
          <span className={`conn-badge ${connected ? 'ok' : 'err'}`}>
            {connected ? 'SSE ●' : 'SSE ○'}
          </span>
        </div>
        <div className="feed-wrap">
          <img
            className="feed-img"
            src="/video_feed"
            alt="Live surveillance feed"
          />
          <div className="feed-overlay">
            <div className="scan-line" />
          </div>
        </div>
      </div>

      {/* ── Event log ── */}
      <div className="log-panel">
        <div className="panel-header">
          <span>EVENT LOG</span>
          <button className="clear-btn" onClick={() => setEvents([])}>CLR</button>
        </div>
        <div className="event-log">
          {events.length === 0 && (
            <div className="log-empty">Awaiting events…</div>
          )}
          {events.map((ev, i) => (
            <div key={i} className={`event-row ${getEventStyle(ev.type)}`}>
              <span className="ev-time">{formatTime(ev.ts)}</span>
              <span className="ev-type">{ev.type?.toUpperCase()}</span>
              <span className="ev-msg">
                {ev.type === 'fine'
                  ? `${ev.offense} — ${ev.name} (PKR ${ev.fine})`
                  : ev.msg || JSON.stringify(ev)}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
