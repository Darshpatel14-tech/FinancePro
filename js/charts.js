/* finance-pro — charts.js
   Chart.js wrapper. Loaded after Chart.js UMD in dashboard.html.
*/

async function initCashflowChart() {
  const res = await fetch('/api/chart/cashflow');
  const data = await res.json();

  const labels = data.map(d => d.month);
  const income = data.map(d => d.income);
  const expenses = data.map(d => d.expenses);

  const ctx = document.getElementById('cashflow-chart').getContext('2d');

  new Chart(ctx, {
    type: 'bar',
    data: {
      labels,
      datasets: [
        {
          label: 'Income',
          data: income,
          backgroundColor: 'rgba(22, 163, 74, 0.7)',
          borderRadius: 4,
          borderSkipped: false,
        },
        {
          label: 'Expenses',
          data: expenses,
          backgroundColor: 'rgba(220, 38, 38, 0.65)',
          borderRadius: 4,
          borderSkipped: false,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: true,
      plugins: {
        legend: {
          position: 'top',
          labels: { font: { family: 'DM Sans', size: 12 }, boxWidth: 12, padding: 16 },
        },
        tooltip: {
          callbacks: {
            label: ctx => {
              const v = ctx.parsed.y;
              return ` ${ctx.dataset.label}: ₹${v.toLocaleString('en-IN', { minimumFractionDigits: 2 })}`;
            },
          },
        },
      },
      scales: {
        x: {
          grid: { display: false },
          ticks: { font: { family: 'DM Sans', size: 12 } },
        },
        y: {
          grid: { color: 'rgba(0,0,0,.06)' },
          ticks: {
            font: { family: 'DM Sans', size: 11 },
            callback: v => '₹' + (v / 1000).toFixed(0) + 'k',
          },
          beginAtZero: true,
        },
      },
    },
  });
}
