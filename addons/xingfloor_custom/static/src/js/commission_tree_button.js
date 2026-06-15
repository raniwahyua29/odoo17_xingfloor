/** @odoo-module **/

console.log("=== COMMISSION BUTTON (NO PARENT DEPENDENCY) ===");

async function openCommissionDetail(userName, commissionType, startDate, endDate, isQuarter) {
    console.log("🔘 Opening detail for:", userName);
    console.log("📋 Type:", commissionType, "Range:", startDate, "-", endDate, "Quarter:", isQuarter);

    if (!userName || !commissionType || !startDate || !endDate) {
        alert("Error: Missing required data");
        return;
    }

    const payload = {
        jsonrpc: "2.0",
        method: "call",
        params: {
            model: "xf.generate.commission.report.wizard",
            method: "open_detail_direct",
            args: [],
            kwargs: {
                user_name: userName,
                commission_type: commissionType,
                start_date: startDate,
                end_date: endDate,
                is_quarter: isQuarter,
            },
        },
        id: Date.now(),
    };

    console.log("📤 RPC:", payload);

    try {
        const response = await fetch('/web/dataset/call_kw', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });

        const data = await response.json();
        console.log("📥 Response:", data);

        if (data.error) {
            console.error("❌ Error:", data.error);
            alert("Server error: " + (data.error.data?.message || data.error.message));
            return;
        }

        const result = data.result;

        if (result?.type === 'ir.actions.act_window' && result.res_id) {
            console.log("✅ Opening wizard:", result.res_id);
            const url = `/web#model=${result.res_model}&id=${result.res_id}&view_type=form`;
            window.open(url, "_blank");
        } else if (result?.type === 'ir.actions.act_window_close') {
            alert("No commission data found for this user in the selected period.");
        } else {
            console.warn("⚠️ Unexpected:", result);
            alert("Could not open detail window");
        }
    } catch (error) {
        console.error("❌ Network error:", error);
        alert("Network error: " + error.message);
    }
}

function extractWizardData() {

    let commissionType = null;
    
    const commissionSelect = document.querySelector('[name="commission_type"] select');
    if (commissionSelect && commissionSelect.value) {
        commissionType = commissionSelect.value;
    }
    
    if (!commissionType) {
        const commissionInput = document.querySelector('[name="commission_type"] input');
        if (commissionInput) {
            commissionType = commissionInput.value || commissionInput.getAttribute('data-value');
        }
    }
    
    if (!commissionType) {
        const commissionField = document.querySelector('[name="commission_type"]');
        const valueSpan = commissionField?.querySelector('.o_field_widget');
        if (valueSpan) {
            commissionType = valueSpan.textContent.trim().toLowerCase();
        }
    }

    let startDate = null;
    const startInput = document.querySelector('[name="start_date"] input');
    if (startInput) {
        startDate = startInput.value || startInput.getAttribute('data-value');
    }

    let endDate = null;
    const endInput = document.querySelector('[name="end_date"] input');
    if (endInput) {
        endDate = endInput.value || endInput.getAttribute('data-value');
    }

    const isQuarterCheckbox = document.querySelector('[name="is_quarter"] input[type="checkbox"]');
    const isQuarter = isQuarterCheckbox?.checked || false;

    console.log("📦 Extracted wizard data:", {
        commissionType,
        startDate,
        endDate,
        isQuarter
    });

    return { commissionType, startDate, endDate, isQuarter };
}

function addButtonsToRows() {
    const field = document.querySelector('[name="xf_generate_commissionline_report_wiz_ids"]');
    if (!field) return;

    const table = field.querySelector("table.o_list_table");
    if (!table) return;

    const rows = table.querySelectorAll("tbody tr.o_data_row");
    if (rows.length === 0) return;

    const wizardData = extractWizardData();
    
    if (!wizardData.commissionType || !wizardData.startDate || !wizardData.endDate) {
        console.warn("⚠️ Missing wizard data, skipping button injection");
        return;
    }

    let added = 0;

    rows.forEach((row) => {
        const cells = row.querySelectorAll("td.o_data_cell");
        if (cells.length < 2) return;

        let commissionCell = null;
        for (const cell of cells) {
            const name = cell.getAttribute("name");
            if (name === "commission_amount" || name === "incentive_amount") {
                commissionCell = cell;
                break;
            }
        }

        if (!commissionCell) commissionCell = cells[1];
        if (commissionCell.querySelector(".xf-detail-btn")) return;

        const userName = cells[0]?.innerText?.trim();
        if (!userName) return;

        const commissionValue = commissionCell.innerText.trim();

        const wrapper = document.createElement("div");
        wrapper.style.cssText = "display:flex;justify-content:flex-end;align-items:center;gap:8px";

        const valueSpan = document.createElement("span");
        valueSpan.innerText = commissionValue;

        const btn = document.createElement("button");
        btn.type = "button";
        btn.innerText = "Detail";
        btn.className = "btn btn-primary btn-sm xf-detail-btn";
        
        btn.dataset.userName = userName;
        btn.dataset.commissionType = wizardData.commissionType;
        btn.dataset.startDate = wizardData.startDate;
        btn.dataset.endDate = wizardData.endDate;
        btn.dataset.isQuarter = wizardData.isQuarter;
        
        btn.onclick = (e) => {
            e.preventDefault();
            e.stopPropagation();
            openCommissionDetail(
                btn.dataset.userName,
                btn.dataset.commissionType,
                btn.dataset.startDate,
                btn.dataset.endDate,
                btn.dataset.isQuarter === 'true'
            );
        };

        wrapper.appendChild(valueSpan);
        wrapper.appendChild(btn);

        commissionCell.innerHTML = "";
        commissionCell.appendChild(wrapper);

        added++;
    });

    if (added > 0) {
        console.log(`✅ Added ${added} buttons (${wizardData.commissionType})`);
    }
}

console.log("🚀 Starting injection");
setInterval(addButtonsToRows, 100);
setTimeout(addButtonsToRows, 100);
setTimeout(addButtonsToRows, 100);
setTimeout(addButtonsToRows, 100);
setTimeout(addButtonsToRows, 100);