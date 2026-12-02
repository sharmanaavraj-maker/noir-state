create table if not exists public.davso_owner_allowlist (
  email text primary key,
  created_at timestamptz not null default now(),
  constraint davso_owner_email_lowercase check (email = lower(email))
);

create table if not exists public.products (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  price numeric(12, 2) not null check (price >= 0),
  currency text not null default 'INR' check (currency = 'INR'),
  description text not null default '',
  image_url text not null default '',
  images jsonb not null default '[]'::jsonb check (jsonb_typeof(images) = 'array'),
  sizes jsonb not null default '[]'::jsonb check (jsonb_typeof(sizes) = 'array'),
  colours jsonb not null default '[]'::jsonb check (jsonb_typeof(colours) = 'array'),
  category text not null default 'Uncategorized',
  stock_quantity integer not null default 0 check (stock_quantity >= 0),
  status text not null default 'draft' check (status in ('draft', 'published', 'archived')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.davso_manufacturers (
  id uuid primary key default gen_random_uuid(),
  manufacturer_id text not null unique,
  name text not null,
  company_name text,
  phone text,
  email text,
  address text,
  active boolean not null default true,
  created_at timestamptz not null default now()
);

create table if not exists public.davso_product_manufacturers (
  product_id uuid primary key references public.products(id) on delete cascade,
  manufacturer_id uuid not null references public.davso_manufacturers(id),
  created_at timestamptz not null default now()
);

create table if not exists public.davso_orders (
  id uuid primary key default gen_random_uuid(),
  customer_name text not null,
  customer_email text not null,
  customer_phone text not null,
  delivery_address jsonb not null,
  status text not null default 'pending',
  payment_status text not null default 'pending',
  currency text not null default 'INR' check (currency = 'INR'),
  total numeric(12, 2) not null check (total >= 0),
  created_at timestamptz not null default now()
);

create table if not exists public.davso_order_items (
  id uuid primary key default gen_random_uuid(),
  order_id uuid not null references public.davso_orders(id) on delete cascade,
  product_id uuid references public.products(id) on delete set null,
  quantity integer not null check (quantity > 0),
  selected_size text,
  selected_colour text,
  unit_price numeric(12, 2) not null check (unit_price >= 0)
);

create table if not exists public.davso_payments (
  id uuid primary key default gen_random_uuid(),
  order_id uuid not null references public.davso_orders(id) on delete cascade,
  provider text,
  provider_reference text,
  status text not null default 'pending',
  amount numeric(12, 2) not null check (amount >= 0),
  created_at timestamptz not null default now()
);

create or replace function public.is_davso_owner()
returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select auth.uid() is not null
    and exists (
      select 1
      from public.davso_owner_allowlist allowlist
      where allowlist.email = lower(auth.jwt() ->> 'email')
    );
$$;

revoke all on function public.is_davso_owner() from public, anon;
grant execute on function public.is_davso_owner() to authenticated;

revoke all on public.davso_owner_allowlist from public, anon, authenticated;

alter table public.products enable row level security;
alter table public.davso_owner_allowlist enable row level security;
alter table public.davso_manufacturers enable row level security;
alter table public.davso_product_manufacturers enable row level security;
alter table public.davso_orders enable row level security;
alter table public.davso_order_items enable row level security;
alter table public.davso_payments enable row level security;

grant select on public.products to anon, authenticated;
grant insert, update, delete on public.products to authenticated;

create policy "Public can read published products"
on public.products for select
to anon, authenticated
using (status = 'published');

create policy "Allowlisted owner can read all products"
on public.products for select
to authenticated
using (public.is_davso_owner());

create policy "Allowlisted owner can create products"
on public.products for insert
to authenticated
with check (public.is_davso_owner());

create policy "Allowlisted owner can update products"
on public.products for update
to authenticated
using (public.is_davso_owner())
with check (public.is_davso_owner());

create policy "Allowlisted owner can delete products"
on public.products for delete
to authenticated
using (public.is_davso_owner());

grant select, insert, update, delete on
  public.davso_manufacturers,
  public.davso_product_manufacturers,
  public.davso_orders,
  public.davso_order_items,
  public.davso_payments
to authenticated;

create policy "Owner only manufacturer records"
on public.davso_manufacturers for all
to authenticated
using (public.is_davso_owner())
with check (public.is_davso_owner());

create policy "Owner only product manufacturer assignments"
on public.davso_product_manufacturers for all
to authenticated
using (public.is_davso_owner())
with check (public.is_davso_owner());

create policy "Owner only orders"
on public.davso_orders for all
to authenticated
using (public.is_davso_owner())
with check (public.is_davso_owner());

create policy "Owner only order items"
on public.davso_order_items for all
to authenticated
using (public.is_davso_owner())
with check (public.is_davso_owner());

create policy "Owner only payment records"
on public.davso_payments for all
to authenticated
using (public.is_davso_owner())
with check (public.is_davso_owner());

create index if not exists products_published_category_idx
  on public.products(category, created_at desc)
  where status = 'published';

create index if not exists davso_orders_created_at_idx
  on public.davso_orders(created_at desc);
