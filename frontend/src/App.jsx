import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  Activity,
  BarChart3,
  Compass,
  Database,
  Play,
  ShieldAlert,
  Sparkles,
  Upload,
} from 'lucide-react';
import {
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
import RecoveryCenter from './components/RecoveryCenter';

const TABS = [
  { id: 'dashboard', label: 'Executive Dashboard', icon: BarChart3 },
  { id: 'explorer', label: 'Journey Explorer', icon: Compass },
  { id: 'friction', label: 'Friction Intelligence', icon: ShieldAlert },
  { id: 'recovery', label: 'Recovery Center', icon: Sparkles },
];

export default function App() {
  const [activeTab, setActiveTab] = useState('dashboard');
  const [dashboard, setDashboard] = useState(null);
  const [sessions, setSessions] = useState([]);
  const [findings, setFindings] = useState([]);
  const [report, setReport] = useState(null);
  const [selectedSessionId, setSelectedSessionId] = useState(null);
  const [sessionFilters, setSessionFilters] = useState({
    search: '',
    status: '',
    friction_category: '',
  });
  const [loading, setLoading] = useState(false);
  const [busyLabel, setBusyLabel] = useState('');
  const [statusBanner, setStatusBanner] = useState('');
  const [errorBanner, setErrorBanner] = useState('');
  const fileInputRef = useRef(null);
  const didMountFiltersRef = useRef(false);

  const refreshAll = useCallback(async (filters = sessionFilters) => {
    setLoading(true);
    try {
      const [dashData, sessData, fricData, repData] = await Promise.all([
        fetchDashboard(),
        fetchSessions(filters),
        fetchFrictionFindings(),
        fetchReport(),
      ]);
      setDashboard(dashData);
      setSessions(sessData);
      setFindings(fricData);
      setReport(repData);
      if (sessData.length > 0 && !selectedSessionId) {
        setSelectedSessionId(sessData[0].id);
      }
    } catch (err) {
      setErrorBanner(`Backend connection error: ${err.message}`);
    } finally {
      setLoading(false);
    }
  }, [selectedSessionId, sessionFilters]);

  useEffect(() => {
    refreshAll(sessionFilters);
  }, []);

  useEffect(() => {
    if (!didMountFiltersRef.current) {
      didMountFiltersRef.current = true;
      return;
    }
    const timer = setTimeout(() => {
      fetchSessions(sessionFilters)
        .then(setSessions)
        .catch((err) => setErrorBanner(err.message));
    }, 180);
    return () => clearTimeout(timer);
  }, [sessionFilters]);

  const handleLoadDemo = async () => {
    setErrorBanner('');
    setStatusBanner('');
    setBusyLabel('Loading synthetic demo & running analysis...');
    setLoading(true);
    try {
      const up = await loadSyntheticDemo(true);
      const an = await runAnalysis(true);
      setStatusBanner(
        `Loaded ${up.sessions_created_or_updated} synthetic demo sessions (${up.rows_ingested} events) and analyzed ${an.sessions_analyzed} sessions (${an.high_risk_count} high-risk).`
      );
      setSelectedSessionId(null);
      await refreshAll(sessionFilters);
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
    if (!file) return;
    setErrorBanner('');
    setStatusBanner('');
    setBusyLabel(`Uploading ${file.name} & analyzing...`);
    setLoading(true);
    try {
      const up = await uploadCsvFile(file, true);
      const an = await runAnalysis(true);
      setStatusBanner(
        `Uploaded '${up.batch_name}': ${up.sessions_created_or_updated} sessions (${up.rows_ingested} events). Detected friction in ${an.friction_detected_count} session(s).`
      );
      setSelectedSessionId(null);
      await refreshAll(sessionFilters);
    } catch (err) {
      setErrorBanner(err.message);
    } finally {
      setBusyLabel('');
      setLoading(false);
    }
  };

  const handleRunAnalysis = async () => {
    setErrorBanner('');
    setStatusBanner('');
    setBusyLabel('Running friction, risk & recovery analysis...');
    setLoading(true);
    try {
      const an = await runAnalysis(true);
      setStatusBanner(
        `Analysis complete: ${an.sessions_analyzed} sessions processed, ${an.friction_detected_count} friction findings, ${an.high_risk_count} high-risk.`
      );
      await refreshAll(sessionFilters);
    } catch (err) {
      setErrorBanner(err.message);
    } finally {
      setBusyLabel('');
      setLoading(false);
    }
  };

  const handleInspectSession = (sessionId) => {
    setSelectedSessionId(sessionId);
    setActiveTab('explorer');
  };

  const handleJumpToRecovery = (sessionId) => {
    setSelectedSessionId(sessionId);
    setActiveTab('recovery');
  };

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <div className="brand-icon">
            <Activity size={20} />
          </div>
          <div>
            <h1>JourneyPulse AI</h1>
            <p>Explainable Customer Journey Friction Detection &amp; Recovery Assistant</p>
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
            className="btn btn-secondary"
            disabled={loading}
            onClick={() => fileInputRef.current?.click()}
          >
            <Upload size={15} /> Upload CSV
          </button>
          <button
            className="btn btn-secondary"
            disabled={loading}
            onClick={handleLoadDemo}
          >
            <Database size={15} /> Load Synthetic Demo
          </button>
          <button
            className="btn btn-primary"
            disabled={loading}
            onClick={handleRunAnalysis}
          >
            <Play size={15} /> {busyLabel ? busyLabel : 'Run Analysis'}
          </button>
        </div>
      </header>

      <nav className="nav-tabs" aria-label="Primary Navigation">
        {TABS.map((tab) => {
          const Icon = tab.icon;
          return (
            <button
              key={tab.id}
              className={`nav-tab ${activeTab === tab.id ? 'active' : ''}`}
              onClick={() => setActiveTab(tab.id)}
            >
              <Icon size={16} />
              {tab.label}
            </button>
          );
        })}
      </nav>

      <main className="main-content">
        {errorBanner && (
          <div className="banner banner-error">
            <span>
              <strong>Error:</strong> {errorBanner}
            </span>
            <button
              className="btn btn-outline"
              style={{ padding: '2px 8px', fontSize: '0.75rem' }}
              onClick={() => setErrorBanner('')}
            >
              Dismiss
            </button>
          </div>
        )}

        {statusBanner && (
          <div className="banner banner-success">
            <span>{statusBanner}</span>
            <button
              className="btn btn-outline"
              style={{ padding: '2px 8px', fontSize: '0.75rem' }}
              onClick={() => setStatusBanner('')}
            >
              Dismiss
            </button>
          </div>
        )}

        {loading && !dashboard && (
          <div className="card" style={{ textAlign: 'center', padding: 36 }}>
            Loading JourneyPulse AI workspace...
          </div>
        )}

        {activeTab === 'dashboard' && (
          <ExecutiveDashboard
            dashboard={dashboard}
            report={report}
            onLoadDemo={handleLoadDemo}
            loading={loading}
          />
        )}

        {activeTab === 'explorer' && (
          <JourneyExplorer
            sessions={sessions}
            selectedSessionId={selectedSessionId}
            onSelectSession={setSelectedSessionId}
            filters={sessionFilters}
            onFilterChange={setSessionFilters}
            onDataChanged={() => refreshAll(sessionFilters)}
          />
        )}

        {activeTab === 'friction' && (
          <FrictionIntelligence
            findings={findings}
            onInspectSession={handleInspectSession}
            onJumpToRecovery={handleJumpToRecovery}
          />
        )}

        {activeTab === 'recovery' && (
          <RecoveryCenter
            sessions={sessions}
            selectedSessionId={selectedSessionId}
            onSelectSession={setSelectedSessionId}
            onActionSaved={() => refreshAll(sessionFilters)}
          />
        )}
      </main>
    </div>
  );
}
