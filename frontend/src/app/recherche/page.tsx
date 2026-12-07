import type { Metadata } from "next";
import { Suspense } from "react";

import { SearchPage } from "./search";

export const metadata: Metadata = { title: "Recherche" };

export default function Page() {
  // useSearchParams (le « ?q= ») ne se lit qu'au navigateur : Suspense laisse la page être
  // préparée à l'avance, le champ se remplit à l'arrivée.
  return (
    <Suspense>
      <SearchPage />
    </Suspense>
  );
}
