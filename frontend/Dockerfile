FROM node:22-bookworm-slim AS build

WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .

# Railway passes this service variable to Docker builds through ARG. Next.js
# resolves rewrites while building, so use the private Django service URL.
ARG DJANGO_ORIGIN
ENV DJANGO_ORIGIN=${DJANGO_ORIGIN}
RUN test -n "$DJANGO_ORIGIN" && npm run build

FROM node:22-bookworm-slim
ARG DJANGO_ORIGIN
ENV DJANGO_ORIGIN=${DJANGO_ORIGIN}
ENV NODE_ENV=production HOSTNAME=0.0.0.0 PORT=3000
WORKDIR /app
COPY --from=build --chown=node:node /app/.next/standalone/ ./
COPY --from=build --chown=node:node /app/.next/static/ ./.next/static/
USER node
EXPOSE 3000
CMD ["node", "server.js"]
