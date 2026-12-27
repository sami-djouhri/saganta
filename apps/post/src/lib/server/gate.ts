import { ALLOWED_SUBS } from '$app/env/private';

function allowedSubs(): string[] {
  return (ALLOWED_SUBS ?? '')
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean);
}

/**
 * Darf dieser Nutzer die single-tenant Briefkasten-Daten (Briefe/Verträge/Dateien)
 * sehen? Leere Allowlist = offen. MUSS auf jedem Brief-Datenpfad geprüft werden.
 */
export function canAccessLetters(user: { sub: string } | null | undefined): boolean {
  if (!user) return false;
  const allow = allowedSubs();
  return allow.length === 0 || allow.includes(user.sub);
}
