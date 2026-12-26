import { api } from '../api/client';
import { useState, useEffect } from 'react';

let _aiAvailable: boolean | null = null;
let _promise: Promise<boolean> | null = null;

export function fetchAiStatus(forceRefresh = false): Promise<boolean> {
  if (_promise === null || forceRefresh) {
    _promise = api.getAiStatus()
      .then(r => { _aiAvailable = r.available; return r.available; })
      .catch(() => {
        _aiAvailable = false;
        _promise = null;
        return false;
      });
  }
  return _promise;
}

export function useAiAvailable(): boolean {
  const [available, setAvailable] = useState<boolean>(_aiAvailable ?? false);
  useEffect(() => {
    let active = true;
    fetchAiStatus().then(v => {
      if (active) setAvailable(v);
    });
    return () => { active = false; };
  }, []);
  return available;
}
