import { expect, it } from 'vitest';
import { zielIndex } from './menue';

it('öffnet vom Knopf aus am ersten oder letzten Eintrag', () => {
  expect(zielIndex('ArrowDown', -1, 8, 3)).toBe(0);
  expect(zielIndex('ArrowUp', -1, 8, 3)).toBe(7);
  expect(zielIndex('ArrowDown', -1, 0, 3)).toBeUndefined();
});

it('begrenzt die Bewegung auch in der unvollständigen letzten Zeile', () => {
  expect(zielIndex('ArrowDown', 2, 8, 3)).toBe(5);
  expect(zielIndex('ArrowDown', 5, 8, 3)).toBe(7);
  expect(zielIndex('ArrowUp', 7, 8, 3)).toBe(4);
  expect(zielIndex('ArrowRight', 7, 8, 3)).toBe(7);
  expect(zielIndex('ArrowLeft', 0, 8, 3)).toBe(0);
});

it('lässt Tab und horizontale Pfeile im Kontomenü dem Browser', () => {
  expect(zielIndex('Tab', 2, 4, 1)).toBeUndefined();
  expect(zielIndex('ArrowRight', 2, 4, 1)).toBeUndefined();
  expect(zielIndex('Home', 2, 4, 1)).toBe(0);
  expect(zielIndex('End', 2, 4, 1)).toBe(3);
});
