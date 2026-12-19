import React, { useCallback, useEffect, useState } from 'react';
import {
  EyeOff,
  KeyRound,
  LogOut,
  RefreshCw,
  Shield,
  SlidersHorizontal,
  UserPlus,
} from 'lucide-react';
import {
  addSuppressionEntry,
  bootstrapAdmin,
  createAdminUser,
  fetchAdminUsers,
  fetchAuditEvents,
  fetchAuthMe,
  fetchSuppressionList,
  fetchSystemStatus,
  loginUser,
  logoutUser,
  maskStoredPii,
} from '../api';
import { formatDateTime } from '../utils/formatters';

export default function Settings({ onAuthChanged, onDataChanged }) {
  const [statusData, setStatusData] = useState(null);
  const [auditEvents, setAuditEvents] = useState([]);
  const [authMe, setAuthMe] = useState(null);
  const [users, setUsers] = useState([]);
  const [suppressionList, setSuppressionList] = useState([]);
  const [supIdent, setSupIdent] = useState('');
  const [supChannel, setSupChannel] = useState('all');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [actionMsg, setActionMsg] = useState('');

  // Auth forms (never hardcoded credentials)
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [newUsername, setNewUsername] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [newRole, setNewRole] = useState('analyst');
  const [busy, setBusy] = useState(false);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [sys, aud, me] = await Promise.all([
        fetchSystemStatus(),
        fetchAuditEvents(30),
        fetchAuthMe(),
      ]);
      setStatusData(sys);
      setAuditEvents(Array.isArray(aud) ? aud : []);
      setAuthMe(me);

      if (me?.role === 'admin' || me?.role === 'local_demo_admin') {
        try {
          const userRows = await fetchAdminUsers();
          setUsers(Array.isArray(userRows) ? userRows : []);
        } catch {
          setUsers([]);
        }
      } else {
        setUsers([]);
      }

      if (me?.role === 'admin' || me?.role === 'analyst' || me?.role === 'local_demo_admin') {
        try {
          const supRows = await fetchSuppressionList();
          setSuppressionList(Array.isArray(supRows) ? supRows : []);
        } catch {
          setSuppressionList([]);
        }
      }
    } catch (err) {
      setError(err.message || 'Failed to load runtime status.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleBootstrapOrLogin = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    setActionMsg('');
    try {
      if (authMe?.bootstrap_available) {
        const res = await bootstrapAdmin({ username, password });
        setActionMsg(`Initial admin '${res.username}' created and signed in (RBAC now active).`);
      } else {
        const res = await loginUser({ username, password });
        setActionMsg(`Signed in as '${res.username}' (role: ${res.role}).`);
      }
      setPassword('');
      await loadAll();
      if (onAuthChanged) onAuthChanged();
    } catch (err) {
      setError(err.message || 'Authentication failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleLogout = async () => {
    logoutUser();
    setActionMsg('Signed out locally.');
    await loadAll();
    if (onAuthChanged) onAuthChanged();
  };

  const handleCreateUser = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    setActionMsg('');
    try {
      const created = await createAdminUser({
        username: newUsername,
        password: newPassword,
        role: newRole,
      });
      setActionMsg(`Created account '${created.username}' with role '${created.role}'.`);
      setNewUsername('');
      setNewPassword('');
      await loadAll();
    } catch (err) {
      setError(err.message || 'Failed to create user.');
    } finally {
      setBusy(false);
    }
  };

  const handleMaskPii = async () => {
    setBusy(true);
    setError('');
    setActionMsg('');
    try {
      const res = await maskStoredPii();
      setActionMsg(res.message);
      await loadAll();
      if (onDataChanged) onDataChanged();
    } catch (err) {
      setError(err.message || 'Failed to mask PII.');
    } finally {
      setBusy(false);
    }
  };

  const handleAddSuppression = async (e) => {
    e.preventDefault();
    if (!supIdent.trim()) return;
    setBusy(true);
    setError('');
    setActionMsg('');
    try {
      const added = await addSuppressionEntry({
        identifier: supIdent.trim(),
        channel: supChannel,
        reason: 'operator_opt_out',
      });
      setActionMsg(`Added '${added.identifier}' to suppression list (${added.channel}).`);
      setSupIdent('');
      await loadAll();
    } catch (err) {
      setError(err.message || 'Failed to add suppression entry.');
    } finally {
      setBusy(false);
    }
  };

  const cfg = statusData?.config || {};
  const counts = statusData?.counts || {};
  const isAdminCapable = authMe?.role === 'admin' || authMe?.role === 'local_demo_admin';

  return (
    <div>
      <div className="banner banner-info">
        <div>
          <strong>Admin, Security &amp; Privacy Controls:</strong> Local demo mode runs without
          credentials when zero user accounts exist. Creating the first admin account enables
          PBKDF2-SHA256 login, signed HMAC session tokens, and RBAC enforcement (<code>admin</code>,{' '}
          <code>analyst</code>, <code>viewer</code>). No secrets or raw environment values are exposed.
        </div>
        <button className="btn btn-outline btn-sm" onClick={loadAll} disabled={loading}>
          <RefreshCw size={13} /> Refresh
        </button>
      </div>

      {error && (
        <div className="banner banner-error" role="alert">
          <span><strong>Error:</strong> {error}</span>
        </div>
      )}

      {actionMsg && (
        <div className="banner banner-success" role="status">
          <span>{actionMsg}</span>
        </div>
      )}

      <div className="charts-grid">
        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title"><KeyRound size={16} color="#0284c7" /> Access &amp; Authentication</h3>
              <p className="card-desc">
                {authMe?.bootstrap_available
                  ? 'Currently in Local Demo Mode (no accounts created). Optionally bootstrap an admin account.'
                  : authMe?.authenticated
                  ? `Signed in as ${authMe.actor_id} (${authMe.role})`
                  : 'RBAC is active — sign in to perform mutating or admin operations.'}
              </p>
            </div>
            {authMe?.auth_mode === 'session_token' && (
              <button type="button" className="btn btn-outline btn-sm" onClick={handleLogout}>
                <LogOut size={13} /> Sign Out
              </button>
            )}
          </div>

          <form onSubmit={handleBootstrapOrLogin} style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div>
              <label className="form-label" htmlFor="auth-username">Username</label>
              <input
                id="auth-username"
                className="input"
                style={{ width: '100%' }}
                placeholder="e.g. ops_admin"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                required
              />
            </div>
            <div>
              <label className="form-label" htmlFor="auth-password">Password (min 8 chars)</label>
              <input
                id="auth-password"
                type="password"
                className="input"
                style={{ width: '100%' }}
                placeholder="Enter strong password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                minLength={8}
              />
            </div>
            <button type="submit" className="btn btn-primary" disabled={busy}>
              {authMe?.bootstrap_available ? 'Bootstrap Initial Admin Account' : 'Sign In'}
            </button>
          </form>
        </div>

        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title"><EyeOff size={16} color="#0284c7" /> Privacy &amp; Role Management</h3>
              <p className="card-desc">Anonymize persisted PII and manage operator RBAC roles</p>
            </div>
          </div>

          <div style={{ marginBottom: 14, padding: 10, background: '#f8fafc', borderRadius: 8, border: '1px solid #e2e8f0' }}>
            <div style={{ fontSize: '0.82rem', marginBottom: 8, color: '#334155' }}>
              Anonymize stored <code>customer_name</code> and mask <code>customer_email</code> across all
              persisted SQLite sessions (logged to audit trail).
            </div>
            <button
              type="button"
              className="btn btn-outline btn-sm"
              disabled={busy || !isAdminCapable}
              onClick={handleMaskPii}
            >
              <EyeOff size={13} /> Anonymize Stored Session PII
            </button>
          </div>

          {isAdminCapable && (
            <form onSubmit={handleCreateUser} style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              <div className="form-label" style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
                <UserPlus size={13} /> Add Operator Account ({users.length} existing)
              </div>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                <input
                  aria-label="New operator username"
                  className="input"
                  style={{ flex: '1 1 120px' }}
                  placeholder="username"
                  value={newUsername}
                  onChange={(e) => setNewUsername(e.target.value)}
                  required
                />
                <input
                  aria-label="New operator password"
                  type="password"
                  className="input"
                  style={{ flex: '1 1 120px' }}
                  placeholder="password (8+)"
                  minLength={8}
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  required
                />
                <select
                  aria-label="New operator role"
                  className="select"
                  value={newRole}
                  onChange={(e) => setNewRole(e.target.value)}
                >
                  <option value="analyst">analyst</option>
                  <option value="viewer">viewer</option>
                  <option value="admin">admin</option>
                </select>
                <button type="submit" className="btn btn-navy btn-sm" disabled={busy}>
                  Create
                </button>
              </div>
              {users.length > 0 && (
                <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginTop: 4 }}>
                  {users.map((u) => (
                    <span key={u.id} className="badge badge-neutral">
                      {u.username} ({u.role})
                    </span>
                  ))}
                </div>
              )}
            </form>
          )}
        </div>
      </div>

      {loading && !statusData ? (
        <div className="card">
          <div className="skeleton" style={{ height: 140 }} />
        </div>
      ) : statusData ? (
        <>
          <div className="card" style={{ marginBottom: 16 }}>
            <div className="card-header">
              <h3 className="card-title"><SlidersHorizontal size={16} color="#0284c7" /> Runtime Configuration</h3>
              <span className={`badge ${cfg.local_demo_mode ? 'badge-medium' : 'badge-low'}`}>
                {cfg.local_demo_mode ? 'Local Demo Mode (No Auth)' : 'RBAC / Key Auth Active'}
              </span>
            </div>
            <div className="info-grid">
              <div className="info-tile">
                <div className="info-tile-label">Product / Version</div>
                <div className="info-tile-value">{statusData.product} ({statusData.version})</div>
              </div>
              <div className="info-tile">
                <div className="info-tile-label">Environment</div>
                <div className="info-tile-value">{cfg.environment || 'development'}</div>
              </div>
              <div className="info-tile">
                <div className="info-tile-label">Database Backend</div>
                <div className="info-tile-value">{cfg.database_backend || 'sqlite'}</div>
              </div>
              <div className="info-tile">
                <div className="info-tile-label">Upload / Batch Limits</div>
                <div className="info-tile-value">
                  {cfg.max_upload_mb} MB CSV · {cfg.max_event_batch_size} events/batch
                </div>
              </div>
              <div className="info-tile">
                <div className="info-tile-label">CORS Origins Configured</div>
                <div className="info-tile-value">
                  {cfg.cors_origins_configured ? `Custom (${cfg.cors_origin_count})` : `Local defaults (${cfg.cors_origin_count})`}
                </div>
              </div>
              <div className="info-tile">
                <div className="info-tile-label">External Email / SMS Dispatch</div>
                <div className="info-tile-value" style={{ color: (cfg.external_email_dispatch_enabled || cfg.external_sms_dispatch_enabled) ? '#059669' : '#d97706' }}>
                  SMTP: {cfg.external_email_dispatch_enabled ? 'Configured' : 'Unconfigured'} · SMS: {cfg.external_sms_dispatch_enabled ? 'Configured' : 'Unconfigured'}
                </div>
              </div>
            </div>
          </div>

          <div className="card" style={{ marginBottom: 16 }}>
            <div className="card-header">
              <div>
                <h3 className="card-title">Opt-Out &amp; Suppression List ({suppressionList.length})</h3>
                <p className="card-desc">Blocks external Email/SMS dispatch for opted-out emails, phones, or customer IDs</p>
              </div>
            </div>
            <form onSubmit={handleAddSuppression} style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 10 }}>
              <input
                aria-label="Opt-out identifier"
                className="input"
                style={{ flex: '1 1 220px' }}
                placeholder="email, phone, or customer_id"
                value={supIdent}
                onChange={(e) => setSupIdent(e.target.value)}
              />
              <select
                aria-label="Suppression channel"
                className="select"
                value={supChannel}
                onChange={(e) => setSupChannel(e.target.value)}
              >
                <option value="all">All Channels</option>
                <option value="email">Email Only</option>
                <option value="sms">SMS Only</option>
              </select>
              <button type="submit" className="btn btn-navy btn-sm" disabled={busy || !supIdent.trim()}>
                Add Opt-Out
              </button>
            </form>
            {suppressionList.length > 0 && (
              <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                {suppressionList.map((s) => (
                  <span key={s.id} className="badge badge-critical">
                    {s.identifier} ({s.channel})
                  </span>
                ))}
              </div>
            )}
          </div>

          <div className="charts-grid">
            <div className="card">
              <h3 className="card-title" style={{ marginBottom: 10 }}>Database Record Counts</h3>
              <div className="info-grid">
                {Object.entries(counts).map(([k, v]) => (
                  <div key={k} className="info-tile">
                    <div className="info-tile-label">{k.replace(/_/g, ' ')}</div>
                    <div className="info-tile-value">{Number(v).toLocaleString()}</div>
                  </div>
                ))}
              </div>
            </div>

            <div className="card">
              <h3 className="card-title" style={{ marginBottom: 8 }}>
                <Shield size={16} color="#0284c7" /> Active Governance Disclosures
              </h3>
              <ul style={{ margin: 0, paddingLeft: 18, fontSize: '0.82rem', color: '#475569' }}>
                {(statusData.disclosures || []).map((d, i) => (
                  <li key={i} style={{ marginBottom: 5 }}>{d}</li>
                ))}
              </ul>
            </div>
          </div>

          <div className="card">
            <div className="card-header">
              <div>
                <h3 className="card-title">Recent Governance &amp; Recovery Audit Trail</h3>
                <p className="card-desc">Human-reviewed status, privacy masking, and account events persisted in SQLite</p>
              </div>
            </div>
            {auditEvents.length === 0 ? (
              <p style={{ fontSize: '0.84rem', color: '#64748b', margin: 0 }}>
                No audit events recorded yet. Edit/approve a recovery draft or mask PII to create an audit record.
              </p>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Time</th>
                      <th>Action</th>
                      <th>Actor</th>
                      <th>Status / Role</th>
                      <th>Summary</th>
                    </tr>
                  </thead>
                  <tbody>
                    {auditEvents.map((ev) => (
                      <tr key={ev.id}>
                        <td style={{ whiteSpace: 'nowrap', fontSize: '0.78rem' }}>{formatDateTime(ev.created_at)}</td>
                        <td><code>{ev.action_type}</code></td>
                        <td>
                          <code>{ev.actor_id}</code>
                          <div style={{ fontSize: '0.72rem', color: '#64748b' }}>{ev.auth_mode}</div>
                        </td>
                        <td>
                          {ev.previous_status || '—'} → <strong>{ev.new_status || '—'}</strong>
                        </td>
                        <td style={{ fontSize: '0.8rem' }}>{ev.summary}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      ) : null}
    </div>
  );
}
