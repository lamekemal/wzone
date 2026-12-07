const monthPicker = document.querySelector("#month-picker");
const previousMonthButton = document.querySelector("#previous-month");
const nextMonthButton = document.querySelector("#next-month");
const openMonthPickerButton = document.querySelector("#open-month-picker");
const statusBanner = document.querySelector("#dashboard-status");
const frenchMonth = new Intl.DateTimeFormat("fr-FR", { month: "long", year: "numeric" });
const fcfa = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 0 });
const integer = new Intl.NumberFormat("fr-FR");
const oneDecimal = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 1 });
const twoDecimals = new Intl.NumberFormat("fr-FR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const chartColors = ["#328657", "#6bac7e", "#8dbf9a", "#b2d7ba"];

function monthString(date) {
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}`;
}

function monthDate(value) {
  const [year, month] = value.split("-").map(Number);
  return new Date(year, month - 1, 1);
}

function previousMonth(value) {
  return shiftMonth(value, -1);
}

function shiftMonth(value, offset) {
  const date = monthDate(value);
  date.setMonth(date.getMonth() + offset);
  return monthString(date);
}

function money(value) {
  return `${fcfa.format(Number(value) || 0)} FCFA`;
}

function numberValue(value) {
  return Number(value) || 0;
}

function formatHours(hours) {
  return `${oneDecimal.format(hours)} h`;
}

function formatGo(megabytes) {
  return `${twoDecimals.format(numberValue(megabytes) / 1024)} Go`;
}

function showChange(element, current, previous) {
  if (previous === 0) {
    element.textContent = current > 0 ? "Nouveau" : "0 %";
    element.classList.remove("down");
    return;
  }
  const change = ((current - previous) / previous) * 100;
  element.textContent = `${change > 0 ? "+" : ""}${fcfa.format(Math.round(change))} %`;
  element.classList.toggle("down", change < 0);
}

async function getJson(url) {
  const response = await fetch(url);
  if (!response.ok) {
    const detail = await response.text();
    throw new Error(`Erreur API (${response.status}) : ${detail || response.statusText}`);
  }
  return response.json();
}

function renderChart(days, totalDays) {
  const dayMap = new Map(days.map((day) => [Number(day.jour.slice(-2)), numberValue(day.recette_fcfa)]));
  const values = Array.from({ length: totalDays }, (_, index) => dayMap.get(index + 1) || 0);
  const max = Math.max(...values, 1);
  const chart = document.querySelector("#sales-chart");
  chart.replaceChildren();

  values.forEach((value, index) => {
    const day = index + 1;
    const column = document.createElement("div");
    column.className = "chart-column";
    const wrap = document.createElement("div");
    wrap.className = "chart-bar-wrap";
    const bar = document.createElement("div");
    bar.className = `chart-bar${value > 0 ? " active" : ""}`;
    bar.style.height = `${value > 0 ? Math.max((value / max) * 100, 4) : 1}%`;
    bar.title = `${day} : ${money(value)}`;
    const label = document.createElement("span");
    label.className = "chart-day";
    label.textContent = day === 1 || day === totalDays || day % 5 === 0 ? String(day) : "";
    wrap.append(bar);
    column.append(wrap, label);
    chart.append(column);
  });
  chart.setAttribute("aria-label", `Recettes journalières du 1 au ${totalDays} : maximum ${money(max)}`);
  document.querySelector("#chart-end").textContent = totalDays;
}

function renderDailyUsageChart(containerId, days, totalDays, firstValue, secondValue, firstClass, secondClass, formatValue) {
  const dayMap = new Map(days.map((day) => [Number(day.jour.slice(-2)), day]));
  const values = Array.from({ length: totalDays }, (_, index) => {
    const day = dayMap.get(index + 1) || {};
    return [firstValue(day), secondValue(day)];
  });
  const scale = Math.max(...values.flat(), 1);
  const chart = document.querySelector(containerId);
  chart.replaceChildren();

  values.forEach(([first, second], index) => {
    const dayNumber = index + 1;
    const column = document.createElement("div");
    column.className = "daily-usage-column";
    const bars = document.createElement("div");
    bars.className = "daily-usage-bars";
    [[first, firstClass], [second, secondClass]].forEach(([value, className]) => {
      const bar = document.createElement("div");
      bar.className = `daily-usage-bar ${className}`;
      bar.style.height = value > 0 ? `${Math.max((value / scale) * 100, 3)}%` : "0%";
      bar.title = `${dayNumber} : ${formatValue(value)}`;
      bars.append(bar);
    });
    const label = document.createElement("span");
    label.className = "daily-usage-day";
    label.textContent = dayNumber === 1 || dayNumber === totalDays || dayNumber % 5 === 0
      ? String(dayNumber)
      : "";
    column.append(bars, label);
    chart.append(column);
  });
  chart.setAttribute("aria-label", `Utilisation journalière du 1 au ${totalDays}`);
  document.querySelector("#usage-chart-end").textContent = totalDays;
}

function renderUsage(days, totalDays, monthlyUsage) {
  renderDailyUsageChart(
    "#daily-time-chart",
    days,
    totalDays,
    (day) => numberValue(day.temps_utilise_secondes) / 3600,
    (day) => numberValue(day.temps_alloue_heures),
    "time-used-bar",
    "time-allocated-bar",
    formatHours,
  );
  renderDailyUsageChart(
    "#daily-data-chart",
    days,
    totalDays,
    (day) => numberValue(day.download_mo) / 1024,
    (day) => numberValue(day.upload_mo) / 1024,
    "download-bar",
    "upload-bar",
    (value) => `${twoDecimals.format(value)} Go`,
  );

  const usedHours = numberValue(monthlyUsage.temps_utilise_secondes) / 3600;
  const allocatedHours = numberValue(monthlyUsage.temps_alloue_heures);
  const comparisonScale = Math.max(usedHours, allocatedHours, 1);
  document.querySelector("#monthly-time-used").textContent = formatHours(usedHours);
  document.querySelector("#monthly-time-allocated").textContent = formatHours(allocatedHours);
  document.querySelector("#monthly-time-used-fill").style.width = `${(usedHours / comparisonScale) * 100}%`;
  document.querySelector("#monthly-time-allocated-fill").style.width = `${(allocatedHours / comparisonScale) * 100}%`;
  document.querySelector("#monthly-time-note").textContent = allocatedHours
    ? `${oneDecimal.format((usedHours / allocatedHours) * 100)} % du temps maximum vendu`
    : "Aucun temps forfaitaire vendu sur cette période.";
  document.querySelector("#monthly-download").textContent = formatGo(monthlyUsage.download_mo);
  document.querySelector("#monthly-upload").textContent = formatGo(monthlyUsage.upload_mo);
}

function renderPlans(plans, totalTickets) {
  const list = document.querySelector("#plans-list");
  list.replaceChildren();
  document.querySelector("#plan-total").textContent = `${integer.format(totalTickets)} tickets`;
  if (!plans.length) {
    const empty = document.createElement("p");
    empty.className = "empty-state";
    empty.textContent = "Aucune vente enregistrée pour cette période.";
    list.append(empty);
    return;
  }

  plans.sort((a, b) => numberValue(b.montant_total) - numberValue(a.montant_total));
  plans.forEach((plan, index) => {
    const row = document.createElement("div");
    row.className = "plan-row";
    const name = document.createElement("span");
    name.className = "plan-name";
    name.textContent = plan.forfait;
    const amount = document.createElement("span");
    amount.className = "plan-amount";
    amount.textContent = money(plan.montant_total);
    const track = document.createElement("div");
    track.className = "plan-track";
    const fill = document.createElement("div");
    fill.className = "plan-fill";
    fill.style.width = `${Math.max((numberValue(plan.montant_total) / Math.max(...plans.map((item) => numberValue(item.montant_total)), 1)) * 100, 3)}%`;
    fill.style.backgroundColor = chartColors[index % chartColors.length];
    track.append(fill);
    const meta = document.createElement("span");
    meta.className = "plan-meta";
    meta.textContent = `${integer.format(numberValue(plan.nombre_vendus))} tickets · ${money(plan.tarif_unitaire)} / ticket`;
    row.append(name, amount, track, meta);
    list.append(row);
  });
}

function renderDashboard(selectedMonth, current, previous, daily) {
  const reportMonth = monthDate(selectedMonth);
  const daysInMonth = new Date(reportMonth.getFullYear(), reportMonth.getMonth() + 1, 0).getDate();
  const now = new Date();
  const currentMonth = monthString(now);
  const elapsedDays = selectedMonth < currentMonth ? daysInMonth : selectedMonth === currentMonth ? now.getDate() : 0;
  const progress = daysInMonth ? Math.round((elapsedDays / daysInMonth) * 100) : 0;
  const revenue = numberValue(current.resume.chiffre_affaires_fcfa);
  const tickets = numberValue(current.resume.total_tickets);
  const previousRevenue = numberValue(previous.resume.chiffre_affaires_fcfa);
  const previousTickets = numberValue(previous.resume.total_tickets);
  const monthLabel = frenchMonth.format(reportMonth);

  document.querySelector("#summary-title").textContent = `Votre activité en ${monthLabel}`;
  document.querySelector("#summary-detail").textContent = `${integer.format(tickets)} tickets vendus pour ${money(revenue)} de recettes.`;
  document.querySelector("#elapsed-days").textContent = `${integer.format(elapsedDays)} / ${integer.format(daysInMonth)} jours`;
  document.querySelector("#progress-fill").style.width = `${progress}%`;
  document.querySelector("#progress-percent").textContent = `${progress} %`;
  document.querySelector("#revenue-value").textContent = money(revenue);
  document.querySelector("#tickets-value").textContent = integer.format(tickets);
  document.querySelector("#average-value").textContent = money(tickets ? Math.round(revenue / tickets) : 0);
  showChange(document.querySelector("#revenue-change"), revenue, previousRevenue);
  showChange(document.querySelector("#tickets-change"), tickets, previousTickets);
  document.querySelector("#chart-start").textContent = "1";
  renderChart(daily.jours, daysInMonth);
  renderUsage(daily.jours, daysInMonth, current.utilisation || {});
  renderPlans(current.par_forfait, tickets);
}

async function loadDashboard() {
  const selectedMonth = monthPicker.value;
  nextMonthButton.disabled = selectedMonth >= monthPicker.max;
  statusBanner.hidden = true;
  try {
    const priorMonth = previousMonth(selectedMonth);
    const [current, previous, daily] = await Promise.all([
      getJson(`/api/stats/mois?mois=${encodeURIComponent(selectedMonth)}`),
      getJson(`/api/stats/mois?mois=${encodeURIComponent(priorMonth)}`),
      getJson(`/api/stats/jours?mois=${encodeURIComponent(selectedMonth)}`),
    ]);
    renderDashboard(selectedMonth, current, previous, daily);
  } catch (error) {
    statusBanner.textContent = `Impossible de charger les statistiques. ${error.message}`;
    statusBanner.hidden = false;
  }
}

const now = new Date();
monthPicker.value = monthString(now);
monthPicker.max = monthString(now);
document.querySelector("#today-label").textContent = new Intl.DateTimeFormat("fr-FR", {
  weekday: "short", day: "numeric", month: "short",
}).format(now);
monthPicker.addEventListener("change", loadDashboard);
previousMonthButton.addEventListener("click", () => {
  monthPicker.value = shiftMonth(monthPicker.value, -1);
  loadDashboard();
});
nextMonthButton.addEventListener("click", () => {
  if (!nextMonthButton.disabled) {
    monthPicker.value = shiftMonth(monthPicker.value, 1);
    loadDashboard();
  }
});
openMonthPickerButton.addEventListener("click", () => {
  if (typeof monthPicker.showPicker === "function") {
    monthPicker.showPicker();
  } else {
    monthPicker.focus();
  }
});
loadDashboard();
