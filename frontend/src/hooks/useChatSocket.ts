import { useEffect, useRef, useState } from "react";
import { API_BASE_URL } from "../api/client";
import { getToken } from "../utils/storage";

/**
 * Real-time "new message" nudges over a WebSocket. The server sends only {type:"message", thread_id}; the caller
 * refetches over REST. Returns `connected` so the page can poll slowly when connected and quickly when not.
 * The token is sent in the first frame (never in the URL) and the socket reconnects with backoff.
 */
export function useChatSocket(onMessage: (threadId: string) => void): boolean {
  const [connected, setConnected] = useState(false);
  const handler = useRef(onMessage);
  handler.current = onMessage;

  useEffect(() => {
    let ws: WebSocket | null = null;
    let timer: ReturnType<typeof setTimeout> | null = null;
    let attempts = 0;
    let stopped = false;

    const url = API_BASE_URL.replace(/^http/, "ws") + "/api/v1/chat/ws";

    function connect() {
      const token = getToken();
      if (!token || stopped) return;
      ws = new WebSocket(url);
      ws.onopen = () => ws?.send(JSON.stringify({ type: "auth", token }));
      ws.onmessage = (ev) => {
        try {
          const data = JSON.parse(ev.data);
          if (data.type === "ready") {
            attempts = 0;
            setConnected(true);
          } else if (data.type === "message" && typeof data.thread_id === "string") {
            handler.current(data.thread_id);
          }
        } catch {
          /* ignore malformed frames */
        }
      };
      ws.onclose = () => {
        setConnected(false);
        if (stopped) return;
        // 4401 = token expired/invalid: the REST layer refreshes the token on its next call, then we retry
        const delay = Math.min(30000, 1000 * 2 ** attempts++);
        timer = setTimeout(connect, delay);
      };
      ws.onerror = () => ws?.close();
    }

    connect();
    const keepAlive = setInterval(() => ws?.readyState === WebSocket.OPEN && ws.send("ping"), 45000);
    return () => {
      stopped = true;
      if (timer) clearTimeout(timer);
      clearInterval(keepAlive);
      ws?.close();
    };
  }, []);

  return connected;
}
