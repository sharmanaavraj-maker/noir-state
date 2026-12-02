(() => {
  const config = window.DAVSO_CONFIG || {};
  const cartKey = "davsoCart";

  function getCart() {
    try {
      const cart = JSON.parse(localStorage.getItem(cartKey) || "[]");
      return Array.isArray(cart) ? cart : [];
    } catch {
      return [];
    }
  }

  function setCart(cart) {
    localStorage.setItem(cartKey, JSON.stringify(cart));
    updateCartCount();
  }

  function updateCartCount() {
    const count = getCart().reduce((sum, item) => sum + item.quantity, 0);
    document.querySelectorAll("[data-cart-count]").forEach((element) => {
      element.textContent = String(count);
    });
  }

  function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, (character) => ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#039;"
    })[character]);
  }

  function formatPrice(price, currency = "INR") {
    return new Intl.NumberFormat("en-IN", {
      style: "currency",
      currency
    }).format(Number(price));
  }

  function configuredClient() {
    if (!window.supabase || !config.supabaseUrl || !config.supabaseAnonKey) {
      return null;
    }
    return window.supabase.createClient(config.supabaseUrl, config.supabaseAnonKey);
  }

  const menuToggle = document.querySelector(".menu-toggle");
  const navLinks = document.querySelector(".nav-links");
  if (menuToggle && navLinks) {
    menuToggle.addEventListener("click", () => {
      const expanded = navLinks.classList.toggle("open");
      menuToggle.setAttribute("aria-expanded", String(expanded));
    });
  }
  updateCartCount();

  const shopGrid = document.querySelector("#shop-grid");
  if (shopGrid) {
    const count = document.querySelector("#product-count");
    const state = document.querySelector("#shop-status");
    const categorySelect = document.querySelector("#category-filter");
    const sortSelect = document.querySelector("#sort-products");
    const client = configuredClient();
    let products = [];

    function renderProducts() {
      const category = categorySelect.value;
      const sort = sortSelect.value;
      let shown = products.filter((product) => category === "all" || product.category === category);
      if (sort === "price-asc") shown.sort((a, b) => Number(a.price) - Number(b.price));
      if (sort === "price-desc") shown.sort((a, b) => Number(b.price) - Number(a.price));
      if (sort === "newest") shown.sort((a, b) => new Date(b.created_at) - new Date(a.created_at));

      count.textContent = `${shown.length} ${shown.length === 1 ? "piece" : "pieces"}`;
      if (!shown.length) {
        shopGrid.innerHTML = "";
        state.hidden = false;
        state.textContent = products.length
          ? "No pieces in this category yet. Try another filter."
          : "No products are published yet. Please check back soon.";
        return;
      }

      state.hidden = true;
      shopGrid.innerHTML = shown.map((product) => {
        const sizes = Array.isArray(product.sizes) ? product.sizes : [];
        const colours = Array.isArray(product.colours) ? product.colours : [];
        const image = product.image_url || (Array.isArray(product.images) ? product.images[0] : "");
        return `
          <article class="product-card" data-product-id="${escapeHtml(product.id)}">
            <img src="${escapeHtml(image || "images/product-placeholder.svg")}"
              alt="${escapeHtml(product.name)}"
              loading="lazy" decoding="async">
            <div class="product-meta">
              <p>${escapeHtml(product.name)}</p>
              <span>${formatPrice(product.price, product.currency)}</span>
            </div>
            <p class="product-category">${escapeHtml(product.category || "DAVSO")}</p>
            ${product.stock_quantity > 0
              ? `<div class="variant-controls">
                  ${sizes.length ? `<label>Size<select class="variant-size" aria-label="Choose size for ${escapeHtml(product.name)}" required><option value="">Choose size</option>${sizes.map((size) => `<option value="${escapeHtml(size)}">${escapeHtml(size)}</option>`).join("")}</select></label>` : ""}
                  ${colours.length ? `<label>Colour<select class="variant-colour" aria-label="Choose colour for ${escapeHtml(product.name)}"><option value="">Choose colour</option>${colours.map((colour) => `<option value="${escapeHtml(colour)}">${escapeHtml(colour)}</option>`).join("")}</select></label>` : ""}
                  <button class="cta add-to-cart" type="button" data-add-product="${escapeHtml(product.id)}">Add to bag <span>↗</span></button>
                </div>`
              : '<p class="stock-state">Currently out of stock</p>'}
          </article>`;
      }).join("");
    }

    async function loadProducts() {
      if (!client) {
        state.hidden = false;
        state.textContent = "The shared product catalogue is not configured yet. Please check back soon.";
        count.textContent = "Catalogue unavailable";
        return;
      }

      state.hidden = false;
      state.textContent = "Loading the collection…";
      const { data, error } = await client
        .from("products")
        .select("id,name,price,currency,description,image_url,images,sizes,colours,category,stock_quantity,status,created_at")
        .eq("status", "published");

      if (error) {
        state.textContent = "We couldn’t load the collection. Please try again in a moment.";
        count.textContent = "Collection unavailable";
        return;
      }

      products = data || [];
      const categories = [...new Set(products.map((product) => product.category).filter(Boolean))].sort();
      categorySelect.innerHTML = '<option value="all">All categories</option>' +
        categories.map((category) => `<option value="${escapeHtml(category)}">${escapeHtml(category)}</option>`).join("");
      renderProducts();
    }

    categorySelect.addEventListener("change", renderProducts);
    sortSelect.addEventListener("change", renderProducts);
    shopGrid.addEventListener("click", (event) => {
      const button = event.target.closest("[data-add-product]");
      if (!button) return;
      const card = button.closest(".product-card");
      const product = products.find((entry) => entry.id === button.dataset.addProduct);
      const size = card.querySelector(".variant-size");
      const colour = card.querySelector(".variant-colour");
      if (size && !size.value) {
        size.focus();
        return;
      }
      if (colour && !colour.value) {
        colour.focus();
        return;
      }
      const cart = getCart();
      const existing = cart.find((item) =>
        item.productId === product.id && item.size === (size?.value || "") && item.colour === (colour?.value || ""));
      if (existing) existing.quantity += 1;
      else cart.push({
        productId: product.id,
        quantity: 1,
        size: size?.value || "",
        colour: colour?.value || ""
      });
      setCart(cart);
      button.textContent = "Added to bag";
      window.setTimeout(() => { button.innerHTML = 'Add to bag <span>↗</span>'; }, 1200);
    });
    loadProducts();
  }

  const cartItems = document.querySelector("#cart-items");
  if (cartItems) {
    const status = document.querySelector("#cart-status");
    const subtotal = document.querySelector("#cart-subtotal");
    const checkout = document.querySelector("#checkout-note");
    async function renderCart() {
      const cart = getCart();
      if (!cart.length) {
        cartItems.innerHTML = "";
        status.hidden = false;
        status.textContent = "Your bag is empty. Browse the collection to find your next piece.";
        subtotal.textContent = formatPrice(0);
        checkout.hidden = true;
        return;
      }

      const client = configuredClient();
      if (!client) {
        status.hidden = false;
        status.textContent = "The shared catalogue isn’t configured. Your bag is saved on this device.";
        return;
      }
      status.hidden = false;
      status.textContent = "Loading your bag…";
      const ids = [...new Set(cart.map((item) => item.productId))];
      const { data, error } = await client
        .from("products")
        .select("id,name,price,currency,image_url,images,status")
        .in("id", ids)
        .eq("status", "published");
      if (error) {
        status.textContent = "We couldn’t load your bag. Please refresh the page.";
        return;
      }
      const productsById = new Map((data || []).map((product) => [product.id, product]));
      const validCart = cart.filter((item) => productsById.has(item.productId));
      if (validCart.length !== cart.length) setCart(validCart);
      if (!validCart.length) {
        status.textContent = "The items in your bag are no longer available. Browse the latest collection.";
        cartItems.innerHTML = "";
        subtotal.textContent = formatPrice(0);
        checkout.hidden = true;
        return;
      }

      status.hidden = true;
      let total = 0;
      cartItems.innerHTML = validCart.map((item) => {
        const product = productsById.get(item.productId);
        const price = Number(product.price);
        total += price * item.quantity;
        const image = product.image_url || (Array.isArray(product.images) ? product.images[0] : "");
        return `<article class="cart-row" data-cart-id="${escapeHtml(item.productId)}" data-size="${escapeHtml(item.size)}" data-colour="${escapeHtml(item.colour)}">
          <img src="${escapeHtml(image || "images/product-placeholder.svg")}" alt="${escapeHtml(product.name)}" loading="lazy">
          <div><h2>${escapeHtml(product.name)}</h2>
            <p>${item.size ? `Size: ${escapeHtml(item.size)}` : ""} ${item.colour ? `Colour: ${escapeHtml(item.colour)}` : ""}</p>
            <p>${formatPrice(price, product.currency)}</p>
            <label>Quantity<input class="cart-quantity" type="number" min="1" max="20" value="${item.quantity}" aria-label="Quantity of ${escapeHtml(product.name)}"></label>
          </div>
          <button type="button" class="remove-cart-item">Remove</button>
        </article>`;
      }).join("");
      subtotal.textContent = formatPrice(total);
      checkout.hidden = false;
    }

    cartItems.addEventListener("change", (event) => {
      if (!event.target.matches(".cart-quantity")) return;
      const row = event.target.closest(".cart-row");
      const cart = getCart();
      const item = cart.find((entry) => entry.productId === row.dataset.cartId &&
        entry.size === row.dataset.size && entry.colour === row.dataset.colour);
      if (item) {
        item.quantity = Math.min(20, Math.max(1, Number(event.target.value) || 1));
        setCart(cart);
        renderCart();
      }
    });
    cartItems.addEventListener("click", (event) => {
      if (!event.target.matches(".remove-cart-item")) return;
      const row = event.target.closest(".cart-row");
      setCart(getCart().filter((item) => !(item.productId === row.dataset.cartId &&
        item.size === row.dataset.size && item.colour === row.dataset.colour)));
      renderCart();
    });
    renderCart();
  }

  const contactForm = document.querySelector("#contact-form");
  if (contactForm) {
    contactForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      const message = document.querySelector("#contact-status");
      const endpoint = config.contactEndpoint;
      if (!endpoint || !endpoint.startsWith("https://")) {
        message.textContent = "Contact submissions are not configured yet. Please check back later.";
        message.dataset.state = "error";
        return;
      }
      const submit = contactForm.querySelector('button[type="submit"]');
      submit.disabled = true;
      message.textContent = "Sending your message…";
      message.dataset.state = "pending";
      const values = Object.fromEntries(new FormData(contactForm).entries());
      try {
        const response = await fetch(endpoint, {
          method: "POST",
          headers: { "Accept": "application/json", "Content-Type": "application/json" },
          body: JSON.stringify(values)
        });
        if (!response.ok) throw new Error("Contact service rejected the submission");
        contactForm.reset();
        message.textContent = "Thanks — your message has been sent.";
        message.dataset.state = "success";
      } catch {
        message.textContent = "We couldn’t send your message. Please try again later.";
        message.dataset.state = "error";
      } finally {
        submit.disabled = false;
      }
    });
  }
})();
