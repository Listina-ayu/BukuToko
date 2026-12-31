document.addEventListener("DOMContentLoaded", () => {
    loadDashboardData();
    loadFinancialSummary();
    initializeIncomeEntry();
    setTransactionModalDateToDefault();
    initializeOnlineStatus();
    const financialStartDate = document.getElementById("financialStartDate");
    const financialEndDate = document.getElementById("financialEndDate");
    const localToday = new Date();
    const todayForFinancialFilter = [
        localToday.getFullYear(),
        String(localToday.getMonth() + 1).padStart(2, "0"),
        String(localToday.getDate()).padStart(2, "0")
    ].join("-");
    financialStartDate.value = todayForFinancialFilter;
    financialEndDate.value = todayForFinancialFilter;
    document.getElementById("financialPeriod").addEventListener("change", (event) => {
        const customDates = document.getElementById("financialCustomDates");
        const isCustom = event.target.value === "custom";
        customDates.classList.toggle("hidden", !isCustom);
        if (!isCustom) {
            loadFinancialSummary(event.target.value);
        }
    });
    document.getElementById("applyFinancialDates").addEventListener("click", () => {
        loadFinancialSummary(
            "custom",
            financialStartDate.value,
            financialEndDate.value
        );
    });

    // Shortcut Ctrl + K untuk fokus pencarian
    document.addEventListener("keydown", (e) => {
        if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
            e.preventDefault();
            document.getElementById("globalSearchInput").focus();
        }
    });

    function initializeOnlineStatus() {
        const onlineStatus = document.getElementById("onlineStatus");
        const onlineLabel = onlineStatus.querySelector(".online-label");

        function setOnlineStatus(isOnline) {
            onlineStatus.classList.toggle("is-offline", !isOnline);
            onlineLabel.textContent = isOnline ? "Online" : "Offline";
        }

        async function checkOnlineStatus() {
            if (!navigator.onLine) {
                setOnlineStatus(false);
                return;
            }

            try {
                const response = await fetch("/api/dashboard", { cache: "no-store" });
                setOnlineStatus(response.ok && navigator.onLine);
            } catch {
                setOnlineStatus(false);
            }
        }

        window.addEventListener("offline", () => setOnlineStatus(false));
        window.addEventListener("online", checkOnlineStatus);
        checkOnlineStatus();
        window.setInterval(checkOnlineStatus, 15000);
    }

    // Live Search
    document.getElementById("globalSearchInput").addEventListener("input", (e) => {
        if (document.body.classList.contains("debt-mode")) {
            document.getElementById("debtSearchInput").value = e.target.value;
            renderDebtPage();
            return;
        }
        if (document.body.classList.contains("reminder-mode")) {
            renderReminderList(e.target.value);
            return;
        }
        if (document.body.classList.contains("stock-mode")) {
            const stockSearch = document.getElementById("stockTableSearch");
            if (stockSearch) {
                stockSearch.value = e.target.value;
                filterStockTable({ target: stockSearch });
            }
            return;
        }
        if (document.body.classList.contains("belanja-mode")) {
            const belanjaSearch = document.getElementById("belanjaTableSearch");
            if (belanjaSearch) {
                belanjaSearch.value = e.target.value;
                filterBelanjaTable({ target: belanjaSearch });
            }
            return;
        }
        if (document.body.classList.contains("transaksi-mode")) {
            filterAllTransactions(e.target.value);
            return;
        }
        if (document.body.classList.contains("income-mode") ||
            document.body.classList.contains("expense-mode") ||
            document.body.classList.contains("settings-mode")) {
            return;
        }
        loadDashboardData(document.getElementById("periodeSelect").value, e.target.value);
    });

    // Enter di halaman Pemasukan/Pengeluaran membuka hasil pencarian di Semua Transaksi
    document.getElementById("globalSearchInput").addEventListener("keydown", (e) => {
        const onFormPage = document.body.classList.contains("income-mode") ||
            document.body.classList.contains("expense-mode");
        if (e.key === "Enter" && onFormPage && e.target.value.trim()) {
            e.preventDefault();
            switchPage("transaksi", { search: e.target.value.trim() });
        }
    });

    // Filter Periode Grafik
    document.getElementById("periodeSelect").addEventListener("change", (e) => {
        loadDashboardData(e.target.value, document.getElementById("globalSearchInput").value);
    });

    // Navigasi Sidebar
    document.querySelectorAll(".nav-item").forEach((btn) => {
        btn.addEventListener("click", () => {
            switchPage(btn.dataset.page);
        });
    });

    const storeSettingsForm = document.getElementById("storeSettingsForm");
    storeSettingsForm.addEventListener("input", renderReceiptPreview);
    storeSettingsForm.addEventListener("change", renderReceiptPreview);
    storeSettingsForm.addEventListener("submit", saveStoreSettings);
    renderReceiptPreview();

    const reminderForm = document.getElementById("reminderForm");
    reminderForm.addEventListener("submit", saveCustomerReminder);
    document.getElementById("cancelReminderEdit").addEventListener("click", resetReminderForm);
    document.getElementById("reminderRows").addEventListener("click", handleReminderAction);

    // Submit Transaksi Baru
    document.getElementById("formTransaksi").addEventListener("submit", async (e) => {
        e.preventDefault();
        setTransactionModalFeedback("");
        const formData = new FormData(e.target);
        const payload = Object.fromEntries(formData.entries());
        payload.tanggal_iso = payload.tanggal;
        payload.tanggal = formatIncomeDate(payload.tanggal);

        const submitButton = e.target.querySelector('button[type="submit"]');
        submitButton.disabled = true;
        try {
            const response = await fetch("/api/transaksi", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload)
            });
            const result = await response.json();
            if (!response.ok) {
                throw new Error(result.message || "Transaksi gagal disimpan.");
            }

            closeModalTransaksi();
            e.target.reset();
            setTransactionModalDateToDefault();
            updateTransactionModalFields();
            await switchPage("transaksi");
        } catch (error) {
            setTransactionModalFeedback(error.message || "Transaksi gagal disimpan.");
        } finally {
            submitButton.disabled = false;
        }
    });
    document.getElementById("trxJenis").addEventListener("change", updateTransactionModalFields);
    updateTransactionModalFields();
    document.getElementById("subPageContent").addEventListener("click", handleAllTransactionsAction);

    document.getElementById("addIncomeItem").addEventListener("click", addIncomeItemRow);
    document.getElementById("incomeProductRows").addEventListener("input", updateIncomeTotals);
    document.getElementById("incomeProductRows").addEventListener("change", (e) => {
        if (e.target.classList.contains("income-product-select")) {
            const product = incomeInventory.find((item) => String(item.id) === e.target.value);
            const row = e.target.closest(".income-product-row");
            row.querySelector(".income-unit-price").value = product ? product.harga_jual : "";
        }
        updateIncomeTotals();
    });
    document.getElementById("incomeProductRows").addEventListener("click", (e) => {
        const removeButton = e.target.closest(".income-remove-item");
        if (removeButton) {
            removeButton.closest(".income-product-row").remove();
            updateIncomeTotals();
        }
    });
    document.getElementById("incomeReceived").addEventListener("input", updateIncomeTotals);
    document.getElementById("incomeServiceFee").addEventListener("input", updateIncomeTotals);
    document.getElementById("incomeService").addEventListener("change", updateServiceFee);
    document.getElementById("incomeForm").addEventListener("submit", submitIncomeEntry);
    document.getElementById("cancelIncome").addEventListener("click", cancelIncomeEntry);
    document.getElementById("printLatestIncome").addEventListener("click", () => {
        if (latestIncomeReceiptId) {
            openReceiptPage("penjualan", latestIncomeReceiptId);
        }
    });
    document.getElementById("recentTrxBody").addEventListener("click", (event) => {
        const button = event.target.closest("[data-receipt-type]");
        if (button) {
            openReceiptPage(button.dataset.receiptType, button.dataset.receiptId);
        }
    });
    document.getElementById("expenseForm").addEventListener("submit", submitExpenseEntry);
    document.getElementById("resetExpense").addEventListener("click", resetExpenseEntry);
    document.getElementById("expenseName").addEventListener("change", updateExpenseOtherField);
    document.getElementById("debtSearchInput").addEventListener("input", (e) => {
        document.getElementById("globalSearchInput").value = e.target.value;
        debtCurrentPage = 1;
        renderDebtPage();
    });
    document.getElementById("debtTableBody").addEventListener("click", handleDebtTableAction);
    document.getElementById("debtDetailHistory").addEventListener("click", (event) => {
        const button = event.target.closest("[data-installment-receipt-id]");
        if (button) {
            openReceiptPage("cicilan", button.dataset.installmentReceiptId);
        }
    });
    document.getElementById("debtPrevious").addEventListener("click", () => changeDebtPage(-1));
    document.getElementById("debtNext").addEventListener("click", () => changeDebtPage(1));
    document.getElementById("closeDebtDetails").addEventListener("click", closeDebtDetails);
    document.getElementById("closeDebtDetailsButton").addEventListener("click", closeDebtDetails);
    document.getElementById("debtPaymentForm").addEventListener("submit", submitDebtPayment);
    document.getElementById("printLatestDebtPayment").addEventListener("click", (event) => {
        const receiptId = event.currentTarget.dataset.installmentReceiptId;
        if (receiptId) {
            openReceiptPage("cicilan", receiptId);
        }
    });
    document.getElementById("closeDebtPayment").addEventListener("click", closeDebtPayment);
    document.getElementById("cancelDebtPayment").addEventListener("click", closeDebtPayment);
    document.getElementById("debtDetailModal").addEventListener("click", (e) => {
        if (e.target.id === "debtDetailModal") {
            closeDebtDetails();
        }
    });
    document.getElementById("debtPaymentModal").addEventListener("click", (e) => {
        if (e.target.id === "debtPaymentModal") {
            closeDebtPayment();
        }
    });
    document.getElementById("stockModalForm").addEventListener("submit", submitStockModal);
    document.getElementById("closeStockModal").addEventListener("click", closeStockModal);
    document.getElementById("cancelStockModal").addEventListener("click", closeStockModal);
    document.getElementById("stockModal").addEventListener("click", (e) => {
        if (e.target.id === "stockModal") {
            closeStockModal();
        }
    });
    document.querySelectorAll(".income-type-option").forEach((option) => {
        option.addEventListener("click", () => setIncomeType(option.dataset.incomeType));
    });
    initializeExpenseEntry();
});

let incomeInventory = [];
let selectedIncomeType = "barang";
let latestIncomeReceiptId = null;
let stockItems = [];
let shoppingItems = [];
let stockModalMode = null;
let stockModalItem = null;
let debtTransactions = [];
let debtCurrentPage = 1;
const debtPageSize = 5;
let customerReminders = [];
let editingReminderId = null;

async function loadDashboardData(periode = "7 Hari Terakhir", search = "") {
    const res = await fetch(`/api/dashboard?periode=${encodeURIComponent(periode)}&search=${encodeURIComponent(search)}`);
    const data = await res.json();

    // Update 4 Kartu KPI
    document.getElementById("kpiPemasukan").textContent = data.summary.pemasukan_formatted;
    document.getElementById("kpiPengeluaran").textContent = data.summary.pengeluaran_formatted;
    document.getElementById("kpiUtang").textContent = data.summary.utang_formatted;
    document.getElementById("kpiBelanja").textContent = data.summary.item_belanja_count;
    updateKpiTrend("kpiPemasukanTrend", data.summary.pemasukan_persen);
    updateKpiTrend("kpiPengeluaranTrend", data.summary.pengeluaran_persen);

    // Render Tabel Transaksi Terbaru
    const tbody = document.getElementById("recentTrxBody");
    tbody.innerHTML = "";
    data.transaksi.forEach((trx) => {
        let badgeHtml = "";
        if (trx.jenis === "Pemasukan") {
            badgeHtml = `<span class="badge-jenis jenis-pemasukan"><span class="icon-circle-sm">↑</span> Pemasukan</span>`;
        } else if (trx.jenis === "Pengeluaran") {
            badgeHtml = `<span class="badge-jenis jenis-pengeluaran"><span class="icon-circle-sm">↓</span> Pengeluaran</span>`;
        } else {
            badgeHtml = `<span class="badge-jenis jenis-utang"><span class="icon-circle-sm">👥</span> Utang</span>`;
        }

        const tanggal = escapeHtml(trx.tanggal);
        const keterangan = escapeHtml(trx.keterangan);
        const receiptButton = trx.id_pembayaran
            ? `<button class="btn-secondary" type="button" data-receipt-type="cicilan" data-receipt-id="${Number(trx.id_pembayaran)}">Cetak Struk</button>`
            : trx.has_struk && (trx.jenis === "Pemasukan" || trx.jenis === "Utang")
                ? `<button class="btn-secondary" type="button" data-receipt-type="penjualan" data-receipt-id="${Number(trx.id)}">Cetak Struk</button>`
                : "-";
        const row = `
            <tr>
                <td>${tanggal}</td>
                <td>${badgeHtml}</td>
                <td>${keterangan}</td>
                <td class="text-right"><strong>${trx.jumlah_formatted}</strong></td>
                <td>${receiptButton}</td>
            </tr>
        `;
        tbody.insertAdjacentHTML("beforeend", row);
    });

    // Gambar Grafik Garis Ganda (Pemasukan Biru & Pengeluaran Oranye)
    drawSalesChart(data.grafik);
}

async function loadFinancialSummary(
    period = document.getElementById("financialPeriod").value,
    startDate = "",
    endDate = ""
) {
    const feedback = document.getElementById("financialSummaryFeedback");
    feedback.textContent = "";
    const params = new URLSearchParams({ periode: period });
    if (period === "custom") {
        if (!startDate || !endDate) {
            feedback.textContent = "Pilih tanggal mulai dan tanggal akhir.";
            return;
        }
        params.set("mulai", startDate);
        params.set("akhir", endDate);
    }

    try {
        const response = await fetch(`/api/ringkasan-keuangan?${params}`);
        const result = await response.json();
        if (!response.ok) {
            throw new Error(result.message || "Ringkasan keuangan gagal dimuat.");
        }
        document.getElementById("financialIncome").textContent = result.pemasukan_formatted;
        document.getElementById("financialExpense").textContent = result.pengeluaran_formatted;
        document.getElementById("financialBalance").textContent = result.selisih_formatted;
        document.getElementById("financialBalance").classList.toggle("is-negative", result.selisih < 0);
        document.getElementById("financialSummaryRange").textContent =
            result.start_date === result.end_date
                ? formatFinancialDate(result.start_date)
                : `${formatFinancialDate(result.start_date)} - ${formatFinancialDate(result.end_date)}`;
    } catch (error) {
        feedback.textContent = error.message || "Ringkasan keuangan gagal dimuat.";
    }
}

function formatFinancialDate(value) {
    return new Date(`${value}T00:00:00`).toLocaleDateString("id-ID", {
        day: "numeric",
        month: "long",
        year: "numeric"
    });
}

function updateKpiTrend(elementId, value) {
    const trend = document.getElementById(elementId);
    trend.textContent = value;
    trend.classList.toggle("negative", value.startsWith("-") && value !== "-");
    trend.classList.toggle("positive", value.startsWith("+"));
}

let lastChartPoints = [];
window.addEventListener("resize", () => {
    if (lastChartPoints.length && document.getElementById("salesChart").clientWidth) {
        drawSalesChart(lastChartPoints);
    }
});

function drawSalesChart(points) {
    lastChartPoints = points;
    const canvas = document.getElementById("salesChart");
    const ctx = canvas.getContext("2d");
    // Sesuaikan resolusi canvas dengan ukuran tampil agar tidak buram/tertarik
    const dpr = window.devicePixelRatio || 1;
    const w = Math.max(320, canvas.clientWidth || 520);
    const h = Math.max(155, canvas.clientHeight || 190);
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);

    const padLeft = 50;
    const padRight = 22;
    const padTop = 18;
    const padBottom = 30;
    const plotW = w - padLeft - padRight;
    const plotH = h - padTop - padBottom;
    const highestValue = Math.max(
        0,
        ...points.flatMap((point) => [
            Number(point.pemasukan) || 0,
            Number(point.pengeluaran) || 0
        ])
    );
    const maxVal = Math.max(1000000, Math.ceil(highestValue / 1000000) * 1000000);

    // Garis Grid Horizontal & Label Sumbu Y
    ctx.strokeStyle = "rgba(148, 163, 184, 0.12)";
    ctx.fillStyle = "#94a3b8";
    ctx.font = "12px Inter, sans-serif";
    ctx.textAlign = "right";

    for (let i = 0; i <= 4; i++) {
        const y = padTop + plotH - (i / 4) * plotH;
        ctx.beginPath();
        ctx.moveTo(padLeft, y);
        ctx.lineTo(w - padRight, y);
        ctx.stroke();

        const tickValue = (i / 4) * maxVal;
        const label = formatChartAxisLabel(tickValue);
        ctx.fillText(label, padLeft - 10, y + 4);
    }

    // Garis Grid Vertikal & Label Tanggal Sumbu X
    ctx.textAlign = "center";
    const stepX = points.length > 1 ? plotW / (points.length - 1) : 0;
    points.forEach((pt, idx) => {
        const x = padLeft + idx * stepX;
        ctx.beginPath();
        ctx.moveTo(x, padTop);
        ctx.lineTo(x, padTop + plotH);
        ctx.stroke();

        const labelEvery = Math.max(1, Math.ceil(points.length / 8));
        if ((points.length - 1 - idx) % labelEvery === 0) {
            ctx.fillText(pt.label_tanggal, x, h - 8);
        }
    });

    // Fungsi Helper Plot Garis + Titik
    function plotLine(key, color) {
        ctx.strokeStyle = color;
        ctx.lineWidth = 2.8;
        ctx.beginPath();
        points.forEach((pt, idx) => {
            const x = padLeft + idx * stepX;
            const y = padTop + plotH - (pt[key] / maxVal) * plotH;
            if (idx === 0) ctx.moveTo(x, y);
            else ctx.lineTo(x, y);
        });
        ctx.stroke();

        points.forEach((pt, idx) => {
            const x = padLeft + idx * stepX;
            const y = padTop + plotH - (pt[key] / maxVal) * plotH;
            ctx.fillStyle = color;
            ctx.beginPath();
            ctx.arc(x, y, 4.5, 0, Math.PI * 2);
            ctx.fill();
        });
    }

    plotLine("pemasukan", "#0ea5e9");
    plotLine("pengeluaran", "#f97316");
}

function formatChartAxisLabel(value) {
    if (value === 0) {
        return "0";
    }
    if (value >= 1000000) {
        return `${Number((value / 1000000).toFixed(2))}jt`;
    }
    return `${Number((value / 1000).toFixed(2))}rb`;
}

function initializeIncomeEntry() {
    setIncomeDateToDefault();
    setIncomeType("barang");
}

async function loadIncomeInventory() {
    const response = await fetch("/api/stok");
    if (!response.ok) {
        throw new Error("Daftar barang gagal dimuat. Muat ulang halaman dan coba lagi.");
    }

    const inventory = await response.json();
    if (!Array.isArray(inventory)) {
        throw new Error("Data barang tidak valid.");
    }
    incomeInventory = inventory;
    if (document.querySelectorAll(".income-product-row").length === 0) {
        addIncomeItemRow();
        return;
    }
    // Perbarui pilihan barang di baris yang sudah ada tanpa menghapus isian pengguna
    document.querySelectorAll(".income-product-select").forEach((select) => {
        const selected = select.value;
        populateIncomeProductSelect(select);
        const stillAvailable = [...select.options].some(
            (option) => option.value === selected && !option.disabled
        );
        select.value = stillAvailable ? selected : "";
    });
    updateIncomeTotals();
}

function populateIncomeProductSelect(select) {
    select.innerHTML = '<option value="">Pilih barang...</option>';
    incomeInventory.forEach((product) => {
        const option = new Option(
            `${product.nama_barang} (${product.stok} tersedia)`,
            String(product.id)
        );
        option.disabled = product.stok <= 0;
        select.add(option);
    });
}

function addIncomeItemRow() {
    const rows = document.getElementById("incomeProductRows");
    const row = document.createElement("div");
    row.className = "income-product-row";
    row.innerHTML = `
        <select class="income-product-select" aria-label="Pilih barang">
            <option value="">Pilih barang...</option>
        </select>
        <input class="income-product-quantity" type="number" min="1" step="1" value="1" aria-label="Jumlah barang">
        <div class="income-price-cell"><input class="income-unit-price" type="number" min="0" step="1000" value="0" aria-label="Harga satuan"></div>
        <span class="income-product-subtotal">Rp 0</span>
        <button class="income-remove-item" type="button" aria-label="Hapus barang">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 21a2 2 0 0 1-2-2V7h14v12a2 2 0 0 1-2 2zm13-17h-4l-1-1h-6L8 4H4v2h16z"/></svg>
        </button>`;

    populateIncomeProductSelect(row.querySelector(".income-product-select"));
    rows.appendChild(row);
    updateIncomeTotals();
}

function setIncomeType(type) {
    selectedIncomeType = type;
    if (type === "barang") {
        document.getElementById("incomeService").value = "";
        document.getElementById("incomeServiceFee").value = "0";
    }
    document.querySelectorAll(".income-type-option").forEach((option) => {
        const isSelected = option.dataset.incomeType === type;
        option.classList.toggle("is-selected", isSelected);
        option.setAttribute("aria-checked", String(isSelected));
    });

    document.getElementById("incomeProductsSection").hidden = type === "jasa";
    document.getElementById("incomeServicesSection").hidden = false;
    updateIncomeTotals();
}

function updateServiceFee() {
    const defaultFees = {
        "Servis ringan": 100000,
        "Tune up": 150000,
        "Ganti oli": 25000,
        "Ganti kampas rem": 35000,
        "Servis CVT": 125000
    };
    const service = document.getElementById("incomeService").value;
    document.getElementById("incomeServiceFee").value = defaultFees[service] || 0;
    if (service && selectedIncomeType === "barang") {
        setIncomeType("gabungan");
        return;
    }
    updateIncomeTotals();
}

function updateIncomeTotals() {
    let total = 0;
    document.querySelectorAll(".income-product-row").forEach((row) => {
        const selectedProduct = row.querySelector(".income-product-select").value;
        const quantity = Number(row.querySelector(".income-product-quantity").value) || 0;
        const price = Number(row.querySelector(".income-unit-price").value) || 0;
        const subtotal = selectedProduct ? quantity * price : 0;
        row.querySelector(".income-product-subtotal").textContent = formatIncomeRupiah(subtotal);
        if (selectedIncomeType !== "jasa") {
            total += subtotal;
        }
    });

    if (selectedIncomeType !== "barang" && document.getElementById("incomeService").value) {
        total += Number(document.getElementById("incomeServiceFee").value) || 0;
    }

    const received = Number(document.getElementById("incomeReceived").value) || 0;
    document.getElementById("incomeTotal").textContent = formatIncomeRupiah(total).replace("Rp ", "");
    const isShort = received < total;
    const changeCard = document.querySelector(".income-change-card");
    changeCard.querySelector("strong").textContent = isShort ? "Sisa Utang" : "Kembalian";
    changeCard.querySelector("small").textContent = isShort ? "(Sisa tagihan)" : "(Uang diterima - Total tagihan)";
    document.getElementById("incomeChange").textContent = isShort
        ? `Sisa ${formatIncomeRupiah(total - received)} akan dicatat sebagai utang pelanggan`
        : formatIncomeRupiah(received - total);
    changeCard.classList.toggle("is-short", isShort);
}

function formatIncomeRupiah(value) {
    return `Rp ${Math.max(0, Number(value) || 0).toLocaleString("id-ID")}`;
}

function escapeHtml(value) {
    return String(value).replace(/[&<>"']/g, (character) => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        "\"": "&quot;",
        "'": "&#39;"
    })[character]);
}

function renderReceiptPreview() {
    const form = document.getElementById("storeSettingsForm");
    const preview = document.getElementById("receiptPreview");
    if (!form || !preview) {
        return;
    }

    const name = form.elements.namedItem("nama_toko").value.trim() || "Nama Toko";
    const address = form.elements.namedItem("alamat").value.trim();
    const phone = form.elements.namedItem("telepon").value.trim();
    const closingMessage = form.elements.namedItem("pesan_penutup").value.trim();
    const paperWidth = form.elements.namedItem("lebar_kertas").value === "80mm" ? "80mm" : "58mm";
    const sampleItems = [
        { name: "Oli Mesin", quantity: 1, total: 75000 },
        { name: "Kampas Rem", quantity: 1, total: 45000 }
    ];
    const itemRows = sampleItems.map((item) =>
        `<div class="receipt-item"><span>${escapeHtml(item.name)} × ${escapeHtml(item.quantity)}</span><span>Rp ${escapeHtml(item.total.toLocaleString("id-ID"))}</span></div>`
    ).join("");

    preview.innerHTML = `
        <article class="receipt-paper" style="width: ${paperWidth}">
            <header class="receipt-store">
                <h3>${escapeHtml(name)}</h3>
                ${address ? `<p>${escapeHtml(address).replace(/\n/g, "<br>")}</p>` : ""}
                ${phone ? `<p>${escapeHtml(phone)}</p>` : ""}
            </header>
            <div class="receipt-rule"></div>
            <div class="receipt-meta"><span>${escapeHtml("Contoh Struk")}</span><span>${escapeHtml("18/12/2026")}</span></div>
            <div class="receipt-items">${itemRows}</div>
            <div class="receipt-rule"></div>
            <div class="receipt-total"><strong>${escapeHtml("TOTAL")}</strong><strong>${escapeHtml("Rp 120.000")}</strong></div>
            <p class="receipt-thanks">${escapeHtml(closingMessage || "Terima kasih atas kunjungan Anda")}</p>
        </article>`;
}

function setStoreSettingsFeedback(message, isSuccess = false) {
    const feedback = document.getElementById("storeSettingsFeedback");
    feedback.textContent = message;
    feedback.classList.toggle("is-success", isSuccess);
}

async function readStoreSettingsResponse(response) {
    const result = await response.json();
    if (!response.ok) {
        throw new Error(result.message || result.error || "Pengaturan toko gagal diproses.");
    }
    return result;
}

async function loadStoreSettings() {
    const form = document.getElementById("storeSettingsForm");
    setStoreSettingsFeedback("Memuat pengaturan...");
    try {
        const response = await fetch("/api/pengaturan", { cache: "no-store" });
        const result = await readStoreSettingsResponse(response);
        const settings = result.pengaturan || result.data || result.settings || result;
        form.elements.namedItem("nama_toko").value = settings.nama_toko || "";
        form.elements.namedItem("alamat").value = settings.alamat || "";
        form.elements.namedItem("telepon").value = settings.telepon || "";
        form.elements.namedItem("pesan_penutup").value = settings.pesan_penutup || "";
        form.elements.namedItem("lebar_kertas").value =
            settings.lebar_kertas === "80mm" ? "80mm" : "58mm";
        renderReceiptPreview();
        setStoreSettingsFeedback("");
    } catch (error) {
        setStoreSettingsFeedback(error.message || "Pengaturan toko gagal dimuat.");
    }
}

async function saveStoreSettings(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const submitButton = form.querySelector('button[type="submit"]');
    const payload = Object.fromEntries(new FormData(form).entries());
    submitButton.disabled = true;
    setStoreSettingsFeedback("");

    try {
        const response = await fetch("/api/pengaturan", {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        const result = await readStoreSettingsResponse(response);
        setStoreSettingsFeedback(result.message || "Pengaturan toko berhasil disimpan.", true);
    } catch (error) {
        setStoreSettingsFeedback(error.message || "Pengaturan toko gagal disimpan.");
    } finally {
        submitButton.disabled = false;
    }
}

function openReceiptPage(type, id) {
    if (type !== "penjualan" && type !== "cicilan") {
        alert("Jenis struk tidak valid.");
        return;
    }
    const receiptId = Number(id);
    if (!Number.isSafeInteger(receiptId) || receiptId <= 0) {
        alert("ID struk tidak valid.");
        return;
    }
    window.open(`/struk/${type}/${receiptId}`, "_blank", "noopener");
}

function setIncomeFeedback(message, isSuccess = false) {
    const feedback = document.getElementById("incomeFeedback");
    feedback.textContent = message;
    feedback.classList.toggle("is-success", isSuccess);
}

function setIncomeDateToDefault() {
    document.getElementById("incomeDate").value = getTodayIsoDate();
}

function getTodayIsoDate() {
    const today = new Date();
    const month = String(today.getMonth() + 1).padStart(2, "0");
    const day = String(today.getDate()).padStart(2, "0");
    return `${today.getFullYear()}-${month}-${day}`;
}

function formatIncomeDate(value) {
    const [year, month, day] = value.split("-").map(Number);
    return new Date(year, month - 1, day).toLocaleDateString("id-ID", {
        day: "2-digit",
        month: "short",
        year: "numeric"
    });
}

function initializeExpenseEntry() {
    setExpenseDateToDefault();
}

function setExpenseDateToDefault() {
    document.getElementById("expenseDate").value = getTodayIsoDate();
}

function updateExpenseOtherField() {
    const isOther = document.getElementById("expenseName").value === "Lainnya";
    const field = document.getElementById("expenseOtherField");
    const input = document.getElementById("expenseOtherName");
    field.classList.toggle("hidden", !isOther);
    input.required = isOther;
    if (!isOther) {
        input.value = "";
    }
}

function resetExpenseEntry() {
    const form = document.getElementById("expenseForm");
    form.reset();
    setExpenseDateToDefault();
    updateExpenseOtherField();
    setExpenseFeedback("");
}

function setExpenseFeedback(message, isSuccess = false) {
    const feedback = document.getElementById("expenseFeedback");
    feedback.textContent = message;
    feedback.classList.toggle("is-success", isSuccess);
}

async function loadDebtData() {
    setDebtFeedback("");
    try {
        const response = await fetch("/api/utang");
        const transactions = await response.json();
        if (!response.ok) {
            throw new Error(transactions.message || "Data utang pelanggan gagal dimuat.");
        }
        if (!Array.isArray(transactions)) {
            throw new Error("Format data utang pelanggan tidak valid.");
        }
        debtTransactions = transactions;
        debtCurrentPage = 1;
        renderDebtPage();
    } catch (error) {
        console.error("Gagal memuat utang pelanggan:", error);
        setDebtFeedback(error.message || "Terjadi kesalahan saat memuat utang pelanggan.");
    }
}

function renderDebtPage() {
    const query = document.getElementById("debtSearchInput").value.trim().toLocaleLowerCase("id-ID");
    const filtered = debtTransactions.filter((transaction) =>
        transaction.keterangan.toLocaleLowerCase("id-ID").includes(query)
    );
    const total = debtTransactions.reduce((sum, transaction) => sum + (Number(transaction.total) || 0), 0);
    const paid = debtTransactions.reduce((sum, transaction) => sum + (Number(transaction.dicicil) || 0), 0);
    const remaining = debtTransactions.reduce((sum, transaction) => sum + (Number(transaction.sisa) || 0), 0);

    document.getElementById("debtTotal").textContent = formatIncomeRupiah(total);
    document.getElementById("debtPaid").textContent = formatIncomeRupiah(paid);
    document.getElementById("debtRemaining").textContent = formatIncomeRupiah(remaining);

    const pageCount = Math.max(1, Math.ceil(filtered.length / debtPageSize));
    debtCurrentPage = Math.min(debtCurrentPage, pageCount);
    const start = (debtCurrentPage - 1) * debtPageSize;
    const visible = filtered.slice(start, start + debtPageSize);
    const tbody = document.getElementById("debtTableBody");

    if (visible.length === 0) {
        tbody.innerHTML = `<tr><td class="debt-empty" colspan="6">${query ? "Pelanggan tidak ditemukan." : "Belum ada data utang pelanggan."}</td></tr>`;
    } else {
        tbody.innerHTML = visible.map((transaction, index) => {
            const amount = Number(transaction.total) || 0;
            const amountPaid = Number(transaction.dicicil) || 0;
            const balance = Number(transaction.sisa) || 0;
            const statusButton = transaction.status_lunas
                ? '<button class="debt-paid-button" type="button" disabled>Lunas</button>'
                : `<button class="debt-pay-button" type="button" data-debt-action="pay" data-debt-id="${transaction.id}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 17.2V21h3.8L18 9.8 14.2 6 3 17.2ZM20.7 7.1a1 1 0 0 0 0-1.4l-2.4-2.4a1 1 0 0 0-1.4 0l-1.8 1.8 3.8 3.8z"/></svg>Bayar</button>`;
            const whatsappNumber = String(transaction.nomor_whatsapp || "").replace(/\D/g, "");
            const reminderButton = transaction.status_lunas
                ? ""
                : whatsappNumber
                    ? `<a class="debt-remind-button" href="https://wa.me/${whatsappNumber}?text=${encodeURIComponent(`Halo ${transaction.keterangan}, kami ingin mengingatkan bahwa sisa tagihan Anda di bengkel kami sebesar ${formatIncomeRupiah(balance)}. Silakan menghubungi kami untuk informasi pembayaran. Terima kasih.`)}" target="_blank" rel="noopener noreferrer">Tagih</a>`
                    : '<button class="debt-remind-button" type="button" disabled title="Nomor WhatsApp belum diisi">Tagih</button>';
            return `<tr>
                <td>${start + index + 1}</td>
                <td>${escapeHtml(transaction.keterangan)}</td>
                <td>${formatIncomeRupiah(amount)}</td>
                <td>${formatIncomeRupiah(amountPaid)}</td>
                <td class="debt-balance">${formatIncomeRupiah(balance)}</td>
                <td class="debt-actions">
                    <button class="debt-detail-button" type="button" data-debt-action="detail" data-debt-id="${transaction.id}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5c-5.5 0-9.6 5-10.5 6.2a1.2 1.2 0 0 0 0 1.6C2.4 14 6.5 19 12 19s9.6-5 10.5-6.2a1.2 1.2 0 0 0 0-1.6C21.6 10 17.5 5 12 5Zm0 11a4 4 0 1 1 0-8 4 4 0 0 1 0 8Zm0-2a2 2 0 1 0 0-4 2 2 0 0 0 0 4Z"/></svg>Detail</button>
                    ${reminderButton}
                    ${statusButton}
                    ${transaction.has_struk ? `<button class="btn-secondary" type="button" data-debt-receipt-id="${transaction.id}">Cetak Struk</button>` : ""}
                </td>
            </tr>`;
        }).join("");
    }

    const first = filtered.length ? start + 1 : 0;
    const last = Math.min(start + debtPageSize, filtered.length);
    document.getElementById("debtRangeLabel").textContent =
        `Menampilkan ${first} - ${last} dari ${filtered.length} data`;
    document.getElementById("debtCurrentPage").textContent = String(debtCurrentPage);
    document.getElementById("debtPrevious").disabled = debtCurrentPage <= 1;
    document.getElementById("debtNext").disabled = debtCurrentPage >= pageCount;
}

function changeDebtPage(direction) {
    debtCurrentPage += direction;
    renderDebtPage();
}

function setDebtFeedback(message, isError = true) {
    const feedback = document.getElementById("debtFeedback");
    feedback.textContent = message;
    feedback.classList.toggle("is-error", isError && Boolean(message));
}

function setDebtPaymentFeedback(message, isError = true) {
    const feedback = document.getElementById("debtPaymentFeedback");
    feedback.textContent = message;
    feedback.classList.toggle("is-error", isError && Boolean(message));
    feedback.classList.toggle("is-success", !isError && Boolean(message));
}

async function showDebtDetails(transaction) {
    document.getElementById("debtDetailName").textContent = transaction.keterangan;
    document.getElementById("debtDetailDate").textContent = transaction.tanggal;
    document.getElementById("debtDetailTotal").textContent = formatIncomeRupiah(transaction.total);
    document.getElementById("debtDetailPaid").textContent = formatIncomeRupiah(transaction.dicicil);
    document.getElementById("debtDetailRemaining").textContent = formatIncomeRupiah(transaction.sisa);
    const historyList = document.getElementById("debtDetailHistory");
    const historyFeedback = document.getElementById("debtDetailHistoryFeedback");
    historyList.innerHTML = "";
    historyFeedback.textContent = "Memuat riwayat cicilan...";
    document.getElementById("debtDetailModal").classList.remove("hidden");

    try {
        const response = await fetch(`/api/utang/${transaction.id}/riwayat`);
        const history = await response.json();
        if (!response.ok) {
            throw new Error(history.message || "Riwayat cicilan gagal dimuat.");
        }
        if (!Array.isArray(history)) {
            throw new Error("Format riwayat cicilan tidak valid.");
        }
        historyFeedback.textContent = "";
        if (history.length === 0) {
            const emptyItem = document.createElement("li");
            emptyItem.textContent = "Belum ada cicilan.";
            historyList.appendChild(emptyItem);
            return;
        }
        history.forEach((payment) => {
            const item = document.createElement("li");
            item.textContent = `${payment.tanggal} — ${formatIncomeRupiah(payment.jumlah)}`;
            const receiptButton = document.createElement("button");
            receiptButton.className = "btn-secondary";
            receiptButton.type = "button";
            receiptButton.dataset.installmentReceiptId = payment.id;
            receiptButton.textContent = "Cetak Struk";
            item.appendChild(document.createTextNode(" "));
            item.appendChild(receiptButton);
            historyList.appendChild(item);
        });
    } catch (error) {
        console.error("Gagal memuat riwayat cicilan:", error);
        historyFeedback.textContent = error.message || "Terjadi kesalahan saat memuat riwayat cicilan.";
        setDebtFeedback(historyFeedback.textContent);
    }
}

function closeDebtDetails() {
    document.getElementById("debtDetailModal").classList.add("hidden");
}

function showDebtPayment(transaction) {
    const amountInput = document.getElementById("debtPaymentAmount");
    const dateInput = document.getElementById("debtPaymentDate");
    const receiptButton = document.getElementById("printLatestDebtPayment");
    const today = new Date();
    const month = String(today.getMonth() + 1).padStart(2, "0");
    const day = String(today.getDate()).padStart(2, "0");
    const balance = Number(transaction.sisa) || 0;

    document.getElementById("debtPaymentTransactionId").value = transaction.id;
    document.getElementById("debtPaymentTitle").textContent = `Bayar Utang — ${transaction.keterangan}`;
    amountInput.max = String(balance);
    amountInput.value = String(balance);
    amountInput.closest(".form-group").classList.remove("hidden");
    dateInput.value = `${today.getFullYear()}-${month}-${day}`;
    dateInput.closest(".form-group").classList.remove("hidden");
    receiptButton.dataset.installmentReceiptId = "";
    receiptButton.classList.add("hidden");
    document.getElementById("submitDebtPayment").classList.remove("hidden");
    document.getElementById("cancelDebtPayment").textContent = "Batal";
    setDebtPaymentFeedback("");
    document.getElementById("debtPaymentModal").classList.remove("hidden");
    amountInput.focus();
}

function closeDebtPayment() {
    document.getElementById("debtPaymentModal").classList.add("hidden");
}

async function submitDebtPayment(event) {
    event.preventDefault();
    setDebtPaymentFeedback("");

    const transactionId = document.getElementById("debtPaymentTransactionId").value;
    const amountInput = document.getElementById("debtPaymentAmount");
    const amount = Number(amountInput.value);
    const maxAmount = Number(amountInput.max);
    const date = document.getElementById("debtPaymentDate").value;
    if (!Number.isInteger(amount) || amount <= 0 || amount > maxAmount) {
        setDebtPaymentFeedback("Jumlah cicilan harus lebih dari 0 dan tidak boleh melebihi sisa utang.");
        return;
    }
    if (!date) {
        setDebtPaymentFeedback("Tanggal pembayaran wajib diisi.");
        return;
    }

    const submitButton = document.getElementById("submitDebtPayment");
    submitButton.disabled = true;
    try {
        const response = await fetch(`/api/utang/${transactionId}/bayar`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ jumlah: amount, tanggal: formatIncomeDate(date) })
        });
        const result = await response.json();
        if (!response.ok) {
            throw new Error(result.message || "Cicilan gagal disimpan.");
        }
        const receiptButton = document.getElementById("printLatestDebtPayment");
        receiptButton.dataset.installmentReceiptId = String(result.data.id);
        receiptButton.classList.remove("hidden");
        amountInput.closest(".form-group").classList.add("hidden");
        document.getElementById("debtPaymentDate").closest(".form-group").classList.add("hidden");
        submitButton.classList.add("hidden");
        document.getElementById("cancelDebtPayment").textContent = "Tutup";
        setDebtPaymentFeedback("Cicilan berhasil disimpan.", false);
        await loadDebtData();
    } catch (error) {
        console.error("Gagal menyimpan cicilan utang:", error);
        setDebtPaymentFeedback(error.message || "Terjadi kesalahan saat menyimpan cicilan.");
    } finally {
        submitButton.disabled = false;
    }
}

async function handleDebtTableAction(event) {
    const receiptButton = event.target.closest("[data-debt-receipt-id]");
    if (receiptButton) {
        openReceiptPage("penjualan", receiptButton.dataset.debtReceiptId);
        return;
    }
    const button = event.target.closest("[data-debt-action]");
    if (!button) {
        return;
    }

    const transaction = debtTransactions.find((item) => String(item.id) === button.dataset.debtId);
    if (!transaction) {
        setDebtFeedback("Data utang tidak ditemukan. Muat ulang halaman dan coba lagi.");
        return;
    }
    if (button.dataset.debtAction === "detail") {
        await showDebtDetails(transaction);
        return;
    }
    if (button.dataset.debtAction !== "pay" || transaction.status_lunas || transaction.sisa <= 0) {
        return;
    }
    setDebtFeedback("");
    showDebtPayment(transaction);
}

async function submitExpenseEntry(event) {
    event.preventDefault();
    setExpenseFeedback("");

    const date = document.getElementById("expenseDate").value;
    const selectedName = document.getElementById("expenseName").value;
    const customName = document.getElementById("expenseOtherName").value.trim();
    const amount = Number(document.getElementById("expenseAmount").value);
    const name = selectedName === "Lainnya" ? customName : selectedName;

    if (!name) {
        setExpenseFeedback(selectedName === "Lainnya"
            ? "Masukkan nama pengeluaran lainnya."
            : "Pilih nama pengeluaran.");
        return;
    }
    if (!Number.isFinite(amount) || amount <= 0) {
        setExpenseFeedback("Jumlah uang harus lebih dari Rp 0.");
        document.getElementById("expenseAmount").focus();
        return;
    }

    const saveButton = document.querySelector(".expense-save-button");
    saveButton.disabled = true;
    saveButton.innerHTML = "Menyimpan...";
    let saved = false;
    try {
        const response = await fetch("/api/transaksi", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                tanggal: formatIncomeDate(date),
                tanggal_iso: date,
                jenis: "Pengeluaran",
                keterangan: name,
                jumlah: amount
            })
        });
        const result = await response.json();
        if (!response.ok) {
            throw new Error(result.message || "Pengeluaran gagal disimpan. Periksa data dan coba lagi.");
        }
        saved = true;
    } catch (error) {
        console.error("Gagal menyimpan pengeluaran:", error);
        setExpenseFeedback(error.message || "Terjadi kesalahan saat menyimpan pengeluaran.");
    } finally {
        saveButton.disabled = false;
        saveButton.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M17 3H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V7zM7 5h8v4H7zm5 14a3 3 0 1 1 0-6 3 3 0 0 1 0 6zm7-3h-2v-2h2z"/></svg>Simpan Pengeluaran';
    }

    if (!saved) {
        return;
    }

    resetExpenseEntry();
    setExpenseFeedback("Pengeluaran berhasil disimpan.", true);
    try {
        await loadDashboardData();
    } catch (error) {
        console.error("Pengeluaran tersimpan, tetapi ringkasan gagal diperbarui:", error);
        setExpenseFeedback("Pengeluaran tersimpan, tetapi ringkasan gagal diperbarui.");
    }
}

async function submitIncomeEntry(event) {
    event.preventDefault();
    setIncomeFeedback("");

    const customer = document.getElementById("incomeCustomer").value.trim();
    const date = document.getElementById("incomeDate").value;
    const whatsappInput = document.getElementById("incomeWhatsapp");
    const selectedProducts = Array.from(document.querySelectorAll(".income-product-row"))
        .map((row) => {
            const productId = row.querySelector(".income-product-select").value;
            const product = incomeInventory.find((item) => String(item.id) === productId);
            return product ? {
                product,
                quantity: Number(row.querySelector(".income-product-quantity").value) || 0,
                unitPrice: Number(row.querySelector(".income-unit-price").value) || 0
            } : null;
        })
        .filter((item) => item && item.quantity > 0);
    const transactionProducts = selectedIncomeType === "jasa" ? [] : selectedProducts;
    const service = document.getElementById("incomeService").value;
    const total = Number(document.getElementById("incomeTotal").textContent.replace(/\D/g, "")) || 0;
    const received = Number(document.getElementById("incomeReceived").value) || 0;

    if (!customer) {
        setIncomeFeedback("Masukkan nama pelanggan.");
        document.getElementById("incomeCustomer").focus();
        return;
    }
    if (selectedIncomeType !== "jasa" && transactionProducts.length === 0) {
        setIncomeFeedback("Pilih setidaknya satu barang untuk transaksi ini.");
        return;
    }
    if (selectedIncomeType !== "barang" && !service) {
        setIncomeFeedback("Pilih jenis jasa untuk transaksi ini.");
        return;
    }
    if (total <= 0) {
        setIncomeFeedback("Total tagihan harus lebih dari Rp 0.");
        return;
    }
    const details = transactionProducts.map(({ product, quantity }) => `${product.nama_barang} x${quantity}`);
    if (service) {
        details.push(`${service} (${formatIncomeRupiah(Number(document.getElementById("incomeServiceFee").value) || 0)})`);
    }
    const description = `${customer} — ${details.join(", ")}`;
    // Data jasa dikirim terpisah agar tersimpan dan tampil lengkap di struk
const jasaNama = selectedIncomeType === "barang" ? null : (service || null);
const jasaBiaya = jasaNama
    ? Math.max(0, Math.round(Number(document.getElementById("incomeServiceFee").value) || 0))
    : 0;
    const saveButton = document.querySelector(".income-save-button");
    saveButton.disabled = true;
    saveButton.textContent = "Menyimpan...";

    try {
        const response = await fetch("/api/transaksi", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                tanggal: formatIncomeDate(date),
                tanggal_iso: date,
                jenis: "Pemasukan",
                keterangan: description,
                nama_pelanggan: customer,
                nomor_whatsapp: whatsappInput ? whatsappInput.value.trim() : "",
                total_tagihan: total,
                jumlah: received,
                jasa_nama: jasaNama,
                jasa_biaya: jasaBiaya,
                    barang: transactionProducts.map(({ product, quantity, unitPrice }) => ({
                    id: product.id,
                    quantity,
                    harga: Math.max(0, Math.round(unitPrice))
                }))
            })
        });
        const result = await response.json();
        if (!response.ok) {
            throw new Error(result.message || "Pemasukan gagal disimpan. Periksa data dan coba lagi.");
        }

        transactionProducts.forEach(({ product, quantity }) => {
            product.stok -= quantity;
        });
        const debt = result.data && result.data.utang;
        const receipt = result.data && (result.data.pemasukan || result.data.utang);
        latestIncomeReceiptId = receipt ? Number(receipt.id) : null;
        document.getElementById("printLatestIncome").disabled = !latestIncomeReceiptId;
        resetIncomeEntry();
        setIncomeFeedback(
            debt
                ? `Pemasukan berhasil disimpan. Utang ${formatIncomeRupiah(debt.jumlah)} tercatat untuk ${customer}.`
                : "Pemasukan berhasil disimpan.",
            true
        );
        await loadDashboardData();
    } catch (error) {
        console.error("Gagal menyimpan pemasukan:", error);
        setIncomeFeedback(error.message || "Terjadi kesalahan saat menyimpan pemasukan.");
    } finally {
        saveButton.disabled = false;
        saveButton.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M17 3H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V7zM7 5h8v4H7zm5 14a3 3 0 1 1 0-6 3 3 0 0 1 0 6zm7-3h-2v-2h2z"/></svg>Simpan Pemasukan';
    }
}

function resetIncomeEntry() {
    document.getElementById("incomeForm").reset();
    setIncomeDateToDefault();
    document.getElementById("incomeProductRows").innerHTML = "";
    if (incomeInventory.length > 0) {
        addIncomeItemRow();
    }
    setIncomeType("barang");
    setIncomeFeedback("");
}

function cancelIncomeEntry() {
    resetIncomeEntry();
    switchPage("dashboard");
}

function setReminderFeedback(message, isSuccess = false) {
    const feedback = document.getElementById("reminderFeedback");
    feedback.textContent = message;
    feedback.classList.toggle("is-success", isSuccess);
}

function setReminderListFeedback(message, isError = true) {
    const feedback = document.getElementById("reminderListFeedback");
    feedback.textContent = message;
    feedback.classList.toggle("is-success", !isError && Boolean(message));
}

function resetReminderForm() {
    const form = document.getElementById("reminderForm");
    form.reset();
    editingReminderId = null;
    document.getElementById("reminderFormTitle").textContent = "Tambah Pengingat";
    document.getElementById("saveReminderButton").textContent = "Tambah Pengingat";
    document.getElementById("cancelReminderEdit").classList.add("hidden");
    setReminderFeedback("");
}

async function loadCustomerReminders() {
    setReminderListFeedback("");
    try {
        const response = await fetch("/api/pengingat", { cache: "no-store" });
        const reminders = await response.json();
        if (!response.ok) {
            throw new Error(reminders.message || "Daftar pengingat gagal dimuat.");
        }
        if (!Array.isArray(reminders)) {
            throw new Error("Format daftar pengingat tidak valid.");
        }
        customerReminders = reminders;
        renderReminderList();
    } catch (error) {
        console.error("Gagal memuat pengingat pelanggan:", error);
        setReminderListFeedback(error.message || "Daftar pengingat gagal dimuat.");
    }
}

function reminderDateToday() {
    const today = new Date();
    return [
        today.getFullYear(),
        String(today.getMonth() + 1).padStart(2, "0"),
        String(today.getDate()).padStart(2, "0")
    ].join("-");
}

function formatReminderDate(value) {
    const parts = String(value).split("-").map(Number);
    if (parts.length !== 3 || parts.some((part) => !Number.isInteger(part))) {
        return String(value);
    }
    return new Date(parts[0], parts[1] - 1, parts[2]).toLocaleDateString("id-ID", {
        day: "numeric",
        month: "long",
        year: "numeric"
    });
}

function reminderPurposeMessage(reminder) {
    const detail = String(reminder.detail || "").trim();
    const purposes = {
        servis: "servis berkala",
        ganti_oli: "penggantian oli",
        ganti_kampas_rem: "pemeriksaan atau penggantian kampas rem",
        tune_up: "tune up",
        lainnya: detail || "kunjungan ke bengkel"
    };
    const purpose = purposes[reminder.tujuan] || "kunjungan ke bengkel";
    const purposeDetail = detail && reminder.tujuan !== "lainnya"
        ? ` (${detail})`
        : "";
    return `Halo ${reminder.nama_pelanggan}, kami ingin mengingatkan jadwal ${purpose}${purposeDetail} Anda yang diperkirakan pada ${formatReminderDate(reminder.tanggal_estimasi)}. Silakan hubungi kami untuk mengatur kunjungan. Terima kasih.`;
}

function renderReminderList(searchQuery) {
    const query = String(
        searchQuery === undefined
            ? document.getElementById("globalSearchInput").value
            : searchQuery
    ).trim().toLocaleLowerCase("id-ID");
    const rows = document.getElementById("reminderRows");
    const purposeLabels = {
        servis: "Servis berkala",
        ganti_oli: "Ganti oli",
        ganti_kampas_rem: "Ganti kampas rem",
        tune_up: "Tune up",
        lainnya: "Lainnya"
    };
    const reminders = customerReminders.filter((reminder) =>
        [
            reminder.nama_pelanggan,
            reminder.nomor_whatsapp,
            reminder.tujuan,
            reminder.detail
        ].join(" ").toLocaleLowerCase("id-ID").includes(query)
    );

    if (!reminders.length) {
        rows.innerHTML = `<tr><td colspan="4" class="debt-empty">${query ? "Pengingat tidak ditemukan." : "Belum ada pelanggan di daftar pengingat."}</td></tr>`;
        return;
    }

    const today = reminderDateToday();
    rows.innerHTML = reminders.map((reminder) => {
        const isComplete = reminder.status === "Selesai";
        const isOverdue = !isComplete && reminder.tanggal_estimasi < today;
        const isToday = !isComplete && reminder.tanggal_estimasi === today;
        const status = isComplete
            ? "Selesai"
            : isOverdue
                ? "Lewat jadwal"
                : isToday
                    ? "Hari ini"
                    : "Terjadwal";
        const statusClass = isComplete
            ? "is-complete"
            : isOverdue
                ? "is-overdue"
                : "";
        const whatsappNumber = String(reminder.nomor_whatsapp || "").replace(/\D/g, "");
        const whatsappLink = `https://wa.me/${whatsappNumber}?text=${encodeURIComponent(reminderPurposeMessage(reminder))}`;
        const completeButton = isComplete
            ? ""
            : `<button class="reminder-complete-action" type="button" data-reminder-action="complete" data-reminder-id="${Number(reminder.id)}">Tandai selesai</button>`;

        return `<tr>
            <td>
                <span class="reminder-customer-name">${escapeHtml(reminder.nama_pelanggan)}</span>
                <span class="reminder-customer-phone">${escapeHtml(reminder.nomor_whatsapp)}</span>
            </td>
            <td>
                ${escapeHtml(formatReminderDate(reminder.tanggal_estimasi))}
                <span class="reminder-status ${statusClass}">${status}</span>
            </td>
            <td>
                ${escapeHtml(purposeLabels[reminder.tujuan] || "Lainnya")}
                ${reminder.detail ? `<div class="reminder-detail">${escapeHtml(reminder.detail)}</div>` : ""}
            </td>
            <td class="reminder-actions">
                ${isComplete ? "" : `<a class="reminder-whatsapp-action" href="${whatsappLink}" target="_blank" rel="noopener noreferrer">Kirim WhatsApp</a>`}
                <button class="reminder-edit-action" type="button" data-reminder-action="edit" data-reminder-id="${Number(reminder.id)}">Ubah</button>
                ${completeButton}
                <button class="reminder-delete-action" type="button" data-reminder-action="delete" data-reminder-id="${Number(reminder.id)}">Hapus</button>
            </td>
        </tr>`;
    }).join("");
}

async function saveCustomerReminder(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const submitButton = document.getElementById("saveReminderButton");
    const payload = Object.fromEntries(new FormData(form).entries());
    const isEditing = editingReminderId !== null;
    const url = isEditing
        ? `/api/pengingat/${editingReminderId}`
        : "/api/pengingat";
    submitButton.disabled = true;
    setReminderFeedback("");

    try {
        const response = await fetch(url, {
            method: isEditing ? "PUT" : "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        const result = await response.json();
        if (!response.ok) {
            throw new Error(result.message || "Pengingat gagal disimpan.");
        }
        resetReminderForm();
        setReminderFeedback(
            isEditing ? "Pengingat berhasil diperbarui." : "Pengingat berhasil ditambahkan.",
            true
        );
        await loadCustomerReminders();
    } catch (error) {
        setReminderFeedback(error.message || "Pengingat gagal disimpan.");
    } finally {
        submitButton.disabled = false;
    }
}

async function handleReminderAction(event) {
    const button = event.target.closest("[data-reminder-action]");
    if (!button) {
        return;
    }
    const reminderId = Number(button.dataset.reminderId);
    const reminder = customerReminders.find((item) => Number(item.id) === reminderId);
    if (!reminder) {
        return;
    }

    const action = button.dataset.reminderAction;
    if (action === "edit") {
        editingReminderId = reminderId;
        document.getElementById("reminderCustomer").value = reminder.nama_pelanggan;
        document.getElementById("reminderWhatsapp").value = reminder.nomor_whatsapp;
        document.getElementById("reminderDate").value = reminder.tanggal_estimasi;
        document.getElementById("reminderPurpose").value = reminder.tujuan;
        document.getElementById("reminderDetail").value = reminder.detail || "";
        document.getElementById("reminderFormTitle").textContent = "Ubah Pengingat";
        document.getElementById("saveReminderButton").textContent = "Simpan Perubahan";
        document.getElementById("cancelReminderEdit").classList.remove("hidden");
        document.getElementById("reminderForm").scrollIntoView({
            behavior: "smooth",
            block: "start"
        });
        return;
    }

    if (action === "delete" &&
        !confirm(`Hapus pengingat untuk ${reminder.nama_pelanggan}?`)) {
        return;
    }

    button.disabled = true;
    setReminderListFeedback("");
    try {
        const response = action === "complete"
            ? await fetch(`/api/pengingat/${reminderId}/selesai`, { method: "POST" })
            : await fetch(`/api/pengingat/${reminderId}`, { method: "DELETE" });
        const result = await response.json();
        if (!response.ok) {
            throw new Error(result.message || "Pengingat gagal diperbarui.");
        }
        await loadCustomerReminders();
    } catch (error) {
        button.disabled = false;
        setReminderListFeedback(error.message || "Pengingat gagal diperbarui.");
    }
}

async function switchPage(page, options = {}) {
    const activeNavPage = page === "belanja" ? "stock" : page;
    document.querySelectorAll(".nav-item").forEach((item) => {
        item.classList.toggle("active", item.dataset.page === activeNavPage);
    });
    const dash = document.getElementById("page-dashboard");
    const sub = document.getElementById("page-sub");
    const income = document.getElementById("page-pemasukan");
    const expense = document.getElementById("page-pengeluaran");
    const debt = document.getElementById("page-utang");
    const settings = document.getElementById("page-pengaturan");
    const reminders = document.getElementById("page-pengingat");
    const title = document.getElementById("subPageTitle");
    const content = document.getElementById("subPageContent");
    const subPageAction = sub.querySelector(".sub-page-header .btn-primary");
    const globalSearch = document.getElementById("globalSearchInput");
    const isInventoryPage = page === "stock" || page === "belanja";
    subPageAction.hidden = isInventoryPage;
    sub.classList.toggle("stock-page", isInventoryPage);
    sub.classList.toggle("belanja-page", page === "belanja");
    content.classList.toggle("panel-card", !isInventoryPage);
    content.classList.toggle("sub-page-panel", !isInventoryPage);
    content.style.display = isInventoryPage ? "contents" : "";
    globalSearch.placeholder = page === "utang"
        ? "Cari pelanggan..."
        : page === "pengingat"
            ? "Cari pengingat pelanggan..."
            : "Cari transaksi, pelanggan, atau barang...";
    globalSearch.setAttribute("aria-label", page === "utang"
        ? "Cari pelanggan"
        : page === "pengingat"
            ? "Cari pengingat pelanggan"
            : "Cari transaksi, pelanggan, atau barang");
    document.body.classList.toggle("income-mode", page === "pemasukan");
    document.body.classList.toggle("expense-mode", page === "pengeluaran");
    document.body.classList.toggle("debt-mode", page === "utang");
    document.body.classList.toggle("reminder-mode", page === "pengingat");
    document.body.classList.toggle("stock-mode", page === "stock");
    document.body.classList.toggle("belanja-mode", page === "belanja");
    document.body.classList.toggle("transaksi-mode", page === "transaksi");
    document.body.classList.toggle("settings-mode", page === "pengaturan");
    if (page !== "stock" && page !== "belanja") {
        globalSearch.value = options.search || "";
    }

    if (page === "dashboard") {
        dash.classList.remove("hidden");
        sub.classList.add("hidden");
        income.classList.add("hidden");
        expense.classList.add("hidden");
        debt.classList.add("hidden");
        settings.classList.add("hidden");
        reminders.classList.add("hidden");
        loadDashboardData(document.getElementById("periodeSelect").value, "");
        loadFinancialSummary(
            document.getElementById("financialPeriod").value,
            document.getElementById("financialStartDate").value,
            document.getElementById("financialEndDate").value
        );
        return;
    }

    dash.classList.add("hidden");
    income.classList.add("hidden");
    expense.classList.add("hidden");
    debt.classList.add("hidden");
    settings.classList.add("hidden");
    reminders.classList.add("hidden");

    if (page === "pengaturan") {
        sub.classList.add("hidden");
        settings.classList.remove("hidden");
        await loadStoreSettings();
        return;
    }

    if (page === "pengingat") {
        sub.classList.add("hidden");
        reminders.classList.remove("hidden");
        await loadCustomerReminders();
        return;
    }

    if (page === "pemasukan") {
        sub.classList.add("hidden");
        income.classList.remove("hidden");
        try {
            // Selalu muat ulang stok agar barang baru dan jumlah tersedia selalu terbaru
            await loadIncomeInventory();
        } catch (error) {
            setIncomeFeedback(error.message);
        }
        return;
    }

    if (page === "pengeluaran") {
        sub.classList.add("hidden");
        expense.classList.remove("hidden");
        return;
    }

    if (page === "utang") {
        sub.classList.add("hidden");
        debt.classList.remove("hidden");
        document.getElementById("debtSearchInput").value = "";
        document.getElementById("globalSearchInput").value = "";
        loadDebtData();
        return;
    }

    sub.classList.remove("hidden");

    if (page === "pemasukan" || page === "pengeluaran" || page === "utang" || page === "transaksi") {
        const mapJenis = { pemasukan: "Pemasukan", pengeluaran: "Pengeluaran", utang: "Utang" };
        const jenis = mapJenis[page];
        title.textContent = page === "transaksi"
            ? "Semua Transaksi"
            : `Daftar ${jenis === "Utang" ? "Utang Pelanggan" : jenis}`;
        const res = await fetch(jenis ? `/api/transaksi?jenis=${jenis}` : "/api/transaksi");
        const rows = await res.json();

        const isAllTransactions = page === "transaksi";
        let html = `<table class="trx-table"><thead><tr><th>Tanggal</th><th>Keterangan</th><th>Status</th><th class="text-right">Jumlah</th><th>Aksi</th></tr></thead><tbody>`;
        rows.forEach((r) => {
            const statusText = r.status_lunas ? "✅ Lunas" : "⏳ Belum Lunas";
            const receiptButton = r.id_pembayaran
                ? `<button class="btn-secondary" type="button" data-receipt-type="cicilan" data-receipt-id="${Number(r.id_pembayaran)}">Cetak Struk</button>`
                : r.has_struk && (r.jenis === "Pemasukan" || r.jenis === "Utang")
                    ? `<button class="btn-secondary" type="button" data-receipt-type="penjualan" data-receipt-id="${Number(r.id)}">Cetak Struk</button>`
                    : "";
            const deleteButton = isAllTransactions
                ? `<td>${receiptButton}<button class="btn-secondary" type="button" data-delete-transaction="${Number(r.id)}">Hapus</button></td>`
                : `<td>${receiptButton || "-"}</td>`;
            html += `<tr><td>${escapeHtml(r.tanggal)}</td><td>${escapeHtml(r.keterangan)}</td><td>${statusText}</td><td class="text-right"><strong>${r.jumlah_formatted}</strong></td>${deleteButton}</tr>`;
        });
        html += `</tbody></table>`;
        content.innerHTML = html;
        if (isAllTransactions && options.search) {
            filterAllTransactions(options.search);
        }
    } else if (page === "stock") {
        title.textContent = "Stock & Daftar Belanja";
        await renderStockPage();
    } else if (page === "belanja") {
        title.textContent = "Daftar Belanja";
        await renderBelanjaPage();
    }
}

function filterAllTransactions(query) {
    const search = String(query || "").trim().toLocaleLowerCase("id-ID");
    const tbody = document.querySelector("#subPageContent .trx-table tbody");
    if (!tbody) {
        return;
    }
    let visible = 0;
    tbody.querySelectorAll("tr:not([data-empty-row])").forEach((row) => {
        const matches = row.textContent.toLocaleLowerCase("id-ID").includes(search);
        row.style.display = matches ? "" : "none";
        if (matches) {
            visible += 1;
        }
    });
    let emptyRow = tbody.querySelector("tr[data-empty-row]");
    if (!visible) {
        if (!emptyRow) {
            emptyRow = document.createElement("tr");
            emptyRow.setAttribute("data-empty-row", "");
            emptyRow.innerHTML = '<td colspan="5" style="text-align:center;padding:18px;">Transaksi tidak ditemukan.</td>';
            tbody.appendChild(emptyRow);
        }
        emptyRow.style.display = "";
    } else if (emptyRow) {
        emptyRow.style.display = "none";
    }
}

async function handleAllTransactionsAction(event) {
    const receiptButton = event.target.closest("[data-receipt-type]");
    if (receiptButton) {
        openReceiptPage(
            receiptButton.dataset.receiptType,
            receiptButton.dataset.receiptId
        );
        return;
    }

    const button = event.target.closest("[data-delete-transaction]");
    if (!button) {
        return;
    }

    const transactionId = button.dataset.deleteTransaction;
    if (!confirm("Hapus transaksi ini? Tindakan ini tidak dapat dibatalkan.")) {
        return;
    }

    button.disabled = true;
    try {
        const response = await fetch(`/api/transaksi/${transactionId}`, { method: "DELETE" });
        const result = await response.json();
        if (!response.ok) {
            throw new Error(result.message || "Transaksi gagal dihapus.");
        }
        await switchPage("transaksi");
    } catch (error) {
        button.disabled = false;
        alert(error.message || "Transaksi gagal dihapus.");
    }
}

async function renderStockPage() {
    const content = document.getElementById("subPageContent");
    const previousSearch = document.getElementById("stockTableSearch");
    const search = previousSearch ? previousSearch.value : "";
    content.innerHTML = `
        <section class="stock-hero">
            <div class="stock-hero-copy">
                <h1>Stock &amp;<br><span>Daftar Belanja</span></h1>
                <p>Kelola stok barang bengkel dan pantau kebutuhan belanja dengan mudah.</p>
                <i></i>
            </div>
        </section>

        <div class="stock-action-grid">
            <button type="button" class="stock-action stock-action-blue" data-stock-action="create"><b>＋</b><span>Tambah Barang</span></button>
            <button type="button" class="stock-action stock-action-red" data-stock-action="delete"><b>▱</b><span>Hapus Barang</span></button>
            <button type="button" class="stock-action stock-action-green" data-stock-action="add"><b>▰</b><span>Tambah Stock</span></button>
            <button type="button" class="stock-action stock-action-purple" data-open-belanja><b>▱</b><span>Daftar Belanja</span></button>
        </div>

        <div class="stock-summary-grid">
            <article class="stock-summary stock-summary-blue">
                <div class="stock-summary-icon">▰</div>
                <div><span>Total Barang</span><strong id="stockTotalItems"></strong></div>
            </article>
            <article class="stock-summary stock-summary-orange">
                <div class="stock-summary-icon stock-chart-icon">⌁</div>
                <div><span>Stok Terjual</span><strong id="stockSoldCount">0 pcs</strong></div>
            </article>
            <article class="stock-summary stock-summary-green">
                <div class="stock-summary-icon">▰</div>
                <div><span>Sisa Stok</span><strong id="stockRemaining"></strong></div>
            </article>
            <article class="stock-summary stock-summary-purple" data-open-belanja>
                <div class="stock-summary-icon">▱</div>
                <div><span>Item Belanja</span><strong id="stockShoppingCount"></strong></div>
                <i>›</i>
            </article>
        </div>

        <p class="inventory-feedback" id="inventoryFeedback" role="status" aria-live="polite"></p>
        <div class="stock-content-grid">
            <section class="stock-list-panel">
                <div class="stock-panel-heading">
                    <h2><span class="panel-box-icon">▰</span>Daftar Stock Barang</h2>
                    <label class="stock-inline-search"><span>⌕</span><input id="stockTableSearch" type="search" placeholder="Cari barang..."></label>
                </div>
                <div class="stock-table-scroll">
                    <table class="stock-table">
                        <thead><tr><th>No</th><th>Nama Barang</th><th>Stok Tersedia</th><th>Stok Terjual</th><th>Aksi</th></tr></thead>
                        <tbody id="stockTableBody"></tbody>
                    </table>
                </div>
                <footer class="stock-pagination"><span id="stockRangeLabel"></span></footer>
            </section>

            <section class="belanja-preview-panel">
                <div class="stock-panel-heading">
                    <h2><span class="panel-cart-icon">▱</span>Daftar Belanja</h2>
                    <button type="button" class="belanja-see-all" data-open-belanja>Lihat Semua <b>→</b></button>
                </div>
                <div id="belanjaPreviewList"></div>
                <button type="button" class="buy-product-button" data-belanja-action="buy-all"><span>▰</span>Beli Barang</button>
                <div class="belanja-tip"><span>💡</span><p>Daftar belanja membantu Anda<br>mencatat barang yang perlu dibeli.</p></div>
            </section>
        </div>`;

    content.onclick = handleInventoryClick;
    content.onchange = handleBelanjaCheckboxChange;
    content.querySelector("#stockTableSearch").addEventListener("input", filterStockTable);
    try {
        const [stocks, purchases] = await Promise.all([
            requestInventoryApi("/api/stok"),
            requestInventoryApi("/api/belanja")
        ]);
        if (!Array.isArray(stocks) || !Array.isArray(purchases)) {
            throw new Error("Format data stok atau belanja tidak valid.");
        }
        stockItems = stocks;
        shoppingItems = purchases;
        document.getElementById("stockTotalItems").textContent = String(stockItems.length);
        document.getElementById("stockSoldCount").textContent =
            `${stockItems.reduce((sum, item) => sum + (Number(item.stok_terjual) || 0), 0)} pcs`;
        document.getElementById("stockRemaining").textContent =
    `${stockItems.reduce((sum, item) => sum + (Number(item.stok) || 0), 0)} pcs`;
        
const uncheckedShoppingItems = shoppingItems.filter(
    (item) => item.status !== "Sudah Dibeli"
);
document.getElementById("stockShoppingCount").textContent =
    `${uncheckedShoppingItems.length} Item`;
        document.getElementById("stockTableSearch").value = search;
        filterStockTable({ target: document.getElementById("stockTableSearch") });
    } catch (error) {
        setInventoryFeedback(error.message || "Data stok gagal dimuat.");
    }
}

function filterStockTable(event) {
    const search = event.target.value.trim().toLocaleLowerCase("id-ID");
    const filtered = stockItems.filter((item) =>
        `${item.kode_barang} ${item.nama_barang} ${item.kategori}`.toLocaleLowerCase("id-ID").includes(search)
    );
    const tbody = document.getElementById("stockTableBody");
    tbody.innerHTML = filtered.length
        ? filtered.map((item, index) => `
            <tr data-stock-row>
                <td>${index + 1}</td>
                <td>${escapeHtml(item.nama_barang)}</td>
                <td>${Number(item.stok) || 0}</td>
                <td>${Number(item.stok_terjual) || 0}</td>
                <td>
                    ${Number(item.stok) <= Number(item.stok_minimum) ? (hasPendingShoppingItem(item.nama_barang)
                        ? `<button class="stock-add-to-shopping is-listed" type="button" disabled>Sudah di daftar</button>`
                        : `<button class="stock-add-to-shopping" type="button" data-stock-action="add-to-shopping" data-stock-id="${item.id}">Masukkan ke Belanja</button>`) : ""}
                    <button class="stock-edit" type="button" data-stock-action="edit" data-stock-id="${item.id}" aria-label="Edit barang">✎</button>
                    <button class="stock-delete" type="button" data-stock-action="delete-row" data-stock-id="${item.id}" aria-label="Hapus barang">▱</button>
                </td>
            </tr>`).join("")
        : `<tr><td colspan="5">${search ? "Barang tidak ditemukan." : "Belum ada data stok."}</td></tr>`;
    document.getElementById("stockRangeLabel").textContent =
        `Menampilkan ${filtered.length ? 1 : 0} - ${filtered.length} dari ${filtered.length} data`;
    const matchingPurchases = shoppingItems.filter((item) =>
        `${item.nama_barang} ${item.satuan}`.toLocaleLowerCase("id-ID").includes(search)
    );
    const urutBelanja = [...matchingPurchases].sort((a, b) =>
        (a.status === "Sudah Dibeli") - (b.status === "Sudah Dibeli")
    );
    renderShoppingRows(document.getElementById("belanjaPreviewList"), urutBelanja, true);
}

function hasPendingShoppingItem(name) {
    const normalizedName = String(name).trim().toLocaleLowerCase("id-ID");
    return shoppingItems.some((item) =>
        item.status === "Perlu Dibeli" &&
        String(item.nama_barang).trim().toLocaleLowerCase("id-ID") === normalizedName
    );
}

async function renderBelanjaPage() {
    const content = document.getElementById("subPageContent");
    const previousSearch = document.getElementById("belanjaTableSearch");
    const search = previousSearch ? previousSearch.value : "";
    content.innerHTML = `
        <section class="stock-hero">
            <div class="stock-hero-copy">
                <h1>Stock &amp;<br><span>Daftar Belanja</span></h1>
                <p>Kelola stok barang bengkel dan pantau kebutuhan belanja dengan mudah.</p>
                <i></i>
            </div>
        </section>
        <section class="belanja-full-panel">
            <div class="stock-panel-heading">
                <h2><span class="panel-cart-icon">▱</span>Daftar Belanja</h2>
                <div class="belanja-heading-actions">
                    <label class="stock-inline-search"><span>⌕</span><input id="belanjaTableSearch" type="search" placeholder="Cari barang..."></label>
                    <button class="belanja-add-item" type="button" data-belanja-action="add-item">＋ Tambah Item</button>
                </div>
            </div>
            <p class="inventory-feedback" id="inventoryFeedback" role="status" aria-live="polite"></p>
            <div class="belanja-full-list" id="belanjaFullList"></div>
        </section>`;
    content.onclick = handleInventoryClick;
    content.onchange = handleBelanjaCheckboxChange;
    content.querySelector("#belanjaTableSearch").addEventListener("input", filterBelanjaTable);
    document.getElementById("belanjaTableSearch").value = search;
    try {
        const [purchases, stocks] = await Promise.all([
            requestInventoryApi("/api/belanja"),
            requestInventoryApi("/api/stok")
        ]);
        if (!Array.isArray(purchases) || !Array.isArray(stocks)) {
            throw new Error("Format data stok atau belanja tidak valid.");
        }
        shoppingItems = purchases;
        stockItems = stocks;
        renderShoppingRows(document.getElementById("belanjaFullList"), shoppingItems, false);
        filterBelanjaTable({ target: document.getElementById("belanjaTableSearch") });
    } catch (error) {
        setInventoryFeedback(error.message || "Data belanja gagal dimuat.");
    }
}

function filterBelanjaTable(event) {
    const search = event.target.value.trim().toLocaleLowerCase("id-ID");
    const rows = document.querySelectorAll(".belanja-full-list .belanja-preview-row[data-belanja-row]");
    rows.forEach((row) => {
        const matches = row.textContent.toLocaleLowerCase("id-ID").includes(search);
        row.style.display = matches ? "grid" : "none";
    });
    const emptyRow = document.querySelector(".belanja-full-list .inventory-empty");
    if (emptyRow) {
        emptyRow.style.display = shoppingItems.some((item) =>
            `${item.nama_barang} ${item.satuan}`.toLocaleLowerCase("id-ID").includes(search)
        ) ? "none" : "";
    }
}

function renderShoppingRows(container, items, preview) {
    if (!container) {
        return;
    }
    container.innerHTML = items.length
        ? items.map((item) => {
            const purchased = item.status === "Sudah Dibeli";
            return `<div class="belanja-preview-row" data-belanja-row>
                <label><input type="checkbox" data-belanja-checkbox data-belanja-id="${item.id}"${purchased ? " checked disabled" : ""}><span>${purchased ? "✓" : ""}</span></label>
                <strong>${escapeHtml(item.nama_barang)}</strong>
                <b>${Number(item.jumlah_beli) || 0} ${escapeHtml(item.satuan)}</b>
                ${preview ? "" : `<em>${formatIncomeRupiah(item.estimasi_harga)}</em>`}
                ${purchased && !preview ? `<button type="button" class="belanja-undo" data-belanja-action="undo" data-belanja-id="${item.id}" aria-label="Batalkan pembelian ${escapeHtml(item.nama_barang)}">Batalkan</button>` : ""}
                ${purchased ? "" : `<button type="button" class="belanja-delete" data-belanja-action="delete" data-belanja-id="${item.id}" aria-label="Hapus ${escapeHtml(item.nama_barang)}">▱</button>`}
            </div>`;
        }).join("")
        : `<p class="inventory-empty">Belum ada item belanja.</p>`;
}

async function requestInventoryApi(url, options = {}) {
    const response = await fetch(url, options);
    const result = await response.json();
    if (!response.ok) {
        throw new Error(result.message || "Permintaan gagal diproses.");
    }
    return result;
}

function setInventoryFeedback(message) {
    const feedback = document.getElementById("inventoryFeedback");
    if (feedback) {
        feedback.textContent = message;
    }
}

function setStockModalFeedback(message) {
    document.getElementById("stockModalFeedback").textContent = message;
}

function openStockModal(mode, item = null) {
    stockModalMode = mode;
    stockModalItem = item;
    const title = document.getElementById("stockModalTitle");
    const fields = document.getElementById("stockModalFields");
    const submitButton = document.getElementById("submitStockModal");
    const titles = {
        create: "Tambah Barang",
        edit: "Edit Barang",
        add: "Tambah Stock",
        belanja: "Tambah Item Belanja",
        beli: "Konfirmasi Pembelian",
        delete: "Hapus Barang"
    };
    title.textContent = titles[mode];
    submitButton.textContent = mode === "delete"
        ? "Hapus"
        : mode === "beli" ? "Konfirmasi Pembelian" : "Simpan";
    setStockModalFeedback("");

    if (mode === "create" || mode === "edit") {
        const definitions = [
            { key: "kode_barang", label: "Kode Barang", type: "text" },
            { key: "nama_barang", label: "Nama Barang", type: "text" },
            { key: "kategori", label: "Kategori", type: "text" },
            { key: "stok", label: "Stok", type: "number", min: 0 },
            { key: "stok_minimum", label: "Stok Minimum", type: "number", min: 0 },
            { key: "harga_beli", label: "Harga Beli", type: "number", min: 0 },
            { key: "harga_jual", label: "Harga Jual", type: "number", min: 0 }
        ];
        fields.innerHTML = definitions.map((field) => {
            const value = item ? item[field.key] : (field.type === "number" ? 0 : "");
            const minimum = field.type === "number" ? ` min="${field.min}" step="1"` : "";
            return `<div class="form-group">
                <label for="stockField_${field.key}">${field.label}</label>
                <input id="stockField_${field.key}" type="${field.type}" value="${escapeHtml(String(value))}"${minimum} required>
            </div>`;
        }).join("");
    } else if (mode === "add") {
        fields.innerHTML = `
            <div class="form-group">
                <label for="stockField_item_id">Barang</label>
                <select id="stockField_item_id" required>
                    <option value="" selected disabled>Pilih barang...</option>
                    ${stockItems.map((stock) => `<option value="${stock.id}">${escapeHtml(stock.kode_barang)} — ${escapeHtml(stock.nama_barang)} (stok ${Number(stock.stok) || 0})</option>`).join("")}
                </select>
            </div>
            <div class="form-group">
                <label for="stockField_jumlah">Jumlah Ditambahkan</label>
                <input id="stockField_jumlah" type="number" min="1" step="1" required>
            </div>`;
    } else if (mode === "belanja") {
        const definitions = [
            { key: "nama_barang", label: "Nama Barang", type: "text" },
            { key: "jumlah_beli", label: "Jumlah Beli", type: "number", min: 1 },
            { key: "satuan", label: "Satuan", type: "text" },
            { key: "estimasi_harga", label: "Estimasi Harga", type: "number", min: 0 }
        ];
        fields.innerHTML = definitions.map((field) => {
            const minimum = field.type === "number" ? ` min="${field.min}" step="1"` : "";
            return `<div class="form-group">
                <label for="stockField_${field.key}">${field.label}</label>
                <input id="stockField_${field.key}" type="${field.type}"${minimum} required>
            </div>`;
        }).join("");
    } else if (mode === "beli") {
        const purchases = Array.isArray(item) ? item : [item];
        fields.innerHTML = purchases.map((purchase, index) => {
            const existingStock = stockItems.some((stock) =>
                String(stock.nama_barang).trim().toLocaleLowerCase("id-ID") ===
                String(purchase.nama_barang).trim().toLocaleLowerCase("id-ID")
            );
            const newStockFields = existingStock ? "" : `
                <p>Data stok barang baru</p>
                <div class="form-group">
                    <label for="stockField_stok_minimum_${index}">Stok Minimum</label>
                    <input id="stockField_stok_minimum_${index}" type="number" min="0" step="1" required>
                </div>
                <div class="form-group">
                    <label for="stockField_harga_beli_${index}">Harga Beli per Unit (Rp)</label>
                    <input id="stockField_harga_beli_${index}" type="number" min="0" step="1" required>
                </div>
                <div class="form-group">
                    <label for="stockField_harga_jual_${index}">Harga Jual per Unit (Rp)</label>
                    <input id="stockField_harga_jual_${index}" type="number" min="0" step="1" required>
                </div>`;
            return `
                <div class="form-group">
                    <p>${escapeHtml(purchase.nama_barang)} — ${Number(purchase.jumlah_beli) || 0} ${escapeHtml(purchase.satuan)}</p>
                    <label for="stockField_harga_aktual_${index}">Harga Sebenarnya (Rp)</label>
                    <input id="stockField_harga_aktual_${index}" type="number" min="0" step="1" value="${escapeHtml(String(purchase.estimasi_harga))}" required>
                    ${newStockFields}
                </div>`;
        }).join("");
    } else {
        fields.innerHTML = `
            <div class="form-group">
                <label for="stockField_item_id">Barang</label>
                <select id="stockField_item_id" required>
                    <option value="" selected disabled>Pilih barang...</option>
                    ${stockItems.map((stock) => `<option value="${stock.id}">${escapeHtml(stock.kode_barang)} — ${escapeHtml(stock.nama_barang)}</option>`).join("")}
                </select>
            </div>`;
    }

    submitButton.disabled = (mode === "add" || mode === "delete") && stockItems.length === 0;
    document.getElementById("stockModal").classList.remove("hidden");
    const firstField = fields.querySelector("input, select");
    if (firstField) {
        firstField.focus();
    }
}

function closeStockModal() {
    document.getElementById("stockModal").classList.add("hidden");
    stockModalMode = null;
    stockModalItem = null;
}

function readStockModalInteger(fieldId, label, minimum) {
    const input = document.getElementById(fieldId);
    const rawValue = input.value.trim();
    const number = Number(rawValue);
    if (!rawValue || !Number.isSafeInteger(number) || number < minimum) {
        throw new Error(`${label} harus berupa bilangan bulat minimal ${minimum}.`);
    }
    return number;
}

async function submitStockModal(event) {
    event.preventDefault();
    setStockModalFeedback("");
    const submitButton = document.getElementById("submitStockModal");
    const mode = stockModalMode;
    submitButton.disabled = true;

    try {
        let url;
        let options;
        if (mode === "create" || mode === "edit") {
            const values = {};
            const textFields = [
                ["kode_barang", "Kode Barang"],
                ["nama_barang", "Nama Barang"],
                ["kategori", "Kategori"]
            ];
            textFields.forEach(([key, label]) => {
                const value = document.getElementById(`stockField_${key}`).value.trim();
                if (!value) {
                    throw new Error(`${label} wajib diisi.`);
                }
                values[key] = value;
            });
            [
                ["stok", "Stok"],
                ["stok_minimum", "Stok Minimum"],
                ["harga_beli", "Harga Beli"],
                ["harga_jual", "Harga Jual"]
            ].forEach(([key, label]) => {
                values[key] = readStockModalInteger(`stockField_${key}`, label, 0);
            });
            url = mode === "create" ? "/api/stok" : `/api/stok/${stockModalItem.id}`;
            options = {
                method: mode === "create" ? "POST" : "PUT",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(values)
            };
        } else if (mode === "add") {
            const stockId = Number(document.getElementById("stockField_item_id").value);
            if (!Number.isSafeInteger(stockId) || stockId <= 0) {
                throw new Error("Pilih barang yang akan ditambah stoknya.");
            }
            const jumlah = readStockModalInteger("stockField_jumlah", "Jumlah", 1);
            url = `/api/stok/${stockId}/tambah`;
            options = {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ jumlah })
            };
        } else if (mode === "belanja") {
            const namaBarang = document.getElementById("stockField_nama_barang").value.trim();
            const satuan = document.getElementById("stockField_satuan").value.trim();
            if (!namaBarang) {
                throw new Error("Nama Barang wajib diisi.");
            }
            if (!satuan) {
                throw new Error("Satuan wajib diisi.");
            }
            const payload = {
                nama_barang: namaBarang,
                jumlah_beli: readStockModalInteger("stockField_jumlah_beli", "Jumlah Beli", 1),
                satuan,
                estimasi_harga: readStockModalInteger("stockField_estimasi_harga", "Estimasi Harga", 0)
            };
            url = "/api/belanja";
            options = {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload)
            };
        } else if (mode === "beli") {
            const purchases = Array.isArray(stockModalItem)
                ? stockModalItem
                : [stockModalItem];
            const pendingPurchases = purchases.map((purchase, index) => {
                const input = document.getElementById(`stockField_harga_aktual_${index}`);
                if (input.dataset.purchaseCompleted === "true") {
                    return null;
                }
                return {
                    purchase,
                    input,
                    hargaAktual: readStockModalInteger(
                        input.id, "Harga Sebenarnya", 0
                    ),
                    stokBaru: document.getElementById(
                        `stockField_stok_minimum_${index}`
                    ) ? {
                        stok_minimum: readStockModalInteger(
                            `stockField_stok_minimum_${index}`, "Stok minimum", 0
                        ),
                        harga_beli: readStockModalInteger(
                            `stockField_harga_beli_${index}`, "Harga beli", 0
                        ),
                        harga_jual: readStockModalInteger(
                            `stockField_harga_jual_${index}`, "Harga jual", 0
                        )
                    } : null
                };
            }).filter(Boolean);
            for (const { purchase, input, hargaAktual, stokBaru } of pendingPurchases) {
                const payload = { harga_aktual: hargaAktual };
                if (stokBaru) {
                    payload.stok_baru = stokBaru;
                }
                await requestInventoryApi(`/api/belanja/${purchase.id}/beli`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify(payload)
                });
                input.dataset.purchaseCompleted = "true";
                input.disabled = true;
                purchase.status = "Sudah Dibeli";
            }
        } else if (mode === "delete") {
            const stockId = Number(document.getElementById("stockField_item_id").value);
            if (!Number.isSafeInteger(stockId) || stockId <= 0) {
                throw new Error("Pilih barang yang akan dihapus.");
            }
            const item = stockItems.find((stock) => stock.id === stockId);
            if (!confirm(`Hapus barang ${item ? item.nama_barang : ""}?`)) {
                return;
            }
            url = `/api/stok/${stockId}`;
            options = { method: "DELETE" };
        } else {
            throw new Error("Jenis tindakan stok tidak valid.");
        }

        if (mode !== "beli") {
            await requestInventoryApi(url, options);
        }
        closeStockModal();
        await refreshInventoryPage();
    } catch (error) {
        setStockModalFeedback(error.message || "Permintaan stok gagal diproses.");
    } finally {
        submitButton.disabled = false;
    }
}

async function refreshInventoryPage() {
    if (document.body.classList.contains("belanja-mode")) {
        await renderBelanjaPage();
    } else {
        await renderStockPage();
    }
}

async function handleInventoryClick(event) {
    const trigger = event.target.closest("[data-open-belanja], [data-stock-action], [data-belanja-action]");
    if (!trigger) {
        return;
    }
    if (trigger.hasAttribute("data-open-belanja")) {
        await switchPage("belanja");
        return;
    }

    try {
        const stockAction = trigger.dataset.stockAction;
        if (stockAction === "create") {
            openStockModal("create");
            return;
        }
        if (stockAction === "delete") {
            openStockModal("delete");
            return;
        }
        if (stockAction === "add") {
            openStockModal("add");
            return;
        }
        if (stockAction === "add-to-shopping") {
            const item = stockItems.find((stock) => String(stock.id) === trigger.dataset.stockId);
            if (!item) throw new Error("Barang stok tidak ditemukan.");
            if (Number(item.stok) > Number(item.stok_minimum)) {
                throw new Error("Barang ini tidak lagi berada di bawah stok minimum.");
            }
            trigger.disabled = true;
            try {
                const purchases = await requestInventoryApi("/api/belanja");
                if (!Array.isArray(purchases)) {
                    throw new Error("Format data belanja tidak valid.");
                }
                shoppingItems = purchases;
                if (hasPendingShoppingItem(item.nama_barang)) {
                    const search = document.getElementById("stockTableSearch");
                    filterStockTable({ target: search });
                    setInventoryFeedback("Barang ini sudah ada dalam daftar belanja.");
                    return;
                }
                const jumlahBeli = Math.max(
                    Number(item.stok_minimum) * 2 - Number(item.stok),
                    1
                );
                await requestInventoryApi("/api/belanja", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        nama_barang: item.nama_barang,
                        jumlah_beli: jumlahBeli,
                        satuan: "pcs",
                        estimasi_harga: Number(item.harga_beli) * jumlahBeli
                    })
                });
                await refreshInventoryPage();
            } finally {
                if (trigger.isConnected) {
                    trigger.disabled = false;
                }
            }
            return;
        }
        if (stockAction === "edit") {
            const item = stockItems.find((stock) => String(stock.id) === trigger.dataset.stockId);
            if (!item) throw new Error("Barang stok tidak ditemukan.");
            openStockModal("edit", item);
            return;
        }
        if (stockAction === "delete-row") {
            const item = stockItems.find((stock) => String(stock.id) === trigger.dataset.stockId);
            if (!item) throw new Error("Barang stok tidak ditemukan.");
            if (!confirm(`Hapus barang ${item.nama_barang}?`)) return;
            await requestInventoryApi(`/api/stok/${item.id}`, { method: "DELETE" });
            await refreshInventoryPage();
            return;
        }

        const belanjaAction = trigger.dataset.belanjaAction;
        if (belanjaAction === "delete") {
            const item = shoppingItems.find((purchase) => String(purchase.id) === trigger.dataset.belanjaId);
            if (!item) throw new Error("Item belanja tidak ditemukan.");
            if (!confirm(`Hapus ${item.nama_barang} dari daftar belanja?`)) return;
            await requestInventoryApi(`/api/belanja/${item.id}`, { method: "DELETE" });
            await refreshInventoryPage();
        } else if (belanjaAction === "undo") {
            const item = shoppingItems.find((purchase) => String(purchase.id) === trigger.dataset.belanjaId);
            if (!item) throw new Error("Item belanja tidak ditemukan.");
            if (!confirm(`Batalkan pembelian ${item.nama_barang}? Stok akan dikurangi dan pengeluaran pembelian dihapus.`)) return;
            await requestInventoryApi(`/api/belanja/${item.id}/batal`, { method: "POST" });
            await refreshInventoryPage();
        } else if (belanjaAction === "buy-all") {
            const pendingItems = shoppingItems.filter((item) => item.status !== "Sudah Dibeli");
            if (!pendingItems.length) {
                alert("Tidak ada item belanja yang perlu dibeli.");
                return;
            }
            openStockModal("beli", pendingItems);
        } else if (belanjaAction === "add-item") {
            openStockModal("belanja");
        }
    } catch (error) {
        alert(error.message || "Aksi gagal diproses.");
    }
}

async function handleBelanjaCheckboxChange(event) {
    const checkbox = event.target.closest("[data-belanja-checkbox]");
    if (!checkbox || !checkbox.checked) {
        return;
    }
    const item = shoppingItems.find((purchase) => String(purchase.id) === checkbox.dataset.belanjaId);
    if (!item || item.status === "Sudah Dibeli") {
        return;
    }

    checkbox.checked = false;
    openStockModal("beli", item);
}

function openModalTransaksi() {
    setTransactionModalDateToDefault();
    setTransactionModalFeedback("");
    updateTransactionModalFields();
    document.getElementById("trxModal").classList.remove("hidden");
}

function updateTransactionModalFields() {
    const isIncome = document.getElementById("trxJenis").value === "Pemasukan";
    const incomeFields = document.getElementById("trxIncomeFields");
    const customer = document.getElementById("trxNamaPelanggan");
    const total = document.getElementById("trxTotalTagihan");
    const amount = document.getElementById("trxJumlah");
    incomeFields.classList.toggle("hidden", !isIncome);
    customer.required = isIncome;
    total.required = isIncome;
    amount.min = isIncome ? "0" : "1";
    document.getElementById("trxJumlahLabel").textContent =
        isIncome ? "Uang Diterima (Rp)" : "Jumlah (Rp)";
    if (!isIncome) {
        customer.value = "";
        total.value = "";
    }
}

function setTransactionModalFeedback(message) {
    const form = document.getElementById("formTransaksi");
    let feedback = document.getElementById("trxModalFeedback");
    if (!feedback) {
        feedback = document.createElement("p");
        feedback.id = "trxModalFeedback";
        feedback.className = "income-feedback";
        feedback.setAttribute("role", "alert");
        feedback.setAttribute("aria-live", "assertive");
        form.insertBefore(feedback, form.querySelector(".modal-actions"));
    }
    feedback.textContent = message;
}

function setTransactionModalDateToDefault() {
    document.getElementById("trxTanggal").value = getTodayIsoDate();
}

function closeModalTransaksi() {
    document.getElementById("trxModal").classList.add("hidden");
}