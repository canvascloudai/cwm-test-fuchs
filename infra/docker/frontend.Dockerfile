# syntax=docker/dockerfile:1.7
FROM node:22-alpine AS build
RUN corepack enable
WORKDIR /app
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY . .
ENV NEXT_TELEMETRY_DISABLED=1
RUN pnpm build

FROM node:22-alpine
RUN addgroup -S adpilot && adduser -S -G adpilot -u 10001 adpilot
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
COPY --from=build --chown=adpilot:adpilot /app/.next/standalone ./
COPY --from=build --chown=adpilot:adpilot /app/.next/static ./.next/static
COPY --from=build --chown=adpilot:adpilot /app/public ./public
USER adpilot
EXPOSE 3000
CMD ["node", "server.js"]
