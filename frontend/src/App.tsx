import { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import { AnomalyChart } from "./components/AnomalyChart";
import { HeaderBar, type ActiveTab } from "./components/HeaderBar";
import { IncidentAssistantDrawer } from "./components/IncidentAssistantDrawer";
import { IncidentQueue } from "./components/IncidentQueue";
import { IngestModal } from "./components/IngestModal";
import { KnowledgeBaseTab } from "./components/KnowledgeBaseTab";
import { KpiCards } from "./components/KpiCards";
import { LiveLogStream } from "./components/LiveLogStream";
import { SettingsTab } from "./components/SettingsTab";
import { SimulatorControls } from "./components/SimulatorControls";
import type {
  DashboardSnapshot,
  DashboardStats,
  DetectorSettings,
  Incident,
  KnowledgeBaseStatus,
  MetricBucket,
  ParsedLog,
  SimulatorStatus,
} from "./types";

const DEFAULT_SETTINGS: DetectorSettings = {
  bucket_seconds: 5,
  window_size: 12,
  z_threshold: 2.5,
  min_errors_for_alert: 3,
  cooldown_seconds: 20,
};

const DEFAULT_STATS: DashboardStats = {
  total_incidents: 0,
  open_incidents: 0,
  investigating_incidents: 0,
  resolved_incidents: 0,
  peak_z_score: 0,
  avg_similarity: 0,
};

const DEFAULT_SIM: SimulatorStatus = {
  simulator_running: true,
  scenario: "normal",
  rate_per_sec: 3,
  available_scenarios: { normal: "Healthy mixed traffic" },
  log_file: "",
  connected_ws_clients: 0,
};

function getWebSocketUrl(): string {
  const protocol = window.location.protocol === "https:" ? "wss" : "ws";
  return `${protocol}://${window.location.host}/ws/stream`;
}

export function App() {
  const [activeTab, setActiveTab] = useState<ActiveTab>("monitor");
  const [wsConnected, setWsConnected] = useState(false);
  const [logs, setLogs] = useState<ParsedLog[]>([]);
  const [metrics, setMetrics] = useState<MetricBucket[]>([]);
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [stats, setStats] = useState<DashboardStats>(DEFAULT_STATS);
  const [settings, setSettings] = useState<DetectorSettings>(DEFAULT_SETTINGS);
  const [simulator, setSimulator] = useState<SimulatorStatus>(DEFAULT_SIM);
  const [kb, setKb] = useState<KnowledgeBaseStatus | null>(null);
  const [selectedIncident, setSelectedIncident] = useState<Incident | null>(null);
  const [ingestOpen, setIngestOpen] = useState(false);
  const [toast, setToast] = useState<string | null>(null);

  const showToast = useCallback((msg: string) => {
    setToast(msg);
    setTimeout(() => setToast(null), 3500);
  }, []);

  const applySnapshot = useCallback((snap: DashboardSnapshot) => {
    setLogs(snap.logs || []);
    setMetrics(snap.metrics || []);
    setIncidents(snap.incidents || []);
    setStats(snap.stats || DEFAULT_STATS);
    setSettings(snap.settings || DEFAULT_SETTINGS);
    setSimulator(snap.simulator || DEFAULT_SIM);
    setKb(snap.knowledge_base || null);
  }, []);

  const refreshDashboard = useCallback(async () => {
    try {
      const snap = await api.getDashboard();
      applySnapshot(snap);
    } catch {
      // Initial retry handled by WS reconnect
    }
  }, [applySnapshot]);

  useEffect(() => {
    refreshDashboard();

    let ws: WebSocket | null = null;
    let reconnectTimer: number | null = null;
    let unmounted = false;

    const connect = () => {
      if (unmounted) return;
      ws = new WebSocket(getWebSocketUrl());

      ws.onopen = () => {
        setWsConnected(true);
        refreshDashboard();
      };

      ws.onmessage = (evt) => {
        try {
          const msg = JSON.parse(evt.data);
          if (msg.type === "snapshot") {
            applySnapshot(msg.payload as DashboardSnapshot);
          } else if (msg.type === "log") {
            const logItem = msg.payload as ParsedLog;
            setLogs((prev) => [...prev.slice(-149), logItem]);
          } else if (msg.type === "metric") {
            const bucket = msg.payload as MetricBucket;
            setMetrics((prev) => {
              const idx = prev.findIndex((b) => b.bucket_ts === bucket.bucket_ts);
              if (idx >= 0) {
                const next = [...prev];
                next[idx] = bucket;
                return next;
              }
              return [...prev.slice(-39), bucket];
            });
          } else if (msg.type === "incident") {
            const { incident, created } = msg.payload as {
              incident: Incident;
              created: boolean;
            };
            setIncidents((prev) => {
              const without = prev.filter((item) => item.id !== incident.id);
              return [incident, ...without];
            });
            setSelectedIncident((prev) => (prev && prev.id === incident.id ? incident : prev));
            if (created) {
              showToast(
                `Anomaly #${incident.id}: ${incident.service} (Z=${incident.z_score.toFixed(2)}σ)`
              );
            }
            // Refresh aggregate stats lightly
            api.getDashboard().then((s) => {
              setStats(s.stats);
              setKb(s.knowledge_base);
            }).catch(() => {});
          }
        } catch {
          // Ignore malformed frame
        }
      };

      ws.onclose = () => {
        setWsConnected(false);
        if (!unmounted) {
          reconnectTimer = window.setTimeout(connect, 2000);
        }
      };

      ws.onerror = () => {
        ws?.close();
      };
    };

    connect();
    const fallbackTimer = window.setInterval(() => {
      if (!ws || ws.readyState !== WebSocket.OPEN) {
        refreshDashboard();
      }
    }, 6000);
    return () => {
      unmounted = true;
      window.clearInterval(fallbackTimer);
      if (reconnectTimer) window.clearTimeout(reconnectTimer);
      ws?.close();
    };
  }, [applySnapshot, refreshDashboard, showToast]);

  const latestMetric = metrics.length > 0 ? metrics[metrics.length - 1] : null;

  const handleToggleRunning = async () => {
    const updated = await api.configureSimulator({
      simulator_running: !simulator.simulator_running,
    });
    setSimulator(updated);
  };

  const handleScenarioChange = async (scenario: string) => {
    const updated = await api.configureSimulator({ scenario });
    setSimulator(updated);
  };

  const handleRateChange = async (rate: number) => {
    const updated = await api.configureSimulator({ rate_per_sec: rate });
    setSimulator(updated);
  };

  const handleBurst = async (scenario: string) => {
    await api.triggerBurst(scenario, 12);
    if (!wsConnected) {
      await refreshDashboard();
    }
    showToast(`Injected 12-log ${scenario} burst into real-time tailer`);
  };

  const handleIncidentUpdated = (updated: Incident) => {
    setIncidents((prev) => prev.map((inc) => (inc.id === updated.id ? updated : inc)));
    setSelectedIncident(updated);
    refreshDashboard();
  };

  const handleResetDemo = async () => {
    await api.resetDemo();
    setSelectedIncident(null);
    await refreshDashboard();
    showToast("Cleared incidents and metric history");
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <HeaderBar
        wsConnected={wsConnected}
        activeTab={activeTab}
        onTabChange={setActiveTab}
        kb={kb}
        onOpenIngest={() => setIngestOpen(true)}
        onResetDemo={handleResetDemo}
      />

      <main className="mx-auto max-w-[1600px] space-y-4 px-4 py-5 sm:px-6">
        {activeTab === "monitor" && (
          <>
            <KpiCards latestMetric={latestMetric} settings={settings} stats={stats} />

            <SimulatorControls
              simulator={simulator}
              onToggleRunning={handleToggleRunning}
              onScenarioChange={handleScenarioChange}
              onRateChange={handleRateChange}
              onBurst={handleBurst}
            />

            <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
              <div className="space-y-4 xl:col-span-8">
                <AnomalyChart metrics={metrics} settings={settings} />
                <LiveLogStream logs={logs} />
              </div>

              <div className="xl:col-span-4">
                <IncidentQueue
                  incidents={incidents}
                  selectedId={selectedIncident?.id ?? null}
                  onSelect={setSelectedIncident}
                />
              </div>
            </div>
          </>
        )}

        {activeTab === "knowledge" && (
          <KnowledgeBaseTab onRunbookAdded={refreshDashboard} />
        )}

        {activeTab === "settings" && (
          <SettingsTab
            settings={settings}
            onSave={async (next) => {
              const updated = await api.updateSettings(next);
              setSettings(updated);
            }}
          />
        )}
      </main>

      <IncidentAssistantDrawer
        incident={selectedIncident}
        onClose={() => setSelectedIncident(null)}
        onIncidentUpdated={handleIncidentUpdated}
      />

      <IngestModal
        open={ingestOpen}
        onClose={() => setIngestOpen(false)}
        onIngest={async (lines) => {
          const res = await api.ingestLogs(lines);
          if (!wsConnected) {
            await refreshDashboard();
          }
          showToast(`Processed ${res.processed} custom log lines`);
        }}
      />

      {toast && (
        <div className="fixed bottom-5 right-5 z-50 rounded-xl border border-indigo-500/40 bg-slate-900/95 px-4 py-2.5 text-xs font-medium text-indigo-200 shadow-2xl">
          {toast}
        </div>
      )}
    </div>
  );
}

export default App;
