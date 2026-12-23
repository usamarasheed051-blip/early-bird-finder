-- This project already has a public.products table configured in Supabase.
-- The API maps collector fields to products.aliexpress_id, title, product_url,
-- image_url, price, category, is_active and updated_at.
-- Run this file only if creating a fresh database, not over the existing products table.
create table if not exists public.products (
 id bigserial primary key,
 aliexpress_id varchar(255) unique,
 title text not null,
 product_url text not null,
 image_url text,
 price numeric(10,2) not null default 0,
 category varchar(255),
 is_active boolean default true,
 updated_at timestamptz default now()
);
create index if not exists idx_early_bird_products_active on public.products(is_active);
create index if not exists idx_early_bird_products_updated on public.products(updated_at desc);