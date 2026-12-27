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
COPY apps/aufgaben/package.json apps/aufgaben/package.json
COPY packages packages
RUN pnpm install --frozen-lockfile || pnpm install

FROM deps AS build
WORKDIR /repo
COPY apps/aufgaben apps/aufgaben
ARG APP_VERSION=dev
ENV APP_VERSION=$APP_VERSION
RUN pnpm --filter @saganta/aufgaben build

FROM node:24-slim AS runner
RUN apt-get update \
 && apt-get -y upgrade \
 && rm -rf /var/lib/apt/lists/*

RUN useradd -u 10001 -m -d /home/appuser appuser
WORKDIR /app
COPY --from=build /repo/apps/aufgaben/build /app/build
COPY --from=build /repo/apps/aufgaben/package.json /app/package.json
# node_modules bewusst NICHT ins Runtime-Image: adapter-node bundelt den Server
# self-contained nach build/ → node_modules ist zur Laufzeit tot und schleppte nur
# die verwundbare esbuild-Dev-Binary mit (CVE-2025-68121).
# npm/npx aus dem Laufzeit-Image werfen: gestartet wird mit `node build`, ein
# Paketmanager wird zur Laufzeit nie gebraucht. Das mitgelieferte npm schleppt
# CVE-2026-59873 (node-tar) mit, und kein node-Basisimage liefert die Fix-Version
#, ein Basis-Bump behebt das also nicht, Entfernen schon.
RUN rm -rf /usr/local/lib/node_modules/npm /usr/local/bin/npm /usr/local/bin/npx
ENV NODE_ENV=production HOST=0.0.0.0 PORT=3000
RUN chmod -R a+rX /app
USER appuser
EXPOSE 3000
CMD ["node", "build"]
