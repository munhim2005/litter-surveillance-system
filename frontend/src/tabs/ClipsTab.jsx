import { useEffect, useState, useCallback } from 'react'
import { getClips, deleteClip as apiDeleteClip } from '../services/api' // <-- NEW IMPORT
import './ClipsTab.css'

export default function ClipsTab() {
  const [clips, setClips]     = useState([])
  const [loading, setLoading] = useState(true)
  const [playing, setPlaying] = useState(null)
  const [deleting, setDeleting] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      setClips(await getClips()) // <-- CLEAN
    } catch (e) {
      console.error(e)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { load() }, [load])

  const handleDelete = async (filename) => {
    if (!confirm(`Delete clip: ${filename}?`)) return
    setDeleting(filename)
    try {
      await apiDeleteClip(filename) // <-- CLEAN
      if (playing === filename) setPlaying(null)
      await load()
    } catch(e) {
      console.error(e)
    } finally {
      setDeleting(null)
    }
  }

  const formatDate = (ts) => {
    try { return new Date(ts * 1000).toLocaleString() } catch { return '' }
  }

  const parseName = (filename) => {
    const parts = filename.replace('.mp4', '').split('_')
    if (parts.length >= 2) {
      return { name: parts[0], offense: parts[1] } 
    }
    return { name: filename, offense: '' }
  }

  return (
    <div className="clips-layout">
      <div className="clips-toolbar">
        <div className="clips-count">
          <span className="mono muted">{clips.length} CLIP{clips.length !== 1 ? 'S' : ''}</span>
        </div>
        <button className="refresh-btn" onClick={load}>↻ REFRESH</button>
      </div>

      {/* ── Modal player ── */}
      {playing && (
        <div className="modal-overlay" onClick={() => setPlaying(null)}>
          <div className="modal-box" onClick={e => e.stopPropagation()}>
            <div className="modal-header">
              <span className="mono" style={{fontSize:11,letterSpacing:2,color:'var(--muted)'}}>{playing}</span>
              <button className="modal-close" onClick={() => setPlaying(null)}>✕</button>
            </div>
            <video
              className="modal-video"
              src={`/clips/${encodeURIComponent(playing)}`}
              controls
              autoPlay
            />
          </div>
        </div>
      )}

      <div className="clips-grid-wrap">
        {loading ? (
          <div className="loading-msg">Loading clips…</div>
        ) : clips.length === 0 ? (
          <div className="loading-msg">No clips recorded yet.</div>
        ) : (
          <div className="clips-grid">
            {clips.map((clip) => {
              const { name, offense } = parseName(clip.filename)
              return (
                <div key={clip.filename} className="clip-card">
                  <div
                    className="clip-thumb"
                    onClick={() => setPlaying(clip.filename)}
                  >
                    <div className="play-icon">▶</div>
                    <div className="clip-duration">{clip.size_kb} KB</div>
                  </div>
                  <div className="clip-info">
                    <div className="clip-row">
                      <span className="clip-name-text">{name}</span>
                      {offense && (
                        <span className="badge badge-litter">
                          {offense}
                        </span>
                      )}
                    </div>
                    <div className="clip-date mono muted">{formatDate(clip.modified)}</div>
                    <div className="clip-actions">
                      <button
                        className="play-btn"
                        onClick={() => setPlaying(clip.filename)}
                      >
                        ▶ PLAY
                      </button>
                      <a
                        className="dl-btn"
                        href={clip.url}
                        download={clip.filename}
                      >
                        ↓ DL
                      </a>
                      <button
                        className="del-btn"
                        onClick={() => handleDelete(clip.filename)}
                        disabled={deleting === clip.filename}
                      >
                        {deleting === clip.filename ? '…' : 'DEL'}
                      </button>
                    </div>
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </div>
    </div>
  )
}
