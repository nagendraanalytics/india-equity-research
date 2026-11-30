import { AdminGate } from "../../components/AdminGate";
import { FleetView } from "../../components/FleetView";

export default function Page() {
  return <AdminGate><FleetView /></AdminGate>;
}
