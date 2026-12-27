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
COPY apps/shell/package.json apps/shell/package.json
COPY packages packages
RUN pnpm install --frozen-lockfile || pnpm install

FROM deps AS build
WORKDIR /repo
COPY apps/shell apps/shell
# In-App-Updater: kit.version.name liest APP_VERSION zur BUILD-Zeit (nicht
# Runtime!) und backt den Git-SHA in _app/version.json. Muss daher als
# Build-Arg reinkommen (djouhri-BUILD_TIME-Falle: Runtime-Env reicht nicht).
ARG APP_VERSION=dev
ENV APP_VERSION=$APP_VERSION
RUN pnpm --filter @saganta/shell build

FROM node:24-slim AS runner
RUN apt-get update \
 && apt-get -y upgrade \
 && rm -rf /var/lib/apt/lists/*

RUN useradd -u 10001 -m -d /home/appuser appuser
WORKDIR /app
COPY --from=build /repo/apps/shell/build /app/build
COPY --from=build /repo/apps/shell/package.json /app/package.json
# Leserecht fuer appuser erzwingen. Im Quellbaum auf host haengt eine ACL, die
# neuen Dateien 660 gibt (`ls -la` zeigt das `+`); COPY nimmt den Modus mit, und
# der Dienst laeuft als uid 10001. `static/favicon.svg` war deshalb im Image
# unlesbar -- und das killte den Prozess: der Static-Handler von adapter-node
# meldet den EACCES als unbehandeltes 'error'-Event, Node beendet sich.
# Aufgefallen ist es lange nicht, weil Browser die beim Build erzeugten
# .br/.gz-Varianten bekommen (die sind 644); nur ein Abruf ohne Kompression
# trifft die Rohdatei. `a+rX` statt `a+rx`: das grosse X setzt das x-Bit nur
# bei Verzeichnissen, Dateien bleiben ohne Ausfuehrrecht.
RUN chmod -R a+rX /app
RUN rm -rf /usr/local/lib/node_modules/npm /usr/local/bin/npm /usr/local/bin/npx
ENV NODE_ENV=production HOST=0.0.0.0 PORT=3000
USER appuser
EXPOSE 3000
CMD ["node", "build"]
