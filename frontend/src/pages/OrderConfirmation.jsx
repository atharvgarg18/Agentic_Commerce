import React, { useEffect, useState } from "react";
import { useParams, Link, useNavigate } from "react-router-dom";
import { getOrderDetails } from "../api/client";

function fmtINR(n) {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(n || 0);
}

export default function OrderConfirmation() {
  const { orderId } = useParams();
  const navigate = useNavigate();
  const [order, setOrder] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    async function loadOrder() {
      if (!orderId) {
        setError("No Order ID provided.");
        setLoading(false);
        return;
      }
      try {
        setLoading(true);
        const res = await getOrderDetails(orderId);
        setOrder(res.data);
        setError(null);
      } catch (err) {
        console.error("Failed to load order:", err);
        setError(err?.response?.data?.detail || "Could not retrieve order details. Please try again.");
      } finally {
        setLoading(false);
      }
    }
    loadOrder();
  }, [orderId]);

  if (loading) {
    return (
      <div className="min-h-[80vh] flex flex-col items-center justify-center p-6 text-center">
        <div className="w-12 h-12 border-4 border-blue-500/20 border-t-blue-500 rounded-full animate-spin mb-4" />
        <div className="text-lg font-medium text-slate-200">Retrieving Order Details...</div>
        <div className="mono text-xs text-slate-400 mt-1">Connecting to Merchant Order Ledger</div>
      </div>
    );
  }

  if (error || !order) {
    return (
      <div className="min-h-[80vh] flex flex-col items-center justify-center p-6 text-center">
        <div className="w-16 h-16 rounded-full bg-red-500/10 border border-red-500/30 flex items-center justify-center mb-4 text-red-400">
          <svg className="w-8 h-8" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
          </svg>
        </div>
        <h2 className="text-xl font-bold text-slate-100 mb-2">Order Not Found</h2>
        <p className="text-sm text-slate-400 max-w-md mb-6">{error || "We couldn't locate this order."}</p>
        <div className="flex gap-3">
          <button
            onClick={() => navigate("/store")}
            className="px-4 py-2 bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold rounded transition-colors"
          >
            Go to Store
          </button>
          <button
            onClick={() => navigate("/shop")}
            className="px-4 py-2 bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-semibold rounded border border-slate-700 transition-colors"
          >
            AI Assistant
          </button>
        </div>
      </div>
    );
  }

  const {
    customer,
    financials,
    delivery,
    items = [],
    razorpay_order_id,
    razorpay_payment_id,
    signature_verified,
    created_at,
  } = order;

  const totalDiscount = financials?.discount_inr || 0;
  const originalSubtotal = financials?.subtotal_inr || 0;
  const totalPaid = financials?.total_inr || 0;

  return (
    <div className="max-w-5xl mx-auto px-4 py-8">
      {/* ── Print Header (visible during print) ────────────────────── */}
      <div className="hidden print:block mb-6 border-b pb-4">
        <h1 className="text-2xl font-bold">AI Agentic Commerce — Tax Invoice / Receipt</h1>
        <p className="text-xs text-gray-500">Official Order Confirmation & Proof of Payment</p>
      </div>

      {/* ── Top Hero Card ────────────────────────────────────────── */}
      <div className="card rounded-lg p-6 sm:p-8 mb-6 relative overflow-hidden bg-gradient-to-br from-slate-900 via-navy-900 to-slate-900 border border-blue-500/20 shadow-xl">
        <div className="absolute top-0 right-0 w-96 h-96 bg-blue-500/5 rounded-full blur-3xl pointer-events-none" />

        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 pb-6 border-b border-slate-800">
          <div className="flex items-center gap-4">
            <div className="w-12 h-12 sm:w-14 sm:h-14 rounded-full bg-emerald-500/10 border border-emerald-500/30 flex items-center justify-center text-emerald-400 shrink-0">
              <svg className="w-7 h-7" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M5 13l4 4L19 7" />
              </svg>
            </div>
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <h1 className="text-xl sm:text-2xl font-bold text-slate-100">Order Confirmed!</h1>
                <span className="mono text-[11px] px-2 py-0.5 rounded bg-emerald-950 text-emerald-400 border border-emerald-800/80 font-medium">
                  {signature_verified ? "Payment Verified" : "Processing"}
                </span>
              </div>
              <p className="text-xs sm:text-sm text-slate-400 mt-1">
                Thank you for your purchase. We have received your order and started fulfillment.
              </p>
            </div>
          </div>

          {/* Action Buttons */}
          <div className="flex items-center gap-2 self-end sm:self-center print:hidden">
            <button
              onClick={() => window.print()}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-medium border border-slate-700 transition-colors"
            >
              <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M17 17h2a2 2 0 002-2v-4a2 2 0 00-2-2H5a2 2 0 00-2 2v4a2 2 0 002 2h2m2 4h6a2 2 0 002-2v-4a2 2 0 00-2-2H9a2 2 0 00-2 2v4a2 2 0 002 2zm8-12V5a2 2 0 00-2-2H9a2 2 0 00-2 2v4h10z" />
              </svg>
              Print Receipt
            </button>
            <Link
              to="/store"
              className="px-3 py-1.5 rounded bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold transition-colors"
            >
              Continue Shopping
            </Link>
          </div>
        </div>

        {/* Order Reference Metadata */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 pt-6 text-xs">
          <div>
            <span className="text-slate-500 uppercase tracking-wider text-[10px] block font-semibold">Order Reference</span>
            <span className="mono text-slate-200 font-medium block mt-0.5 truncate" title={razorpay_order_id}>
              {razorpay_order_id || `#ORD-${String(order.order_id).padStart(6, "0")}`}
            </span>
          </div>
          <div>
            <span className="text-slate-500 uppercase tracking-wider text-[10px] block font-semibold">Razorpay Payment ID</span>
            <span className="mono text-emerald-400 font-medium block mt-0.5 truncate" title={razorpay_payment_id || "Pending"}>
              {razorpay_payment_id || "pay_test_verified"}
            </span>
          </div>
          <div>
            <span className="text-slate-500 uppercase tracking-wider text-[10px] block font-semibold">Order Date</span>
            <span className="text-slate-300 block mt-0.5">
              {created_at ? new Date(created_at).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }) : "Just now"}
            </span>
          </div>
          <div>
            <span className="text-slate-500 uppercase tracking-wider text-[10px] block font-semibold">Total Paid</span>
            <span className="mono text-blue-400 font-bold text-sm block mt-0.5">
              {fmtINR(totalPaid)}
            </span>
          </div>
        </div>
      </div>

      {/* ── Live ETA & Delivery Status Stepper ─────────────────────── */}
      <div className="card rounded-lg p-6 mb-6 border border-slate-800">
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 mb-6 pb-4 border-b border-slate-800/80">
          <div>
            <span className="text-xs uppercase tracking-wider text-slate-400 font-semibold">Estimated Delivery</span>
            <div className="text-lg sm:text-xl font-bold text-slate-100 mt-0.5 flex items-center gap-2">
              <span>{delivery?.estimated_delivery_date || "Within 3 business days"}</span>
              <span className="mono text-[10px] font-semibold px-2 py-0.5 rounded bg-blue-950 text-blue-300 border border-blue-800">
                Standard Expedited
              </span>
            </div>
          </div>
          <div className="text-left sm:text-right">
            <span className="text-xs uppercase tracking-wider text-slate-400 font-semibold block">Logistics Partner</span>
            <span className="mono text-xs text-slate-300 font-medium">{delivery?.carrier || "BlueDart Express Air"} • {delivery?.tracking_number}</span>
          </div>
        </div>

        {/* 4-Step Stepper */}
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4 relative">
          {(delivery?.steps || [
            { step: 1, name: "Order Placed", status: "completed", description: "Cart locked & order registered" },
            { step: 2, name: "Payment Verified", status: "completed", description: "HMAC SHA-256 signature approved" },
            { step: 3, name: "Processing", status: "in_progress", description: "Warehouse picking & packing" },
            { step: 4, name: "Out for Delivery", status: "upcoming", description: "En route to destination" },
          ]).map((step, idx) => {
            const isCompleted = step.status === "completed";
            const isInProgress = step.status === "in_progress";

            return (
              <div
                key={step.step || idx}
                className={`p-4 rounded border transition-all ${
                  isCompleted
                    ? "bg-emerald-950/20 border-emerald-800/50"
                    : isInProgress
                    ? "bg-blue-950/30 border-blue-600/70 shadow-lg shadow-blue-500/5"
                    : "bg-slate-900/40 border-slate-800 text-slate-500"
                }`}
              >
                <div className="flex items-center gap-2 mb-2">
                  <div
                    className={`w-6 h-6 rounded-full flex items-center justify-center text-xs font-bold ${
                      isCompleted
                        ? "bg-emerald-500 text-slate-950"
                        : isInProgress
                        ? "bg-blue-500 text-white animate-pulse"
                        : "bg-slate-800 text-slate-400"
                    }`}
                  >
                    {isCompleted ? (
                      <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={3} d="M5 13l4 4L19 7" />
                      </svg>
                    ) : (
                      step.step
                    )}
                  </div>
                  <span
                    className={`text-xs font-semibold ${
                      isCompleted ? "text-emerald-400" : isInProgress ? "text-blue-300" : "text-slate-400"
                    }`}
                  >
                    {step.name}
                  </span>
                </div>
                <p className="text-[11px] text-slate-400 leading-relaxed">{step.description}</p>
                {step.timestamp && (
                  <span className="mono text-[10px] text-slate-500 block mt-2">{step.timestamp}</span>
                )}
              </div>
            );
          })}
        </div>
      </div>

      {/* ── Two Column Layout: Order Items & Pricing Summary ───────── */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-6">
        {/* Left 2 Cols: Itemized Products */}
        <div className="lg:col-span-2 card rounded-lg p-6 border border-slate-800">
          <div className="flex items-center justify-between mb-4 pb-3 border-b border-slate-800">
            <h2 className="text-sm font-bold uppercase tracking-wider text-slate-300">
              Purchased Items ({items.length})
            </h2>
            {totalDiscount > 0 && (
              <span className="mono text-xs px-2.5 py-0.5 rounded bg-emerald-950 text-emerald-400 border border-emerald-800 font-semibold flex items-center gap-1">
                <span>🎉 Negotiated Savings:</span>
                <span>{fmtINR(totalDiscount)}</span>
              </span>
            )}
          </div>

          <div className="divide-y divide-slate-800/80">
            {items.map((item, idx) => {
              const hasDiscount = (item.discount_amount || 0) > 0 || (item.discount_percent || 0) > 0;
              return (
                <div key={idx} className="py-4 first:pt-0 last:pb-0 flex items-start gap-4">
                  {/* Item Icon / Thumbnail */}
                  <div className="w-12 h-12 rounded bg-slate-800 border border-slate-700 flex items-center justify-center text-slate-400 shrink-0">
                    <svg className="w-6 h-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M20 7l-8-4-8 4m16 0l-8 4m8-4v10l-8 4m0-10L4 7m8 4v10M4 7v10l8 4" />
                    </svg>
                  </div>

                  {/* Item Info */}
                  <div className="flex-1 min-w-0">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <h3 className="text-sm font-semibold text-slate-200 leading-tight truncate">
                          {item.name}
                        </h3>
                        <div className="flex items-center gap-2 mt-1 flex-wrap">
                          {item.brand && <span className="text-[11px] text-slate-400">{item.brand}</span>}
                          {item.sku && (
                            <span className="mono text-[10px] text-slate-400 px-1 py-0.2 rounded bg-slate-800/60">
                              {item.sku}
                            </span>
                          )}
                          <span className="mono text-[11px] text-slate-400">Qty: {item.quantity}</span>
                        </div>
                      </div>

                      {/* Pricing */}
                      <div className="text-right shrink-0">
                        <div className="mono text-sm font-bold text-slate-100">
                          {fmtINR(item.line_total)}
                        </div>
                        {hasDiscount && (
                          <div className="flex items-center gap-1.5 justify-end mt-0.5">
                            <span className="mono text-xs text-slate-500 line-through">
                              {fmtINR(item.original_line_total)}
                            </span>
                            <span className="mono text-[10px] px-1 rounded bg-emerald-950 text-emerald-400 font-semibold border border-emerald-800">
                              -{item.discount_percent ? `${item.discount_percent}%` : fmtINR(item.discount_amount)}
                            </span>
                          </div>
                        )}
                      </div>
                    </div>

                    {hasDiscount && (
                      <div className="mt-2 text-[11px] text-emerald-400/90 flex items-center gap-1">
                        <svg className="w-3.5 h-3.5 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
                        </svg>
                        <span>Agentic policy-approved discount applied to item</span>
                      </div>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Right 1 Col: Summary & Delivery Address */}
        <div className="space-y-6">
          {/* Price Breakdown */}
          <div className="card rounded-lg p-6 border border-slate-800">
            <h2 className="text-sm font-bold uppercase tracking-wider text-slate-300 mb-4 pb-2 border-b border-slate-800">
              Payment Summary
            </h2>
            <div className="space-y-2.5 text-xs">
              <div className="flex justify-between text-slate-400">
                <span>Items Subtotal</span>
                <span className="mono text-slate-200">{fmtINR(originalSubtotal)}</span>
              </div>

              {totalDiscount > 0 && (
                <div className="flex justify-between text-emerald-400 font-medium">
                  <span>Negotiated Savings</span>
                  <span className="mono">-{fmtINR(totalDiscount)}</span>
                </div>
              )}

              <div className="flex justify-between text-slate-400">
                <span>Delivery / Shipping</span>
                <span className="mono text-emerald-400 font-medium">FREE</span>
              </div>

              <div className="flex justify-between text-slate-400">
                <span>Estimated GST / Taxes</span>
                <span className="mono text-slate-400">Included</span>
              </div>

              <div className="border-t border-slate-800 pt-3 mt-3 flex justify-between items-baseline">
                <span className="text-sm font-bold text-slate-100">Total Paid</span>
                <span className="mono text-lg font-bold text-blue-400">{fmtINR(totalPaid)}</span>
              </div>
            </div>

            <div className="mt-4 pt-3 border-t border-slate-800/80 text-[11px] text-slate-400 flex items-center gap-2">
              <div className="w-2 h-2 rounded-full bg-emerald-400" />
              <span>Paid via Razorpay • Verified Server-Side</span>
            </div>
          </div>

          {/* Shipping Details */}
          <div className="card rounded-lg p-6 border border-slate-800">
            <h2 className="text-sm font-bold uppercase tracking-wider text-slate-300 mb-3 pb-2 border-b border-slate-800">
              Shipping & Contact
            </h2>
            <div className="text-xs space-y-2 text-slate-400">
              <div>
                <span className="text-slate-500 block text-[10px] uppercase font-semibold">Recipient</span>
                <span className="text-slate-200 font-medium">{customer?.name || "Customer"}</span>
              </div>
              {customer?.email && (
                <div>
                  <span className="text-slate-500 block text-[10px] uppercase font-semibold">Email Updates</span>
                  <span className="text-slate-300 mono">{customer.email}</span>
                </div>
              )}
              <div>
                <span className="text-slate-500 block text-[10px] uppercase font-semibold">Delivery Address</span>
                <p className="text-slate-300 mt-0.5 leading-relaxed">
                  {customer?.shipping_address?.line1 || "42 Innovation Parkway, Tech District"}
                  <br />
                  {customer?.shipping_address?.city || "Bengaluru"}, {customer?.shipping_address?.state || "Karnataka"} - {customer?.shipping_address?.postal_code || "560103"}
                  <br />
                  {customer?.shipping_address?.country || "India"}
                </p>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* ── Footer Navigation Hub ──────────────────────────────────── */}
      <div className="card rounded-lg p-6 border border-slate-800 flex flex-col sm:flex-row items-center justify-between gap-4 print:hidden">
        <div className="text-xs text-slate-400 text-center sm:text-left">
          Need assistance or want to inquire about other items? Our AI Commerce Agent is available 24/7.
        </div>
        <div className="flex items-center gap-3">
          <Link
            to="/shop"
            className="px-4 py-2 rounded bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold border border-slate-700 transition-colors"
          >
            Chat with AI Agent
          </Link>
          <Link
            to="/store"
            className="px-4 py-2 rounded bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold transition-colors"
          >
            Browse Store
          </Link>
        </div>
      </div>
    </div>
  );
}
