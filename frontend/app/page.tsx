import GuidedSearch from "../components/GuidedSearch";
import { loadMessages } from "../lib/loadMessages";

export const dynamic = "force-dynamic";

export default async function Home() {
  return <GuidedSearch messages={await loadMessages()} />;
}
