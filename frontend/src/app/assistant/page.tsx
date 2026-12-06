import type { Metadata } from "next";

import { AskPage } from "./ask";

export const metadata: Metadata = { title: "Demande à Tsuzuku" };

export default function Page() {
  return <AskPage />;
}
