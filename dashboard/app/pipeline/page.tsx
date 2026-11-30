import { AdminGate } from "../../components/AdminGate";
import { PipelineView } from "../../components/PipelineView";

export default function Page() {
  return <AdminGate><PipelineView /></AdminGate>;
}
