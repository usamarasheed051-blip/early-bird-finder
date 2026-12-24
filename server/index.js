require("dotenv").config();
const express = require("express");
const cors = require("cors");
const { createClient } = require("@supabase/supabase-js");

const app = express();
app.use(cors({ origin: process.env.ALLOWED_ORIGIN || "*" }));
app.use(express.json({ limit: "2mb" }));

const required = ["SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "COLLECTOR_TOKEN"];
for (const key of required) {
  if (!process.env[key]) console.error("Missing environment variable: " + key);
}

const supabase = createClient(
  process.env.SUPABASE_URL || "https://placeholder.supabase.co",
  process.env.SUPABASE_SERVICE_ROLE_KEY || "placeholder"
);

function collectorAuth(req, res, next) {
  if (!process.env.COLLECTOR_TOKEN || req.headers["x-collector-token"] !== process.env.COLLECTOR_TOKEN) {
    return res.status(401).json({ error: "Collector unauthorized." });
  }
  next();
}

app.get("/api/health", (_req, res) => {
  res.json({
    ok: true,
    service: "early-bird-api",
    configuration: {
      supabaseUrl: Boolean(process.env.SUPABASE_URL),
      supabaseKey: Boolean(process.env.SUPABASE_SERVICE_ROLE_KEY),
      collectorToken: Boolean(process.env.COLLECTOR_TOKEN)
    }
  });
});

app.get("/api/products", async (req, res) => {
  const limit = Math.min(Math.max(parseInt(req.query.limit || "100", 10), 1), 250);
  let query = supabase
    .from("products")
    .select("aliexpress_id,title,product_url,image_url,price,original_price,discount_percentage,category,stock_count,sales_count,rating,review_count,updated_at")
    .eq("is_active", true)
    .order("updated_at", { ascending: false })
    .limit(limit);

  if (req.query.since) query = query.gte("updated_at", req.query.since);

  const { data, error } = await query;
  if (error) {
    // Log database diagnostics without ever logging credentials or request headers.
    console.error("Supabase products query failed", {
      code: error.code,
      message: error.message,
      details: error.details,
      hint: error.hint
    });
    return res.status(500).json({ error: "Could not load products.", code: error.code || "DATABASE_ERROR" });
  }

  res.json({
    products: (data || []).map(p => ({
      product_id: p.aliexpress_id,
      title: p.title,
      url: p.product_url,
      image_url: p.image_url,
      price: p.price == null ? null : String(p.price),
      currency: "GBP",
      updated_at: p.updated_at
    })),
    fetchedAt: new Date().toISOString()
  });
});

app.post("/api/admin/clear-feed", collectorAuth, async (_req, res) => {
  const { error } = await supabase
    .from("products")
    .update({ is_active: false })
    .eq("is_active", true);
  if (error) {
    console.error("Could not clear product feed", { code: error.code, message: error.message });
    return res.status(500).json({ error: "Could not clear product feed.", code: error.code || "DATABASE_ERROR" });
  }
  res.json({ cleared: true });
});

app.post("/api/admin/products", collectorAuth, async (req, res) => {
  const products = Array.isArray(req.body.products) ? req.body.products : [];
  if (!products.length) return res.json({ upserted: 0 });

  const safe = products.slice(0, 500).map(p => ({
    aliexpress_id: String(p.product_id || p.url || "").slice(0, 255),
    title: String(p.title || "AliExpress product").slice(0, 500),
    product_url: String(p.url || "").slice(0, 1500),
    image_url: p.image_url ? String(p.image_url).slice(0, 1500) : null,
    price: Math.max(0, Number(String(p.price || "").replace(/[^0-9.]/g, "")) || 0),
    category: "Early Bird",
    is_active: true,
    updated_at: new Date().toISOString()
  })).filter(p => p.aliexpress_id && /^https:\/\/(?:[a-z0-9-]+\.)?aliexpress\.com\//i.test(p.product_url));

  if (!safe.length) return res.json({ upserted: 0 });

  // Hide the previous feed first so old, unverified matches do not remain visible.
  const { error: deactivateError } = await supabase
    .from("products")
    .update({ is_active: false })
    .eq("is_active", true);
  if (deactivateError) {
    console.error("Could not deactivate previous feed", { code: deactivateError.code, message: deactivateError.message });
    return res.status(500).json({ error: "Could not refresh product feed.", code: deactivateError.code || "DATABASE_ERROR" });
  }

  const { data, error } = await supabase
    .from("products")
    .upsert(safe, { onConflict: "aliexpress_id" })
    .select("aliexpress_id");

  if (error) {
    console.error("Supabase product upsert failed", {
      code: error.code,
      message: error.message,
      details: error.details,
      hint: error.hint
    });
    return res.status(500).json({ error: "Product save failed.", code: error.code || "DATABASE_ERROR" });
  }

  res.json({ upserted: data?.length || safe.length });
});

const port = process.env.PORT || 8080;
app.listen(port, () => console.log("Early Bird API listening on " + port));
