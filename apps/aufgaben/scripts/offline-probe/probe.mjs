// Sichtprobe mit erfundenen Daten: Heute und Alle, Handy und Desktop, dazu die
// Schnelleingabe und der Dialog. Aufruf ueber lauf.sh (setzt PLAYWRIGHT_CORE,
// CHROME, PROBE_URL, PROBE_BILDER).
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const { chromium } = require(process.env.PLAYWRIGHT_CORE);
const ADRESSE = process.env.PROBE_URL;
const BILDER = process.env.PROBE_BILDER;
const browser = await chromium.launch({ executablePath: process.env.CHROME });
const fehler = [];
const ergebnis = {};
for (const [name, vp] of [
  ['handy', { width: 412, height: 915 }],
  ['desktop', { width: 1280, height: 900 }],
]) {
  for (const seiteName of ['heute', 'alle']) {
    const seite = await browser.newPage({ viewport: vp, deviceScaleFactor: 1 });
    seite.on('pageerror', (e) => fehler.push(`${name}/${seiteName}: ${e.message}`));
    seite.on('console', (m) => m.type() === 'error' && fehler.push(`${name}/${seiteName}: ${m.text()}`));
    await seite.goto(`${ADRESSE}?seite=${seiteName}&fokus=${seiteName === 'heute' ? 1 : ''}`);
    await seite.waitForTimeout(400);
    await seite.screenshot({ path: `${BILDER}/${name}-${seiteName}.png` });
    if (seiteName === 'heute') {
      await seite.locator('input[name=eingabe]').fill('Zahnarzt anrufen morgen 9 Uhr !hoch #haushalt 15 min');
      await seite.waitForTimeout(150);
      ergebnis[`${name}_vorschau`] = await seite.locator('form[action="?/anlegen"] p').innerText();
      ergebnis[`${name}_felder`] = await seite.evaluate(() =>
        Object.fromEntries(
          [...document.querySelectorAll('form[action="?/anlegen"] input[type=hidden]')].map((i) => [i.name, i.value]),
        ),
      );
      await seite.locator('li button[aria-label$="öffnen"]').nth(1).click();
      await seite.waitForTimeout(200);
      await seite.screenshot({ path: `${BILDER}/${name}-dialog.png` });
    }
    await seite.close();
  }
}
await browser.close();
console.log(JSON.stringify({ ergebnis, fehler }, null, 2));
