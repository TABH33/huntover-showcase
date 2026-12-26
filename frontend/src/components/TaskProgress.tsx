import { useCallback, useEffect, useState } from "react";

import { api } from "../api/client";
import type { BackgroundTask } from "../api/types";

const FAST_MILLISECONDS = 2_000;
const IDLE_MILLISECONDS = 20_000;
const SHOWN_AFTER_FINISH_MILLISECONDS = 60_000;

function isRecent(task: BackgroundTask): boolean {
  if (task.state === "running" || !task.finished_at) return true;
  return Date.now() - new Date(task.finished_at).getTime() < SHOWN_AFTER_FINISH_MILLISECONDS;
}

export function TaskProgress() {
  const [tasks, setTasks] = useState<BackgroundTask[]>([]);

  const refresh = useCallback(() => {
    api.get<BackgroundTask[]>("/tasks").then(setTasks).catch(() => setTasks([]));
  }, []);

  const running = tasks.some((task) => task.state === "running");

  useEffect(() => {
    refresh();
    const timer = window.setInterval(refresh, running ? FAST_MILLISECONDS : IDLE_MILLISECONDS);
    return () => window.clearInterval(timer);
  }, [refresh, running]);

  useEffect(() => {
    window.addEventListener("huntover:task-started", refresh);
    return () => window.removeEventListener("huntover:task-started", refresh);
  }, [refresh]);

  const visible = tasks.filter(isRecent);
  if (visible.length === 0) return null;

  return (
    <div className="stack" aria-label="Background tasks">
      {visible.map((task) => (
        <div key={task.id} className="task-banner" role="status" data-state={task.state}>
          <strong>{task.label}</strong>
          <span>
            {task.state === "running" && (task.step || "Working")}
            {task.state === "done" && "Done"}
            {task.state === "failed" && `Failed: ${task.error}`}
          </span>
          {task.state === "running" && <progress aria-label={`${task.label} in progress`} />}
        </div>
      ))}
    </div>
  );
}
