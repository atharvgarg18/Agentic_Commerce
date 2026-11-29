import React from "react";
import { BrowserRouter, Routes, Route } from "react-router-dom";
import Navbar from "./components/Navbar";
import Dashboard from "./pages/Dashboard";
import Analytics from "./pages/Analytics";
import Shop from "./pages/Shop";
import Store from "./pages/Store";
import OrderConfirmation from "./pages/OrderConfirmation";
import A2AStudio from "./pages/A2AStudio";
import GrowthStudio from "./pages/GrowthStudio";
import ExperimentStudio from "./pages/ExperimentStudio";
import AutonomyStudio from "./pages/AutonomyStudio";

export default function App() {
  return (
    <BrowserRouter>
      <div className="min-h-screen flex flex-col" style={{ backgroundColor: "var(--navy-950)" }}>
        <Navbar />
        <main className="flex-1 overflow-x-hidden overflow-y-auto">
          <Routes>
            <Route path="/"          element={<div className="p-6"><Dashboard /></div>} />
            <Route path="/analytics" element={<div className="p-6"><Analytics /></div>} />
            {/* Phase 1 — AI Shop takes full height, no padding */}
            <Route path="/shop"      element={<Shop />} />
            {/* Phase 2 — Traditional storefront, full height */}
            <Route path="/store"                element={<Store />} />
            <Route path="/store/product/:productId" element={<Store />} />
            {/* Phase 3 — A2A Commerce Studio */}
            <Route path="/a2a"       element={<div className="p-6"><A2AStudio /></div>} />
            <Route path="/buyer"     element={<div className="p-6"><A2AStudio /></div>} />
            {/* Phase 4 — Growth Intelligence Studio */}
            <Route path="/growth"    element={<div className="p-6"><GrowthStudio /></div>} />
            {/* Phase 5 — Measurement & Experimentation Studio */}
            <Route path="/experiments" element={<div className="p-6"><ExperimentStudio /></div>} />
            {/* Phase 6 — Autonomy Command Center */}
            <Route path="/autonomy"    element={<div className="p-6"><AutonomyStudio /></div>} />
            {/* Order Confirmation Page */}
            <Route path="/order-confirmation/:orderId" element={<div className="p-6"><OrderConfirmation /></div>} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
  );
}
