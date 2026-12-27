import type { TresorPakete } from './krypto';

interface Zustand {
  dek: CryptoKey | null;
  pakete: TresorPakete | null;
}

export const tresor = $state<Zustand>({ dek: null, pakete: null });

export function oeffnen(dek: CryptoKey, pakete: TresorPakete): void {
  tresor.dek = dek;
  tresor.pakete = pakete;
}

/** Zuklappen. Danach ist nichts mehr lesbar, ohne die Passphrase erneut einzugeben. */
export function schliessen(): void {
  tresor.dek = null;
  tresor.pakete = null;
}
