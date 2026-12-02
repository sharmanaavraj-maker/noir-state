(() => {
  const config = window.DAVSO_CONFIG || {};
  const statusText = (element, text, state = "") => {
    if (!element) return;
    element.textContent = text;
    element.dataset.state = state;
  };
  const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#039;"
  })[character]);
  const client = window.supabase && config.supabaseUrl && config.supabaseAnonKey
    ? window.supabase.createClient(config.supabaseUrl, config.supabaseAnonKey)
    : null;

  const loginForm = document.querySelector("#owner-login-form");
  if (loginForm) {
    const loginStatus = document.querySelector("#owner-login-status");
    const ownerCheck = async () => {
      if (!client) {
        statusText(loginStatus, "Owner sign-in is unavailable until Supabase is configured.", "error");
        return false;
      }
      try {
        const { data: { session } } = await client.auth.getSession();
        if (!session) return false;
        const { data, error } = await client.rpc("is_davso_owner");
        if (error || data !== true) {
          await client.auth.signOut();
          return false;
        }
        window.location.replace("admin.html");
        return true;
      } catch {
        statusText(loginStatus, "Could not verify access with Supabase. Please try again.", "error");
        return false;
      }
    };

    ownerCheck();
    loginForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (!client) {
        statusText(loginStatus, "Owner sign-in is unavailable until Supabase is configured.", "error");
        return;
      }
      const button = loginForm.querySelector('button[type="submit"]');
      button.disabled = true;
      statusText(loginStatus, "Signing in…", "pending");
      const values = Object.fromEntries(new FormData(loginForm).entries());
      const { error: signInError } = await client.auth.signInWithPassword({
        email: values.email,
        password: values.password
      });
      if (signInError) {
        statusText(loginStatus, "Sign-in failed. Check your credentials and try again.", "error");
        button.disabled = false;
        return;
      }
      const { data, error } = await client.rpc("is_davso_owner");
      if (error || data !== true) {
        await client.auth.signOut();
        statusText(loginStatus, "This account is not on the DAVSO owner allowlist.", "error");
        button.disabled = false;
        return;
      }
      window.location.replace("admin.html");
    });

  }

  const adminShell = document.querySelector("#admin-shell");
  if (!adminShell) return;
  const gateStatus = document.querySelector("#owner-gate-status");
  const productForm = document.querySelector("#product-form");
  const manufacturerForm = document.querySelector("#manufacturer-form");
  const productList = document.querySelector("#admin-product-list");
  const manufacturerList = document.querySelector("#admin-manufacturer-list");
  const orderList = document.querySelector("#admin-order-list");
  let editingId = null;
  let manufacturerRows = [];

  function showError(element, error, fallback) {
    statusText(element, error?.message || fallback, "error");
  }

  async function loadProducts() {
    const output = document.querySelector("#admin-product-status");
    statusText(output, "Loading products…", "pending");
    const { data, error } = await client.from("products")
      .select("id,name,price,currency,description,image_url,images,sizes,colours,category,stock_quantity,status,created_at")
      .order("created_at", { ascending: false });
    if (error) {
      showError(output, error, "Products could not be loaded.");
      return;
    }
    const { data: assignments, error: assignmentError } = await client
      .from("davso_product_manufacturers")
      .select("product_id,manufacturer_id");
    if (assignmentError) {
      showError(output, assignmentError, "Product manufacturer assignments could not be loaded.");
      return;
    }
    const manufacturerByProduct = new Map((assignments || []).map((assignment) => [assignment.product_id, assignment.manufacturer_id]));
    data.forEach((product) => { product.manufacturer_id = manufacturerByProduct.get(product.id) || ""; });
    if (!data.length) {
      productList.innerHTML = "";
      statusText(output, "No products yet. Add a product using the form.", "empty");
      return;
    }
    statusText(output, `${data.length} products`, "success");
    productList.innerHTML = data.map((product) => `
      <article class="admin-product-row admin-product-card">
        <img src="${escapeHtml(product.image_url || "images/product-placeholder.svg")}" alt="" loading="lazy">
        <div><p>${escapeHtml(product.name)}</p><span>${new Intl.NumberFormat("en-IN", {style:"currency",currency:product.currency || "INR"}).format(product.price)} · ${escapeHtml(product.category)}</span><small>${escapeHtml(product.status)} · ${product.stock_quantity} in stock</small></div>
        <div class="admin-row-actions">
          <button type="button" data-edit="${escapeHtml(product.id)}">Edit</button>
          <button type="button" data-publish="${escapeHtml(product.id)}">${product.status === "published" ? "Unpublish" : "Publish"}</button>
          <button type="button" data-delete="${escapeHtml(product.id)}">Delete</button>
        </div>
      </article>
    `).join("");
    productList.querySelectorAll("[data-edit]").forEach((button) => {
      button.addEventListener("click", () => editProduct(data.find((product) => product.id === button.dataset.edit)));
    });
    productList.querySelectorAll("[data-publish]").forEach((button) => {
      button.addEventListener("click", async () => {
        const product = data.find((entry) => entry.id === button.dataset.publish);
        const { error: updateError } = await client.from("products")
          .update({status: product.status === "published" ? "draft" : "published", updated_at: new Date().toISOString()})
          .eq("id", product.id);
        if (updateError) showError(output, updateError, "Visibility could not be changed.");
        else await loadProducts();
      });
    });
    productList.querySelectorAll("[data-delete]").forEach((button) => {
      button.addEventListener("click", async () => {
        if (!window.confirm("Delete this product? This cannot be undone.")) return;
        const { error: deleteError } = await client.from("products").delete().eq("id", button.dataset.delete);
        if (deleteError) showError(output, deleteError, "Product could not be deleted.");
        else await loadProducts();
      });
    });
  }

  function editProduct(product) {
    if (!product) return;
    editingId = product.id;
    productForm.elements.name.value = product.name || "";
    productForm.elements.price.value = product.price ?? "";
    productForm.elements.description.value = product.description || "";
    productForm.elements.image_url.value = product.image_url || "";
    productForm.elements.images.value = (product.images || []).join("\n");
    productForm.elements.category.value = product.category || "";
    productForm.elements.sizes.value = (product.sizes || []).join(", ");
    productForm.elements.colours.value = (product.colours || []).join(", ");
    productForm.elements.stock_quantity.value = product.stock_quantity ?? 0;
    productForm.elements.status.value = product.status || "draft";
    productForm.elements.manufacturer_id.value = product.manufacturer_id || "";
    document.querySelector("#product-form-title").textContent = "Edit product";
    document.querySelector("#product-submit-label").textContent = "Update product";
    document.querySelector("#cancel-edit").hidden = false;
    window.scrollTo({top: 0, behavior: "smooth"});
  }

  function resetProductForm() {
    editingId = null;
    productForm.reset();
    productForm.elements.stock_quantity.value = 0;
    productForm.elements.manufacturer_id.value = "";
    document.querySelector("#product-form-title").textContent = "Add product";
    document.querySelector("#product-submit-label").textContent = "Save product";
    document.querySelector("#cancel-edit").hidden = true;
  }

  productForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const formStatus = document.querySelector("#product-form-status");
    const values = Object.fromEntries(new FormData(productForm).entries());
    const splitValues = (value) => value.split(",").map((part) => part.trim()).filter(Boolean);
    const imageList = values.images.split(/\r?\n/).map((part) => part.trim()).filter(Boolean);
    const payload = {
      name: values.name.trim(),
      price: Number(values.price),
      currency: "INR",
      description: values.description.trim(),
      image_url: values.image_url.trim(),
      images: imageList,
      sizes: splitValues(values.sizes),
      colours: splitValues(values.colours),
      category: values.category.trim(),
      stock_quantity: Number(values.stock_quantity),
      status: values.status,
      updated_at: new Date().toISOString()
    };
    if (!Number.isFinite(payload.price) || !Number.isInteger(payload.stock_quantity) || payload.stock_quantity < 0) {
      statusText(formStatus, "Enter a valid price and whole-number stock count.", "error");
      return;
    }
    if (![payload.image_url, ...imageList].every((url) => url.startsWith("https://"))) {
      statusText(formStatus, "Product image URLs must use HTTPS.", "error");
      return;
    }
    statusText(formStatus, "Saving product…", "pending");
    const result = editingId
      ? await client.from("products").update(payload).eq("id", editingId).select("id").single()
      : await client.from("products").insert(payload).select("id").single();
    if (result.error) {
      showError(formStatus, result.error, "Product could not be saved.");
      return;
    }
    const savedProductId = result.data.id;
    const manufacturerId = values.manufacturer_id;
    const assignment = manufacturerId
      ? await client.from("davso_product_manufacturers").upsert({product_id: savedProductId, manufacturer_id: manufacturerId})
      : await client.from("davso_product_manufacturers").delete().eq("product_id", savedProductId);
    if (assignment.error) {
      showError(formStatus, assignment.error, "Product saved, but manufacturer assignment failed.");
      await loadProducts();
      return;
    }
    statusText(formStatus, "Product saved.", "success");
    resetProductForm();
    await loadProducts();
  });

  document.querySelector("#cancel-edit").addEventListener("click", resetProductForm);

  manufacturerForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const formStatus = document.querySelector("#manufacturer-form-status");
    const values = Object.fromEntries(new FormData(manufacturerForm).entries());
    statusText(formStatus, "Saving manufacturer record…", "pending");
    const { error } = await client.from("davso_manufacturers").insert({
      manufacturer_id: values.manufacturer_id.trim(),
      name: values.name.trim(),
      company_name: values.company_name.trim() || null,
      email: values.email.trim() || null,
      phone: values.phone.trim() || null,
      address: values.address.trim() || null
    });
    if (error) {
      showError(formStatus, error, "Manufacturer record could not be saved.");
      return;
    }
    manufacturerForm.reset();
    statusText(formStatus, "Private manufacturer record saved.", "success");
    await loadPrivateOwnerData();
  });

  async function loadPrivateOwnerData() {
    const manufacturerStatus = document.querySelector("#admin-manufacturer-status");
    const orderStatus = document.querySelector("#admin-order-status");
    const [manufacturers, orders] = await Promise.all([
      client.from("davso_manufacturers").select("id,manufacturer_id,name,company_name,email,phone,active").order("name"),
      client.from("davso_orders").select("id,customer_name,customer_email,customer_phone,total,currency,status,payment_status,created_at").order("created_at", {ascending:false})
    ]);

    if (manufacturers.error) showError(manufacturerStatus, manufacturers.error, "Manufacturer records could not be loaded.");
    else {
      manufacturerRows = manufacturers.data || [];
      document.querySelector("#product-form").elements.manufacturer_id.innerHTML =
        '<option value="">Not assigned</option>' + manufacturerRows.map((manufacturer) =>
          `<option value="${escapeHtml(manufacturer.id)}">${escapeHtml(manufacturer.manufacturer_id)} — ${escapeHtml(manufacturer.name)}</option>`
        ).join("");
      manufacturerList.innerHTML = manufacturerRows.length ? manufacturerRows.map((manufacturer) => `
        <p class="private-record"><strong>${escapeHtml(manufacturer.manufacturer_id)} / ${escapeHtml(manufacturer.name)}</strong><br>
        ${escapeHtml(manufacturer.company_name || "")} · ${escapeHtml(manufacturer.email || "")} · ${escapeHtml(manufacturer.phone || "")}
        <span>${manufacturer.active ? "Active" : "Inactive"}</span></p>
      `).join("") : '<p class="empty-state">No private manufacturer records exist.</p>';
      statusText(manufacturerStatus, `${manufacturerRows.length} private manufacturer records`, "success");
    }

    if (orders.error) showError(orderStatus, orders.error, "Order records could not be loaded.");
    else if (!orders.data?.length) statusText(orderStatus, "No customer order records exist.", "empty");
    else {
      orderList.innerHTML = orders.data.map((order) => `
        <p class="private-record"><strong>${escapeHtml(order.id)}</strong> · ${escapeHtml(order.customer_name)} · ${escapeHtml(order.customer_email)} · ${escapeHtml(order.customer_phone)} · ${escapeHtml(order.status)} · ${escapeHtml(order.payment_status)}</p>
      `).join("");
      statusText(orderStatus, `${orders.data.length} private order records`, "success");
    }
  }

  async function guardAndLoad() {
    if (!client) {
      statusText(gateStatus, "Dashboard unavailable: configure Supabase before signing in.", "error");
      return;
    }
    try {
      const { data: { session }, error: sessionError } = await client.auth.getSession();
      if (sessionError || !session) {
        window.location.replace("owner-login.html");
        return;
      }
      const { data: isOwner, error: ownerError } = await client.rpc("is_davso_owner");
      if (ownerError || isOwner !== true) {
        await client.auth.signOut();
        window.location.replace("owner-login.html");
        return;
      }
      gateStatus.hidden = true;
      adminShell.hidden = false;
      await Promise.all([loadProducts(), loadPrivateOwnerData()]);
    } catch {
      statusText(gateStatus, "Could not verify owner access. Dashboard data remains hidden.", "error");
    }
  }

  document.querySelector("#owner-signout").addEventListener("click", async () => {
    await client.auth.signOut();
    window.location.replace("owner-login.html");
  });
  guardAndLoad();
})();
