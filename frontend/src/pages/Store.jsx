import React, { useState, useEffect, useCallback, useRef } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  getCatalogProducts, getCatalogProduct, getCatalogCategories,
  getCrossSells, getProductAlternatives, searchCatalog,
  startConversation, addToCartDirect, removeFromCartDirect, getConversationCart,
  getCheckoutOrder, verifyConvPayment, getConversationStatus,
} from "../api/client";

const fmtINR = (v) =>
  v != null
    ? new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(v)
    : "—";

// Load Razorpay checkout.js once
function loadRazorpay() {
  return new Promise((resolve) => {
    if (window.Razorpay) { resolve(true); return; }
    const s = document.createElement("script");
    s.src = "https://checkout.razorpay.com/v1/checkout.js";
    s.onload  = () => resolve(true);
    s.onerror = () => resolve(false);
    document.body.appendChild(s);
  });
}

// ── Inventory badge ────────────────────────────────────────────────────────────
function InvBadge({ count }) {
  if (count == null) return null;
  if (count === 0)
    return <span className="mono text-[9px] px-1.5 py-0.5 uppercase tracking-widest" style={{ background: "#1c0a0a", color: "#f87171", border: "1px solid #7f1d1d" }}>Out of Stock</span>;
  if (count <= 5)
    return <span className="mono text-[9px] px-1.5 py-0.5 uppercase tracking-widest" style={{ background: "#1c1000", color: "#fbbf24", border: "1px solid #78350f" }}>Only {count} left</span>;
  return <span className="mono text-[9px] px-1.5 py-0.5 uppercase tracking-widest" style={{ background: "#0a1c0a", color: "#4ade80", border: "1px solid #14532d" }}>In Stock</span>;
}

// ── Product card (grid view) ──────────────────────────────────────────────────
function ProductCard({ product, onSelect }) {
  const specs = product.specifications || {};
  const keySpec = specs.ram_gb
    ? `${specs.ram_gb}GB RAM`
    : specs.battery_h
    ? `${specs.battery_h}h battery`
    : specs.battery_days
    ? `${specs.battery_days}d battery`
    : specs.anc === true
    ? "Active Noise Cancellation"
    : specs.processor
    ? specs.processor.split(" ").slice(0, 3).join(" ")
    : product.subcategory || "";

  return (
    <button
      onClick={() => onSelect(product.id)}
      className="text-left w-full p-4 transition-all hover:scale-[1.01]"
      style={{
        background: "var(--navy-900)",
        border: "1px solid var(--border)",
        opacity: product.in_stock ? 1 : 0.55,
      }}
    >
      {/* Category tag */}
      <div className="flex items-center justify-between mb-3">
        <span className="mono text-[9px] uppercase tracking-widest px-1.5 py-0.5"
          style={{ color: "#60a5fa", background: "#030e1f", border: "1px solid #1e3a5f" }}>
          {product.subcategory || product.category}
        </span>
        <InvBadge count={product.inventory_count} />
      </div>

      {/* Name + brand */}
      <div className="mb-1 text-sm font-semibold leading-snug" style={{ color: "var(--text-primary)" }}>
        {product.name}
      </div>
      <div className="mono text-[10px] mb-2" style={{ color: "var(--text-muted)" }}>
        {product.brand}
      </div>

      {/* Key spec */}
      {keySpec && (
        <div className="mono text-[10px] mb-3 px-2 py-1" style={{ background: "var(--navy-800)", color: "var(--text-secondary)", border: "1px solid var(--border)" }}>
          {keySpec}
        </div>
      )}

      {/* Price */}
      <div className="text-base font-bold" style={{ color: "var(--text-primary)", fontFeatureSettings: '"tnum"' }}>
        {fmtINR(product.price)}
      </div>
    </button>
  );
}

// ── Cart item row ─────────────────────────────────────────────────────────────
function CartItemRow({ item, onRemove }) {
  return (
    <div className="flex items-start justify-between py-2.5" style={{ borderBottom: "1px solid var(--border)" }}>
      <div className="flex-1 min-w-0 pr-2">
        <div className="text-xs font-medium leading-snug" style={{ color: "var(--text-primary)" }}>{item.name}</div>
        <div className="mono text-[10px] mt-0.5" style={{ color: "var(--text-muted)" }}>
          {fmtINR(item.unit_price)} × {item.quantity}
          {item.discount_percent > 0 && (
            <span style={{ color: "#4ade80" }}> − {item.discount_percent}%</span>
          )}
        </div>
      </div>
      <div className="text-right flex flex-col items-end gap-1">
        <span className="text-xs font-semibold" style={{ color: "var(--text-primary)" }}>
          {fmtINR(item.final_unit_price * item.quantity)}
        </span>
        {onRemove && (
          <button onClick={() => onRemove(item.product_id)}
            className="mono text-[9px] px-1.5 py-0.5 hover:opacity-75"
            style={{ color: "#f87171", border: "1px solid #7f1d1d", background: "#1c0a0a" }}>
            remove
          </button>
        )}
      </div>
    </div>
  );
}

// ── Cart sidebar ──────────────────────────────────────────────────────────────
function CartSidebar({ cart, sessionKey, onCheckout, onRemove, checkoutLoading, paymentStatus }) {
  const isEmpty = !cart || !cart.items || cart.items.length === 0;

  return (
    <div className="flex flex-col h-full" style={{ borderLeft: "1px solid var(--border)", background: "var(--navy-950)" }}>
      {/* Header */}
      <div className="px-4 py-3 flex items-center justify-between" style={{ borderBottom: "1px solid var(--border)" }}>
        <div className="mono text-[10px] uppercase tracking-widest" style={{ color: "var(--text-muted)" }}>
          Cart
        </div>
        {!isEmpty && (
          <div className="mono text-[10px]" style={{ color: "var(--text-muted)" }}>
            {cart.item_count} item{cart.item_count !== 1 ? "s" : ""}
          </div>
        )}
      </div>

      {/* Items */}
      <div className="flex-1 overflow-y-auto px-4 py-2">
        {isEmpty ? (
          <div className="flex flex-col items-center justify-center h-full gap-2 py-8">
            <div className="mono text-[10px] uppercase tracking-widest" style={{ color: "var(--text-muted)" }}>
              Empty Cart
            </div>
            <div className="text-xs text-center" style={{ color: "var(--text-muted)" }}>
              Browse products and click Add to Cart
            </div>
          </div>
        ) : (
          cart.items.map((item) => (
            <CartItemRow key={item.product_id} item={item} onRemove={onRemove} />
          ))
        )}
      </div>

      {/* Totals + CTA */}
      {!isEmpty && (
        <div className="px-4 py-3" style={{ borderTop: "1px solid var(--border)" }}>
          {cart.discount_total > 0 && (
            <div className="flex justify-between mb-1">
              <span className="mono text-[10px]" style={{ color: "var(--text-muted)" }}>Discount</span>
              <span className="mono text-[10px]" style={{ color: "#4ade80" }}>− {fmtINR(cart.discount_total)}</span>
            </div>
          )}
          <div className="flex justify-between mb-3">
            <span className="mono text-[11px] font-semibold" style={{ color: "var(--text-primary)" }}>Total</span>
            <span className="mono text-[11px] font-semibold" style={{ color: "var(--text-primary)" }}>{fmtINR(cart.final_total)}</span>
          </div>

          {paymentStatus === "paid" ? (
            <div className="text-center py-2 mono text-[10px] uppercase tracking-widest" style={{ color: "#4ade80", border: "1px solid #14532d", background: "#0a1c0a" }}>
              ✓ Payment Complete
            </div>
          ) : (
            <button
              onClick={onCheckout}
              disabled={checkoutLoading}
              className="w-full py-2.5 text-xs font-semibold mono uppercase tracking-widest transition-opacity disabled:opacity-50"
              style={{ background: "#1d4ed8", color: "#fff", border: "1px solid #1e40af" }}
            >
              {checkoutLoading ? "Opening Payment…" : "Proceed to Pay"}
            </button>
          )}
        </div>
      )}
    </div>
  );
}

// ── Spec table ────────────────────────────────────────────────────────────────
function SpecTable({ specs }) {
  const entries = Object.entries(specs).filter(([, v]) => v !== null && v !== undefined);
  if (!entries.length) return null;
  return (
    <div className="mt-4" style={{ border: "1px solid var(--border)" }}>
      <div className="px-3 py-2 mono text-[9px] uppercase tracking-widest" style={{ color: "var(--text-muted)", borderBottom: "1px solid var(--border)", background: "var(--navy-800)" }}>
        Specifications
      </div>
      <div className="divide-y" style={{ borderColor: "var(--border)" }}>
        {entries.map(([k, v]) => (
          <div key={k} className="flex px-3 py-2 gap-4">
            <span className="mono text-[10px] w-36 shrink-0 capitalize" style={{ color: "var(--text-muted)" }}>
              {k.replace(/_/g, " ")}
            </span>
            <span className="text-xs" style={{ color: "var(--text-secondary)" }}>
              {Array.isArray(v) ? v.join(", ") : String(v)}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

// ── Main Store component ──────────────────────────────────────────────────────
export default function Store() {
  const navigate = useNavigate();
  const { productId } = useParams();

  // Session (same infra as /shop, different localStorage key)
  const [sessionKey, setSessionKey] = useState(null);
  const sessionInitRef = useRef(false);

  // Catalog state
  const [products, setProducts]     = useState([]);
  const [categories, setCategories] = useState([]);
  const [activeCategory, setActiveCategory] = useState("All");
  const [searchQuery, setSearchQuery] = useState("");
  const [catalogLoading, setCatalogLoading] = useState(true);

  // Product detail
  const [detail, setDetail]       = useState(null);
  const [crossSells, setCrossSells] = useState([]);
  const [alternatives, setAlternatives] = useState([]);
  const [detailLoading, setDetailLoading] = useState(false);

  // Cart
  const [cart, setCart]       = useState(null);
  const [addingId, setAddingId] = useState(null);
  const [addFeedback, setAddFeedback] = useState("");

  // Checkout
  const [checkoutLoading, setCheckoutLoading] = useState(false);
  const [paymentStatus, setPaymentStatus]     = useState(""); // "" | "paid"

  // ── Session init ──────────────────────────────────────────────────────────
  useEffect(() => {
    if (sessionInitRef.current) return;
    sessionInitRef.current = true;

    const stored = localStorage.getItem("store_session_key");
    if (stored) {
      // Validate existing session
      getConversationStatus(stored)
        .then((r) => {
          const s = r.data;
          if (s.session_status === "paid") {
            // Paid session — start fresh
            localStorage.removeItem("store_session_key");
            return createSession();
          }
          setSessionKey(stored);
          if (s.cart) setCart(s.cart);
          if (s.session_status === "paid") setPaymentStatus("paid");
        })
        .catch(() => createSession());
    } else {
      createSession();
    }
  }, []);

  function createSession() {
    return startConversation({ customer_name: "Storefront Guest" })
      .then((r) => {
        const key = r.data.session_key;
        localStorage.setItem("store_session_key", key);
        setSessionKey(key);
      })
      .catch(console.error);
  }

  // ── Load catalog ──────────────────────────────────────────────────────────
  useEffect(() => {
    Promise.all([
      getCatalogProducts({ limit: 50 }),
      getCatalogCategories(),
    ])
      .then(([prodRes, catRes]) => {
        setProducts(prodRes.data.products || []);
        setCategories(catRes.data.categories || []);
      })
      .catch(console.error)
      .finally(() => setCatalogLoading(false));
  }, []);

  // ── Load product detail when URL param changes ────────────────────────────
  useEffect(() => {
    if (!productId) { setDetail(null); return; }
    setDetailLoading(true);
    setDetail(null);
    Promise.all([
      getCatalogProduct(productId),
      getCrossSells(productId).catch(() => ({ data: { cross_sells: [] } })),
      getProductAlternatives(productId).catch(() => ({ data: { alternatives: [] } })),
    ])
      .then(([detRes, csRes, altRes]) => {
        setDetail(detRes.data);
        setCrossSells(csRes.data.cross_sells || []);
        setAlternatives(altRes.data.alternatives || []);
      })
      .catch(console.error)
      .finally(() => setDetailLoading(false));
  }, [productId]);

  // ── Filtered product list ─────────────────────────────────────────────────
  const filteredProducts = products.filter((p) => {
    const catMatch = activeCategory === "All" || p.category === activeCategory;
    const q = searchQuery.toLowerCase();
    const queryMatch = !q ||
      (p.name || "").toLowerCase().includes(q) ||
      (p.brand || "").toLowerCase().includes(q) ||
      (p.description || "").toLowerCase().includes(q);
    return catMatch && queryMatch;
  });

  // ── Cart refresh ──────────────────────────────────────────────────────────
  const refreshCart = useCallback((key) => {
    const k = key || sessionKey;
    if (!k) return;
    getConversationCart(k).then((r) => setCart(r.data)).catch(console.error);
  }, [sessionKey]);

  // ── Add to cart ───────────────────────────────────────────────────────────
  async function handleAddToCart(productId) {
    if (!sessionKey) { alert("Session not ready — please wait a moment."); return; }
    setAddingId(productId);
    setAddFeedback("");
    try {
      const r = await addToCartDirect(sessionKey, productId, 1);
      setCart(r.data.cart);
      setAddFeedback(`✓ ${r.data.name} added`);
      setTimeout(() => setAddFeedback(""), 2500);
    } catch (err) {
      const msg = err?.response?.data?.detail || "Could not add to cart.";
      setAddFeedback(`✗ ${msg}`);
      setTimeout(() => setAddFeedback(""), 4000);
    } finally {
      setAddingId(null);
    }
  }

  // ── Razorpay checkout ─────────────────────────────────────────────────────
  async function handleCheckout() {
    if (!sessionKey) return;
    setCheckoutLoading(true);
    try {
      const loaded = await loadRazorpay();
      if (!loaded) { alert("Could not load Razorpay. Check your connection."); return; }

      const r = await getCheckoutOrder(sessionKey);
      const od = r.data;
      const rzpKey = od.key_id;
      if (!rzpKey) { alert("Payment configuration error — key missing."); return; }

      const rzp = new window.Razorpay({
        key:         rzpKey,
        order_id:    od.razorpay_order_id,
        amount:      od.amount_paise,
        currency:    "INR",
        name:        "Merchant Commerce Engine",
        description: "Store purchase",
        prefill: {
          name:  od.customer_name || "Guest",
          email: od.customer_email || "",
        },
        theme: { color: "#1d4ed8" },
        handler: async (resp) => {
          try {
            const verifyRes = await verifyConvPayment(sessionKey, {
              razorpay_payment_id: resp.razorpay_payment_id,
              razorpay_order_id:   resp.razorpay_order_id,
              razorpay_signature:  resp.razorpay_signature,
            });
            setPaymentStatus("paid");
            localStorage.removeItem("store_session_key");
            const { order_id, order_db_id } = verifyRes.data || {};
            const targetOrderId = order_id || order_db_id || resp.razorpay_order_id;
            navigate(`/order-confirmation/${targetOrderId}`);
          } catch {
            alert("Payment verification failed. Please contact support.");
          }
        },
        modal: {
          ondismiss: () => setCheckoutLoading(false),
        },
      });
      rzp.open();
    } catch (err) {
      const msg = err?.response?.data?.detail || err.message;
      alert(`Checkout error: ${msg}`);
    } finally {
      setCheckoutLoading(false);
    }
  }

  // ── Remove from cart ──────────────────────────────────────────────────────
  async function handleRemove(productId) {
    if (!sessionKey) return;
    try {
      const r = await removeFromCartDirect(sessionKey, productId);
      setCart(r.data.cart);
    } catch (err) {
      console.error("Remove failed:", err);
      refreshCart();
    }
  }

  // ── Navigate to product detail ────────────────────────────────────────────
  function openProduct(id) {
    navigate(`/store/product/${id}`);
  }

  function goBack() {
    navigate("/store");
  }

  // ── Ask AI about this product ─────────────────────────────────────────────
  function askAI(product) {
    sessionStorage.setItem("ai_prefill", `I'm looking at the ${product.name} (₹${product.price.toLocaleString("en-IN")}). Can you tell me more about it and whether it's right for me?`);
    navigate("/shop");
  }

  // ── RENDER: Product Detail View ───────────────────────────────────────────
  if (productId) {
    return (
      <div className="flex h-[calc(100vh-48px)]">
        {/* Main content */}
        <div className="flex-1 overflow-y-auto">
          {detailLoading ? (
            <div className="flex items-center justify-center h-full">
              <div className="mono text-[10px] uppercase tracking-widest animate-pulse" style={{ color: "var(--text-muted)" }}>
                Loading…
              </div>
            </div>
          ) : detail ? (
            <div className="max-w-3xl mx-auto px-6 py-6">
              {/* Back */}
              <button onClick={goBack} className="mono text-[10px] uppercase tracking-widest mb-5 flex items-center gap-1.5 hover:opacity-75"
                style={{ color: "var(--text-muted)" }}>
                ← Store
              </button>

              {/* Header */}
              <div className="flex items-start justify-between gap-4 mb-4">
                <div>
                  <div className="mono text-[9px] uppercase tracking-widest mb-1" style={{ color: "#60a5fa" }}>
                    {detail.subcategory || detail.category}
                  </div>
                  <h1 className="text-xl font-semibold mb-1" style={{ color: "var(--text-primary)" }}>{detail.name}</h1>
                  <div className="mono text-[11px]" style={{ color: "var(--text-muted)" }}>{detail.brand}</div>
                </div>
                <div className="text-right shrink-0">
                  <div className="text-2xl font-bold" style={{ color: "var(--text-primary)", fontFeatureSettings: '"tnum"' }}>
                    {fmtINR(detail.price)}
                  </div>
                  <div className="mt-1"><InvBadge count={detail.inventory_count} /></div>
                </div>
              </div>

              {/* Description */}
              <p className="text-sm leading-relaxed mb-5" style={{ color: "var(--text-secondary)" }}>
                {detail.description}
              </p>

              {/* Actions */}
              <div className="flex gap-3 mb-6">
                <button
                  onClick={() => handleAddToCart(detail.id)}
                  disabled={!detail.in_stock || addingId === detail.id}
                  className="flex-1 py-2.5 text-xs font-semibold mono uppercase tracking-widest transition-opacity disabled:opacity-50"
                  style={{ background: detail.in_stock ? "#1d4ed8" : "#374151", color: "#fff", border: "1px solid #1e40af" }}
                >
                  {!detail.in_stock ? "Out of Stock" : addingId === detail.id ? "Adding…" : "Add to Cart"}
                </button>
                <button
                  onClick={() => askAI(detail)}
                  className="px-4 py-2.5 text-xs font-medium mono uppercase tracking-widest hover:opacity-75"
                  style={{ border: "1px solid var(--border)", color: "var(--text-secondary)", background: "var(--navy-900)" }}
                >
                  Ask AI →
                </button>
              </div>

              {addFeedback && (
                <div className="mb-4 px-3 py-2 mono text-[10px]"
                  style={{ background: addFeedback.startsWith("✓") ? "#0a1c0a" : "#1c0a0a", color: addFeedback.startsWith("✓") ? "#4ade80" : "#f87171", border: `1px solid ${addFeedback.startsWith("✓") ? "#14532d" : "#7f1d1d"}` }}>
                  {addFeedback}
                </div>
              )}

              {/* Meta info strip */}
              <div className="grid grid-cols-3 gap-3 mb-5">
                {[
                  { label: "Warranty", value: detail.warranty_months ? `${detail.warranty_months} months` : "—" },
                  { label: "Returns", value: detail.return_days ? `${detail.return_days} days` : "No returns" },
                  { label: "Delivery", value: detail.delivery_days && detail.in_stock ? `${detail.delivery_days} business days` : detail.in_stock ? "Standard" : "N/A" },
                ].map(({ label, value }) => (
                  <div key={label} className="px-3 py-2 text-center" style={{ border: "1px solid var(--border)", background: "var(--navy-800)" }}>
                    <div className="mono text-[9px] uppercase tracking-widest mb-1" style={{ color: "var(--text-muted)" }}>{label}</div>
                    <div className="text-xs font-medium" style={{ color: "var(--text-secondary)" }}>{value}</div>
                  </div>
                ))}
              </div>

              {/* Specs */}
              <SpecTable specs={detail.specifications || {}} />

              {/* Use cases */}
              {detail.use_cases?.length > 0 && (
                <div className="mt-4">
                  <div className="mono text-[9px] uppercase tracking-widest mb-2" style={{ color: "var(--text-muted)" }}>Ideal for</div>
                  <div className="flex flex-wrap gap-1.5">
                    {detail.use_cases.map((uc) => (
                      <span key={uc} className="mono text-[9px] px-2 py-0.5 capitalize"
                        style={{ background: "var(--navy-800)", color: "var(--text-secondary)", border: "1px solid var(--border)" }}>
                        {uc.replace(/-/g, " ")}
                      </span>
                    ))}
                  </div>
                </div>
              )}

              {/* Alternatives */}
              {alternatives.length > 0 && (
                <div className="mt-6">
                  <div className="mono text-[9px] uppercase tracking-widest mb-3" style={{ color: "var(--text-muted)" }}>
                    {!detail.in_stock ? "Alternatives (this product is unavailable)" : "You might also consider"}
                  </div>
                  <div className="grid grid-cols-1 gap-2">
                    {alternatives.slice(0, 3).map((alt) => (
                      <button key={alt.id} onClick={() => openProduct(alt.id)}
                        className="flex items-center justify-between px-3 py-2.5 text-left hover:opacity-75 transition-opacity"
                        style={{ border: "1px solid var(--border)", background: "var(--navy-900)" }}>
                        <div>
                          <div className="text-xs font-medium" style={{ color: "var(--text-primary)" }}>{alt.name}</div>
                          {alt.key_tradeoffs?.length > 0 && (
                            <div className="mono text-[9px] mt-0.5" style={{ color: "var(--text-muted)" }}>
                              {alt.key_tradeoffs.slice(0, 2).join(" · ")}
                            </div>
                          )}
                        </div>
                        <div className="text-right shrink-0 ml-4">
                          <div className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>{fmtINR(alt.price)}</div>
                          <div className="mono text-[9px]" style={{ color: alt.price_delta < 0 ? "#4ade80" : "#f87171" }}>
                            {alt.price_delta < 0 ? `−${fmtINR(Math.abs(alt.price_delta))}` : `+${fmtINR(alt.price_delta)}`}
                          </div>
                        </div>
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {/* Cross-sells */}
              {crossSells.length > 0 && (
                <div className="mt-6">
                  <div className="mono text-[9px] uppercase tracking-widest mb-3" style={{ color: "var(--text-muted)" }}>
                    Pairs well with
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    {crossSells.slice(0, 4).map((cs) => (
                      <button key={cs.id} onClick={() => openProduct(cs.id)}
                        className="flex items-center justify-between px-3 py-2.5 text-left hover:opacity-75"
                        style={{ border: "1px solid var(--border)", background: "var(--navy-900)" }}>
                        <div className="text-xs font-medium truncate pr-2" style={{ color: "var(--text-primary)" }}>
                          {cs.name}
                        </div>
                        <div className="text-xs shrink-0 font-semibold" style={{ color: "var(--text-secondary)" }}>
                          {fmtINR(cs.price)}
                        </div>
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {/* Trust footer */}
              <div className="mt-8 pt-4 mono text-[9px] text-center uppercase tracking-widest" style={{ color: "var(--text-muted)", borderTop: "1px solid var(--border)" }}>
                Payments secured by Razorpay · Policy-bounded discounts · HMAC verified
              </div>
            </div>
          ) : (
            <div className="flex items-center justify-center h-full">
              <div className="mono text-[10px] uppercase tracking-widest" style={{ color: "var(--text-muted)" }}>
                Product not found
              </div>
            </div>
          )}
        </div>

        {/* Cart sidebar */}
        <div className="w-64 shrink-0 flex flex-col" style={{ borderLeft: "1px solid var(--border)" }}>
          <CartSidebar
            cart={cart}
            sessionKey={sessionKey}
            onCheckout={handleCheckout}
            onRemove={handleRemove}
            checkoutLoading={checkoutLoading}
            paymentStatus={paymentStatus}
          />
        </div>
      </div>
    );
  }

  // ── RENDER: Catalog listing ───────────────────────────────────────────────
  return (
    <div className="flex h-[calc(100vh-48px)]">
      {/* Main catalog */}
      <div className="flex-1 flex flex-col overflow-hidden">
        {/* Search + filter bar */}
        <div className="px-5 py-3 flex items-center gap-3" style={{ borderBottom: "1px solid var(--border)", background: "var(--navy-950)" }}>
          {/* Search */}
          <div className="relative flex-1 max-w-xs">
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search products…"
              className="w-full px-3 py-1.5 text-xs mono outline-none"
              style={{
                background: "var(--navy-800)", color: "var(--text-primary)",
                border: "1px solid var(--border)",
              }}
            />
          </div>

          {/* Category pills */}
          <div className="flex items-center gap-1.5 overflow-x-auto">
            {["All", ...categories.map((c) => c.category)].map((cat) => (
              <button
                key={cat}
                onClick={() => setActiveCategory(cat)}
                className="mono text-[9px] px-2.5 py-1 uppercase tracking-widest whitespace-nowrap transition-all"
                style={{
                  border: "1px solid",
                  borderColor: activeCategory === cat ? "#1d4ed8" : "var(--border)",
                  color:       activeCategory === cat ? "#93c5fd" : "var(--text-muted)",
                  background:  activeCategory === cat ? "#030e1f" : "transparent",
                }}
              >
                {cat}
              </button>
            ))}
          </div>

          {/* Count */}
          <div className="ml-auto mono text-[10px] shrink-0" style={{ color: "var(--text-muted)" }}>
            {filteredProducts.length} product{filteredProducts.length !== 1 ? "s" : ""}
          </div>
        </div>

        {/* Product grid */}
        <div className="flex-1 overflow-y-auto p-5">
          {catalogLoading ? (
            <div className="flex items-center justify-center h-full">
              <div className="mono text-[10px] uppercase tracking-widest animate-pulse" style={{ color: "var(--text-muted)" }}>
                Loading catalog…
              </div>
            </div>
          ) : filteredProducts.length === 0 ? (
            <div className="flex items-center justify-center h-full">
              <div className="mono text-[10px] uppercase tracking-widest" style={{ color: "var(--text-muted)" }}>
                No products found
              </div>
            </div>
          ) : (
            <div className="grid gap-3" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(200px, 1fr))" }}>
              {filteredProducts.map((p) => (
                <ProductCard key={p.id} product={p} onSelect={openProduct} />
              ))}
            </div>
          )}
        </div>

        {/* Store footer */}
        <div className="px-5 py-2 flex items-center justify-between" style={{ borderTop: "1px solid var(--border)", background: "var(--navy-950)" }}>
          <div className="mono text-[9px] uppercase tracking-widest" style={{ color: "var(--text-muted)" }}>
            Merchant Commerce Engine · Phase 2 Store
          </div>
          <div className="mono text-[9px] uppercase tracking-widest" style={{ color: "var(--text-muted)" }}>
            Razorpay · HMAC verified · Policy-bounded
          </div>
        </div>
      </div>

      {/* Cart sidebar */}
      <div className="w-64 shrink-0 flex flex-col">
        <CartSidebar
          cart={cart}
          sessionKey={sessionKey}
          onCheckout={handleCheckout}
          onRemove={handleRemove}
          checkoutLoading={checkoutLoading}
          paymentStatus={paymentStatus}
        />
      </div>
    </div>
  );
}
