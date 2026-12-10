export function buildWsUrl(path) {
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${protocol}//${window.location.host}${path}`;
}

export function connectManagedWebSocket(path, { onMessage, onOpen, onClose, onError }) {
  let ws = null;
  let closedByUser = false;
  let reconnectTimer = null;

  const open = () => {
    if (closedByUser) return;
    ws = new WebSocket(buildWsUrl(path));
    ws.onopen = () => {
      if (onOpen) onOpen(ws);
    };
    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        if (onMessage) onMessage(data);
      } catch {
        // Ignore non-JSON frames
      }
    };
    ws.onerror = (err) => {
      if (onError) onError(err);
    };
    ws.onclose = () => {
      if (onClose) onClose();
      if (!closedByUser) {
        reconnectTimer = setTimeout(open, 1500);
      }
    };
  };

  open();

  return {
    send(payload) {
      if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify(payload));
      }
    },
    close() {
      closedByUser = true;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (ws) ws.close();
    },
  };
}
