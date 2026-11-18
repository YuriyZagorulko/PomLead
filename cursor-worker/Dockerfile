FROM node:22-alpine

WORKDIR /app

COPY package.json ./
RUN npm install --omit=dev 2>/dev/null || npm install @cursor/sdk --omit=dev 2>/dev/null || true

COPY server.mjs ./

ENV PORT=8099
ENV NODE_OPTIONS=--dns-result-order=ipv4first
EXPOSE 8099

CMD ["node", "server.mjs"]
