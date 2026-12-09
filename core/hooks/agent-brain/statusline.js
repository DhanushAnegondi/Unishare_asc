// Status line: shows context and 5-hour usage, and saves them for session.js (hooks cannot see rate limits).
const fs = require('node:fs');
const { USAGE } = require('./session.js');

function line(data) {
  const parts = [];
  const ctx = data.context_window && data.context_window.used_percentage;
  if (ctx != null) parts.push(`ctx ${Math.round(ctx)}%`);
  const limits = data.rate_limits || {};
  if (limits.five_hour) parts.push(`5h ${Math.round(limits.five_hour.used_percentage)}%`);
  if (limits.seven_day) parts.push(`7d ${Math.round(limits.seven_day.used_percentage)}%`);
  return parts.join(' | ');
}

if (require.main === module) {
  try {
    const data = JSON.parse(fs.readFileSync(0, 'utf8').replace(/^\uFEFF/, ''));
    if (data.rate_limits) fs.writeFileSync(USAGE, JSON.stringify(data.rate_limits));
    console.log(line(data));
  } catch { console.log(''); }
}

module.exports = { line };
