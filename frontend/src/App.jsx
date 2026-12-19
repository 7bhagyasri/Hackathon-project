import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  Activity,
  BarChart3,
  Bot,
  Compass,
  Database,
  FlaskConical,
  Menu,
  Play,
  Radio,
  Settings as SettingsIcon,
  ShieldAlert,
  Sparkles,
  Upload,
  X,
} from 'lucide-react';
import {
  fetchAuthMe,
  fetchDashboard,
  fetchFrictionFindings,
  fetchReport,
  fetchSessions,
  loadSyntheticDemo,
  runAnalysis,
  uploadCsvFile,
} from './api';
import ExecutiveDashboard from './components/ExecutiveDashboard';
import JourneyExplorer from './components/JourneyExplorer';
import FrictionIntelligence from './components/FrictionIntelligence';
import AIAssistant from './components/AIAssistant';
import RecoveryCenter from './components/RecoveryCenter';
import LiveActivityMonitor from './components/LiveActivityMonitor';
import RecoverySimulator from './components/RecoverySimulator';
import DataSources from './components/DataSources';
import Settings from './components/Settings';
import { CSV_MAX_BYTES, formatBytes } from './utils/formatters';

const NAV_GROUPS = [
  {
    label: 'Core Workflow',
    items: [
      { id: 'overview', label: 'Overview', icon: BarChart3, subtitle: 'Executive KPIs, conversion funnel, and prioritized queue' },
      { id: 'live', label: 'Live Activity', icon: Radio, subtitle: 'Persisted event feed via configurable HTTP polling' },
      { id: 'explorer', label: 'Journey Explorer', icon: Compass, subtitle: 'Chronological observed events vs inferred friction hypotheses' },
      { id: 'friction', label: 'Friction Intelligence', icon: ShieldAlert, subtitle: '0–100 heuristic risk breakdown, evidence, and EN+TE NLP' },
      { id: 'assistant', label: 'AI Assistant', icon: Bot, subtitle: 'Grounded troubleshooting for payment, delivery, and specs' },
      { id: 'recovery', label: 'Recovery Center', icon: Sparkles, subtitle: 'Human-reviewed outreach drafts, consent checks, and local workflow' },
    ],
  },
  {
    label: 'Simulation & Data',
    items: [
      { id: 'simulator', label: 'What-if Simulator', icon: FlaskConical, subtitle: 'Transparent scenario estimates under editable assumptions' },
      { id: 'sources', label: 'Data Sources', icon: Database, subtitle: 'CSV schema, upload validation, sample download, and batches' },
    ],
  },
  {
    label: 'Governance',
    items: [
      { id: 'settings', label: 'Admin & Settings', icon: SettingsIcon, subtitle: 'Login, RBAC roles, privacy masking, runtime status, and audit trail' },
    ],
  },
];

const ALL_NAV_ITEMS = NAV_GROUPS.flatMap((g) => g.items);

export default function App() {
  const [activeTab, setActiveTab] = useState('overview');
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [dashboard, setDashboard] = useState(null);
  const [sessions, setSessions] = useState([]);
  const [findings, setFindings] = useState([]);
  const [report, setReport] = useState(null);
  const [authMe, setAuthMe] = useState(null);
  const [selectedSessionId, setSelectedSessionId] = useState(null);
  const [sessionFilters, setSessionFilters] = useState({
    search: '',
    status: '',
    friction_category: '',
    risk_level: '',
  });
  const [loading, setLoading] = useState(false);
  const [busyLabel, setBusyLabel] = useState('');
  const [statusBanner, setStatusBanner] = useState('');
  const [errorBanner, setErrorBanner] = useState('');
  const [replaceOnUpload, setReplaceOnUpload] = useState(true);
  const fileInputRef = useRef(null);
  const didMountFiltersRef = useRef(false);
  const sessionFiltersRef = useRef(sessionFilters);
  sessionFiltersRef.current = sessionFilters;

  const refreshAll = useCallback(async (overrideFilters) => {
    const activeFilters = overrideFilters ?? sessionFiltersRef.current;
    setLoading(true);
    try {
      const meData = await fetchAuthMe().catch(() => null);
      if (meData) setAuthMe(meData);
      if (meData && !meData.authenticated) {
        setDashboard(null);
        setSessions([]);
        setFindings([]);
        setReport(null);
        setErrorBanner('');
        return;
      }

      const [dashData, sessData, fricData, repData] = await Promise.all([
        fetchDashboard(),
        fetchSessions(activeFilters),
        fetchFrictionFindings(),
        fetchReport(),
      ]);
      setDashboard(dashData);
      setSessions(sessData);
      setFindings(fricData);
      setReport(repData);
      setSelectedSessionId((prev) => prev || (sessData.length > 0 ? sessData[0].id : null));
      setErrorBanner('');
    } catch (err) {
      setErrorBanner(`Backend connection error: ${err.message}`);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshAll(sessionFiltersRef.current);
  }, [refreshAll]);

  useEffect(() => {
    if (!didMountFiltersRef.current) {
      didMountFiltersRef.current = true;
      return undefined;
    }
    if (authMe && !authMe.authenticated) return undefined;
    const timer = window.setTimeout(() => {
      fetchSessions(sessionFilters)
        .then(setSessions)
        .catch((err) => setErrorBanner(err.message));
    }, 180);
    return () => window.clearTimeout(timer);
  }, [sessionFilters, authMe]);

  const handleLoadDemo = async () => {
    setErrorBanner('');
    setStatusBanner('');
    setBusyLabel('Loading synthetic demo...');
    setLoading(true);
    try {
      const up = await loadSyntheticDemo(true);
      const an = await runAnalysis(true);
      setStatusBanner(
        `Loaded ${up.sessions_created_or_updated} synthetic demo sessions (${up.rows_ingested} events) and analyzed ${an.sessions_analyzed} sessions (${an.high_risk_count} high-risk heuristic indicators).`
      );
      setSelectedSessionId(null);
      await refreshAll();
    } catch (err) {
      setErrorBanner(err.message);
    } finally {
      setBusyLabel('');
      setLoading(false);
    }
  };

  const uploadValidatedFile = async (file, replaceOverride) => {
    if (!file) return;
    if (!file.name.toLowerCase().endsWith('.csv')) {
      setErrorBanner('Invalid file type. Only .csv files are supported.');
      return;
    }
    if (file.size <= 0) {
      setErrorBanner('Selected CSV file is empty.');
      return;
    }
    if (file.size > CSV_MAX_BYTES) {
      setErrorBanner(
        `File '${file.name}' (${formatBytes(file.size)}) exceeds the ${formatBytes(CSV_MAX_BYTES)} limit.`
      );
      return;
    }
    const shouldReplace = replaceOverride !== undefined ? replaceOverride : replaceOnUpload;
    setErrorBanner('');
    setStatusBanner('');
    setBusyLabel(`Uploading ${file.name}...`);
    setLoading(true);
    try {
      const up = await uploadCsvFile(file, shouldReplace);
      const an = await runAnalysis(true);
      setStatusBanner(
        `Uploaded '${up.batch_name}' (${shouldReplace ? 'replaced' : 'appended'}): ${up.sessions_created_or_updated} session(s), ${up.rows_ingested} event(s). Detected friction in ${an.friction_detected_count} session(s).`
      );
      setSelectedSessionId(null);
      await refreshAll();
    } catch (err) {
      setErrorBanner(err.message);
    } finally {
      setBusyLabel('');
      setLoading(false);
    }
  };

  const handleFileChange = async (event) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    await uploadValidatedFile(file);
  };

  const handleRunAnalysis = async () => {
    setErrorBanner('');
    setStatusBanner('');
    setBusyLabel('Running analysis...');
    setLoading(true);
    try {
      const an = await runAnalysis(true);
      setStatusBanner(
        `Analysis complete: ${an.sessions_analyzed} session(s) analyzed, ${an.friction_detected_count} friction finding(s), ${an.high_risk_count} high-risk.`
      );
      await refreshAll();
    } catch (err) {
      setErrorBanner(err.message);
    } finally {
      setBusyLabel('');
      setLoading(false);
    }
  };

  const handleNavigate = (tabId) => {
    setActiveTab(tabId);
    setSidebarOpen(false);
  };

  const handleInspectSession = (sessionId) => {
    setSelectedSessionId(sessionId);
    handleNavigate('explorer');
  };

  const handleJumpToRecovery = (sessionId) => {
    setSelectedSessionId(sessionId);
    handleNavigate('recovery');
  };

  const currentNav = ALL_NAV_ITEMS.find((item) => item.id === activeTab) || ALL_NAV_ITEMS[0];

  return (
    <div className="workspace-shell">
      <div
        className={`sidebar-backdrop ${sidebarOpen ? 'open' : ''}`}
        onClick={() => setSidebarOpen(false)}
        aria-hidden="true"
      />

      <aside className={`sidebar ${sidebarOpen ? 'open' : ''}`} aria-label="Primary Sidebar Navigation">
        <div className="sidebar-brand">
          <div className="brand-icon" aria-hidden="true">
            <Activity size={19} />
          </div>
          <div style={{ flex: 1 }}>
            <h1>JourneyPulse AI 2.0</h1>
            <span>Friction &amp; Recovery Ops</span>
          </div>
          {sidebarOpen && (
            <button
              className="btn btn-navy btn-sm"
              aria-label="Close navigation menu"
              onClick={() => setSidebarOpen(false)}
            >
              <X size={15} />
            </button>
          )}
        </div>

        <nav className="sidebar-nav">
          {NAV_GROUPS.map((group) => (
            <div key={group.label}>
              <div className="sidebar-section-label">{group.label}</div>
              {group.items.map((item) => {
                const Icon = item.icon;
                const active = activeTab === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    className={`sidebar-link ${active ? 'active' : ''}`}
                    aria-current={active ? 'page' : undefined}
                    onClick={() => handleNavigate(item.id)}
                  >
                    <Icon size={16} aria-hidden="true" />
                    <span>{item.label}</span>
                  </button>
                );
              })}
            </div>
          ))}
        </nav>

        <div className="sidebar-footer">
          <div>
            <strong>Actor:</strong> {authMe?.actor_id || 'local-reviewer'} ({authMe?.role || 'local_demo'})
          </div>
          <div style={{ marginTop: 4 }}>
            0–100 risk scores are transparent heuristics, not abandonment probabilities.
          </div>
        </div>
      </aside>

      <div className="workspace-main">
        <header className="topbar">
          <div className="topbar-left">
            <button
              type="button"
              className="mobile-menu-btn"
              aria-label="Open navigation menu"
              aria-expanded={sidebarOpen}
              onClick={() => setSidebarOpen(true)}
            >
              <Menu size={18} />
            </button>
            <div>
              <h2 className="topbar-title" style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                {currentNav.label}
                {dashboard?.synthetic_session_count > 0 && (
                  <span className="badge badge-synthetic">Synthetic Demo Data</span>
                )}
              </h2>
              <p className="topbar-subtitle">{currentNav.subtitle}</p>
            </div>
          </div>

          <div className="toolbar-actions">
            <input
              ref={fileInputRef}
              type="file"
              accept=".csv"
              style={{ display: 'none' }}
              onChange={handleFileChange}
            />
            <button
              type="button"
              className="btn btn-outline"
              disabled={loading}
              onClick={() => fileInputRef.current?.click()}
            >
              <Upload size={14} /> Upload CSV
            </button>
            <button
              type="button"
              className="btn btn-navy"
              disabled={loading}
              onClick={handleLoadDemo}
            >
              <Database size={14} /> Load Synthetic Demo
            </button>
            <button
              type="button"
              className="btn btn-primary"
              disabled={loading}
              onClick={handleRunAnalysis}
            >
              <Play size={14} /> {busyLabel || 'Run Analysis'}
            </button>
          </div>
        </header>

        <main className="main-content">
          {authMe && !authMe.authenticated && (
            <div className="banner banner-warning" role="status">
              <span>
                <strong>Authentication Required:</strong> RBAC is enabled on this workspace. Sign in
                under <strong>Admin &amp; Settings</strong> to upload data, run analysis, or approve recovery actions.
              </span>
              <button className="btn btn-outline btn-sm" onClick={() => handleNavigate('settings')}>
                Go to Sign In
              </button>
            </div>
          )}

          {errorBanner && (
            <div className="banner banner-error" role="alert">
              <span><strong>Error:</strong> {errorBanner}</span>
              <div style={{ display: 'flex', gap: 6 }}>
                <button className="btn btn-outline btn-sm" onClick={() => refreshAll()}>Retry</button>
                <button className="btn btn-outline btn-sm" onClick={() => setErrorBanner('')}>Dismiss</button>
              </div>
            </div>
          )}

          {statusBanner && (
            <div className="banner banner-success" role="status">
              <span>{statusBanner}</span>
              <button className="btn btn-outline btn-sm" onClick={() => setStatusBanner('')}>Dismiss</button>
            </div>
          )}

          {activeTab === 'overview' && (
            <ExecutiveDashboard
              dashboard={dashboard}
              sessions={sessions}
              report={report}
              onLoadDemo={handleLoadDemo}
              onInspectSession={handleInspectSession}
              onJumpToRecovery={handleJumpToRecovery}
              loading={loading}
            />
          )}

          {activeTab === 'live' && (
            <LiveActivityMonitor
              onInspectSession={handleInspectSession}
              onEventIngested={() => refreshAll()}
            />
          )}

          {activeTab === 'explorer' && (
            <JourneyExplorer
              sessions={sessions}
              selectedSessionId={selectedSessionId}
              onSelectSession={setSelectedSessionId}
              filters={sessionFilters}
              onFilterChange={setSessionFilters}
              onDataChanged={() => refreshAll()}
            />
          )}

          {activeTab === 'friction' && (
            <FrictionIntelligence
              findings={findings}
              onInspectSession={handleInspectSession}
              onJumpToRecovery={handleJumpToRecovery}
            />
          )}

          {activeTab === 'assistant' && (
            <AIAssistant
              sessions={sessions}
              selectedSessionId={selectedSessionId}
              onJumpToRecovery={handleJumpToRecovery}
            />
          )}

          {activeTab === 'recovery' && (
            <RecoveryCenter
              sessions={sessions}
              selectedSessionId={selectedSessionId}
              onSelectSession={setSelectedSessionId}
              onActionSaved={() => refreshAll()}
            />
          )}

          {activeTab === 'simulator' && (
            <RecoverySimulator sessions={sessions} />
          )}

          {activeTab === 'sources' && (
            <DataSources
              onUploadFile={uploadValidatedFile}
              onLoadDemo={handleLoadDemo}
              replaceOnUpload={replaceOnUpload}
              onToggleReplaceOnUpload={setReplaceOnUpload}
              busy={loading}
            />
          )}

          {activeTab === 'settings' && (
            <Settings
              onAuthChanged={() => refreshAll()}
              onDataChanged={() => refreshAll()}
            />
          )}
        </main>
      </div>
    </div>
  );
}
