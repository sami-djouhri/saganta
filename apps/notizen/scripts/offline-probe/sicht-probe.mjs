import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const { chromium } = require(process.env.PLAYWRIGHT_CORE);
const ADRESSE = process.env.PROBE_URL;
const BILDER = process.env.PROBE_BILDER;
const browser = await chromium.launch({ executablePath: process.env.CHROME });
const ergebnis = {};
const fehler = [];
for (const [name, vp] of [
  ['desktop', { width: 1280, height: 900 }],
  ['handy', { width: 390, height: 844 }],
]) {
  for (const s of ['liste-gesperrt', 'liste-sicht', 'notiz-gesperrt', 'notiz-privat']) {
    const seite = await browser.newPage({ viewport: vp, deviceScaleFactor: 1 });
    seite.on('pageerror', (e) => fehler.push(`${name}/${s}: ${e.message}`));
    await seite.goto(`${ADRESSE}?seite=${s}`);
    await seite.waitForTimeout(800);
    ergebnis[`${name}_${s}`] = (await seite.locator('body').innerText()).slice(0, 400);
    await seite.screenshot({ path: `${BILDER}/sicht-${name}-${s}.png`, fullPage: false });
    await seite.close();
  }
}
await browser.close();
console.log(JSON.stringify({ ergebnis, fehler }, null, 2));
