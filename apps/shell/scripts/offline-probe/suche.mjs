// Nur mit der statischen Shell-Probe auf Port 18754, CHROME und PLAYWRIGHT_CORE wie in proben.sh.
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';

const { chromium } = createRequire(import.meta.url)(process.env.PLAYWRIGHT_CORE);
const browser = await chromium.launch({ executablePath: process.env.CHROME });
try {
  for (const [width, height] of [[320, 568], [640, 320], [1440, 900]]) {
    const page = await browser.newPage({ viewport: { width, height }, hasTouch: width < 1000 });
    page.setDefaultTimeout(3000);
    await page.goto('http://127.0.0.1:18754/?seite=start');
    const trigger = page.getByRole('button', { name: 'Apps und Aktionen suchen' });
    const dialog = page.getByRole('dialog', { name: 'Apps und Aktionen' });
    const input = dialog.getByRole('combobox');
    const options = dialog.getByRole('option');
    if (width < 1000) await trigger.tap();
    else await trigger.click();
    await input.waitFor();
    assert(await input.evaluate(el => el === document.activeElement));
    const total = await options.count();
    assert(total > 1);
    await input.press('ArrowUp');
    await page.waitForFunction(() => {
      const last = document.querySelector('dialog [role=option][aria-selected=true]');
      return last && last.getBoundingClientRect().bottom <= innerHeight;
    });
    assert.equal(await options.last().getAttribute('aria-selected'), 'true');
    assert((await options.last().boundingBox()).height >= 44);
    assert((await input.boundingBox()).y >= 0);
    await input.fill('  EINST   lungen  ');
    assert.equal(await options.count(), 1);
    await input.fill('zzzzzzz');
    await dialog.getByText('Alle Aktionen anzeigen').click();
    assert.equal(await input.inputValue(), '');
    assert.equal(await options.count(), total);
    await dialog.getByLabel('Suche schließen').click();
    await dialog.waitFor({ state: 'hidden' });
    assert(await trigger.evaluate(el => el === document.activeElement));
    await page.keyboard.press('Control+k');
    await input.press('Escape');
    await dialog.waitFor({ state: 'hidden' });
    await page.close();
    console.log(width, height, 'OK');
  }
} finally {
  await browser.close();
}
