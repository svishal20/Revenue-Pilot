import { useCallback, useEffect, useState } from "react";
import { ApiError } from "../lib/apiClient";

function messageFor(err: unknown): string {
  if (err instanceof ApiError) return err.message;
  if (err instanceof Error) return err.message;
  return "Something went wrong. Please try again.";
}

/**
 * Fetches `fn()` whenever `deps` changes, exposing loading/error/data
 * and a `retry` you can wire to an ErrorState's "Try again" button.
 * Every list/detail page in this app uses this hook so loading and
 * error handling is consistent everywhere rather than reimplemented
 * per page.
 */
export function useAsync<T>(fn: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    fn()
      .then((result) => {
        if (!cancelled) {
          setData(result);
          setLoading(false);
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setError(messageFor(err));
          setLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, reloadKey]);

  const retry = useCallback(() => setReloadKey((k) => k + 1), []);
  return { data, loading, error, retry, setData };
}
