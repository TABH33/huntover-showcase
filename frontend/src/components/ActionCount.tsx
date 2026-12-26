import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

import { api } from "../api/client";
import type { ActionItem } from "../api/types";

interface ActionCountValue {
  count: number;
  refresh: () => void;
}

const ActionCountContext = createContext<ActionCountValue>({ count: 0, refresh: () => {} });

export function ActionCountProvider({ children }: { children: ReactNode }) {
  const [count, setCount] = useState(0);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    api
      .get<ActionItem[]>("/action-center")
      .then((items) => setCount(items.length))
      .catch(() => setCount(0));
  }, [version]);

  return (
    <ActionCountContext.Provider value={{ count, refresh: () => setVersion((value) => value + 1) }}>
      {children}
    </ActionCountContext.Provider>
  );
}

export function useActionCount(): ActionCountValue {
  return useContext(ActionCountContext);
}
