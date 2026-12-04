// Shared by every page. The access cookie lasts 15 minutes: when a call is refused with
// 401, swap the refresh cookie for a new pair once, then try the call again.
let refreshing;

function refreshSession() {
  refreshing ??= fetch('/auth/refresh', { method: 'POST' }).finally(() => { refreshing = undefined; });
  return refreshing;
}

async function api(path, body, retried = false) {
  const response = await fetch(path, body === undefined ? {} : {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (response.status === 401 && !retried && !path.startsWith('/auth/')) {
    await refreshSession();
    return api(path, body, true);
  }
  const data = await response.json();
  if (!response.ok) {
    const error = new Error(data.detail || 'The request failed.');
    error.status = response.status;
    const retry = response.headers.get('Retry-After');
    if (retry) error.message += ' Try again in ' + retry + ' seconds.';
    throw error;
  }
  return data;
}
