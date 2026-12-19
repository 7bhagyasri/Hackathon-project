import React, { useEffect, useRef, useState } from 'react';
import {
  Database,
  Download,
  FileSpreadsheet,
  RefreshCw,
  Upload,
} from 'lucide-react';
import { fetchSystemStatus, getSampleCsvUrl } from '../api';
import { CSV_MAX_BYTES, formatBytes, formatDateTime } from '../utils/formatters';

export default function DataSources({
  onUploadFile,
  onLoadDemo,
  replaceOnUpload = true,
  onToggleReplaceOnUpload,
  busy,
}) {
  const [statusData, setStatusData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [localError, setLocalError] = useState('');
  const fileRef = useRef(null);

  const loadStatus = async () => {
    setLoading(true);
    setError('');
    try {
      const data = await fetchSystemStatus();
      setStatusData(data);
    } catch (err) {
      setError(err.message || 'Unable to fetch data source status.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadStatus();
  }, []);

  const handleFilePick = async (event) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    setLocalError('');
    if (!file) return;
    if (!file.name.toLowerCase().endsWith('.csv')) {
      setLocalError('Invalid file type. Only .csv files are accepted.');
      return;
    }
    if (file.size <= 0) {
      setLocalError('Selected CSV file is empty.');
      return;
    }
    if (file.size > CSV_MAX_BYTES) {
      setLocalError(`File too large (${formatBytes(file.size)}). Max allowed size is ${formatBytes(CSV_MAX_BYTES)}.`);
      return;
    }
    await onUploadFile(file, replaceOnUpload);
    await loadStatus();
  };

  return (
    <div>
      <div className="card" style={{ marginBottom: 16 }}>
        <div className="card-header">
          <div>
            <h3 className="card-title"><FileSpreadsheet size={16} color="#0284c7" /> Upload or Load Journey Data</h3>
            <p className="card-desc">
              Validate and ingest batch CSV files or load the clearly labelled 150-session synthetic demo
            </p>
          </div>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <input
              ref={fileRef}
              type="file"
              accept=".csv"
              style={{ display: 'none' }}
              onChange={handleFilePick}
            />
            <button className="btn btn-primary btn-sm" disabled={busy} onClick={() => fileRef.current?.click()}>
              <Upload size={14} /> Upload CSV (max 10 MB)
            </button>
            <button
              className="btn btn-navy btn-sm"
              disabled={busy}
              onClick={async () => {
                await onLoadDemo();
                await loadStatus();
              }}
            >
              <Database size={14} /> Load Synthetic Demo
            </button>
            <a className="btn btn-outline btn-sm" href={getSampleCsvUrl()} download="journeypulse_sample_schema.csv">
              <Download size={14} /> Download Sample CSV
            </a>
            <button className="btn btn-outline btn-sm" onClick={loadStatus} disabled={loading}>
              <RefreshCw size={14} /> Refresh
            </button>
          </div>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: (localError || error) ? 10 : 0 }}>
          <input
            id="sources-replace-toggle"
            type="checkbox"
            checked={replaceOnUpload}
            onChange={(e) => onToggleReplaceOnUpload && onToggleReplaceOnUpload(e.target.checked)}
          />
          <label htmlFor="sources-replace-toggle" style={{ fontSize: '0.82rem', color: '#334155', cursor: 'pointer' }}>
            Replace existing sessions on CSV upload (uncheck to append new batches)
          </label>
        </div>

        {localError && (
          <div className="banner banner-error" role="alert" style={{ marginBottom: 0 }}>
            <span><strong>Validation Error:</strong> {localError}</span>
          </div>
        )}
        {error && (
          <div className="banner banner-error" role="alert" style={{ marginBottom: 0 }}>
            <span><strong>Status Error:</strong> {error}</span>
          </div>
        )}
      </div>

      <div className="charts-grid">
        <div className="card">
          <h3 className="card-title" style={{ marginBottom: 8 }}>CSV Schema Reference</h3>
          <p className="card-desc" style={{ marginBottom: 10 }}>
            Derived live from <code>backend/app/ingestion.py</code> via <code>GET /api/system/status</code>
          </p>
          <div style={{ marginBottom: 12 }}>
            <div className="form-label">Required Columns</div>
            <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
              {(statusData?.required_csv_columns || ['customer_id', 'event_type', 'timestamp']).map((col) => (
                <span key={col} className="badge badge-critical">{col}</span>
              ))}
            </div>
          </div>
          <div style={{ marginBottom: 12 }}>
            <div className="form-label">Optional Columns</div>
            <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
              {(statusData?.optional_csv_columns || []).map((col) => (
                <span key={col} className="badge badge-neutral">{col}</span>
              ))}
            </div>
          </div>
          <div>
            <div className="form-label">Validation Rules</div>
            <ul style={{ margin: '4px 0 0', paddingLeft: 18, fontSize: '0.82rem', color: '#475569' }}>
              <li>UTF-8 encoded <code>.csv</code> files only; max size {statusData?.config?.max_upload_mb ?? 10} MB.</li>
              <li>Timestamps must be valid ISO-8601; <code>POST /api/events</code> requires timezone-aware UTC/offsets.</li>
              <li><code>cart_value</code> must be numeric and non-negative.</li>
              <li>Duplicate <code>event_uid</code> values are safely skipped (idempotent ingestion).</li>
            </ul>
          </div>
        </div>

        <div className="card">
          <h3 className="card-title" style={{ marginBottom: 8 }}>Synthetic Demo &amp; Event API</h3>
          <div className="banner banner-warning" style={{ marginBottom: 12 }}>
            <div>
              <strong>Synthetic Demo Notice:</strong> The built-in 150-session dataset uses fake
              customer IDs (<code>SYN-CUST-*</code>) and <code>@example-synthetic.test</code>{' '}
              addresses. It is solely for product demonstration and testing.
            </div>
          </div>
          <div className="form-label">Programmatic Event Ingestion (<code>POST /api/events</code>)</div>
          <div className="formula-box">
            {`{
  "batch_name": "storefront_checkout",
  "events": [{
    "event_uid": "evt-unique-001",
    "session_key": "sess-1001",
    "customer_id": "cust-anon-42",
    "timestamp": "2026-12-19T10:15:00Z",
    "event_type": "payment_failed",
    "page": "/checkout/payment",
    "cart_value": 149.0,
    "error_code": "CARD_DECLINED_3DS"
  }]
}`}
          </div>
        </div>
      </div>

      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">Recent Ingestion Batches</h3>
            <p className="card-desc">Persisted batch audit from SQLite (<code>ingestion_batches</code>)</p>
          </div>
        </div>
        {loading && !statusData ? (
          <div className="skeleton" style={{ height: 120 }} />
        ) : (statusData?.recent_batches || []).length === 0 ? (
          <p style={{ fontSize: '0.84rem', color: '#64748b', margin: 0 }}>
            No ingestion batches recorded yet. Upload a CSV, load the synthetic demo, or post to{' '}
            <code>/api/events</code>.
          </p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Batch Name</th>
                  <th>Source</th>
                  <th>Received</th>
                  <th>Inserted</th>
                  <th>Dupes Skipped</th>
                  <th>Rejected</th>
                  <th>Sessions</th>
                  <th>Timestamp</th>
                </tr>
              </thead>
              <tbody>
                {statusData.recent_batches.map((b) => (
                  <tr key={b.id}>
                    <td>
                      <strong>{b.batch_name}</strong>{' '}
                      {b.is_synthetic && <span className="badge badge-synthetic">Synthetic</span>}
                    </td>
                    <td><code>{b.source_type}</code></td>
                    <td>{b.rows_received}</td>
                    <td>{b.rows_inserted}</td>
                    <td>{b.duplicates_skipped}</td>
                    <td>{b.rows_rejected}</td>
                    <td>{b.sessions_touched}</td>
                    <td style={{ fontSize: '0.78rem', whiteSpace: 'nowrap' }}>
                      {formatDateTime(b.created_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
