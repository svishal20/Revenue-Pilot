import { Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./components/AppShell";
import { ActionsPage } from "./pages/Actions";
import { AgentPage } from "./pages/Agent";
import { AnalyticsPage } from "./pages/Analytics";
import { AuditPage } from "./pages/Audit";
import { CampaignsPage } from "./pages/Campaigns";
import { CustomersPage } from "./pages/Customers";
import { DashboardPage } from "./pages/Dashboard";
import { OffersPage } from "./pages/Offers";
import { OpportunitiesPage } from "./pages/Opportunities";
import { OrdersPage } from "./pages/Orders";
import { PaymentsPage } from "./pages/Payments";
import { PoliciesPage } from "./pages/Policies";
import { ProductsPage } from "./pages/Products";
import { SettingsPage } from "./pages/Settings";

/**
 * Route table. A /login page and route guarding are added once real
 * authentication exists on the backend -- every route is reachable
 * today so the full app can be verified end-to-end against the demo
 * merchant identity (see app/core/demo_auth.py on the backend).
 */
function App() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<Navigate to="/dashboard" replace />} />
        <Route path="/dashboard" element={<DashboardPage />} />
        <Route path="/analytics" element={<AnalyticsPage />} />
        <Route path="/opportunities" element={<OpportunitiesPage />} />
        <Route path="/customers" element={<CustomersPage />} />
        <Route path="/products" element={<ProductsPage />} />
        <Route path="/orders" element={<OrdersPage />} />
        <Route path="/campaigns" element={<CampaignsPage />} />
        <Route path="/offers" element={<OffersPage />} />
        <Route path="/agent" element={<AgentPage />} />
        <Route path="/actions" element={<ActionsPage />} />
        <Route path="/audit" element={<AuditPage />} />
        <Route path="/policies" element={<PoliciesPage />} />
        <Route path="/payments" element={<PaymentsPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="*" element={<Navigate to="/dashboard" replace />} />
      </Route>
    </Routes>
  );
}

export default App;
