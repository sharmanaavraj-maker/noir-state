const menuToggle = document.querySelector(".menu-toggle");
const navLinks = document.querySelector(".nav-links");

if (menuToggle && navLinks) {
  menuToggle.addEventListener("click", () => {
    const open = navLinks.classList.toggle("open");
    menuToggle.setAttribute("aria-expanded", String(open));
  });
}

const PRODUCTS_KEY = "noirStateProducts";
const ORDERS_KEY = "noirStateOrders";
const MANUFACTURER_KEY = "noirStateManufacturer";

function getProducts() {
  return JSON.parse(localStorage.getItem(PRODUCTS_KEY) || "[]");
}

function saveProducts(products) {
  localStorage.setItem(PRODUCTS_KEY, JSON.stringify(products));
}

function getOrders() {
  return JSON.parse(localStorage.getItem(ORDERS_KEY) || "[]");
}

function getManufacturer() {
  return JSON.parse(localStorage.getItem(MANUFACTURER_KEY) || "{}");
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#039;"
  })[character]);
}

const shopGrid = document.querySelector("#shop-grid");
if (shopGrid) {
  const products = getProducts();
  document.querySelector("#product-count").textContent = `${products.length} ${products.length === 1 ? "product" : "products"}`;

  if (!products.length) {
    shopGrid.innerHTML = '<p class="empty-state">No products yet. Visit the owner panel to add one.</p>';
  } else {
    shopGrid.innerHTML = products.map((product) => `
      <article class="product-card">
        <img src="${escapeHtml(product.image)}" alt="${escapeHtml(product.name)}">
        <div><p>${escapeHtml(product.name)}</p><span>$${Number(product.price).toFixed(2)}</span></div>
        <button class="cta order-button" type="button" data-product-id="${product.id}">Order now <span>↗</span></button>
      </article>
    `).join("");
  }

  const modal = document.createElement("div");
  modal.className = "order-modal";
  modal.innerHTML = `
    <div class="modal-box" role="dialog" aria-modal="true" aria-labelledby="checkout-title">
      <div class="modal-head"><h2 id="checkout-title">Place order</h2><button type="button" aria-label="Close">×</button></div>
      <div id="modal-product"></div>
      <form class="checkout-form" id="checkout-form">
        <label>Full name<input name="customerName" required></label>
        <label>Email<input name="customerEmail" type="email" required></label>
        <label class="full">Phone number<input name="customerPhone" type="tel" required></label>
        <label class="full">Alternate / backup phone number<input name="alternatePhone" type="tel" required></label>
        <label class="full">Delivery address<textarea name="address" rows="3" required></textarea></label>
        <button class="cta" type="submit">Place order <span>↗</span></button>
      </form>
    </div>`;
  document.body.appendChild(modal);

  let selectedProduct = null;
  shopGrid.addEventListener("click", (event) => {
    const button = event.target.closest(".order-button");
    if (!button) return;
    selectedProduct = getProducts().find((product) => product.id === button.dataset.productId);
    if (!selectedProduct) return;
    document.querySelector("#modal-product").innerHTML = `
      <div class="modal-product">
        <img src="${escapeHtml(selectedProduct.image)}" alt="${escapeHtml(selectedProduct.name)}">
        <div><strong>${escapeHtml(selectedProduct.name)}</strong><p>${escapeHtml(selectedProduct.description || "")}</p><p>$${Number(selectedProduct.price).toFixed(2)}</p></div>
      </div>`;
    modal.classList.add("open");
  });

  modal.querySelector(".modal-head button").addEventListener("click", () => modal.classList.remove("open"));
  modal.addEventListener("click", (event) => {
    if (event.target === modal) modal.classList.remove("open");
  });

  document.querySelector("#checkout-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const data = Object.fromEntries(new FormData(form).entries());
    const order = {
      id: `NS-${Date.now()}`,
      createdAt: new Date().toISOString(),
      productId: selectedProduct.id,
      productName: selectedProduct.name,
      productPrice: selectedProduct.price,
      ...data
    };
    const orders = getOrders();
    orders.unshift(order);
    localStorage.setItem(ORDERS_KEY, JSON.stringify(orders));

    const manufacturer = getManufacturer();
    const subject = encodeURIComponent(`New NOIR STATE order ${order.id}`);
    const body = encodeURIComponent([
      `Order: ${order.id}`,
      `Product: ${order.productName}`,
      `Price: $${Number(order.productPrice).toFixed(2)}`,
      "",
      `Customer: ${order.customerName}`,
      `Email: ${order.customerEmail}`,
      `Phone: ${order.customerPhone}`,
      `Alternate phone: ${order.alternatePhone}`,
      `Address: ${order.address}`,
      "",
      `Manufacturer: ${manufacturer.manufacturerName || "Not configured"}`
    ].join("\n"));

    form.reset();
    modal.classList.remove("open");
    if (manufacturer.manufacturerEmail) {
      window.location.href = `mailto:${encodeURIComponent(manufacturer.manufacturerEmail)}?subject=${subject}&body=${body}`;
    } else {
      alert("Order saved. The owner has not configured a manufacturer email yet.");
    }
  });
}

const productForm = document.querySelector("#product-form");
const manufacturerForm = document.querySelector("#manufacturer-form");
const adminProductList = document.querySelector("#admin-product-list");
const orderList = document.querySelector("#order-list");

if (productForm) {
  productForm.addEventListener("submit", (event) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.currentTarget).entries());
    const products = getProducts();
    products.unshift({
      id: `P-${Date.now()}`,
      name: data.name,
      price: data.price,
      image: data.image,
      description: data.description
    });
    saveProducts(products);
    event.currentTarget.reset();
    renderAdmin();
  });

  manufacturerForm.addEventListener("submit", (event) => {
    event.preventDefault();
    localStorage.setItem(MANUFACTURER_KEY, JSON.stringify(Object.fromEntries(new FormData(event.currentTarget).entries())));
    alert("Manufacturer details saved.");
  });

  const manufacturer = getManufacturer();
  if (manufacturer.manufacturerName) {
    Object.entries(manufacturer).forEach(([name, value]) => {
      const field = manufacturerForm.elements[name];
      if (field) field.value = value;
    });
  }

  renderAdmin();
}

function renderAdmin() {
  if (!adminProductList) return;
  const products = getProducts();
  adminProductList.innerHTML = products.length ? products.map((product) => `
    <div class="admin-product-row">
      <img src="${escapeHtml(product.image)}" alt="">
      <p>${escapeHtml(product.name)}</p>
      <span>$${Number(product.price).toFixed(2)}</span>
      <button type="button" data-delete-product="${product.id}">Remove</button>
    </div>
  `).join("") : '<p class="empty-state">No products added.</p>';

  adminProductList.querySelectorAll("[data-delete-product]").forEach((button) => {
    button.addEventListener("click", () => {
      saveProducts(getProducts().filter((product) => product.id !== button.dataset.deleteProduct));
      renderAdmin();
    });
  });

  const orders = getOrders();
  const manufacturer = getManufacturer();
  orderList.innerHTML = orders.length ? orders.map((order) => `
    <div class="order-row">
      <strong>${escapeHtml(order.id)}</strong>
      <div><strong>${escapeHtml(order.productName)}</strong><p>$${Number(order.productPrice).toFixed(2)}</p></div>
      <div><p>${escapeHtml(order.customerName)}</p><p>${escapeHtml(order.customerPhone)}</p><p>${escapeHtml(order.alternatePhone)}</p></div>
      <div><p>${escapeHtml(order.customerEmail)}</p><p>${escapeHtml(order.address)}</p></div>
      <button type="button" data-send-order="${order.id}">Send to manufacturer</button>
    </div>
  `).join("") : '<p class="empty-state">No orders placed yet.</p>';

  orderList.querySelectorAll("[data-send-order]").forEach((button) => {
    button.addEventListener("click", () => {
      const order = getOrders().find((item) => item.id === button.dataset.sendOrder);
      if (!order || !manufacturer.manufacturerEmail) {
        alert("Configure the manufacturer email first.");
        return;
      }
      const subject = encodeURIComponent(`NOIR STATE order ${order.id}`);
      const body = encodeURIComponent([
        `Order: ${order.id}`,
        `Product: ${order.productName}`,
        `Price: $${Number(order.productPrice).toFixed(2)}`,
        `Customer: ${order.customerName}`,
        `Email: ${order.customerEmail}`,
        `Phone: ${order.customerPhone}`,
        `Alternate phone: ${order.alternatePhone}`,
        `Address: ${order.address}`
      ].join("\n"));
      window.location.href = `mailto:${encodeURIComponent(manufacturer.manufacturerEmail)}?subject=${subject}&body=${body}`;
    });
  });
}

const clearOrders = document.querySelector("#clear-orders");
if (clearOrders) {
  clearOrders.addEventListener("click", () => {
    if (confirm("Clear every saved customer order?")) {
      localStorage.removeItem(ORDERS_KEY);
      renderAdmin();
    }
  });
}
