import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const { chromium } = require(process.env.PLAYWRIGHT_CORE);
const ADRESSE = process.env.PROBE_URL;
const BILDER = process.env.PROBE_BILDER;
const browser = await chromium.launch({ executablePath: process.env.CHROME });
const ergebnis = {};
const fehler = [];

async function ueberlappungen(seite) {
  return seite.evaluate(() => {
    const r = [...document.querySelectorAll('text.netz-titel')].map((t) => t.getBoundingClientRect());
    let n = 0;
    for (let i = 0; i < r.length; i++)
      for (let j = i + 1; j < r.length; j++)
        if (r[i].left < r[j].right && r[j].left < r[i].right && r[i].top < r[j].bottom && r[j].top < r[i].bottom) n++;
    return { namen: r.length, ueberlappend: n };
  });
}

for (const [name, vp] of [
  ['desktop', { width: 1280, height: 900 }],
  ['handy', { width: 390, height: 844 }],
]) {
  const seite = await browser.newPage({ viewport: vp, deviceScaleFactor: 1, hasTouch: name === 'handy' });
  seite.on('pageerror', (e) => fehler.push(`${name}: ${e.message}`));
  seite.on('console', (m) => m.type() === 'error' && fehler.push(`${name}: ${m.text()}`));
  await seite.goto(`${ADRESSE}?seite=netz`);
  await seite.waitForTimeout(600);
  ergebnis[`${name}_alles`] = { knoten: await seite.locator('g.netz-knoten').count(), ...(await ueberlappungen(seite)) };
  ergebnis[`${name}_breite`] = await seite.evaluate(() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]);
  await seite.screenshot({ path: `${BILDER}/netz-${name}-alles.png` });

  // Fehlende einschalten, nach Schlagwort färben
  await seite.getByRole('button', { name: /^Fehlende/ }).click();
  await seite.getByRole('button', { name: 'Schlagwort' }).click();
  await seite.waitForTimeout(400);
  ergebnis[`${name}_fehlende`] = { knoten: await seite.locator('g.netz-knoten').count(), geister: await seite.locator('text.netz-titel.geist').allTextContents() };
  await seite.screenshot({ path: `${BILDER}/netz-${name}-fehlende-schlagwort.png` });

  // Suche mit Treffern, Enter springt
  await seite.getByPlaceholder(/Titel suchen/).fill('lichtorgel');
  await seite.getByPlaceholder(/Titel suchen/).press('Enter');
  await seite.waitForTimeout(300);
  ergebnis[`${name}_suche`] = (await seite.locator('label', { has: seite.getByPlaceholder(/Titel suchen/) }).innerText()).trim();
  ergebnis[`${name}_suche_gewaehlt`] = await seite.locator('g.netz-knoten[aria-pressed=true]').getAttribute('aria-label');

  // Umgebung 1 Schritt um die gewählte Notiz
  await seite.getByRole('button', { name: '1 Schritt' }).click();
  await seite.waitForTimeout(400);
  ergebnis[`${name}_umgebung1`] = await seite.locator('g.netz-knoten').count();
  await seite.screenshot({ path: `${BILDER}/netz-${name}-umgebung.png` });
  await seite.close();
}

// Wie aus einer Notiz kommend: Umgebung zwei Schritte
const seite = await browser.newPage({ viewport: { width: 390, height: 844 }, hasTouch: true });
seite.on('pageerror', (e) => fehler.push(`fokus: ${e.message}`));
await seite.goto(`${ADRESSE}?seite=netz&fokus=6`);
await seite.waitForTimeout(600);
ergebnis.fokus_knoten = await seite.locator('g.netz-knoten').count();
ergebnis.fokus_hinweis = await seite.getByText(/Umgebung von/).innerText();
await seite.screenshot({ path: `${BILDER}/netz-handy-fokus.png` });
await browser.close();
console.log(JSON.stringify({ ergebnis, fehler }, null, 2));
