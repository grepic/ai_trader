import { useState } from 'react'
import {
  emergencyStop,
  getRiskLimits,
  getRiskStatus,
  pauseBot,
  resetEmergency,
  resumeBot,
  updateRiskLimits,
} from '../api/client'
import { useApi } from '../hooks/useApi'
import { Badge } from '../components/ui/Badge'
import { Card } from '../components/ui/Card'
import { AlertTriangle, CheckCircle, Pause, Play, RotateCcw, StopCircle } from 'lucide-react'

const LIMIT_LABELS: Record<string, string> = {
  max_daily_loss_usd: 'Max daily loss ($)',
  max_trade_size_usd: 'Max trade size ($)',
  max_open_positions: 'Max open positions',
  max_trades_per_day: 'Max trades per day',
  max_trades_per_ticker_per_day: 'Max trades per ticker per day',
  max_ticker_exposure_usd: 'Max exposure per ticker ($)',
  min_confidence_to_trade: 'Min AI confidence to trade',
  trade_cooldown_seconds: 'Cooldown per ticker (s)',
  stop_loss_pct: 'Stop-loss (%)',
  take_profit_pct: 'Take-profit (%)',
}

function RiskLimitsEditor() {
  const { data, refetch } = useApi(getRiskLimits, [])
  const [edits, setEdits] = useState<Record<string, string>>({})
  const [msg, setMsg] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  if (!data) return null

  const save = async () => {
    const changes: Record<string, number> = {}
    for (const [k, v] of Object.entries(edits)) {
      if (v !== '' && Number(v) !== data[k].value) changes[k] = Number(v)
    }
    if (Object.keys(changes).length === 0) return
    setSaving(true)
    setMsg(null)
    try {
      await updateRiskLimits(changes)
      setEdits({})
      setMsg('Saved.')
      await refetch()
    } catch (e) {
      setMsg(`Error: ${e instanceof Error ? e.message : 'Unknown'}`)
    } finally {
      setSaving(false)
    }
  }

  return (
    <Card title="Risk Limits" subtitle="You can make limits stricter here. Looser than .env needs a .env change and restart.">
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-sm">
        {Object.entries(data).map(([key, lim]) => (
          <label key={key} className="flex items-center justify-between gap-3 bg-gray-50 rounded-lg p-2">
            <span>
              <span className="block text-gray-700">{LIMIT_LABELS[key] ?? key}</span>
              <span className="block text-xs text-gray-400">
                allowed {lim.allowed[0]} – {lim.allowed[1]} · .env {lim.env_value}
              </span>
            </span>
            <input
              type="number"
              step="any"
              min={lim.allowed[0]}
              max={lim.allowed[1]}
              value={edits[key] ?? String(lim.value)}
              onChange={(e) => setEdits({ ...edits, [key]: e.target.value })}
              className="w-24 px-2 py-1 border border-gray-200 rounded text-right"
            />
          </label>
        ))}
      </div>
      <div className="mt-3 flex items-center gap-3">
        <button
          onClick={save}
          disabled={saving}
          className="px-4 py-2 bg-blue-600 text-white rounded-lg text-sm font-medium hover:bg-blue-700 disabled:opacity-50"
        >
          {saving ? 'Saving…' : 'Save limits'}
        </button>
        {msg && <p className="text-sm text-gray-600">{msg}</p>}
      </div>
    </Card>
  )
}

export function RiskControls() {
  const { data, loading, refetch } = useApi(getRiskStatus, [], 10_000)
  const [actionLoading, setActionLoading] = useState(false)
  const [actionMsg, setActionMsg] = useState<string | null>(null)

  const doAction = async (fn: () => Promise<{ status: string; message?: string }>) => {
    setActionLoading(true)
    setActionMsg(null)
    try {
      const r = await fn()
      setActionMsg(r.message ?? r.status)
      await refetch()
    } catch (e) {
      setActionMsg(`Error: ${e instanceof Error ? e.message : 'Unknown'}`)
    } finally {
      setActionLoading(false)
    }
  }

  const doEmergencyStop = async () => {
    if (!confirm('⚠️ This will IMMEDIATELY stop all trading and close all open positions. Continue?')) return
    setActionLoading(true)
    setActionMsg(null)
    try {
      const r = await emergencyStop()
      const failed = r.positions_failed?.length ? ` FAILED to close: ${r.positions_failed.join(', ')}` : ''
      setActionMsg(`Emergency stop activated. Closed: ${r.positions_closed.join(', ') || 'none'}.${failed}`)
      await refetch()
    } catch (e) {
      setActionMsg(`Error: ${e instanceof Error ? e.message : 'Unknown'}`)
    } finally {
      setActionLoading(false)
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold text-gray-900">Risk Controls</h1>
        <p className="text-sm text-gray-500 mt-1">
          Manage bot operation. In paper mode — no real money at risk.
        </p>
      </div>

      <div className="rounded-lg bg-yellow-50 border border-yellow-200 p-3 flex items-start gap-2">
        <AlertTriangle className="w-4 h-4 text-yellow-600 shrink-0 mt-0.5" />
        <p className="text-xs text-yellow-800">
          <strong>Paper Trading Mode Active.</strong> All trades are simulated.
          Real trading requires explicit environment variable configuration and is disabled by default.
        </p>
      </div>

      {loading && <p className="text-sm text-gray-400">Loading risk status…</p>}

      {data && (
        <>
          {/* Status */}
          <Card title="Bot Status">
            <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
              <div>
                <p className="text-xs text-gray-400 mb-1">Bot Status</p>
                {data.emergency_stopped ? (
                  <Badge label="🚨 Emergency Stopped" variant="red" size="md" />
                ) : data.bot_running ? (
                  <Badge label="🟢 Running" variant="green" size="md" />
                ) : (
                  <Badge label="⏸ Paused" variant="yellow" size="md" />
                )}
              </div>
              <div>
                <p className="text-xs text-gray-400 mb-1">Trading Mode</p>
                <Badge label={data.paper_mode ? '📄 Paper' : '💰 Live'} variant={data.paper_mode ? 'blue' : 'red'} size="md" />
              </div>
              <div>
                <p className="text-xs text-gray-400 mb-1">Market</p>
                <Badge label={data.market_open ? '🟢 Open' : '🔴 Closed'} variant={data.market_open ? 'green' : 'gray'} size="md" />
              </div>
              <div>
                <p className="text-xs text-gray-400 mb-1">Trading Allowed</p>
                {data.trading_allowed ? (
                  <div className="flex items-center gap-1 text-green-600 text-sm font-medium">
                    <CheckCircle className="w-4 h-4" /> Yes
                  </div>
                ) : (
                  <div className="flex items-center gap-1 text-red-500 text-sm font-medium">
                    <StopCircle className="w-4 h-4" /> No
                  </div>
                )}
              </div>
              <div>
                <p className="text-xs text-gray-400 mb-1">Open Positions</p>
                <p className="text-sm font-medium">{data.open_positions} / {data.max_open_positions}</p>
              </div>
              <div>
                <p className="text-xs text-gray-400 mb-1">Trades Today</p>
                <p className="text-sm font-medium">{data.trades_today}</p>
              </div>
            </div>

            {/* Daily loss bar */}
            <div className="mt-4">
              <div className="flex justify-between text-xs text-gray-500 mb-1">
                <span>Daily Loss Limit</span>
                <span>${data.daily_loss_usd.toFixed(2)} / ${data.max_daily_loss_usd.toFixed(2)} ({data.daily_loss_pct.toFixed(0)}%)</span>
              </div>
              <div className="bg-gray-100 rounded-full h-2.5 overflow-hidden">
                <div
                  className={`h-2.5 rounded-full ${data.daily_loss_pct > 80 ? 'bg-red-500' : data.daily_loss_pct > 50 ? 'bg-yellow-500' : 'bg-green-500'}`}
                  style={{ width: `${Math.min(100, data.daily_loss_pct)}%` }}
                />
              </div>
            </div>

            {data.risk_warnings.length > 0 && (
              <ul className="mt-3 space-y-1">
                {data.risk_warnings.map((w, i) => (
                  <li key={i} className="flex items-center gap-1.5 text-xs text-yellow-700">
                    <AlertTriangle className="w-3 h-3" /> {w}
                  </li>
                ))}
              </ul>
            )}
          </Card>

          {/* Controls */}
          <Card title="Bot Controls">
            <div className="flex flex-wrap gap-3">
              <button
                onClick={() => doAction(pauseBot)}
                disabled={actionLoading || !data.bot_running || data.emergency_stopped}
                className="flex items-center gap-2 px-4 py-2 bg-yellow-500 text-white rounded-lg text-sm font-medium hover:bg-yellow-600 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
              >
                <Pause className="w-4 h-4" /> Pause Bot
              </button>
              <button
                onClick={() => doAction(resumeBot)}
                disabled={actionLoading || data.bot_running || data.emergency_stopped}
                className="flex items-center gap-2 px-4 py-2 bg-green-600 text-white rounded-lg text-sm font-medium hover:bg-green-700 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
              >
                <Play className="w-4 h-4" /> Resume Bot
              </button>
              <button
                onClick={doEmergencyStop}
                disabled={actionLoading || data.emergency_stopped}
                className="flex items-center gap-2 px-4 py-2 bg-red-600 text-white rounded-lg text-sm font-medium hover:bg-red-700 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
              >
                <StopCircle className="w-4 h-4" /> Emergency Stop
              </button>
              {data.emergency_stopped && (
                <button
                  onClick={() => {
                    if (confirm('Clear the emergency stop? The bot stays paused until you press Resume.')) {
                      doAction(resetEmergency)
                    }
                  }}
                  disabled={actionLoading}
                  className="flex items-center gap-2 px-4 py-2 bg-gray-700 text-white rounded-lg text-sm font-medium hover:bg-gray-800 disabled:opacity-40"
                >
                  <RotateCcw className="w-4 h-4" /> Reset Emergency Stop
                </button>
              )}
            </div>

            {actionMsg && (
              <div className="mt-3 p-2 rounded bg-gray-50 border border-gray-200">
                <p className="text-sm text-gray-700">{actionMsg}</p>
              </div>
            )}
          </Card>

          <RiskLimitsEditor />
          <p className="text-xs text-gray-400">
            Real trading requires <code className="bg-gray-100 px-1 py-0.5 rounded">REAL_TRADING_ENABLED=true</code> AND{' '}
            <code className="bg-gray-100 px-1 py-0.5 rounded">PAPER_TRADING_ONLY=false</code> in .env.
          </p>
        </>
      )}
    </div>
  )
}
