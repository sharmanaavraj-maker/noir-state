const menuToggle = document.querySelector(".menu-toggle");
const navLinks = document.querySelector(".nav-links");

if (menuToggle && navLinks) {
  menuToggle.addEventListener("click", () => {
    const open = navLinks.classList.toggle("open");
    menuToggle.setAttribute("aria-expanded", String(open));
  });
}

const PRODUCTS_KEY = "davsoProducts";
const ORDERS_KEY = "davsoOrders";
const MANUFACTURER_KEY = "davsoManufacturer";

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
  let activeProducts = [];
  async function loadShop() {
    try {
      const response = await fetch("/api/products");
      activeProducts = response.ok ? await response.json() : getProducts();
    } catch {
      activeProducts = getProducts();
    }
    document.querySelector("#product-count").textContent = `${activeProducts.length} ${activeProducts.length === 1 ? "product" : "products"}`;
    if (!activeProducts.length) {
      shopGrid.innerHTML = '<p class="empty-state">No published products yet.</p>';
    } else {
      shopGrid.innerHTML = activeProducts.map((product) => `
        <article class="product-card">
          <img src="${escapeHtml(product.image)}" alt="${escapeHtml(product.name)}">
          <div><p>${escapeHtml(product.name)}</p><span>₹${(Number(product.price) / (product.price > 10000 ? 100 : 1)).toFixed(2)}</span></div>
          <button class="cta order-button" type="button" data-product-id="${product.id}">Order now <span>↗</span></button>
        </article>
      `).join("");
    }
  }
  loadShop();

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
        <label class="full">PIN code<input name="pinCode" inputmode="numeric" pattern="[0-9]{6}" required></label>
        <label class="full">Delivery instructions<textarea name="deliveryInstructions" rows="2"></textarea></label>
        <button class="cta" type="submit">Place order <span>↗</span></button>
      </form>
    </div>`;
  document.body.appendChild(modal);

  let selectedProduct = null;
  shopGrid.addEventListener("click", (event) => {
    const button = event.target.closest(".order-button");
    if (!button) return;
    selectedProduct = activeProducts.find((product) => String(product.id) === button.dataset.productId);
    if (!selectedProduct) return;
    document.querySelector("#modal-product").innerHTML = `
      <div class="modal-product">
        <img src="${escapeHtml(selectedProduct.image)}" alt="${escapeHtml(selectedProduct.name)}">
        <div><strong>${escapeHtml(selectedProduct.name)}</strong><p>${escapeHtml(selectedProduct.description || "")}</p><p>₹${(Number(selectedProduct.price) / (selectedProduct.price > 10000 ? 100 : 1)).toFixed(2)}</p></div>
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
    fetch("/api/orders", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({
        ...data,
        items: [{productId: selectedProduct.id, quantity: 1, size: "", colour: ""}]
      })
    }).then(async (response) => {
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || "Unable to place order");
      form.reset();
      modal.classList.remove("open");
      alert(`Order placed successfully. Order ID: ${result.orderId}`);
    }).catch((error) => alert(error.message));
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
    fetch("/api/admin/products", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({
        name: data.name,
        price: data.price,
        image: data.image,
        description: data.description,
        category: "General",
        stock: 100,
        status: "published"
      })
    }).then(async (response) => {
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || "Unable to add product");
      event.currentTarget.reset();
      renderAdmin();
      alert("Product uploaded and published.");
    }).catch((error) => alert(error.message));
  });

  manufacturerForm.addEventListener("submit", (event) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.currentTarget).entries());
    fetch("/api/admin/manufacturers", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({
        name: data.manufacturerName,
        email: data.manufacturerEmail,
        phone: data.manufacturerPhone,
        companyName: data.companyName,
        address: data.address,
        city: data.city,
        state: data.state,
        pinCode: data.pinCode,
        manufacturerId: data.manufacturerId
      })
    }).then(async (response) => {
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || "Unable to save manufacturer");
      return fetch(`/api/admin/manufacturers/${result.id}/account`, {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({email: data.manufacturerEmail, password: data.password})
      }).then(async (accountResponse) => {
        const accountResult = await accountResponse.json();
        if (!accountResponse.ok) throw new Error(accountResult.error || "Unable to create login");
        event.currentTarget.reset();
        renderAdmin();
        alert("Manufacturer registered and login account created.");
      });
    }).catch((error) => alert(error.message));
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

async function renderAdmin() {
  if (!adminProductList) return;
  let products = getProducts();
  let orders = getOrders();
  let manufacturers = [];
  try {
    const productResponse = await fetch("/api/admin/products");
    if (productResponse.ok) products = await productResponse.json();
    const orderResponse = await fetch("/api/admin/orders");
    if (orderResponse.ok) orders = await orderResponse.json();
    const manufacturerResponse = await fetch("/api/admin/manufacturers");
    if (manufacturerResponse.ok) manufacturers = await manufacturerResponse.json();
  } catch {
    // Local static preview fallback remains available.
  }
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

  const manufacturerList = document.querySelector("#manufacturer-list");
  if (manufacturerList) {
    manufacturerList.innerHTML = manufacturers.length ? manufacturers.map((manufacturer) => `
      <div class="admin-product-row">
        <div></div>
        <p>${escapeHtml(manufacturer.name)} · ${escapeHtml(manufacturer.manufacturer_id || "")}</p>
        <span>${manufacturer.suspended ? "Suspended" : "Active"}</span>
        <button type="button" data-suspend-manufacturer="${manufacturer.id}">${manufacturer.suspended ? "Reactivate" : "Suspend"}</button>
      </div>
    `).join("") : '<p class="empty-state">No manufacturers registered.</p>';
    manufacturerList.querySelectorAll("[data-suspend-manufacturer]").forEach((button) => {
      button.addEventListener("click", async () => {
        const isActive = button.textContent.trim() === "Suspend";
        await fetch(`/api/admin/manufacturers/${button.dataset.suspendManufacturer}/suspend`, {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({suspended: isActive})
        });
        renderAdmin();
      });
    });
  }

  const manufacturer = getManufacturer();
  orderList.innerHTML = orders.length ? orders.map((order) => `
    <div class="order-row">
      <strong>${escapeHtml(order.id)}</strong>
      <div><strong>${escapeHtml(order.productName || order.items?.[0]?.product_name || "Product")}</strong><p>₹${((order.productPrice || order.items?.[0]?.unit_price || 0) / 100).toFixed(2)}</p></div>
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
      const subject = encodeURIComponent(`DAVSO order ${order.id}`);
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

