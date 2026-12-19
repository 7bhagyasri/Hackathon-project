import { useCallback, useEffect, useRef, useState } from 'react';
import { fetchRecentEvents } from '../api';

/**
 * Polling hook for persisted events from GET /api/events/recent.
 * Note: This is bounded HTTP polling over SQLite events, NOT WebSocket/SSE streaming.
 */
export function useLiveEvents({
  initialIntervalMs = 5000,
  limit = 50,
  eventType = '',
} = {}) {
  const [events, setEvents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [paused, setPaused] = useState(false);
  const [intervalMs, setIntervalMs] = useState(initialIntervalMs);
  const [lastRefreshed, setLastRefreshed] = useState(null);
  const [pollingNote, setPollingNote] = useState(
    'HTTP polling over stored SQLite events (not WebSocket/SSE streaming).'
  );
  const [connectionState, setConnectionState] = useState('connecting');
  const mountedRef = useRef(true);
  const inFlightRef = useRef(false);
  const pausedRef = useRef(paused);
  pausedRef.current = paused;

  const loadEvents = useCallback(async () => {
    if (inFlightRef.current) return;
    inFlightRef.current = true;
    try {
      const data = await fetchRecentEvents({ limit, eventType });
      if (!mountedRef.current) return;
      setEvents(Array.isArray(data.events) ? data.events : []);
      if (data.polling_note) setPollingNote(data.polling_note);
      setLastRefreshed(new Date());
      setError('');
      setConnectionState(pausedRef.current ? 'paused' : 'connected');
    } catch (err) {
      if (!mountedRef.current) return;
      setError(err.message || 'Failed to poll recent events.');
      setConnectionState('error');
    } finally {
      inFlightRef.current = false;
      if (mountedRef.current) setLoading(false);
    }
  }, [limit, eventType]);

  useEffect(() => {
    mountedRef.current = true;
    loadEvents();
    return () => {
      mountedRef.current = false;
    };
  }, [loadEvents]);

  useEffect(() => {
    if (paused) {
      setConnectionState('paused');
      return undefined;
    }
    const timer = window.setInterval(() => {
      loadEvents();
    }, intervalMs);
    return () => window.clearInterval(timer);
  }, [paused, intervalMs, loadEvents]);

  const togglePause = useCallback(() => {
    setPaused((prev) => {
      const next = !prev;
      setConnectionState(next ? 'paused' : 'connected');
      return next;
    });
  }, []);

  return {
    events,
    loading,
    error,
    paused,
    intervalMs,
    lastRefreshed,
    pollingNote,
    connectionState,
    setIntervalMs,
    togglePause,
    refresh: loadEvents,
  };
}
