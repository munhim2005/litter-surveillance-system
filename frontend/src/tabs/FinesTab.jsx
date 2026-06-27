import { useEffect, useState, useCallback } from 'react'
import { getFines, deleteFine as apiDeleteFine } from '../services/api'
import './FinesTab.css'

export default function FinesTab() {
  const [fines, setFines]   = useState([])
  const [loading, setLoading] = useState(true)
  const [deleting, setDeleting] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      setFines(await getFines()) // <-- CLEAN
    } catch (e) {
      console.error(e)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { load() }, [load])

  const handleDelete = async (index) => {
    if (!confirm('Delete this fine record?')) return
    setDeleting(index)
    try {
      await apiDeleteFine(index) // <-- CLEAN
      await load()
    } catch (e) {
      console.error(e)
    } finally {
      setDeleting(null)
    }
  }

  const total = fines.reduce((s, f) => s + (Number(f.Fine) || 0), 0)

  return (
    <div className="fines-layout">
      <div className="fines-toolbar">
        <div className="fines-stats">
          <span className="stat"><span className="stat-val">{fines.length}</span> RECORDS</span>
          <span className="stat-sep">|</span>
          <span className="stat"><span className="stat-val accent-red">PKR {total.toLocaleString()}</span> TOTAL</span>
        </div>
        <button className="refresh-btn" onClick={load}>↻ REFRESH</button>
      </div>

      <div className="table-wrap">
        {loading ? (
          <div className="loading-msg">Loading fines…</div>
        ) : fines.length === 0 ? (
          <div className="loading-msg">No fines recorded yet.</div>
        ) : (
          <table className="fines-table">
            <thead>
              <tr>
                <th>#</th>
                <th>REG NO</th>
                <th>DATE</th>
                <th>OFFENSE</th>
                <th>FINE (PKR)</th>
                <th>CLIP</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {fines.map((f, i) => (
                <tr key={i} className="fine-row row-litter">
                  <td className="mono muted">{i + 1}</td>
                  <td className="mono">{f.Reg_No || '—'}</td>
                  <td className="mono muted">{String(f.Date).slice(0, 19)}</td>
                  <td>
                    <span className="badge badge-litter">
                      {f.Offense}
                    </span>
                  </td>
                  <td className="mono accent-red">{f.Fine}</td>
                  <td className="mono muted clip-name">{f.Clip || '—'}</td>
                  <td>
                    <button
                      className="del-btn"
                      onClick={() => handleDelete(i)}
                      disabled={deleting === i}
                    >
                      {deleting === i ? '…' : 'DEL'}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  )
}
