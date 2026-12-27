# Stufe erzeugt nur JS/CSS ohne Architektur: auf app-offload (x86) nativ statt unter QEMU bauen.
FROM --platform=$BUILDPLATFORM node:24-slim AS base
# NODE_USE_ENV_PROXY: Node 24 laesst fetch (und damit corepack) die Proxy-Variablen sonst
# liegen; auf app-offload geht der Weg nach draussen nur ueber den Squid (leitstand #32,
# wie apps/projectdeck). Ohne gesetzten Proxy wirkungslos.
ENV PNPM_HOME=/pnpm PATH=/pnpm:$PATH NODE_USE_ENV_PROXY=1
RUN corepack enable && corepack prepare pnpm@10.33.2 --activate

FROM base AS deps
WORKDIR /repo
COPY pnpm-workspace.yaml package.json pnpm-lock.yaml* ./
COPY apps/auth-service/package.json apps/auth-service/package.json
COPY packages packages
RUN pnpm install --frozen-lockfile || pnpm install

FROM deps AS build
WORKDIR /repo
COPY apps/auth-service apps/auth-service
RUN pnpm --filter @saganta/auth-service build
# Die Laufzeit-Versionen werden HIER festgeschrieben, wo `pnpm install
# --frozen-lockfile` schon gelaufen ist. Damit steht in der Liste genau das,
# wogegen `tsc` eben uebersetzt hat -- also der Stand aus `pnpm-lock.yaml`, mit
# Patch-Stelle, nicht der Caret-Bereich aus package.json. Der Unterschied ist
# nicht theoretisch: `^1.6.22` holt heute better-auth 1.7.6, das Lockfile und
# der Uebersetzungslauf stehen aber auf 1.6.22. Ein Bild, dessen Code gegen die
# eine Nebenversion uebersetzt und gegen die andere ausgefuehrt wird, ist genau
# die Sorte Unterschied, die erst im Betrieb auffaellt.
RUN node -e 'const fs=require("fs"); \
  const svc="/repo/apps/auth-service"; \
  const deps=Object.keys(JSON.parse(fs.readFileSync(svc+"/package.json")).dependencies||{}); \
  if(!deps.length){console.error("keine dependencies in apps/auth-service/package.json");process.exit(1)} \
  const zeilen=deps.map(n=>{ \
    const p=svc+"/node_modules/"+n+"/package.json"; \
    if(!fs.existsSync(p)){console.error("nicht installiert: "+n);process.exit(1)} \
    return n+"@"+JSON.parse(fs.readFileSync(p)).version; \
  }); \
  fs.writeFileSync("/repo/laufzeit-deps.txt", zeilen.join("\n")+"\n"); \
  console.log(zeilen.join("\n"));'

FROM node:24-slim AS runner
RUN apt-get update \
 && apt-get -y upgrade \
 && rm -rf /var/lib/apt/lists/*

RUN useradd -u 10001 -m -d /home/appuser appuser
WORKDIR /app
COPY --from=build /repo/apps/auth-service/dist /app/dist
# Lesbarkeit für den non-root appuser erzwingen: tsc kann Output-Dateien mit
# restriktivem Mode (660) erzeugen (Quelle-ACL/umask) → sonst EACCES beim Import
# einzelner Module (z. B. email.js). a+rX macht dist deterministisch lesbar.
RUN chmod -R a+rX /app/dist
COPY --from=build /repo/laufzeit-deps.txt /tmp/laufzeit-deps.txt
RUN printf '{"name":"saganta-auth","private":true,"type":"module"}\n' > /app/package.json \
 && echo "Laufzeit-Abhaengigkeiten (Stand des Lockfiles):" && cat /tmp/laufzeit-deps.txt \
 && npm install -g --no-audit --no-fund npm@12.2.1 \
 && echo "npm $(npm --version)" \
 && npm install --omit=optional --no-audit --no-fund $(cat /tmp/laufzeit-deps.txt) \
 && rm -f /tmp/laufzeit-deps.txt \
 && npm cache clean --force \
 && rm -rf /usr/local/lib/node_modules/npm /usr/local/bin/npm /usr/local/bin/npx
ENV NODE_ENV=production HOST=0.0.0.0 PORT=3000
USER appuser
EXPOSE 3000
CMD ["node", "dist/server.js"]
