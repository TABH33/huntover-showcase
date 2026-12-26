const API_ROOT = "/api";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

async function readError(response: Response): Promise<string> {
  try {
    const body = await response.json();
    return typeof body.detail === "string" ? body.detail : response.statusText;
  } catch {
    return response.statusText;
  }
}

async function send<T>(method: string, path: string, body?: unknown): Promise<T> {
  const response = await fetch(`${API_ROOT}${path}`, {
    method,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    throw new ApiError(await readError(response), response.status);
  }
  return response.status === 204 ? (undefined as T) : ((await response.json()) as T);
}

// Components that mount together (and React's dev double-mount) ask for the same path at once;
// they share one request. A write drops the list so the next read is fresh.
const inFlightReads = new Map<string, Promise<unknown>>();

function shareRead<T>(path: string): Promise<T> {
  const pending = inFlightReads.get(path);
  if (pending) return pending as Promise<T>;
  const request = send<T>("GET", path).finally(() => inFlightReads.delete(path));
  inFlightReads.set(path, request);
  return request;
}

export function forgetSharedReads(): void {
  inFlightReads.clear();
}

function write<T>(method: string, path: string, body?: unknown): Promise<T> {
  forgetSharedReads();
  return send<T>(method, path, body);
}

export const api = {
  get: <T>(path: string) => shareRead<T>(path),
  post: <T>(path: string, body?: unknown) => write<T>("POST", path, body),
  put: <T>(path: string, body: unknown) => write<T>("PUT", path, body),
  patch: <T>(path: string, body: unknown) => write<T>("PATCH", path, body),
  delete: (path: string) => write<void>("DELETE", path),
  downloadUrl: (path: string) => `${API_ROOT}${path}`,
};
