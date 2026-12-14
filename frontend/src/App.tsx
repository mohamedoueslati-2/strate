import { lazy, Suspense } from "react";
import { Access } from "@/components/access";

const Workspace = lazy(() => import("./Workspace"));

export default function App() {
  return (
    <Access>
      {(account) => (
        <Suspense
          fallback={
            <div className="empty" role="status">
              Ouverture de Strate…
            </div>
          }
        >
          <Workspace key={account.id} account={account} />
        </Suspense>
      )}
    </Access>
  );
}
