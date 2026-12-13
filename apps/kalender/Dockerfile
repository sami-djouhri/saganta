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
COPY apps/kalender/package.json apps/kalender/package.json
COPY packages packages
RUN pnpm install --frozen-lockfile || pnpm install

FROM deps AS build
WORKDIR /repo
COPY apps/kalender apps/kalender
ARG APP_VERSION=dev
ENV APP_VERSION=$APP_VERSION
RUN pnpm --filter @saganta/kalender build

FROM node:24-slim AS runner
RUN apt-get update \
 && apt-get -y upgrade \
 && rm -rf /var/lib/apt/lists/*

RUN useradd -u 10001 -m -d /home/appuser appuser
WORKDIR /app
COPY --from=build /repo/apps/kalender/build /app/build
COPY --from=build /repo/apps/kalender/package.json /app/package.json
RUN rm -rf /usr/local/lib/node_modules/npm /usr/local/bin/npm /usr/local/bin/npx \
 && chmod -R a+rX /app
ENV NODE_ENV=production HOST=0.0.0.0 PORT=3000
USER appuser
EXPOSE 3000
CMD ["node", "build"]
